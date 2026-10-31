"""Newly selected mail and live-reader checks, separate from the frozen corpus."""
import datetime as dt
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr,parsedate_to_datetime
import json
import mailbox
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from briefing_access.mail import stable_mailbox_copy,normalize_message
from briefing_access.fetch import Reader
from briefing_access.urls import action_url
from briefing_access.storage import ROOT,private_dir,read_json,write_json,write_private,file_sha256,utcnow
from .baseline import EVAL,Sanitizer
from .editorial import packet,SCHEMA,SYSTEM,validate_inventory
from .task_api import invoke

def capture():
    directory=private_dir(EVAL/'holdout-v1')
    manifest_path=directory/'manifest.json'
    if manifest_path.exists():return read_json(manifest_path)
    sources=read_json(ROOT/'config/sources.json')['sources']
    registry={a:s for s in sources for a in s['sender_addresses']}
    selectors={'editor1@kdnuggets.com':dt.date(2026,10,29),
               'superhumancode@news.codenewsletter.ai':dt.date(2026,10,30),
               'noreply@medium.com':dt.date(2026,10,30)}
    chosen={}
    mailbox_path=Path('/home/scottjmiller/.thunderbird/pwbp4k35.default-esr/ImapMail/imap.gmail.com/Daily Briefing')
    with stable_mailbox_copy(mailbox_path,directory) as (snapshot,evidence):
        box=mailbox.mbox(snapshot,create=False)
        try:
            for key in box.iterkeys():
                with box.get_file(key) as handle:raw=handle.read()
                headers=BytesParser(policy=policy.default).parsebytes(raw,headersonly=True)
                sender=parseaddr(str(headers.get('From','')))[1].lower()
                if sender not in selectors:continue
                try:
                    if int(headers.get('X-Mozilla-Status','0'),16)&8:continue
                    stamp=parsedate_to_datetime(str(headers.get('Date',''))).astimezone(ZoneInfo('America/New_York'))
                except (ValueError,TypeError):continue
                if stamp.date()!=selectors[sender]:continue
                # Fixed selector: earliest matching message on this sender/date, before model output.
                if sender not in chosen or stamp<chosen[sender][0]:chosen[sender]=(stamp,raw)
        finally:box.close()
    records=[]
    for sender,(stamp,raw) in chosen.items():
        message=normalize_message(raw,sources)
        path=directory/'messages'/message['id']
        write_private(path/'original.eml',raw)
        write_json(path/'normalized.json',message)
        records.append({'message_id':message['id'],'source_id':message['source_id'],'sender':sender,
                        'subject':message['subject'],'sent_at':message['sent_at'],
                        'raw_sha256':file_sha256(path/'original.eml'),
                        'normalized_sha256':file_sha256(path/'normalized.json')})
    manifest={'captured_at':utcnow(),'selected_before_model_output':True,'selectors':{k:str(v) for k,v in selectors.items()},
              'records':records,'mailbox_copy':evidence,'source_mailbox_mutated_by_reader':False,
              'fixed_baseline_modified':False,'selection_limitations':'Three new messages; not a representative layout or long-term access sample.'}
    write_json(manifest_path,manifest)
    return manifest

def evaluate():
    manifest=capture()
    directory=EVAL/'holdout-v1'
    config=read_json(ROOT/'config/phase3.json')
    sources={s['id']:s for s in read_json(ROOT/'config/sources.json')['sources']}
    reader=Reader(directory/'access',timeout=12)
    results=[]
    for spec in manifest['records']:
        root=directory/'messages'/spec['message_id']
        message=read_json(root/'normalized.json')
        payload=packet(message,sources[message['source_id']])
        output=root/'inventory'
        inventory=read_json(output/'result.json') if (output/'result.json').exists() else invoke(SYSTEM,payload,SCHEMA,config,output,8192)
        error=None
        try:validate_inventory(payload,inventory)
        except ValueError as exc:error=str(exc)
        selected={a for item in inventory['items'] for a in item['read_anchor_ids']}
        links={l['anchor_id']:l for l in message['links']}
        titles={links[a]['url']:item['title'] for item in inventory['items'] for a in item['read_anchor_ids']}
        selected_links=[links[a] for a in selected if a in links]
        # The shared reader also checks mail/account-changing URL paths at every redirect.
        safe=[l for l in selected_links if not action_url(l['url']) and
              not re.fullmatch(r'(?:unsubscribe|update preferences|manage preferences|why did I get this\??)',l['text'].strip(),re.I)]
        print('HOLDOUT',spec['subject'],'selected reads',len(safe),'inventory error',error,flush=True)
        def progress(done,total,result):print('  LIVE',done,'/',total,result['status'],result.get('transport') or result['method'],flush=True)
        fetched=reader.fetch_many([l['url'] for l in safe],workers=4,progress=progress,
                alternatives={l['url']:l['alternative'] for l in safe if l.get('alternative')},titles=titles)
        write_json(root/'access-results.json',{'results':list(fetched.values())})
        results.append({'message_id':spec['message_id'],'subject':spec['subject'],'inventory_error':error,
                        'content_items':len(inventory['items']),'selected_links':len(selected),
                        'policy_rejected_control_links':len(selected_links)-len(safe),
                        'outcomes':[{'id':r['id'],'status':r['status'],'method':r['method'],'transport':r.get('transport'),
                                     'content_scope':r.get('content_scope'),'reason':r['reason']} for r in fetched.values()]})
        write_json(directory/'report.json',{'results':results,'inference_engine':config['cloud_model'],
            'reference_review_status':'Agent source inspection pending; no human numeric scores claimed.',
            'shared_reader_used':True,'requests_curl_fallback':True,'account_or_calendar_writes':False})
    return directory


