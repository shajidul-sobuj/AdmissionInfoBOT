"""Shared HTTP client for the collector, with SSRF protection on every request (including redirects)."""

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx

from admission_bot.config import Settings

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 AdmissionBot/0.1"
)

Resolver = Callable[[str], list[str]]


class UnsafeURLError(ValueError):
    """The URL points somewhere the collector must never fetch."""


def default_resolver(host: str) -> list[str]:
    return sorted({info[4][0] for info in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)})


def _ip_is_blocked(raw: str) -> bool:
    ip = ipaddress.ip_address(raw.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return (
        ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved
        or ip.is_multicast or ip.is_unspecified or not ip.is_global
    )  # fmt: skip


def assert_url_safe(url: str, resolver: Resolver | None = None) -> None:
    """Raise UnsafeURLError unless `url` is http(s) and its host resolves only to public addresses."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError(f"scheme not allowed: {parts.scheme or '(none)'}")
    host = parts.hostname
    if not host:
        raise UnsafeURLError("URL has no host")
    addrs = (resolver or default_resolver)(host)
    if not addrs:
        raise UnsafeURLError(f"host does not resolve: {host}")
    for addr in addrs:
        if _ip_is_blocked(addr):
            raise UnsafeURLError(f"host {host} resolves to a non-public address")


def make_http_client(
    settings: Settings, verify: bool = True, resolver: Resolver | None = None
) -> httpx.Client:
    """Browser-like client. `verify=False` is only for sources flagged `insecure_tls` (broken gov certs).

    Every request, including each redirect hop, is checked by `assert_url_safe` (SSRF guard).
    """

    def guard(request: httpx.Request) -> None:
        assert_url_safe(str(request.url), resolver)

    client = httpx.Client(
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml,application/pdf;q=0.9,*/*;q=0.8",
            "Accept-Language": "bn,en;q=0.8",
            "Accept-Encoding": "identity",  # no compressed bodies: avoids decompression amplification
        },
        timeout=settings.http_timeout_seconds,
        follow_redirects=True,
        verify=verify,
        event_hooks={"request": [guard]},
    )
    client.resolver = resolver  # type: ignore[attr-defined]  # reused for derived clients
    return client
