"""Shared HTTP client for the collector."""

import httpx

from admission_bot.config import Settings

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 AdmissionBot/0.1"
)


def make_http_client(settings: Settings, verify: bool = True) -> httpx.Client:
    """Browser-like client. `verify=False` is only for sources flagged `insecure_tls` (broken gov certs)."""
    return httpx.Client(
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml,application/pdf;q=0.9,*/*;q=0.8",
            "Accept-Language": "bn,en;q=0.8",
        },
        timeout=settings.http_timeout_seconds,
        follow_redirects=True,
        verify=verify,
    )
