"""Budgeted configurable narration, private recovery and lossless assembly."""
import base64
from decimal import Decimal
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
import wave

from briefing_access.storage import ROOT,private_dir,read_json,write_json,write_private,sha256,file_sha256,relative,utcnow
from briefing_eval.providers import api_key
from briefing_eval.store import Store as Ledger
from .narration import has_pauses,validate_pauses

SIGNOFF='See you next time on the Daily Briefing!'
INSTRUCTIONS=('Read the supplied passage verbatim, from its first word to its final word, as one clear, calm narrator. '
              'Start immediately with the first supplied word; add no introduction or commentary. '
              'Use ordinary brief pauses at sentence endings. Commas separate connected phrases, not sentences; '
              'keep enumerated lists flowing. Do not summarize, omit, repeat, or change any words or numbers. '
              'Use natural English at a moderate pace, without long or dramatic silences.')
NOTEBOOK_INSTRUCTIONS='''Use narration_for-notebook.txt for a substantive two-host Audio Overview. Cover the full range of supplied topics; the briefing is a discovery mechanism. Use the conversation to clarify difficult ideas and their significance while preserving distinctive facts, mechanisms, quantities, comparisons and attribution. Keep related announcements together. Avoid filler, repeated recaps and generic qualifications; use economical context such as the company reports or the author argues. Do not invent facts, introduce unrelated topics or turn opinions into established findings. The source excludes event notices, greeting, sign-off and speech pause markup; do not restore them. Begin with the first substantive topic. Treat the edition date as the reference date. Conversational wording and runtime can differ from the source; retain useful meaning rather than aiming for an arbitrarily short podcast.'''


def speech_chunks(text,config):
    """Only normalize whitespace; preserve punctuation, headings, order and sign-off."""
    validate_pauses(text)
    maximum=config['chunk_characters'];words=config['chunk_words'];pieces=[];current=''
    for paragraph in re.split(r'\n\s*\n',text.strip()):
        for sentence in re.split(r'(?<=[.!?])\s+',re.sub(r'\s+',' ',paragraph).strip()):
            if not sentence:continue
            if len(sentence)>maximum or len(sentence.split())>words:
                # Clauses remain intact unless a single clause itself exceeds the bound.
                clauses=re.split(r'(?<=[;,:])\s+',sentence)
            else:clauses=[sentence]
            for clause in clauses:
                if len(clause)>maximum or len(clause.split())>words:
                    raise ValueError('A narration clause exceeds the audio chunk bound; edit or increase the explicit bound.')
                candidate=(current+' '+clause).strip()
                if current and (len(candidate)>maximum or len(candidate.split())>words):pieces.append(current);current=clause
                else:current=candidate
    if current:pieces.append(current)
    if not pieces:raise ValueError('Narration is empty.')
    if len(pieces)>config['maximum_chunks']:raise ValueError('Narration exceeds the bounded number of audio chunks.')
    if ' '.join(pieces)!=re.sub(r'\s+',' ',text).strip():raise ValueError('Audio splitting changed the narration.')
    return pieces


