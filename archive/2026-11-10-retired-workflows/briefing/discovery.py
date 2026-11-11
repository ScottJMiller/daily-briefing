"""Production discovery pipeline: retrieve, read, remember, edit, review, publish."""
import copy
from datetime import datetime,timedelta,timezone
import json
import shutil
import uuid
from zoneinfo import ZoneInfo

from briefing_access.storage import ROOT,read_json,write_json,write_private,private_dir,relative,utcnow,file_sha256,sha256
from . import discovery_trial as core
from .collect import collect,store_message
from .discovery_review import final_review,require_current_review
from .reading import to_library,generation
from .presentation import write_presentations

VERSION='discovery-production-1'


def make_plan(output,date,messages,sources,existing=None):
    plan=existing or {'version':VERSION,'preparation_version':core.PREPARATION_VERSION,'edition_date':date,
        'source_run':None,'production':True,'requires_final_editorial_pass':True,'created_at':utcnow(),
        'emails':[],'documents':[],'excluded_controls':[],'followup_hints':[],'original_annotations_sha256':{}}
    if plan['edition_date']!=date:raise ValueError('Discovery work belongs to another edition date.')
    registry={s['id']:s for s in sources};known={e['id'] for e in plan['emails']}
    for message in messages:
        if message['id'] in known:continue
        for kind in ['raw','normalized']:
            if file_sha256(ROOT/message[kind+'_path'])!=message[kind+'_sha256']:raise ValueError('Stored email evidence changed.')
        n=read_json(ROOT/message['normalized_path']);key=f'E{len(plan["emails"])+1:02d}'
        plan['emails'].append({'key':key,'id':message['id'],'newsletter':registry[message['source_id']]['name'],
            'subject':message['subject'],'sent_at':message['sent_at'],'received_at':message['received_at'],
            'body_text':n['body_text'],'edition_date':date,'raw_path':message['raw_path'],
            'normalized_path':message['normalized_path'],'raw_sha256':message['raw_sha256']})
        groups={}
        for link in n['links']:
            reason=core.control_reason(link)
            if reason:
                plan['excluded_controls'].append({'email':key,'anchor':link['anchor_id'],'url':link['url'],'text':link['text'],'reason':reason});continue
            identity=core.source_key(link.get('alternative',{}).get('url') or link['url'])
            if identity not in groups:
                doc={'id':f'D{len(plan["documents"])+1:03d}','email':key,'source_key':identity,'aliases':[]}
                groups[identity]=doc;plan['documents'].append(doc)
            groups[identity]['aliases'].append(link)
        known.add(message['id'])
    write_json(output/'prepared.json',plan);return plan


