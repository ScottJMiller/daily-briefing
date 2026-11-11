"""Sanitize string values before JSON encoding; keep URL mappings private."""
import re
from briefing_eval.baseline import Sanitizer
from briefing_access.storage import sha256


def sanitize_payload(payload):
    sanitizer=Sanitizer()
    def clean(value):
        if isinstance(value,dict):return {k:clean(v) for k,v in value.items()}
        if isinstance(value,list):return [clean(v) for v in value]
        if not isinstance(value,str):return value
        # Source code and JSON examples sometimes spell schemes with escaped slashes.
        value=value.replace('\\/','/')
        # Code examples use angle-bracket placeholders in hosts, credentials and
        # paths. Consume the whole example, including those placeholders, before
        # the ordinary URL regex (which intentionally stops at HTML brackets).
        def example(match):
            url=match[0];identifier='U'+sha256(url.encode())[:16]
            sanitizer.urls[identifier]=url
            return '['+identifier+']'
        value=re.sub(r'https?://(?=[^\s"\]\u201d]*<)(?:<[^<>\s]+>|[^\s<>"\]\u201d])+',example,value,flags=re.I)
        value=re.sub(r'https?://[^\s<>\]"\u201d]+',lambda m:sanitizer(m[0].split(':',1)[0].lower()+':'+m[0].split(':',1)[1]),value,flags=re.I)
        value=sanitizer(value)
        value=re.sub(r'(?i)utm_[a-z_]*','[tracking field]',value)
        value=re.sub(r'(?i)link\.mail\.beehiiv(?:\.com)?','[tracking host]',value)
        value=re.sub(r'sk-proj-[\w-]+|sk-[A-Za-z0-9]{20,}','[credential-like text redacted]',value)
        return value
    return clean(payload),sanitizer.urls
