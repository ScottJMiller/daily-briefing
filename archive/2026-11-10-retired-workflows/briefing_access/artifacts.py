"""Inspectable event/paper documents composed from captured evidence and email text."""

from collections import defaultdict
from urllib.parse import urlsplit
import uuid

from .storage import PRIVATE,ROOT,file_sha256,relative,write_json,write_private
from .urls import clean_url


def write_artifacts(normalized,access,private=None):
    from .review import escaped,web_link,local_link,text_fence,context_for
    directory=(private or PRIVATE)/'source-artifacts'
    groups=defaultdict(list)
    for key,message in normalized.items():
        links={l['anchor_id']:l for l in message['links']}
        for item in message['inventory_items']:
            if item['kind']=='embedded':continue
            results=[access[links[a]['url']] for a in item['anchor_ids'] if links[a]['url'] in access]
            kind='event' if item['kind']=='event' else 'paper' if any(r.get('content_kind')=='paper' for r in results) else None
            if not kind or not results:continue
            primary=results[0]
            canonical=clean_url(primary['canonical_url'] or primary['resolved_url'] or primary['direct_url'])
            identifier=str(uuid.uuid5(uuid.NAMESPACE_URL,'daily-briefing:source-artifact:'+kind+':'+canonical))
            groups[(identifier,kind,canonical)].append((key,message,item,results))
    paths={};records=[]
    for (identifier,kind,canonical),members in groups.items():
        meta={};results={r['id']:r for _,_,_,rs in members for r in rs}
        for result in results.values():meta.update(result.get('event_details',{}))
        first=members[0][2]
        title=(meta.get('title') or first['title']) if kind=='event' else next((r['title'] for r in results.values() if r['title']),first['title'])
        path=directory/(identifier+'.md')
        lines=['# '+escaped(title),'',f'ID: `{identifier}` · Type: `{kind}`','',web_link(canonical,'Organizer/source page'),'','Details below are as captured; registration, attendance, and PDF reading are separate actions.','']
        if kind=='event':
            lines += ['| Detail | Captured value |','| --- | --- |']
            for key in ('schedule_text','starts_local','ends_local','availability','venue','attendance_mode'):
                if meta.get(key):lines.append('| '+key+' | '+escaped(meta[key])+' |')
            lines += ['','Registration / replay page: '+web_link(meta.get('registration_url') or canonical),'','## Email descriptions and schedule evidence','']
            for key,message,item,_ in members:
                lines += ['### '+escaped(key),'',text_fence(__import__('json').dumps(item['details'],ensure_ascii=False,indent=2)),'',text_fence(context_for(message['body_text'],item['anchor_ids'],after=1500)),'']
        else:
            pdfs={link['url'] for r in results.values() for link in r.get('related_links',[]) if link['relation']=='pdf'}
            lines += ['Scope: **abstract / paper landing page**. The PDF is linked, not claimed as read.','']
            lines += ['Paper PDF: '+web_link(url,url) for url in sorted(pdfs)]
            primary=next((r for r in results.values() if r.get('content_scope')=='abstract' and r['text_path']),None)
            if primary:lines += ['','## Captured abstract','',text_fence((ROOT/primary['text_path']).read_text()),'']
        lines += ['','## Capture evidence','']
        for result in results.values():
            if result['html_path']:lines.append('- '+local_link(result['html_path'],'source HTML',directory)+f" · SHA-256 `{result['html_sha256']}`")
            if result['text_path']:lines.append('- '+local_link(result['text_path'],'extracted text',directory)+f" · SHA-256 `{result['text_sha256']}`")
        write_private(path,'\n'.join(lines)+'\n')
        for key,message,item,_ in members:paths[item['item_id']]=relative(path)
        records.append({'id':identifier,'kind':kind,'title':title,'canonical_url':canonical,'path':relative(path),'sha256':file_sha256(path),'item_ids':[i['item_id'] for _,_,i,_ in members],'access_ids':list(results),'details':meta})
    write_json(directory/'index.json',{'records':records})
    write_private(directory/'index.md','# Event and paper source artifacts\n\n'+'\n'.join('- '+local_link(r['path'],r['kind']+': '+r['title'],directory) for r in records)+'\n')
    return paths
