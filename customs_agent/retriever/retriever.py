"""Retriever：官方站只出链；内容仅从可爬第三方白名单抓取。"""

from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from customs_agent.config import Settings, get_settings
from customs_agent.models.schemas import OfficialLink, RawDocument
from customs_agent.retriever.crawlable_sources import build_crawl_urls
from customs_agent.retriever.official_sources import build_official_links
from customs_agent.validator.domain_allowlist import (
    is_crawlable_url,
    is_official_link_only_url,
)


class Retriever:
    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def build_official_links(
        self, product_name: str, queries: list[str] | None = None
    ) -> list[OfficialLink]:
        return build_official_links(product_name, queries)

    def retrieve(self, queries: list[str], product_name: str) -> list[RawDocument]:
        """抓取可爬第三方页面；官方站不在此抓取。"""
        docs: list[RawDocument] = []
        # 第三方搜索只用商品名，避免规划长句把无关编码带进来；规划词仅用于官方出链
        _ = queries
        targets = build_crawl_urls(product_name)

        seen: set[str] = set()
        detail_candidates: list[str] = []

        for t in targets:
            url = t["url"]
            if url in seen:
                continue
            seen.add(url)
            # 安全闸：官方反爬域绝不请求正文
            if is_official_link_only_url(url, self.settings.official_link_only_domains):
                docs.append(
                    RawDocument(
                        title=t.get("name", "official-skipped"),
                        url=url,
                        domain=urlparse(url).netloc.lower(),
                        content="",
                        query_used=product_name,
                        status="skipped_official",
                        error="官方反爬域名：按策略不抓取正文，仅在报告中提供链接",
                        source_kind="official_link",
                    )
                )
                continue
            if not is_crawlable_url(url, self.settings.crawlable_domains):
                continue

            doc = self._fetch_page(url, query_used=product_name, keyword=product_name)
            docs.append(doc)
            if doc.status == "ok" and "hsbianma.com" in doc.domain and "/search" in doc.url:
                detail_candidates.extend(
                    self._extract_hsbianma_code_links(doc.url, doc.raw_html or "", product_name)
                )

        # 浅跟进 hsbianma 编码详情页（限量；优先与商品名相关的结果）
        for detail_url in detail_candidates:
            if detail_url in seen:
                continue
            seen.add(detail_url)
            if not is_crawlable_url(detail_url, self.settings.crawlable_domains):
                continue
            docs.append(
                self._fetch_page(detail_url, query_used="hsbianma-detail", keyword=product_name)
            )
            if sum(1 for d in docs if "/Code/" in d.url and d.status == "ok") >= self.settings.max_detail_pages:
                break

        return docs

    def _fetch_page(self, url: str, query_used: str, keyword: str = "") -> RawDocument:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()

        if is_official_link_only_url(url, self.settings.official_link_only_domains):
            return RawDocument(
                title="skipped-official",
                url=url,
                domain=domain,
                content="",
                query_used=query_used,
                status="skipped_official",
                error="官方站禁止抓取",
                source_kind="official_link",
            )

        if not is_crawlable_url(url, self.settings.crawlable_domains):
            return RawDocument(
                title="rejected",
                url=url,
                domain=domain,
                content="",
                query_used=query_used,
                status="error",
                error="不在可爬取内容白名单",
                source_kind="third_party",
            )

        try:
            with httpx.Client(
                timeout=self.settings.http_timeout,
                follow_redirects=True,
                headers={
                    "User-Agent": self.settings.user_agent,
                    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
            ) as client:
                resp = client.get(url)
                final_url = str(resp.url)
                final_domain = urlparse(final_url).netloc.lower()

                if is_official_link_only_url(final_url, self.settings.official_link_only_domains):
                    return RawDocument(
                        title="redirect-to-official",
                        url=final_url,
                        domain=final_domain,
                        content="",
                        query_used=query_used,
                        status="skipped_official",
                        error="重定向到官方反爬域，已停止抓取",
                        source_kind="official_link",
                    )

                if not is_crawlable_url(final_url, self.settings.crawlable_domains):
                    return RawDocument(
                        title="redirect-rejected",
                        url=final_url,
                        domain=final_domain,
                        content="",
                        query_used=query_used,
                        status="error",
                        error="重定向到非可爬白名单",
                        source_kind="third_party",
                    )

                if resp.status_code in (401, 403, 429, 503):
                    return RawDocument(
                        title=f"HTTP {resp.status_code}",
                        url=final_url,
                        domain=final_domain,
                        content="",
                        query_used=query_used,
                        status="blocked",
                        error=f"第三方源返回 {resp.status_code}",
                        source_kind="third_party",
                    )
                if resp.status_code >= 400:
                    return RawDocument(
                        title=f"HTTP {resp.status_code}",
                        url=final_url,
                        domain=final_domain,
                        content="",
                        query_used=query_used,
                        status="error",
                        error=f"HTTP {resp.status_code}",
                        source_kind="third_party",
                    )

                html = resp.text
                text = self._html_to_text(html)
                title = self._extract_title(html) or final_url
                # HS编码网保留表格结构；其它背景页可按关键词聚焦
                if keyword and text and "hsbianma.com" not in final_domain:
                    text = self._focus_text(text, keyword)
                if not text.strip():
                    return RawDocument(
                        title=title,
                        url=final_url,
                        domain=final_domain,
                        content="",
                        query_used=query_used,
                        status="empty",
                        error="无可提取正文",
                        source_kind="third_party",
                        raw_html=html[:50000] if "hsbianma.com" in final_domain else None,
                    )
                return RawDocument(
                    title=title,
                    url=final_url,
                    domain=final_domain,
                    content=text[:16000],
                    query_used=query_used,
                    status="ok",
                    source_kind="third_party",
                    raw_html=html[:80000] if "hsbianma.com" in final_domain else None,
                )
        except httpx.TimeoutException:
            return RawDocument(
                title="timeout",
                url=url,
                domain=domain,
                content="",
                query_used=query_used,
                status="error",
                error="请求超时",
                source_kind="third_party",
            )
        except Exception as exc:  # noqa: BLE001
            return RawDocument(
                title="error",
                url=url,
                domain=domain,
                content="",
                query_used=query_used,
                status="error",
                error=str(exc)[:300],
                source_kind="third_party",
            )

    @staticmethod
    def _extract_hsbianma_code_links(base_url: str, html: str, product_name: str = "") -> list[str]:
        if not html:
            return []
        soup = BeautifulSoup(html, "lxml")
        scored: list[tuple[int, str]] = []
        seen: set[str] = set()
        keys = [k for k in re.split(r"\s+", product_name) if len(k) >= 2][:4]
        for a in soup.find_all("a", href=True):
            href = urljoin(base_url, a["href"]).split("#")[0]
            if not re.search(r"/Code/\d{10}\.html", href):
                continue
            if href in seen:
                continue
            seen.add(href)
            label = a.get_text(" ", strip=True)
            # 看父行文本是否含商品关键词
            parent_txt = ""
            parent = a.find_parent("tr") or a.find_parent("li") or a.parent
            if parent is not None:
                parent_txt = parent.get_text(" ", strip=True)
            blob = f"{label} {parent_txt}"
            score = sum(1 for k in keys if k and k in blob)
            scored.append((score, href))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [u for _, u in scored[:12]]

    @staticmethod
    def _html_to_text(html: str) -> str:
        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "noscript", "iframe"]):
            tag.decompose()
        text = soup.get_text("\n", strip=True)
        return re.sub(r"\n{3,}", "\n\n", text)

    @staticmethod
    def _extract_title(html: str) -> str:
        soup = BeautifulSoup(html, "lxml")
        if soup.title and soup.title.string:
            return soup.title.string.strip()
        h1 = soup.find("h1")
        return h1.get_text(strip=True) if h1 else ""

    @staticmethod
    def _focus_text(text: str, keyword: str) -> str:
        lines = text.splitlines()
        keyed = [
            ln
            for ln in lines
            if (keyword[:4] and keyword[:4] in ln)
            or any(k in ln for k in ("税则", "HS", "监管", "申报要素", "关税", "商品编码", "最惠国"))
        ]
        if not keyed:
            return text[:10000]
        return "\n".join(keyed[:250])
