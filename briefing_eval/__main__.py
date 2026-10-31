"""Development evaluation commands, not the production briefing CLI."""
import argparse
import json
from pathlib import Path
from briefing_access.storage import ROOT, read_json, write_json
from .baseline import freeze, verify, EVAL
from .runner import run
from .providers import preflight

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['freeze','verify','preflight','run','compare','accept','stop','preview','runtime','editorial','holdout','dossier','synthesize','cached-editorial','holdout-review','revalidate','results','editorial-stability','ai-report-selection'])
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--engine',choices=['local','luna','reference'],default='local')
    parser.add_argument('--selection',choices=['pilot','full'],default='pilot')
    parser.add_argument('--resume')
    parser.add_argument('--runs',nargs='+')
    parser.add_argument('--accepted-pilot')
    args=parser.parse_args()
    config=read_json(ROOT/'config/phase3.json')
    baseline=args.baseline or EVAL/'baselines'/config['baseline_version']
    if args.command=='stop':
        import os,signal
        candidates=[]
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:
                command=(proc/'cmdline').read_bytes().split(b'\0')
                if command[1:]==[b'-m',b'briefing_eval',b'run',b'--engine',args.engine.encode(),b''] and (proc/'cwd').resolve()==ROOT:
                    candidates.append(int(proc.name))
            except (PermissionError,FileNotFoundError,ProcessLookupError):pass
        if len(candidates)!=1:raise ValueError('Expected exactly one matching project evaluation process; refusing ambiguous stop.')
        os.kill(candidates[0],signal.SIGINT)
        print('Interrupted project evaluation process',candidates[0])
    elif args.command=='freeze':
        print(freeze(destination=baseline))
    elif args.command=='verify':
        manifest=verify(baseline)
        print(json.dumps({k:manifest[k] for k in ['baseline_version','fixture_count','item_count','scopes']}))
    elif args.command in {'dossier','synthesize','cached-editorial'}:
        from .workflow import dossier,synthesize,cached_editorial
        if args.command=='cached-editorial':print(json.dumps(cached_editorial(baseline)))
        else:
            if not args.runs:parser.error('--runs is required')
            for run_id in args.runs:print((dossier if args.command=='dossier' else synthesize)(baseline,run_id))
    elif args.command=='ai-report-selection':
        from .workflow import ai_report_selection
        print(json.dumps(ai_report_selection(baseline)))
    elif args.command=='editorial-stability':
        from .workflow import editorial_stability
        print(json.dumps(editorial_stability(baseline)))
    elif args.command=='results':
        from .results import compile_results
        print(json.dumps(compile_results(baseline),indent=2))
    elif args.command=='revalidate':
        from .workflow import revalidate
        print(json.dumps(revalidate(baseline)))
    elif args.command=='holdout-review':
        from .holdout import summarize_cached
        print(summarize_cached())
    elif args.command=='holdout':
        from .holdout import evaluate
        print(evaluate())
    elif args.command=='editorial':
        from .editorial import evaluate
        print(evaluate(baseline))
    elif args.command=='runtime':
        from .providers import local_api
        from briefing_access.storage import utcnow
        profile=read_json(ROOT/config['local_profile'])
        result={'checked_at':utcnow(),'version':local_api(profile['endpoint'],'version'),
                'loaded_models':local_api(profile['endpoint'],'ps')}
        write_json(EVAL/'runtime-check.json',result)
        print(json.dumps(result,indent=2))
    elif args.command=='preflight':
        result=preflight(config,read_json(ROOT/config['local_profile']))
        write_json(EVAL/'preflight.json',result)
        print(json.dumps(result,indent=2))
    elif args.command=='compare':
        from .reports import compare
        if not args.runs:parser.error('--runs is required for compare')
        print(compare(baseline,args.runs))
    elif args.command=='accept':
        from .reports import accept
        if not args.accepted_pilot:parser.error('--accepted-pilot identifies the reviewed pilot')
        print(json.dumps(accept(baseline,args.accepted_pilot),indent=2))
    elif args.command=='preview':
        from .library import preview,LibraryStore
        if not args.runs:parser.error('--runs is required for library previews')
        for run_id in args.runs:
            bundle=preview(baseline,run_id)
            store=LibraryStore(EVAL/'runs'/run_id/'library-preview.sqlite')
            store.apply(bundle,run_id)
            print(run_id,'validated evaluation-library preview',len(store.export().get('articles',[])),'unique articles')
            store.db.close()
    else:
        if args.selection=='full':
            from .reports import accept
            if not args.accepted_pilot:parser.error('Full comparison requires --accepted-pilot after human pilot review')
            outcome=accept(baseline,args.accepted_pilot)
            if outcome['engine']!=args.engine:parser.error('Reviewed pilot engine differs from selected engine')
        run(baseline,args.engine,args.resume,args.selection)

if __name__=='__main__':main()
