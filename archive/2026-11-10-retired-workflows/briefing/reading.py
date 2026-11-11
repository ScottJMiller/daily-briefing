"""Shared safe retrieval and grounded records with honest exact-depth companions."""
import copy
import json
from urllib.parse import urlsplit,urlunsplit
import uuid

from briefing_access.fetch import Reader
from briefing_access.storage import ROOT,read_json,write_json,file_sha256,sha256,utcnow,relative
from briefing_access.urls import clean_url,direct_destination
from briefing_eval.baseline import Sanitizer,chunks
from briefing_eval.contract import SYSTEM,SCHEMA,validate_result
from briefing_eval.library import map_retrieval,enrich_event

VERSION='reading-notes-v5-optional-limitations'

class ReadingReader(Reader):
    @staticmethod
    def rewrite_url(url):
        parts=urlsplit(url)
        if (parts.hostname or '') in {'arxiv.org','www.arxiv.org'} and parts.path.startswith('/pdf/'):
            return urlunsplit((parts.scheme,parts.netloc,parts.path.replace('/pdf/','/abs/',1).removesuffix('.pdf'),parts.query,''))
        return url

class Sources:
    def __init__(self,state):
        self.state=state;self.reader=ReadingReader(state.directory/'access')

    def fetch(self,url,title=None,alternative=None,retry=False):
        direct,_=direct_destination(url)
        # Supplied local evidence takes precedence even during explicit retries.
        for candidate in [url,direct]:
            row=self.state.db.execute('SELECT payload FROM captures WHERE url=?',(clean_url(candidate),)).fetchone()
            if row and json.loads(row[0]).get('method')=='local_file':
                record=json.loads(row[0]);self.check(record);return record
        if not retry:
            for candidate in [url,direct]:
                row=self.state.db.execute('SELECT payload FROM captures WHERE url=?',(clean_url(candidate),)).fetchone()
                if row:
                    record=json.loads(row[0]);self.check(record)
                    if record.get('method')=='http':
                        record=self.reader.recover_cached(record)
                        self._store(url,record)
                    return record
        requested=url
        if retry:
            previous=self.reader.force;self.reader.force=True
        try:record=self.reader.fetch(url,alternative=alternative,title=title)
        finally:
            if retry:self.reader.force=previous
        self.check(record)
        self._store(requested,record)
        return record

    def _store(self,requested,record):
        self.provenance(record)
        with self.state.db:
            self.state.db.execute('INSERT OR REPLACE INTO captures VALUES (?,?)',(clean_url(requested),json.dumps(record)))
            for field in ['original_url','direct_url','resolved_url','canonical_url']:
                if record.get(field):self.state.db.execute('INSERT OR REPLACE INTO captures VALUES (?,?)',(clean_url(record[field]),json.dumps(record)))

    def provenance(self,record):
        evidence=record.get('destination_evidence')
        if evidence and not evidence.get('source_path'):
            row=self.state.db.execute('SELECT payload FROM records WHERE id=?',(evidence.get('record_id'),)).fetchone()
            message=json.loads(row[0]) if row else None
            if message and message.get('raw_sha256')==evidence.get('source_sha256'):
                if file_sha256(ROOT/message['raw_path'])!=evidence['source_sha256']:
                    raise ValueError('Redirect alternative source hash changed.')
                record['destination_evidence']={**evidence,'source_path':message['raw_path']}
        return record

    @staticmethod
    def check(record):
        for field in ['text','html']:
            if record.get(field+'_path') and file_sha256(ROOT/record[field+'_path'])!=record[field+'_sha256']:
                raise ValueError('Source snapshot hash changed; refusing unsupported evidence.')
        supplied=record.get('local_source')
        if supplied and file_sha256(ROOT/supplied['source_path'])!=supplied['source_sha256']:
            raise ValueError('Imported source hash changed; refusing unsupported evidence.')


def packet_for(message,source,item,captures):
    sanitizer=Sanitizer();selected=next((c for c in captures if c.get('text_path') and c['status'] in {'full_text','excerpt_only'}),None)
    if selected and selected.get('reading_policy',{}).get('summary_scope')!='newsletter_only':
        scope=('abstract' if selected.get('content_scope')=='abstract' else
               'video_description' if selected.get('content_scope')=='video_description' else
               'full_text' if selected['status']=='full_text' else 'excerpt')
        text=(ROOT/selected['text_path']).read_text()
    elif captures and all(c['status']=='title_only' for c in captures):scope='title_only';text=item['title']
    else:scope='newsletter_only';text=message['body_text']
    # Events summarize the actual invitation; organizer metadata is added with
    # separate capture provenance so a later replay cannot replace its schedule.
    if item['kind']=='event':scope='newsletter_only';text=message['body_text']
    identifier=item['id'];evidence='E'+sha256((message['id']+identifier+text).encode())[:16]
    packet={'item_id':identifier,'title':item['title'],'kind':'event' if item['kind']=='event' else 'article',
        'category_hint':item.get('category'),
        'newsletter':source['name'],'email_date':message['sent_at'],'reading_scope':scope,
        'documents':[{'evidence_id':evidence,'scope':scope,'text':sanitizer(text),'part':1}]}
    return packet


