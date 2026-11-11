"""Daily source packs and a shared searchable source archive."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import uuid
from zoneinfo import ZoneInfo

from briefing_access.storage import ROOT,read_json,write_json,write_private,utcnow
from .settings import load,today,project_path
from .store import State
from .edition import render_article


def parser():
    p=argparse.ArgumentParser(prog='briefing',description=__doc__)
    p.add_argument('--state',help='Separate project-relative state directory (for trials/imports).')
    sub=p.add_subparsers(dest='command')
    web=sub.add_parser('web',help='Retired browser interface (legacy archive compatibility only).')
    web.add_argument('--port',type=int,default=8765)
    web.add_argument('--install-service',action='store_true',help='Install/start a local user service for this interface.')
    run=sub.add_parser('run',help='Capture new mail and linked sources, index the library and publish a source pack.')
    run.add_argument('--since',help='Initial collection date/window; required for first mailbox run.')
    run.add_argument('--mailbox',type=Path);run.add_argument('--date');run.add_argument('--max-messages',type=int)
    run.add_argument('--eml',action='append',type=Path,help='Read supplied message files instead of polling Thunderbird.')
    run.add_argument('--resume');run.add_argument('--retry',action='store_true',help='Explicit new bounded attempts for failed reads/model tasks.')
    run.add_argument('--output',help='Separate project-relative edition output directory.')
    run.add_argument('--no-audio',action='store_true',help='Publish text without generating narration audio.')
    build=sub.add_parser('build',help='Publish a source pack from saved captures; no network or model calls.')
    build.add_argument('--date',required=True);build.add_argument('--output')
    build.add_argument('--no-audio',action='store_true')
    build.add_argument('--from-run',help='Reuse the exact saved email selection from this run, including older arrivals.')
    build.add_argument('--retry',action='store_true',help='Permit another bounded cycle for known failed model responses.')
    build.add_argument('--background-count',type=int,help='Maximum historical documents; zero disables background.')
    build.add_argument('--no-visuals',action='store_true',help='Skip rendering optional diagram PDFs on this build.')
    sources=sub.add_parser('sources',help='Source-only catalog: index, search, inspect and add personal notes.')
    source_sub=sources.add_subparsers(dest='source_command',required=True)
    source_sub.add_parser('index',help='Index saved original captures and read-only BBG exports; no network/model calls.')
    query=source_sub.add_parser('search');query.add_argument('query');query.add_argument('--limit',type=int,default=20)
    inspect=source_sub.add_parser('show');inspect.add_argument('id');inspect.add_argument('--text',action='store_true')
    personal=source_sub.add_parser('note');personal.add_argument('id');personal.add_argument('text')
    source_sub.add_parser('status');source_sub.add_parser('verify')
    recovery=sub.add_parser('retry-reading',help='Retry only unfinished emails from a saved run; no mailbox scan, assembly or audio.')
    recovery.add_argument('--from-run',required=True)
    listen=sub.add_parser('listen',help='Generate/reuse configured narration and play the latest edition.')
    listen.add_argument('--date');listen.add_argument('--latest',action='store_true');listen.add_argument('--part',type=int)
    listen.add_argument('--edition',help='Exact edition ID, including an archived revision.')
    listen.add_argument('--voice',help='Chirp 3: HD voice name, such as Algenib, or a full voice identifier.');listen.add_argument('--no-play',action='store_true')
    listen.add_argument('--retry',action='store_true',help='Explicit new bounded attempts for rejected audio chunks.')
    events=sub.add_parser('events',help='View events or check newly synchronized emails for invitations.')
    events.add_argument('--upcoming',action='store_true');events.add_argument('--recordings',action='store_true')
    events.add_argument('--check',action='store_true');events.add_argument('--since');events.add_argument('--mailbox',type=Path)
    events.add_argument('--max-messages',type=int,default=10)
    event=sub.add_parser('event');event.add_argument('id')
    event.add_argument('--export-ics',nargs='?',const='auto',metavar='PROJECT_PATH')
    event.add_argument('--registration',choices=['unknown','not_registered','registered','recording_requested'])
    schedule=sub.add_parser('schedule',help='Preview, install, inspect or disable the user timers.')
    schedule.add_argument('action',choices=['preview','install','status','remove'])
    scheduled=sub.add_parser('scheduled',help='Timer worker; no interactive prompts.')
    scheduled.add_argument('kind',choices=['daily','events']);scheduled.add_argument('--force',action='store_true')
    history=sub.add_parser('import-history',help='Explicitly queue original historical EMLs; no legacy summaries are trusted.')
    history.add_argument('--eml',action='append',required=True,type=Path)
    supplied=sub.add_parser('import-source',help='Attach local PDF/text evidence to an article; no model/network calls.')
    supplied.add_argument('id');supplied.add_argument('--file',type=Path,required=True)
    supplied.add_argument('--scope',choices=['excerpt','full_text'],default='excerpt')
    for name in ['today','topics','articles','search','saved','show','status','usage','import-phase3','export']:
        cmd=sub.add_parser(name)
        if name in {'today','topics','articles'}:cmd.add_argument('--date')
        if name=='today':cmd.add_argument('--latest',action='store_true')
        if name=='articles':cmd.add_argument('--category',choices=['news','analysis','how-to','how_to','tools'])
        if name=='search':cmd.add_argument('query')
        if name=='show':cmd.add_argument('id')
        if name=='export':cmd.add_argument('--output',default='exports/library')
    for name in ['save','dismiss','note','dive']:
        cmd=sub.add_parser(name);cmd.add_argument('id')
        if name=='note':cmd.add_argument('text')
        if name=='dive':
            cmd.add_argument('--question')
            cmd.add_argument('--run',action='store_true',help='Perform the queued deeper reading now.')
            cmd.add_argument('--url',action='append',default=[],help='Additional comparison/supporting source to consider.')
    return p


def list_records(state,kind,date=None,category=None,query=None,saved=False):
    rows=state.records(kind);messages={m['id']:m for m in state.records('messages')}
    def article_date(a):
        return any(datetime.fromisoformat(messages[d['record_id']]['sent_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()==date for d in a['discovery'] if d['record_id'] in messages)
    if date:
        members={a['id'] for a in state.records('articles') if article_date(a)}
        rows=[r for r in rows if r['id'] in members] if kind=='articles' else [r for r in rows if set(r['article_ids'])&members] if kind=='topics' else rows
    if category:rows=[r for r in rows if r.get('category')==category.replace('-','_')]
    if query:
        needle=query.casefold();rows=[r for r in rows if needle in json.dumps(r,ensure_ascii=False).casefold()]
    if saved:rows=[r for r in rows if r.get('queue_state',r.get('intent'))=='saved']
    for n,r in enumerate(rows,1):print(f"{n:>3}. {r['id'][:8]}  {r.get('category') or r.get('attendance_mode','')}  {r['title']}")
    if not rows:print('No matching records.')
    return rows


def show(state,value):
    kind,record=state.resolve(value)
    if kind=='articles':
        print(render_article(record,state))
        from .edition import public_url
        url=record['urls']['canonical'] or record['urls']['resolved'] or record['urls']['direct'] or next(iter(record['urls']['original']),None)
        if url and not public_url(url):print('Saved link (private): '+url)
    else:
        print(record['title']);print(record.get('description',''))
        if kind=='events':
            print('Mode: '+record['attendance_mode'])
            for field in ['starts_at','ends_at']:
                if record[field]:print(field+': '+datetime.fromisoformat(record[field].replace('Z','+00:00')).astimezone(ZoneInfo('America/New_York')).isoformat())
            print('Recording: '+record['recording_availability'])
            if record['registration_url']:print('Saved link: '+record['registration_url'])
        for i in record.get('article_ids',[]):
            article=state.resolve(i,('articles',))[1];print('\n'+article['title']);print(article['summary']['takeaway'] if article['summary'] else 'Title only.')
    notes=[n for n in state.records('notes') if record['id'] in n['target_ids']]
    for note in notes:print('\nPersonal note: '+note['body_markdown'])


def show_today(state,date,latest=False):
    editions=state.records('editions')
    if latest and editions:date=max(e['date'] for e in editions)
    candidates=[e for e in editions if e['date']==date]
    if not candidates:
        print('No briefing for '+date+'. Run briefing run, or use today --latest for an archived edition.');return
    edition=max(candidates,key=lambda e:e['revision'])
    print((ROOT/edition['outputs']['briefing_markdown']).read_text())


def build_library(state,client,config,date,output=None,from_run=None):
    if config.get('pipeline')=='discovery':
        from .discovery import execute as discovery_execute
        if from_run:
            job=read_json(state.directory/'runs'/from_run/'job.json')
            if job['date']!=date:raise ValueError('The rebuild date must match the source run.')
            selected=job['selected_message_ids']
        else:
            selected=[m['id'] for m in state.records('messages') if datetime.fromisoformat(m['received_at'] or m['sent_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()==date]
        if not selected:raise ValueError('No saved emails for this date; read new mail first.')
        report,edition=discovery_execute(state,client,config,date=date,selected_ids=selected,collect_new=False,output_root=project_path(output) if output else None)
        if not edition:raise ValueError('; '.join(report['errors']))
        return edition
    from .runner import put_record
    from .edition import compose,publish
    identifier=str(uuid.uuid4());client.run_id=identifier
    messages=state.records('messages')
    selected=[m['id'] for m in messages if datetime.fromisoformat(m['sent_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()==date]
    if from_run:
        uuid.UUID(from_run)
        original=state.resolve(from_run,('runs',))[1]
        job=read_json(state.directory/'runs'/from_run/'job.json')
        if job['date']!=date:raise ValueError('The rebuild date must match the source run.')
        selected=original['selected_message_ids']
    articles=[a for a in state.records('articles') if any(d['record_id'] in selected for d in a['discovery'])]
    events=[e for e in state.records('events') if set(e['source_message_ids'])&set(selected)]
    if not selected:raise ValueError('No library discoveries for this date; collection was not attempted.')
    now=utcnow();run={'id':identifier,'created_at':now,'updated_at':now,'stage':'briefing','status':'succeeded',
        'selected_message_ids':selected,'completed_message_ids':[m['id'] for m in messages if m['id'] in selected and m['state']=='completed'],
        'started_at':now,'finished_at':now,'engine':'cloud','provider':'openai_api','model':config['model'],'prompt_version':'briefing-v4',
        'policy_version':'1.0.0','errors':[],'elapsed_seconds':None,'input_tokens':None,'output_tokens':None,'cost_usd':None}
    directory=state.directory/'runs'/identifier
    write_json(directory/'job.json',{'run_id':identifier,'kind':'build','date':date,'source_run':from_run,
                                    'selected_message_ids':selected,'started_at':now})
    report={'run_id':identifier,'date':date,'status':'running','errors':[],'source':'existing_library','mailbox_checked':False,
            'selected_messages':len(selected),'completed_messages':len(run['completed_message_ids']),'edition_id':None}
    try:result,payload=compose(state,client,date,articles,events)
    except Exception as exc:
        error='Briefing assembly: '+type(exc).__name__+': '+str(exc)
        run.update(status='partial',errors=[error],finished_at=utcnow());put_record(state,'runs',run,identifier+':assembly-failed')
        report.update(status='partial',errors=[error]);write_json(directory/'report.json',report);state.dump();raise
    if len(run['completed_message_ids'])!=len(selected):
        run['status']='partial';run['errors']=['Some contributing messages still have unfinished library work.']
    run.update(finished_at=utcnow(),input_tokens=sum(m['input_tokens'] for m in client.metrics),output_tokens=sum(m['output_tokens'] for m in client.metrics),cost_usd=sum(float(m['cost_usd']) for m in client.metrics))
    report.update(status=run['status'],errors=run['errors'])
    edition=publish(state,client,run,date,articles,events,report,result,payload,project_path(output) if output else config['exports'])
    report['edition_id']=edition['id'];write_json(directory/'report.json',report)
    return edition


def interactive(state,config):
    while True:
        print('\nAfternoon Briefing\n1. Latest briefing\n2. Articles\n3. Topics\n4. Search\n5. Saved queue\n6. Read new mail\n7. Status\n8. Listen to the latest briefing\n9. Upcoming events\n0. Exit')
        try:choice=input('Choose: ').strip()
        except (EOFError,KeyboardInterrupt):print();return 0
        if choice=='0':return 0
        try:
            if choice=='1':show_today(state,today(config),True)
            elif choice in {'2','3','4','5'}:
                query=input('Search: ') if choice=='4' else None
                rows=list_records(state,'topics' if choice=='3' else 'articles',query=query,saved=choice=='5')
                if not rows:continue
                selected=input('Record number to inspect (Enter to return): ').strip()
                if not selected:continue
                if not selected.isdigit() or not 1<=int(selected)<=len(rows):raise ValueError('Choose a number from this displayed list.')
                identifier=rows[int(selected)-1]['id'];show(state,identifier)
                action=input('s = save, d = queue deep dive, Enter = return: ').strip()
                if action=='s':state.update_personal(identifier,'saved')
                elif action=='d':state.queue_dive(identifier,'What implementation details and supporting evidence extend this article?')
            elif choice=='6':
                from .client import Luna
                from .runner import execute
                since=None if state.get('initial_since') else input('First collection date YYYY-MM-DD: ').strip()
                with state.locked():report,edition=execute(state,Luna(config),config,date=today(config),since=since)
                print(json.dumps(report,indent=2))
            elif choice=='7':print(json.dumps({'queued_messages':state.pending(),'articles':len(state.records('articles'))},indent=2))
            elif choice=='8':
                from .audio import select_edition,render_audio,play_audio
                with state.locked():audio=render_audio(state,config,select_edition(state,latest=True))
                play_audio(ROOT/audio['audio_path'])
            elif choice=='9':
                from .events import list_events,describe
                events=list_events(state,upcoming=True)
                print('\n\n'.join(describe(e) for e in events) or 'No upcoming events with unambiguous start times.')
        except (ValueError,OSError) as exc:print(str(exc))


def main(argv=None):
    p=parser();args=p.parse_args(argv);config=load(args.state)
    if args.command=='web':
        if config.get('pipeline')=='source_pack':p.error('The local web interface is retired. Use briefing sources and briefing today.')
        if not 1024<=args.port<=65535:p.error('Choose a local port between 1024 and 65535.')
        from .web import serve,install_service
        if args.install_service:install_service(config,args.port)
        else:serve(config,args.port)
        return 0
    state=State(config['state'])
    try:
        if args.command is None:
            if config.get('pipeline')=='source_pack':p.print_help();return 0
            if not sys.stdin.isatty():p.print_help();return 0
            return interactive(state,config)
        cmd=args.command
        if config.get('pipeline')=='source_pack' and cmd in {'search','status'}:
            from .source_pipeline import open_catalog
            catalog=open_catalog(config)
            try:
                result=catalog.search(args.query) if cmd=='search' else {'pipeline':'source_pack','model_calls':0,
                    'documents':len(catalog.rows('documents')),'versions':len(catalog.rows('versions')),
                    'catalog':str(catalog.path),'imports':catalog.rows('imports'),'scheduler':state.get('scheduler'),
                    'daily_schedule':config['processing_start']+' '+config['timezone']}
                print(json.dumps(result,ensure_ascii=False,indent=2));return 0
            finally:catalog.close()
        if cmd=='sources':
            from .source_pipeline import open_catalog,index_sources
            catalog=open_catalog(config)
            try:
                if args.source_command=='index':
                    with state.locked(),catalog.locked():result=index_sources(catalog,state,config)
                elif args.source_command=='search':
                    if not 1<=args.limit<=100:p.error('Search limit must be between 1 and 100.')
                    result=catalog.search(args.query,args.limit)
                elif args.source_command=='show':
                    result=catalog.get(args.id)
                    if args.text:print(catalog.text(result));return 0
                elif args.source_command=='note':
                    with catalog.locked():result={'note_id':catalog.note(args.id,args.text)};catalog.export()
                elif args.source_command=='verify':result=catalog.verify()
                else:result={'documents':len(catalog.rows('documents')),'versions':len(catalog.rows('versions')),
                             'appearances':len(catalog.rows('appearances')),'imports':catalog.rows('imports'),'catalog':str(catalog.path)}
                print(json.dumps(result,indent=2,ensure_ascii=False));return 0
            finally:catalog.close()
        if config.get('pipeline')=='source_pack' and cmd in {'run','build'}:
            from .source_pipeline import run as source_run,build as source_build
            date=args.date or today(config);datetime.strptime(date,'%Y-%m-%d')
            with state.locked():
                if cmd=='build':
                    if args.background_count is not None and not 0<=args.background_count<=20:p.error('Background count must be between 0 and 20.')
                    report=source_build(state,config,date,args.from_run,project_path(args.output) if args.output else None,
                                        args.background_count,False if args.no_visuals else None)
                else:
                    if args.max_messages is not None and args.max_messages<1:p.error('--max-messages must be positive')
                    if args.eml and args.mailbox:p.error('--eml and --mailbox are alternatives')
                    report,_=source_run(state,config,date=date,since=args.since,mailbox_path=args.mailbox,eml_paths=args.eml,
                        max_messages=args.max_messages,resume=args.resume,retry=args.retry,
                        output_root=project_path(args.output) if args.output else None)
            print(json.dumps(report,indent=2));return 0 if report['status']=='succeeded' else 2
        if config.get('pipeline')=='source_pack' and cmd in {'listen','retry-reading','dive'}:
            p.error('Model reading, narration and TTS are retired from this workflow. Archived files remain in exports; use run --retry for source capture retries.')
        if config.get('pipeline')=='source_pack' and cmd=='today':
            date=args.date or today(config);result=state.get('source_pack:'+date)
            if args.latest:
                rows=state.db.execute("SELECT value FROM settings WHERE key LIKE 'source_pack:____-__-__' ORDER BY key DESC").fetchall()
                result=json.loads(rows[0][0]) if rows else None
            print(json.dumps(result,indent=2) if result else 'No source pack for this date.');return 0
        if cmd=='import-source':
            from .source_import import import_source
            with state.locked():result=import_source(state,args.id,args.file,args.scope)
            print(json.dumps(result,indent=2));return 0
        if cmd=='listen':
            from .audio import select_edition,render_audio,play_audio
            with state.locked():
                edition=state.resolve(args.edition,('editions',))[1] if args.edition else select_edition(state,args.date or today(config),args.latest or not args.date)
                audio=render_audio(state,config,edition,args.voice,args.part,args.retry)
            print(ROOT/audio['audio_path'])
            if not args.no_play:play_audio(ROOT/audio['audio_path'])
            return 0
        if cmd=='events':
            from .events import check_events,list_events,describe
            if args.max_messages<1:p.error('--max-messages must be positive')
            if args.check:
                if config.get('pipeline')=='source_pack':p.error('Events are captured with daily sources; run briefing run. Optional invitations are in events.md.')
                from .client import Luna
                with state.locked():result=check_events(state,Luna(config),config,args.since,args.mailbox,args.max_messages)
                print(json.dumps(result,indent=2))
            rows=list_events(state,args.upcoming,args.recordings)
            print('\n\n'.join(describe(e) for e in rows) or 'No matching events.')
            return 2 if args.check and result['status']!='succeeded' else 0
        if cmd=='event':
            from .events import export_calendar,describe
            with state.locked():
                record=state.resolve(args.id,('events',))[1]
                if args.registration:
                    record['registration_status']=args.registration;record['updated_at']=utcnow()
                    bundle=state.export();bundle['events']=[record if e['id']==record['id'] else e for e in bundle['events']]
                    state.apply(bundle,'registration:'+str(uuid.uuid4()));state.dump()
                if args.export_ics:
                    output=config['exports']/'events'/(record['id']+'.ics') if args.export_ics=='auto' else project_path(args.export_ics)
                    print(export_calendar(state,args.id,output))
                print(describe(state.resolve(args.id,('events',))[1]))
            return 0
        if cmd=='schedule':
            from .automation import prepare_schedule,install_schedule,schedule_status,remove_schedule
            if args.action=='preview':print(prepare_schedule(config))
            elif args.action=='status':print(json.dumps(schedule_status(),indent=2))
            else:
                with state.locked():result=install_schedule(state,config) if args.action=='install' else remove_schedule(state)
                print(json.dumps(result,indent=2))
            return 0
        if cmd=='scheduled':
            from .automation import scheduled_job
            report=scheduled_job(state,config,args.kind,args.force);print(json.dumps(report,indent=2))
            return 0 if report['status'] in {'succeeded','busy','disabled','already_attempted_today'} else 2
        if cmd=='import-history':
            from .collect import store_message
            sources=read_json(ROOT/'config/sources.json')['sources'];ids=[]
            with state.locked():
                for path in args.eml:
                    identifier=store_message(state,path.read_bytes(),sources)
                    state.set('historical-import:'+identifier,{'imported_at':utcnow(),'source':'explicit original EML','summaries_trusted':False})
                    ids.append(identifier)
                state.dump()
            print(json.dumps({'queued_message_ids':ids,'processing':'next reading run; original dates/provenance preserved'},indent=2));return 0
        if cmd=='retry-reading':
            from .client import Luna
            from .recovery import retry_reading
            with state.locked():report=retry_reading(state,Luna(config),config,args.from_run)
            print(json.dumps(report,indent=2));return 0 if report['status']=='succeeded' else 2
        if cmd in {'run','build','usage'}:
            from .client import Luna
            client=Luna(config)
            if cmd=='usage':print(json.dumps(client.usage(),indent=2));return 0
            date=args.date or today(config)
            datetime.strptime(date,'%Y-%m-%d')
            with state.locked():
                if cmd=='build':
                    client.retry_failed=args.retry
                    edition=build_library(state,client,config,date,args.output,args.from_run)
                    print(ROOT/edition['outputs']['briefing_markdown'])
                    if config.get('generate_audio') and not args.no_audio:
                        from .audio import render_audio
                        try:print(ROOT/render_audio(state,config,edition)['audio_path'])
                        except Exception as exc:
                            path=state.directory/'runs'/edition['run_id']/'report.json';report=read_json(path)
                            report.update(status='partial',audio_error=type(exc).__name__+': '+str(exc));write_json(path,report)
                            print('Briefing published; audio generation failed: '+str(exc),file=sys.stderr);return 2
                    return 2 if edition['status']=='partial' else 0
                if args.max_messages is not None and args.max_messages<1:p.error('--max-messages must be positive')
                if args.eml and args.mailbox:p.error('--eml and --mailbox are alternatives')
                from .runner import execute
                report,edition=execute(state,client,config,date=date,since=args.since,mailbox_path=args.mailbox,eml_paths=args.eml,
                    max_messages=args.max_messages,resume=args.resume,retry=args.retry,output_root=project_path(args.output) if args.output else None)
                if edition and not report.get('unchanged_edition') and config.get('generate_audio') and not args.no_audio:
                    from .audio import render_audio
                    try:report['audio']=render_audio(state,config,edition)
                    except Exception as exc:report['audio_error']=str(exc);report['status']='partial'
                    write_json(state.directory/'runs'/report['run_id']/'report.json',report)
                print(json.dumps(report,indent=2))
                if edition:print(ROOT/edition['outputs']['briefing_markdown'])
                return 0 if report['status']=='succeeded' else 2
        if cmd=='import-phase3':
            from .importing import import_phase3
            with state.locked():print(json.dumps(import_phase3(state),indent=2))
        elif cmd=='today':show_today(state,args.date or today(config),args.latest)
        elif cmd in {'topics','articles'}:list_records(state,cmd,args.date,getattr(args,'category',None))
        elif cmd=='search':
            for kind in ['articles','topics','events']:list_records(state,kind,query=args.query)
        elif cmd=='saved':
            for kind in ['articles','topics','events']:list_records(state,kind,saved=True)
        elif cmd=='show':show(state,args.id)
        elif cmd in {'save','dismiss','note'}:
            with state.locked():print(state.update_personal(args.id,{'save':'saved','dismiss':'dismissed','note':'note'}[cmd],getattr(args,'text',None)))
            state.dump()
        elif cmd=='dive':
            if args.url and not args.run:p.error('--url requires --run; source URLs are used for that explicit research request')
            if len(args.url)>4:p.error('At most four additional sources are allowed per deep dive')
            resolved=state.resolve(args.id,('articles','topics'))[1]['id']
            prior=state.db.execute('SELECT question FROM dive_jobs WHERE id=?',(resolved,)).fetchone()
            question=args.question or state.get('dive_question:'+resolved) or (prior[0] if prior else 'What useful implementation details, supporting evidence and alternatives extend this article?')
            with state.locked():
                ids=state.queue_dive(args.id,question)
                if args.run:
                    from .client import Luna
                    from .dive import run_dive
                    for identifier in ids:
                        try:print(run_dive(state,Luna(config),identifier,question,args.url))
                        except Exception as exc:
                            with state.db:
                                state.db.execute("UPDATE dive_jobs SET status='failed',error=? WHERE id=?",(str(exc),identifier))
                                record=state.resolve(identifier,('articles',))[1];record['deep_dive']['status']='failed'
                                state.db.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(record),identifier));state.export()
                            state.dump()
                            raise
                else:print('Queued deep dive: '+', '.join(ids)+'. Use dive <id> --run to research it.')
        elif cmd=='status':
            print(json.dumps({'model':config['model'],'phase3_import':state.get('phase3_import'),'initial_since':state.get('initial_since'),
                'last_collection':state.get('last_collection'),'queued_messages':state.pending(),
                'deep_dives':[dict(r) for r in state.db.execute('SELECT * FROM dive_jobs')],
                'articles':len(state.records('articles')),'topics':len(state.records('topics')),
                'scheduled':config['scheduled_job_enabled'],'scheduler':state.get('scheduler'),
                'retry_holds':[json.loads(r[0]) for r in state.db.execute("SELECT value FROM settings WHERE key LIKE 'retry:%'") if json.loads(r[0]).get('manual_review_required')]},indent=2))
        elif cmd=='export':
            from .exports import export_library
            with state.locked():print(export_library(state,project_path(args.output)))
        return 0
    except (ValueError,OSError,__import__('jsonschema').ValidationError) as exc:
        print('briefing: '+str(exc),file=sys.stderr);return 2
    finally:state.db.close()

if __name__=='__main__':raise SystemExit(main())
