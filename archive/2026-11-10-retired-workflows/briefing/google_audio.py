"""Chirp 3: HD synthesis using ADC and conservative shared-budget accounting."""
import base64
from decimal import Decimal
from functools import partial
import io
import re
import wave

from briefing_access.storage import write_json,write_private,file_sha256,relative,utcnow
from .narration import has_pauses,validate_pauses,display_text


class GoogleAudioError(ValueError):
    retryable=False


def validate_profile(profile):
    language=profile['language_code']
    voice=profile['voice']
    if not voice.startswith(language+'-Chirp3-HD-'):
        voice=language+'-Chirp3-HD-'+voice
    if (profile['model']!='chirp3-hd' or
            not re.fullmatch(re.escape(language)+r'-Chirp3-HD-[A-Z][a-z]+',voice)):
        raise ValueError('Choose a Chirp 3: HD voice, for example Algenib or en-US-Chirp3-HD-Algenib.')
    profile['voice']=voice
    if profile.get('narration_mode','single') not in {'single','topic_cycle'}:raise ValueError('Choose single or topic_cycle narration.')
    if profile.get('narration_mode')=='topic_cycle':
        voices=profile.get('topic_voices',[])
        if len(voices)!=3 or len(set(voices))!=3 or any(not re.fullmatch(r'en-US-Chirp3-HD-(?:Algenib|Laomedeia|Umbriel)',v) for v in voices):
            raise ValueError('Topic cycling uses Algenib, Laomedeia and Umbriel in en-US.')
    if profile['chunk_characters']*4>4800:
        raise ValueError('Google chunk bound must fit within 4,800 UTF-8 bytes.')
    return profile


def synthesize(text,profile,root,ledger,monthly_limit):
    import google.auth
    from google.auth.transport.requests import AuthorizedSession,Request
    from .audio import check_audio
    if not text.strip() or len(text.encode())>4800:
        raise ValueError('Google speech input must be nonempty and below 4,800 UTF-8 bytes.')
    validate_pauses(text)
    input_field='markup' if has_pauses(text) else 'text'
    credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
    if not credentials.quota_project_id:
        raise GoogleAudioError('Configure the Google ADC quota project; see docs/google-tts-setup.md.')
    credentials.refresh(partial(Request(),timeout=30))
    cost=Decimal(len(text))*Decimal(profile['usd_per_million_characters'])/1000000
    reservation=ledger.reserve(cost,utcnow()[:7],'audio:'+utcnow()[:7],monthly_limit,monthly_limit)
    request={'input':{input_field:text},
             'voice':{'languageCode':profile['language_code'],'name':profile['voice']},
             'audioConfig':{'audioEncoding':'LINEAR16','sampleRateHertz':24000}}
    write_json(root/'input.json',request)
    write_json(root/'started.json',{'reservation_id':reservation,'maximum_usd':str(cost),
                                   'provider':'google_cloud','created_at':utcnow()})
    try:
        with AuthorizedSession(credentials,refresh_status_codes=()) as session:
            response=session.post('https://texttospeech.googleapis.com/v1/text:synthesize',
                                  json=request,timeout=(15,120))
        if response.status_code!=200:
            # A definitive client rejection did not synthesize speech. Server/network
            # failures retain their reservation because the outcome may be ambiguous.
            if 400<=response.status_code<500:
                ledger.settle(reservation,0)
                write_json(root/'metrics.json',{'cost_usd':'0','http_status':response.status_code,
                                               'reservation_id':reservation})
            raise GoogleAudioError(f'Google synthesis HTTP {response.status_code}; check ADC, API access and voice configuration.')
        ledger.settle(reservation,cost)
        write_json(root/'metrics.json',{'characters':len(text),'cost_usd':str(cost),
                   'reservation_id':reservation,'cost_basis':'full_list_price_without_free_allowance'})
        data=base64.b64decode(response.json()['audioContent'],validate=True)
        with wave.open(io.BytesIO(data),'rb') as wav:
            if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate())!=(1,2,24000):
                raise ValueError('Unexpected Google PCM audio format.')
            duration=wav.getnframes()/wav.getframerate()
            if not max(.5,len(display_text(text).split())/7)<=duration<=180:
                raise ValueError('Google audio duration is outside the expected bounds.')
        write_private(root/'speech.wav',data)
        # Long pauses are intentional in markup, while still bounding accidental
        # dead air. Plain chunks retain their original, stricter silence check.
        silence=profile.get('maximum_markup_silence_seconds',max(6,profile['maximum_silence_seconds'])) if input_field=='markup' else profile['maximum_silence_seconds']
        check_audio(root/'speech.wav',silence)
        return {'wav_path':relative(root/'speech.wav'),'wav_sha256':file_sha256(root/'speech.wav'),
                'duration_seconds':duration,'cost_usd':str(cost),'transcript_path':None,
                'input_field':input_field,
                'fidelity_check':'duration_and_silence_only_no_provider_transcript',
                'cost_basis':'full_list_price_without_free_allowance'}
    except Exception as exc:
        # Do not log credential refresh/server exception payloads or authentication headers.
        write_json(root/'error.json',{'error_type':type(exc).__name__,'reservation_id':reservation})
        if isinstance(exc,ValueError):raise
        if (root/'metrics.json').exists():
            raise ValueError('Google returned charged audio that failed validation; inspect the saved attempt.') from None
        raise GoogleAudioError('Google audio request failed; inspect the held reservation before retrying.') from None
