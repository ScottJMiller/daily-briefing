"""Volume-aware listening budgets and lossless, citation-preserving part boundaries."""
from itertools import combinations


def word_count(result):
    return sum(len(p['text'].split()) for s in result['sections'] for p in s['paragraphs'])


def length_policy(payload, config):
    articles=payload['articles'];events=payload['events']
    emails={d['record_id'] for a in articles for d in a.get('discovered_in',[]) if 'record_id' in d}
    emails.update(i for e in events for i in e.get('source_message_ids',[]))
    # Headline-only/failed items have already been excluded from the payload.
    volume=75*len(articles)+125*len(emails)+100*len(events)
    evidence=sum(len(a['summary']['takeaway'].split())+
                 sum(len(t.split()) for k in ('findings','practical_takeaways') for t in a['summary'][k]) for a in articles)
    evidence+=sum(len(e['description'].split()) for e in events)
    ceiling=config['briefing_word_target'][1]
    upper=min(ceiling,max(250,volume),max(250,evidence+200))
    tolerance=config.get('briefing_overage_percent',10)
    if not 5<=tolerance<=10:raise ValueError('Briefing overage tolerance must be between 5 and 10 percent.')
    accepted=upper*(100+tolerance)//100
    # Two parts may each use the allowance, but the total must be below 2.2x.
    total=min(2*accepted,(22*upper-1)//10)
    target=min(2*upper,max(upper,min(volume,evidence+200)))
    return {'article_count':len(articles),'email_count':len(emails),'event_count':len(events),
            'per_part_target_words':upper,'per_part_maximum_words':accepted,
            'total_maximum_words':total,'preferred_parts':2 if target>accepted else 1,
            'total_target_words':target,'overage_percent':tolerance}


def _part(result, sections):
    labels={'news':'News','analysis':'Analysis','how_to':'How-to','tools':'Tools','events':'Events'}
    categories=list(dict.fromkeys(s['category'] for s in sections))
    return {'title':result['title'],'label':' & '.join(labels[c] for c in categories),'sections':sections}


def split_briefing(result, policy):
    """Prefer whole categories, then sections, then paragraph boundaries. Never cut prose."""
    length=word_count(result);limit=policy['per_part_maximum_words']
    if length<=limit:return [_part(result,result['sections'])]
    if length>policy['total_maximum_words']:
        raise ValueError(f'Briefing needs shortening: {length} words exceeds the two-part limit of {policy["total_maximum_words"]}.')
    sections=[s for s in result['sections'] if s['paragraphs']]
    categories=list(dict.fromkeys(s['category'] for s in sections))
    candidates=[]
    for count in range(1,len(categories)):
        for subset in combinations(categories,count):
            if categories[0] not in subset:continue  # Ignore mirrored partitions.
            left=[s for s in sections if s['category'] in subset]
            right=[s for s in sections if s['category'] not in subset]
            a=word_count({'sections':left});b=length-a
            if 0<a<=limit and 0<b<=limit:
                # A standalone news briefing is the first choice when it fits.
                news_alone=(set(subset)=={'news'} or set(categories)-set(subset)=={'news'})
                candidates.append(((not news_alone,abs(a-b)),left,right))
    if candidates:
        _,left,right=min(candidates,key=lambda c:c[0])
        if any(s['category']=='news' for s in right):left,right=right,left
    else:
        # Keep full sections if possible. A dominant category may need two parts.
        boundaries=[];position=0
        flat=[(s,p) for s in sections for p in s['paragraphs']]
        for i,(section,paragraph) in enumerate(flat[:-1],1):
            position+=len(paragraph['text'].split())
            if position<=limit and length-position<=limit:
                end_section=section is not flat[i][0]
                boundaries.append(((not end_section,abs(2*position-length)),i))
        if not boundaries:raise ValueError('Briefing needs shortening: no safe two-part paragraph boundary fits the listening limits.')
        _,cut=min(boundaries)
        def rebuild(rows):
            output=[];previous=None
            for section,paragraph in rows:
                if section is not previous:
                    output.append({**section,'paragraphs':[]});previous=section
                output[-1]['paragraphs'].append(paragraph)
            return output
        left,right=rebuild(flat[:cut]),rebuild(flat[cut:])
    return [_part(result,left),_part(result,right)]
