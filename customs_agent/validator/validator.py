"""Validator：内容仅保留可爬第三方白名单；官方链接单独传递不抽正文。"""

from __future__ import annotations

from typing import Optional

from customs_agent.config import Settings, get_settings
from customs_agent.llm.dashscope_client import DashScopeClient
from customs_agent.models.schemas import Confidence, RawDocument, SourceRef, ValidatedFact
from customs_agent.validator.domain_allowlist import is_crawlable_url
from customs_agent.validator.hsbianma_parser import parse_hsbianma_text

EXTRACT_SYSTEM = """你是报关信息提取器。
仅根据提供的「第三方公开页面正文」提取与商品相关的事实，不得使用正文以外的知识补全。
若正文未提及某字段，不要编造，省略即可。
务必意识到：这些内容不是中国海关正式裁定，置信度不要标 high。

输出 JSON：
{
  "facts": [
    {"field": "hs_code|regulatory|tariff|elements|documents|other", "value": "...", "confidence": "medium|low"}
  ],
  "relevant": true/false
}
"""


class Validator:
    def __init__(
        self,
        settings: Optional[Settings] = None,
        llm: Optional[DashScopeClient] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or DashScopeClient()

    def filter_documents(self, docs: list[RawDocument]) -> tuple[list[RawDocument], list[str]]:
        """只保留可爬第三方且抓取成功的正文。"""
        kept: list[RawDocument] = []
        warnings: list[str] = []
        for d in docs:
            if d.status == "skipped_official":
                # 预期行为，不当成失败告警刷屏
                continue
            if d.status == "blocked":
                warnings.append(f"可爬源被拦截: {d.url} ({d.error})")
                continue
            if d.status != "ok":
                if d.error:
                    warnings.append(f"抓取失败: {d.url} — {d.error}")
                continue
            if not is_crawlable_url(d.url, self.settings.crawlable_domains):
                warnings.append(f"已剔除（非可爬白名单）: {d.url}")
                continue
            if not (d.content or "").strip():
                warnings.append(f"空正文已跳过: {d.url}")
                continue
            kept.append(d)
        if not kept:
            warnings.append(
                "未从可爬第三方源获得可用正文。请检查网络，或直接打开报告中的官方核对链接人工查询。"
            )
        return kept, warnings

    def extract_facts(self, docs: list[RawDocument], product_name: str) -> list[ValidatedFact]:
        facts: list[ValidatedFact] = []
        for d in docs:
            src = SourceRef(
                title=d.title,
                url=d.url,
                domain=d.domain,
                fetched_at=d.fetched_at,
                snippet=d.content[:240],
                source_kind="third_party",
                is_official=False,
                note="第三方公开信息，非海关正式裁定，须与官方入口核对",
            )

            # HS编码网：只用启发式解析，避免 LLM 把导航文案当事实
            if "hsbianma.com" in d.domain:
                parsed = parse_hsbianma_text(d.content, src)
                facts.extend(parsed)
                continue

            if self.llm.available:
                try:
                    data = self.llm.chat_json(
                        EXTRACT_SYSTEM,
                        f"商品：{product_name}\n来源URL：{d.url}\n正文：\n{d.content[:6000]}",
                    )
                    if not data.get("relevant", True):
                        continue
                    for item in data.get("facts") or []:
                        field = str(item.get("field") or "other")
                        value = str(item.get("value") or "").strip()
                        if not value:
                            continue
                        conf_raw = str(item.get("confidence") or "low").lower()
                        if conf_raw == "high":
                            conf_raw = "medium"  # 第三方不得标 high
                        conf = (
                            Confidence(conf_raw)
                            if conf_raw in Confidence._value2member_map_
                            else Confidence.LOW
                        )
                        facts.append(
                            ValidatedFact(
                                field=field,
                                value=value,
                                sources=[src],
                                confidence=conf,
                                needs_official_verify=True,
                            )
                        )
                except Exception:
                    facts.append(
                        ValidatedFact(
                            field="other",
                            value=f"（自动抽取失败，保留原文片段）{d.content[:500]}",
                            sources=[src],
                            confidence=Confidence.LOW,
                            needs_official_verify=True,
                        )
                    )
            else:
                facts.append(
                    ValidatedFact(
                        field="other",
                        value=d.content[:500],
                        sources=[src],
                        confidence=Confidence.LOW,
                        needs_official_verify=True,
                    )
                )
        return facts
