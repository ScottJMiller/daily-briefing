"""Spoken presentation and the small, explicit Chirp pause-markup vocabulary."""
import re

from briefing_access.storage import sha256

PAUSE=re.compile(r'\[pause(?: short| long)?\]')


def validate_pauses(text):
    for match in re.finditer(r'\[pause\b',text,re.I):
        end=text.find(']',match.start())
        if end<0 or not PAUSE.fullmatch(text[match.start():end+1]):
            raise ValueError('Use only [pause], [pause short] or [pause long] in narration.')


def has_pauses(text):
    return bool(PAUSE.search(text))


def display_text(text):
    """Keep paragraphs, but omit nonspoken instructions from reading/timing text."""
    return re.sub(r'[^\S\n]+',' ',PAUSE.sub(' ',text)).strip()


TRANSITIONS={
    'news':('Now, the news','Some news','Turning to the news'),
    'analysis':('Some analysis','Now, some analysis','Turning to analysis'),
    'how_to':('Now, some how-tos','Some practical guidance','Turning to how-tos'),
    'tools':('Now, tools and resources','Some tools worth a look','Turning to tools'),
    'events':("Today's event announcements",'Now, the event watch','An event to consider'),
}
LABELS={'news':'the news','analysis':'some analysis','how_to':'some how-tos',
        'tools':'tools and resources','events':"today's event announcements"}


def section_intro(category,heading,title,position,previous=None):
    # Stable variation across sections/editions, without another model call.
    options=TRANSITIONS[category]
    if position==0:transition='First [pause short] '+LABELS[category]
    elif category=='news' and previous=='news':transition='More news'
    else:transition=options[int(sha256((title+heading+str(position)).encode())[:8],16)%len(options)]
    heading=re.sub(r'\s*[|│¦]\s*',': ',heading).strip(' .:!?')
    heading=re.sub(r'^(?:news(?: & developments)?|analysis(?: & research)?|how[- ]tos?(?: & engineering(?: practice)?)?|tools(?: & resources)?|events)\s*:\s*','',heading,flags=re.I)
    if heading.casefold() in {'what changed',"what's useful",LABELS[category],category,'events','news','analysis','tools','how-to'}:
        heading=''
    return transition+' [pause long] '+(heading+' [pause] ' if heading else '')


def spoken_paragraph(text):
    # A prose colon introduces an explanation/list; an explicit brief pause is
    # clearer in speech. Markdown keeps the original punctuation and quotations.
    return re.sub(r':\s+',' [pause short] ',text)
