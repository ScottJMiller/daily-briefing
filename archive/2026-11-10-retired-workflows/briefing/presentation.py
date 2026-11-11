"""Topic boundaries shared by voice rotation and the event-free Notebook export."""
import re
from briefing_access.storage import read_json,write_json,write_private,sha256
from .narration import display_text


def write_presentations(directory,paragraphs):
    segments=[];notebook=[]
    for number,p in enumerate(paragraphs,1):
        kind=p.get('kind')
        if kind not in {'content','event','greeting','signoff'}:raise ValueError('Narration requires explicit segment kinds before publication.')
        if not p.get('topic','').strip():raise ValueError('Narration requires explicit topic labels.')
        segments.append({'id':f'S{number:03d}','topic':p['topic'],'kind':kind,'text':p['text'],'item_ids':p['item_ids']})
        if kind=='content':
            clean=display_text(p['text'])
            if clean:notebook.append(clean)
    narration='\n\n'.join(p['text'] for p in paragraphs)+'\n'
    write_private(directory/'narration.txt',narration)
    write_private(directory/'narration_for-notebook.txt','\n\n'.join(notebook)+'\n')
    write_json(directory/'narration-segments.json',{'version':1,'narration_sha256':sha256(narration.encode()),'segments':segments})
    return narration


def voice_plan(directory,texts,profile,split):
    """Never mix topics/voices in a provider chunk, including repeated-topic runs."""
    mode=profile.get('narration_mode','single')
    if mode=='single':return [(number,chunk,profile,None) for number,text in texts for chunk in split(text,profile)]
    if mode!='topic_cycle':raise ValueError('Unknown narration mode.')
    path=directory/'narration-segments.json'
    if not path.exists():raise ValueError('Topic rotation requires narration-segments.json; rebuild this edition or choose single voice for an archived edition.')
    data=read_json(path)
    if len(texts)!=1 or sha256(texts[0][1].encode())!=data['narration_sha256']:raise ValueError('Topic/voice segments do not match the narration.')
    normalized=lambda s:re.sub(r'\s+',' ',s).strip()
    if normalized(' '.join(s['text'] for s in data['segments']))!=normalized(texts[0][1]):raise ValueError('Topic segmentation changes the narration text.')
    voices=profile.get('topic_voices',[])
    if len(voices)!=3 or len(set(voices))!=3:raise ValueError('Choose three distinct topic voices.')
    result=[];last=None;position=-1
    for segment in data['segments']:
        if segment['kind'] in {'content','event'} and segment['topic']!=last:
            position+=1;last=segment['topic']
        chosen=voices[max(position,0)%len(voices)]
        voice_profile={**profile,'voice':chosen,'language_code':chosen[:5]}
        for chunk in split(segment['text'],voice_profile):result.append((texts[0][0],chunk,voice_profile,segment))
    if len(result)>profile['maximum_chunks']:raise ValueError('Topic narration exceeds the bounded audio chunk count.')
    return result
