"""Access limitations remain visible after a scoped reading task completes."""
from collections import Counter
import json
from briefing_access.outcomes import diagnose


def retrieval_report(state,message_ids):
    tasks={json.loads(r['payload'])['id']:r for r in state.db.execute('SELECT * FROM item_work') if r['message_id'] in message_ids}
    captures={};limitations=[]
    for row in state.db.execute('SELECT item_id,payload FROM depth'):
        if row['item_id'] not in tasks:continue
        depth=json.loads(row['payload']);task=tasks[row['item_id']];item=json.loads(task['payload'])
        for capture in depth.get('accepted_access_records',[]):
            outcome=diagnose(capture);captures[capture['id']]=outcome
            if capture['status'] in {'fetch_failed','login_required','unavailable'} or outcome['cause']=='no_link':
                limitations.append({'item_id':row['item_id'],'title':item['title'],'task_status':task['status'],
                    'reading_scope':depth['reading_scope'],'capture_id':capture['id'],**outcome})
    return {'saved_access_records':len(captures),'outcomes':dict(Counter(c['cause'] for c in captures.values())),
            'limitations':limitations}
