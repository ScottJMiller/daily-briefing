"""Validated library, persistent work queues and exclusive collection lock."""
from contextlib import contextmanager
import copy
import fcntl
import json
from pathlib import Path
import uuid

from briefing_access.storage import ROOT,private_dir,write_json,utcnow
from briefing_eval.library import LibraryStore,validate

class State(LibraryStore):
    def __init__(self,directory):
        self.directory=private_dir(directory)
        super().__init__(self.directory/'library.sqlite')
        self.db.row_factory=__import__('sqlite3').Row
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS seen_mail(id TEXT PRIMARY KEY,initial_excluded INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS mail_work(id TEXT PRIMARY KEY,status TEXT NOT NULL,path TEXT NOT NULL,error TEXT,run_id TEXT);
          CREATE TABLE IF NOT EXISTS item_work(id TEXT PRIMARY KEY,message_id TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL,error TEXT);
          CREATE TABLE IF NOT EXISTS captures(url TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS depth(item_id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS depth_history(work_id TEXT PRIMARY KEY,item_id TEXT NOT NULL,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS topic_keys(key TEXT PRIMARY KEY,id TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS dive_jobs(id TEXT PRIMARY KEY,question TEXT NOT NULL,status TEXT NOT NULL,error TEXT);
          CREATE TABLE IF NOT EXISTS briefing_stories(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS briefing_coverage(id TEXT PRIMARY KEY,story_id TEXT NOT NULL,date TEXT NOT NULL,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS briefing_decisions(edition_id TEXT NOT NULL,item_id TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(edition_id,item_id));
          CREATE TABLE IF NOT EXISTS briefing_history_editions(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        ''')

    def commit_item(self,bundle,checkpoint,depth,work_id,item,status,error):
        self._item_commit=(depth,work_id,item,status,error)
        try:return self.apply(bundle,checkpoint)
        finally:self._item_commit=None

    def before_checkpoint(self,remap,checkpoint):
        history=getattr(self,'_history_commit',None)
        if history:
            from .history import record_packet
            record_packet(self.db,history)
        pending=getattr(self,'_item_commit',None)
        if not pending:return
        depth,work_id,item,status,error=pending
        identifier=remap.get(item['id'],item['id']);item['id']=identifier;depth['item_id']=identifier
        previous=self.db.execute('SELECT payload FROM depth WHERE item_id=?',(identifier,)).fetchone()
        rank={'full_text':3,'abstract':1,'excerpt':1,'video_description':1,'newsletter_only':0,'title_only':-1}
        if not previous or rank[depth['reading_scope']]>=rank[json.loads(previous[0])['reading_scope']]:
            self.db.execute('INSERT OR REPLACE INTO depth VALUES (?,?)',(identifier,json.dumps(depth)))
        self.db.execute('INSERT INTO depth_history VALUES (?,?,?)',(str(uuid.uuid4()),identifier,json.dumps(depth)))
        self.db.execute('UPDATE item_work SET payload=?,status=?,error=? WHERE id=?',(json.dumps(item),status,error,work_id))

    def commit_edition(self,bundle,checkpoint,history):
        self._history_commit=history
        try:return self.apply(bundle,checkpoint)
        finally:self._history_commit=None

    @contextmanager
    def locked(self):
        path=self.directory/'writer.lock'
        with path.open('a+') as handle:
            path.chmod(0o600)
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('Another briefing writer is running. Read-only commands remain available.')
            try:yield
            finally:fcntl.flock(handle,fcntl.LOCK_UN)

    def export(self):
        bundle=super().export();bundle['bundle_kind']='export';validate(bundle);return bundle

    def get(self,key):
        row=self.db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set(self,key,value):
        with self.db:self.db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(key,json.dumps(value)))

    def records(self,kind):
        return [json.loads(r[0]) for r in self.db.execute('SELECT payload FROM records WHERE kind=? ORDER BY rowid',(kind,))]

    def resolve(self,value,kinds=('articles','topics','events')):
        matches=[(kind,r) for kind in kinds for r in self.records(kind) if r['id']==value or (len(value)>=8 and r['id'].startswith(value))]
        if len(matches)!=1:raise ValueError('Use a full ID or an unambiguous prefix of at least eight characters.')
        return matches[0]

    def update_personal(self,value,action,text=None):
        kind,record=self.resolve(value)
        with self.db:
            if action=='note':
                now=utcnow();note={'id':str(uuid.uuid4()),'created_at':now,'updated_at':now,'target_ids':[record['id']],
                    'body_markdown':text,'tags':[],'owner':'user'}
                self.db.execute('INSERT INTO records VALUES (?,?,?)',(note['id'],'notes',json.dumps(note)))
            else:
                field='intent' if kind=='events' else 'queue_state';record[field]=action;record['updated_at']=utcnow()
                self.db.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(record),record['id']))
            self.export()
        return record['id']

    def queue_dive(self,value,question):
        kind,record=self.resolve(value,('articles','topics'))
        ids=[record['id']] if kind=='articles' else record['article_ids']
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',('dive_question:'+record['id'],json.dumps(question)))
            for identifier in ids:
                self.db.execute('INSERT INTO dive_jobs VALUES (?,?,?,NULL) ON CONFLICT(id) DO UPDATE SET question=excluded.question,status=excluded.status,error=NULL',
                    (identifier,question,'pending'))
                row=self.db.execute('SELECT payload FROM records WHERE id=?',(identifier,)).fetchone();article=json.loads(row[0])
                article['deep_dive']['status']='pending'
                self.db.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(article),identifier))
            self.export()
        return ids

    def pending(self):
        rows=[dict(r) for r in self.db.execute("SELECT * FROM mail_work WHERE status!='completed' ORDER BY rowid")]
        floor=self.get('discovery_cutover')
        if floor:
            from datetime import datetime
            from zoneinfo import ZoneInfo
            messages={m['id']:m for m in self.records('messages')}
            rows=[r for r in rows if r['id'] in messages and datetime.fromisoformat(messages[r['id']]['received_at'] or messages[r['id']]['sent_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()>=floor]
        return rows

    def dump(self):
        from .history import export_history
        bundle=self.export();write_json(self.directory/'library.json',bundle)
        write_json(self.directory/'depth.json',{'schema_version':'phase4-depth-1','records':[json.loads(r[0]) for r in self.db.execute('SELECT payload FROM depth')],
            'history':[json.loads(r[0]) for r in self.db.execute('SELECT payload FROM depth_history')]})
        write_json(self.directory/'story-history.json',export_history(self))
        return bundle

    def verify_sources(self,articles=None):
        from briefing_access.storage import file_sha256
        from .reading import Sources
        for message in self.records('messages'):
            for field in ['raw','normalized']:
                path=(ROOT/message[field+'_path']).resolve()
                if not path.is_relative_to(ROOT) or file_sha256(path)!=message[field+'_sha256']:
                    raise ValueError('Message source integrity check failed: '+message['id'])
        for article in articles if articles is not None else self.records('articles'):
            retrieval=article['retrieval']
            if retrieval['snapshot_path'] and file_sha256(ROOT/retrieval['snapshot_path'])!=retrieval['snapshot_sha256']:
                raise ValueError('Article source integrity check failed: '+article['id'])
        for row in self.db.execute('SELECT payload FROM depth'):
            for capture in json.loads(row[0]).get('accepted_access_records',[]):Sources.check(capture)
