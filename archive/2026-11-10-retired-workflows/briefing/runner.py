"""Sequential, resumable newsletter reading and bounded straggler admission."""
import copy
from datetime import datetime,timedelta,timezone
import json
import time
import uuid

from briefing_access.storage import ROOT,read_json,write_json,write_private,relative,utcnow,sha256,file_sha256
from briefing_access.urls import clean_url,direct_destination
from .collect import collect,store_message
from .inventory import prepare,SYSTEM,validate as validate_inventory,materialize,VERSION as INVENTORY_VERSION
from .reading import Sources,packet_for,summarize,to_library,generation,pending_article
from .edition import group_topics,compose,publish
from briefing_access.outcomes import diagnose,pipeline_failure

NEWS_FIRST={'AlphaSignal','TLDR','TLDR AI','Superhuman','The AI Report'}


def put_record(state,kind,record,checkpoint):
    bundle=state.export();bundle[kind]=[r for r in bundle.get(kind,[]) if r['id']!=record['id']]+[record]
    state.apply(bundle,checkpoint)


def identity_for(state,item,message,captures=None):
    if item['kind']=='event':
        for event in state.records('events'):
            if message['id'] in event['source_message_ids'] and (event['title'].casefold()==item['title'].casefold() or
                    set(item['anchor_ids'])&{e['locator'] for e in event['evidence']}):return event['id']
        return item['id']
    links={l['anchor_id']:l for l in message['links']}
    urls={clean_url(links[a]['url']) for a in item['anchor_ids']}
    for capture in captures or []:
        if capture.get('canonical_url'):
            row=state.db.execute('SELECT article_id FROM aliases WHERE url=?',(clean_url(capture['canonical_url']),)).fetchone()
            if row:return row[0]
    for article in state.records('articles'):
        if urls & {clean_url(u) for u in article['urls']['original']}:return article['id']
    return item['id']


