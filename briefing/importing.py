"""Copy the user-accepted Luna library into independent production storage."""
import copy
import json
from pathlib import Path
import sqlite3

from briefing_access.storage import ROOT,read_json,write_json,write_private,file_sha256,relative,utcnow
from briefing_access.urls import clean_url
from briefing_eval.library import validate

ACCEPTED_RUN='2026-10-31T031256-967604+0000-luna-full'


def import_phase3(state):
    if state.get('phase3_import'):return state.get('phase3_import')
    source=ROOT/'evaluation/private/phase3/runs'/ACCEPTED_RUN
    if not (source/'library.json').exists():raise ValueError('The accepted Phase-3 Luna library is not available in this checkout.')
    bundle=read_json(source/'library.json');validate(bundle)
    depths=read_json(source/'library-depth.json')['records'];copied={}
    def relocate(value,key=None):
        if isinstance(value,dict):return {k:relocate(v,k) for k,v in value.items()}
        if isinstance(value,list):return [relocate(v,key) for v in value]
        if isinstance(value,str):
            if key and key.endswith('_path'):
                old=(ROOT/value).resolve()
                if old.is_relative_to(ROOT) and old.is_file():
                    if value not in copied:
                        digest=file_sha256(old);target=state.directory/'imports/phase3/snapshots'/(digest+''.join(old.suffixes))
                        write_private(target,old.read_bytes());copied[value]=relative(target)
                    return copied[value]
            if key=='locator':
                for old,new in copied.items():value=value.replace(old,new)
        return value
    # Relocate file fields before evidence locators to retain valid provenance.
    bundle=relocate(bundle);depths=relocate(depths);bundle=relocate(bundle)
    bundle['bundle_kind']='export'
    for message in bundle['messages']:message['state']='completed'
    aliases={}
    connection=sqlite3.connect('file:'+str(source/'library-preview.sqlite')+'?mode=ro',uri=True)
    try:aliases=dict(connection.execute('SELECT item_id,article_id FROM item_identity'))
    finally:connection.close()
    state.apply(bundle,'accepted-phase3-import')
    article_map={a['id']:a for a in state.records('articles')}
    candidates={}
    with state.db:
        for d in depths:
            original=d['item_id'];identifier=aliases.get(original,original)
            d={**d,'item_id':identifier,'source_item_id':original,'user_accepted_phase3':True}
            state.db.execute('INSERT OR REPLACE INTO depth_history VALUES (?,?,?)',('phase3:'+original,identifier,json.dumps(d)))
            article=article_map.get(identifier)
            matches=article and any(c.get('text_sha256')==article['retrieval']['snapshot_sha256'] for c in d['accepted_access_records'] if c.get('text_sha256'))
            if identifier not in candidates or matches:candidates[identifier]=d
            for capture in d['accepted_access_records']:
                for field in ['original_url','direct_url','resolved_url','canonical_url']:
                    if capture.get(field):state.db.execute('INSERT OR IGNORE INTO captures VALUES (?,?)',(clean_url(capture[field]),json.dumps(capture)))
        for identifier,d in candidates.items():state.db.execute('INSERT OR REPLACE INTO depth VALUES (?,?)',(identifier,json.dumps(d)))
        for message in bundle['messages']:
            state.db.execute('INSERT OR IGNORE INTO seen_mail VALUES (?,0)',(message['id'],))
            state.db.execute('INSERT OR IGNORE INTO mail_work VALUES (?, ?, ?,NULL,NULL)',(message['id'],'completed',message['normalized_path']))
    receipt={'imported_at':utcnow(),'source_run':ACCEPTED_RUN,'user_accepted_phase3':True,
        'source_library_sha256':file_sha256(source/'library.json'),'copied_files':len(copied),
        'articles':len(bundle['articles']),'events':len(bundle['events']),'topics':len(bundle['topics']),
        'collection_floor_set':False,'original_evaluation_changed':False}
    state.set('phase3_import',receipt);state.dump();write_json(state.directory/'imports/phase3/receipt.json',receipt)
    return receipt