def store_readings(state,client,output,run_id):
    plan=read_json(output/'prepared.json');items=read_json(output/'items.json')
    registry={s['id']:s for s in state.records('sources')};messages={m['id']:m for m in state.records('messages')}
    email_map={e['key']:e for e in plan['emails']};bundle=state.export();additions={'articles':[],'events':[]};depths=[]
    for row in items:
        email=email_map[row['email']];record=messages[email['id']];message=read_json(ROOT/record['normalized_path']);source=registry[record['source_id']]
        captures=[];anchors=[]
        for identifier in row['document_ids']:
            if identifier=='EMAIL':continue
            doc=next(d for d in plan['documents'] if d['id']==identifier);anchors.extend(a['anchor_id'] for a in doc['aliases'])
            saved=read_json(output/'retrieval'/(identifier+'.json'));captures.extend([saved['capture'],*[f['capture'] for f in saved['followups']]])
        selected=next((c for c in captures if c.get('text_path') and c['status'] in {'full_text','excerpt_only'}),None)
        scope=('title_only' if not row['summary'] else ('abstract' if selected.get('content_scope')=='abstract' else 'video_description' if selected.get('content_scope')=='video_description' else 'full_text' if selected['status']=='full_text' else 'excerpt') if selected else 'newsletter_only')
        kind='event' if row['kind']=='event' else 'article'
        item={'id':row['id'],'title':row['title'],'kind':kind,'anchor_ids':list(dict.fromkeys(anchors)),'embedded_complete':False}
        note={'title':row['title'],'category':None,'sponsorship':row['sponsorship'] if row['sponsorship'] in {'declared','not_declared','unknown'} else 'unknown',
            'takeaway':row['summary'] or row['title'],'findings':[],'practical_value':[],'limitations':[]}
        if kind=='event':
            e=row['event'];mode=e['mode'].replace('-','_').lower();mode=mode if mode in {'live','on_demand'} else 'live' if e['starts_at'] else 'unknown'
            note['event']={'attendance_mode':mode,'recording_availability':'public' if mode=='on_demand' else 'unknown',
                'original_schedule':e['original_schedule'],'source_timezone':e['timezone'],'starts_at':e['starts_at'],'ends_at':e['ends_at'],
                'schedule_status':'email_only' if e['original_schedule'] else 'unknown'}
        packet={'reading_scope':scope,'item_id':row['id'],'summary':row['summary'],'document_ids':row['document_ids']}
        gen=generation(client,packet,VERSION)
        record_kind,value=to_library(record,message,source,item,captures,packet,note,gen)
        if record_kind=='articles':
            value['genre']=row['genre'] or 'Unclassified'
            if value['summary'] and value['retrieval']['status']=='full_text':value['reading_state']='completed'
            value['relevance']['reason']='Retained by the discovery pipeline; free genre: '+value['genre']+'. Narration selection is recorded separately.'
        additions[record_kind].append(value)
        depths.append({'item_id':row['id'],'reading_scope':scope,'accepted_access_records':captures,
            'pdf_urls':list(dict.fromkeys(l['url'] for c in captures for l in c.get('related_links',[]) if l.get('relation')=='pdf')),
            'abstract_text':(ROOT/selected['text_path']).read_text() if scope=='abstract' else None,
            'model_record':copy.deepcopy(row),'generation':gen,'packet_sha256':sha256(json.dumps(packet,sort_keys=True).encode())})
    for kind,rows in additions.items():
        ids={r['id'] for r in rows};bundle[kind]=[r for r in bundle.get(kind,[]) if r['id'] not in ids]+rows
    remap=state.apply(bundle,run_id+':discovery-readings')
    with state.db:
        for depth in depths:
            original=depth['item_id'];depth['item_id']=remap.get(original,original)
            state.db.execute('INSERT OR REPLACE INTO depth VALUES (?,?)',(depth['item_id'],json.dumps(depth)))
            state.db.execute('INSERT INTO depth_history VALUES (?,?,?)',(str(uuid.uuid4()),depth['item_id'],json.dumps(depth)))
        for email in plan['emails']:
            mid=email['id'];state.db.execute("UPDATE mail_work SET status='completed',error=NULL,run_id=? WHERE id=?",(run_id,mid))
            old=messages[mid];old.update(state='completed',updated_at=utcnow())
            state.db.execute("UPDATE records SET payload=? WHERE id=?",(json.dumps(old),mid))
    write_json(output/'library-map.json',remap);state.dump();return remap


