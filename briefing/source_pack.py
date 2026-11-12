"""Deterministic Notebook source packs with original wording and dated background."""
import json
import os
from pathlib import Path
import re
import shutil
import uuid

from briefing_access.storage import ROOT, private_dir, write_json, write_private, sha256, file_sha256

VERSION = 'source-pack-1'


def split_text(text, maximum_words, maximum_characters):
    """Split without changing even whitespace. Normal boundary is a source line."""
    chunks=[];current=''
    for line in text.splitlines(keepends=True):
        while line:
            room=maximum_characters-len(current)
            words=maximum_words-len(current.split())
            if room<=0 or words<=0:
                chunks.append(current);current='';continue
            matches=list(re.finditer(r'\S+',line))
            cut=min(len(line),room,matches[words].start() if len(matches)>words else len(line))
            if current and (cut<len(line)):
                chunks.append(current);current='';continue
            if cut<=0: cut=min(len(line),room)
            current+=line[:cut];line=line[cut:]
            if line: chunks.append(current);current=''
    if current: chunks.append(current)
    assert ''.join(chunks)==text
    return chunks or ['']


def visual_companions(directory, versions):
    """Local images with their original captions; no generated image descriptions."""
    import html
    result=[];jobs=[]
    for v in versions:
        if not v.get('assets'): continue
        pages=[];assets=[]
        for asset in v['assets']:
            origin=ROOT/asset['path']
            if file_sha256(origin)!=asset['sha256']: raise ValueError('Diagram changed after indexing.')
            target=directory/'assets'/(asset['sha256']+origin.suffix)
            if not target.exists(): write_private(target,origin.read_bytes())
            assets.append({'path':target.relative_to(directory).as_posix(),'sha256':asset['sha256'],'label':asset.get('label','')})
            pages.append('<section><h1>'+html.escape(v['title'])+'</h1><p>'+html.escape(v.get('published_date') or 'Date unknown')+
                         ' · '+v['document_id']+'</p><img src="../assets/'+target.name+'"><p>'+html.escape(asset.get('label',''))+'</p></section>')
        target=directory/'companions'/(v['document_id']+'.html')
        write_private(target,'<!doctype html><meta charset="utf-8"><title>Source diagrams</title><style>@page{size:A4;margin:16mm}body{font:12px sans-serif}h1{font-size:18px}section{break-after:page}img{max-width:100%;max-height:220mm;object-fit:contain}</style>'+''.join(pages))
        row={'source_id':v['document_id'],'version_id':v['id'],'html':target.relative_to(directory).as_posix(),'assets':assets,
             'pdf':None,'status':'html_available','note':'Original images and captions only; textual article is in the source pack.'}
        result.append(row);jobs.append((target,row))
    if not jobs: return result
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome',headless=True)
            try:
                for target,row in jobs:
                    page=browser.new_page()
                    try:
                        page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(('file:','data:','about:')) else route.abort())
                        page.goto(target.resolve().as_uri(),wait_until='load')
                        pdf=target.with_suffix('.pdf');page.pdf(path=str(pdf),print_background=True)
                        pdf.chmod(0o600);row.update(pdf=pdf.relative_to(directory).as_posix(),status='pdf_available',pdf_sha256=file_sha256(pdf))
                    finally: page.close()
            finally: browser.close()
    except Exception as exc:
        for row in result:
            if not row['pdf']: row['pdf_error']=type(exc).__name__+': '+str(exc).splitlines()[0]
    return result


