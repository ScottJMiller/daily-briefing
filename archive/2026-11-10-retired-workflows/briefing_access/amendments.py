"""Explicit human review decisions, kept separate from immutable source fixtures."""

import re

from .storage import PRIVATE, ROOT, file_sha256, read_json


def load_amendments():
    path = PRIVATE/'phase2/review-amendments.json'
    if not path.exists():
        return {"notes":{},"access":{},"retry_urls":[],"related":[],"accepted":{}}
    data = read_json(path)
    for name,digest in data['notes'].items():
        source=(ROOT/name).resolve()
        if not source.is_relative_to(PRIVATE.resolve()) or file_sha256(source)!=digest:
            raise ValueError('Review notes changed after amendment preparation: '+name+'; review the new notes before replaying their decisions.')
    if file_sha256(PRIVATE/'phase2/inventory.json') != data['inventory_sha256']:
        raise ValueError('The inventory differs from the reviewed amendments.')
    return data


def apply_access_review(result, amendments, reader):
    decision = amendments.get('access',{}).get(result['original_url'])
    if not decision:
        return result
    # Human review cannot turn an inaccessible response into captured article text.
    if result['status'] not in {'full_text','excerpt_only'} or not result['text_path']:
        return result
    if result.get('human_review',{}).get('notes_sha256') == amendments['notes'][decision['notes_path']]:
        return result
    text=(ROOT/result['text_path']).read_text()
    if decision.get('trim_end'):
        end=text.find(decision['trim_end'])
        if end<0:
            raise ValueError('Reviewed end marker is missing from captured text.')
        text=text[:end+len(decision['trim_end'])].rstrip()
    prior=result['status']
    result={**result,'status':'full_text','reason':decision['reason'],'preview':text[:1600],'word_count':len(re.findall(r'\b\w+\b',text))}
    result['flags']=list(dict.fromkeys(result['flags']+['human_verified_full_text']))
    result['human_review']={"notes_path":decision['notes_path'],"notes_sha256":amendments['notes'][decision['notes_path']],"locator":decision['locator'],"previous_status":prior,"reason":decision['reason']}
    return reader._save(reader.cache_path(result['original_url']),result,text=text)