def publish(state,client,output,run,report,output_root):
    from .history import publication_packet
    from .edition import render_article
    from .audio import NOTEBOOK_INSTRUCTIONS
    require_current_review(output)
    result=read_json(output/'editor.json');items=read_json(output/'items.json');mapping=read_json(output/'library-map.json');now=utcnow();date=report['date']
    revision=max((e['revision'] for e in state.records('editions') if e['date']==date),default=0)+1
    directory=output_root/date/('revision-'+str(revision))
    while directory.exists():revision+=1;directory=output_root/date/('revision-'+str(revision))
    private_dir(directory);identifier=str(uuid.uuid4())
    for name in ['daily-sources.md','document-accounting.md','resources.md','coverage.md','narration-draft.txt','editorial-comparison.md',
                 'final-editorial.json','final-editorial-state.json','editor.json','editor-draft.json','prepared.json','items.json','library-map.json',
                 'editor-accounting-repair.json','editor-initial-response.json']:
        if (output/name).exists():write_private(directory/name,(output/name).read_bytes())
    # Source documents retain their original relative link base: use explicit
    # links to immutable work artifacts rather than copying broken relative URLs.
    for name in ['daily-sources.md','document-accounting.md','resources.md','coverage.md','editorial-comparison.md']:
        import os,re
        text=(output/name).read_text()
        def rebase(match):
            from urllib.parse import unquote,quote,urlsplit
            url=match[1]
            if urlsplit(url).scheme or url.startswith(('#','<')):return match[0]
            return ']('+quote(os.path.relpath(output/unquote(url),directory),safe='/._-:')+')'
        write_private(directory/name,re.sub(r'\]\(([^\s)]+)\)',rebase,text))
    paragraphs=result['paragraphs'];narration=write_presentations(directory,paragraphs)
    articles={a['id']:a for a in state.records('articles')};events={e['id']:e for e in state.records('events')}
    used={mapping.get(i,i) for p in paragraphs for i in p['item_ids']}
    lines=['# Afternoon Briefing — '+date,''];index=['# Complete reading index — '+date,'',
        '[Complete daily summaries and provenance](daily-sources.md) · [Coverage decisions](coverage.md) · [Automatic editorial changes](editorial-comparison.md)','']
    last=None
    for p in paragraphs:
        if p['kind'] in {'greeting','signoff'}:continue
        if p['topic']!=last:lines+=['## '+p['topic'],''];last=p['topic']
        from .narration import display_text
        lines += [display_text(p['text']),'']
        ids=list(dict.fromkeys(mapping.get(i,i) for i in p['item_ids']))
        lines += ['Sources: '+', '.join('['+(articles.get(i) or events.get(i))['title']+'](articles/'+i+'.md)' if i in articles else (events[i]['title'] if i in events else i) for i in ids),'']
    discovered={mapping.get(r['id'],r['id']) for r in items}
    for i in sorted(discovered):
        if i in articles:
            a=articles[i];write_private(directory/'articles'/(i+'.md'),render_article(a,state));index+=['- ['+a['title']+'](articles/'+i+'.md) — '+a.get('genre',a['category'] or 'Unclassified')+' · '+a['retrieval']['status']]
        elif i in events:index+=['- Event: '+events[i]['title']]
    index+=['','[Notebook narration — no greeting, sign-off, events or pause tags](narration_for-notebook.txt)','']
    write_private(directory/'briefing.md','\n'.join(lines)+'\n');write_private(directory/'reading-index.md','\n'.join(index)+'\n')
    write_private(directory/'audio-instructions.txt',NOTEBOOK_INSTRUCTIONS+'\n')
    write_private(directory/'saved-queue.md','# Saved queue\n\n'+'\n'.join('- '+r['title'] for kind in ['articles','topics','events'] for r in state.records(kind) if r.get('queue_state',r.get('intent'))=='saved')+'\n')
    outputs={'briefing_markdown':relative(directory/'briefing.md'),'reading_index_markdown':relative(directory/'reading-index.md'),
        'narration_text':relative(directory/'narration.txt'),'narration_for_notebook_text':relative(directory/'narration_for-notebook.txt'),
        'audio_instructions_text':relative(directory/'audio-instructions.txt'),'audio_file':None}
    edition={'id':identifier,'created_at':now,'updated_at':now,'date':date,'timezone':'America/New_York','revision':revision,
        'status':'published','run_id':run['id'],'sections':[{'category':'news','item_ids':sorted(used&set(articles))}],
        'event_ids':sorted(used&set(events)),'outputs':outputs,'narration_word_count':len(__import__('briefing.narration',fromlist=['display_text']).display_text(narration).split()),
        'generation':generation(client,{'items_sha256':file_sha256(output/'items.json'),'editor_sha256':file_sha256(output/'editor.json')},VERSION)}
    old=read_json(output/'history.json');decisions=[];seen=set()
    for d in old['decisions']:
        mid=mapping.get(d['source_id'],d['source_id'])
        if mid not in seen:decisions.append({**d,'source_id':mid});seen.add(mid)
    history_result={'sections':[{'paragraphs':[{'text':p['text'],'source_ids':list(dict.fromkeys(mapping.get(i,i) for i in p['item_ids']))} for p in paragraphs if p['item_ids']]}]}
    history=publication_packet(edition,history_result,list(articles.values()),{'decisions':decisions},'\n'.join(lines),narration)
    write_json(directory/'story-history.json',history)
    bundle=state.export();bundle['runs']=[r for r in bundle.get('runs',[]) if r['id']!=run['id']]+[run];bundle.setdefault('editions',[]).append(edition)
    state.commit_edition(bundle,run['id']+':discovery-edition',history);state.dump()
    write_json(directory/'library.json',state.export());report['edition_id']=identifier
    write_json(directory/'run-report.json',report);return edition


