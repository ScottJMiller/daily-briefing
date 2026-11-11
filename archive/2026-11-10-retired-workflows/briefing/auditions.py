"""Six fixed Chirp voice auditions, independent of production narration settings."""
from decimal import Decimal
import fcntl
import json
from pathlib import Path
import re
import subprocess

from briefing_access.storage import ROOT,private_dir,read_json,write_json,write_private,sha256,file_sha256,utcnow
from .google_audio import synthesize,validate_profile
from briefing_eval.store import Store

VOICES=('Algenib','Laomedeia','Umbriel')
LANGUAGES=('en-US','en-GB')
VOICE_IDS=tuple(f'{language}-Chirp3-HD-{voice}' for voice in VOICES for language in LANGUAGES)


def generate(config,text,synth=synthesize):
    if not text.strip() or len(text.encode())>4000:raise ValueError('Use a nonempty passage below 4,000 UTF-8 bytes.')
    base=read_json(ROOT/'config/audio.json')
    profiles=[validate_profile({**base,'language_code':language,'voice':voice}) for voice in VOICES for language in LANGUAGES]
    identity=sha256(json.dumps([profiles,text],sort_keys=True,ensure_ascii=False).encode())[:20]
    parent=private_dir(config['state']/'voice-auditions');root=private_dir(parent/identity)
    with (parent/'generation.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ledger=Store(config['ledger'])
        report={'identity':identity,'created_at':utcnow(),'text':text,'characters':len(text),'samples':[],
                'cost_basis':'full_list_price_without_free_allowance','production_settings_changed':False}
        write_private(root/'passage.txt',text)
        try:
            for profile in profiles:
                full=profile['voice'];directory=private_dir(root/full);sample=directory/'sample.mp3'
                row={'id':full,'voice':full.split('-')[-1],'language':profile['language_code'],'status':'pending'}
                report['samples'].append(row)
                cached=directory/'accepted.json'
                if cached.exists():
                    outcome=read_json(cached)
                    if not sample.exists() or file_sha256(sample)!=outcome['sha256']:
                        raise ValueError('A cached sample changed; inspect it before generating again.')
                    row.update(outcome)
                elif (directory/'started.json').exists():
                    row.update(status='needs_review',error='An earlier attempt needs inspection; automatic redelivery is disabled.')
                else:
                    print('Generating '+full,flush=True)
                    try:
                        result=synth(text,profile,directory,ledger,config['monthly_budget_usd'])
                        subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y',
                            '-i',str(ROOT/result['wav_path']),'-codec:a','libmp3lame','-q:a','2',str(sample)],check=True)
                        sample.chmod(0o600)
                        outcome={'status':'ready','duration_seconds':result['duration_seconds'],
                                 'cost_usd':result['cost_usd'],'sha256':file_sha256(sample)}
                        write_json(cached,outcome);row.update(outcome)
                    except Exception as exc:
                        row.update(status='needs_review',error=type(exc).__name__+': '+str(exc)[:300])
                write_json(root/'manifest.json',report);write_json(parent/'current.json',{'identity':identity})
            report['cost_usd']=str(sum((Decimal(r.get('cost_usd','0')) for r in report['samples']),Decimal(0)))
            report['status']='complete' if all(r['status']=='ready' for r in report['samples']) else 'partial'
            write_json(root/'manifest.json',report)
            return report
        finally:ledger.db.close()


def current(config):
    parent=config['state']/'voice-auditions';pointer=parent/'current.json'
    if not pointer.exists():return None,None
    identity=read_json(pointer)['identity']
    if not re.fullmatch('[0-9a-f]{20}',identity):raise ValueError('Invalid audition identity.')
    root=(parent/identity).resolve()
    if not root.is_relative_to(parent.resolve()):raise ValueError('Auditions must remain in their private directory.')
    return read_json(root/'manifest.json'),root


def register_routes(app,config):
    from flask import jsonify,send_file,abort
    assets=Path(__file__).parent/'web_assets'
    @app.get('/auditions')
    def auditions_page():return send_file(assets/'auditions.html')
    @app.get('/api/auditions')
    def auditions_data():
        report,_=current(config)
        if report is None:return jsonify(text='',samples=[],status='not_generated')
        return jsonify({**report,'samples':[dict(r,audio_url='/api/auditions/audio/'+r['id'] if r['status']=='ready' else None) for r in report['samples']]})
    @app.get('/api/auditions/audio/<identifier>')
    def auditions_audio(identifier):
        if identifier not in VOICE_IDS:abort(404)
        report,root=current(config)
        if not report or not any(r['id']==identifier and r['status']=='ready' for r in report['samples']):abort(404)
        path=(root/identifier/'sample.mp3').resolve()
        if not path.is_relative_to(root) or not path.is_file():abort(404)
        return send_file(path,mimetype='audio/mpeg',conditional=True)
