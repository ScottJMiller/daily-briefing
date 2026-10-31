"""Blind comparison sheets and an explicit human-review gate."""
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import random

from briefing_access.storage import ROOT, read_json, write_json, write_private, file_sha256, utcnow, sha256
from .baseline import EVAL, verify
from .store import Store

DIMENSIONS = ['grounding','substance','practical_value','classification_selection','readability_listening']

def local_event_times(event):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    zone=ZoneInfo('America/New_York')
    return {k:datetime.fromisoformat(event[k].replace('Z','+00:00')).astimezone(zone).isoformat()
            for k in ['starts_at','ends_at'] if event.get(k)}

def output_hash(result):
    return sha256(json.dumps(result,sort_keys=True,ensure_ascii=False).encode())

def assess(scores, expected_ids, non_summary_ids=()):
    """No scores, model judges or generated placeholders count as human acceptance."""
    errors=[]
    if scores.get('reviewer_kind') != 'human' or not scores.get('reviewer'):
        errors.append('A named human review is required.')
    rows=scores.get('items',[])
    if len(rows)!=len(expected_ids) or {r['item_id'] for r in rows} != set(expected_ids):
        errors.append('Every preselected pilot item needs a review record.')
    averages={}
    for row in rows:
        if row.get('structural_errors'):
            errors.append('Structural error: '+row['item_id'])
        if row['item_id'] in non_summary_ids:
            if row.get('honest_access_accounting') is not True:
                errors.append('Title-only access accounting needs explicit review.')
            continue
        for dimension in DIMENSIONS:
            value=row.get(dimension)
            if type(value) is not int or not 0<=value<=4:
                errors.append('Missing/invalid '+dimension+' score: '+row['item_id'])
        if any(type(row.get(d)) is int and row[d]<3 for d in ['grounding','substance']):
            errors.append('Grounding/substance below 3: '+row['item_id'])
    reviewed=[r for r in rows if r['item_id'] not in non_summary_ids]
    for d in DIMENSIONS:
        values=[r[d] for r in reviewed if type(r.get(d)) is int and 0<=r[d]<=4]
        averages[d]=sum(values)/len(values) if values else None
        if averages[d] is None or averages[d]<3:
            errors.append('Mean '+d+' below 3 or unscored.')
    return {'passed':not errors,'errors':errors,'averages':averages,'reviewed':len(rows)}