def summarize(client,packet,directory):
    instruction=SYSTEM+'''\nContract clarification: every non-event readable item is record_type article. A thin excerpt with no substantive findings/practical points may have category null if its limitation is explicit. If you return ANY finding or practical point, choose one supported category; category null is incompatible with findings. Use the editorial category_hint when applicable. Never use access_only for a paper abstract or a video description. Reserve access_only for exact title_only records. Do not put citation tokens inside prose; evidence_ids are separate fields.'''
    # The base schema reuses small Python dicts (STRING/CLAIM). A deepcopy
    # preserves those aliases; JSON round-tripping gives independent fields.
    schema=json.loads(json.dumps(SCHEMA))
    props=schema['properties'];props['item_id']['enum']=[packet['item_id']];props['reading_scope']['enum']=[packet['reading_scope']]
    record_type='event' if packet['kind']=='event' else 'access_only' if packet['reading_scope']=='title_only' else 'article'
    props['record_type']['enum']=[record_type]
    ids=[d['evidence_id'] for d in packet['documents']]
    for field in ['findings','practical_value','limitations']:
        props[field]['items']['properties']['evidence_ids']['items']['enum']=ids
        props[field]['items']['properties']['evidence_ids']['minItems']=1
    if record_type=='event':
        props['category']['enum']=[None]
        props['event']['anyOf'][0]['properties']['schedule_status']['enum']=['email_only','unknown']
        props['event']['anyOf']=[props['event']['anyOf'][0]]
    else:props['event']={'type':'null'}
    if record_type=='access_only':
        props['category']['enum']=[None];props['takeaway']['enum']=[packet['title']];props['sponsorship']['enum']=['unknown']
        for field in ['findings','practical_value','limitations']:props[field]['maxItems']=0
    elif record_type=='article' and (packet['reading_scope']!='excerpt' or packet.get('category_hint')):
        props['category']['enum']=['news','analysis','how_to','tools']
    if sum(len(d['text']) for d in packet['documents'])<=65000:
        return client.call(instruction,packet,schema,directory,lambda r:validate_result(packet,r),1536)
    parts=[]
    for document in packet['documents']:
        for n,text in enumerate(chunks(document['text'],60000),1):
            piece={**packet,'stage':'source_part','documents':[{**document,'text':text,'part':n}]}
            parts.append(client.call(instruction,piece,schema,directory/'parts',lambda r,p=piece:validate_result(p,r),1536))
    combined={k:v for k,v in packet.items() if k!='documents'}
    combined.update(stage='combine_source_notes',source_notes=parts,
        available_evidence_ids=[d['evidence_id'] for d in packet['documents']])
    return client.call(instruction,combined,schema,directory/'combine',lambda r:validate_result(packet,r),2048)


