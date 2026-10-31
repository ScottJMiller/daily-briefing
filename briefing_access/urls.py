"""Conservative link decoding, known tracking cleanup, and read boundaries."""

import ipaddress
import re
import socket
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit


class UnsafeURL(ValueError):
    pass


def medium_url(url):
    host = (urlsplit(url).hostname or "").lower()
    return host == "medium.com" or host.endswith(".medium.com")


def tracking_url(url):
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    return bool(
        (host == "link.mail.beehiiv.com" and p.path.startswith(("/ss/c/", "/v2/c/")))
        or (host == "newsletter.towardsdatascience.com" and p.path.startswith(("/e3t/", "/events/public/v1/encoded/track/")))
        or (host == "tracking.tldrnewsletter.com" and p.path.startswith("/CL0/"))
        or (host == "app.alphasignal.ai" and p.path == "/c")
        or host == "us.list-manage.com"
    )


def clean_url(url):
    parts = urlsplit(url.strip())
    # Keep unrecognized/signed/access query parameters verbatim, including order.
    kept = []
    for segment in parts.query.split("&") if parts.query else []:
        key = unquote(segment.split("=", 1)[0]).lower()
        if key.startswith("utm_") or (medium_url(url) and re.search(r"(?:-[a-f0-9]{12}|/p/[a-f0-9]{12})/?$", parts.path) and key == "source"):
            continue
        kept.append(segment)
    return urlunsplit((parts.scheme.lower(), parts.netloc, parts.path, "&".join(kept), parts.fragment))


def direct_destination(url):
    """Decode only explicit known wrappers; don't guess opaque identifiers."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host == "tracking.tldrnewsletter.com" and parts.path.startswith("/CL0/"):
        encoded = parts.path[len("/CL0/"):]
        # The first literal slash starts the wrapper suffix. Destination slashes
        # are percent-encoded; splitting after unquoting would corrupt the URL.
        encoded = encoded.split("/", 1)[0]
        destination = unquote(encoded)
        if destination.startswith(("https://", "http://")):
            return clean_url(destination), "decoded"
    return clean_url(url), "original"


def action_url(url):
    parts = urlsplit(url)
    path = unquote(parts.path).lower()
    query = {key.lower():value for key,value in parse_qsl(parts.query)}
    action = (query.get("action", "") or query.get("cmd", "")).lower()
    if (parts.hostname or "").lower() == "magic.beehiiv.com":
        return True  # One-click login/signup links can change state through GET.
    return bool(re.search(r"(?:^|/)(?:unsubscribe|unsub|logout|signout|delete|preferences|optout|subscribe)(?:\.[a-z0-9]+)?(?:/|$)", path) or action in {"unsubscribe", "logout", "delete", "optout", "subscribe"} or set(query)&{"unsubscribe","optout"})


def validate_url(url, *, resolve_dns=True):
    if any(ord(c) < 32 for c in url):
        raise UnsafeURL("Control characters in URL.")
    p = urlsplit(url)
    if p.scheme not in {"http", "https"} or not p.hostname:
        raise UnsafeURL("Only HTTP(S) source pages can be fetched.")
    if p.username is not None or p.password is not None:
        raise UnsafeURL("Credential-bearing URLs are not fetched.")
    if p.port not in {None, 80, 443}:
        raise UnsafeURL("Nonstandard network ports are not fetched.")
    if action_url(url):
        raise UnsafeURL("Mail/account-changing link is excluded from reading.")
    hostname = p.hostname.lower().rstrip(".")
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith((".local", ".internal")):
        raise UnsafeURL("Local/private network targets are not fetched.")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if address and not address.is_global:
        raise UnsafeURL("Local/private IP targets are not fetched.")
    if resolve_dns:
        addresses = socket.getaddrinfo(hostname, p.port or (443 if p.scheme == "https" else 80), type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise UnsafeURL("The destination resolves to a private/reserved network.")
    return url


def redirect_target(current, location):
    target = urljoin(current, location)
    validate_url(target)
    return target
