"""New York daily source-pack timer and inspectable job reports."""
from datetime import datetime,timezone
from pathlib import Path
import subprocess
import uuid
from zoneinfo import ZoneInfo
from briefing_access.storage import ROOT,private_dir,read_json,write_json,write_private,utcnow


def readiness_rules(config):
    rules={**{'expected_newsletters':['TLDR','The Code','AlphaSignal'],'minimum_expected':2,
              'retry_times':['11:30','12:30']},**config.get('mail_readiness',{})}
    times=[config['processing_start'],*rules['retry_times']]
    if len(times)!=3 or any(datetime.strptime(t,'%H:%M').strftime('%H:%M')!=t for t in times) or times!=sorted(set(times)):
        raise ValueError('Mail checks require three increasing HH:MM times, starting at processing_start.')
    names=rules['expected_newsletters'];minimum=rules['minimum_expected']
    known={s['name'] for s in read_json(ROOT/'config/sources.json')['sources']}
    if not names or len(set(names))!=len(names) or not set(names)<=known or not isinstance(minimum,int) or not 1<=minimum<=len(names):
        raise ValueError('Configure known expected newsletters and a minimum between one and their count.')
    return {**rules,'check_times':times}


def mail_readiness(state,config,date):
    from .source_pipeline import pending_messages
    rules=readiness_rules(config);pending=pending_messages(state,config,date)
    same_day=[m for m in pending if datetime.fromisoformat(m['received_at'] or m['sent_at']).astimezone(ZoneInfo(config['timezone'])).date().isoformat()==date]
    names={s['id']:s['name'] for s in read_json(ROOT/'config/sources.json')['sources']}
    present=sorted({names[m['source_id']] for m in same_day if names.get(m['source_id']) in rules['expected_newsletters']})
    return {'ready':len(present)>=rules['minimum_expected'],'pending_messages':len(pending),'same_day_messages':len(same_day),
            'expected_newsletters':rules['expected_newsletters'],'minimum_expected':rules['minimum_expected'],
            'present_expected':present,'missing_expected':sorted(set(rules['expected_newsletters'])-set(present)),
            'date_basis':'Received header in configured timezone; sent date when receipt is unavailable.'}


def unit_files(config):
    times=readiness_rules(config)['check_times']
    def quoted(value):return '"'+str(value).replace('\\','\\\\').replace('"','\\"').replace('%','%%')+'"'
    service='\n'.join(['[Unit]','Description=Daily Briefing source pack','After=network-online.target','',
        '[Service]','Type=oneshot','WorkingDirectory='+str(ROOT).replace('%','%%'),
        'ExecStart='+quoted(ROOT/'.venv/bin/python')+' -m briefing scheduled daily',
        'Environment=PYTHONUNBUFFERED=1','UMask=0077','Nice=10','MemoryMax=4G','CPUQuota=150%',
        'TimeoutStartSec=2h','KillSignal=SIGINT','TimeoutStopSec=45','NoNewPrivileges=true',''])
    timer='\n'.join(['[Unit]','Description=Daily Briefing source-pack schedule','','[Timer]',
        *['OnCalendar=*-*-* '+time+':00 '+config['timezone'] for time in times],'Persistent=true',
        'AccuracySec=1s','Unit=daily-briefing-daily.service','','[Install]','WantedBy=timers.target',''])
    return {'daily-briefing-daily.service':service,'daily-briefing-daily.timer':timer}


def prepare_schedule(config):
    root=private_dir(ROOT/'deployment/systemd')
    for name,text in unit_files(config).items():write_private(root/name,text)
    return root


def schedule_status():
    name='daily-briefing-daily.timer'
    result=subprocess.run(['systemctl','--user','show',name,'--property=LoadState,ActiveState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec'],capture_output=True,text=True)
    return {'daily':{'properties':result.stdout.strip(),'error':result.stderr.strip() if result.returncode else None}}


def install_schedule(state,config):
    if not state.get('initial_since'):raise ValueError('Choose the initial collection window with briefing run --since before enabling automation.')
    source=prepare_schedule(config)
    subprocess.run(['systemd-analyze','--user','verify',*[str(source/name) for name in unit_files(config)]],check=True,capture_output=True)
    # Release the writer lock before reload/enable: a persistent timer can
    # immediately start its worker when the calendar gains a missed slot.
    with state.locked():
        target=Path.home()/'.config/systemd/user';target.mkdir(parents=True,exist_ok=True)
        backups=private_dir(state.directory/'schedule-backups'/str(uuid.uuid4()))
        for name,text in unit_files(config).items():
            destination=target/name
            if destination.exists():write_private(backups/name,destination.read_bytes())
            write_private(destination,text)
        date=datetime.now(ZoneInfo(config['timezone'])).date().isoformat()
        if (state.get('source_pack:'+date) or any(e['date']==date for e in state.records('editions'))) and not state.get('automation:daily'):
            state.set('automation:daily',{'date':date,'status':'existing_output_at_install','updated_at':utcnow()})
        public=read_json(ROOT/'config/briefing.json');public['scheduled_job_enabled']=True;write_json(ROOT/'config/briefing.json',public)
        state.set('scheduler',{'installed_at':utcnow(),'timezone':config['timezone'],'daily':config['processing_start'],
            'mail_check_times':readiness_rules(config)['check_times'],'mail_readiness':readiness_rules(config),
            'event_interval':'included in daily sources','unit_directory':str(target),'backup_directory':str(backups)})
    subprocess.run(['systemctl','--user','daemon-reload'],check=True,capture_output=True)
    # A missing retired timer is normal on a fresh installation.
    subprocess.run(['systemctl','--user','disable','--now','daily-briefing-events.timer'],capture_output=True)
    subprocess.run(['systemctl','--user','enable','--now','daily-briefing-daily.timer'],check=True,capture_output=True)
    return schedule_status()


