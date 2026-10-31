"""Self-contained private library snapshots and ID-based Markdown notes."""
import copy
import json
import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from briefing_access.storage import ROOT,private_dir,write_json,write_private,file_sha256,utcnow,sha256
from .edition import render_article


def export_library(state,target):
    state.verify_sources()
    directory=private_dir(target/('export-'+datetime.now().strftime('%Y%m%dT%H%M%S')+'-'+str(uuid.uuid4())[:8]))
    bundle=state.export();depth={'records':[json.loads(r[0]) for r in state.db.execute('SELECT payload FROM depth')],
        'history':[json.loads(r[0]) for r in state.db.execute('SELECT payload FROM depth_history')]};paths={}
    output_fields={'briefing_markdown','reading_index_markdown','narration_text','audio_instructions_text','audio_file','output_paths'}
    def relocate(value,key=None):
        if isinstance(value,dict):return {k:relocate(v,k) for k,v in value.items()}
        if isinstance(value,list):return [relocate(v,key) for v in value]
        if isinstance(value,str):
            if key and (key.endswith('_path') or key in output_fields):
                old=(ROOT/value).resolve()
                if old.is_relative_to(ROOT) and old.is_file():
                    if value not in paths:
                        content=old.read_bytes()
                        if key in output_fields and old.suffix=='.json':
                            content=(json.dumps(relocate(json.loads(content)),ensure_ascii=False,indent=2)+'\n').encode()
                        elif key in output_fields and old.suffix=='.md':
                            content=re.sub(r'\]\((articles/[^)]+)\)',r'](../\1)',content.decode()).encode()
                        local='assets/'+sha256(content)+''.join(old.suffixes)
                        write_private(directory/local,content);paths[value]=local
                    return paths[value]
            if key=='locator':
                for old,new in paths.items():value=value.replace(old,new)
        return value
    portable=relocate(bundle);portable_depth=relocate(depth);portable=relocate(portable)
    from briefing_eval.library import validate
    validate(portable)
    write_json(directory/'library.json',portable);write_json(directory/'depth.json',portable_depth)
    index=['# Reading library','','Private local backup. It includes original email/source provenance and saved tracking links. The separate briefing.md is the document intended for NotebookLM.','',
        f"{len(bundle.get('articles',[]))} articles · {len(bundle.get('topics',[]))} topics · {len(bundle.get('events',[]))} events",'']
    for article in bundle.get('articles',[]):
        write_private(directory/'articles'/(article['id']+'.md'),render_article(article,state))
        index+=['- ['+article['title']+'](articles/'+article['id']+'.md)']
    for topic in bundle.get('topics',[]):
        text=['---','id: '+topic['id'],'type: topic','category: '+topic['category'],'---','', '# '+topic['title'],'']
        articles={a['id']:a for a in bundle['articles']}
        text += ['- ['+articles[i]['title']+'](../articles/'+i+'.md)' for i in topic['article_ids']]
        write_private(directory/'topics'/(topic['id']+'.md'),'\n'.join(text)+'\n')
    for event in bundle.get('events',[]):
        text=['---','id: '+event['id'],'type: event','---','', '# '+event['title'],'',event['description'],'',
            'Mode: '+event['attendance_mode'],'', 'Original schedule: '+str(event['original_schedule_text']),'']
        if event['starts_at']:text+=['New York start: '+datetime.fromisoformat(event['starts_at'].replace('Z','+00:00')).astimezone(ZoneInfo('America/New_York')).isoformat(),'']
        write_private(directory/'events'/(event['id']+'.md'),'\n'.join(text)+'\n')
    for note in bundle.get('notes',[]):
        text=['---','id: '+note['id'],'type: personal-note','targets: '+json.dumps(note['target_ids']),'---','',note['body_markdown']]
        write_private(directory/'notes'/(note['id']+'.md'),'\n'.join(text)+'\n')
    write_private(directory/'index.md','\n'.join(index)+'\n')
    write_json(directory/'manifest.json',{'format':'daily-briefing-portable-1','schema_version':'1.0.0','created_at':utcnow(),
        'paths_relative_to':'this export directory','private_backup':True,'copied_assets':len(paths),'original_sources_modified':False})
    return directory