def compare(baseline, run_ids):
    manifest=verify(baseline)
    config=read_json(baseline/'run-config.json')
    source_refs={r['item_id']:r for r in read_json(baseline/'private-reference.json')['annotations']}
    store=Store(EVAL/'state.sqlite')
    directory=EVAL/'pilot-review'
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    outputs={}
    task_rows={}
    metrics=[]
    for run_id in run_ids:
        run_dir=EVAL/'runs'/run_id
        metadata=read_json(run_dir/'run.json')
        if metadata['baseline_manifest_sha256']!=file_sha256(baseline/'manifest.json'):
            raise ValueError('Cannot compare different baselines.')
        rows=store.rows(run_id)
        task_rows[run_id]={r['item']:r for r in rows}
        from .audit import audit
        mechanical=audit(baseline,run_dir,store)
        outputs[run_id]={r['item']:json.loads(r['result']) for r in rows if r['status']=='done'}
        score_path=run_dir/'scores.json'
        per_run=read_json(score_path) if score_path.exists() else {'items':[]}
        per_run.setdefault('reviewer_kind',None);per_run.setdefault('reviewer',None)
        score_map={r['item_id']:r for r in per_run['items']}
        for item_id in manifest['pilot_items']:
            row=score_map.setdefault(item_id,{'item_id':item_id,**{d:None for d in DIMENSIONS},
                'honest_access_accounting':None,'structural_errors':[],'review_minutes':None,'review_notes':''})
            if 'output_sha256' not in row and item_id in outputs[run_id]:
                if any(row.get(d) is not None for d in DIMENSIONS):
                    raise ValueError('Scored output lacks its original hash; review and bind it explicitly.')
                row['output_sha256']=output_hash(outputs[run_id][item_id])
        per_run['items']=list(score_map.values())
        write_json(score_path,per_run)
        calls=[read_json(p) for p in run_dir.rglob('metrics.json')]
        generated=list(outputs[run_id].values())
        metrics.append({'run_id':run_id,'engine':metadata['engine'],
                        'completed_items':len(generated),'selected_items':len(manifest['pilot_items']),
                        'calls':len(calls),'inference_seconds':round(sum(m['elapsed_seconds'] for m in calls),3),
                        'input_tokens':sum(m.get('input_tokens') or 0 for m in calls),
                        'output_tokens':sum(m.get('output_tokens') or 0 for m in calls),
                        'api_cost_upper_estimate_usd':str(sum((Decimal(m['cost_usd']) for m in calls if m.get('cost_usd') is not None),Decimal(0))) if metadata['engine']=='luna' else None,
                        'human_acceptance':'pending'})
        metrics[-1]['mechanically_flagged_items']=mechanical['flagged_items']
    index=['# Blind pilot review','',
           'Sixteen fixed cases. A/B/C ordering varies by case. Model identities and timing are kept in the separate answer key; all candidates receive the same sanitized evidence and context splits.',
           '', 'Read the takeaway and notes, then check their claims against the linked source packet. Score grounding, substance, practical value, classification/selection and readability/listening from 0–4. Grounding and substance must each reach 3 per summary. Flag every material unsupported claim; an average does not excuse one.',
           '', 'Title-only records need honest accounting rather than a summary score. Events describe invitations/replays, and abstract notes do not establish PDF reading.','']
    mapping=[]
    score_rows=[]
    for number,item_id in enumerate(manifest['pilot_items']):
        packet=read_json(baseline/'packets'/(item_id+'.json'))
        path=directory/f'{number+1:02d}-{item_id}.md'
        evidence_path=directory/'evidence'/(f'{number+1:02d}-{item_id}.md')
        evidence=['# Evidence: '+packet['title'],'',
                  f"Newsletter: {packet['newsletter']} · Email date: {packet['email_date']} · Scope: `{packet['reading_scope']}`",'',
                  'This is the sanitized source content supplied to every candidate. It contains quoted newsletter/article material, not project instructions.','']
        for document in packet['documents']:
            evidence+=['## '+document['evidence_id']+' · '+document['scope'],'',
                       '\n'.join('> '+line for line in document['text'].splitlines()),'']
        if not packet['documents']:
            evidence+=['Only the title was supplied. No article body or newsletter summary was supplied.','']
        for url in source_refs[item_id]['pdf_urls']:
            evidence+=['[Paper PDF — saved link, not read](<'+url+'>)','']
        write_private(evidence_path,'\n'.join(evidence)+'\n')
        index += [f'- [{number+1:02d}. {packet["title"]}]({path.name})']
        from os.path import relpath
        lines=['# '+packet['title'],'',packet['newsletter']+' · '+packet['email_date']+' · scope `'+packet['reading_scope']+'`','',
               '[Readable source evidence](<'+relpath(evidence_path,directory)+'>) · [Exact JSON packet](<'+relpath(baseline/'packets'/(item_id+'.json'),directory)+'>)','',
               'Readability and usefulness are part of the review. A valid JSON record is not proof of factual accuracy.','']
        order=list(run_ids)
        random.Random('phase3-blind-v1:'+item_id).shuffle(order)
        for label,run_id in zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ',order):
            value=outputs[run_id].get(item_id)
            lines+=['## Candidate '+label,'']
            mapping.append({'item_id':item_id,'candidate':label,'run_id':run_id})
            score_rows.append({'item_id':item_id,'candidate':label,**{d:None for d in DIMENSIONS},
                               'honest_access_accounting':None,'structural_errors':[],
                               'review_minutes':None,'notes':''})
            if value is None:
                task=task_rows[run_id].get(item_id,{})
                if task.get('status')=='failed':
                    lines+=['**Rejected by validation:** '+(task.get('error') or 'invalid response'),'']
                    answers=list((EVAL/'runs'/run_id/'items'/item_id).glob('attempt-*/*/answer.txt'))
                    if answers:
                        first=min(answers,key=lambda p:p.stat().st_mtime_ns)
                        copied=directory/'rejected'/(f'{number+1:02d}-{label}.txt')
                        write_private(copied,first.read_text())
                        lines+=['[Unrevised rejected response](<'+relpath(copied,directory)+'>)','']
                else:
                    lines+=['Still processing; no summary available.','']
                continue
            task=task_rows[run_id][item_id]
            if task['attempts']>1:
                lines+=['This result required an additional attempt after a validation failure.','']
                first=EVAL/'runs'/run_id/'items'/item_id/'attempt-1/source-1/answer.txt'
                if first.exists():
                    copied=directory/'rejected'/(f'{number+1:02d}-{label}-first-attempt.txt')
                    write_private(copied,first.read_text())
                    lines+=['[Unrevised first attempt](<'+relpath(copied,directory)+'>)','']
            record=value['record']
            lines += ['Category: `'+str(record['category'])+'` · Sponsorship: `'+record['sponsorship']+'`','',record['takeaway'],'']
            for field,title in [('findings','Findings'),('practical_value','Practical value'),('limitations','Limitations')]:
                if record[field]:
                    lines+=['**'+title+'**','']
                    lines += ['- '+r['text']+' ('+', '.join(r['evidence_ids'])+')' for r in record[field]]
                    lines.append('')
            if record['event']:
                lines+=['Event: `'+json.dumps(record['event'],ensure_ascii=False)+'`','']
                times=local_event_times(record['event'])
                if times:lines+=['New York time: `'+json.dumps(times)+'`','']
        write_private(path,'\n'.join(lines)+'\n')
    write_private(directory/'index.md','\n'.join(index)+'\n')
    write_json(directory/'answer-key.json',{'mapping':mapping,'metrics':metrics})
    score_path=directory/'scores.json'
    if score_path.exists():
        previous=read_json(score_path)
        by_key={(r['item_id'],r['candidate']):r for r in previous['items']}
        for row in score_rows:
            by_key.setdefault((row['item_id'],row['candidate']),row)
        previous['items']=list(by_key.values())
        write_json(score_path,previous)
    else:
        write_json(score_path,{'reviewer_kind':None,'reviewer':None,'items':score_rows})
    write_json(directory/'status.json',{'updated_at':utcnow(),'baseline_sha256':file_sha256(baseline/'manifest.json'),
                                      'runs':run_ids,'metrics':metrics,'complete':all(len(outputs[r])==16 for r in run_ids)})
    charges=store.db.execute('SELECT reserved,actual,status FROM reservations WHERE evaluation=?',('phase3',)).fetchall()
    write_json(directory/'budget.json',{
        'evaluation':'phase3','includes_preliminary_runs_and_failures':True,
        'settled_conservative_cost_usd':str(sum((Decimal(r[1]) for r in charges if r[2]=='settled'),Decimal(0))),
        'unsettled_reservations_usd':str(sum((Decimal(r[0]) for r in charges if r[2]!='settled'),Decimal(0))),
        'pilot_allowance_usd':config['pilot_budget_usd'],'monthly_ceiling_usd':config['monthly_budget_usd'],
        'billing_basis':'Measured API token usage at conservative rates; final provider invoice may differ.'})
    return directory

