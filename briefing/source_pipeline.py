"""Daily source capture, shared indexing and source-pack publication; zero LLM calls."""
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import uuid
from zoneinfo import ZoneInfo

from briefing_access.fetch import Reader
from briefing_access.storage import ROOT, private_dir, read_json, write_json, utcnow, file_sha256
from briefing_access.urls import direct_destination
from .collect import collect, store_message
from .source_capture import control_reason, import_plan, import_saved, import_bbg, capture_import, email_import
from .source_catalog import Catalog
from .source_pack import publish

VERSION='source-pipeline-1'


def options(config):
    result={**{'background_documents':3,'maximum_pack_words':200000,'maximum_pack_characters':1800000,
               'visual_companions':True,'start_date':'2026-11-10'},**config.get('source_library',{})}
    if not 0<=result['background_documents']<=20:raise ValueError('Background document limit must be between zero and twenty.')
    if result['maximum_pack_words']<1000 or result['maximum_pack_characters']<20000:
        raise ValueError('Source-pack bounds must allow at least 1,000 words and 20,000 characters.')
    return result


def open_catalog(config):
    return Catalog(config['state']/'source-library')


def make_plan(output,date,messages,sources,existing=None):
    plan=existing or {'version':VERSION,'edition_date':date,'created_at':utcnow(),'emails':[],'documents':[],
                     'excluded_controls':[],'followup_hints':[]}
    registry={s['id']:s for s in sources};known={e['id'] for e in plan['emails']}
    for message in messages:
        if message['id'] in known: continue
        n=read_json(ROOT/message['normalized_path']);key=f'E{len(plan["emails"])+1:02d}'
        plan['emails'].append({'key':key,'id':message['id'],'newsletter':registry[message['source_id']]['name'],
            'subject':message['subject'],'sent_at':message['sent_at'],'received_at':message['received_at'],'body_text':n['body_text'],
            'edition_date':date,'raw_path':message['raw_path'],'normalized_path':message['normalized_path'],'raw_sha256':message['raw_sha256']})
        groups={}
        for link in n['links']:
            reason=control_reason(link)
            if reason:
                plan['excluded_controls'].append({'email':key,'anchor':link['anchor_id'],'url':link['url'],'text':link['text'],'reason':reason});continue
            target=direct_destination(link.get('alternative',{}).get('url') or link['url'])[0]
            if target not in groups:
                doc={'id':f'D{len(plan["documents"])+1:03d}','email':key,'source_key':target,'aliases':[]};groups[target]=doc;plan['documents'].append(doc)
            groups[target]['aliases'].append(link)
        known.add(message['id'])
    write_json(output/'prepared.json',plan);return plan


def retrieve(output, retry=False, on_document=None):
    """Serial HTTP transport avoids the observed concurrent curl native crash."""
    plan=read_json(output/'prepared.json');reader=Reader(output/'access',timeout=12);folder=private_dir(output/'retrieval')
    errors=[]
    for doc in list(plan['documents']):
        path=folder/(doc['id']+'.json')
        old=read_json(path) if path.exists() else None
        if old and (not retry or old['capture']['status']!='fetch_failed'):
            if on_document:on_document(plan)
            continue
        alias=max(doc['aliases'],key=lambda a:len(a.get('heading_text') or a.get('text','')))
        alternative=copy.deepcopy(alias.get('alternative'))
        email=next(e for e in plan['emails'] if e['key']==doc['email'])
        if alternative: alternative['source_path']=email['raw_path']
        try:
            worker=Reader(output/'access',timeout=12,force=True) if retry and old else reader
            cap=worker.fetch(alias['url'],alternative=alternative,title=alias.get('heading_text') or alias.get('text') or None)
            followups=[]
            # Follow one explicit announcement/aggregation destination, not an
            # unbounded recursive website crawl or signup/action links.
            candidates=[r for r in cap.get('related_links',[]) if r.get('relation')=='announcement']
            host=__import__('urllib.parse',fromlist=['urlsplit']).urlsplit(cap.get('resolved_url') or alias['url']).hostname
            if host in {'x.com','twitter.com','www.x.com','news.ycombinator.com'} and cap.get('html_path'):
                from bs4 import BeautifulSoup
                from urllib.parse import urlsplit
                soup=BeautifulSoup((ROOT/cap['html_path']).read_text(),'html.parser')
                for a in soup.select('article a[href], .athing .titleline a[href]'):
                    url=a['href']
                    if url.startswith(('http://','https://')) and urlsplit(url).hostname not in {host,'x.com','twitter.com','t.co'}:
                        candidates.append({'url':url,'label':a.get_text(' ',strip=True)});break
            for c in candidates[:1]:
                if not control_reason({'url':c['url'],'text':c.get('label','')}):
                    followups.append({'url':c['url'],'basis':'Explicit linked source, one hop.','capture':reader.fetch(c['url'])})
            write_json(path,{'document':doc,'capture':cap,'followups':followups})
            print(doc['id']+' '+doc['email']+': '+cap['status'],flush=True)
        except Exception as exc:
            errors.append({'document':doc['id'],'error':type(exc).__name__+': '+str(exc)})
        if on_document:on_document(plan)
    report={'documents':len(read_json(output/'prepared.json')['documents']),'errors':errors,'model_calls':0}
    write_json(output/'retrieval-report.json',report);return report


