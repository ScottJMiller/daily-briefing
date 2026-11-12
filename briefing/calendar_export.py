"""Deterministic RFC 5545 export from the preserved events Markdown companion."""
from datetime import date,datetime,timedelta,timezone
import json
from pathlib import Path
import re
import uuid

from briefing_access.storage import write_private,write_json

NAMESPACE=uuid.UUID('c0ca885c-ef7d-4d75-b531-af42facafbb5')


def escape(value):
    return str(value).replace('\\','\\\\').replace('\r\n','\n').replace('\r','\n').replace('\n','\\n').replace(';','\\;').replace(',','\\,')


def fold(line):
    """Fold at 75 UTF-8 octets, counting continuation whitespace."""
    parts=[];current='';size=0
    for character in line:
        width=len(character.encode('utf-8'))
        if size+width>75:parts.append(current);current=' ';size=1
        current+=character;size+=width
    return '\r\n'.join([*parts,current])


def schedule(value):
    if not isinstance(value,str):raise ValueError('No supplied start date/time.')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):return date.fromisoformat(value)
    instant=datetime.fromisoformat(value.replace('Z','+00:00'))
    if instant.tzinfo is None or instant.utcoffset() is None:raise ValueError('Date/time has no explicit timezone.')
    return instant.astimezone(timezone.utc)


def parse(markdown):
    result=[]
    for section in re.split(r'^## ',markdown,flags=re.M)[1:]:
        title,_,body=section.partition('\n')
        source=re.search(r'^Source ID: (.+)$',body,re.M)
        block=re.search(r'Original structured schedule metadata:\s*```json\s*\n(.*?)\n```',body,re.S)
        metadata=None;error=None
        if block:
            try:
                metadata=json.loads(block.group(1))
                if not isinstance(metadata,dict):raise ValueError('Schedule metadata is not an object.')
            except ValueError as exc:error='Invalid schedule metadata: '+str(exc)
        result.append({'title':title.strip(),'source_id':source.group(1).strip() if source else None,
                       'body':body[:block.start()].strip() if block else body.strip(),
                       'event':metadata,'error':error})
    return result


def render(markdown,stamp=None):
    stamp=(stamp or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Daily Briefing//Source Event Export//EN','CALSCALE:GREGORIAN',
           'X-WR-CALNAME:Daily Briefing events']
    groups={};skipped=[];duplicates=[]
    for item in parse(markdown):
        try:
            if item['error']:raise ValueError(item['error'])
            e=item['event']
            if not e:raise ValueError('No structured schedule; preserved in events.md only.')
            start=schedule(e.get('starts_at'));end=schedule(e['ends_at']) if e.get('ends_at') else None
            if end is not None and type(end) is not type(start):raise ValueError('Start and end mix date-only and timed values.')
            if end is not None and (end<start or (isinstance(start,datetime) and end==start)):raise ValueError('End does not follow start.')
            title=e.get('title') or item['title'];venue=e.get('venue') or ''
            # Tracking variants and repeated newsletter appearances are not new events.
            key='|'.join([' '.join(title.casefold().split()),start.isoformat(),' '.join(venue.casefold().split())])
            if key in groups:
                groups[key]['sources'].append(item['source_id']);duplicates.append({'source_id':item['source_id'],'same_event_as':groups[key]['sources'][0]});continue
            groups[key]={'title':title,'venue':venue,'start':start,'end':end,'event':e,'body':item['body'],'sources':[item['source_id']]}
        except (ValueError,TypeError,AttributeError) as exc:skipped.append({'title':item['title'],'source_id':item['source_id'],'reason':str(exc)})
    for key,group in groups.items():
        start=group['start'];end=group['end'];e=group['event']
        lines += ['BEGIN:VEVENT','UID:'+str(uuid.uuid5(NAMESPACE,key))+'@daily-briefing.local','DTSTAMP:'+stamp,
                  'SUMMARY:'+escape(group['title']),'TRANSP:TRANSPARENT']
        if isinstance(start,datetime):
            lines.append('DTSTART:'+start.strftime('%Y%m%dT%H%M%SZ'))
            if end:lines.append('DTEND:'+end.strftime('%Y%m%dT%H%M%SZ'))
        else:
            lines.append('DTSTART;VALUE=DATE:'+start.strftime('%Y%m%d'))
            # Publisher date-only ranges describe days attended; ICS ends exclusively.
            if end:lines.append('DTEND;VALUE=DATE:'+(end+timedelta(days=1)).strftime('%Y%m%d'))
        if group['venue']:lines.append('LOCATION:'+escape(group['venue']))
        url=e.get('registration_url')
        if isinstance(url,str) and re.match(r'^https?://[^\s]+$',url):lines.append('URL:'+url)
        description=group['body']+'\n\nSource IDs: '+', '.join(s for s in dict.fromkeys(group['sources']) if s)
        if url:description+='\nRegistration/source: '+url
        description+='\n\nPreserved invitation; importing does not register you for this event.'
        lines += ['DESCRIPTION:'+escape(description),'END:VEVENT']
    lines.append('END:VCALENDAR')
    return '\r\n'.join(fold(line) for line in lines)+'\r\n',{'exported':len(groups),'duplicates':duplicates,'skipped':skipped,
        'date_only_end_policy':'Publisher date-only end dates are inclusive; ICS DTEND is the following day.',
        'past_events':'Retained with their original dates. No alarms or invitations are sent.'}


def export_file(events_path):
    path=Path(events_path);calendar,report=render(path.read_text(encoding='utf-8'))
    target=path.with_suffix('.ics');write_private(target,calendar)
    write_json(path.with_name('events-calendar-report.json'),report)
    return {'calendar':str(target),'report':str(path.with_name('events-calendar-report.json')),**report}
