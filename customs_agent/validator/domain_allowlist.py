"""域名白名单工具：官方仅出链域 / 可爬内容域。"""

from __future__ import annotations

from urllib.parse import urlparse

from customs_agent.config import (
    ALLOWED_DOMAINS,
    CRAWLABLE_CONTENT_DOMAINS,
    OFFICIAL_LINK_ONLY_DOMAINS,
)


def normalize_domain(netloc: str) -> str:
    host = (netloc or "").lower().strip()
    if host.startswith("www."):
        host = host[4:]
    if ":" in host:
        host = host.split(":", 1)[0]
    return host


def domain_allowed(domain: str, allowlist: tuple[str, ...] = ALLOWED_DOMAINS) -> bool:
    host = normalize_domain(domain)
    if not host:
        return False
    allowed_norm = {normalize_domain(d) for d in allowlist}
    if host in allowed_norm:
        return True
    return any(host.endswith("." + a) for a in allowed_norm)


def is_allowed_url(url: str, allowlist: tuple[str, ...] = ALLOWED_DOMAINS) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    return domain_allowed(parsed.netloc, allowlist)


def is_official_link_only_url(
    url: str, allowlist: tuple[str, ...] = OFFICIAL_LINK_ONLY_DOMAINS
) -> bool:
    return is_allowed_url(url, allowlist)


def is_crawlable_url(
    url: str, allowlist: tuple[str, ...] = CRAWLABLE_CONTENT_DOMAINS
) -> bool:
    return is_allowed_url(url, allowlist)
