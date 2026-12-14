# backend/app/services/ingestion/url_fetch.py
"""
Fetch a public web page for analysis — without becoming an SSRF gadget.

A server that fetches user-supplied URLs can be pointed at internal services
(http://localhost:6333, cloud metadata at 169.254.169.254, the Postgres port…).
Defences, in order:

  * only http/https, only standard web ports, no credentials in the URL;
  * resolve the hostname ourselves and reject unless *every* address is
    globally routable;
  * connect to the vetted IP directly (Host header + TLS SNI carry the name),
    so a DNS answer cannot change between the check and the connection
    (DNS rebinding);
  * follow redirects manually, re-validating every hop;
  * stream with a hard byte cap and a total timeout.
"""
from dataclasses import dataclass
import ipaddress
import socket
from typing import Callable
from urllib.parse import urljoin, urlsplit, urlunsplit

ALLOWED_PORTS = {80, 443, 8080, 8443}
MAX_REDIRECTS = 4
ACCEPTED_TYPES = ("text/html", "application/xhtml+xml", "text/plain", "application/pdf")
USER_AGENT = "LexaReader/2.0 (+document analysis; respects robots of the requesting user)"

Resolver = Callable[[str, int], list[str]]


class UrlRejected(ValueError):
    """Message is safe to show to the user."""


@dataclass
class Fetched:
    final_url: str
    content_type: str
    body: bytes


def _default_resolver(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({info[4][0] for info in infos})


def validate_url(url: str, resolver: Resolver = _default_resolver) -> tuple[str, str, int, str]:
    """Return (scheme, host, port, pinned_ip) or raise UrlRejected."""
    try:
        parts = urlsplit(url.strip())
    except ValueError as exc:
        raise UrlRejected("That doesn't look like a valid web address.") from exc

    if parts.scheme not in ("http", "https"):
        raise UrlRejected("Only http:// and https:// addresses can be read.")
    if parts.username or parts.password:
        raise UrlRejected("Addresses with embedded credentials aren't allowed.")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UrlRejected("That address has no host name.")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as exc:
        raise UrlRejected("That address has an invalid port.") from exc
    if port not in ALLOWED_PORTS:
        raise UrlRejected("Only standard web ports can be read.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise UrlRejected("Private or internal addresses can't be read.")

    try:
        addresses = resolver(host, port)
    except (socket.gaierror, UnicodeError) as exc:
        raise UrlRejected("That website couldn't be found.") from exc
    if not addresses:
        raise UrlRejected("That website couldn't be found.")

    for addr in addresses:
        ip = ipaddress.ip_address(addr.split("%", 1)[0])
        # IPv4-mapped IPv6 (::ffff:127.0.0.1) must be judged as the IPv4 it wraps.
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            raise UrlRejected("Private or internal addresses can't be read.")

    return parts.scheme, host, port, addresses[0]


def fetch_public_url(
    url: str,
    *,
    max_bytes: int,
    timeout_s: float,
    resolver: Resolver = _default_resolver,
) -> Fetched:
    import httpx

    current = url.strip()
    with httpx.Client(timeout=timeout_s, follow_redirects=False, trust_env=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            scheme, host, port, ip = validate_url(current, resolver)
            parts = urlsplit(current)
            ip_host = f"[{ip}]" if ":" in ip else ip
            default_port = 443 if scheme == "https" else 80
            netloc = ip_host if port == default_port else f"{ip_host}:{port}"
            pinned = urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))
            host_header = host if port == default_port else f"{host}:{port}"

            request = client.build_request(
                "GET",
                pinned,
                headers={"Host": host_header, "User-Agent": USER_AGENT, "Accept": "text/html,text/plain,application/pdf;q=0.9"},
                extensions={"sni_hostname": host} if scheme == "https" else {},
            )
            try:
                response = client.send(request, stream=True)
            except httpx.TimeoutException as exc:
                raise UrlRejected("That website took too long to respond.") from exc
            except httpx.HTTPError as exc:
                raise UrlRejected("That website couldn't be reached.") from exc

            try:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        raise UrlRejected("That website redirected without a destination.")
                    current = urljoin(current, location)
                    continue
                if response.status_code >= 400:
                    raise UrlRejected(f"That website answered with an error ({response.status_code}).")

                content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if content_type and not content_type.startswith(ACCEPTED_TYPES):
                    raise UrlRejected("That address doesn't point to a readable page or PDF.")

                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise UrlRejected("That page is too large to read.")
                return Fetched(final_url=current, content_type=content_type or "text/html", body=bytes(body))
            finally:
                response.close()

    raise UrlRejected("That website redirected too many times.")