def process_message(state,client,reader,message_id,source,run_id,retry=False,automatic=False):
    from .automation import eligible,record_attempt
    work=state.db.execute('SELECT * FROM mail_work WHERE id=?',(message_id,)).fetchone()
    message=read_json(ROOT/work['path']);records={m['id']:m for m in state.records('messages')};message_record=records[message_id]
    planned=state.db.execute('SELECT 1 FROM item_work WHERE message_id=?',(message_id,)).fetchone()
    if not planned:
        payload,schema=prepare(message,source)
        call_root=state.directory/'calls/inventory'/message_id
        if retry:call_root=call_root/('retry-'+run_id)
        inventory=client.call(SYSTEM,payload,schema,call_root,lambda r:validate_inventory(payload,r,message),8192)
        write_json(state.directory/'messages'/message_id/'inventory.json',{'prompt_version':INVENTORY_VERSION,'result':inventory})
        with state.db:
            for item in materialize(inventory):
                item['id']=str(uuid.uuid4());item['id']=identity_for(state,item,message);wid=str(uuid.uuid4())
                state.db.execute('INSERT INTO item_work VALUES (?,?,?,?,NULL)',(wid,message_id,json.dumps(item),'pending'))
    errors=[]
    tasks=state.db.execute('SELECT * FROM item_work WHERE message_id=? ORDER BY rowid',(message_id,)).fetchall()
    links={l['anchor_id']:l for l in message['links']}
    for row in tasks:
        item=json.loads(row['payload']);wid=row['id']
        if row['status'] in {'completed','omitted'}:continue
        if automatic and not eligible(state,'item',wid,client.config):continue
        if item['action']=='omit':
            with state.db:state.db.execute("UPDATE item_work SET status='omitted',error=NULL WHERE id=?",(wid,))
            continue
        print('  READ',item['title'],flush=True)
        captures=[]
        try:
            selected=list(dict.fromkeys(item['read_anchor_ids']))
            for anchor in selected:
                link=links[anchor]
                headline=link.get('heading_text') or next((links[a]['heading_text'] for a in item['anchor_ids'] if links[a].get('heading_text')),None) or item['title']
                alternative=copy.deepcopy(link.get('alternative'))
                if alternative and alternative.get('record_id')==message_id and alternative.get('source_sha256')==message_record['raw_sha256']:
                    alternative['source_path']=message_record['raw_path']
                capture=reader.fetch(link['url'],headline,alternative,retry=retry and row['status']=='partial')
                captures.append(capture)
            item['id']=identity_for(state,item,message,captures)
            with state.db:state.db.execute('UPDATE item_work SET payload=? WHERE id=?',(json.dumps(item),wid))
            existing=next((a for a in state.records('articles') if a['id']==item['id']),None)
            unchanged=(existing and existing['reading_state']=='completed' and captures and
                any(c.get('text_sha256')==existing['retrieval']['snapshot_sha256'] for c in captures if c.get('text_sha256')))
            if unchanged:
                record=copy.deepcopy(existing)
                record['discovery'] += [{'record_id':message_id,'source_id':source['id'],'locator':a} for a in item['anchor_ids']]
                record['discovery']=[v for i,v in enumerate(record['discovery']) if v not in record['discovery'][:i]]
                put_record(state,'articles',record,run_id+':reuse:'+wid)
            else:
                packet=packet_for(message,source,item,captures)
                if not existing and item['kind']!='event':
                    placeholder=pending_article(message_record,message,source,item,captures,packet)
                    put_record(state,'articles',placeholder,run_id+':discovered:'+wid)
                call_root=state.directory/'calls/reading'/wid
                if retry:call_root=call_root/('retry-'+run_id)
                note=summarize(client,packet,call_root)
                kind,record=to_library(message_record,message,source,item,captures,packet,note,generation(client,packet))
                if kind=='events':
                    prior_event=next((e for e in state.records('events') if e['id']==record['id']),None)
                    if prior_event:
                        for field in ['registration_url','recording_url','original_schedule_text','source_timezone','starts_at','ends_at']:
                            if not record[field] and prior_event[field]:record[field]=prior_event[field]
                        if prior_event['schedule_status']=='confirmed' and record['starts_at']==prior_event['starts_at']:
                            record['schedule_status']='confirmed'
                bundle=state.export();bundle[kind]=[r for r in bundle.get(kind,[]) if r['id']!=record['id']]+[record]
                actual=item['id']
                abstract=packet['documents'][0]['text'] if packet['reading_scope']=='abstract' else None
                pdfs=list(dict.fromkeys(l['url'] for c in captures for l in c.get('related_links',[]) if l.get('relation')=='pdf'))
                depth={'item_id':actual,'reading_scope':packet['reading_scope'],'accepted_access_records':captures,
                    'pdf_urls':pdfs,'abstract_text':abstract,'model_record':note,'generation':generation(client,packet),
                    'packet_sha256':sha256(json.dumps(packet,sort_keys=True).encode()),
                    'access_outcomes':[diagnose(c) for c in captures]}
                source_failures=any(c['status']=='fetch_failed' and diagnose(c)['retryable'] for c in captures)
                state.commit_item(bundle,run_id+':item:'+wid,depth,wid,item,
                    'partial' if source_failures else 'completed',
                    'Source fetch failed; newsletter-only notes retained.' if source_failures else None)
            failures=[c for c in captures if c['status']=='fetch_failed' and diagnose(c)['retryable']]
            status='partial' if failures else 'completed'
            error='Transient source retrieval failed; scoped newsletter notes retained.' if failures else None
            with state.db:state.db.execute('UPDATE item_work SET status=?,error=? WHERE id=?',(status,error,wid))
            record_attempt(state,'item',wid,not failures,client.config,failure=diagnose(failures[0]) if failures else None)
        except Exception as exc:
            error=type(exc).__name__+': '+str(exc)
            with state.db:state.db.execute("UPDATE item_work SET status='failed',error=? WHERE id=?",(error,wid))
            record_attempt(state,'item',wid,False,client.config,failure=pipeline_failure(exc))
    # Preserve existing partial errors even when they were previously processed.
    unfinished=state.db.execute("SELECT id,payload,error FROM item_work WHERE message_id=? AND status NOT IN ('completed','omitted')",(message_id,)).fetchall()
    errors=[]
    for row in unfinished:
        title=json.loads(row['payload'])['title'];error=row['error'] or 'Unfinished reading task.'
        errors.append(error if error.startswith(title+': ') else title+': '+error)
    errors=list(dict.fromkeys(errors))
    status='partial' if unfinished else 'completed'
    message_record=next(m for m in state.records('messages') if m['id']==message_id)
    message_record['state']=status;message_record['updated_at']=utcnow()
    put_record(state,'messages',message_record,run_id+':message:'+message_id)
    with state.db:state.db.execute('UPDATE mail_work SET status=?,error=?,run_id=? WHERE id=?',(status,'; '.join(errors) or None,run_id,message_id))
    return errors


