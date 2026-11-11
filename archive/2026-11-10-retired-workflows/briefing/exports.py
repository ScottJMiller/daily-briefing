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
    from .history import export_history,backfill
    state.verify_sources()
    backfill(state)
    directory=private_dir(target/('export-'+datetime.now().strftime('%Y%m%dT%H%M%S')+'-'+str(uuid.uuid4())[:8]))
    bundle=state.export();depth={'records':[json.loads(r[0]) for r in state.db.execute('SELECT payload FROM depth')],
        'history':[json.loads(r[0]) for r in state.db.execute('SELECT payload FROM depth_history')]};paths={}
    output_fields={'briefing_markdown','reading_index_markdown','narration_text','narration_for_notebook_text','audio_instructions_text','audio_file','output_paths'}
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
                            markdown=re.sub(r'\]\((articles/[^)]+)\)',r'](../\1)',content.decode())
                            def companion(match):
                                sibling=old.parent/match[1]
                                if not sibling.is_file():raise ValueError('Missing briefing part: '+str(sibling))
                                local=relocate(str(sibling.relative_to(ROOT)),'output_paths')
                                return ']('+local.removeprefix('assets/')+')'
                            markdown=re.sub(r'\]\(((?:briefing|narration)-part-\d+\.(?:md|txt))\)',companion,markdown)
                            def local_link(match):
                                from urllib.parse import urlsplit,unquote
                                url=match[1]
                                if url.startswith(('#','<')) or urlsplit(url).scheme:return match[0]
                                sibling=(old.parent/unquote(url)).resolve()
                                if not sibling.is_relative_to(ROOT) or not sibling.is_file():return match[0]
                                local=relocate(str(sibling.relative_to(ROOT)),'output_paths')
                                return ']('+local.removeprefix('assets/')+')'
                            markdown=re.sub(r'\]\(([^\s)]+)\)',local_link,markdown)
                            content=markdown.encode()
                        local='assets/'+sha256(content)+''.join(old.suffixes)
                        write_private(directory/local,content);paths[value]=local
                    return paths[value]
            if key=='locator':
                for old,new in paths.items():value=value.replace(old,new)
        return value
    supplements=[]
    for edition in bundle.get('editions',[]):
        path=edition['outputs']['briefing_markdown']
        if not path:continue
        for name,field in [('briefing-parts.json','parts_manifest'),('audio-manifest.json','audio_manifest'),
                           ('narration-segments.json','narration_segments'),('final-editorial.json','final_editorial')]:
            manifest=(ROOT/path).parent/name
            if manifest.is_file():
                supplements.append({'date':edition['date'],'revision':edition['revision'],
                                    field:relocate(str(manifest.relative_to(ROOT)),'output_paths')})
    portable=relocate(bundle);portable_depth=relocate(depth);portable=relocate(portable)
    from briefing_eval.library import validate
    validate(portable)
    write_json(directory/'library.json',portable);write_json(directory/'depth.json',portable_depth)
    write_json(directory/'story-history.json',relocate(export_history(state)))
    index=['# Reading library','','Private local backup. It includes original email/source provenance and saved tracking links. The separate briefing.md is the document intended for NotebookLM.','',
        f"{len(bundle.get('articles',[]))} articles · {len(bundle.get('topics',[]))} topics · {len(bundle.get('events',[]))} events",'']
    for edition in portable.get('editions',[]):
        if edition['outputs']['briefing_markdown']:
            index+=['- [Briefing '+edition['date']+' · revision '+str(edition['revision'])+']('+edition['outputs']['briefing_markdown']+')']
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
    write_json(directory/'manifest.json',{'format':'daily-briefing-portable-1','schema_version':'1.0.0','created_at':utcnow(),'edition_supplements':supplements,
        'paths_relative_to':'this export directory','private_backup':True,'copied_assets':len(paths),'original_sources_modified':False,
        'story_history':'story-history.json'})
    return directory
