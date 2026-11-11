"""Extract inspectable article evidence, without generating summaries."""

import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import trafilatura

from .urls import clean_url, medium_url
from .formats import format_content

SECURITY_MARKERS = (
    "sorry, you have been blocked", "verify you are human", "just a moment...",
    "enable javascript and cookies to continue", "checking your browser",
)
HUMAN_MARKERS=("prove your humanity", "complete the challenge", "blocked by network security")
PAYWALL_MARKERS = (
    "create an account to read the full story", "become a member to read the rest",
    "join medium to read", "subscribe to continue reading", "subscribe to read the full",
    "this story is available exclusively to", "sign in to read the full",
)


def _authors(value):
    if isinstance(value, list):
        return [name for item in value for name in _authors(item)]
    if isinstance(value, dict):
        return _authors(value.get("name"))
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def extract_content(html, url, *, status_code=200, visible_article_text=None):
    soup = BeautifulSoup(html, "html.parser")
    formatted = format_content(soup,url)
    title_tag = soup.find("meta", property="og:title")
    title = title_tag.get("content", "").strip() if title_tag else ""
    if not title and soup.title:
        title = soup.title.get_text(" ", strip=True)
    author_tag = soup.find("meta", attrs={"name": re.compile(r"^author$", re.I)})
    authors = _authors(author_tag.get("content")) if author_tag else []
    canonical_tag = soup.find("link", rel=lambda value: value and "canonical" in value)
    canonical = clean_url(urljoin(url, canonical_tag.get("href", ""))) if canonical_tag else None
    if canonical and not canonical.startswith(("http://", "https://")):
        canonical = None
    json_article = False
    accessible = None
    published = None
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or script.get_text())
        except (ValueError, TypeError):
            continue
        queue = data if isinstance(data, list) else [data]
        while queue:
            item = queue.pop()
            if not isinstance(item, dict):
                continue
            graph = item.get("@graph")
            if isinstance(graph, list):
                queue.extend(graph)
            elif isinstance(graph, dict):
                queue.append(graph)
            types = item.get("@type") or []
            if isinstance(types, str):
                types = [types]
            if not isinstance(types, list):
                types = []
            if any(t in {"Article", "NewsArticle", "BlogPosting", "TechArticle", "ScholarlyArticle"} for t in types):
                json_article = True
                authors = authors or _authors(item.get("author"))
                if not title and isinstance(item.get("headline"), str):
                    title = item["headline"]
                published = item.get("datePublished") if isinstance(item.get("datePublished"), str) else None
                accessible = item.get("isAccessibleForFree", accessible)
    for tag in soup(["script", "style", "noscript", "nav", "footer", "form"]):
        tag.decompose()
    visible = soup.get_text(" ", strip=True)
    lower = visible.lower()
    security = next((m for m in SECURITY_MARKERS if m in lower[:18000]), None)
    if not security and len(visible.split())<120:
        security=next((m for m in HUMAN_MARKERS if m in lower and (m!='complete the challenge' or re.search(r'\b(?:human|humanity|bots|captcha)\b',lower))),None)
    gate = next((m for m in PAYWALL_MARKERS if m in lower), None)
    article_tag = soup.find("article")
    og_type = soup.find("meta", property="og:type")
    article_metadata = bool(og_type and (og_type.get("content") or "").lower() == "article")
    try:
        extracted = trafilatura.extract(str(soup), url=url, include_comments=False, include_tables=True, favor_precision=True) or ""
    except (ValueError, TypeError):
        extracted = ""
    if visible_article_text is not None:
        # Authenticated Medium reads use rendered article text, not hidden JSON.
        extracted = visible_article_text.strip()
    elif "text" in formatted:
        extracted = formatted["text"]
    title = formatted.get("title") or title
    authors = formatted.get("authors") or authors
    text = extracted.strip()
    words = len(re.findall(r"\b\w+\b", text))
    flags = []
    if medium_url(url) and "member-only story" in lower:
        flags.append("member_only_label")
    if accessible is False:
        flags.append("structured_data_marks_paid_content")
    if security:
        state, reason = "fetch_failed", "Site security block/challenge: " + security
        flags.append("site_security_block")
    elif status_code in {401, 402}:
        state, reason = "login_required", f"HTTP {status_code}; authorized article access is required."
    elif status_code >= 400:
        state, reason = "fetch_failed", f"HTTP {status_code}; destination content was not successfully read."
    elif gate:
        state, reason = "login_required", "Visible reading gate: " + gate
        flags.append("reading_gate")
    elif medium_url(url) and visible_article_text is None and accessible is False:
        state, reason = "excerpt_only", "Paid article metadata; an authenticated rendered reading has not been verified."
    elif formatted["content_kind"] == "video":
        state, reason = ("excerpt_only", "Video title/description captured; video playback/transcript was not read.") if text else ("title_only", "Video identified by title; video playback/transcript was not read.")
    elif words > 0 and formatted.get("format_complete"):
        state, reason = "full_text", "Complete source text captured for this format: " + formatted["content_scope"] + "."
        flags.append("format_complete")
    elif words >= 200 and (article_tag is not None or json_article or article_metadata) and title:
        state, reason = "full_text", "Substantive article text extracted with article structure and no detected gate; human completeness review is required."
    elif words > 0:
        state, reason = "excerpt_only", "Text obtained, but complete article structure/coverage could not be established."
    else:
        state, reason = "fetch_failed", "No substantive article text could be extracted."
    if security and any(m in lower for m in ('prove your humanity','complete the challenge','verify you are human')):
        flags.append('human_verification')
    if state=='fetch_failed' and not security and status_code==200:
        flags.append('empty_extraction')
        scripts=bool(BeautifulSoup(html,'html.parser').find('script'))
        if len(visible.split())<30 and (scripts or 'requires javascript' in lower or 'enable javascript' in lower):
            flags.append('javascript_shell')
    from urllib.parse import urlsplit
    if (urlsplit(url).hostname or '').lower()=='drive.proton.me' and state=='fetch_failed':
        flags.append('shared_document')
    return {"title": title or None, "authors": list(dict.fromkeys(authors)), "published_at_text": published, "canonical_url": canonical, "word_count": words, "status": state, "reason": reason, "flags": flags, "text": text, "visible_page_excerpt": visible[:1000], **{key:formatted[key] for key in ("content_kind","content_scope","related_links","event_details")}}
