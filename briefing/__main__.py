"""Terminal reading library, daily briefing and explicit deeper research."""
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
    run=sub.add_parser('run',help='Collect new mail, read articles and create a versioned edition.')
    run.add_argument('--since',help='Initial collection date/window; required for first mailbox run.')
    run.add_argument('--mailbox',type=Path);run.add_argument('--date');run.add_argument('--max-messages',type=int)
    run.add_argument('--eml',action='append',type=Path,help='Read supplied message files instead of polling Thunderbird.')
    run.add_argument('--resume');run.add_argument('--retry',action='store_true',help='Explicit new bounded attempts for failed reads/model tasks.')
    run.add_argument('--output',help='Separate project-relative edition output directory.')
    build=sub.add_parser('build',help='Assemble an edition from the already-read library without collecting mail.')
    build.add_argument('--date',required=True);build.add_argument('--output')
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


def build_library(state,client,config,date,output=None):
    from .runner import put_record
    from .edition import compose,publish
    identifier=str(uuid.uuid4());client.run_id=identifier
    messages=state.records('messages')
    selected=[m['id'] for m in messages if datetime.fromisoformat(m['sent_at']).astimezone(ZoneInfo('America/New_York')).date().isoformat()==date]
    articles=[a for a in state.records('articles') if any(d['record_id'] in selected for d in a['discovery'])]
    events=[e for e in state.records('events') if set(e['source_message_ids'])&set(selected)]
    if not selected:raise ValueError('No library discoveries for this date; collection was not attempted.')
    now=utcnow();run={'id':identifier,'created_at':now,'updated_at':now,'stage':'briefing','status':'succeeded',
        'selected_message_ids':selected,'completed_message_ids':[m['id'] for m in messages if m['id'] in selected and m['state']=='completed'],
        'started_at':now,'finished_at':now,'engine':'cloud','provider':'openai_api','model':config['model'],'prompt_version':'briefing-v4',
        'policy_version':'1.0.0','errors':[],'elapsed_seconds':None,'input_tokens':None,'output_tokens':None,'cost_usd':None}
    result,payload=compose(state,client,date,articles,events)
    if len(run['completed_message_ids'])!=len(selected):
        run['status']='partial';run['errors']=['Some contributing messages still have unfinished library work.']
    run.update(finished_at=utcnow(),input_tokens=sum(m['input_tokens'] for m in client.metrics),output_tokens=sum(m['output_tokens'] for m in client.metrics),cost_usd=sum(float(m['cost_usd']) for m in client.metrics))
    report={'run_id':identifier,'date':date,'status':run['status'],'errors':run['errors'],'source':'existing_library','mailbox_checked':False}
    return publish(state,client,run,date,articles,events,report,result,payload,project_path(output) if output else config['exports'])


def interactive(state,config):
    while True:
        print('\nAfternoon Briefing\n1. Latest briefing\n2. Articles\n3. Topics\n4. Search\n5. Saved queue\n6. Read new mail\n7. Status\n0. Exit')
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
        except (ValueError,OSError) as exc:print(str(exc))


def main(argv=None):
    p=parser();args=p.parse_args(argv);config=load(args.state);state=State(config['state'])
    try:
        if args.command is None:
            if not sys.stdin.isatty():p.print_help();return 0
            return interactive(state,config)
        cmd=args.command
        if cmd in {'run','build','usage'}:
            from .client import Luna
            client=Luna(config)
            if cmd=='usage':print(json.dumps(client.usage(),indent=2));return 0
            date=args.date or today(config)
            datetime.strptime(date,'%Y-%m-%d')
            with state.locked():
                if cmd=='build':edition=build_library(state,client,config,date,args.output);print(ROOT/edition['outputs']['briefing_markdown']);return 0
                if args.max_messages is not None and args.max_messages<1:p.error('--max-messages must be positive')
                if args.eml and args.mailbox:p.error('--eml and --mailbox are alternatives')
                from .runner import execute
                report,edition=execute(state,client,config,date=date,since=args.since,mailbox_path=args.mailbox,eml_paths=args.eml,
                    max_messages=args.max_messages,resume=args.resume,retry=args.retry,output_root=project_path(args.output) if args.output else None)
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
                'articles':len(state.records('articles')),'topics':len(state.records('topics')),'scheduled':False},indent=2))
        elif cmd=='export':
            from .exports import export_library
            with state.locked():print(export_library(state,project_path(args.output)))
        return 0
    except (ValueError,OSError,__import__('jsonschema').ValidationError) as exc:
        print('briefing: '+str(exc),file=sys.stderr);return 2
    finally:state.db.close()

if __name__=='__main__':raise SystemExit(main())
