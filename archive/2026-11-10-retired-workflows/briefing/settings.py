"""Portable defaults; mailbox paths live in git-ignored machine configuration."""
from pathlib import Path
from zoneinfo import ZoneInfo
from datetime import datetime
from briefing_access.storage import ROOT,read_json,private_dir


def project_path(value):
    path=(ROOT/value).resolve()
    if not path.is_relative_to(ROOT):raise ValueError('Output/state paths must remain inside this project.')
    return path


def load(state=None):
    config=read_json(ROOT/'config/briefing.json')
    if config.get('pipeline')!='source_pack' and (config['model']!='gpt-6-luna' or config['automatic_fallback']):
        raise ValueError('The selected engine is Luna with no automatic fallback.')
    local=ROOT/'config/local.json'
    machine=read_json(local) if local.exists() else {}
    config['mailbox']=machine.get('mailbox')
    config['source_library']={**config.get('source_library',{}),**machine.get('source_library',{})}
    if state:config['state_directory']=str(project_path(state).relative_to(ROOT))
    config['state']=project_path(config['state_directory'])
    config['exports']=project_path(config['export_directory'])
    config['ledger']=project_path(config['ledger_path'])
    return config


def today(config):return datetime.now(ZoneInfo(config['timezone'])).date().isoformat()


def instant(value,timezone='America/New_York'):
    date=datetime.fromisoformat(value.replace('Z','+00:00'))
    if date.tzinfo is None:date=date.replace(tzinfo=ZoneInfo(timezone))
    return date
