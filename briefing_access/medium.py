"""Medium author RSS lookup. Feed fields determine scope, per user policy."""

import html
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from defusedxml import ElementTree

from .urls import clean_url, medium_url

CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
CREATOR = "{http://purl.org/dc/elements/1.1/}creator"


def author_feed(url):
    parts = urlsplit(url)
    if not medium_url(url) or parts.hostname.lower() != "medium.com":
        return None
    match = re.fullmatch(r"/@([A-Za-z0-9_.-]+)/[^/]+-[a-f0-9]{12}/?", parts.path)
    return "https://medium.com/feed/@" + match[1] if match else None


def is_feed(url):
    parts = urlsplit(url)
    return parts.hostname == "medium.com" and bool(re.fullmatch(r"/feed/@[A-Za-z0-9_.-]+/?", parts.path))


def post_id(url):
    match = re.search(r"(?:-|/p/)([a-f0-9]{12})/?$", urlsplit(url).path)
    return match[1] if match else None


def title_from_url(url):
    slug = unquote(urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1])
    return re.sub(r"-[a-f0-9]{12}$", "", slug).replace("-", " ")


def title_key(value):
    value = unicodedata.normalize("NFKC", html.unescape(value)).casefold()
    return " ".join(re.findall(r"\w+", value))


def title_matches(expected, actual):
    if title_key(expected) == title_key(actual):
        return "title"
    if expected.rstrip().endswith(("…", "...")):
        prefix = title_key(re.sub(r"(?:…|\.{3})$", "", expected.rstrip()))
        if prefix and title_key(actual).startswith(prefix + " "):
            return "title_prefix"
    return None


def parse_feed(raw):
    # DTD/entity expansion is rejected, including alternate XML encodings.
    root = ElementTree.fromstring(raw, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("The response is not an RSS channel.")
    return root.find("channel")


def text_from_html(fragment):
    soup = BeautifulSoup(fragment, "html.parser")
    for tag in soup(["script", "style", "noscript", "form"]):
        tag.decompose()
    # Keep paragraphs, code, and tables; do not run article-extraction heuristics.
    return soup.get_text("\n", strip=True)


def feed_capture(raw):
    channel = parse_feed(raw)
    title = (channel.findtext("title") or "").strip() or None
    text = "\n".join(filter(None, [title] + [item.findtext("title") for item in channel.findall("item")]))
    return {"title":title, "authors":[], "published_at_text":None, "canonical_url":None,
            "status":"excerpt_only" if text else "unavailable", "reason":"RSS channel retrieved for per-article matching; this record is not an article read.",
            "flags":["medium_rss_feed"], "text":text, "word_count":len(re.findall(r"\b\w+\b",text)), "visible_page_excerpt":""}


def select_article(raw, url, title=None):
    channel = parse_feed(raw)
    matches = []
    target_id = post_id(url)
    for item in channel.findall("item"):
        candidate_title = (item.findtext("title") or "").strip()
        candidate_url = (item.findtext("link") or "").strip()
        candidate_id = post_id(candidate_url) or post_id(item.findtext("guid") or "")
        if candidate_id and target_id and candidate_id != target_id:
            continue
        match = title_matches(title, candidate_title) if title else ("post_id" if target_id and candidate_id == target_id else None)
        if match and candidate_title:
            matches.append((item,candidate_title,candidate_url,match))
    if len(matches) != 1:
        return {"match":"ambiguous" if matches else "no_match", "content_field":"title_only", "title":title or title_from_url(url), "text":"", "html":None, "item_url":None, "authors":[], "published_at_text":None}
    item, actual_title, item_url, match = matches[0]
    encoded = item.find(CONTENT)
    fragment = "".join(encoded.itertext()) if encoded is not None else ""
    text = text_from_html(fragment)
    field = "content_encoded" if text else "title_only"
    if not text:
        # The snippet must belong to this matched item, never a different post.
        snippet = BeautifulSoup(item.findtext("description") or "", "html.parser").select_one("p.medium-feed-snippet")
        if snippet:
            fragment = str(snippet)
            text = text_from_html(fragment)
            if text:
                field = "medium_feed_snippet"
    return {"match":match, "content_field":field, "title":actual_title, "text":text,
            "html":fragment if text else None, "item_url":clean_url(item_url) if item_url.startswith(("https://","http://")) else None,
            "authors":[creator.text.strip() for creator in item.findall(CREATOR) if creator.text and creator.text.strip()],
            "published_at_text":item.findtext("pubDate")}