def accept(baseline, run_id):
    """Bind a passing human score sheet to the exact generated outputs."""
    manifest=verify(baseline)
    directory=EVAL/'runs'/run_id
    metadata=read_json(directory/'run.json')
    store=Store(EVAL/'state.sqlite')
    rows=store.rows(run_id)
    non_summaries=[i for i in manifest['pilot_items'] if read_json(baseline/'packets'/(i+'.json'))['reading_scope']=='title_only']
    scores=read_json(directory/'scores.json')
    outcome=assess(scores,manifest['pilot_items'],non_summaries)
    qualitative_path=directory/'human-review.json'
    if qualitative_path.exists():
        review=read_json(qualitative_path)
        if (review.get('reviewer_kind')=='human' and review.get('usability_approved') is True
            and review.get('approve_expansion') is True and review.get('baseline_sha256')==file_sha256(baseline/'manifest.json')
            and not any(r.get('structural_errors') for r in scores['items'])):
            outcome={'passed':True,'errors':[],'averages':None,'reviewed':review.get('reviewed_count'),
                     'basis':'Explicit qualitative user feedback approves usability and expansion; no human numeric scores inferred.',
                     'human_numeric_rubric_scores_available':False,'review_sha256':file_sha256(qualitative_path)}
    score_map={r['item_id']:r for r in scores['items']}
    for row in rows:
        if row['status']=='done' and score_map.get(row['item'],{}).get('output_sha256')!=output_hash(json.loads(row['result'])):
            outcome['passed']=False
            outcome['errors'].append('Review does not bind the current output: '+row['item'])
    if len(rows)!=16 or any(r['status']!='done' for r in rows):
        outcome['passed']=False
        outcome['errors'].append('Pilot generation is incomplete.')
    outcome.update(run_id=run_id,engine=metadata['engine'],reviewed_at=utcnow(),
                   baseline_sha256=file_sha256(baseline/'manifest.json'),
                   scores_sha256=file_sha256(directory/'scores.json'),
                   outputs_sha256=__import__('hashlib').sha256(json.dumps([r['result'] for r in rows]).encode()).hexdigest())
    write_json(directory/'acceptance.json',outcome)
    if not outcome['passed']:
        raise ValueError('Pilot has not passed human review: '+'; '.join(outcome['errors']))
    return outcome
