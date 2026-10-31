"""Read source formats without treating word count as proof of completeness."""

import json
import re
from datetime import datetime
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from .reading_rules import domain_matches,rules


def structured_data(soup):
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.string or tag.get_text())
        except (ValueError,TypeError):
            continue
        queue = data if isinstance(data,list) else [data]
        while queue:
            obj = queue.pop()
            if not isinstance(obj,dict):
                continue
            yield obj
            graph = obj.get('@graph')
            queue.extend(graph if isinstance(graph,list) else [graph] if isinstance(graph,dict) else [])


def plain(node):
    return node.get_text('\n',strip=True) if node else ''


def event_metadata(soup,url):
    result = {}
    for obj in structured_data(soup):
        if 'event' not in str(obj.get('@type','')).lower():
            continue
        for target,source in (('title','name'),('starts_at','startDate'),('ends_at','endDate')):
            if isinstance(obj.get(source),str):
                result[target] = obj[source]
        location = obj.get('location')
        if isinstance(location,dict):
            result['venue'] = location.get('name') or location.get('url') or ''
            if location.get('@type') == 'VirtualLocation':
                result['attendance_mode'] = 'online'
        offers = obj.get('offers',[])
        if isinstance(offers,dict): offers=[offers]
        for offer in offers:
            if isinstance(offer,dict) and isinstance(offer.get('url'),str):
                result['registration_url'] = urljoin(url,offer['url'])
                break
    heading = soup.select_one('#tns-webinar-heading')
    details = soup.select_one('.event-details__list')
    if heading or details:
        title = (heading or soup).find('h1')
        if title: result['title']=title.get_text(' ',strip=True)
        wording = (heading or details).get_text(' ',strip=True)
        result['schedule_text']=wording
        if 'on demand' in wording.lower():
            result['availability']='on_demand'
        else:
            date = re.search(r'([A-Z][a-z]+ \d{1,2}, \d{4})',wording)
            clock = re.search(r'(\d{1,2}(?::\d{2})?)\s*(am|pm)\s*(PT|ET|CET)',wording,re.I)
            if date and clock:
                stamp=datetime.strptime(date[1]+' '+clock[1]+' '+clock[2].upper(),'%B %d, %Y '+('%I:%M' if ':' in clock[1] else '%I')+' %p')
                zone={'PT':'America/Los_Angeles','ET':'America/New_York','CET':'Europe/Berlin'}[clock[3].upper()]
                result['starts_at']=stamp.replace(tzinfo=ZoneInfo(zone)).isoformat()
                result['availability']='scheduled'
    if '/on-demand/' in urlsplit(url).path:
        result['availability']='on_demand'
    if result:
        result.setdefault('registration_url',url)
        for name in ('starts_at','ends_at'):
            if name in result:
                try: result[name.replace('_at','_local')]=datetime.fromisoformat(result[name].replace('Z','+00:00')).astimezone(ZoneInfo('America/New_York')).isoformat()
                except ValueError: pass
    return result


def format_content(soup,url):
    host=(urlsplit(url).hostname or '').lower()
    path=urlsplit(url).path
    data={'content_kind':'article','content_scope':'page_text','related_links':[]}
    def body(node,kind,scope):
        text=plain(node)
        if text:
            data.update(text=text,content_kind=kind,content_scope=scope,format_complete=True)
    if domain_matches(url,rules()['papers']['domains']) and path.startswith('/abs/'):
        abstract=soup.select_one('blockquote.abstract')
        body(abstract,'paper','abstract')
        if data.get('text'):
            data['text']=re.sub(r'^Abstract:\s*','',data['text'])
        title=soup.select_one('meta[name="citation_title"]')
        if title: data['title']=title.get('content')
        data['authors']=[t.get('content') for t in soup.select('meta[name="citation_author"]') if t.get('content')]
        for a in soup.select('a[href]'):
            if urlsplit(urljoin(url,a['href'])).path.startswith('/pdf/'):
                data['related_links']=[{'url':urljoin(url,a['href']),'label':'Paper PDF','relation':'pdf'}];break
    elif host in {'youtube.com','www.youtube.com','youtu.be'}:
        data.update(content_kind='video',content_scope='video_description',format_complete=False)
        title=soup.select_one('meta[name="title"]')
        if title: data['title']=title.get('content')
        description=soup.select_one('ytd-text-inline-expander#description-inline-expander')
        text=plain(description)
        if not text:
            for tag in soup.find_all('script'):
                source=tag.string or tag.get_text()
                for match in re.finditer(r'"videoSummaryParagraphViewModel"\s*:',source):
                    try:
                        obj,_=json.JSONDecoder().raw_decode(source[match.end():].lstrip())
                        text=obj['text']['content']
                    except (ValueError,TypeError,KeyError): continue
                    if isinstance(text,str) and text: break
                if isinstance(text,str) and text:break
        if not text:
            for obj in structured_data(soup):
                if obj.get('@type')=='VideoObject' and isinstance(obj.get('description'),str):
                    text=obj['description'];break
        data['text']=text or ''
    elif host=='huggingface.co':
        body(soup.select_one('.model-card-content'),'model_card','model_card')
    elif host=='github.com' and '/releases/' in path:
        body(soup.select_one('.markdown-body'),'release_notes','release_notes')
    elif host.startswith('archive.') and soup.select_one('.post-body'):
        # These archives contain complete short posts, not article teasers.
        nodes=soup.select('article .post-body')
        if nodes:
            data.update(text='\n\n'.join(plain(t) for t in nodes),content_kind='short_post',content_scope='post',format_complete=True)
    elif host=='threadreaderapp.com':
        nodes=soup.select('.content-tweet.allow-preview')
        if nodes:
            data.update(text='\n\n'.join(plain(t) for t in nodes),content_kind='short_post',content_scope='thread',format_complete=True)
    elif soup.find('main') and soup.find('main').find('h1') and any(p in path for p in ('/blog/','/news/')):
        main=BeautifulSoup(str(soup.find('main')),'html.parser')
        for node in main.select('nav,footer,aside,form,button,video,svg,script,style'):
            node.decompose()
        for section in main.find_all('section'):
            heading=section.find(['h1','h2'])
            if heading and heading.get_text(' ',strip=True).lower() in {'related posts','related articles','more from this author'}:
                section.decompose()
        text=plain(main)
        if len(text.split())>=200:
            data.update(text=text,format_complete=True)
    for anchor in soup.select('a[href]'):
        label=anchor.get_text(' ',strip=True)
        if label.lower()=='read the announcement':
            data['related_links'].append({'url':urljoin(url,anchor['href']),'label':label,'relation':'announcement'})
    data['event_details']=event_metadata(soup,url)
    if data['event_details']:
        data['content_kind']='event'
    return data