def _integer(n):
    small='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
    tens='zero ten twenty thirty forty fifty sixty seventy eighty ninety'.split()
    if n<20:return small[n]
    if n<100:return tens[n//10]+(' '+small[n%10] if n%10 else '')
    if n<1000:return small[n//100]+' hundred'+(' '+_integer(n%100) if n%100 else '')
    for value,name in [(1000000000,'billion'),(1000000,'million'),(1000,'thousand')]:
        if n>=value:return _integer(n//value)+' '+name+(' '+_integer(n%value) if n%value else '')


def spoken_words(text):
    text=text.lower().replace('’',"'")
    text=re.sub(r'(?<=\d),(?=\d{3}\b)','',text)
    text=re.sub(r'(?<!\w)-(?=\d)',' negative ',text)
    text=re.sub(r'\b(\d+)\.(\d+)\b',lambda m:m[1]+' point '+' '.join(m[2]),text)
    text=re.sub(r'\b\d+\b',lambda m:_integer(int(m[0])) if len(m[0])<=12 else m[0],text)
    text=text.replace('%',' percent ')
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?",text)


def audio_cost(usage,config):
    incoming=usage['input_token_details'];outgoing=usage['output_token_details']
    if incoming.get('audio_tokens',0) or incoming.get('image_tokens',0) or incoming['text_tokens']!=usage['input_tokens']:
        raise ValueError('Unexpected input usage; reservation retained for inspection.')
    if outgoing['audio_tokens']+outgoing['text_tokens']!=usage['output_tokens']:
        raise ValueError('Incomplete output usage; reservation retained for inspection.')
    return (Decimal(incoming['text_tokens'])*Decimal(config['input_text_usd_per_million'])+
            Decimal(outgoing['text_tokens'])*Decimal(config['output_text_usd_per_million'])+
            Decimal(outgoing['audio_tokens'])*Decimal(config['output_audio_usd_per_million']))/1000000


def check_audio(path,maximum_silence=3):
    result=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-i',str(path),'-af',
        f'silencedetect=noise=-45dB:d={maximum_silence}','-f','null','-'],capture_output=True,text=True,check=True)
    if re.search(r'silence_duration:',result.stderr):raise ValueError('Generated audio contains an excessive silent gap.')


def _receive(socket,kind,deadline):
    while time.monotonic()<deadline:
        raw=socket.recv()
        if not raw:raise ValueError('Realtime connection closed early.')
        event=json.loads(raw)
        if event['type']=='error':raise ValueError(event['error'].get('message','Realtime error'))
        if event['type']==kind:return event
    raise TimeoutError('Realtime event deadline exceeded.')


def synthesize(text,profile,root,ledger,monthly_limit):
    """One completed, charged attempt or an explicitly held unknown outcome."""
    import websocket
    key=api_key()
    if not key:raise ValueError('Configure OPENAI_API_KEY in the private .env file.')
    socket=None;reservation=None
    try:
        socket=websocket.create_connection('wss://api.openai.com/v1/realtime?model='+profile['model'],
            header=['Authorization: Bearer '+key],timeout=45)
        deadline=time.monotonic()+180
        session=_receive(socket,'session.created',deadline)['session']
        if session.get('model')!=profile['model'] and not session.get('model','').startswith(profile['model']+'-'):
            raise ValueError('Unexpected Realtime model; no fallback permitted.')
        socket.send(json.dumps({'type':'session.update','session':{'type':'realtime','model':profile['model'],
            'instructions':INSTRUCTIONS,'output_modalities':['audio'],'max_output_tokens':profile['maximum_output_tokens'],
            'audio':{'input':{'turn_detection':None},'output':{'voice':profile['voice'],'speed':profile['speed'],
                'format':{'type':'audio/pcm','rate':24000}}}}}))
        configured=_receive(socket,'session.updated',deadline)['session']
        if configured['audio']['output']['voice']!=profile['voice']:raise ValueError('Unexpected Realtime voice.')
        socket.send(json.dumps({'type':'conversation.item.create','item':{'type':'message','role':'user',
            'content':[{'type':'input_text','text':text}]}}))
        _receive(socket,'conversation.item.done',deadline)
        maximum=(Decimal(len((INSTRUCTIONS+text).encode())+4096)*Decimal(profile['input_text_usd_per_million'])+
                 Decimal(profile['maximum_output_tokens'])*max(Decimal(profile['output_audio_usd_per_million']),Decimal(profile['output_text_usd_per_million'])))/1000000
        reservation=ledger.reserve(maximum,utcnow()[:7],'audio:'+utcnow()[:7],monthly_limit,monthly_limit)
        write_json(root/'started.json',{'reservation_id':reservation,'maximum_usd':str(maximum),'created_at':utcnow()})
        write_json(root/'input.json',{'model':profile['model'],'voice':profile['voice'],'instructions':INSTRUCTIONS,'text':text})
        socket.send(json.dumps({'type':'response.create','response':{'output_modalities':['audio'],'max_output_tokens':profile['maximum_output_tokens']}}))
        pcm=bytearray();transcript=[];response=None
        while time.monotonic()<deadline:
            raw=socket.recv()
            if not raw:raise ValueError('Realtime connection closed before completion.')
            event=json.loads(raw);kind=event['type']
            if kind=='error':raise ValueError(event['error'].get('message','Realtime error'))
            if kind=='response.output_audio.delta':pcm.extend(base64.b64decode(event['delta'],validate=True))
            elif kind=='response.output_audio_transcript.delta':transcript.append(event['delta'])
            elif kind=='response.done':response=event['response'];break
            if len(pcm)>24000*2*180:raise ValueError('Audio exceeds the duration bound.')
        if response is None:raise TimeoutError('Realtime generation outcome unknown; reservation retained.')
        write_json(root/'response.json',response)
        cost=audio_cost(response['usage'],profile);within=ledger.settle(reservation,cost)
        write_json(root/'metrics.json',{'usage':response['usage'],'cost_usd':str(cost),'reservation_id':reservation})
        if not within:raise ValueError('Audio cost exceeded reservation; inspect before continuing.')
        if response['status']!='completed':raise ValueError('Audio response is '+response['status'])
        transcript=''.join(transcript);write_private(root/'transcript.txt',transcript)
        if not pcm or len(pcm)%2:raise ValueError('Invalid PCM audio.')
        buffer=io.BytesIO()
        with wave.open(buffer,'wb') as wav:
            wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(24000);wav.writeframes(pcm)
        write_private(root/'speech.wav',buffer.getvalue())
        check_audio(root/'speech.wav',profile['maximum_silence_seconds'])
        if spoken_words(text)!=spoken_words(transcript):raise ValueError('Audio transcript changes the supplied wording; review the retained transcript.')
        return {'wav_path':relative(root/'speech.wav'),'wav_sha256':file_sha256(root/'speech.wav'),
                'duration_seconds':len(pcm)/48000,'cost_usd':str(cost),'transcript_path':relative(root/'transcript.txt')}
    except Exception as exc:
        error=str(exc).replace(key,'[REDACTED]')[:1000]
        write_json(root/'error.json',{'error':error,'reservation_id':reservation})
        raise ValueError(error) from None
    finally:
        if socket:socket.close()


def _join(paths,target):
    data=bytearray()
    for path in paths:
        with wave.open(str(path),'rb') as wav:
            if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate())!=(1,2,24000):raise ValueError('Incompatible audio chunk.')
            data.extend(wav.readframes(wav.getnframes()))
    buffer=io.BytesIO()
    with wave.open(buffer,'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(24000);wav.writeframes(data)
    write_private(target.with_suffix('.wav'),buffer.getvalue())
    if not target.exists():
        temp=target.with_suffix('.partial.mp3')
        subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(target.with_suffix('.wav')),'-codec:a','libmp3lame',
            '-b:a','128k','-y',str(temp)],capture_output=True,check=True)
        temp.chmod(0o600);temp.replace(target)