def index_sources(catalog,state,config,include_saved=True):
    settings=options(config);report={}
    if include_saved:
        report['saved_captures']=import_saved(catalog,state)
        registry={s['id']:s['name'] for s in state.records('sources')}
        for m in state.records('messages'):
            stamp=m['received_at'] or m['sent_at'];date=datetime.fromisoformat(stamp).astimezone(ZoneInfo(config['timezone'])).date().isoformat()
            email_import(catalog,{'key':m['id'],'id':m['id'],'newsletter':registry[m['source_id']],'subject':m['subject'],
                'sent_at':m['sent_at'],'received_at':m['received_at'],'edition_date':date,'raw_path':m['raw_path'],
                'raw_sha256':m['raw_sha256'],'normalized_path':m['normalized_path']})
        # Phase-2 captures are original evidence too; never import review prose.
        count=0;errors=[]
        for path in (ROOT/'evaluation/private/phase2/access').glob('*.json'):
            try:
                cap=read_json(path)
                if isinstance(cap,dict) and cap.get('original_url') and cap.get('status') and cap.get('text_path'):
                    capture_import(catalog,cap,{'import':'phase2_original_capture','record_path':str(path.relative_to(ROOT))});count+=1
            except (OSError,ValueError,KeyError) as exc: errors.append({'path':str(path.relative_to(ROOT)),'error':str(exc)})
        report['phase2_captures']={'seen':count,'errors':errors}
    if settings.get('bbg_root'):
        report['bytebytego']=import_bbg(catalog,settings['bbg_root'],settings.get('bbg_mailbox'))
    catalog.export();return report


def current_bbg(catalog,config,date):
    earlier={r['target'] for r in catalog.rows('relations') if r['relation']=='included_in_pack' and r['source_id'].split(':',1)[0]<date}
    latest={d['latest_version_id'] for d in catalog.rows('documents')}
    return [v for v in catalog.rows('versions') if v['id'] in latest and v.get('provider')=='ByteByteGo'
            and options(config)['start_date']<=v.get('published_date','')[:10]<=date and v['id'] not in earlier]


