"""Read-only Medium shelf built from original email cards and edition citations."""
from datetime import datetime
from email import policy
from email.parser import BytesParser
from functools import lru_cache
import json
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from briefing_access.storage import ROOT


def post_id(url):
    try:
        p=urlsplit(url);host=(p.hostname or '').lower()
        if p.scheme not in {'http','https'} or p.username or p.password or not (host=='medium.com' or host.endswith('.medium.com')):
            return None
        return (m[1].lower() if (m:=re.search(r'(?:-|/p/)([a-f0-9]{12})/?$',p.path,re.I)) else None)
    except ValueError:return None


def text(value):
    return ' '.join(value.get_text(' ',strip=True).split())


def one_sentence(value):
    value=' '.join(value.split())
    match=re.search(r'[.!?][\u201d\u2019"\)\]]*\s+(?=[A-Z0-9\u201c])',value)
    return value[:match.end()].strip() if match else value


def parse_cards(html):
    soup=BeautifulSoup(html,'html.parser');cards=[];seen=set()
    for anchor in soup.find_all('a',href=True):
        identifier=post_id(anchor['href']);heading=anchor.find(['h1','h2','h3','h4','h5','h6'])
        if not identifier or not heading or identifier in seen:continue
        seen.add(identifier);author=None;publication=None;category=None
        # Find the smallest complete card, stopping before the next article.
        for parent in anchor.parents:
            if parent.name in {'body','html','[document]'}:break
            if len({p for a in parent.find_all('a',href=True) if (p:=post_id(a['href']))})>1:break
            before=[]
            for link in parent.find_all('a',href=True):
                if link is anchor:break
                label=text(link)
                if not label or post_id(link['href']):continue
                if re.search(r'^/(?:tag|topic)/',urlsplit(link['href']).path):
                    category=label;continue
                before.append(label)
            if before:
                author=before[0];publication=before[1] if len(before)>1 else None
                break
        subtitle=next((text(t) for t in anchor.find_all(['h2','h3','h4','p'])
                       if t is not heading and not heading in t.parents and text(t)),None)
        cards.append({'post_id':identifier,'title':text(heading),'url':anchor['href'],
                      'author':author,'publication':publication,'category':category,
                      'blurb':one_sentence(subtitle) if subtitle else None})
    return cards


@lru_cache(maxsize=64)
def _raw_cards(path,modified,size):
    message=BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    body=message.get_body(preferencelist=('html',))
    return parse_cards(body.get_content()) if body else []


def _cards(message):
    path=(ROOT/message['raw_path']).resolve()
    if path.is_relative_to(ROOT) and path.is_file():
        stat=path.stat()
        cards=_raw_cards(path,stat.st_mtime_ns,stat.st_size)
        if cards:return cards
    # A missing HTML original must not hide titles retained in normalized mail.
    path=(ROOT/message['normalized_path']).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():return []
    normalized=json.loads(path.read_text());result=[];seen=set()
    for link in normalized.get('links',[]):
        identifier=post_id(link['url']);title=link.get('heading_text')
        if identifier and title and identifier not in seen:
            result.append({'post_id':identifier,'title':title,'url':link['url'],
                           'author':None,'publication':None,'category':None,'blurb':None})
            seen.add(identifier)
    return result


def medium_articles(state,edition):
    sources={s['id'] for s in state.records('sources') if 'noreply@medium.com' in s['sender_addresses']}
    run=next((r for r in state.records('runs') if r['id']==edition['run_id']),{})
    selected=set(run.get('selected_message_ids',[]))
    tz=ZoneInfo(edition['timezone'])
    messages=[m for m in state.records('messages') if m['source_id'] in sources and
              (m['id'] in selected or datetime.fromisoformat(m['sent_at']).astimezone(tz).date().isoformat()==edition['date'])]
    articles=state.records('articles');by_post={}
    included={i for section in edition['sections'] for i in section['item_ids']}
    included_posts=set()
    for article in articles:
        urls=article['urls'];posts={p for u in urls['original']+[urls.get('canonical'),urls.get('resolved'),urls.get('direct')] if u and (p:=post_id(u))}
        for identifier in posts:
            by_post[identifier]=article
            if article['id'] in included:included_posts.add(identifier)
    results=[];seen=set()
    for message in sorted(messages,key=lambda m:m['sent_at'],reverse=True):
        email_date=datetime.fromisoformat(message['sent_at']).astimezone(tz).date().isoformat()
        for card in _cards(message):
            identifier=card['post_id']
            if identifier in seen:continue
            seen.add(identifier);article=by_post.get(identifier)
            blurb=card['blurb']
            if not blurb and article and article.get('summary'):
                summary=article['summary']
                if summary['findings'] or summary['practical_takeaways']:
                    blurb=one_sentence(summary['takeaway'])
            results.append({**card,'blurb':blurb,'email_date':email_date,'message_id':message['id'],
                            'article_id':article['id'] if article else None,'included':identifier in included_posts})
    return results


def without_medium_links(html,articles):
    """Filter the browser view only; written provenance and spoken prose stay intact."""
    identifiers={a['id'] for a in articles if any(post_id(u) for u in a['urls']['original']+[a['urls'].get('canonical') or ''])}
    soup=BeautifulSoup(html,'html.parser')
    def excluded(link):
        href=link.get('href','')
        return post_id(href) or (href.startswith('#article/') and href.split('/')[-1] in identifiers)
    for paragraph in soup.find_all('p'):
        if not paragraph.get_text().startswith('Sources: '):continue
        links=paragraph.find_all('a')
        if not any(excluded(a) for a in links):continue
        keep=[a.extract() for a in links if not excluded(a)]
        if not keep:paragraph.decompose();continue
        paragraph.clear();paragraph.append('Sources: ')
        for n,link in enumerate(keep):
            if n:paragraph.append(', ')
            paragraph.append(link)
    for link in list(soup.find_all('a',href=True)):
        if not excluded(link):continue
        row=link.find_parent('li')
        if row and len(row.find_all('a'))==1:row.decompose()
        else:link.unwrap()
    for heading in soup.find_all(['h2','h3']):
        if heading.get_text(strip=True)!='Source links':continue
        listing=heading.find_next_sibling()
        if listing and listing.name=='ul' and not listing.find('li'):
            listing.decompose();heading.decompose()
    return str(soup)