def execute(state,client,config,*,date,since=None,mailbox_path=None,eml_paths=None,max_messages=None,resume=None,retry=False,output_root=None,automatic=False):
    if config.get('pipeline')=='discovery':
        from .discovery import execute as discovery_execute
        return discovery_execute(state,client,config,date=date,since=since,mailbox_path=mailbox_path,eml_paths=eml_paths,
            max_messages=max_messages,resume=resume,retry=retry,output_root=output_root,automatic=automatic)
    if resume:
        uuid.UUID(resume);job=read_json(state.directory/'runs'/resume/'job.json');run_id=resume
        if job['date']!=date:raise ValueError('Resume date differs from the original edition date.')
    else:run_id=str(uuid.uuid4());job={'run_id':run_id,'date':date,'started_at':utcnow(),'selected_message_ids':[],'errors':[]}
    previous=sorted([e for e in state.records('editions') if e['date']==date],key=lambda e:e['revision'])
    previous_edition=previous[-1] if previous else None
    if previous_edition:
        prior=next((r for r in state.records('runs') if r['id']==previous_edition['run_id']),None)
        if prior:job['selected_message_ids']=list(dict.fromkeys(job['selected_message_ids']+prior['selected_message_ids']))
    client.run_id=run_id
    run_dir=state.directory/'runs'/run_id
    code_files=sorted((ROOT/'briefing').glob('*.py'))+sorted((ROOT/'briefing_access').glob('*.py'))
    code_files += [ROOT/'briefing_eval'/name for name in ['baseline.py','contract.py','library.py','store.py','editorial.py']]
    code_files += sorted((ROOT/'schemas').glob('*.json'))+[ROOT/'config/sources.json',ROOT/'config/reading-rules.json']
    fingerprint=sha256(json.dumps({k:str(v) for k,v in config.items()},sort_keys=True).encode()+b''.join(p.read_bytes() for p in code_files))
    if resume and job.get('pipeline_sha256')!=fingerprint:raise ValueError('Code/config changed since the interrupted run; start a new run, reusing completed library work.')
    job['pipeline_sha256']=fingerprint;write_json(run_dir/'job.json',job)
    if not resume:
        for path in code_files:write_private(run_dir/'source-files'/path.relative_to(ROOT),path.read_bytes())
        write_json(run_dir/'configuration.json',{k:str(v) if not isinstance(v,(str,int,float,bool,list,dict,type(None))) else v for k,v in config.items()})
    sources=read_json(ROOT/'config/sources.json')['sources'];registry={s['id']:s for s in sources};reader=Sources(state)
    live=not eml_paths;errors=[];attempted=set();deadline=None;limit_reached=False
    allowed_eml_ids=None
    if eml_paths:
        allowed_eml_ids={store_message(state,path.read_bytes(),sources,run_id) for path in eml_paths}
    else:
        collection=collect(state,config,run_id,since,mailbox_path);errors += [e['error'] for e in collection['errors']]
    interrupted=False
    try:
        while True:
            messages={m['id']:m for m in state.records('messages')}
            pending=[p for p in state.pending() if p['id'] not in attempted]
            if automatic:
                from .automation import eligible
                pending=[p for p in pending if eligible(state,'mail',p['id'],config)]
            if allowed_eml_ids is not None:pending=[p for p in pending if p['id'] in allowed_eml_ids]
            pending.sort(key=lambda p:(registry[messages[p['id']]['source_id']]['name'] not in NEWS_FIRST,messages[p['id']]['sent_at']))
            if not pending:
                if not live:break
                if deadline is None:deadline=datetime.now(timezone.utc)+timedelta(minutes=config['late_arrival_extension_minutes'])
                collection=collect(state,config,run_id,mailbox_path=mailbox_path)
                errors += [e['error'] for e in collection['errors']]
                pending=[p for p in state.pending() if p['id'] not in attempted]
                if automatic:pending=[p for p in pending if eligible(state,'mail',p['id'],config)]
                if not pending or datetime.now(timezone.utc)>=deadline:break
                continue
            if max_messages is not None and len(attempted)>=max_messages:limit_reached=True;break
            if deadline and datetime.now(timezone.utc)>=deadline:break
            row=pending[0];identifier=row['id'];attempted.add(identifier)
            if identifier not in job['selected_message_ids']:job['selected_message_ids'].append(identifier)
            write_json(run_dir/'job.json',job)
            message=messages[identifier];source=registry[message['source_id']]
            print('NEWSLETTER',source['name'],message['subject'],flush=True)
            failure=None
            try:errors+=process_message(state,client,reader,identifier,source,run_id,retry,automatic)
            except Exception as exc:
                error=type(exc).__name__+': '+str(exc);errors.append(message['subject']+': '+error)
                with state.db:state.db.execute("UPDATE mail_work SET status='failed',error=?,run_id=? WHERE id=?",(error,run_id,identifier))
                message['state']='failed';put_record(state,'messages',message,run_id+':failure:'+identifier)
                failure=pipeline_failure(exc)
            if automatic:
                from .automation import record_attempt
                status=state.db.execute('SELECT status FROM mail_work WHERE id=?',(identifier,)).fetchone()[0]
                if status!='completed' and failure is None:
                    held=[state.get('retry:item:'+r[0]) or {} for r in state.db.execute("SELECT id FROM item_work WHERE message_id=? AND status NOT IN ('completed','omitted')",(identifier,))]
                    if held and all(h.get('retryable') is False for h in held):failure=held[0]['failure']
                record_attempt(state,'mail',identifier,status=='completed',config,failure=failure)
            if live:
                collection=collect(state,config,run_id,mailbox_path=mailbox_path)
                errors += [e['error'] for e in collection['errors']]
    except KeyboardInterrupt:interrupted=True;errors.append('Interrupted by the user; completed items and source evidence are retained.')
    selected=job['selected_message_ids'];messages={m['id']:m for m in state.records('messages')}
    completed=[i for i in selected if messages[i]['state']=='completed']
    if limit_reached:errors.append('Message limit reached; remaining mail stays queued for the next run.')
    state_bundle=state.export();articles=[a for a in state_bundle.get('articles',[]) if any(d['record_id'] in selected for d in a['discovery'])]
    events=[e for e in state_bundle.get('events',[]) if set(e['source_message_ids'])&set(selected)]
    final_status='succeeded' if not errors and len(completed)==len(selected) else 'partial'
    run={'id':run_id,'created_at':job['started_at'],'updated_at':utcnow(),'stage':'briefing','status':final_status,
        'selected_message_ids':selected,'completed_message_ids':completed,'started_at':job['started_at'],'finished_at':utcnow(),
        'engine':'cloud','provider':'openai_api','model':config['model'],'prompt_version':'phase4-v4','policy_version':'1.0.0',
        'errors':list(dict.fromkeys(errors)),'elapsed_seconds':(datetime.now(timezone.utc)-datetime.fromisoformat(job['started_at'])).total_seconds(),
        'input_tokens':None,'output_tokens':None,'cost_usd':None}
    report={'run_id':run_id,'date':date,'status':final_status,'errors':run['errors'],'selected_messages':len(selected),
        'completed_messages':len(completed),'articles':len(articles),'events':len(events),'interrupted':interrupted,
        'mailbox_checks_enabled':live,'late_arrival_deadline':deadline.isoformat() if deadline else None,'remaining_mail':len(state.pending())}
    from .retrieval_report import retrieval_report
    report['retrieval']=retrieval_report(state,set(selected))
    report['retry_holds']=[{'message_id':p['id'],'subject':messages[p['id']]['subject'],**hold}
        for p in state.pending() for hold in [state.get('retry:mail:'+p['id']) or {}] if hold.get('manual_review_required')]
    edition=None
    try:
        if not interrupted and not attempted and previous_edition and not errors:
            edition=previous_edition;report['unchanged_edition']=True
            run.update(input_tokens=0,output_tokens=0,cost_usd=0)
            put_record(state,'runs',run,run_id+':unchanged')
        elif not interrupted:
            group_topics(state,client,[a for a in articles if a['summary']],run_id)
            result,payload=compose(state,client,date,articles,events)
            # Count only newly charged calls owned by this run, including calls
            # from an interrupted invocation. Cached results are not charged twice.
            metrics=[read_json(p) for p in (state.directory/'calls').rglob('metrics.json')]
            metrics=[m for m in metrics if m.get('run_id')==run_id]
            run.update(input_tokens=sum(m['input_tokens'] for m in metrics),output_tokens=sum(m['output_tokens'] for m in metrics),
                cost_usd=sum(float(m['cost_usd']) for m in metrics),finished_at=utcnow(),updated_at=utcnow(),
                elapsed_seconds=(datetime.now(timezone.utc)-datetime.fromisoformat(job['started_at'])).total_seconds())
            edition=publish(state,client,run,date,articles,events,report,result,payload,output_root or config['exports'])
    except Exception as exc:
        error='Briefing assembly: '+type(exc).__name__+': '+str(exc);report['errors'].append(error);report['status']='partial'
        run['status']='partial';run['errors']=report['errors'];put_record(state,'runs',run,run_id+':assembly-failed')
    if interrupted:put_record(state,'runs',run,run_id+':interrupted')
    job.update(finished_at=utcnow(),status=report['status']);write_json(run_dir/'job.json',job)
    report['edition_id']=edition['id'] if edition else None;report['usage']=client.usage()
    write_json(run_dir/'report.json',report);state.dump()
    if report['status']=='succeeded':state.set('last_successful_processing',{'run_id':run_id,'finished_at':utcnow()})
    return report,edition