def bbg_references(catalog,config,date,folder,fetch=False,retry=False):
    """Only this day's BBG references, one hop. Offline builds never fetch."""
    from briefing_access.storage import sha256
    versions=[];outcomes=[];reader=Reader(folder/'bbg-access',timeout=12) if fetch else None
    known={u:v for v in catalog.rows('versions') for u in v.get('urls',[]) if v.get('status') in {'full_text','excerpt_only'}}
    for source in current_bbg(catalog,config,date):
        for reference in source.get('references',[]):
            url=reference['url']
            if control_reason({'url':url,'text':reference.get('label','')}):continue
            saved=folder/'bbg-retrieval'/(sha256(url.encode())+'.json')
            record=read_json(saved) if saved.exists() else None
            if not record and url in known:
                v=known[url];versions.append(v)
                outcomes.append({'document':'BBG reference','source_id':v['document_id'],'version_id':v['id'],'status':v.get('status'),
                                 'parent_source':source['document_id'],'reused_library_capture':True});continue
            if fetch and (record is None or retry and record['status']=='fetch_failed'):
                try:
                    record=reader.fetch(url,title=reference.get('label'));write_json(saved,record)
                except Exception as exc:
                    outcomes.append({'document':'BBG reference','status':'missing_capture','url':url,
                                     'parent_source':source['document_id'],'error':type(exc).__name__+': '+str(exc)})
                    continue
            if record:
                v=capture_import(catalog,record,{'date':date,'newsletter':'ByteByteGo references','parent_source':source['document_id'],'reference_url':url})
                versions.append(v);catalog.relate(source['document_id'],'cites_source',v['document_id'],{'basis':'Explicit reference in original BBG email.'})
                outcomes.append({'document':'BBG reference','source_id':v['document_id'],'version_id':v['id'],'status':record['status'],
                                 'parent_source':source['document_id']})
            else:outcomes.append({'document':'BBG reference','status':'reference_not_captured','url':url,'parent_source':source['document_id'],
                                 'reason':'Offline build preserves the reference without fetching it. A normal daily run retrieves new BBG references.'})
    return versions,outcomes


def build(state,config,date,from_run=None,output=None,background=None,visuals=None):
    folder=state.directory/'source-packs'/date
    if not (folder/'prepared.json').exists():
        saved=None
        if from_run:
            job=read_json(state.directory/'runs'/from_run/'job.json')
            if job['date']!=date: raise ValueError('The saved run belongs to a different date.')
            saved=ROOT/job.get('source_directory',job.get('discovery_directory',''))
        elif (state.directory/'discovery'/date/'prepared.json').exists(): saved=state.directory/'discovery'/date
        if not saved or not (saved/'prepared.json').exists(): raise ValueError('No saved capture selection for this day; use run to collect it.')
        plan=read_json(saved/'prepared.json');private_dir(folder);write_json(folder/'prepared.json',plan)
        for path in (saved/'retrieval').glob('*.json'): write_json(folder/'retrieval'/path.name,read_json(path))
    catalog=open_catalog(config)
    try:
        with catalog.locked():
            imports=index_sources(catalog,state,config)
            return publish_saved(catalog,state,config,folder,date,imports,output,background,visuals)
    finally:catalog.close()


def publish_saved(catalog,state,config,folder,date,imports,output=None,background=None,visuals=None):
    plan,current,outcomes=import_plan(catalog,folder);settings=options(config)
    if background is not None:
        if not 0<=background<=20:raise ValueError('Background document limit must be between zero and twenty.')
        settings['background_documents']=background
    # New BBG entries join the day's current sources, without initial corpus flood.
    current.extend(current_bbg(catalog,config,date))
    references,reference_outcomes=bbg_references(catalog,config,date,folder)
    current.extend(references);outcomes.extend(reference_outcomes)
    current=list({v['id']:v for v in current}.values())
    result=publish(catalog,date,current,outcomes,plan,output or config['exports'],settings,imports,
                   settings['visual_companions'] if visuals is None else visuals)
    missing=[d for d in outcomes if d['status']=='missing_capture']
    state.set('source_pack:'+date,result)
    if not missing:
        with state.db:
            for email in plan['emails']:
                state.db.execute("UPDATE mail_work SET status='completed',error=NULL WHERE id=?",(email['id'],))
                state.set('source_pack:message:'+email['id'],date)
    catalog.export()
    return {'date':date,'status':'partial' if missing else 'succeeded','model_calls':0,'selected_messages':len(plan['emails']),
            'candidate_destinations':len(plan['documents']),'captured_sources':len(current),
            'retrieval_statuses':dict(__import__('collections').Counter(d['status'] for d in outcomes)),
            'errors':missing,'outputs':result,'imports':imports}


def pending_messages(state,config,date,exclude=()):
    """Eligible unprocessed newsletter mail, shared by readiness and capture."""
    excluded=set(exclude);rows=[]
    for message in state.records('messages'):
        day=datetime.fromisoformat(message['received_at'] or message['sent_at']).astimezone(ZoneInfo(config['timezone'])).date().isoformat()
        if (options(config)['start_date']<=day<=date and message['id'] not in excluded
                and not state.get('source_pack:message:'+message['id'])):
            rows.append(message)
    return sorted(rows,key=lambda message:message['received_at'] or message['sent_at'])


