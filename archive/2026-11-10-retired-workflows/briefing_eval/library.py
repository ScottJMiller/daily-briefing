"""Explicit Phase-2 scope mapping into the existing 1.0 library contract.

Candidate previews remain evaluation records, never accepted production data.
A sidecar preserves exact RSS/abstract/video scope and original access records;
the 1.0 bundle conservatively maps abstract/description to excerpt and RSS
title-only to unavailable. No phase-1 schema or accepted input is changed.
"""
import copy
import importlib.util
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from briefing_access.storage import ROOT, read_json, write_json, private_dir, utcnow
from briefing_access.urls import clean_url
from .contract import validate_result
from .store import Store
from .baseline import EVAL, verify

def enrich_event(event, captures):
    """Add observed organizer metadata, without attributing it to model reading.

    A current replay landing page cannot replace an older live invitation.
    Exact metadata and any conflicts remain available in the depth sidecar.
    """
    for capture in captures:
        details=capture.get('event_details') or {}
        if not details:continue
        mode='on_demand' if details.get('availability')=='on_demand' else 'live' if details.get('starts_at') else None
        if mode and event['attendance_mode'] not in {'unknown',mode}:continue
        if event['starts_at'] and details.get('starts_at'):
            from datetime import datetime
            if datetime.fromisoformat(event['starts_at'].replace('Z','+00:00'))!=datetime.fromisoformat(details['starts_at'].replace('Z','+00:00')):continue
        if mode:event['attendance_mode']=mode
        for field in ['starts_at','ends_at']:
            if details.get(field):event[field]=details[field]
        if details.get('starts_at'):
            event['schedule_status']='confirmed'
            if not event['original_schedule_text']:event['original_schedule_text']=details.get('schedule_text')
        if details.get('title'):event['title']=details['title']
        if details.get('registration_url'):event['registration_url']=details['registration_url']
        elif capture.get('canonical_url'):event['registration_url']=capture['canonical_url']
        if mode=='on_demand':
            event['recording_url']=event['registration_url']
        event['evidence'].append({'record_id':event['source_message_ids'][0],
            'locator':'Captured organizer metadata: '+capture['id'],'excerpt':None})
        break
    return event

