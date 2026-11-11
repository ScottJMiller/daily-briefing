"""Explicit reading-only recovery of a saved run's unfinished email selection."""
import uuid
from briefing_access.storage import ROOT,read_json,write_json,utcnow
from .reading import Sources
from .runner import process_message,put_record


def retry_reading(state,client,config,source_run):
    path=state.directory/'runs'/source_run/'job.json'
    if path.exists() and read_json(path).get('pipeline')=='discovery-production-1':
        from .discovery import retry_reading as discovery_retry
        return discovery_retry(state,client,config,source_run)
    uuid.UUID(source_run)
    original=state.resolve(source_run,('runs',))[1]
    job=read_json(state.directory/'runs'/source_run/'job.json')
    selected=set(original['selected_message_ids'])
    pending=[r for r in state.pending() if r['id'] in selected]
    identifier=str(uuid.uuid4());client.run_id=identifier
    report={'id':identifier,'kind':'retry_mail','source_run':source_run,'date':job['date'],
            'started_at':utcnow(),'selected_messages':len(pending),'completed_messages':0,'errors':[],
            'mailbox_checked':False,'edition_published':False}
    registry={s['id']:s for s in read_json(ROOT/'config/sources.json')['sources']}
    messages={m['id']:m for m in state.records('messages')};reader=Sources(state)
    for row in pending:
        try:report['errors']+=process_message(state,client,reader,row['id'],registry[messages[row['id']]['source_id']],identifier,retry=True)
        except Exception as exc:
            error=type(exc).__name__+': '+str(exc);report['errors'].append(error)
            with state.db:state.db.execute("UPDATE mail_work SET status='failed',error=? WHERE id=?",(error,row['id']))
            message=messages[row['id']];message.update(state='failed',updated_at=utcnow())
            put_record(state,'messages',message,identifier+':reading-failed:'+row['id'])
        status=state.db.execute('SELECT status FROM mail_work WHERE id=?',(row['id'],)).fetchone()[0]
        report['completed_messages']+=status=='completed'
    report.update(status='succeeded' if not report['errors'] and report['completed_messages']==len(pending) else 'partial',finished_at=utcnow())
    write_json(state.directory/'reading-retries'/identifier/'report.json',report);state.dump()
    return report
