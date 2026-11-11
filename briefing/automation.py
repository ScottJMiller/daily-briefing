"""New York daily source-pack timer and inspectable job reports."""
from datetime import datetime
from pathlib import Path
import subprocess
import uuid
from zoneinfo import ZoneInfo
from briefing_access.storage import ROOT,private_dir,read_json,write_json,write_private,utcnow


def unit_files(config):
    def quoted(value):return '"'+str(value).replace('\\','\\\\').replace('"','\\"').replace('%','%%')+'"'
    service='\n'.join(['[Unit]','Description=Daily Briefing source pack','After=network-online.target','',
        '[Service]','Type=oneshot','WorkingDirectory='+str(ROOT).replace('%','%%'),
        'ExecStart='+quoted(ROOT/'.venv/bin/python')+' -m briefing scheduled daily',
        'Environment=PYTHONUNBUFFERED=1','UMask=0077','Nice=10','MemoryMax=4G','CPUQuota=150%',
        'TimeoutStartSec=2h','KillSignal=SIGINT','TimeoutStopSec=45','NoNewPrivileges=true',''])
    timer='\n'.join(['[Unit]','Description=Daily Briefing source-pack schedule','','[Timer]',
        'OnCalendar=*-*-* '+config['processing_start']+':00 '+config['timezone'],'Persistent=true',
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
    subprocess.run(['systemctl','--user','daemon-reload'],check=True,capture_output=True)
    # A missing retired timer is normal on a fresh installation.
    subprocess.run(['systemctl','--user','disable','--now','daily-briefing-events.timer'],capture_output=True)
    subprocess.run(['systemctl','--user','enable','--now','daily-briefing-daily.timer'],check=True,capture_output=True)
    state.set('scheduler',{'installed_at':utcnow(),'timezone':config['timezone'],'daily':config['processing_start'],
        'event_interval':'included in daily sources','unit_directory':str(target),'backup_directory':str(backups)})
    return schedule_status()


def remove_schedule(state):
    subprocess.run(['systemctl','--user','disable','--now','daily-briefing-daily.timer'],check=True,capture_output=True)
    public=read_json(ROOT/'config/briefing.json');public['scheduled_job_enabled']=False;write_json(ROOT/'config/briefing.json',public)
    state.set('scheduler',{'disabled_at':utcnow()});return schedule_status()


def scheduled_job(state,config,kind='daily',force=False):
    if kind!='daily':raise ValueError('Only the daily source-pack worker is supported.')
    report={'id':str(uuid.uuid4()),'kind':'daily','started_at':utcnow(),'status':'running'}
    try:
        with state.locked():
            date=datetime.now(ZoneInfo(config['timezone'])).date().isoformat();prior=state.get('automation:daily') or {}
            if not config['scheduled_job_enabled'] and not force:report['status']='disabled'
            elif prior.get('date')==date and not force:report['status']='already_attempted_today'
            else:
                from .source_pipeline import run
                state.set('automation:daily',{'date':date,'started_at':utcnow(),'status':'running','pipeline':'source_pack'})
                result,_=run(state,config,date=date,retry=True,automatic=True,max_messages=config.get('scheduled_maximum_messages',30))
                report['source_pack']=result;report['status']=result['status']
                state.set('automation:daily',{'date':date,'finished_at':utcnow(),'status':result['status'],'pipeline':'source_pack'})
    except ValueError as exc:
        report['status']='busy' if str(exc).startswith('Another briefing writer') else 'failed';report['error']=str(exc)
    except Exception as exc:report['status']='failed';report['error']=type(exc).__name__+': '+str(exc)
    report['finished_at']=utcnow();write_json(state.directory/'automation'/(report['id']+'.json'),report);return report
