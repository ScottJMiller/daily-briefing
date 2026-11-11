"""Source-only archive: immutable versions, appearances, personal notes and FTS5."""
from contextlib import contextmanager
from datetime import datetime
import fcntl
import json
from pathlib import Path
import re
import sqlite3
import uuid

from briefing_access.storage import ROOT, private_dir, read_json, write_json, write_private, sha256, file_sha256, utcnow

NAMESPACE = uuid.UUID('3b67bf35-09b8-49d0-9fcb-f42303d91cc5')


def identifier(value):
    return str(uuid.uuid5(NAMESPACE, value))


class Catalog:
    def __init__(self, directory):
        self.directory = private_dir(directory)
        self.path = self.directory / 'catalog.sqlite'
        self.db = sqlite3.connect(self.path)
        self.path.chmod(0o600)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY,identity TEXT UNIQUE NOT NULL,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY,document_id TEXT NOT NULL REFERENCES documents(id),text_sha256 TEXT NOT NULL,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS appearances(id TEXT PRIMARY KEY,document_id TEXT NOT NULL REFERENCES documents(id),version_id TEXT NOT NULL REFERENCES versions(id),payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS relations(id TEXT PRIMARY KEY,source_id TEXT NOT NULL,relation TEXT NOT NULL,target TEXT NOT NULL,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS personal(id TEXT PRIMARY KEY,document_id TEXT NOT NULL REFERENCES documents(id),created_at TEXT NOT NULL,text TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS imports(key TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE VIRTUAL TABLE IF NOT EXISTS source_fts USING fts5(version_id UNINDEXED,title,headings,body,tokenize='unicode61');
        ''')

    @contextmanager
    def locked(self):
        with (self.directory / 'writer.lock').open('a+') as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: raise ValueError('Another source-library writer is running.')
            try: yield
            finally: fcntl.flock(lock, fcntl.LOCK_UN)

    def close(self):
        self.db.close()

    def rows(self, table):
        if table not in {'documents','versions','appearances','relations','imports'}: raise ValueError('Unknown source table.')
        return [json.loads(row[0]) for row in self.db.execute('SELECT payload FROM '+table+' ORDER BY rowid')]

    def get(self, value):
        exact=self.db.execute('SELECT payload FROM versions WHERE id=?',(value,)).fetchone()
        if exact:return json.loads(exact[0])
        rows = [v for v in self.rows('versions') if v['id'] == value or v['document_id'] == value or (len(value)>=8 and (v['id'].startswith(value) or v['document_id'].startswith(value)))]
        docs = {v['document_id'] for v in rows}
        if len(docs)!=1: raise ValueError('Use a full source ID or an unambiguous prefix of at least eight characters.')
        document=json.loads(self.db.execute('SELECT payload FROM documents WHERE id=?',(next(iter(docs)),)).fetchone()[0])
        return next((v for v in rows if v['id']==document['latest_version_id']),max(rows,key=lambda v:(v['captured_at'],v['id'])))

    def text(self, version):
        path = ROOT / version['text_path']
        if file_sha256(path)!=version['text_sha256']: raise ValueError('Source text integrity failure: '+version['id'])
        return path.read_text()

    def ingest(self, identity, text, metadata, appearance):
        """URL/title similarity never merges documents; exact blobs share storage."""
        doc_id = identifier(identity)
        digest = sha256(text.encode())
        fingerprint = sha256(json.dumps({'text':digest,'scope':metadata.get('scope'),'evidence':metadata.get('evidence',[]),
                                         'assets':metadata.get('assets',[]),'references':metadata.get('references',[])},sort_keys=True).encode())
        version_id = identifier(doc_id+':'+fingerprint)
        blob = self.directory/'blobs'/(digest+'.txt')
        if not blob.exists(): write_private(blob,text)
        elif file_sha256(blob)!=digest: raise ValueError('Existing source blob changed.')
        doc = {'id':doc_id,'identity':identity,'title':metadata['title'],'latest_version_id':version_id}
        version = {**metadata,'id':version_id,'document_id':doc_id,'identity':identity,'text_path':str(blob.relative_to(ROOT)),
                   'text_sha256':digest,'word_count':len(text.split()),'captured_at':metadata.get('captured_at') or utcnow()}
        old = self.db.execute('SELECT payload FROM versions WHERE id=?',(version_id,)).fetchone()
        if old: version = json.loads(old[0])
        appearance = {**appearance,'document_id':doc_id,'version_id':version_id}
        aid = identifier(json.dumps(appearance,sort_keys=True))
        appearance['id'] = aid
        with self.db:
            prior = self.db.execute('SELECT payload FROM documents WHERE id=?',(doc_id,)).fetchone()
            if prior:
                prior = json.loads(prior[0]);latest = self.db.execute('SELECT payload FROM versions WHERE id=?',(prior['latest_version_id'],)).fetchone()
                if latest and json.loads(latest[0])['captured_at']>version['captured_at']: doc = prior
            self.db.execute('INSERT OR REPLACE INTO documents VALUES (?,?,?)',(doc_id,identity,json.dumps(doc)))
            if not old:
                self.db.execute('INSERT INTO versions VALUES (?,?,?,?)',(version_id,doc_id,digest,json.dumps(version)))
                self.db.execute('INSERT INTO source_fts VALUES (?,?,?,?)',(version_id,metadata['title'],'\n'.join(metadata.get('headings',[])),text))
            self.db.execute('INSERT OR IGNORE INTO appearances VALUES (?,?,?,?)',(aid,doc_id,version_id,json.dumps(appearance)))
        for ref in metadata.get('references',[]): self.relate(doc_id,'cites',ref['url'],{'basis':'Explicit source reference','label':ref.get('label','')})
        if appearance.get('message_id'): self.relate(appearance['message_id'],'linked_to' if metadata.get('kind')!='email' else 'preserved_as',doc_id,{'appearance_id':aid})
        return version

    def relate(self, source, relation, target, metadata):
        rid = identifier(source+':'+relation+':'+target)
        value = {'id':rid,'source_id':source,'relation':relation,'target':target,**metadata}
        with self.db: self.db.execute('INSERT OR REPLACE INTO relations VALUES (?,?,?,?,?)',(rid,source,relation,target,json.dumps(value)))

    def search(self, query, limit=20):
        terms = re.findall(r'\w+',query)
        if not terms: return []
        expression = ' AND '.join('"'+term+'"' for term in terms)
        result = self.db.execute('''SELECT f.version_id,bm25(source_fts,0,8,4,1) AS score,
                    snippet(source_fts,3,'[',']',' … ',35) AS excerpt
                    FROM source_fts f WHERE source_fts MATCH ? ORDER BY score''',(expression,)).fetchall()
        found=[];seen=set()
        for r in result:
            value=json.loads(self.db.execute('SELECT payload FROM versions WHERE id=?',(r['version_id'],)).fetchone()[0])
            if value['document_id'] in seen:continue
            seen.add(value['document_id'])
            found.append({**{k:value.get(k) for k in ['id','document_id','title','provider','published_date','captured_at','scope','urls']},
                          'search_score':r['score'],'excerpt':r['excerpt']})
            if len(found)>=limit:break
        return found

    def note(self, source, text):
        version = self.get(source);nid = str(uuid.uuid4());stamp = utcnow()
        with self.db: self.db.execute('INSERT INTO personal VALUES (?,?,?,?)',(nid,version['document_id'],stamp,text))
        write_json(self.directory/'personal'/(nid+'.json'),{'id':nid,'source_id':version['document_id'],'created_at':stamp,'text':text})
        return nid

    def export(self):
        data = {'schema_version':'source-library-1',**{t:self.rows(t) for t in ['documents','versions','appearances','relations','imports']},
                'personal':[dict(r) for r in self.db.execute('SELECT * FROM personal ORDER BY created_at')]}
        write_json(self.directory/'library.json',data)
        return data

    def verify(self):
        for version in self.rows('versions'):
            self.text(version)
            for asset in version.get('assets',[]):
                if file_sha256(ROOT/asset['path'])!=asset['sha256']: raise ValueError('Source asset integrity failure.')
            for evidence in version.get('evidence',[]):
                if file_sha256(ROOT/evidence['path'])!=evidence['sha256']: raise ValueError('Original evidence integrity failure.')
        return {'documents':len(self.rows('documents')),'versions':len(self.rows('versions')),'integrity':'verified'}

    def historical(self, current, date, maximum=3):
        """Specific lexical matches are suggestions, never inferred fact edges."""
        if maximum<=0: return []
        from collections import Counter
        stop = set('the a an of to and in for on with from how why what is are it its new ai model models agent agents system systems using use news guide software engineering code article this that into at by as can open source building leaders leader playbook work data text audio video image images large language machine learning artificial intelligence'.split())
        function_words=set('the a an of to and in for on with from how why what when where which who is are it its this that into at by as can your our their has have was were happens happening does do will would should could'.split())
        def words(s):
            aliases={'requests':'request','reviews':'review','models':'model','agents':'agent','systems':'system','databases':'database'}
            return [aliases.get(w,w) for w in re.findall(r'[a-z][a-z0-9]+',s.lower())]
        tokenize = lambda s:[w for w in words(s) if len(w)>2 and w not in stop]
        def phrases(s):
            w=words(s)
            return {' '.join((a,b)) for a,b in zip(w,w[1:]) if a not in function_words and b not in function_words
                    and not (a in stop and b in stop) and max(len(a),len(b))>=6}
        versions = self.rows('versions');latest = {d['latest_version_id'] for d in self.rows('documents')}
        current_ids = {v['document_id'] for v in current};hashes = {v['text_sha256'] for v in current}
        title_key=lambda s:' '.join(words(s))
        current_titles={title_key(v['title']) for v in current if v.get('kind')!='email'}
        def day(value):
            if not value:return None
            try:return datetime.fromisoformat(value.replace('Z','+00:00')).date().isoformat()
            except ValueError:
                from email.utils import parsedate_to_datetime
                try:return parsedate_to_datetime(value).date().isoformat()
                except (ValueError,TypeError,OverflowError):return None
        candidates = [v for v in versions if v['id'] in latest and v['document_id'] not in current_ids and v['text_sha256'] not in hashes
                      and title_key(v['title']) not in current_titles and v.get('word_count',0)>0
                      and not (v.get('status')=='excerpt_only' and v.get('word_count',0)<80)
                      and v.get('kind') not in {'email','event'} and not v.get('event') and v.get('scope') not in {'title_only','unavailable'}
                      and day(v.get('published_date')) and day(v['published_date'])<date and day(v['captured_at']) and day(v['captured_at'])<=date]
        df = Counter(t for v in candidates for t in set(tokenize(v['title']+' '+' '.join(v.get('headings',[])))))
        prior_phrases={v['id']:phrases(v['title']+' '+' '.join(v.get('headings',[]))) for v in candidates}
        offered = {}
        for source in current:
            if source.get('kind') in {'email','event'} or source.get('event') or source.get('scope') in {'title_only','unavailable'} or not source.get('word_count'): continue
            source_text=source['title']+' '+' '.join(source.get('headings',[]))+' '+self.text(source)[:20000]
            source_phrases=phrases(source_text)
            relevant_phrases=source_phrases & set().union(*prior_phrases.values()) if prior_phrases else set()
            terms = list(dict.fromkeys(tokenize(source['title']+' '+' '.join(source.get('headings',[]))+' '+' '.join(sorted(relevant_phrases)))))
            rare = sorted(terms,key=lambda t:(df[t],-len(t)))[:24]
            refs = {r['url'] for r in source.get('references',[])}
            expression = ' OR '.join('"'+t+'"' for t in rare)
            ranks = {r[0]:-r[1] for r in self.db.execute('SELECT version_id,bm25(source_fts,0,8,4,1) FROM source_fts WHERE source_fts MATCH ?',
                                                       (expression,))} if expression else {}
            for prior in candidates:
                overlap = sorted(set(rare)&set(tokenize(prior['title']+' '+' '.join(prior.get('headings',[])))))
                explicit = bool(refs & set(prior.get('urls',[])))
                shared_phrases=sorted(source_phrases & prior_phrases[prior['id']])
                # A concrete phrase in the current source and older title/heading
                # is required; scattered broad words are insufficient.
                if not explicit and not shared_phrases: continue
                score = (1000 if explicit else 0)+sum(1/(1+df[t]) for t in overlap)+2*len(shared_phrases)+ranks.get(prior['id'],0)/5
                reason = {'matched_current_source':source['document_id'],'basis':'explicit_reference' if explicit else 'specific_title_heading_overlap',
                          'matched_terms':overlap,'matched_phrases':shared_phrases,'score':score,'interpretation':'Suggested background, not a verified factual relationship.'}
                if prior['id'] not in offered or score>offered[prior['id']][0]: offered[prior['id']] = (score,prior,reason)
        selected=[];topics=set();used_hashes=set()
        for _,prior,reason in sorted(offered.values(),key=lambda x:(-x[0],x[1]['id'])):
            if reason['matched_current_source'] in topics or prior['text_sha256'] in used_hashes: continue
            selected.append({'version':prior,'selection':reason});topics.add(reason['matched_current_source']);used_hashes.add(prior['text_sha256'])
            if len(selected)>=maximum: break
        return selected