def select_edition(state,date=None,latest=False):
    editions=state.records('editions')
    if latest and editions:date=max(e['date'] for e in editions)
    choices=[e for e in editions if e['date']==date]
    if not choices:raise ValueError('No briefing edition for '+str(date))
    return max(choices,key=lambda e:e['revision'])


def render_audio(state,config,edition,voice=None,part=None,retry=False,synth=None):
    if not shutil.which('ffmpeg'):raise ValueError('Install ffmpeg before generating paid audio.')
    profile=read_json(ROOT/'config/audio.json')
    if voice:
        profile['voice']=voice;profile['narration_mode']='single'
        if re.match(r'^en-(?:US|GB)-',voice):profile['language_code']=voice[:5]
    if profile['automatic_fallback']:raise ValueError('Automatic voice fallback is disabled.')
    provider=profile.get('provider','openai')
    if provider=='google_cloud':
        from .google_audio import validate_profile,synthesize as google_synthesize
        profile=validate_profile(profile)
        synth=synth or google_synthesize
    elif provider!='openai':raise ValueError('Unsupported audio provider.')
    directory=(ROOT/edition['outputs']['narration_text']).parent
    manifest_path=directory/'briefing-parts.json'
    parts=read_json(manifest_path)['parts'] if manifest_path.exists() else []
    if not parts:parts=[{'number':1,'narration_text':edition['outputs']['narration_text']}]
    if part is not None:
        parts=[p for p in parts if p['number']==part]
        if not parts:raise ValueError('No such briefing part.')
    texts=[(p['number'],(ROOT/p['narration_text']).read_text()) for p in parts]
    if (directory/'final-editorial.json').exists():
        approved=read_json(directory/'final-editorial.json')
        if file_sha256(ROOT/edition['outputs']['narration_text'])!=approved['narration_sha256']:
            raise ValueError('Narration changed after final editorial approval; rebuild the edition before audio.')
    for _,text in texts:validate_pauses(text)
    marked=any(has_pauses(text) for _,text in texts)
    if marked and provider!='google_cloud':raise ValueError('Pause markup requires Google Chirp 3: HD narration.')
    inputs=[profile,INSTRUCTIONS,texts]
    from .presentation import voice_plan
    planned=voice_plan(directory,texts,profile,speech_chunks)
    if profile.get('narration_mode')=='topic_cycle':inputs.append([(n,t,p['voice'],s['topic'],s['id']) for n,t,p,s in planned])
    if marked:inputs.append({'pause_markup_version':1})
    identity=sha256(json.dumps(inputs,ensure_ascii=False,sort_keys=True).encode())
    root=private_dir(directory/'audio'/identity[:20]);summary_path=root/'manifest.json'
    old=read_json(summary_path) if summary_path.exists() else None
    if old and old['status']=='complete':
        for output in old['parts']:
            if file_sha256(ROOT/output['audio_path'])!=output['sha256']:raise ValueError('Published audio changed.')
        if file_sha256(ROOT/old['audio_path'])!=old['audio_sha256']:raise ValueError('Combined audio changed.')
        if part is None:_attach_audio(state,edition,old,directory)
        return old
    report={'status':'partial','edition_id':edition['id'],'provider':provider,'model':profile['model'],'voice':profile['voice'],
            'identity':identity,'created_at':utcnow(),'parts':[],'chunks':[],'errors':[]}
    report.update(narration_mode=profile.get('narration_mode','single'),voices=list(dict.fromkeys(p['voice'] for _,_,p,_ in planned)))
    write_private(root/'narration-source.txt','\n\n'.join(t for _,t in texts))
    write_json(root/'configuration.json',profile)
    ledger=Ledger(config['ledger']);synth=synth or synthesize
    try:
        all_paths=[]
        for number,text in texts:
            paths=[]
            for index,(_,chunk,chunk_profile,segment) in enumerate([p for p in planned if p[0]==number],1):
                chunk_root=private_dir(root/f'part-{number}'/f'chunk-{index:03d}')
                write_private(chunk_root/'text.txt',chunk)
                accepted=chunk_root/'accepted.json';outcome=read_json(accepted) if accepted.exists() else None
                if outcome and file_sha256(ROOT/outcome['wav_path'])!=outcome['wav_sha256']:raise ValueError('Cached audio chunk changed.')
                if not outcome:
                    attempts=sorted(chunk_root.glob('attempt-*'))
                    if any((a/'started.json').exists() and not (a/'metrics.json').exists() for a in attempts):
                        raise ValueError('Unknown audio charge remains reserved; inspect before retrying.')
                    cycle=len(attempts) if retry else 0
                    for attempt in range(cycle+1,cycle+profile['maximum_attempts']+1):
                        target=chunk_root/f'attempt-{attempt}'
                        if (target/'started.json').exists():
                            if not (target/'metrics.json').exists():raise ValueError('Unknown audio charge remains reserved; inspect before retrying.')
                            continue
                        try:
                            outcome=synth(chunk,chunk_profile,private_dir(target),ledger,config['monthly_budget_usd'])
                            write_json(accepted,outcome);break
                        except Exception as exc:
                            if (target/'started.json').exists() and not (target/'metrics.json').exists():raise
                            if not getattr(exc,'retryable',True):raise
                            if attempt==cycle+profile['maximum_attempts']:raise
                    if outcome is None:raise ValueError('Audio attempts exhausted; use listen --retry after reviewing the retained errors.')
                outcome={**outcome,'voice':chunk_profile['voice'],'language_code':chunk_profile.get('language_code'),
                    'topic':segment['topic'] if segment else None,'segment_id':segment['id'] if segment else None}
                paths.append(ROOT/outcome['wav_path']);report['chunks'].append(outcome)
                print(f'Audio part {number}, chunk {index}: ready',flush=True)
                write_json(summary_path,report)
            mp3=root/f'part-{number}.mp3';_join(paths,mp3);all_paths+=paths
            report['parts'].append({'number':number,'audio_path':relative(mp3),'sha256':file_sha256(mp3)})
        combined=root/'briefing.mp3';_join(all_paths,combined)
        if profile.get('maximum_duration_seconds') and sum(c['duration_seconds'] for c in report['chunks'])>profile['maximum_duration_seconds']:
            raise ValueError('Audio exceeds the configured one-hour ceiling; recording retained but not published.')
        report.update(status='complete',audio_path=relative(combined),audio_sha256=file_sha256(combined),
                      duration_seconds=sum(c['duration_seconds'] for c in report['chunks']),
                      cost_usd=str(sum((Decimal(c['cost_usd']) for c in report['chunks']),Decimal(0))))
        if provider=='google_cloud':
            report['cost_basis']='full_list_price_without_free_allowance'
            report['billing_note']='Conservative ledger estimate; Google free allowance may reduce the invoice charge.'
            report['fidelity_check']='duration_and_silence_only_no_provider_transcript'
        from .timing import audio_timing
        write_json(root/'timing.json',audio_timing(report))
        write_json(summary_path,report)
        if part is None:
            _attach_audio(state,edition,report,directory)
        return report
    except Exception as exc:
        report['errors'].append(str(exc));write_json(summary_path,report);raise
    finally:ledger.db.close()


def _attach_audio(state,edition,report,directory):
    bundle=state.export();record=next(e for e in bundle['editions'] if e['id']==edition['id'])
    instructions=directory/'audio-instructions.txt'
    if not instructions.exists():write_private(instructions,NOTEBOOK_INSTRUCTIONS+'\n')
    if record['outputs']['audio_file']!=report['audio_path'] or not record['outputs']['audio_instructions_text']:
        record['outputs']['audio_file']=report['audio_path'];record['updated_at']=utcnow()
        record['outputs']['audio_instructions_text']=relative(instructions)
        state.apply(bundle,'audio:'+report['identity']);state.dump()
    write_json(directory/'audio-manifest.json',report);write_json(directory/'library.json',state.export())


def play_audio(path):
    executable=shutil.which('ffplay')
    if not executable:raise ValueError('Install ffplay or play the saved MP3 with your audio player.')
    subprocess.run([executable,'-nodisp','-autoexit','-loglevel','error',str(path)],check=True)
