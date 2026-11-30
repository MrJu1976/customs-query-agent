"""Writer：固定结构 Markdown + JSON；官方仅链接，第三方摘录需核对。"""

from __future__ import annotations

from typing import Optional

from customs_agent.llm.dashscope_client import DashScopeClient
from customs_agent.models.schemas import (
    ArticleOutput,
    ConflictItem,
    DocumentRequirement,
    OfficialLink,
    SourceRef,
    ValidatedFact,
)
from customs_agent.writer.templates import ARTICLE_SECTIONS, DISCLAIMER


class Writer:
    def __init__(self, llm: Optional[DashScopeClient] = None) -> None:
        self.llm = llm or DashScopeClient()

    def write(
        self,
        product_name: str,
        facts: list[ValidatedFact],
        conflicts: list[ConflictItem],
        clarifying_questions: list[str],
        retrieval_warnings: list[str],
        official_links: list[OfficialLink] | None = None,
        *,
        force_clarify_only: bool = False,
    ) -> ArticleOutput:
        official_links = official_links or []
        hs = [f for f in facts if f.field == "hs_code"]
        reg = [f for f in facts if f.field == "regulatory"]
        tariff = [f for f in facts if f.field == "tariff"]
        elements = [f for f in facts if f.field == "elements"]
        docs_facts = [f for f in facts if f.field == "documents"]
        others = [f for f in facts if f.field == "other"]

        sources = _collect_sources(facts)
        required_docs = [
            DocumentRequirement(name=f.value, when_required="", sources=f.sources) for f in docs_facts
        ]
        has_structured = bool(hs or reg or tariff or elements or docs_facts)
        not_found = not has_structured

        if force_clarify_only:
            md = self._clarify_article(product_name, clarifying_questions, retrieval_warnings, official_links)
            return ArticleOutput(
                product_name=product_name,
                markdown=md,
                clarifying_questions=clarifying_questions,
                sources=sources,
                official_links=official_links,
                not_found=True,
                not_found_reason="商品描述偏模糊，已先提出澄清问题，暂未输出最终归类结论。",
                disclaimer=DISCLAIMER,
                retrieval_warnings=retrieval_warnings,
            )

        if not_found:
            md = self._not_found_article(
                product_name,
                clarifying_questions,
                retrieval_warnings,
                sources,
                official_links,
                others=others,
            )
            return ArticleOutput(
                product_name=product_name,
                markdown=md,
                clarifying_questions=clarifying_questions,
                sources=sources,
                official_links=official_links,
                conflicts=conflicts,
                not_found=True,
                not_found_reason=(
                    "可爬第三方源中未提取到结构化报关字段（HS/监管/税率/申报要素/单证）。"
                    "请打开下方官方核对链接自行查询。"
                ),
                disclaimer=DISCLAIMER,
                retrieval_warnings=retrieval_warnings,
            )

        md = self._render_markdown(
            product_name=product_name,
            hs=hs,
            reg=reg,
            tariff=tariff,
            elements=elements,
            required_docs=required_docs,
            others=others,
            conflicts=conflicts,
            sources=sources,
            official_links=official_links,
            clarifying_questions=clarifying_questions,
            retrieval_warnings=retrieval_warnings,
        )

        # 不做 LLM 润色：避免改写/污染已带出处的第三方摘录

        return ArticleOutput(
            product_name=product_name,
            markdown=md,
            clarifying_questions=clarifying_questions,
            hs_codes=hs,
            regulatory_conditions=reg,
            tariff_rates=tariff,
            declaration_elements=elements,
            required_documents=required_docs,
            conflicts=conflicts,
            sources=sources,
            official_links=official_links,
            not_found=False,
            disclaimer=DISCLAIMER,
            retrieval_warnings=retrieval_warnings,
        )

    def _render_markdown(
        self,
        *,
        product_name: str,
        hs: list[ValidatedFact],
        reg: list[ValidatedFact],
        tariff: list[ValidatedFact],
        elements: list[ValidatedFact],
        required_docs: list[DocumentRequirement],
        others: list[ValidatedFact],
        conflicts: list[ConflictItem],
        sources: list[SourceRef],
        official_links: list[OfficialLink],
        clarifying_questions: list[str],
        retrieval_warnings: list[str],
    ) -> str:
        parts: list[str] = [
            f"# 报关信息查询报告：{product_name}",
            "",
            f"> 固定结构：{' / '.join(ARTICLE_SECTIONS)}",
            "",
            "## 一、商品概述",
            f"查询商品：**{product_name}**。",
            "下文结构化字段摘自**可爬第三方公开页**，已标注出处；"
            "**海关总署/单一窗口等官方站仅提供链接、未抓取正文**，请务必点击核对。",
            "",
        ]
        if clarifying_questions:
            parts.append("**建议补充澄清（提高归类精度）：**")
            for q in clarifying_questions:
                parts.append(f"- {q}")
            parts.append("")

        parts.extend(["## 二、官方核对入口（仅链接，未抓取）", _official_block(official_links), ""])
        parts.extend(
            [
                "## 三、HS/税则号列（第三方摘录，需官方核对）",
                _facts_block(hs),
                "",
                "## 四、监管条件（第三方摘录，需官方核对）",
                _facts_block(reg),
                "",
                "## 五、关税税率（第三方摘录，需官方核对）",
                _facts_block(tariff),
                "",
                "## 六、申报要素（第三方摘录，需官方核对）",
                _facts_block(elements),
                "",
            ]
        )

        parts.append("## 七、所需单证（第三方摘录，需官方核对）")
        if required_docs:
            for d in required_docs:
                parts.append(f"- {d.name}{_cite(d.sources)}")
        else:
            parts.append("_第三方页面中未提取到明确单证要求。_")
        parts.append("")

        parts.append("## 八、来源冲突说明")
        if conflicts:
            for c in conflicts:
                parts.append(f"### 字段：`{c.field}`")
                parts.append(c.note)
                for i, v in enumerate(c.variants, 1):
                    parts.append(f"{i}. **表述**：{v.get('value')}")
                    for s in v.get("sources") or []:
                        parts.append(f"   - 来源：[{s.get('title')}]({s.get('url')})（第三方）")
                parts.append("")
        else:
            parts.append("_本次未发现同字段多源冲突。_")
            parts.append("")

        if others:
            parts.append("## 附：其他第三方相关摘录")
            for f in others:
                parts.append(f"- {f.value[:400]}{_cite(f.sources)}")
            parts.append("")

        parts.append("## 九、第三方信息来源")
        if sources:
            for s in sources:
                note = s.note or "第三方公开信息，非海关正式裁定"
                parts.append(f"- [{s.title}]({s.url})（{s.domain}）— {note}")
        else:
            parts.append("_无_")
        parts.append("")

        if retrieval_warnings:
            parts.append("## 检索告警")
            for w in retrieval_warnings:
                parts.append(f"- {w}")
            parts.append("")

        parts.append(DISCLAIMER)
        return "\n".join(parts)

    def _not_found_article(
        self,
        product_name: str,
        clarifying_questions: list[str],
        warnings: list[str],
        sources: list[SourceRef],
        official_links: list[OfficialLink],
        others: list[ValidatedFact] | None = None,
    ) -> str:
        parts = [
            f"# 报关信息查询报告：{product_name}",
            "",
            "## 一、商品概述",
            f"查询商品：**{product_name}**。",
            "",
            "## 检索结论",
            "**未能从可爬第三方源提取到结构化报关字段。**",
            "系统**不会**用模型臆测填补 HS/税率/监管条件；请使用下方**官方核对入口**自行查询。",
            "",
            "## 二、官方核对入口（仅链接，未抓取）",
            _official_block(official_links),
            "",
        ]
        if clarifying_questions:
            parts.append("## 建议澄清问题")
            for q in clarifying_questions:
                parts.append(f"- {q}")
            parts.append("")
        for title in (
            "## 三、HS/税则号列（第三方摘录）",
            "## 四、监管条件（第三方摘录）",
            "## 五、关税税率（第三方摘录）",
            "## 六、申报要素（第三方摘录）",
            "## 七、所需单证（第三方摘录）",
            "## 八、来源冲突说明",
        ):
            parts.extend([title, "_无（未找到）_", ""])
        if others:
            parts.append("## 附：第三方页面摘录（非结构化）")
            for f in others:
                parts.append(f"- {f.value[:400]}{_cite(f.sources)}")
            parts.append("")
        parts.append("## 九、第三方信息来源")
        if sources:
            for s in sources:
                parts.append(f"- [{s.title}]({s.url})")
        else:
            parts.append("_无_")
        parts.append("")
        if warnings:
            parts.append("## 检索告警")
            for w in warnings:
                parts.append(f"- {w}")
            parts.append("")
        parts.append(DISCLAIMER)
        return "\n".join(parts)

    def _clarify_article(
        self,
        product_name: str,
        clarifying_questions: list[str],
        warnings: list[str],
        official_links: list[OfficialLink],
    ) -> str:
        parts = [
            f"# 报关信息查询 — 需补充信息：{product_name}",
            "",
            "商品描述偏模糊，为避免错误归类，请先补充以下信息后再生成报告：",
            "",
        ]
        for q in clarifying_questions:
            parts.append(f"- {q}")
        parts.append("")
        parts.append("## 官方核对入口（可先行打开）")
        parts.append(_official_block(official_links))
        parts.append("")
        if warnings:
            parts.append("## 检索告警")
            for w in warnings:
                parts.append(f"- {w}")
            parts.append("")
        parts.append(DISCLAIMER)
        return "\n".join(parts)


