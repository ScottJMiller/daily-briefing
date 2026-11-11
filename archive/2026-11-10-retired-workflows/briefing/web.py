"""Loopback-only terminal browser UI, existing library and explicit background work."""
from contextlib import contextmanager
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
import fcntl
import json
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import threading
import uuid
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from flask import Flask,abort,g,jsonify,request,send_file
from markdown_it import MarkdownIt

from briefing_access.storage import ROOT,read_json,write_json,private_dir,utcnow
from .settings import load
from .timing import audio_timing
from .narration import display_text

WEB=Path(__file__).parent/'web_assets'


class ReadState:
    def __init__(self,directory):
        self.db=sqlite3.connect('file:'+str(directory/'library.sqlite')+'?mode=ro',uri=True,timeout=5)
    def records(self,kind):
        return [json.loads(r[0]) for r in self.db.execute('SELECT payload FROM records WHERE kind=? ORDER BY rowid',(kind,))]
    def resolve(self,identifier,kinds=('articles','topics','events')):
        for kind in kinds:
            row=self.db.execute('SELECT payload FROM records WHERE id=? AND kind=?',(identifier,kind)).fetchone()
            if row:return kind,json.loads(row[0])
        raise ValueError('Record not found.')
    def get(self,key):
        row=self.db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
        return json.loads(row[0]) if row else None


def safe_markdown(text):
    parser=MarkdownIt('js-default',{'html':False,'linkify':False}).disable('image')
    def link(renderer,tokens,idx,options,env):
        token=tokens[idx];href=token.attrGet('href') or ''
        match=re.fullmatch(r'(?:\.?\./)?articles/([0-9a-f-]{36})\.md',href)
        if match:token.attrSet('href','#article/'+match[1])
        elif href.startswith(('http://','https://')):
            token.attrSet('target','_blank');token.attrSet('rel','noopener noreferrer')
        elif not href.startswith('#'):token.attrSet('href','#')
        return parser.renderer.renderToken(tokens,idx,options,env)
    parser.add_render_rule('link_open',link)
    return parser.render(re.sub(r'\A---\n.*?\n---\n','',text,flags=re.S))


class Jobs:
    """One UI worker; the existing writer lock arbitrates CLI and timer work."""
    def __init__(self,config):
        self.config=config;self.guard=threading.Lock();self.active=None
    def submit(self,kind,edition=None,record=None,question=None,source_run=None,date=None):
        with self.guard:
            if self.active:raise ValueError('A browser task is already running; see Activity.')
            identifier=str(uuid.uuid4());self.active=identifier
        directory=private_dir(self.config['state']/'web-jobs'/identifier)
        report={'id':identifier,'kind':kind,'status':'queued','created_at':utcnow()}
        if source_run:report.update(source_run=source_run,date=date)
        write_json(directory/'job.json',report)
        thread=threading.Thread(target=self.work,args=(directory,report,edition,record,question),daemon=True)
        thread.start();return report
    def work(self,directory,report,edition,record,question):
        try:
            args=[str(ROOT/'.venv/bin/python'),'-u','-m','briefing','--state',str(self.config['state'].relative_to(ROOT))]
            if report['kind']=='run':args+=['run']
            elif report['kind']=='rebuild':args+=['build','--date',report['date'],'--from-run',report['source_run'],'--retry']
            elif report['kind']=='retry_mail':args+=['retry-reading','--from-run',report['source_run']]
            elif report['kind']=='audio':args+=['listen','--edition',edition['id'],'--no-play']
            elif report['kind']=='retry_audio':args+=['listen','--edition',edition['id'],'--no-play','--retry']
            elif report['kind']=='events':args+=['events','--check']
            elif report['kind']=='dive':args+=['dive',record,'--run','--question',question]
            else:raise ValueError('Unknown browser task.')
            report.update(status='running',started_at=utcnow());write_json(directory/'job.json',report)
            with (directory/'output.log').open('w') as output:
                code=subprocess.run(args,stdout=output,stderr=subprocess.STDOUT,timeout=7200).returncode
            report.update(status='succeeded' if code==0 else 'partial' if code==2 else 'failed',returncode=code)
        except Exception as exc:report.update(status='failed',error=type(exc).__name__)
        finally:
            report['finished_at']=utcnow();write_json(directory/'job.json',report)
            with self.guard:self.active=None


