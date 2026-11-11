"""Mechanical review flags; never a substitute for source-grounded human scoring."""
import json
from datetime import datetime
from pathlib import Path

from briefing_access.storage import read_json, write_json
from .contract import validate_result

def audit(baseline, run_directory, store):
    metadata=read_json(run_directory/'run.json')
    refs={a['item_id']:a for a in read_json(baseline/'private-reference.json')['annotations']}
    output=[]
    for task in store.rows(metadata['run_id']):
        if task['status']!='done':
            output.append({'item_id':task['item'],'flags':['task_not_completed'],'error':task['error']})
            continue
        value=json.loads(task['result']);record=value['record']
        packet=read_json(baseline/'packets'/(task['item']+'.json'))
        flags=[]
        validate_result(packet,record)
        title=record['title'].casefold().strip()
        if title!=packet['title'].casefold().strip() and not any(title in d['text'].casefold() for d in packet['documents']):
            flags.append('generated_title_not_observed_verbatim')
        if record['event']:
            expected=(refs[task['item']].get('event_reference') or {})
            for field,expected_field in [('starts_at','expected_starts_at'),('ends_at','expected_ends_at')]:
                if expected.get(expected_field):
                    actual=record['event'].get(field)
                    if actual is None or datetime.fromisoformat(actual.replace('Z','+00:00'))!=datetime.fromisoformat(expected[expected_field].replace('Z','+00:00')):
                        flags.append('event_instant_mismatch_'+field)
            if expected.get('attendance_mode') and record['event']['attendance_mode']!=expected['attendance_mode']:
                flags.append('event_mode_mismatch')
        prose=[record['takeaway']]+[c['text'] for k in ['findings','practical_value','limitations'] for c in record[k]]
        words=sum(len(t.split()) for t in prose)
        if words>250:flags.append('over_250_words')
        if packet['reading_scope']=='abstract' and not refs[task['item']]['pdf_urls']:
            flags.append('paper_pdf_reference_missing')
        output.append({'item_id':task['item'],'flags':flags,'word_count':words,
                       'scope_validated':True,'claims_fact_checked':False})
    report={'automatic_checks_only':True,'items':output,
            'flagged_items':sum(bool(r['flags']) for r in output),'human_acceptance':'pending'}
    write_json(run_directory/'mechanical-audit.json',report)
    return report