def run(state,config,**kwargs):
    from .browser import activity
    run_id=kwargs.get('resume') or str(uuid.uuid4())
    with activity(state,config,kwargs['date'],run_id) as progress:
        return _run(state,config,**kwargs,_run_id=run_id,progress=progress)


def _run(state,config,*,date,since=None,mailbox_path=None,eml_paths=None,max_messages=None,resume=None,retry=False,output_root=None,automatic=False,_run_id=None,progress=None):
    run_id=_run_id or resume or str(uuid.uuid4());directory=private_dir(state.directory/'runs'/run_id);folder=private_dir(state.directory/'source-packs'/date)
    settings=options(config);sources=read_json(ROOT/'config/sources.json')['sources'];errors=[];selected=[]
    if resume:
        job=read_json(directory/'job.json')
        if job.get('pipeline')!=VERSION or job['date']!=date: raise ValueError('Resume requires the matching source-pack run and date.')
    if eml_paths:selected=[store_message(state,p.read_bytes(),sources,run_id) for p in eml_paths]
    else: errors.extend(collect(state,config,run_id,since,mailbox_path)['errors'])
    existing=read_json(folder/'prepared.json') if (folder/'prepared.json').exists() else None
    if existing:selected=list(dict.fromkeys([e['id'] for e in existing['emails']]+selected))
    def incoming():
        return pending_messages(state,config,date,selected)
    candidates=[] if eml_paths else incoming()
    if max_messages:candidates=candidates[:max(0,max_messages-len(selected))]
    selected.extend(m['id'] for m in candidates)
    messages={m['id']:m for m in state.records('messages')}
    plan=make_plan(folder,date,[messages[i] for i in selected],sources,existing)
    write_json(directory/'job.json',{'run_id':run_id,'pipeline':VERSION,'date':date,'source_directory':str(folder.relative_to(ROOT)),
                                     'selected_message_ids':selected,'started_at':utcnow()})
    completed=0
    if progress:progress('Retrieving linked sources',selected_messages=len(selected),completed=0,total=len(plan['documents']))
    deadline=datetime.now(timezone.utc)+timedelta(minutes=config.get('late_arrival_extension_minutes',30));last_check=datetime.now(timezone.utc)
    def stragglers(current):
        nonlocal last_check,completed
        completed+=1
        if progress:progress('Retrieving linked sources',selected_messages=len(selected),completed=completed,total=len(current['documents']))
        now=datetime.now(timezone.utc)
        if eml_paths or now>=deadline or (now-last_check).total_seconds()<60:return
        last_check=now;errors.extend(collect(state,config,run_id,mailbox_path=mailbox_path)['errors']);new=incoming()
        if max_messages:new=new[:max(0,max_messages-len(selected))]
        if new:
            selected.extend(m['id'] for m in new);updated=make_plan(folder,date,new,sources,current)
            # Retrieve the appended batch in this same bounded job.
            current.update(updated)
    # One pass plus appended straggler batches; no idle wait until the deadline.
    processed=0
    while processed<len(plan['documents']):
        completed=0
        before=len(plan['documents']);errors.extend(retrieve(folder,retry,on_document=stragglers)['errors']);processed=before
        plan=read_json(folder/'prepared.json')
    catalog=open_catalog(config)
    try:
        with catalog.locked():
            if progress:progress('Indexing the shared source library')
            imports=index_sources(catalog,state,config)
            if progress:progress('Retrieving ByteByteGo references')
            _,reference_attempts=bbg_references(catalog,config,date,folder,fetch=True,retry=retry)
            if progress:progress('Publishing the source pack and diagram companions')
            report=publish_saved(catalog,state,config,folder,date,imports,output_root)
            errors.extend(r for r in reference_attempts if r['status']=='missing_capture')
    finally:catalog.close()
    report['run_id']=run_id;report['errors'].extend(errors)
    if errors:report['status']='partial'
    write_json(directory/'report.json',report)
    if report['status']=='succeeded':state.set('last_successful_processing',{'run_id':run_id,'finished_at':utcnow(),'pipeline':VERSION})
    return report,None
