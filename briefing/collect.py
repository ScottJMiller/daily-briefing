"""Read-only Thunderbird collection, explicit initial floor and stable identities."""
from datetime import datetime,timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr,parsedate_to_datetime
import json
import mailbox
from pathlib import Path
import uuid

from briefing_access.mail import normalize_message,stable_mailbox_copy
from briefing_access.storage import ROOT,private_dir,read_json,write_json,write_private,sha256,relative,utcnow
from .settings import instant


def received_at(headers):
    for header in headers.get_all('Received',[]):
        try:
            value=parsedate_to_datetime(str(header).rsplit(';',1)[-1].strip())
            if value.tzinfo:return value.isoformat()
        except (ValueError,TypeError):pass
    return None


def store_message(state,raw,sources,run_id=None):
    normalized=normalize_message(raw,sources)
    if normalized['source_id'] is None:raise ValueError('Unrecognized or ambiguous newsletter edition.')
    if not normalized['sent_at'] or datetime.fromisoformat(normalized['sent_at']).tzinfo is None:
        raise ValueError('Newsletter has no valid sent date; retained as a collection error.')
    if state.db.execute('SELECT 1 FROM mail_work WHERE id=?',(normalized['id'],)).fetchone():return normalized['id']
    headers=BytesParser(policy=policy.default).parsebytes(raw,headersonly=True)
    identifier=normalized['id'];now=utcnow();directory=state.directory/'messages'/identifier
    original=directory/'original.eml';copy=directory/'normalized.json'
    # First-seen evidence is immutable. Thunderbird delivery/status headers may
    # change later, while Message-ID and article discoveries remain stable.
    if not original.exists():write_private(original,raw);write_json(copy,normalized)
    else:normalized=read_json(copy)
    external=str(headers.get('Message-ID','')).strip()
    arrival=received_at(headers)
    message={'id':identifier,'created_at':now,'updated_at':now,'source_id':normalized['source_id'],
        'external_message_id_sha256':sha256(external.encode()) if external else None,
        'sender_address':normalized['sender_address'],'subject':normalized['subject'],'sent_at':normalized['sent_at'],
        'received_at':arrival,'received_at_basis':'received_header' if arrival else 'unknown',
        'raw_path':relative(original),'raw_sha256':sha256(original.read_bytes()),
        'normalized_path':relative(copy),'normalized_sha256':sha256(copy.read_bytes()),'state':'pending'}
    bundle={'schema_version':'1.0.0','bundle_kind':'export','sources':sources,'messages':[message]}
    state.apply(bundle,'collect:'+identifier)
    with state.db:
        state.db.execute('INSERT OR IGNORE INTO seen_mail VALUES (?,0)',(identifier,))
        state.db.execute('INSERT OR IGNORE INTO mail_work VALUES (?, ?, ?,NULL,?)',(identifier,'pending',relative(copy),run_id))
    return identifier


def collect(state,config,run_id,since=None,mailbox_path=None):
    source=Path(mailbox_path or config.get('mailbox') or '').expanduser()
    if not mailbox_path and not config.get('mailbox'):raise ValueError('Configure mailbox in config/local.json or pass --mailbox.')
    if not source.is_file():raise ValueError('Thunderbird mailbox file is unavailable: '+str(source))
    if source.suffix.lower()=='.msf':raise ValueError('Use the mailbox file, not the .msf index.')
    floor=state.get('initial_since')
    first=floor is None
    if first and not since:raise ValueError('First run requires --since YYYY-MM-DD; historical mail is not automatically backfilled.')
    if since and floor and instant(since)<instant(floor):raise ValueError('Historical backfill requires a separate explicit import; the collection floor cannot move backward.')
    floor=floor or instant(since).isoformat()
    sources=read_json(ROOT/'config/sources.json')['sources'];senders={a for s in sources for a in s['sender_addresses']}
    found=[];excluded=[];errors=[];seen=[]
    with stable_mailbox_copy(source,state.directory/'mailbox-snapshots') as (snapshot,evidence):
        box=mailbox.mbox(snapshot,create=False)
        try:
            for key in box.iterkeys():
                with box.get_file(key) as handle:raw=handle.read()
                headers=BytesParser(policy=policy.default).parsebytes(raw,headersonly=True)
                sender=parseaddr(str(headers.get('From','')))[1].lower()
                if sender not in senders:continue
                try:
                    if int(headers.get('X-Mozilla-Status','0'),16)&8:continue
                except ValueError:pass
                external=str(headers.get('Message-ID','')).strip()
                identifier=str(uuid.uuid5(uuid.NAMESPACE_URL,'daily-briefing:message:'+external)) if external else normalize_message(raw,sources)['id']
                existing=state.db.execute('SELECT initial_excluded FROM seen_mail WHERE id=?',(identifier,)).fetchone()
                if existing:continue
                try:
                    date=parsedate_to_datetime(str(headers.get('Date','')))
                    if date.tzinfo is None:raise ValueError('Naive email date.')
                    if first and date<instant(floor):excluded.append(identifier);continue
                    found.append(store_message(state,raw,sources,run_id))
                except (ValueError,TypeError) as exc:
                    directory=state.directory/'collection-errors'/sha256(raw)
                    write_private(directory/'original.eml',raw)
                    write_json(directory/'error.json',{'error':str(exc),'first_seen':utcnow()})
                    errors.append({'message_id':identifier,'error':str(exc)})
        finally:box.close()
    with state.db:
        state.db.executemany('INSERT OR IGNORE INTO seen_mail VALUES (?,1)',[(i,) for i in excluded])
        state.db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',('initial_since',json.dumps(floor)))
        state.db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',('last_collection',json.dumps(utcnow())))
    report={'collected_at':utcnow(),'new_message_ids':found,'initial_excluded_count':len(excluded),'errors':errors,
        'initial_since':floor,'snapshot':evidence,'reader_writes_to_mailbox':False,
        'late_mail_policy':'After the initial snapshot, admit unseen identities even if Date is old; pre-existing historical identities remain excluded.'}
    write_json(state.directory/'collection-reports'/(str(uuid.uuid4())+'.json'),report)
    return report