def publish(catalog, date, current, outcomes, plan, exports, settings, import_reports=None, make_visuals=True):
    """Publish an immutable revision only after all text/manifests are written."""
    background=catalog.historical(current,date,settings.get('background_documents',3))
    identity=sha256(json.dumps({'version':VERSION,'renderer_revision':3,'date':date,'current':sorted(v['id'] for v in current),
        'background':[b['version']['id'] for b in background],'outcomes':outcomes,'controls':plan.get('excluded_controls',[]),
        'settings':settings,'visual_companions':make_visuals,'imports':import_reports or {}},sort_keys=True).encode())
    parent=private_dir(exports/'source-packs'/date)
    for old in sorted(parent.glob('revision-*/manifest.json')):
        value=json.loads(old.read_text())
        if value.get('identity')==identity:
            return {'directory':str(old.parent.relative_to(ROOT)),'manifest':str(old.relative_to(ROOT)),'unchanged':True,**value['outputs']}
    revision=max((int(p.name.split('-')[-1]) for p in parent.glob('revision-*') if p.is_dir()),default=0)+1
    final=parent/('revision-'+str(revision));stage=private_dir(parent/('.building-'+str(uuid.uuid4())))
    try:
        duplicates=[];seen={};entries=[];events=[]
        for v in current:
            if v.get('kind')=='event' or v.get('event'): events.append(v);continue
            key=v['text_sha256'] if catalog.text(v).strip() else v['id']
            if key in seen:
                duplicates.append({'source_id':v['document_id'],'version_id':v['id'],'same_text_as':seen[key],
                                   'basis':'Exact captured-text hash; metadata and appearances retained in the library.'});continue
            seen[key]=v['document_id'];entries.append(('Today',v,None))
        entries += [('Historical background',b['version'],b['selection']) for b in background]
        appearance_map={}
        for a in catalog.rows('appearances'): appearance_map.setdefault(a['version_id'],[]).append(a)
        max_words=settings.get('maximum_pack_words',200000);max_chars=settings.get('maximum_pack_characters',1800000)
        documents=[];sections=[]
        for group,v,selection in entries:
            body=catalog.text(v)
            for asset in v.get('assets',[]):
                origin=ROOT/asset['path'];target=stage/'assets'/(asset['sha256']+origin.suffix)
                if file_sha256(origin)!=asset['sha256']:raise ValueError('Diagram changed after indexing.')
                if not target.exists():write_private(target,origin.read_bytes())
                body=body.replace(str(origin.resolve()),'assets/'+target.name)
            title=v['title'].replace('\n',' ')
            metadata=['## '+title,'','Section: '+group,'Source ID: '+v['document_id'],'Captured version: '+v['id'],
                      'Publisher: '+str(v.get('provider') or 'Unknown'),'Published: '+str(v.get('published_date') or 'Unknown'),
                      'Captured: '+v['captured_at'],'Available material: '+v['scope']]
            if v.get('authors'): metadata.append('Authors: '+', '.join(v['authors']))
            metadata += ['Source link: '+u for u in v.get('urls',[])[:4]]
            if selection: metadata += ['Background selection: '+selection['basis']+'; matching phrases: '+', '.join(selection.get('matched_phrases',[]))]
            appearances=[a for a in appearance_map.get(v['id'],[]) if a.get('date')==date]
            if appearances: metadata += ['Found in: '+', '.join(dict.fromkeys(a.get('newsletter') or a.get('import','Source') for a in appearances))]
            if not body.strip(): metadata += ['No readable article text was captured. Refer to the preserved newsletter text and original link.']
            # Reserve a generous header allowance when splitting an individual source.
            pieces=split_text(body,max(100,max_words-500),max(2000,max_chars-16000))
            for n,piece in enumerate(pieces,1):
                header='\n'.join(metadata)+('\nSource continuation: '+str(n)+' of '+str(len(pieces)) if len(pieces)>1 else '')
                refs='\n'.join('- '+r.get('label','Reference')+': '+r['url'] for r in v.get('references',[]))
                sections.append(header+'\n\n### Preserved source text\n\n'+piece+('\n\n### Source references\n\n'+refs if n==len(pieces) and refs else '')+'\n\n---\n\n')
            documents.append({'source_id':v['document_id'],'version_id':v['id'],'title':v['title'],'section':group,
                              'text_sha256':v['text_sha256'],'words':len(body.split()),'parts':len(pieces),'scope':v['scope'],
                              'selection':selection,'appearances':[a['id'] for a in appearances]})
        intro='# Daily Source Pack — '+date+'\n\nPreserved source material, without AI summaries or editorial rewriting. Publication dates distinguish current reporting from background. Newsletter commentary and publisher articles are separate sources.\n\n'
        parts=[];body=intro
        for section in sections:
            if len(body.split())+len(section.split())>max_words or len(body)+len(section)>max_chars:
                if body!=intro: parts.append(body);body=intro
            body+=section
        if body!=intro or not parts: parts.append(body)
        outputs=[]
        for number,text in enumerate(parts,1):
            name='source-pack.md' if len(parts)==1 else f'source-pack-part-{number:02}.md'
            write_private(stage/name,text);outputs.append({'path':name,'sha256':sha256(text.encode()),'words':len(text.split())})
        event_lines=['# Event invitations — '+date,'','Optional Notebook companion. Original source wording and supplied schedules; no generated event descriptions.','']
        for v in events:
            event_lines += ['## '+v['title'],'','Source ID: '+v['document_id'],'',catalog.text(v),'']
            if v.get('event'): event_lines += ['Original structured schedule metadata:','```json',json.dumps(v['event'],ensure_ascii=False,indent=2),'```','']
            event_lines += v.get('urls',[])+['']
        write_private(stage/'events.md','\n'.join(event_lines)+'\n')
        from .calendar_export import export_file
        calendar=export_file(stage/'events.md')
        visuals=visual_companions(stage,[v for _,v,_ in entries]) if make_visuals else []
        write_private(stage/'notebook-instructions.txt',
            'Create a natural two-host discussion of the supplied daily source pack. Cover the distinct substantive developments, arguments, methods and useful resources across the sources. Combine overlapping coverage without treating repetition as independent confirmation. Preserve important quantities, mechanisms, conditions and disagreements. Identify whose announcement or argument it is. Clearly distinguish dated historical background from current news. Do not invent connections or facts. Use the diagram companions where provided. Event invitations are a separate optional source. Favor useful detail and understanding over a short fixed runtime.\n')
        # The source index is a durable per-revision addition ledger, not mutable notes.
        appearances=[a for a in catalog.rows('appearances') if a.get('date')==date]
        write_json(stage/'library-additions.json',{'schema_version':'source-library-additions-1','date':date,
            'description':'Sources associated with this day, including reused versions. This is a provenance ledger, not a claim that every version was first indexed today.',
            'versions':[v for v in current],'appearances':appearances,'background':[b['version']['id'] for b in background]})
        warnings=[]
        if any(v.get('kind')=='email' for v in current):
            warnings.append('Newsletter bodies preserve embedded invitations and distinct commentary when no unambiguous mechanical event boundary exists. The separate events file contains identified event pages; it is not a semantic deletion of every invitation from raw email prose.')
        if any(v.get('capture_record',{}).get('html_path') and not v.get('assets') for v in current):
            warnings.append('HTML evidence is retained. Remote article diagrams not already captured as local assets are not represented as image content in the text pack; original source links remain available.')
        index=['# Daily Source Pack — '+date,'',
               'Upload the following preserved-text file(s) to NotebookLM, plus useful diagram PDFs. Event invitations are optional. No intermediate AI summaries or TTS were generated.','']
        index += ['- ['+o['path']+']('+o['path']+') — '+str(o['words'])+' words' for o in outputs]
        index += ['- [Discussion instructions](notebook-instructions.txt)','- [Optional event invitations](events.md)',
                  '- [Thunderbird calendar import](events.ics) — '+str(calendar['exported'])+' distinct events',
                  '- [Calendar export details](events-calendar-report.json)','']
        if visuals:
            index += ['## Diagram companions','']
            title_map={v['document_id']:v['title'] for _,v,_ in entries}
            index += ['- ['+title_map[v['source_id']]+']('+str(v['pdf'] or v['html'])+') — '+v['status'] for v in visuals]
        index += ['','## Coverage','',str(len(plan.get('emails',[])))+' newsletters; '+str(len(plan.get('documents',[])))+
                  ' selected destinations; '+str(len(documents))+' source documents in the text pack, including '+str(len(background))+
                  ' historical sources. '+str(len(duplicates))+' exact repeated captures are represented once.','',
                  '## Historical suggestions','']
        index += ['- '+b['version']['title']+' ('+str(b['version'].get('published_date'))+') — '+
                  ', '.join(b['selection'].get('matched_phrases',[])) for b in background] or ['None selected.']
        index += ['','## Capture limitations','']+['- '+w for w in warnings]
        index += ['','[Detailed provenance and access outcomes](manifest.json) · [Daily library ledger](library-additions.json)','']
        write_private(stage/'index.md','\n'.join(index))
        manifest={'schema_version':VERSION,'identity':identity,'date':date,'revision':revision,'model_calls':0,
            'documents':documents,'events':[{'source_id':v['document_id'],'version_id':v['id']} for v in events],
            'duplicates':duplicates,'retrieval_outcomes':outcomes,'excluded_controls':plan.get('excluded_controls',[]),
            'background':[{'source_id':b['version']['document_id'],'version_id':b['version']['id'],**b['selection']} for b in background],
            'imports':import_reports or {},'source_pack_files':outputs,'visual_companions':visuals,'warnings':warnings,
            'outputs':{'index':str((final/'index.md').relative_to(ROOT)),
                'source_packs':[str((final/o['path']).relative_to(ROOT)) for o in outputs],
                'events':str((final/'events.md').relative_to(ROOT)),
                'events_calendar':str((final/'events.ics').relative_to(ROOT)),
                'events_calendar_report':str((final/'events-calendar-report.json').relative_to(ROOT)),
                'library_additions':str((final/'library-additions.json').relative_to(ROOT)),
                'notebook_instructions':str((final/'notebook-instructions.txt').relative_to(ROOT))}}
        write_json(stage/'manifest.json',manifest)
        for d in documents: catalog.text(next(v for _,v,_ in entries if v['id']==d['version_id']))
        os.replace(stage,final)
        for d in documents: catalog.relate(date+':revision-'+str(revision),'included_in_pack',d['version_id'],{'source_id':d['source_id'],'section':d['section']})
        return {'directory':str(final.relative_to(ROOT)),'manifest':str((final/'manifest.json').relative_to(ROOT)),'unchanged':False,**manifest['outputs']}
    except BaseException:
        # Leave no published half-pack; originals and catalog remain available.
        shutil.rmtree(stage,ignore_errors=True)
        raise