def remove_schedule(state):
    subprocess.run(['systemctl','--user','disable','--now','daily-briefing-daily.timer'],check=True,capture_output=True)
    public=read_json(ROOT/'config/briefing.json');public['scheduled_job_enabled']=False;write_json(ROOT/'config/briefing.json',public)
    state.set('scheduler',{'disabled_at':utcnow()});return schedule_status()


def scheduled_job(state,config,kind='daily',force=False,now=None):
    if kind!='daily':raise ValueError('Only the daily source-pack worker is supported.')
    report={'id':str(uuid.uuid4()),'kind':'daily','started_at':utcnow(),'status':'running'}
    try:
        with state.locked():
            local=(now or datetime.now(timezone.utc)).astimezone(ZoneInfo(config['timezone']))
            date=local.date().isoformat();prior=state.get('automation:daily') or {}
            times=readiness_rules(config)['check_times'];clock=local.strftime('%H:%M')
            due=[time for time in times if time<=clock];slot=due[-1] if due else None
            report.update(date=date,check_slot=slot,timezone=config['timezone'])
            if not config['scheduled_job_enabled'] and not force:report['status']='disabled'
            elif prior.get('date')==date and prior.get('status')!='waiting_for_mail' and not force:
                report['status']='already_attempted_today'
            elif slot is None and not force:
                report.update(status='not_due',next_check=datetime.combine(local.date(),datetime.strptime(times[0],'%H:%M').time(),local.tzinfo).isoformat())
            elif prior.get('date')==date and prior.get('last_checked_slot','')>=(slot or times[0]) and not force:
                report.update(status='already_checked',next_check=prior.get('next_check'))
            else:
                from .collect import collect
                from .source_pipeline import run
                report['collection']=collect(state,config,'mail-readiness:'+report['id'])
                readiness=mail_readiness(state,config,date);report['readiness']=readiness
                final=clock>=times[-1];slot=slot or times[0]
                attempts=list(prior.get('checks',[])) if prior.get('date')==date else []
                attempts.append({'checked_at':local.isoformat(),'slot':slot,**readiness})
                next_slot=next((time for time in times if time>clock),None)
                next_check=datetime.combine(local.date(),datetime.strptime(next_slot,'%H:%M').time(),local.tzinfo).isoformat() if next_slot else None
                marker={'date':date,'pipeline':'source_pack','last_checked_slot':slot,'checks':attempts,'next_check':next_check}
                if not readiness['pending_messages'] or (not readiness['ready'] and not final and not force):
                    status='skipped_no_mail' if final or force else 'waiting_for_mail'
                    reason='No eligible unprocessed newsletter mail is available.' if not readiness['pending_messages'] else 'Waiting for expected newsletters received on the run date.'
                    report.update(status=status,reason=reason,next_check=next_check if status=='waiting_for_mail' else None)
                    state.set('automation:daily',{**marker,'status':status,'reason':reason,'next_check':report['next_check'],'checked_at':local.isoformat()})
                else:
                    report['deadline_fallback']=final and not readiness['ready']
                    state.set('automation:daily',{**marker,'next_check':None,'started_at':utcnow(),'status':'running'})
                    try:
                        result,_=run(state,config,date=date,retry=True,automatic=True,max_messages=config.get('scheduled_maximum_messages',30))
                    except BaseException as exc:
                        state.set('automation:daily',{**marker,'next_check':None,'finished_at':utcnow(),'status':'failed','error':type(exc).__name__+': '+str(exc)})
                        raise
                    report['source_pack']=result;report['status']=result['status']
                    state.set('automation:daily',{**marker,'next_check':None,'finished_at':utcnow(),'status':result['status']})
    except ValueError as exc:
        report['status']='busy' if str(exc).startswith('Another briefing writer') else 'failed';report['error']=str(exc)
    except Exception as exc:report['status']='failed';report['error']=type(exc).__name__+': '+str(exc)
    report['finished_at']=utcnow();write_json(state.directory/'automation'/(report['id']+'.json'),report);return report
