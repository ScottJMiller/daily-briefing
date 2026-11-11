"""DST-aware user timers, bounded automatic recovery and inspectable job reports."""
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import subprocess
import uuid
from zoneinfo import ZoneInfo

from briefing_access.storage import ROOT,private_dir,read_json,write_json,write_private,utcnow


def eligible(state,kind,identifier,config,now=None):
    record=state.get('retry:'+kind+':'+identifier) or {}
    if record.get('retryable') is False:return False
    if record.get('failures',0)>=config.get('automatic_retry_cycles',3):return False
    return not record.get('next_at') or datetime.fromisoformat(record['next_at'])<=(now or datetime.now(timezone.utc))


def record_attempt(state,kind,identifier,success,config,now=None,failure=None):
    key='retry:'+kind+':'+identifier;prior=state.get(key) or {};now=now or datetime.now(timezone.utc)
    retryable=success or not failure or failure['retryable']
    count=0 if success else prior.get('failures',0)+(1 if retryable else 0)
    state.set(key,{'failures':count,'next_at':None if success or not retryable else (now+timedelta(hours=config.get('automatic_retry_hours',24))).isoformat(),
                   'updated_at':now.isoformat(),'manual_review_required':not retryable or count>=config.get('automatic_retry_cycles',3),
                   'retryable':retryable,'failure':None if success else failure})


def unit_files(config):
    def quoted(value):return '"'+str(value).replace('\\','\\\\').replace('"','\\"').replace('%','%%')+'"'
    units={}
    for kind,calendar,runtime in [('daily','*-*-* '+config['processing_start']+':00 '+config['timezone'],'2h'),
                                  ('events',('*-*-* '+config['processing_start']+':00 ' if config.get('pipeline') in {'discovery','source_pack'} else '*-*-* *:15:00 ')+config['timezone'],'15min')]:
        name='daily-briefing-'+kind
        units[name+'.service']='\n'.join(['[Unit]','Description=Daily Briefing '+kind,'After=network-online.target',
            '', '[Service]','Type=oneshot','WorkingDirectory='+str(ROOT).replace('%','%%'),
            'ExecStart='+quoted(ROOT/'.venv/bin/python')+' -m briefing scheduled '+kind,
            'Environment=PYTHONUNBUFFERED=1','UMask=0077','Nice=10','MemoryMax=4G','CPUQuota=150%',
            'TimeoutStartSec='+runtime,'KillSignal=SIGINT','TimeoutStopSec=45','NoNewPrivileges=true',''])
        units[name+'.timer']='\n'.join(['[Unit]','Description=Daily Briefing '+kind+' schedule','',
            '[Timer]','OnCalendar='+calendar,'Persistent=true','AccuracySec=1s','Unit='+name+'.service',
            '', '[Install]','WantedBy=timers.target',''])
    return units


def prepare_schedule(config):
    root=private_dir(ROOT/'deployment/systemd')
    for name,text in unit_files(config).items():write_private(root/name,text)
    return root


def schedule_status():
    results={}
    for kind in ['daily','events']:
        name='daily-briefing-'+kind+'.timer'
        result=subprocess.run(['systemctl','--user','show',name,'--property=LoadState,ActiveState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec'],capture_output=True,text=True)
        results[kind]={'properties':result.stdout.strip(),'error':result.stderr.strip() if result.returncode else None}
    return results