def _official_block(links: list[OfficialLink]) -> str:
    if not links:
        return "_暂无官方链接_"
    lines = [
        "以下为可点击的官方网址，**系统未抓取这些页面的正文内容**：",
        "",
    ]
    for lk in links:
        purpose = f"：{lk.purpose}" if lk.purpose else ""
        lines.append(f"- [{lk.title}]({lk.url}){purpose}")
    return "\n".join(lines)


def _facts_block(facts: list[ValidatedFact]) -> str:
    if not facts:
        return "_第三方页面中未提取到该字段信息。_"
    lines: list[str] = []
    for f in facts:
        tag = "需官方核对" if f.needs_official_verify else ""
        lines.append(
            f"- {f.value}（置信度：{f.confidence.value}；{tag}）{_cite(f.sources)}"
        )
    return "\n".join(lines)


def _cite(sources: list[SourceRef]) -> str:
    if not sources:
        return ""
    bits = [f"[[{i}]({s.url})]" for i, s in enumerate(sources, 1)]
    return " " + " ".join(bits)


def _collect_sources(facts: list[ValidatedFact]) -> list[SourceRef]:
    seen: set[str] = set()
    out: list[SourceRef] = []
    for f in facts:
        for s in f.sources:
            if s.url not in seen:
                seen.add(s.url)
                out.append(s)
    return out