def execute(state,client,config,*,date,since=None,mailbox_path=None,eml_paths=None,max_messages=None,resume=None,retry=False,output_root=None,automatic=False,selected_ids=None,collect_new=True):
    started=utcnow();run_id=resume or str(uuid.uuid4());client.run_id=run_id
    run_dir=private_dir(state.directory/'runs'/run_id);sources=read_json(ROOT/'config/sources.json')['sources']
    output=state.directory/'discovery'/date
    if resume:
        saved=read_json(run_dir/'job.json')
        if saved['date']!=date or saved.get('pipeline')!=VERSION:raise ValueError('Resume requires the matching discovery run and date.')
        started=saved['started_at'];selected_ids=saved['selected_message_ids'];output=ROOT/saved['discovery_directory']
    if eml_paths:selected_ids=[store_message(state,p.read_bytes(),sources,run_id) for p in eml_paths];collect_new=False
    errors=[]
    if collect_new:
        collection=collect(state,config,run_id,since,mailbox_path);errors.extend(e['error'] for e in collection['errors'])
    floor=config.get('discovery_start_date',date)
    state.set('discovery_cutover',floor)
    def eligible_messages():
        messages=state.records('messages');pending={r['id'] for r in state.pending()}
        def day(m):return datetime.fromisoformat(m['received_at'] or m['sent_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()
        return sorted([m for m in messages if m['id'] in pending and floor<=day(m)<=date],key=lambda m:m['received_at'] or m['sent_at'])
    prior_plan=read_json(output/'prepared.json') if (output/'prepared.json').exists() else None
    records={m['id']:m for m in state.records('messages')}
    selected=list(selected_ids) if selected_ids is not None else [e['id'] for e in prior_plan['emails']] if prior_plan else []
    incoming=eligible_messages() if collect_new else []
    selected=list(dict.fromkeys(selected+[m['id'] for m in incoming]))
    previous=[e for e in state.records('editions') if e['date']==date and e.get('generation',{}).get('prompt_version')==VERSION]
    if not incoming and previous and selected_ids is None and not resume:
        return {'run_id':run_id,'date':date,'status':'succeeded','errors':[],'selected_messages':len(selected),'unchanged_edition':True},max(previous,key=lambda e:e['revision'])
    if max_messages:selected=selected[:max_messages]
    if not selected:
        previous=[e for e in state.records('editions') if e['date']==date]
        return {'run_id':run_id,'date':date,'status':'succeeded','errors':[],'selected_messages':0,'unchanged_edition':True},max(previous,key=lambda e:e['revision']) if previous else None
    private_dir(output)
    # A saved selection is rebuilt without admitting unrelated messages.
    if prior_plan and not set(e['id'] for e in prior_plan['emails'])<=set(selected):
        output=private_dir(state.directory/'discovery'/(date+'-'+sha256('|'.join(selected).encode())[:10]));prior_plan=None
    plan=make_plan(output,date,[records[i] for i in selected],sources,prior_plan)
    job={'run_id':run_id,'pipeline':VERSION,'date':date,'started_at':started,'selected_message_ids':selected,'discovery_directory':relative(output)}
    write_json(run_dir/'job.json',job)
    report={'run_id':run_id,'date':date,'pipeline':VERSION,'status':'running','errors':errors,'selected_messages':len(selected),
        'completed_messages':0,'edition_id':None,'discovery_directory':relative(output),'mailbox_checks_enabled':collect_new}
    write_json(run_dir/'report.json',report);edition=None
    deadline=datetime.now(timezone.utc)+timedelta(minutes=config.get('late_arrival_extension_minutes',30))
    def stragglers(current):
        if not collect_new or datetime.now(timezone.utc)>=deadline:return
        collect(state,config,run_id,mailbox_path=mailbox_path)
        incoming=[m for m in eligible_messages() if m['id'] not in selected]
        if max_messages:incoming=incoming[:max(0,max_messages-len(selected))]
        if incoming:
            selected.extend(m['id'] for m in incoming);make_plan(output,date,incoming,sources,current)
            job['selected_message_ids']=selected;write_json(run_dir/'job.json',job);core.retrieve(output,workers=1)
    try:
        print('DISCOVERY: retrieve all substantive links',flush=True);core.retrieve(output,workers=1)
        print('DISCOVERY: read and summarize',flush=True);core.read_sources(output,client,stragglers)
        mapping=store_readings(state,client,output,run_id)
        report['completed_messages']=len(selected)
        print('DISCOVERY: compare published history',flush=True);core.history(output,client,state)
        print('DISCOVERY: draft topical narration',flush=True);core.edit(output,client)
        print('DISCOVERY: final editorial pass',flush=True);final_review(output,client)
        report['status']='succeeded' if not errors else 'partial'
    except (Exception,KeyboardInterrupt) as exc:
        errors.append('Briefing assembly: '+type(exc).__name__+': '+str(exc));report['status']='partial'
    finished=utcnow();metrics=[read_json(p) for p in (output/'calls').rglob('metrics.json')];metrics=[m for m in metrics if m.get('run_id')==run_id]
    run={'id':run_id,'created_at':started,'updated_at':finished,'stage':'briefing','status':report['status'],
        'selected_message_ids':selected,'completed_message_ids':[m['id'] for m in state.records('messages') if m['id'] in selected and m['state']=='completed'],
        'started_at':started,'finished_at':finished,'engine':'cloud','provider':'openai_api','model':config['model'],'prompt_version':VERSION,'policy_version':'1.0.0',
        'errors':errors,'elapsed_seconds':(datetime.fromisoformat(finished)-datetime.fromisoformat(started)).total_seconds(),
        'input_tokens':sum(m['input_tokens'] for m in metrics),'output_tokens':sum(m['output_tokens'] for m in metrics),'cost_usd':sum(float(m['cost_usd']) for m in metrics)}
    report.update(selected_messages=len(selected),completed_messages=len(run['completed_message_ids']),remaining_mail=len(state.pending()),errors=errors)
    if report['status']=='succeeded':
        try:edition=publish(state,client,output,run,report,output_root or config['exports'])
        except Exception as exc:
            errors.append('Briefing assembly: '+type(exc).__name__+': '+str(exc));report['status']='partial';run.update(status='partial',errors=errors)
    if edition is None:
        bundle=state.export();bundle['runs']=[r for r in bundle.get('runs',[]) if r['id']!=run_id]+[run];state.apply(bundle,run_id+':failed')
    job.update(status=report['status'],finished_at=finished);write_json(run_dir/'job.json',job)
    report['usage']=client.usage();write_json(run_dir/'report.json',report);state.dump()
    if edition:state.set('last_successful_processing',{'run_id':run_id,'finished_at':finished})
    return report,edition


def retry_reading(state,client,config,source_run):
    job=read_json(state.directory/'runs'/source_run/'job.json');output=ROOT/job['discovery_directory']
    client.run_id='discovery-reading-retry:'+str(uuid.uuid4())
    core.retrieve(output,workers=1,retry_failed=True);core.read_sources(output,client);store_readings(state,client,output,client.run_id)
    report={'status':'succeeded','date':job['date'],'source_run':source_run,'mailbox_checked':False,'edition_published':False,
        'completed_messages':len(read_json(output/'prepared.json')['emails']),'processing':'Reading refreshed; rebuild this run to update narration and audio.'}
    write_json(state.directory/'reading-retries'/client.run_id.replace(':','-')/'report.json',report);return report
