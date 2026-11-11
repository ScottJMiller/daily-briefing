"""Exact chunk boundaries and deliberately approximate within-chunk text timing."""
import json
from pathlib import Path
import re

from briefing_access.storage import ROOT,sha256
from .narration import display_text


def audio_timing(manifest,base=ROOT):
    chunks=[];position=0.;part_positions={}
    for chunk in manifest.get('chunks',[]):
        path=(base/chunk['wav_path']).resolve()
        if not path.is_relative_to(base.resolve()):raise ValueError('Audio chunk leaves project directory.')
        source=path.parent/'input.json'
        if source.exists():
            payload=json.loads(source.read_text())
            text=payload.get('input',{}).get('markup') or payload.get('input',{}).get('text') or payload.get('text')
        else:
            source=path.parent.parent/'text.txt'
            text=source.read_text() if source.exists() else None
        if not text:raise ValueError('The audio has no retained chunk text for synchronization.')
        text=display_text(text)
        match=re.search(r'/part-(\d+)/',path.as_posix())
        part=int(match[1]) if match else 1
        duration=float(chunk['duration_seconds'])
        if not 0<duration<=180:raise ValueError('Invalid audio chunk duration.')
        start_in_part=part_positions.get(part,0.)
        chunks.append({'index':len(chunks),'part':part,'text':text,'start':position,
                       'end':position+duration,'part_start':start_in_part,'voice':chunk.get('voice'),
                       'topic':chunk.get('topic'),'segment_id':chunk.get('segment_id')})
        position+=duration;part_positions[part]=start_in_part+duration
    return {'version':1,'method':'chunk_boundaries_with_estimated_line_progress',
            'audio_sha256':manifest.get('audio_sha256'),'duration':position,
            'text_sha256':sha256(' '.join(c['text'] for c in chunks).encode()),'chunks':chunks}
