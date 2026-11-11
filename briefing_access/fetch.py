"""Bounded GET-only retrieval, explicit redirects, immutable content snapshots."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import time
from urllib.parse import urlsplit
import uuid
import re
import socket
from xml.etree.ElementTree import ParseError

import requests
from curl_cffi import requests as curl_requests
from defusedxml.common import DefusedXmlException
from bs4 import BeautifulSoup

from .content import extract_content
from .reading_rules import annotate_access, paywall_reason
from .medium import author_feed, feed_capture, is_feed, select_article, title_from_url
from .storage import PRIVATE, ROOT, private_dir, read_json, relative, sha256, utcnow, write_json, write_private
from .urls import UnsafeURL, clean_url, direct_destination, medium_url, redirect_target, tracking_url, validate_url
from .outcomes import annotate as annotate_outcome
from .rendered import render_target,render_public,RenderFailure


def html_redirect(raw, current):
    """Follow explicit redirect interstitials, never execute their scripts."""
    soup = BeautifulSoup(raw, "html.parser")
    refresh = soup.find("meta", attrs={"http-equiv": lambda v: v and v.lower() == "refresh"})
    if refresh:
        import re
        match = re.search(r"(?:^|;)\s*url\s*=\s*['\"]?([^'\"]+)", refresh.get("content", ""), re.I)
        if match:
            return redirect_target(current, match.group(1).strip())
    visible = soup.get_text(" ", strip=True).lower()
    anchors = soup.find_all("a", href=True)
    if len(visible.split()) < 80 and ("you're being redirected" in visible or "you are being redirected" in visible) and len(anchors) == 1:
        if anchors[0].get_text(" ", strip=True).lower() == "click here":
            return redirect_target(current, anchors[0]["href"])
    return None


class Reader:
    def __init__(self, directory=None, *, timeout=12, max_bytes=4*1024*1024, force=False):
        self.directory = private_dir(directory or PRIVATE / "phase2/access")
        self.timeout, self.max_bytes, self.force = timeout, max_bytes, force
        self._locks = {}
        self._mutex = threading.Lock()
        self._host_slots = {}
        self._feed_results = {}
        self.medium_status = read_json(PRIVATE / "phase2/medium-access.json") if (PRIVATE / "phase2/medium-access.json").exists() else {}

    def cache_path(self, url, method="http"):
        key = sha256((method + "\n" + clean_url(url)).encode())
        return self.directory / (key + ".json")

    def _save(self, path, result, raw=None, text=None):
        # Content-addressed snapshots preserve the evidence of earlier attempts.
        result=annotate_outcome(annotate_access(result))
        if raw is not None:
            content_hash = sha256(raw)
            html_path = self.directory / "snapshots" / (content_hash + (".xml.txt" if "medium_rss_feed" in result["flags"] else ".html.txt"))
            write_private(html_path, raw)
            result.update(html_path=relative(html_path), html_sha256=content_hash)
        if text:
            content_hash = sha256(text.encode())
            text_path = self.directory / "snapshots" / (content_hash + ".txt")
            write_private(text_path, text)
            result.update(text_path=relative(text_path), text_sha256=content_hash)
        write_json(path, result)
        return result

    @staticmethod
    def _base(original, direct, resolution_method, method="http"):
        return {"schema_version": "1.0.0", "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "daily-briefing:access:" + method + ":" + clean_url(original))), "original_url": original, "direct_url": direct, "resolution_method": resolution_method, "destination_evidence": None, "resolved_url": None, "canonical_url": None, "redirects": [], "method": method, "attempted_at": None, "retrieved_at": None, "status": "pending", "reason": "Not attempted.", "http_status": None, "title": None, "authors": [], "published_at_text": None, "word_count": 0, "flags": [], "html_path": None, "html_sha256": None, "text_path": None, "text_sha256": None, "preview": "", "visible_page_excerpt": "", "review_state": "needs_human_review"}

    @staticmethod
    def _fallback_eligible(result):
        return result["status"] == "fetch_failed" and (
            result["http_status"] in {403, 429}
            or (result["http_status"] or 0) >= 500
            or "site_security_block" in result["flags"]
            or "http_transport_failure" in result["flags"]
            or "empty_extraction" in result["flags"]
        ) and not set(result['flags']) & {'read_boundary_failure','human_verification','shared_document'}

    def _archive(self,result):
        raw=__import__('json').dumps(result,ensure_ascii=False,indent=2).encode()+b'\n'
        digest=sha256(raw);path=self.directory/'attempts'/(digest+'.json')
        write_private(path,raw)
        return {'record_path':relative(path),'record_sha256':digest}

    def recover_cached(self,result):
        """Upgrade old capture diagnostics and try newly supported fallbacks once."""
        if result.get('method')!='http' or is_feed(result.get('direct_url','')):
            return annotate_outcome(annotate_access(result))
        result=self.reextract(result)
        return self._recover(result,self.cache_path(result['original_url']))

    def _recover(self,result,path):
        reason=paywall_reason(result['direct_url'],result)
        if reason:return self._save(path,annotate_access(result,reason))
        observed_target=render_target(result)
        if self._fallback_eligible(result) and result.get('transport','requests')=='requests':
            prior=self._archive(result)
            result=self._http_attempt(result['original_url'],result['direct_url'],result['resolution_method'],result.get('destination_evidence'),path,'curl_cffi_chrome')
            result['fallback_from']=prior
        target=render_target(result)
        if not target and observed_target and result['status']=='fetch_failed' and not set(result['flags']) & {'unsafe_url','capture_limit','shared_document'}:
            target=observed_target
        if target:
            prior=self._archive(result)
            result={**result,'rendered_attempted':True,'rendered_from':prior}
            try:
                page=render_public(target,timeout=min(30,self.timeout*2+5),max_bytes=self.max_bytes)
                extracted=extract_content(page['raw'],page['url'],status_code=page['status']);text=extracted.pop('text')
                result.update(extracted,resolved_url=page['url'],http_status=page['status'],retrieved_at=utcnow(),
                              transport='chromium_public',preview=text[:1600],html_path=None,html_sha256=None,text_path=None,text_sha256=None,extraction_version='retrieval-formats-3')
                result['flags']=list(dict.fromkeys(result['flags']+['public_browser_rendered']))
                if page.get('metrics'):
                    result['rendered_metrics']=page['metrics']
                    if page['metrics'].get('limit'):result['flags'].append('optional_browser_resources_limited')
                result['redirects']+=page['redirects']
                return self._save(path,result,raw=page['raw'],text=text)
            except Exception as exc:
                cause=exc.cause if isinstance(exc,RenderFailure) else 'browser_unavailable'
                if getattr(exc,'metrics',None):result['rendered_metrics']=exc.metrics
                result['flags']=list(dict.fromkeys(result['flags']+[cause]))
                result['reason']+=' Public browser fallback did not produce a readable source ('+cause+').'
        return self._save(path,result)

    def cached_result(self, original):
        """Prefer current Medium RSS policy over old HTTP/browser captures."""
        methods = ("medium_rss", "http") if medium_url(original) and not is_feed(original) else ("http",)
        for method in methods:
            path = self.cache_path(original,method)
            if path.exists():
                return read_json(path)
        return None

    def retry_curl(self, original):
        """Explicit reviewer-requested retry, including HTTP-200 extraction failures."""
        old = self.cached_result(original)
        direct, how = direct_destination(original)
        evidence = old.get("destination_evidence") if old else None
        if old:
            direct,how = old["direct_url"],old["resolution_method"]
        path = self.cache_path(original)
        reason=paywall_reason(direct,old)
        if reason:
            return annotate_access(old,reason) if old else self._skip_paywall(original,direct,how,path,reason)
        prior = None
        if old:
            raw = __import__('json').dumps(old,ensure_ascii=False,indent=2).encode()+b'\n'
            digest = sha256(raw)
            prior_path = self.directory / "attempts" / (digest+".json")
            write_private(prior_path,raw)
            prior = {"record_path":relative(prior_path),"record_sha256":digest}
        result = self._http_attempt(original,direct,how,evidence,path,"curl_cffi_chrome")
        if prior: result["retry_from"]=prior
        return self._save(path,result)

    def _skip_paywall(self,original,direct,how,path,reason,title=None):
        result=self._base(original,direct,how)
        result.update(status='unavailable',title=title,reason='Skipped by reading policy; no publisher request was made. '+reason,flags=['paywall_policy_skipped'])
        return self._save(path,annotate_access(result,reason))

    def reextract(self, result):
        """Re-read saved HTML using current extraction rules, without network access."""
        if result["method"] != "http" or is_feed(result['direct_url']) or not result["html_path"] or result.get("extraction_version") == "retrieval-formats-3":
            return result
        raw = (ROOT/result["html_path"]).read_bytes()
        extracted = extract_content(raw,result["resolved_url"] or result["direct_url"],status_code=result["http_status"] or 200)
        text = extracted.pop("text")
        result = {**result,**extracted,"preview":text[:1600],"extraction_version":"retrieval-formats-3","text_path":None,"text_sha256":None}
        result.pop('human_review',None)
        return self._save(self.cache_path(result["original_url"]),result,text=text)

    def fetch(self, original, alternative=None, *, title=None):
        direct, how = direct_destination(alternative["url"] if alternative else original)
        if alternative:
            how = alternative["basis"]
        if medium_url(direct) and not is_feed(direct):
            return self._medium_article(original, direct, title)
        path = self.cache_path(original)
        with self._mutex:
            lock = self._locks.setdefault(str(path), threading.Lock())
        with lock:
            previous=read_json(path) if path.exists() else None
            reason=paywall_reason(direct,previous)
            if reason:
                return annotate_access(previous,reason) if previous else self._skip_paywall(original,direct,how,path,reason,title)
            if is_feed(direct) and direct in self._feed_results:
                return self._feed_results[direct]
            if path.exists() and not self.force:
                result = read_json(path)
                if not alternative or result["direct_url"] == direct:
                    result.setdefault("destination_evidence", None)
                    return self.recover_cached(result)
            result = self._http_attempt(original, direct, how, alternative, path, "requests")
            result=self._recover(result,path)
            if is_feed(direct):
                self._feed_results[direct] = result
            return annotate_access(result)

    def _medium_article(self, original, direct, title):
        path = self.cache_path(original, "medium_rss")
        with self._mutex:
            lock = self._locks.setdefault(str(path), threading.Lock())
        with lock:
            if path.exists() and not self.force:
                cached = read_json(path)
                if cached.get("rss",{}).get("requested_title") == title:
                    return cached
            result = self._base(original,direct,"original","medium_rss")
            result.update(title=title or title_from_url(direct),status="title_only",word_count=0,flags=["medium_rss_title_only"])
            result["rss"] = {"feed_url":None,"feed_record_path":None,"feed_record_sha256":None,"requested_title":title,"match":"unsupported_url","content_field":"title_only","item_url":None}
            try:
                validate_url(direct,resolve_dns=False)
                feed_url = author_feed(direct)
                if not feed_url:
                    result["reason"] = "No author handle in this Medium article URL; returning only the source title."
                    return self._save(path,result,text=result["title"])
                feed = self.fetch(feed_url)
                # Preserve the exact feed access record across future feed refreshes.
                raw_record = self.cache_path(feed_url).read_bytes()
                digest = sha256(raw_record)
                record_path = self.directory / "feeds" / (digest + ".json")
                write_private(record_path,raw_record)
                result["rss"].update(feed_url=feed_url,feed_record_path=relative(record_path),feed_record_sha256=digest,match="feed_unavailable")
                result.update(attempted_at=feed["attempted_at"],retrieved_at=feed["retrieved_at"],http_status=feed["http_status"],resolved_url=feed["resolved_url"],redirects=feed["redirects"],transport=feed.get("transport","requests"))
                if "medium_rss_feed" not in feed["flags"] or not feed["html_path"] or (feed["http_status"] or 0) >= 400:
                    result["reason"] = "RSS feed unavailable; returning only the source title. " + feed["reason"]
                    return self._save(path,result,text=result["title"])
                selected = select_article((ROOT / feed["html_path"]).read_bytes(),direct,title)
                result["rss"].update({k:selected[k] for k in ("match","content_field","item_url")})
                result.update(title=selected["title"],authors=selected["authors"],published_at_text=selected["published_at_text"],canonical_url=selected["item_url"])
                scope = selected["content_field"]
                if scope == "content_encoded":
                    result.update(status="full_text",reason="Matched RSS item: content:encoded returned as full_text under the user RSS policy; publisher completeness is not independently verified.",flags=["medium_rss_encoded"])
                elif scope == "medium_feed_snippet":
                    result.update(status="excerpt_only",reason="Matched RSS item has no usable content:encoded; returned its p.medium-feed-snippet text.",flags=["medium_rss_snippet"])
                else:
                    result["reason"] = "Returning only the title: " + {"no_match":"no matching article title in the current author feed.","ambiguous":"multiple matching RSS items; no body selected."}.get(selected["match"],"matched item has neither usable content:encoded nor p.medium-feed-snippet.")
                text = selected["text"]
                result.update(word_count=len(re.findall(r"\b\w+\b",text)),preview=text[:1600] if text else result["title"])
                return self._save(path,result,raw=selected["html"].encode() if selected["html"] else None,text=text or result["title"])
            except Exception as exc:
                result["reason"] = "RSS lookup failed (" + type(exc).__name__ + "); returning only the source title."
                return self._save(path,result,text=result["title"])

    def _http_attempt(self, original, direct, how, alternative, path, transport):
        result = self._base(original, direct, how)
        result.update(destination_evidence=alternative, transport=transport, capture_limit_bytes=self.max_bytes)
        try:
            validate_url(direct, resolve_dns=False)
            result["attempted_at"] = utcnow()
            current = direct
            started = time.monotonic()
            session = curl_requests.Session(impersonate="chrome") if transport == "curl_cffi_chrome" else requests.Session()
            if transport == "requests":
                session.headers.update({"User-Agent": "DailyBriefing/0.1 (local source-link review)", "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8"})
            try:
                for _ in range(9):
                    rewrite=getattr(self,'rewrite_url',None)
                    if rewrite:
                        target=rewrite(current)
                        if target!=current:result['flags'].append('policy_url_rewrite');current=target
                    validate_url(current)
                    reason=paywall_reason(current)
                    if reason:
                        result.update(status='unavailable',reason='Stopped before the paywall publisher request. '+reason,flags=['paywall_policy_skipped'])
                        return self._save(path,annotate_access(result,reason))
                    host = urlsplit(current).hostname
                    with self._mutex:
                        slot = self._host_slots.setdefault(host, threading.Semaphore(2))
                    with slot:
                        if time.monotonic() - started > self.timeout * 2:
                            raise TimeoutError("Overall retrieval deadline reached.")
                        response = session.get(current, timeout=(self.timeout, self.timeout), allow_redirects=False, stream=True)
                        try:
                            if response.status_code in {301, 302, 303, 307, 308}:
                                if "Location" not in response.headers:
                                    raise ValueError("Redirect response lacks a destination.")
                                target = redirect_target(current, response.headers["Location"])
                                result["redirects"].append({"from": current, "to": target, "status": response.status_code})
                                result.update(resolved_url=current,http_status=response.status_code,retrieved_at=utcnow())
                                if target in {h["from"] for h in result["redirects"]}:
                                    raise ValueError("Redirect loop detected.")
                                current = target
                                continue
                            result.update(resolved_url=current, http_status=response.status_code, retrieved_at=utcnow())
                            content_type = response.headers.get("Content-Type", "").lower()
                            chunks, size = [], 0
                            chunks_iter = response.iter_content() if transport == "curl_cffi_chrome" else response.iter_content(65536)
                            for chunk in chunks_iter:
                                size += len(chunk)
                                if size > self.max_bytes or time.monotonic() - started > self.timeout * 2:
                                    raise ValueError("Response exceeded the bounded size/time budget.")
                                chunks.append(chunk)
                            raw = b"".join(chunks)
                            allowed_types = ("html", "text/plain", "application/xhtml", "xml", "application/rss") if is_feed(direct) else ("html", "text/plain", "application/xhtml")
                            if content_type and not any(t in content_type for t in allowed_types):
                                result.update(status="fetch_failed", reason="Unsupported content type for the current HTML/text reader: " + content_type)
                                result["flags"]+=['read_boundary_failure','unsupported_format']
                                return self._save(path, result)
                            if response.status_code == 200 and not is_feed(direct):
                                target = html_redirect(raw, current)
                                if target:
                                    if target == current or target in {h["from"] for h in result["redirects"]}:
                                        raise ValueError("HTML redirect loop detected.")
                                    result["redirects"].append({"from":current,"to":target,"status":200,"kind":"explicit_html_redirect"})
                                    current = target
                                    continue
                            if is_feed(direct) and response.status_code == 200:
                                try:
                                    extracted = feed_capture(raw)
                                except (ValueError, ParseError, DefusedXmlException) as exc:
                                    extracted = extract_content(raw,current,status_code=response.status_code)
                                    if "site_security_block" not in extracted["flags"]:
                                        raise ValueError("The response is not a readable RSS feed.") from exc
                            else:
                                extracted = extract_content(raw, current, status_code=response.status_code)
                            text = extracted.pop("text")
                            policy_flags=list(result['flags'])
                            result.update(extracted)
                            result['flags']=list(dict.fromkeys(policy_flags+result['flags']))
                            if tracking_url(current):
                                result["flags"].append("unresolved_tracking_wrapper")
                                result["reason"] += " The tracking wrapper did not establish an article destination."
                                if result["status"] in {"full_text", "excerpt_only"}:
                                    result["status"] = "fetch_failed"
                            result["preview"] = text[:1600]
                            result['extraction_version']='retrieval-formats-3'
                            return self._save(path, result, raw=raw, text=text)
                        finally:
                            response.close()
                raise ValueError("Redirect limit reached.")
            finally:
                session.close()
        except Exception as exc:
            # Do not print full exception URLs (they may contain private tracking IDs).
            network_failure = isinstance(exc, (requests.RequestException, curl_requests.RequestsError,socket.gaierror,ConnectionError,TimeoutError))
            if network_failure:
                result["flags"].append("http_transport_failure")
            elif isinstance(exc, (UnsafeURL, ValueError, TimeoutError)):
                result["flags"].append("read_boundary_failure")
                if isinstance(exc,UnsafeURL):result['flags'].append('unsafe_url')
                elif 'redirect loop' in str(exc).lower() or 'redirect limit' in str(exc).lower():result['flags'].append('redirect_loop')
                elif 'size/time' in str(exc).lower():result['flags'].append('capture_limit')
            result.update(status="fetch_failed" if result["attempted_at"] else "pending", reason=type(exc).__name__ + ": " + (str(exc) if isinstance(exc, (UnsafeURL, ValueError, TimeoutError)) and not network_failure else "Network or page extraction failed; this item remains incomplete and does not stop other source checks."))
            return self._save(path, result)

    def fetch_many(self, urls, workers=4, progress=None, alternatives=None, titles=None):
        unique = list(dict.fromkeys(urls))
        results = {}
        with ThreadPoolExecutor(max_workers=workers) as executor:
            jobs = {executor.submit(self.fetch, url, (alternatives or {}).get(url),title=(titles or {}).get(url)): url for url in unique}
            for job in as_completed(jobs):
                original = jobs[job]
                results[original] = job.result()
                if progress:
                    progress(len(results), len(unique), results[original])
        return results

    def browser_fetch(self, original, context):
        direct, how = direct_destination(original)
        validate_url(direct)
        if not medium_url(direct):
            raise ValueError("The dedicated authenticated browser is restricted to Medium article URLs.")
        path = self.cache_path(original, "authenticated_browser")
        result = self._base(original, direct, how, "authenticated_browser")
        result["attempted_at"] = utcnow()
        page = context.new_page()
        try:
            def route_request(route):
                request = route.request
                if request.method not in {"GET", "HEAD"} or request.resource_type in {"image", "media", "font"}:
                    route.abort()
                    return
                try:
                    validate_url(request.url)
                except (ValueError, OSError):
                    route.abort()
                    return
                route.continue_()
            page.route("**/*", route_request)
            page.on("dialog", lambda dialog: dialog.dismiss())
            response = page.goto(direct, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1500)
            raw = page.content().encode()
            if len(raw)>self.max_bytes:
                raise ValueError("Rendered HTML exceeded the bounded capture size.")
            article = page.locator("article")
            visible_text = article.first.inner_text(timeout=5000) if article.count() else ""
            extracted = extract_content(raw, page.url, status_code=response.status if response else 200, visible_article_text=visible_text)
            text = extracted.pop("text")
            result.update(extracted, resolved_url=page.url, http_status=response.status if response else None, retrieved_at=utcnow(), preview=text[:1600])
            return self._save(path, result, raw=raw, text=text)
        except Exception as exc:
            result.update(status="fetch_failed", reason="Authenticated browser reading failed: " + type(exc).__name__)
            return self._save(path, result)
        finally:
            page.close()
