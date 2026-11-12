"""Private file:// snapshots. No server, API, or changes to the source catalog."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import uuid

from briefing_access.storage import ROOT, read_json, write_private, write_json, utcnow

def directory(config):
    return Path(config['state'])/'browser'


def javascript(path, name, value):
    write_private(path, 'window.'+name+' = '+json.dumps(value, ensure_ascii=True)+';\n')


def file_link(value):
    """Only link captured files; never promote arbitrary source strings to URLs."""
    if not value:return None
    path=Path(value)
    if not path.is_absolute():path=ROOT/path
    return path.resolve().as_uri() if path.is_file() else None


def packs(config):
    result=[]
    for path in sorted(Path(config['exports']).glob('source-packs/*/revision-*/manifest.json'),reverse=True):
        try:
            manifest=read_json(path);outputs=manifest.get('outputs',{})
            files=[]
            def add(label,value):
                href=file_link(value)
                if href:files.append({'label':label,'href':href})
            add('Upload checklist',outputs.get('index'))
            for n,value in enumerate(outputs.get('source_packs',[]),1):add('Source pack '+str(n),value)
            for key,label in [('events','Events'),('notebook_instructions','Notebook instructions'),('library_additions','Library additions')]:add(label,outputs.get(key))
            add('Thunderbird calendar (.ics)',outputs.get('events_calendar') or str(path.parent/'events.ics'))
            add('Calendar export details',outputs.get('events_calendar_report') or str(path.parent/'events-calendar-report.json'))
            add('Manifest',str(path))
            for companion in manifest.get('visual_companions',[]):
                if isinstance(companion,dict):
                    for key in ['pdf','html','pdf_path','html_path']:
                        if companion.get(key):add('Diagram companion ('+key+')',str(path.parent/companion[key]))
            dates=[manifest['date'].replace('-','')[2:],manifest['date'].replace('-',''),manifest['date']]
            pattern=re.compile(r'^briefing(?:-\d{2})?_('+'|'.join(re.escape(d) for d in dates)+r')\.m4a$',re.I)
            audio=[{'name':audio.name,'href':file_link(str(audio))} for audio in sorted(path.parent.iterdir()) if audio.is_file() and pattern.fullmatch(audio.name)]
            result.append({'date':manifest['date'],'revision':manifest['revision'],'documents':len(manifest.get('documents',[])),
                           'directory_href':path.parent.resolve().as_uri()+'/', 'audio':audio,
                           'events':len(manifest.get('events',[])),'warnings':manifest.get('warnings',[]),'files':files})
        except (OSError,ValueError,KeyError) as exc:
            result.append({'date':path.parent.parent.name,'revision':path.parent.name,'error':str(exc),'files':[]})
    return sorted(result,key=lambda p:(p['date'],int(str(p['revision']).replace('revision-',''))),reverse=True)


def alive(progress):
    """A process-start token prevents a recycled PID from looking like this job."""
    try:return Path('/proc',str(progress['pid']),'stat').read_text().split(') ',1)[1].split()[19]==progress['process_start']
    except (OSError,KeyError):return False


def export_status(state,config):
    target=directory(config);progress_path=target/'progress.json'
    progress=read_json(progress_path) if progress_path.exists() else None
    if progress and progress.get('status')=='running' and not alive(progress):
        progress={**progress,'status':'interrupted','phase':'Process exited without recording completion.'}
    runs=[]
    for path in sorted((state.directory/'runs').glob('*/job.json')):
        try:
            job=read_json(path)
            if job.get('pipeline')!='source-pipeline-1':continue
            report_path=path.with_name('report.json');report=read_json(report_path) if report_path.exists() else {}
            run_status=report.get('status','incomplete')
            if progress and progress.get('run_id')==job.get('run_id') and progress.get('status') in {'running','failed','interrupted'}:
                run_status=progress['status']
            runs.append({**job,'status':run_status,'selected_messages':report.get('selected_messages',len(job.get('selected_message_ids',[]))),
                         'captured_sources':report.get('captured_sources'),'errors':report.get('errors',[]),
                         'report':file_link(str(report_path)),'job':file_link(str(path))})
        except (OSError,ValueError):continue
    runs.sort(key=lambda r:r.get('started_at',''),reverse=True)
    automation=state.get('automation:daily') or {}
    checks=[]
    for path in (state.directory/'automation').glob('*.json'):
        try:
            check=read_json(path)
            if check.get('kind')=='daily':checks.append({**check,'report_href':file_link(str(path))})
        except (OSError,ValueError):continue
    latest_check=max(checks,key=lambda c:c.get('finished_at',c.get('started_at','')),default={})
    now=datetime.now(timezone.utc)
    today=now.astimezone(__import__('zoneinfo').ZoneInfo(config['timezone'])).date().isoformat()
    status='idle';detail='No active processing.'
    if progress and progress.get('status')=='running':status='running';detail=progress.get('phase','Processing sources')
    elif progress and progress.get('status') in {'failed','interrupted'} and progress.get('date')==today:
        status='error';detail=progress.get('phase','Run interrupted')
    elif automation.get('date')==today and automation.get('status')=='waiting_for_mail':
        status='waiting';detail=automation.get('reason','Waiting for expected mail.')
    elif automation.get('date')==today and automation.get('status') in {'failed','partial'}:
        status='error' if automation['status']=='failed' else 'partial';detail=automation.get('error','Run finished with retrieval issues.')
    elif runs and runs[0]['date']==today and runs[0]['status'] in {'partial','failed'}:
        status=runs[0]['status'];detail='Latest run finished with issues; inspect its report.'
    elif latest_check.get('date')==today and latest_check.get('status')=='failed':
        status='error';detail=latest_check.get('error','Scheduled mail check failed.')
    result={'updated_at':utcnow(),'today':today,'timezone':config['timezone'],'status':status,'detail':detail,
            'progress':progress,'automation':automation,'latest_check':latest_check,'schedule':state.get('scheduler'),
            'runs':runs,'packs':packs(config)}
    javascript(target/'status.js','RUN_STATUS',result)
    return result


def export_library(state,config):
    """A compact relational projection; preserve all versions and exact bodies."""
    from .source_pipeline import open_catalog
    catalog=open_catalog(config);db=sqlite3.connect(':memory:')
    try:
        db.executescript('''
        CREATE TABLE documents(id TEXT PRIMARY KEY,identity TEXT,title TEXT,latest_version_id TEXT);
        CREATE TABLE versions(id TEXT PRIMARY KEY,document_id TEXT,title TEXT,provider TEXT,kind TEXT,scope TEXT,status TEXT,
          published_date TEXT,captured_at TEXT,word_count INTEGER,body TEXT,metadata_json TEXT);
        CREATE TABLE appearances(id TEXT PRIMARY KEY,document_id TEXT,version_id TEXT,date TEXT,newsletter TEXT,message_id TEXT,metadata_json TEXT);
        CREATE TABLE relations(id TEXT PRIMARY KEY,source_id TEXT,relation TEXT,target TEXT,metadata_json TEXT);
        CREATE TABLE notes(id TEXT PRIMARY KEY,document_id TEXT,created_at TEXT,text TEXT);
        CREATE TABLE imports(key TEXT PRIMARY KEY,metadata_json TEXT);
        CREATE VIEW sources AS SELECT v.*,d.identity FROM documents d JOIN versions v ON v.id=d.latest_version_id;
        CREATE INDEX versions_document ON versions(document_id);
        CREATE INDEX appearances_document ON appearances(document_id);
        CREATE INDEX relations_source ON relations(source_id);
        ''')
        # Hold a consistent SQLite read transaction across the projection.
        catalog.db.execute('BEGIN')
        for doc in catalog.rows('documents'):
            db.execute('INSERT INTO documents VALUES (?,?,?,?)',tuple(doc.get(k) for k in ['id','identity','title','latest_version_id']))
        for v in catalog.rows('versions'):
            metadata={k:value for k,value in v.items() if k not in {'capture_record','original_search_text'}}
            metadata['local_links']=[{'label':label,'href':file_link(path)} for label,path in [('Captured text',v.get('text_path')),('BBG archive page',v.get('bbg_page')),('Source HTML',v.get('source_html_path'))] if path and file_link(path)]
            for asset in metadata.get('assets',[]):asset['href']=file_link(asset.get('path'))
            keys=['id','document_id','title','provider','kind','scope','status','published_date','captured_at','word_count']
            db.execute('INSERT INTO versions VALUES ('+','.join('?' for _ in range(12))+')',
                       (*[v.get(k) for k in keys],catalog.text(v),json.dumps(metadata,ensure_ascii=False)))
        for a in catalog.rows('appearances'):
            db.execute('INSERT INTO appearances VALUES (?,?,?,?,?,?,?)',(*[a.get(k) for k in ['id','document_id','version_id','date','newsletter','message_id']],json.dumps(a)))
        for r in catalog.rows('relations'):
            db.execute('INSERT INTO relations VALUES (?,?,?,?,?)',(*[r.get(k) for k in ['id','source_id','relation','target']],json.dumps(r)))
        for row in catalog.db.execute('SELECT id,document_id,created_at,text FROM personal'):db.execute('INSERT INTO notes VALUES (?,?,?,?)',tuple(row))
        for row in catalog.db.execute('SELECT key,payload FROM imports'):db.execute('INSERT INTO imports VALUES (?,?)',tuple(row))
        db.commit();counts={table:db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ['documents','versions','appearances']}
        payload={'updated_at':utcnow(),'counts':counts,'database':base64.b64encode(db.serialize()).decode('ascii')}
        javascript(directory(config)/'library.js','LIBRARY_SNAPSHOT',payload)
        export_status(state,config)
        return {'index':str(ROOT/'index.html'),'updated_at':payload['updated_at'],**counts}
    finally:catalog.close();db.close()


def refresh(state,config,library=False):
    """Observability must never turn successful collection into a failed run."""
    try:
        if library:return export_library(state,config)
        return export_status(state,config)
    except Exception as exc:
        print('Browser snapshot could not be refreshed: '+str(exc),file=sys.stderr)


@contextmanager
def activity(state,config,date,run_id):
    path=directory(config)/'progress.json'
    value={'id':str(uuid.uuid4()),'run_id':run_id,'date':date,'pid':os.getpid(),
           'process_start':Path('/proc/self/stat').read_text().split(') ',1)[1].split()[19],
           'started_at':utcnow(),'status':'running','phase':'Collecting mail'}
    def update(phase,**counts):
        value.update(phase=phase,updated_at=utcnow(),**counts)
        try:write_json(path,value);refresh(state,config)
        except OSError as exc:print('Browser progress unavailable: '+str(exc),file=sys.stderr)
    update('Collecting mail')
    try:
        yield update
    except BaseException as exc:
        value['status']='failed';update(type(exc).__name__+': '+str(exc));raise
    else:
        value['status']='idle';update('Processing finished')
