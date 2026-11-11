"""Fresh, unauthenticated, bounded rendering for demonstrated public-page cases."""
import time
from urllib.parse import urlsplit

from .urls import validate_url,UnsafeURL
from .reading_rules import paywall_reason


class RenderFailure(ValueError):
    def __init__(self,cause):
        self.cause=cause
        super().__init__(cause)


def allowed_target(url):
    try:
        validate_url(url,resolve_dns=False)
        p=urlsplit(url);host=(p.hostname or '').lower()
        return (host in {'nature.com','www.nature.com'} and p.path.startswith('/articles/')) or (host in {'tk.xyz','www.tk.xyz'} and p.path in {'','/'})
    except ValueError:
        return False


def render_target(record):
    if record['status']!='fetch_failed' or record.get('rendered_attempted'):
        return None
    flags=set(record.get('flags',[]))
    if flags & {'unsafe_url','capture_limit','shared_document','human_verification'}:
        return None
    if not (flags & {'javascript_shell','redirect_loop','site_security_block','empty_extraction'} or 'redirect loop' in record.get('reason','').lower()):
        return None
    candidates=[record.get(k) for k in ('canonical_url','resolved_url','direct_url','original_url')]
    candidates += [h.get(k) for h in record.get('redirects',[]) for k in ('from','to')]
    return next((u for u in candidates if u and allowed_target(u) and not paywall_reason(u)),None)


def render_public(url,*,timeout=25,max_bytes=4*1024*1024):
    if not allowed_target(url):
        raise RenderFailure('browser_target_excluded')
    from playwright.sync_api import sync_playwright,TimeoutError as BrowserTimeout
    started=time.monotonic();budget={'requests':0,'bytes':0,'navigations':0,'fatal':None,'limit':None}
    origin=urlsplit(url);redirects=[]
    def remaining():
        value=timeout-(time.monotonic()-started)
        if value<=0:raise RenderFailure('browser_timeout')
        return max(1,int(value*1000))
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome',headless=True,timeout=remaining(),
                args=['--disable-background-networking','--force-webrtc-ip-handling-policy=disable_non_proxied_udp'])
            try:
                context=browser.new_context(service_workers='block',accept_downloads=False)
                page=context.new_page()
                def route_request(route):
                    request=route.request
                    main=request.is_navigation_request() and request.frame==page.main_frame
                    try:
                        if request.method not in {'GET','HEAD'} or request.resource_type in {'image','media','font'} or urlsplit(request.url).path.lower().endswith('.pdf') or paywall_reason(request.url):
                            route.abort();return
                        if budget['requests']>=512:
                            budget['limit']='request_count'
                            if main:raise RenderFailure('capture_limit')
                            route.abort();return
                        budget['requests']+=1
                        validate_url(request.url)
                        if budget['bytes']>=4*max_bytes:
                            budget['limit']='aggregate_body'
                            if main:raise RenderFailure('capture_limit')
                            route.abort();return
                        if main:
                            budget['navigations']+=1
                            target=urlsplit(request.url)
                            hosts={'nature.com','www.nature.com'} if origin.hostname in {'nature.com','www.nature.com'} else {'tk.xyz','www.tk.xyz'}
                            same_page=(target.hostname in hosts and (target.path or '/')==(origin.path or '/'))
                            identity=origin.hostname in {'nature.com','www.nature.com'} and target.hostname=='idp.nature.com'
                            if not (same_page or identity):raise RenderFailure('unsafe_url')
                            if budget['navigations']>9:raise RenderFailure('redirect_loop')
                        response=route.fetch(max_redirects=0,max_retries=0,timeout=remaining())
                        try:
                            headers=response.headers
                            resource_limit=min(max_bytes if main else 4*max_bytes,4*max_bytes-budget['bytes'])
                            if int(headers.get('content-length','0'))>resource_limit:
                                budget['limit']='resource_header';raise RenderFailure('capture_limit')
                            if 'attachment' in headers.get('content-disposition','').lower() or 'application/pdf' in headers.get('content-type','').lower():
                                raise RenderFailure('unsupported_format')
                            raw=response.body();budget['bytes']+=len(raw)
                            if len(raw)>resource_limit or budget['bytes']>4*max_bytes:
                                budget['limit']='resource_body' if len(raw)>resource_limit else 'aggregate_body';raise RenderFailure('capture_limit')
                            if main and 300<=response.status<400 and headers.get('location'):
                                from urllib.parse import urljoin
                                redirects.append({'from':request.url,'to':urljoin(request.url,headers['location']),'status':response.status})
                            route.fulfill(response=response,body=raw,headers={k:v for k,v in headers.items() if k not in {'content-encoding','content-length','transfer-encoding'}})
                        finally:response.dispose()
                    except Exception as exc:
                        if main:budget['fatal']=getattr(exc,'cause','unsafe_url' if isinstance(exc,UnsafeURL) else 'browser_timeout' if isinstance(exc,BrowserTimeout) else 'browser_boundary')
                        route.abort()
                context.route('**/*',route_request)
                if hasattr(context,'route_web_socket'):
                    context.route_web_socket('**/*',lambda socket:socket.close())
                page.on('dialog',lambda dialog:dialog.dismiss())
                page.on('popup',lambda popup:popup.close())
                try:response=page.goto(url,wait_until='domcontentloaded',timeout=remaining())
                except Exception:
                    if budget['fatal']:raise RenderFailure(budget['fatal'])
                    raise
                page.wait_for_timeout(min(4000,remaining()))
                if budget['fatal']:raise RenderFailure(budget['fatal'])
                validate_url(page.url)
                final=urlsplit(page.url)
                if not allowed_target(page.url) or (final.path or '/')!=(origin.path or '/') or paywall_reason(page.url):
                    raise RenderFailure('browser_target_excluded')
                raw=page.content().encode()
                if len(raw)>max_bytes:
                    budget['limit']='rendered_html';raise RenderFailure('capture_limit')
                return {'raw':raw,'url':page.url,'status':response.status if response else 200,
                        'redirects':redirects,'requests':budget['requests'],'downloaded_bytes':budget['bytes'],
                        'metrics':{k:v for k,v in budget.items() if k!='fatal'}}
            finally:browser.close()
    except BrowserTimeout as exc:
        raise RenderFailure('browser_timeout') from exc
    except RenderFailure as exc:
        exc.metrics={k:v for k,v in budget.items() if k!='fatal'}
        raise
