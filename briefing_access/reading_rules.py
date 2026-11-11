"""Global reading policy, independent of newsletter/sender identity."""

from functools import lru_cache
from urllib.parse import urlsplit

from .storage import ROOT,read_json


@lru_cache(maxsize=1)
def rules():
    return read_json(ROOT/'config/reading-rules.json')


def domain_matches(url,domains):
    host=(urlsplit(url).hostname or '').lower().rstrip('.')
    return any(host==domain or host.endswith('.'+domain) for domain in domains)


def paywall_reason(url,result=None):
    if domain_matches(url,rules()['paywalls']['known_domains']):
        return 'Known paywall publisher; use the newsletter coverage.'
    if result:
        existing=result.get('reading_policy',{})
        if existing.get('summary_scope')=='newsletter_only' and existing.get('retry_policy')=='do_not_retry':
            return existing['reason']
        for name in ('direct_url','resolved_url','canonical_url'):
            if result.get(name) and domain_matches(result[name],rules()['paywalls']['known_domains']):
                return 'Known paywall publisher; use the newsletter coverage.'
        if result.get('status')=='login_required' or 'reading_gate' in result.get('flags',[]):
            return 'A reading gate was observed; use the newsletter coverage.'
    return None


def annotate_access(result,reason=None):
    reason=reason or paywall_reason(result['original_url'],result)
    if not reason:return result
    return {**result,'reading_policy':{'summary_scope':'newsletter_only','retry_policy':'do_not_retry','reason':reason}}
