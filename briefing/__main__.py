"""Original-text source packs and a shared searchable source library."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from jsonschema import ValidationError

from briefing_access.storage import ROOT
from .settings import load,today,project_path
from .store import State
from .source_pipeline import open_catalog,index_sources,run,build


def parser():
    p=argparse.ArgumentParser(prog='briefing',description=__doc__)
    p.add_argument('--state',help='Separate project-relative collection state directory.')
    sub=p.add_subparsers(dest='command')
    collect=sub.add_parser('run',help='Capture new mail and article links, index the library and publish a source pack.')
    collect.add_argument('--since',help='Initial mailbox collection date; required on a fresh installation.')
    collect.add_argument('--mailbox',type=Path);collect.add_argument('--date');collect.add_argument('--max-messages',type=int)
    collect.add_argument('--eml',action='append',type=Path);collect.add_argument('--resume')
    collect.add_argument('--retry',action='store_true',help='Retry saved transient retrieval failures.')
    collect.add_argument('--output',help='Project-relative output directory.')
    rebuild=sub.add_parser('build',help='Rebuild saved captures offline without model calls or mail collection.')
    rebuild.add_argument('--date',required=True);rebuild.add_argument('--output');rebuild.add_argument('--from-run')
    rebuild.add_argument('--background-count',type=int);rebuild.add_argument('--no-visuals',action='store_true')
    sources=sub.add_parser('sources',help='Index, search, inspect, annotate or verify original sources.')
    actions=sources.add_subparsers(dest='source_command',required=True)
    actions.add_parser('index',help='Index original captures and the BBG export, offline.')
    search=actions.add_parser('search');search.add_argument('query');search.add_argument('--limit',type=int,default=20)
    show=actions.add_parser('show');show.add_argument('id');show.add_argument('--text',action='store_true')
    note=actions.add_parser('note');note.add_argument('id');note.add_argument('text')
    actions.add_parser('status');actions.add_parser('verify')
    search=sub.add_parser('search');search.add_argument('query')
    sub.add_parser('status')
    browser=sub.add_parser('browser',help='Export the private library and run snapshots for the local index.html.')
    browser.add_argument('action',choices=['export'])
    calendar=sub.add_parser('calendar',help='Create events.ics and an export report beside an existing events.md.')
    calendar.add_argument('events',help='Project-relative path to events.md.')
    edition=sub.add_parser('today',help='Locate the current or latest source pack.')
    edition.add_argument('--date');edition.add_argument('--latest',action='store_true')
    schedule=sub.add_parser('schedule',help='Manage the daily mail checks and source-pack timer.')
    schedule.add_argument('action',choices=['preview','install','status','remove'])
    worker=sub.add_parser('scheduled',help='Daily timer worker; no prompts.')
    worker.add_argument('kind',choices=['daily']);worker.add_argument('--force',action='store_true',help='Run now with pending mail, bypassing readiness and same-day guards.')
    return p


def catalog_status(catalog):
    return {'documents':len(catalog.rows('documents')),'versions':len(catalog.rows('versions')),
            'appearances':len(catalog.rows('appearances')),'imports':catalog.rows('imports'),'catalog':str(catalog.path)}


def main(argv=None):
    p=parser();args=p.parse_args(argv)
    if args.command is None:p.print_help();return 0
    state=None
    try:
        config=load(args.state);state=State(config['state']);cmd=args.command
        if cmd=='calendar':
            from .calendar_export import export_file
            print(json.dumps(export_file(project_path(args.events)),indent=2));return 0
        if cmd=='browser':
            if args.state:p.error('The root index.html uses the default state directory; export it without --state.')
            from .browser import export_library
            print(json.dumps(export_library(state,config),indent=2));return 0
        if cmd in {'run','build'}:
            date=args.date or today(config);datetime.strptime(date,'%Y-%m-%d')
            with state.locked():
                if cmd=='build':
                    result=build(state,config,date,args.from_run,project_path(args.output) if args.output else None,
                                 args.background_count,False if args.no_visuals else None)
                else:
                    if args.max_messages is not None and args.max_messages<1:p.error('--max-messages must be positive')
                    if args.eml and args.mailbox:p.error('--eml and --mailbox are alternatives')
                    result,_=run(state,config,date=date,since=args.since,mailbox_path=args.mailbox,eml_paths=args.eml,
                                 max_messages=args.max_messages,resume=args.resume,retry=args.retry,
                                 output_root=project_path(args.output) if args.output else None)
            print(json.dumps(result,indent=2));return 0 if result['status']=='succeeded' else 2
        if cmd in {'sources','search','status'}:
            catalog=open_catalog(config)
            try:
                action=args.source_command if cmd=='sources' else cmd
                if action=='index':
                    with state.locked(),catalog.locked():result=index_sources(catalog,state,config)
                elif action=='search':
                    limit=getattr(args,'limit',20)
                    if not 1<=limit<=100:p.error('Search limit must be between 1 and 100.')
                    result=catalog.search(args.query,limit)
                elif action=='show':
                    result=catalog.get(args.id)
                    if args.text:print(catalog.text(result));return 0
                elif action=='note':
                    with catalog.locked():
                        result={'note_id':catalog.note(args.id,args.text)};catalog.export()
                elif action=='verify':result=catalog.verify()
                else:
                    result=catalog_status(catalog)
                    if cmd=='status':result.update(pipeline='source_pack',model_calls=0,scheduler=state.get('scheduler'),
                                                  automation_daily=state.get('automation:daily'),
                                                  daily_schedule=config['processing_start']+' '+config['timezone'])
                print(json.dumps(result,ensure_ascii=False,indent=2));return 0
            finally:catalog.close()
        if cmd=='today':
            date=args.date or today(config)
            if args.date:datetime.strptime(date,'%Y-%m-%d')
            result=state.get('source_pack:'+date)
            if args.latest:
                row=state.db.execute("SELECT value FROM settings WHERE key LIKE 'source_pack:____-__-__' ORDER BY key DESC LIMIT 1").fetchone()
                result=json.loads(row[0]) if row else None
            print(json.dumps(result,indent=2) if result else 'No source pack for this date.');return 0
        if cmd in {'schedule','scheduled'}:
            from .automation import prepare_schedule,install_schedule,remove_schedule,schedule_status,scheduled_job
            if cmd=='scheduled':
                result=scheduled_job(state,config,args.kind,args.force)
                print(json.dumps(result,indent=2));return 0 if result['status'] in {'succeeded','already_attempted_today','disabled','not_due','already_checked','waiting_for_mail','skipped_no_mail'} else 2
            if args.action=='preview':result={'unit_directory':str(prepare_schedule(config))}
            elif args.action=='status':result=schedule_status()
            elif args.action=='install':result=install_schedule(state,config)
            else:
                with state.locked():result=remove_schedule(state)
            print(json.dumps(result,indent=2));return 0
    except (ValueError,OSError,ValidationError) as exc:
        print('briefing: '+str(exc),file=sys.stderr);return 2
    finally:
        if state is not None:
            if args.command in {'run','build','scheduled','schedule','calendar'} or (args.command=='sources' and args.source_command in {'index','note'}):
                from .browser import refresh
                library=args.command in {'run','build'} or (args.command=='sources' and args.source_command in {'index','note'}) or (args.command=='scheduled' and bool(locals().get('result',{}).get('source_pack')))
                refresh(state,config,library=library)
            state.db.close()


if __name__=='__main__':raise SystemExit(main())
