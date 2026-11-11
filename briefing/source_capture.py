"""Mechanical source import; no generated summaries or model dependencies."""
import copy
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
import json
import mailbox
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, NavigableString

from briefing_access.storage import ROOT, read_json, write_private, sha256, file_sha256, utcnow
from briefing_access.urls import clean_url, direct_destination, action_url


def control_reason(link):
    # Reuse the reviewed mechanical rules without importing any model pipeline.
    url = link.get('alternative',{}).get('url') or link['url']
    direct,_ = direct_destination(url);p = urlsplit(direct)
    label = ' '.join(link.get('text','').casefold().split()).strip(' →↗›')
    if p.scheme not in {'http','https'}: return 'Non-HTTP metadata/contact link.'
    if action_url(direct): return 'Mail/account-changing action.'
    if re.fullmatch(r'(?:sign ?up|sign ?in|log ?in|advertise(?: with us)?|partner with us|follow on x|archive|view (?:this )?(?:email )?(?:online|in browser)|read online|unsubscribe|(?:manage|update) (?:your |subscription )?(?:preferences|subscriptions)|email preferences|share|forward|careers|privacy policy|terms(?: of service)?|apply here|create your own role|track your referrals here\.?|why did i get this\??|help center|control your recommendations|switch to the weekly digest|get in touch\.?|yes|no|helpful|not helpful|like|comment|restack)',label): return 'Template navigation/control.'
    if re.fullmatch(r'(?:loved it|average|it sucked|it was ok|terrible|awesome|decent|not great)(?:\s*[🧠⭐★☆👍👎])*',label): return 'Newsletter rating action.'
    host = (p.hostname or '').lower()
    if host.startswith(('refer.','referral.','hub.sparklp.')): return 'Referral navigation.'
    if host in {'x.com','twitter.com','www.twitter.com','www.x.com'} and '/status/' not in p.path: return 'Social profile.'
    if host.endswith('linkedin.com') and p.path.startswith(('/in/','/company/')): return 'Profile metadata.'
    if host=='medium.com' and not re.search(r'(?:-|/p/)[a-f0-9]{12}/?$',p.path): return 'Medium navigation.'
    if host in {'help.medium.com','itunes.apple.com','play.google.com','email.beehiivstatus.com'}: return 'Help/app navigation.'
    if host in {'chatgpt.com','claude.ai'} and not p.path.strip('/'): return 'Chat launch.'
    if re.search(r'/(?:feedback|vote|poll)(?:/|$)',p.path,re.I) and re.search(r'feedback|good|bad|rate|vote',label): return 'Feedback action.'
    return None


def markdown(node, base=''):
    """Retain headings, code indentation, lists, table cells and link targets."""
    if isinstance(node,NavigableString): return str(node)
    name = getattr(node,'name',None)
    if name in {'script','style','head','nav','footer','form','button','iframe','svg'}: return ''
    if name=='pre': return '\n\n```\n'+node.get_text().rstrip()+'\n```\n\n'
    if name=='code': return '`'+node.get_text()+'`'
    if name=='img':
        alt = node.get('alt','Diagram or image');src = node.get('src','')
        return '\n\n!['+alt.replace(']','\\]')+']('+urljoin(base,src)+')\n\n' if src else ''
    if name=='table':
        rows = [[c.get_text(' ',strip=True).replace('|','\\|') for c in r.find_all(['th','td'],recursive=False)] for r in node.find_all('tr')]
        rows = [r for r in rows if r]
        if not rows: return ''
        width=max(map(len,rows));rows=[r+['']*(width-len(r)) for r in rows]
        return '\n\n'+'\n'.join(['| '+' | '.join(rows[0])+' |','| '+' | '.join(['---']*width)+' |']+['| '+' | '.join(r)+' |' for r in rows[1:]])+'\n\n'
    body = ''.join(markdown(c,base) for c in node.children) if hasattr(node,'children') else ''
    if name=='a':
        href = urljoin(base,node.get('href',''))
        return '['+body+'](<'+href+'>)' if href.startswith(('http://','https://')) and not action_url(href) else body
    if name and re.fullmatch(r'h[1-6]',name): return '\n\n'+'#'*int(name[1])+' '+body.strip()+'\n\n'
    if name=='li': return '\n- '+body.strip().replace('\n','\n  ')+'\n'
    if name=='br': return '\n'
    if name in {'p','div','section','article','ul','ol','blockquote','figure','figcaption'}: return '\n\n'+body.strip()+'\n\n'
    return body


