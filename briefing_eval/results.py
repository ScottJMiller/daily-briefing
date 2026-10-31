"""Measured Phase 3 comparison; projections are explicitly distinct from bills."""
from collections import Counter,defaultdict
from decimal import Decimal
import json
import re
from datetime import datetime

from briefing_access.storage import ROOT,read_json,write_json,file_sha256,utcnow
from .baseline import EVAL,verify
from .store import Store
from .contract import validate_result

PILOTS=['2026-10-30T224125-462594+0000-local-pilot','2026-10-30T224125-462593+0000-luna-pilot','2026-10-30T224125-462593+0000-reference-pilot']
REPEATS=['2026-10-31T031419-643305+0000-luna-pilot','2026-10-31T031419-643300+0000-luna-pilot']
FULL='2026-10-31T031256-967604+0000-luna-full'

def compile_results(baseline):
    verify(baseline);store=Store(EVAL/'state.sqlite');metrics=[];outputs={}
    for run in PILOTS+REPEATS+[FULL]:
        directory=EVAL/'runs'/run;metadata=read_json(directory/'run.json');rows=store.rows(run)
        calls=[read_json(p) for p in (directory/'items').glob('*/attempt-*/*/metrics.json')]
        outputs[run]={r['item']:json.loads(r['result'])['record'] for r in rows if r['status']=='done'}
        for i,r in outputs[run].items():validate_result(read_json(baseline/'packets'/(i+'.json')),r)
        metrics.append({'run_id':run,'engine':metadata['engine'],'selection':metadata['selection'],'selected':len(rows),
            'done':len(outputs[run]),'failed':sum(r['status']=='failed' for r in rows),'calls':len(calls),
            'items_with_retry':sum(r['attempts']>1 for r in rows),'inference_call_seconds':sum(m['elapsed_seconds'] for m in calls),
            'input_tokens':sum(m.get('input_tokens',0) or 0 for m in calls),'output_tokens':sum(m.get('output_tokens',0) or 0 for m in calls),
            'estimated_api_usd':str(sum((Decimal(m.get('cost_usd','0')) for m in calls),Decimal(0))) if metadata['engine']=='luna' else None,
            'local_electricity_usd':None,'human_review_minutes':None})
    originals=outputs[PILOTS[1]];repeated=[outputs[r] for r in REPEATS];stability=[]
    for i,record in originals.items():
        versions=[record]+[r[i] for r in repeated]
        events=[tuple(v['event'].get(f) for f in ['attendance_mode','starts_at','ends_at']) if v['event'] else None for v in versions]
        stability.append({'item_id':i,'scope_identical':len({v['reading_scope'] for v in versions})==1,
            'category_identical':len({v['category'] for v in versions})==1,'event_mode_and_instants_identical':len(set(events))==1,
            'wording_identical':len({json.dumps(v,sort_keys=True) for v in versions})==1})
    refs=read_json(baseline/'private-reference.json')['annotations'];full_dir=EVAL/'runs'/FULL
    bundle=read_json(full_dir/'library.json')
    import sqlite3
    library=sqlite3.connect(full_dir/'library-preview.sqlite');identity=dict(library.execute('SELECT item_id,article_id FROM item_identity'))
    cross=[]
    for check in read_json(ROOT/'evaluation/manifest.json')['cross_fixture_checks']:
        item_ids=[r['item_id'] for member in check['members'] for r in refs if r['fixture_key']==member['fixture_key'] and member['anchor_id'] in r['accepted_item']['anchor_ids']]
        mapped={identity[i] for i in item_ids};passed=(len(mapped)==1 if check['kind']=='repeated_event' else any(mapped<=set(t['article_ids']) for t in bundle['topics']))
        cross.append({'label':check['label'],'source_item_ids':item_ids,'persistent_ids':sorted(mapped),'passed':passed,'expected_answers_supplied_to_inference':False})
    library.close()
    frequency={'alphasignal':24,'the-code':24,'tldr':39,'superhuman':28,'tds':15,'kdnuggets':7,'medium':29,'ai-report':4}
    def sender(key):return re.sub(r'-\d{4}-\d{2}-\d{2}$','',key).replace('kdnuggets-webinar','kdnuggets').replace('tldr-ai','tldr')
    stats=defaultdict(lambda:{'fixture_keys':set(),'reading_usd':0.,'inventory_usd':0.})
    by_item={r['item_id']:r for r in refs}
    for path in (full_dir/'items').glob('*/attempt-*/*/metrics.json'):
        ref=by_item[path.parts[-4]];s=stats[sender(ref['fixture_key'])];s['fixture_keys'].add(ref['fixture_key']);s['reading_usd']+=float(read_json(path)['cost_usd'])
    editorial=read_json(EVAL/'editorial-v2/report.json')
    for row in editorial['results']:
        key=row['fixture_key'];d=EVAL/'editorial-v2'/key;s=stats[sender(key)]
        s['inventory_usd']+=float(read_json(d/'metrics.json')['cost_usd'])
        # Real model accounting repairs are included; erroneous footer-guard retries
        # remain in the evaluation ledger but are not assumed for production.
        if row['repair_used']:s['inventory_usd']+=float(read_json(d/'repair-1/metrics.json')['cost_usd'])
    daily_read=sum(s['reading_usd']/len(s['fixture_keys'])*frequency[k]/28 for k,s in stats.items())
    daily_inventory=sum(s['inventory_usd']/len(s['fixture_keys'])*frequency[k]/28 for k,s in stats.items())
    synthesis=sum(float(read_json(full_dir/d/'metrics.json')['cost_usd']) for d in ['topic-inference','experimental-briefing'])
    ledger=store.db.execute('SELECT reserved,actual,status FROM reservations WHERE evaluation=?',('phase3',)).fetchall()
    spent=sum((Decimal(r[1]) for r in ledger if r[2]=='settled'),Decimal(0));held=sum((Decimal(r[0]) for r in ledger if r[2]!='settled'),Decimal(0))
    for s in stats.values():s['fixture_keys']=sorted(s['fixture_keys'])
    result={'generated_at':utcnow(),'baseline_sha256':file_sha256(baseline/'manifest.json'),'metrics':metrics,
        'recommended_default':'luna','automatic_cloud_fallback':False,'stability':stability,'cross_fixture_checks':cross,
        'library_counts':{k:len(v) for k,v in bundle.items() if isinstance(v,list)},
        'monthly_projection':{'days':30,'sender_weighted_reading_usd':daily_read*30,'sender_weighted_inventory_usd':daily_inventory*30,
            'topics_plus_briefing_using_full_test_cost_every_day_usd':synthesis*30,
            'total_usd':(daily_read+daily_inventory+synthesis)*30,'budget_ceiling_usd':5,
            'assumptions':'28-day delivery counts weighted by two selected fixtures per sender. Reuse full 16-email topic-call cost and October28 briefing cost daily as a conservative synthesis allowance. Actual daily variability, taxes, audio/deep dives and unrelated account usage excluded.',
            'by_sender':dict(stats)},
        'budget':{'all_evaluation_settled_usd':str(spent),'unsettled_reserved_usd':str(held),'evaluation_limit_usd':'1.00','monthly_limit_usd':'5.00'},
        'human_numeric_rubric_scores_available':False,'human_pilot_usability_approval':True,'human_full_run_review_count':None,
        'source_check_artifact':'runs/'+FULL+'/source-audit-review.json',
        'editorial_stability':read_json(EVAL/'editorial-stability.json') if (EVAL/'editorial-stability.json').exists() else None,
        'ai_report_selectivity_refinement':read_json(EVAL/'ai-report-selection-v3/report.json') if (EVAL/'ai-report-selection-v3/report.json').exists() else None,
        'production_deployment_enabled':False}
    write_json(EVAL/'results.json',result)
    return result