def validate(bundle):
    spec=importlib.util.spec_from_file_location('phase1_validator',ROOT/'scripts/validate_phase1.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.validate_bundle(bundle,read_json(ROOT/'schemas/library.schema.json'))

def map_retrieval(scope, captures, message, kind, created_at):
    """Return conservative 1.0 state; exact access data travels in the sidecar."""
    if scope=='newsletter_only' and kind=='embedded':
        return {'status':'embedded_text','method':'newsletter','attempted_at':created_at,'retrieved_at':created_at,
                'snapshot_path':message['normalized_path'],'snapshot_sha256':message['normalized_sha256'],
                'reason':'Complete embedded newsletter technique; linked articles are not claimed read.'}
    if scope=='newsletter_only':
        # Keep historical failed/blocked access without borrowing unrelated full-text captures.
        capture=next((r for r in captures if r['status'] in {'login_required','fetch_failed','unavailable'}),None)
        if capture:
            if not capture.get('attempted_at'):
                return {'status':'pending','method':'none','attempted_at':None,'retrieved_at':None,
                    'snapshot_path':None,'snapshot_sha256':None,
                    'reason':'No publisher request made under reading policy. '+capture['reason']}
            return {'status':capture['status'],'method':'http','attempted_at':capture['attempted_at'],
                    'retrieved_at':None,'snapshot_path':None,'snapshot_sha256':None,'reason':capture['reason']}
        return {'status':'pending','method':'none','attempted_at':None,'retrieved_at':None,
                'snapshot_path':None,'snapshot_sha256':None,
                'reason':'Newsletter-only selection; underlying linked article not requested by this evaluation.'}
    capture=next((r for r in captures if r.get('text_path') and r['status'] in {'full_text','excerpt_only'}),None)
    if scope=='title_only':
        observed=next(iter(captures),{})
        attempted=observed.get('attempted_at')
        return {'status':'unavailable' if attempted else 'pending','method':'http' if attempted else 'none','attempted_at':attempted,
                'retrieved_at':None,'snapshot_path':None,'snapshot_sha256':None,
                'reason':('Medium RSS title-only: ' if observed.get('method')=='medium_rss' else 'Title-only capture: ')+(observed.get('reason') or 'No article body supplied. Exact original access outcome is retained in the depth sidecar.')}
    if capture is None:
        raise ValueError('Readable result has no accepted captured source.')
    status='full_text' if scope=='full_text' else 'excerpt_only'
    return {'status':status,'method':'local_file' if capture.get('method')=='local_file' else 'http','attempted_at':capture['attempted_at'],'retrieved_at':capture['retrieved_at'],
            'snapshot_path':capture['text_path'],'snapshot_sha256':capture['text_sha256'],
            'reason':f"Mapped source scope {scope}; original method {capture['method']}, status {capture['status']}. "+(capture.get('reason') or '')}

def preview(baseline, run_id):
    manifest=verify(baseline)
    directory=EVAL/'runs'/run_id
    metadata=read_json(directory/'run.json')
    if metadata['baseline_manifest_sha256'] != __import__('hashlib').sha256((baseline/'manifest.json').read_bytes()).hexdigest():
        raise ValueError('Preview run and baseline differ.')
    config=read_json(baseline/'run-config.json')
    refs={a['item_id']:a for a in read_json(baseline/'private-reference.json')['annotations']}
    access={a['id']:a for a in read_json(ROOT/'evaluation/private/phase2/access-results.json')['results']}
    fixtures={f['key']:f for f in read_json(ROOT/'evaluation/manifest.json')['fixtures']}
    bundle=copy.deepcopy(read_json(ROOT/'evaluation/private/message-records.json'))
    bundle.update(bundle_kind='evaluation',articles=[],events=[])
    messages={m['id']:m for m in bundle['messages']}
    depth=[];unfinished=[]
    now=utcnow()
    for task in Store(EVAL/'state.sqlite').rows(run_id):
        if task['status']!='done':
            packet=read_json(baseline/'packets'/(task['item']+'.json'))
            reference=refs[task['item']]
            unfinished.append({'item_id':task['item'],'status':task['status'],'error':task['error'],
                'reading_scope':packet['reading_scope'],'pdf_urls':reference['pdf_urls'],
                'abstract_text':''.join(d['text'] for d in packet['documents']) if packet['reading_scope']=='abstract' else None})
            continue
        item_id=task['item'];result=json.loads(task['result']);record=result['record']
        packet=read_json(baseline/'packets'/(item_id+'.json'))
        validate_result(packet,record)
        reference=refs[item_id]
        fixture=fixtures[reference['fixture_key']]
        message=messages[fixture['id']]
        item=reference['accepted_item']
        captures=[access[i] for i in reference['source_access_ids']]
        if item.get('preferred_access_id'):
            captures.sort(key=lambda r:r['id']!=item['preferred_access_id'])
        scope=packet['reading_scope']
        evidence=[{'record_id':message['id'],'locator':a,'excerpt':None} for a in item['anchor_ids']]
        if not evidence:evidence=[{'record_id':message['id'],'locator':'embedded item '+item_id,'excerpt':None}]
        raw_metrics=sorted((directory/'items'/item_id).glob('attempt-*/source-1/metrics.json'))
        observed=read_json(raw_metrics[-1])
        generation={'engine':'local' if metadata['engine']=='local' else 'cloud', 'provider':observed['provider'],
                    'model':observed['model'],'prompt_version':config['prompt_version'],'policy_version':'1.0.0',
                    'input_sha256':[result['input_sha256']], 'created_at':task['updated_at']}
        depth.append({'item_id':item_id,'reading_scope':scope,'accepted_access_records':captures,
                      'pdf_urls':reference['pdf_urls'],'packet_sha256':result['input_sha256'],
                      'abstract_text':''.join(d['text'] for d in packet['documents']) if scope=='abstract' else None,
                      'model_record':record,'generation':generation,'human_acceptance':'pending'})
        base={'id':item_id,'created_at':task['updated_at'],'updated_at':task['updated_at'],'title':record['title']}
        sponsor={'status':record['sponsorship'],'sponsor_name':None,'evidence':evidence if record['sponsorship']=='declared' else []}
        if record['record_type']=='event':
            event=record['event'];registration=next(iter(reference['canonical_urls']),None)
            availability=reference.get('event_reference',{}).get('recording_availability','unknown')
            bundle['events'].append(enrich_event({**base,'organizer':None,'event_kind':'webinar',
                'attendance_mode':event['attendance_mode'],'source_message_ids':[message['id']],'tags':[],
                'description':record['takeaway'],'registration_url':registration,
                'recording_url':registration if event['attendance_mode']=='on_demand' else None,
                'recording_availability':availability,'original_schedule_text':event['original_schedule'],
                'source_timezone':event['source_timezone'],'starts_at':event['starts_at'],'ends_at':event['ends_at'],
                'schedule_status':'email_only' if event['schedule_status']=='email_only' else 'unknown',
                'sponsorship':sponsor,'evidence':evidence,'intent':'candidate','registration_status':'unknown','calendar_export_path':None},captures))
            continue
        retrieval=map_retrieval(scope,captures,message,item['kind'],now)
        selected=next((r for r in captures if r.get('text_sha256')==retrieval['snapshot_sha256']),None)
        if scope in {'full_text','excerpt','abstract','video_description'}:
            evidence=[{'record_id':item_id,'locator':'retrieval.snapshot_path='+retrieval['snapshot_path']+'; sha256='+retrieval['snapshot_sha256'],'excerpt':None}]
        summary=None
        if scope!='title_only':
            summary={'scope':'excerpt' if scope in {'abstract','video_description'} else scope,
                     'takeaway':record['takeaway'],'findings':list(dict.fromkeys(c['text'] for c in record['findings'])),
                     'practical_takeaways':list(dict.fromkeys(c['text'] for c in record['practical_value'])),
                     'limitations':list(dict.fromkeys(c['text'] for c in record['limitations'])),
                     'evidence':evidence,'generation':generation}
        canonical=(selected.get('canonical_url') or selected.get('resolved_url') or selected.get('direct_url')) if selected else next(iter(reference['canonical_urls']),None)
        link_capture=selected or next(iter(captures),{})
        resolution=('redirect' if link_capture.get('redirects') else
                    'decoded' if link_capture.get('direct_url') and link_capture.get('direct_url')!=link_capture.get('original_url') else
                    'original' if canonical else 'unresolved')
        originals=list(dict.fromkeys(r['original_url'] for r in captures))
        content_kind=item.get('content_kind','unknown')
        allowed={'article','tutorial','repository','paper','video','prompt','dataset','course','tool','unknown'}
        if content_kind not in allowed:content_kind='tool' if content_kind in {'model_card','release_notes'} else 'article'
        bundle['articles'].append({**base,'title_status':'confirmed' if selected and record['title']==selected.get('title') else 'provisional',
            'authors':selected.get('authors',[]) if selected else [],'publisher_name':urlsplit(canonical).hostname if canonical else None,
            'discovery':[{'record_id':message['id'],'source_id':message['source_id'],'locator':a} for a in (item['anchor_ids'] or ['embedded item '+item_id])],
            'published_at':None,'source_updated_at':None,'publication_date_text':selected.get('published_at_text') if selected else None,
            'content_kind':content_kind,'category':record['category'],'tags':[],
            'urls':{'original':originals,'direct':link_capture.get('direct_url'),
                    'resolved':link_capture.get('resolved_url'),'canonical':canonical,
                    'resolution_method':resolution,'resolved_at':link_capture.get('retrieved_at')},
            'retrieval':retrieval,'sponsorship':sponsor,
            'relevance':{'level':'unknown','reason':'Pilot candidate pending human review and briefing selection.'},
            'summary':summary,'reading_state':'completed' if retrieval['status'] in {'full_text','embedded_text'} and summary else 'partial',
            'queue_state':'inbox','deep_dive':{'status':'not_requested','output_paths':[],'summary':None}})
    validate(bundle)
    write_json(directory/'library-preview.json',bundle)
    write_json(directory/'library-depth.json',{'schema_version':'phase3-depth-1','bundle_kind':'evaluation_scope_sidecar',
        'mapping_version':'phase2-to-library-1.0-v1','library_schema_version':'1.0.0','records':depth,'unfinished_tasks':unfinished,
        'acceptance':'Unreviewed candidate preview; not an accepted production library.'})
    return bundle

class LibraryStore:
    """Validated bundle checkpoints with canonical aliases and user-owned state."""
    def __init__(self,path):
        private_dir(Path(path).parent)
        self.db=sqlite3.connect(path)
        Path(path).chmod(0o600)
        self.db.executescript('''CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS aliases(url TEXT PRIMARY KEY,article_id TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS item_identity(item_id TEXT PRIMARY KEY,article_id TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS event_aliases(key TEXT PRIMARY KEY,event_id TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS checkpoints(run TEXT PRIMARY KEY,completed_at TEXT NOT NULL);''')

    def apply(self,bundle,run_id,fail_before_commit=False):
        validate(bundle)
        bundle=copy.deepcopy(bundle)
        remap={}
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for article in bundle.get('articles',[]):
                canonical=article['urls']['canonical']
                key=clean_url(canonical) if canonical else None
                # Only confirmed resolved destinations participate in canonical merging.
                old=self.db.execute('SELECT article_id FROM item_identity WHERE item_id=?',(article['id'],)).fetchone()
                if old is None and key:
                    old=self.db.execute('SELECT article_id FROM aliases WHERE url=?',(key,)).fetchone()
                target=old[0] if old else article['id']
                remap[article['id']]=target
                self.db.execute('INSERT OR IGNORE INTO item_identity VALUES (?,?)',(article['id'],target))
                if key:self.db.execute('INSERT OR IGNORE INTO aliases VALUES (?,?)',(key,target))
            for event in bundle.get('events',[]):
                # Specific destination plus confirmed instant/mode distinguishes repeated
                # invitations from recurring sessions sharing the same registration page.
                url=event['registration_url']
                instant=event['starts_at']
                if instant:
                    from datetime import datetime,timezone
                    instant=datetime.fromisoformat(instant.replace('Z','+00:00')).astimezone(timezone.utc).isoformat()
                key=json.dumps([clean_url(url),event['attendance_mode'],instant]) if url and (event['schedule_status']=='confirmed' or event['attendance_mode']=='on_demand') else None
                old=self.db.execute('SELECT article_id FROM item_identity WHERE item_id=?',(event['id'],)).fetchone()
                if old is None and key:old=self.db.execute('SELECT event_id FROM event_aliases WHERE key=?',(key,)).fetchone()
                target=old[0] if old else event['id'];remap[event['id']]=target
                self.db.execute('INSERT OR IGNORE INTO item_identity VALUES (?,?)',(event['id'],target))
                if key:self.db.execute('INSERT OR IGNORE INTO event_aliases VALUES (?,?)',(key,target))
            identity_fields={'id','record_id','subject_id','object_id','article_ids','event_ids','item_ids','target_ids'}
            def rewrite(value,field=None):
                if isinstance(value,dict):return {k:rewrite(v,k) for k,v in value.items()}
                if isinstance(value,list):return [rewrite(v,field) for v in value]
                return remap.get(value,value) if field in identity_fields and isinstance(value,str) else value
            bundle=rewrite(bundle)
            for kind,records in bundle.items():
                if not isinstance(records,list):continue
                for record in records:
                    existing=self.db.execute('SELECT kind,payload FROM records WHERE id=?',(record['id'],)).fetchone()
                    if existing:
                        if existing[0]!=kind:raise ValueError('Record ID changed entity type.')
                        previous=json.loads(existing[1])
                        # Generated work does not own personal notes, saves, intent or registrations.
                        if kind=='notes':continue
                        if kind=='articles':
                            rank={'full_text':3,'embedded_text':2,'excerpt_only':1}
                            if rank.get(previous['retrieval']['status'],0)>rank.get(record['retrieval']['status'],0):
                                for field in ['retrieval','summary','reading_state','category','content_kind','title','title_status','authors','publisher_name','published_at','source_updated_at','publication_date_text','sponsorship']:
                                    record[field]=previous[field]
                            elif previous['title_status']=='confirmed' and record['title_status']=='provisional':
                                record['title']=previous['title'];record['title_status']='confirmed'
                            if not record['authors']:record['authors']=previous['authors']
                            for field in ['publisher_name','published_at','source_updated_at','publication_date_text']:
                                if record[field] is None:record[field]=previous[field]
                            record['urls']['original']=list(dict.fromkeys(previous['urls']['original']+record['urls']['original']))
                        for field in ['queue_state','deep_dive','intent','registration_status','calendar_export_path']:
                            if field in previous:record[field]=previous[field]
                        record['created_at']=previous['created_at']
                        for field in ['discovery','source_message_ids','article_ids','event_ids','evidence']:
                            if field in previous:
                                combined=previous[field]+record[field]
                                record[field]=[v for i,v in enumerate(combined) if v not in combined[:i]]
                    self.db.execute('INSERT INTO records VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                                    (record['id'],kind,json.dumps(record)))
            if fail_before_commit:raise InterruptedError('Interrupted library transaction.')
            hook=getattr(self,'before_checkpoint',None)
            if hook:hook(remap,run_id)
            # Validate the actual merged database state before advancing the checkpoint.
            self.export()
            self.db.execute('INSERT OR REPLACE INTO checkpoints VALUES (?,?)',(run_id,utcnow()))
        return remap

    def export(self):
        bundle={'schema_version':'1.0.0','bundle_kind':'evaluation'}
        for kind,payload in self.db.execute('SELECT kind,payload FROM records ORDER BY rowid'):
            bundle.setdefault(kind,[]).append(json.loads(payload))
        validate(bundle)
        return bundle