def install_schedule(state,config):
    if not state.get('initial_since'):raise ValueError('Choose the initial collection window with briefing run --since before enabling automation.')
    source=prepare_schedule(config)
    units=[str(source/name) for name in unit_files(config)]
    subprocess.run(['systemd-analyze','--user','verify',*units],check=True,capture_output=True)
    target=Path.home()/'.config/systemd/user';target.mkdir(parents=True,exist_ok=True)
    backups=private_dir(state.directory/'schedule-backups'/str(uuid.uuid4()))
    for name,text in unit_files(config).items():
        destination=target/name
        if destination.exists():write_private(backups/name,destination.read_bytes())
        write_private(destination,text)
    # An existing manually produced edition covers installation day only. Future
    # days still run at 10:30 even if an earlier manual edition already exists.
    date=datetime.now(ZoneInfo(config['timezone'])).date().isoformat()
    if any(e['date']==date for e in state.records('editions')) and not state.get('automation:daily'):
        state.set('automation:daily',{'date':date,'status':'existing_edition_at_install','updated_at':utcnow()})
    public=read_json(ROOT/'config/briefing.json');public['scheduled_job_enabled']=True;write_json(ROOT/'config/briefing.json',public)
    subprocess.run(['systemctl','--user','daemon-reload'],check=True,capture_output=True)
    if config.get('pipeline') in {'discovery','source_pack'}:
        subprocess.run(['systemctl','--user','disable','--now','daily-briefing-events.timer'],check=True,capture_output=True)
        subprocess.run(['systemctl','--user','enable','--now','daily-briefing-daily.timer'],check=True,capture_output=True)
    else:subprocess.run(['systemctl','--user','enable','--now','daily-briefing-daily.timer','daily-briefing-events.timer'],check=True,capture_output=True)
    state.set('scheduler',{'installed_at':utcnow(),'timezone':config['timezone'],'daily':config['processing_start'],
        'event_interval':'included in daily sources' if config.get('pipeline') in {'discovery','source_pack'} else 'hourly at minute 15','unit_directory':str(target),'backup_directory':str(backups)})
    return schedule_status()


def remove_schedule(state):
    subprocess.run(['systemctl','--user','disable','--now','daily-briefing-daily.timer','daily-briefing-events.timer'],check=True,capture_output=True)
    public=read_json(ROOT/'config/briefing.json');public['scheduled_job_enabled']=False;write_json(ROOT/'config/briefing.json',public)
    state.set('scheduler',{'disabled_at':utcnow()})
    return schedule_status()


def scheduled_job(state,config,kind,force=False):
    report={'id':str(uuid.uuid4()),'kind':kind,'started_at':utcnow(),'status':'running'}
    if kind=='events' and config.get('pipeline') in {'discovery','source_pack'}:
        report.update(status='succeeded',processing='Events are extracted by the daily discovery pipeline.',finished_at=utcnow())
        write_json(state.directory/'automation'/(report['id']+'.json'),report);return report
    try:
        with state.locked():
            date=datetime.now(ZoneInfo(config['timezone'])).date().isoformat()
            prior=state.get('automation:daily') or {}
            if not config['scheduled_job_enabled'] and not force:report['status']='disabled'
            elif kind=='daily' and prior.get('date')==date and not force:report['status']='already_attempted_today'
            elif kind=='daily' and config.get('pipeline')=='source_pack':
                from .source_pipeline import run
                state.set('automation:daily',{'date':date,'started_at':utcnow(),'status':'running','pipeline':'source_pack'})
                result,_=run(state,config,date=date,retry=True,automatic=True,max_messages=config.get('scheduled_maximum_messages',30))
                report['source_pack']=result;report['status']=result['status']
                state.set('automation:daily',{'date':date,'finished_at':utcnow(),'status':result['status'],'pipeline':'source_pack'})
            else:
                from .client import Luna
                client=Luna(config)
                if kind=='events':
                    from .events import check_events
                    report['events']=check_events(state,client,config,max_messages=config.get('event_scan_messages',10),automatic=True)
                    report['status']=report['events']['status']
                else:
                    state.set('automation:daily',{'date':date,'started_at':utcnow(),'status':'running'})
                    from .runner import execute
                    run,edition=execute(state,client,config,date=date,retry=True,automatic=True,
                        max_messages=config.get('scheduled_maximum_messages',30))
                    report['briefing']=run;report['status']=run['status']
                    if edition and not run.get('unchanged_edition') and config.get('generate_audio',True):
                        from .audio import render_audio
                        try:report['audio']=render_audio(state,config,edition)
                        except Exception as exc:report['audio_error']=str(exc);report['status']='partial'
                    state.set('automation:daily',{'date':date,'finished_at':utcnow(),'status':report['status']})
    except ValueError as exc:
        report['status']='busy' if str(exc).startswith('Another briefing writer') else 'failed';report['error']=str(exc)
    except Exception as exc:report['status']='failed';report['error']=type(exc).__name__+': '+str(exc)
    report['finished_at']=utcnow()
    write_json(state.directory/'automation'/(report['id']+'.json'),report)
    return report