def create_app(config=None):
    config=config or load()
    app=Flask(__name__,static_folder=str(WEB),static_url_path='/assets')
    app.config.update(MAX_CONTENT_LENGTH=32768,BRIEFING_CONFIG=config,TESTING=False)
    token=secrets.token_urlsafe(32);jobs=Jobs(config);app.extensions['briefing_jobs']=jobs
    @app.before_request
    def protect():
        host=urlsplit('http://'+request.host).hostname
        if host not in {'127.0.0.1','localhost','::1'}:abort(403)
        if request.headers.get('Sec-Fetch-Site')=='cross-site':abort(403)
        if request.method not in {'GET','HEAD','OPTIONS'}:
            if request.headers.get('Origin')!='http://'+request.host:abort(403)
            if not secrets.compare_digest(request.headers.get('X-Briefing-Token',''),token):abort(403)
    @app.after_request
    def headers(response):
        response.headers.update({'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
          'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
          'Cache-Control':'no-store'})
        return response
    @app.errorhandler(ValueError)
    def invalid(error):return jsonify(error=str(error)),400
    @app.errorhandler(404)
    def missing(error):return jsonify(error='This item or artifact is unavailable.'),404
    @app.errorhandler(403)
    def forbidden(error):return jsonify(error='Only requests from this local application are allowed.'),403
    @app.errorhandler(sqlite3.OperationalError)
    def database_error(error):return jsonify(error='The library is unavailable or busy. Try again shortly.'),503
    @app.teardown_request
    def close(error):
        if 'state' in g:g.state.db.close()
    def state():
        if 'state' not in g:g.state=ReadState(config['state'])
        return g.state
    def edition(identifier):
        return state().resolve(identifier,('editions',))[1]
    def artifact(value):
        if not value:abort(404)
        path=(ROOT/value).resolve()
        allowed=[config['exports'].resolve(),(ROOT/'exports').resolve()]
        if not any(path.is_relative_to(base) for base in allowed) or not path.is_file():abort(404)
        return path
    def text_file(value):return artifact(value).read_text()
    @contextmanager
    def writer():
        from .store import State
        s=State(config['state'])
        try:
            with s.locked():yield s
        finally:s.db.close()
    def usage():
        from .accounting import google_estimate
        if not config['ledger'].exists():return {'settled':'0','reserved':'0','limit':config['monthly_budget_usd']}
        db=sqlite3.connect('file:'+str(config['ledger'])+'?mode=ro',uri=True)
        try:
            month=utcnow()[:7]
            rows=db.execute('SELECT reserved,actual,status FROM reservations WHERE month=?',(month,)).fetchall()
            settled=str(sum((Decimal(r[1]) for r in rows if r[2]=='settled'),Decimal(0)))
            estimate=google_estimate(config,db,month,settled)
        finally:db.close()
        return {'settled':settled,
                'reserved':str(sum((Decimal(r[0]) for r in rows if r[2]!='settled'),Decimal(0))),
                'limit':config['monthly_budget_usd'],'month':month,**estimate}
    def selected_settings():
        current=read_json(ROOT/'config/briefing.json');audio=read_json(ROOT/'config/audio.json')
        return {k:current[k] for k in ('monthly_budget_usd','processing_start','timezone','generate_audio')},audio
    def automation_status():
        # The persisted daily marker can survive a killed process. Probe the
        # actual shared writer lock, also covering hourly checks and CLI work.
        busy=False
        try:
            with (config['state']/'writer.lock').open('r') as lock:
                try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:busy=True
                else:fcntl.flock(lock,fcntl.LOCK_UN)
        except FileNotFoundError:pass
        except OSError:return {'status':'unknown','running':False}
        return {'status':'running' if busy else 'queued' if jobs.active else 'idle','running':busy}
    @app.get('/')
    def index():return send_file(WEB/'index.html')
    @app.get('/api/bootstrap')
    def bootstrap():
        current,audio=selected_settings()
        editions=sorted(state().records('editions'),key=lambda e:(e['date'],e['revision']),reverse=True)
        return jsonify(token=token,today=datetime.now(ZoneInfo(config['timezone'])).date().isoformat(),
           editions=[dict({k:e[k] for k in ('id','date','revision','status','narration_word_count')},audio_version=e['outputs'].get('audio_file')) for e in editions],
           counts={kind:len(state().records(kind)) for kind in ('articles','topics','events')},
           usage=usage(),settings=current,audio=audio,automation=automation_status())
    @app.get('/api/editions/<identifier>')
    def get_edition(identifier):
        from .medium_view import medium_articles,without_medium_links
        e=edition(identifier);directory=artifact(e['outputs']['briefing_markdown']).parent
        report={'id':e['id'],'date':e['date'],'revision':e['revision'],'status':e['status'],
                'html':without_medium_links(safe_markdown(text_file(e['outputs']['briefing_markdown'])),state().records('articles')),
                'index_html':safe_markdown(text_file(e['outputs']['reading_index_markdown'])),
                'narration':display_text(text_file(e['outputs']['narration_text'])),
                'audio_url':None,'timing':None,'parts':[],'timing_error':None,
                'audio_version':e['outputs'].get('audio_file')}
        report['medium']=medium_articles(state(),e)
        report['notebook_url']=('/api/editions/'+identifier+'/notebook') if e['outputs'].get('narration_for_notebook_text') else None
        manifest=directory/'audio-manifest.json'
        if e['outputs'].get('audio_file') and manifest.exists():
            m=read_json(manifest)
            if m.get('status')=='complete' and m.get('audio_path')==e['outputs']['audio_file']:
                artifact(m['audio_path'])
                report.update(audio_url='/api/editions/'+identifier+'/audio',voice=m['voice'],voices=m.get('voices',[m['voice']]),narration_mode=m.get('narration_mode','single'),duration=m['duration_seconds'],audio_hash=m.get('audio_sha256'),provider=m.get('provider'),model=m.get('model'))
                try:report['timing']=audio_timing(m)
                except (ValueError,KeyError,OSError) as exc:report['timing_error']='Passage timing is unavailable for this recording.'
                report['parts']=[{'number':p['number'],'audio_url':f'/api/editions/{identifier}/audio?part={p["number"]}'} for p in m.get('parts',[])]
        return jsonify(report)
    @app.get('/api/editions/<identifier>/notebook')
    def get_notebook(identifier):
        e=edition(identifier);path=e['outputs'].get('narration_for_notebook_text')
        if not path:raise ValueError('No Notebook narration was exported for this edition.')
        return send_file(artifact(path),mimetype='text/plain',as_attachment=True,download_name='narration_for-notebook.txt')
    @app.get('/api/editions/<identifier>/audio')
    def get_audio(identifier):
        e=edition(identifier);path=e['outputs'].get('audio_file')
        if request.args.get('part'):
            m=read_json(artifact(e['outputs']['briefing_markdown']).parent/'audio-manifest.json')
            parts=[p for p in m['parts'] if str(p['number'])==request.args['part']]
            if not parts:abort(404)
            path=parts[0]['audio_path']
        return send_file(artifact(path),mimetype='audio/mpeg',conditional=True)
    @app.get('/api/library')
    def library():
        kind=request.args.get('kind','articles')
        if kind not in {'articles','topics'}:raise ValueError('Choose articles or topics.')
        rows=state().records(kind)
        if request.args.get('saved')=='1':rows=[r for r in rows if r['queue_state']=='saved']
        if request.args.get('category'):rows=[r for r in rows if r['category']==request.args['category']]
        if request.args.get('q'):
            q=request.args['q'].casefold();rows=[r for r in rows if q in json.dumps(r,ensure_ascii=False).casefold()]
        rows.sort(key=lambda r:r['updated_at'],reverse=True)
        return jsonify(articles=[{'id':r['id'],'title':r['title'],'category':r['category'],'genre':r.get('genre'),
             'queue_state':r['queue_state'],'scope':r['summary']['scope'] if r.get('summary') else 'topic' if kind=='topics' else 'title_only',
             'takeaway':r['summary']['takeaway'] if r.get('summary') else str(len(r['article_ids']))+' related reporting records.' if kind=='topics' else 'Title and source retained; reading notes unavailable.',
             'publisher':r.get('publisher_name'),'updated_at':r['updated_at']} for r in rows])
    @app.get('/api/records/<identifier>')
    def record(identifier):
        from .edition import render_article
        kind,r=state().resolve(identifier)
        notes=[n for n in state().records('notes') if identifier in n['target_ids']]
        markdown=render_article(r,state()) if kind=='articles' else '# '+r['title']+'\n\n'+r.get('description','')
        if kind=='topics':
            for member in r['article_ids']:
                article=state().resolve(member,('articles',))[1]
                markdown+='\n\n## ['+article['title']+'](articles/'+article['id']+'.md)\n\n'+(article['summary']['takeaway'] if article['summary'] else 'Title only.')
        return jsonify(kind=kind,record=r,html=safe_markdown(markdown),notes=notes)
    @app.post('/api/records/<identifier>')
    def edit_record(identifier):
        body=request.get_json();action=body.get('action')
        if action not in {'saved','inbox','dismissed','note','dive'}:raise ValueError('Choose a supported action.')
        text=body.get('text','').strip()
        if action in {'note','dive'} and not 1<=len(text)<=8000:raise ValueError('Enter text between 1 and 8,000 characters.')
        with writer() as s:
            if action=='dive':s.queue_dive(identifier,text)
            else:s.update_personal(identifier,action,text)
            s.dump()
        return jsonify(ok=True)
    @app.get('/api/events')
    def events():
        from .events import list_events,event_issues
        mode=request.args.get('mode','upcoming')
        rows=list_events(state(),upcoming=mode=='upcoming',recordings=mode=='recordings')
        return jsonify(events=[dict(r,issues=event_issues(r)) for r in rows])
    @app.get('/api/events/<identifier>/calendar')
    def calendar(identifier):
        from .events import calendar_text
        text=calendar_text(state().resolve(identifier,('events',))[1])
        return app.response_class(text,mimetype='text/calendar',headers={'Content-Disposition':'attachment; filename="event.ics"'})
    @app.get('/api/activity')
    def activity():
        reports=[]
        for folder,pattern in [('runs','*/report.json'),('automation','*.json'),('web-jobs','*/job.json'),('reading-retries','*/report.json')]:
            paths=sorted((config['state']/folder).glob(pattern),key=lambda p:p.stat().st_mtime,reverse=True)[:8]
            for path in paths:
                d=read_json(path);detail=d.get('briefing',d)
                status=d.get('status')
                if d.get('kind')=='rebuild' and status=='succeeded':
                    published=[e for e in state().records('editions') if e['date']==d.get('date') and
                               d.get('started_at','')<=e['created_at']<=d.get('finished_at','')]
                    if published and published[-1]['status']=='partial':status='partial'
                reports.append({'kind':d.get('kind','briefing'),'status':status,
                   'time':d.get('finished_at',d.get('created_at',d.get('started_at'))) or datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
                   'date':detail.get('date'),'errors':detail.get('errors',[]),'audio_error':d.get('audio_error'),
                   'completed':detail.get('completed_messages'),'selected':detail.get('selected_messages')})
        reports.sort(key=lambda r:r.get('time') or '',reverse=True)
        running=state().get('automation:daily')
        log=[]
        if jobs.active:
            path=config['state']/'web-jobs'/jobs.active/'output.log'
            if path.exists():log=path.read_text(errors='replace')[-12000:].splitlines()[-30:]
        pending=state().pending() if hasattr(state(),'pending') else [dict(status=r[0],error=r[1]) for r in state().db.execute("SELECT status,error FROM mail_work WHERE status!='completed'")]
        date=datetime.now(ZoneInfo(config['timezone'])).date().isoformat()
        editions=sorted([e for e in state().records('editions') if e['date']==date],key=lambda e:e['revision'])
        attempts=[read_json(p) for p in sorted((config['state']/'runs').glob('*/report.json'),key=lambda p:p.stat().st_mtime,reverse=True)]
        latest=next((r for r in attempts if r.get('date')==date),{})
        latest_edition=editions[-1] if editions else None
        source_run=latest.get('run_id')
        source_record=next((r for r in state().records('runs') if r['id']==source_run),None)
        selected_ids=source_record['selected_message_ids'] if source_record else []
        completed=sum(r[1]=='completed' for r in state().db.execute('SELECT id,status FROM mail_work') if r[0] in selected_ids)
        failed=any(e.startswith('Briefing assembly:') for e in latest.get('errors',[]))
        daily={'date':date,'state':('partial' if latest_edition['status']=='partial' else 'ready') if latest_edition else 'assembly_failed' if failed else 'not_created',
               'edition_id':latest_edition['id'] if latest_edition else None,'revision':latest_edition['revision'] if latest_edition else None,
               'selected_messages':len(selected_ids) if selected_ids else None,'completed_messages':completed if selected_ids else None,
               'unfinished_reading':len(selected_ids)-completed,'retry_run_id':source_run if selected_ids else None,
               'errors':latest.get('errors',[])}
        return jsonify(reports=reports,running=running,web_job=jobs.active,automation=automation_status(),briefing=daily,log=log,pending=pending,usage=usage())
    @app.get('/api/settings')
    def settings():
        from .auditions import VOICE_IDS
        current,audio=selected_settings()
        return jsonify(settings=current,audio=audio,voice_choices=[
            {'id':voice,'name':voice.split('-')[-1],'language':voice[:5]} for voice in VOICE_IDS])
    @app.post('/api/settings')
    def update_settings():
        from .google_audio import validate_profile
        body=request.get_json();current=read_json(ROOT/'config/briefing.json');audio=read_json(ROOT/'config/audio.json')
        if 'voice' in body:
            voice=str(body['voice']).strip()
            # A full voice ID includes its locale; save these as one profile so
            # switching between US and British voices reaches the right endpoint.
            match=re.fullmatch(r'(en-US|en-GB)-Chirp3-HD-[A-Z][a-z]+',voice)
            if match:audio['language_code']=match[1]
            audio['voice']=voice
            if 'narration_mode' not in body:audio['narration_mode']='single'
            validate_profile(audio)
        if 'narration_mode' in body:
            if body['narration_mode'] not in {'single','topic_cycle'}:raise ValueError('Choose single or topic_cycle narration.')
            audio['narration_mode']=body['narration_mode']
            if audio['narration_mode']=='topic_cycle':
                audio['language_code']='en-US';audio['voice']=audio['topic_voices'][0]
            validate_profile(audio)
        if 'generate_audio' in body:
            if not isinstance(body['generate_audio'],bool):raise ValueError('Audio setting must be true or false.')
            current['generate_audio']=body['generate_audio']
        if 'monthly_budget_usd' in body:
            try:budget=Decimal(str(body['monthly_budget_usd']))
            except InvalidOperation:raise ValueError('Enter a valid monthly budget.')
            if not budget.is_finite() or not 0<budget<=12:raise ValueError('Budget must be above zero and at most the approved $12 ceiling.')
            current['monthly_budget_usd']=str(budget.quantize(Decimal('.01')))
        # Changing the schedule requires unit reinstall; expose the existing time as
        # read-only rather than presenting an ineffective editable field.
        with writer():
            write_json(ROOT/'config/audio.json',audio);write_json(ROOT/'config/briefing.json',current)
        config['monthly_budget_usd']=current['monthly_budget_usd']
        return jsonify(ok=True)
    @app.post('/api/jobs')
    def new_job():
        body=request.get_json();kind=body.get('kind')
        if kind not in {'run','rebuild','retry_mail','audio','retry_audio','events','dive'}:raise ValueError('Unknown task.')
        e=edition(body['edition']) if kind in {'audio','retry_audio'} else None
        record=body.get('record');question=body.get('question','').strip()
        source_run=None;date=None
        if kind in {'rebuild','retry_mail'}:
            source_run=body.get('run','');uuid.UUID(source_run)
            state().resolve(source_run,('runs',))
            job_path=config['state']/'runs'/source_run/'job.json'
            if not job_path.is_file():raise ValueError('The saved email selection for this run is unavailable.')
            job=read_json(job_path);date=job['date']
            if not job.get('selected_message_ids'):raise ValueError('This run has no saved email selection to rebuild.')
        if kind=='dive':
            state().resolve(record,('articles','topics'))
            if not 1<=len(question)<=8000:raise ValueError('Enter a concrete research question.')
        # Existing lock is tested before queuing; the worker checks it again.
        with writer():pass
        return jsonify(jobs.submit(kind,e,record,question,source_run,date)),202
    from .auditions import register_routes
    register_routes(app,config)
    return app