def clean_email(normalized):
    links = {l['anchor_id']:l for l in normalized['links']}
    result=[];removed=[]
    for line in normalized['body_text'].splitlines():
        aids = re.findall(r'\[(L\d+)\]',line)
        if aids and all(a in links and control_reason(links[a]) for a in aids):
            # A long paragraph may contain substantive words alongside a control.
            stripped=re.sub(r'\[L\d+\]','',line).strip()
            if len(stripped.split())<18: removed.append(line);continue
        if re.search(r'^(?:this email was sent to|you received this email|our mailing address|manage your preferences|unsubscribe\b)',line,re.I): removed.append(line);continue
        for aid in aids:
            if aid in links:
                link=links[aid];url=link.get('alternative',{}).get('url') or link['url']
                line=line.replace('['+aid+']','' if control_reason(link) else '(<'+url+'>)')
        result.append(line)
    return '\n'.join(result).strip()+'\n',removed


def email_import(catalog, email):
    n=read_json(ROOT/email['normalized_path'])
    if file_sha256(ROOT/email['raw_path'])!=email['raw_sha256']: raise ValueError('Original email evidence changed.')
    text,removed=clean_email(n)
    version=catalog.ingest('email:'+email['id'],text,{'title':email['subject'],'kind':'email','provider':email['newsletter'],
        'scope':'email_text','authors':[],'published_date':email['sent_at'],'captured_at':email.get('received_at') or email['sent_at'],
        'urls':[n['published_copy_url']] if n.get('published_copy_url') else [],'headings':[],
        'evidence':[{'path':email['raw_path'],'sha256':email['raw_sha256']}],
        'cleanup':{'removed_template_lines':removed,'raw_normalized_text_path':email['normalized_path']}},
        {'message_id':email['id'],'date':email['edition_date'],'email_key':email['key'],'newsletter':email['newsletter']})
    return version


def capture_import(catalog, capture, appearance, labels=None, context=None):
    evidence=[]
    for kind in ['text','html']:
        path=capture.get(kind+'_path')
        if path:
            if file_sha256(ROOT/path)!=capture[kind+'_sha256']: raise ValueError('Capture evidence changed: '+path)
            evidence.append({'path':path,'sha256':capture[kind+'_sha256']})
    status=capture['status'];readable=status in {'full_text','excerpt_only'}
    text=(ROOT/capture['text_path']).read_text() if readable and capture.get('text_path') else ''
    urls=list(dict.fromkeys(capture[k] for k in ['original_url','direct_url','resolved_url','canonical_url'] if capture.get(k)))
    # Medium's resolved_url can be the RSS feed, not the article. Prefer the exact
    # matched item/direct post identity; never identify all author posts as one feed.
    direct=capture.get('rss',{}).get('item_url') or capture.get('resolved_url') or capture.get('direct_url') or capture['original_url']
    if capture.get('method')=='medium_rss': direct=capture.get('rss',{}).get('item_url') or capture.get('direct_url') or capture['original_url']
    title=capture.get('title') or next((l for l in (labels or []) if l),None) or direct
    scope=capture.get('content_scope') or ('captured_text' if status=='full_text' else 'excerpt' if status=='excerpt_only' else 'title_only' if status=='title_only' else 'unavailable')
    related=capture.get('related_links',[])
    return catalog.ingest('url:'+clean_url(direct),text,{'title':title,'kind':capture.get('content_kind') or 'article',
        'provider':urlsplit(direct).hostname,'scope':scope,'status':status,'authors':capture.get('authors') or [],
        'published_date':capture.get('published_at_text'),'captured_at':capture.get('retrieved_at') or capture.get('attempted_at') or utcnow(),
        'urls':urls,'headings':[],'evidence':evidence,'references':[{'url':r['url'],'label':r.get('label',''),'relation':r.get('relation','related_link')} for r in related],
        'event':capture.get('event_details') or None,'access_reason':capture.get('reason',''),
        'capture_record':capture,'email_labels':labels or [],'email_context':context or ''},appearance)


def import_plan(catalog, output):
    plan=read_json(output/'prepared.json');versions=[];outcomes=[]
    for email in plan['emails']: versions.append(email_import(catalog,email))
    emails={e['key']:e for e in plan['emails']}
    for document in plan['documents']:
        email=emails[document['email']];path=output/'retrieval'/(document['id']+'.json')
        if not path.exists():
            outcomes.append({'document':document['id'],'email':document['email'],'status':'missing_capture','urls':[a['url'] for a in document['aliases']]});continue
        saved=read_json(path)
        for number,cap in enumerate([saved['capture'],*[f['capture'] for f in saved.get('followups',[])]],1):
            v=capture_import(catalog,cap,{'message_id':email['id'],'date':plan['edition_date'],'email_key':email['key'],
                'newsletter':email['newsletter'],'anchor_ids':[a['anchor_id'] for a in document['aliases']],'capture_locator':document['id']+':'+str(number)},
                [a.get('heading_text') or a['text'] for a in document['aliases']],
                '\n\n'.join(dict.fromkeys(a.get('context','') for a in document['aliases'])))
            versions.append(v);outcomes.append({'document':document['id'],'email':document['email'],'source_id':v['document_id'],'version_id':v['id'],
                                              'status':cap['status'],'scope':v['scope'],'followup':number>1})
    return plan,list({v['id']:v for v in versions}.values()),outcomes


