"""Cause-specific access outcomes, independent of HTTP success and sender."""
VERSION='retrieval-repair-1'


def diagnose(record):
    status=record['status'];flags=set(record.get('flags',[]));code=record.get('http_status') or 0
    reason=record.get('reason','').lower()
    if record.get('reading_policy',{}).get('summary_scope')=='newsletter_only':
        cause,retry,action='paywall_policy',False,'Use the newsletter coverage.'
    elif status in {'full_text','excerpt_only','title_only'}:
        cause,retry,action=status,False,'Use the captured scope; retain the saved source.'
    elif not record.get('original_url'):
        cause,retry,action='no_link',False,'Use the embedded newsletter text; no URL was requested.'
    elif 'shared_document' in flags:
        cause,retry,action='shared_document',False,'Supply a local PDF/text file with briefing import-source.'
    elif 'human_verification' in flags or 'site_security_block' in flags:
        cause,retry,action='human_verification',False,'Use newsletter coverage or manually supplied text; do not repeat the challenge.'
    elif 'unsafe_url' in flags:
        cause,retry,action='unsafe_url',False,'Keep the read boundary; inspect or supply a safe source manually.'
    elif 'capture_limit' in flags:
        cause,retry,action='capture_limit',False,'Supply a bounded local excerpt or review the capture limit.'
    elif 'unsupported_format' in flags:
        cause,retry,action='unsupported_format',False,'Supply a local PDF/text file with briefing import-source.'
    elif status=='login_required':
        cause,retry,action='login_required',False,'Use newsletter coverage or manually supplied authorized text.'
    elif code==429:
        cause,retry,action='rate_limited',True,'Retry after the configured cooldown.'
    elif code>=500 or 'http_transport_failure' in flags or 'browser_timeout' in flags:
        cause,retry,action='transient_network',True,'Retry within the bounded cycle and cooldown limits.'
    elif 'redirect_loop' in flags or 'redirect loop' in reason or 'redirect limit' in reason:
        cause,retry,action='redirect_loop',False,'Use the allowlisted public browser fallback or supplied text.'
    elif 'javascript_shell' in flags:
        cause,retry,action='javascript_required',False,'Use the allowlisted public browser fallback or supplied text.'
    elif code in {404,410}:
        cause,retry,action='not_found',False,'Keep newsletter coverage and the saved link.'
    elif code>=400:
        cause,retry,action='http_client_error',False,'Keep newsletter coverage; inspect access manually.'
    else:
        cause,retry,action='no_readable_content',False,'Keep newsletter coverage or supply source text manually.'
    return {'version':VERSION,'cause':cause,'retryable':retry,'next_action':action}


def annotate(record):
    return {**record,'access_outcome':diagnose(record)}


def pipeline_failure(error):
    text=str(error).lower()
    if 'outcome unknown' in text or 'unknown charge' in text or 'reservation retained' in text:
        cause,action='unknown_model_outcome','Inspect the held model reservation before retrying.'
    elif 'unmapped private' in text or 'validation' in text or 'bounded attempts' in text or isinstance(error,ValueError):
        cause,action='pipeline_validation','Fix the policy/schema/input issue, then explicitly retry the model task.'
    else:
        cause,action='pipeline_error','Inspect the local task error before retrying.'
    return {'cause':cause,'retryable':False,'next_action':action,'version':VERSION}