def serve(config,port=8765):
    from waitress import serve as run
    print(f'Afternoon Briefing: http://127.0.0.1:{port}',flush=True)
    run(create_app(config),host='127.0.0.1',port=port,threads=6)


def service_text(config,port=8765):
    def quote(value):return json.dumps(str(value).replace('%','%%'))
    command=[ROOT/'.venv/bin/python','-m','briefing','--state',config['state'].relative_to(ROOT),'web','--port',port]
    return '\n'.join(['[Unit]','Description=Afternoon Briefing local browser interface','After=network.target','',
        '[Service]','Type=simple','WorkingDirectory='+str(ROOT).replace('%','%%'),
        'ExecStart='+' '.join(quote(v) for v in command),'Environment=PYTHONUNBUFFERED=1',
        'UMask=0077','NoNewPrivileges=true','MemoryMax=4G','Nice=5','Restart=on-failure',
        'RestartSec=3','TimeoutStopSec=30','','[Install]','WantedBy=default.target',''])


def install_service(config,port=8765):
    name='daily-briefing-web.service'
    source=private_dir(ROOT/'deployment/systemd')/name
    from briefing_access.storage import write_private
    write_private(source,service_text(config,port))
    subprocess.run(['systemd-analyze','--user','verify',str(source)],check=True,capture_output=True)
    target=Path.home()/'.config/systemd/user'/name
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        backup=private_dir(config['state']/'web-service-backups'/str(uuid.uuid4()))
        write_private(backup/name,target.read_bytes())
    write_private(target,source.read_bytes())
    subprocess.run(['systemctl','--user','daemon-reload'],check=True)
    subprocess.run(['systemctl','--user','enable',name],check=True)
    subprocess.run(['systemctl','--user','restart',name],check=True)
    print(f'Local interface enabled: http://127.0.0.1:{port}')