def import_saved(catalog, state):
    """Only raw captures/EMLs; historical model notes are never source evidence."""
    imported=[];errors=[]
    folders=sorted((state.directory/'discovery').glob('*'))+sorted((state.directory/'source-packs').glob('*'))
    for folder in folders:
        if not (folder/'prepared.json').exists(): continue
        try:
            plan,versions,_=import_plan(catalog,folder);imported+= [v['id'] for v in versions]
        except (ValueError,OSError,KeyError) as exc: errors.append({'path':str(folder.relative_to(ROOT)),'error':str(exc)})
    # Phase 2 / earlier production accepted access records also retain original
    # snapshots. Preserve each provenance-bearing version without model prose.
    for row in state.db.execute('SELECT payload FROM depth_history'):
        try:
            depth=json.loads(row[0])
            for cap in depth.get('accepted_access_records',[]):
                v=capture_import(catalog,cap,{'import':'legacy_original_capture','legacy_item_id':depth['item_id']})
                imported.append(v['id'])
        except (ValueError,OSError,KeyError) as exc: errors.append({'source':'legacy_capture','error':str(exc)})
    return {'versions_seen':len(set(imported)),'errors':errors}


def import_bbg(catalog, root, mailbox_path=None):
    """Read generated BBG exports and original reference lists, never rebuild BBG."""
    root=Path(root).expanduser().resolve();index=root/'site/search-index.js'
    if not index.exists(): return {'status':'unavailable','path':str(root),'reason':'BBG generated search index not found.'}
    raw=index.read_text();match=re.fullmatch(r'\s*window\.LIBRARY\s*=\s*(.*?)\s*;?\s*',raw,re.S)
    if not match: raise ValueError('Unrecognized BBG index; refusing to execute JavaScript.')
    rows=json.loads(match[1]);originals={};exchange={};exchange_error=None
    machine_export=root/'site/source-library.json'
    if machine_export.exists():
        try:
            package=read_json(machine_export)
            if package.get('schema_version')!='bbg-source-library-1':raise ValueError('Unrecognized BBG source export version.')
            if package.get('search_index_sha256')!=file_sha256(index):raise ValueError('BBG source export belongs to a different search-index generation.')
            exchange={r['id']:r for r in package['articles']}
        except (OSError,ValueError,KeyError,TypeError) as exc:exchange_error=str(exc)
    mailbox_path=Path(mailbox_path).expanduser() if mailbox_path else None
    if mailbox_path and mailbox_path.exists():
        from briefing_access.mail import stable_mailbox_copy
        from email.utils import parsedate_to_datetime
        with stable_mailbox_copy(mailbox_path,catalog.directory/'mailbox-snapshots') as (snapshot,_):
            box=mailbox.mbox(snapshot,create=False)
            try:
                for key in box.iterkeys():
                    with box.get_file(key) as handle: data=handle.read()
                    msg=BytesParser(policy=policy.default).parsebytes(data)
                    try: date=parsedate_to_datetime(str(msg['Date'])).astimezone(timezone.utc).date().isoformat()
                    except (ValueError,TypeError): continue
                    originals[(str(msg['Subject']),date)]=(msg,data)
            finally: box.close()
    # An exchange may supply a Message-ID that the older mailbox matcher could
    # not recover (for example a folded Subject). Enrich the existing BBG source
    # rather than changing its already-published local identity.
    identities={}
    for version in catalog.rows('versions'):
        if version.get('provider')=='ByteByteGo' and version.get('bbg_id'):
            identities.setdefault(version['bbg_id'],version['identity'])
    imported=[];errors=[];latest=max((r['date'] for r in rows),default=None)
    for row in rows:
        try:
            page=(root/'site'/row['url']).resolve()
            if not page.is_relative_to(root/'site'): raise ValueError('BBG page escapes its archive.')
            source=page.read_bytes();soup=BeautifulSoup(source,'html.parser');body=soup.select_one('article.reading .prose')
            if not body: raise ValueError('BBG article body not recognized.')
            refs=[];evidence=[];external_id=row['id'];url_list=[]
            original=originals.get((row.get('original_title',row['title']),row['date']))
            if original:
                msg,data=original;external_id=str(msg.get('Message-ID') or '').strip() or row['id'];digest=sha256(data)
                path=catalog.directory/'evidence'/(digest+'.eml')
                if not path.exists(): write_private(path,data)
                evidence.append({'path':str(path.relative_to(ROOT)),'sha256':digest})
                part=msg.get_body(preferencelist=('html',))
                if part:
                    mail_soup=BeautifulSoup(part.get_content(),'html.parser');container=mail_soup.select_one('.body.markup') or mail_soup
                    marker=container.find(string=lambda v:bool(re.fullmatch(r'\s*(?:References|Sources|Further reading)\s*[:：]?\s*',str(v),re.I)))
                    if marker:
                        heading=marker.find_parent(['h1','h2','h3','h4','p']) or marker.parent
                        for node in heading.next_siblings:
                            if not getattr(node,'name',None): continue
                            label=node.get_text(' ',strip=True)
                            if node.name in {'h1','h2','h3','h4'} or re.search(r'Unsubscribe|©|^(?:Like|Comment|Restack|Thanks for|Thank you)',label,re.I): break
                            for a in node.find_all('a',href=True):
                                visible=a.get_text(' ',strip=True);href=a['href']
                                if action_url(href): continue
                                target=visible if re.fullmatch(r'https?://\S+',visible) else href
                                refs.append({'label':label if len(label)<350 else visible,'url':target,'original_url':href,
                                             'destination_basis':'visible_reference_url' if target==visible else 'original_link','relation':'cites'})
            exported=exchange.get(row['id'],{})
            if exported:
                # The existing rendered article remains authoritative for body
                # text. The exchange adds reference/identity metadata only.
                exported_refs=[]
                for ref in exported.get('references',[]):
                    target=ref.get('resolved_url') or ref.get('url') or ref.get('original_url')
                    if target and urlsplit(target).scheme in {'http','https'} and not action_url(target):
                        exported_refs.append({**ref,'url':target,'relation':'cites'})
                if exported_refs:refs=exported_refs
                if not original and exported.get('original_message_id'):external_id=exported['original_message_id']
                if exported.get('original_post_url'):url_list.append(exported['original_post_url'])
            assets=[]
            for image in body.find_all('img',src=True):
                asset=(page.parent/image['src']).resolve()
                if not asset.is_relative_to(root/'site/assets') or not asset.is_file(): continue
                digest=file_sha256(asset);target=catalog.directory/'assets'/(digest+asset.suffix.lower())
                if not target.exists(): write_private(target,asset.read_bytes())
                assets.append({'path':str(target.relative_to(ROOT)),'sha256':digest,'label':image.get('alt','Diagram'),'source_path':str(asset)})
                image['src']=str(target.resolve())
            text=markdown(body).strip()+'\n'
            html_digest=sha256(str(body).encode());html_path=catalog.directory/'evidence'/(html_digest+'.html')
            if not html_path.exists(): write_private(html_path,str(body))
            evidence.append({'path':str(html_path.relative_to(ROOT)),'sha256':html_digest})
            v=catalog.ingest(identities.get(row['id'],'bbg:'+external_id),text,{'title':row['title'],'kind':'collection' if row['kind']=='Collection' else 'article',
                'provider':'ByteByteGo','scope':'excerpt' if row['preview'] else 'email_article','status':'excerpt_only' if row['preview'] else 'full_text',
                'authors':[],'published_date':row['date'],'captured_at':row['date']+'T00:00:00+00:00','urls':url_list,
                'headings':[h.get_text(' ',strip=True) for h in body.find_all(re.compile('^h[1-6]$'))],
                'evidence':evidence,'assets':assets,'references':refs,'bbg_id':row['id'],'bbg_page':str(page),
                'source_html_path':str(html_path.relative_to(ROOT)),'source_format':row['kind'],'original_search_text':row['text']},
                {'import':'bytebytego','external_id':row['id'],'date':row['date'],'archive_page':str(page)})
            if external_id!=row['id']:
                catalog.relate(v['document_id'],'source_message_id',external_id,{'basis':'Original email identity; existing local source ID retained.'})
            imported.append(v['id'])
        except (ValueError,OSError,KeyError) as exc: errors.append({'id':row.get('id'),'error':str(exc)})
    if exchange_error:errors.append({'source':'source-library.json','error':exchange_error,'fallback':'Existing HTML/index and original-mail reference extraction remain available.'})
    report={'status':'partial' if errors else 'indexed','entries':len(rows),'versions_seen':len(imported),'latest_article_date':latest,
            'exchange_export':'validated' if exchange else 'unavailable_or_rejected',
            'index_sha256':file_sha256(index),'index_modified_at':datetime.fromtimestamp(index.stat().st_mtime,timezone.utc).isoformat(),
            'freshness_note':'Reads latest existing BBG export. BBG updater remains separate; no BBG files were changed.',
            'source':str(root),'errors':errors}
    with catalog.db: catalog.db.execute('INSERT OR REPLACE INTO imports VALUES (?,?)',('bytebytego',json.dumps(report)))
    return report