def summarize_cached():
    """Inspect the already captured holdout; do not fetch or change its selection."""
    from .contract import SCHEMA as NOTE_SCHEMA, SYSTEM as NOTE_SYSTEM, validate_result
    directory=EVAL/'holdout-v1';manifest=read_json(directory/'manifest.json')
    config=read_json(ROOT/'config/phase3.json');sources={s['id']:s for s in read_json(ROOT/'config/sources.json')['sources']}
    report=read_json(directory/'report.json');reviews=[]
    for spec in manifest['records']:
        root=directory/'messages'/spec['message_id'];message=read_json(root/'normalized.json')
        inventory=read_json(root/'inventory/result.json');validate_inventory(packet(message,sources[message['source_id']]),inventory)
        next(r for r in report['results'] if r['message_id']==spec['message_id'])['inventory_error']=None
        captures=read_json(root/'access-results.json')['results']
        chosen=[]
        if inventory['items'][0]['kind']=='event':chosen=[(inventory['items'][0],None)]
        else:
            seen=set()
            for capture in captures:
                if capture['status'] not in {'full_text','excerpt_only','title_only'} or capture['status'] in seen:continue
                seen.add(capture['status'])
                anchors={l['anchor_id'] for l in message['links'] if l['url']==capture['original_url']}
                item=next((i for i in inventory['items'] if anchors&set(i['anchor_ids'])),None)
                if item:chosen.append((item,capture))
                if sources[message['source_id']]['name']=='The Code':break
        for number,(item,capture) in enumerate(chosen):
            sanitizer=Sanitizer();scope={'full_text':'full_text','excerpt_only':'excerpt','title_only':'title_only'}.get(capture['status'],'newsletter_only') if capture else 'newsletter_only'
            text=(ROOT/capture['text_path']).read_text() if capture and capture.get('text_path') else message['body_text'] if not capture else item['title']
            identifier=str(__import__('uuid').uuid5(__import__('uuid').NAMESPACE_URL,spec['message_id']+'|'+item['title']))
            payload={'item_id':identifier,'title':item['title'],'kind':'event' if item['kind']=='event' else 'article',
                'newsletter':sources[message['source_id']]['name'],'email_date':message['sent_at'],'reading_scope':scope,
                'documents':[{'evidence_id':'H'+file_sha256(root/'normalized.json')[:15]+str(number),'scope':scope,'text':sanitizer(text),'part':1}]}
            output=root/'summaries'/str(number)
            record=read_json(output/'result.json') if (output/'result.json').exists() else invoke(NOTE_SYSTEM,payload,NOTE_SCHEMA,config,output,1536)
            error=None
            try:validate_result(payload,record)
            except ValueError as exc:error=str(exc)
            reviews.append({'message_id':spec['message_id'],'item_id':identifier,'title':item['title'],'reading_scope':scope,
                'validation_error':error,'record':record,'source_capture_id':capture['id'] if capture else None,'source_sha256':hashlib_text(text)})
            write_json(output/'source-packet.json',payload)
    report['reference_review_status']='New inventory anchor accounting validated. Representative cached-source summaries generated; agent factual inspection is recorded separately.'
    write_json(directory/'report.json',report)
    write_json(directory/'summary-checks.json',{'items':reviews,'sources_refetched':False,'selection_changed_after_output':False,'human_numeric_scores':None})
    return directory


def hashlib_text(text):
    import hashlib
    return hashlib.sha256(text.encode()).hexdigest()