def to_library(message_record,message,source,item,captures,packet,note,generation):
    now=utcnow();identifier=item['id'];scope=packet['reading_scope']
    evidence=[{'record_id':message['id'],'locator':a,'excerpt':None} for a in item['anchor_ids']]
    if not evidence:evidence=[{'record_id':message['id'],'locator':'embedded item '+identifier,'excerpt':None}]
    sponsor={'status':note['sponsorship'],'sponsor_name':None,'evidence':evidence if note['sponsorship']=='declared' else []}
    base={'id':identifier,'created_at':now,'updated_at':now,'title':note['title']}
    links={l['anchor_id']:l for l in message['links']}
    selected=next((c for c in captures if c.get('text_path') and c['status'] in {'full_text','excerpt_only'}),None)
    primary=selected or next(iter(captures),{})
    preferred=(primary.get('canonical_url') or primary.get('resolved_url') or primary.get('direct_url')) or None
    original_urls=list(dict.fromkeys(links[a]['url'] for a in item['anchor_ids']))
    if not preferred and original_urls:preferred=direct_destination(original_urls[0])[0]
    if item['kind']=='event':
        event=note['event'];recording=event['recording_availability'].lower()
        availability='promised_to_registrants' if ('register' in recording or 'registrant' in recording) and ('record' in recording) else 'public' if event['attendance_mode']=='on_demand' else 'unknown'
        event_record={**base,'organizer':None,'event_kind':'webinar','attendance_mode':event['attendance_mode'],
            'source_message_ids':[message['id']],'tags':[],'description':note['takeaway'],
            'registration_url':preferred or None,'recording_url':(preferred or None) if event['attendance_mode']=='on_demand' else None,
            'recording_availability':availability,'original_schedule_text':event['original_schedule'],
            'source_timezone':event['source_timezone'],'starts_at':event['starts_at'],'ends_at':event['ends_at'],
            'schedule_status':'email_only' if event['schedule_status']=='email_only' else 'unknown','sponsorship':sponsor,
            'evidence':evidence,'intent':'candidate','registration_status':'unknown','calendar_export_path':None}
        return 'events',enrich_event(event_record,captures)
    retrieval=map_retrieval(scope,captures,message_record,'embedded' if item['kind']=='embedded' and item['embedded_complete'] else 'article',now)
    if scope in {'full_text','excerpt','abstract','video_description'}:
        evidence=[{'record_id':identifier,'locator':'Source '+retrieval['snapshot_path']+'; sha256='+retrieval['snapshot_sha256'],'excerpt':None}]
    summary=None if scope=='title_only' else {'scope':'excerpt' if scope in {'abstract','video_description'} else scope,
        'takeaway':note['takeaway'],'findings':[c['text'] for c in note['findings']],
        'practical_takeaways':[c['text'] for c in note['practical_value']],'limitations':[c['text'] for c in note['limitations']],
        'evidence':evidence,'generation':generation}
    content_kind=primary.get('content_kind','prompt' if item['kind']=='embedded' else 'article')
    if scope=='abstract':content_kind='paper'
    if scope=='video_description':content_kind='video'
    if content_kind not in {'article','tutorial','repository','paper','video','prompt','dataset','course','tool','unknown'}:content_kind='tool'
    return 'articles',{**base,'title_status':'confirmed' if selected and note['title']==selected.get('title') else 'provisional',
        'authors':selected.get('authors',[]) if selected else [],'publisher_name':urlsplit(preferred).hostname if preferred else None,
        'discovery':[{'record_id':message['id'],'source_id':source['id'],'locator':a} for a in (item['anchor_ids'] or ['embedded item '+identifier])],
        'published_at':None,'source_updated_at':None,'publication_date_text':primary.get('published_at_text'),
        'content_kind':content_kind,'category':note['category'],'tags':[],
        'urls':{'original':original_urls,'direct':primary.get('direct_url') or preferred,'resolved':primary.get('resolved_url'),
            'canonical':primary.get('canonical_url') or (preferred if primary.get('resolved_url') else None),
            'resolution_method':'redirect' if primary.get('redirects') else 'decoded' if primary.get('direct_url') and primary.get('original_url')!=primary.get('direct_url') else 'original' if preferred else 'unresolved',
            'resolved_at':primary.get('retrieved_at')},
        'retrieval':retrieval,'sponsorship':sponsor,'relevance':{'level':'unknown','reason':'Retained in the complete library; briefing selection is separate.'},
        'summary':summary,'reading_state':'completed' if retrieval['status'] in {'full_text','embedded_text'} and summary and note['category'] else 'partial',
        'queue_state':'inbox','deep_dive':{'status':'not_requested','output_paths':[],'summary':None}}


def generation(client,packet,prompt_version=VERSION):
    return {'engine':'cloud','provider':'openai_api','model':client.config['model'],'prompt_version':prompt_version,
        'policy_version':'1.0.0','input_sha256':[sha256(json.dumps(packet,sort_keys=True).encode())],'created_at':utcnow()}


def pending_article(message_record,message,source,item,captures,packet):
    """Retain a discovered resource even if its model task later fails."""
    stub={'title':item['title'],'category':item['category'],'sponsorship':'unknown','takeaway':item['title'],
          'findings':[],'practical_value':[],'limitations':[]}
    _,record=to_library(message_record,message,source,item,captures,{**packet,'reading_scope':'title_only'},stub,None)
    record['retrieval']=map_retrieval(packet['reading_scope'],captures,message_record,
        'embedded' if item['kind']=='embedded' and item['embedded_complete'] else 'article',utcnow())
    record['reading_state']='pending';record['summary']=None
    return record
