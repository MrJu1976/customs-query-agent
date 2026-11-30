"""从 HS编码网页面启发式抽取结构化字段（无 LLM 也可工作）。"""

from __future__ import annotations

import re

from customs_agent.models.schemas import Confidence, SourceRef, ValidatedFact

# 中国进出口商品编码通常为 10 位
_HS10 = re.compile(r"\b(\d{10})\b")
_HS_LABEL = re.compile(r"(?:商品编码|HS编码)\s*[：:]?\s*(\d{10})")


def parse_hsbianma_text(text: str, source: SourceRef) -> list[ValidatedFact]:
    if not text:
        return []
    url = source.url or ""
    if "/Code/" in url and re.search(r"/Code/\d{8,10}\.html", url):
        return _parse_detail(text, source, url)
    if "/search" in url:
        return _parse_search(text, source)
    # 其它 hsbianma 页：只抽 10 位编码，避免噪声
    return _codes_only(text, source)


def _codes_only(text: str, source: SourceRef) -> list[ValidatedFact]:
    codes = list(dict.fromkeys(_HS10.findall(text)))[:8]
    return [
        ValidatedFact(
            field="hs_code",
            value=c,
            sources=[source],
            confidence=Confidence.LOW,
            needs_official_verify=True,
        )
        for c in codes
    ]


def _parse_search(text: str, source: SourceRef) -> list[ValidatedFact]:
    """搜索结果页：抽编码 + 同行监管条件提示。"""
    facts: list[ValidatedFact] = []
    # 典型行：7307210000 法兰 / 不锈钢 ... 4,x 详情
    row_re = re.compile(
        r"(\d{10})\s+([^\n]{2,60}?)\s+(\d+(?:\.\d+)?%)?\s*([A-Za-z0-9,/x]{1,12})?\s*详情"
    )
    seen_codes: set[str] = set()
    for m in row_re.finditer(text):
        code = m.group(1)
        if code in seen_codes:
            continue
        seen_codes.add(code)
        name = (m.group(2) or "").strip(" /")
        facts.append(
            ValidatedFact(
                field="hs_code",
                value=f"{code}" + (f"（{name}）" if name else ""),
                sources=[source],
                confidence=Confidence.MEDIUM,
                needs_official_verify=True,
            )
        )
        reg = (m.group(4) or "").strip()
        if reg and reg.lower() not in {"详情", "无"} and "copyright" not in reg.lower():
            facts.append(
                ValidatedFact(
                    field="regulatory",
                    value=f"监管条件（编码 {code}）：{reg}",
                    sources=[source],
                    confidence=Confidence.LOW,
                    needs_official_verify=True,
                )
            )
    if not facts:
        # 退化：仅编码
        facts.extend(_codes_only(text, source))
    return facts


def _parse_detail(text: str, source: SourceRef, url: str) -> list[ValidatedFact]:
    facts: list[ValidatedFact] = []

    # 优先 URL 中的编码
    m_url = re.search(r"/Code/(\d{10})\.html", url)
    code = m_url.group(1) if m_url else None
    if not code:
        m = _HS_LABEL.search(text) or _HS10.search(text)
        code = m.group(1) if m else None
    if code:
        facts.append(
            ValidatedFact(
                field="hs_code",
                value=code,
                sources=[source],
                confidence=Confidence.MEDIUM,
                needs_official_verify=True,
            )
        )

    m_name = re.search(r"商品名称\s*([^\n]{2,80})", text)
    if m_name:
        name = m_name.group(1).strip()
        if name and "编码状态" not in name:
            facts.append(
                ValidatedFact(
                    field="other",
                    value=f"商品名称（第三方）：{name}",
                    sources=[source],
                    confidence=Confidence.MEDIUM,
                    needs_official_verify=True,
                )
            )

    for label, key in (
        ("最惠国税率", "最惠国"),
        ("进口普通税率", "普通"),
        ("出口退税税率", "出口退税"),
        ("增值税率", "增值税"),
    ):
        m = re.search(rf"{label}\s*([0-9.]+%|无)", text)
        if m:
            prefix = f"编码 {code} · " if code else ""
            facts.append(
                ValidatedFact(
                    field="tariff",
                    value=f"{prefix}{key}税率：{m.group(1)}",
                    sources=[source],
                    confidence=Confidence.MEDIUM,
                    needs_official_verify=True,
                )
            )

    # 监管条件：详情页常见「监管条件 [?] 4」后跟证件名
    m_reg = re.search(
        r"监管条件\s*(?:\[[^\]]*\]\s*){0,2}([A-Za-z0-9,/x]{1,12}|无)",
        text,
    )
    if m_reg:
        val = m_reg.group(1).strip()
        if val and "copyright" not in val.lower() and "有关的" not in val:
            prefix = f"编码 {code} · " if code else ""
            facts.append(
                ValidatedFact(
                    field="regulatory",
                    value=f"{prefix}监管条件：{val}",
                    sources=[source],
                    confidence=Confidence.MEDIUM,
                    needs_official_verify=True,
                )
            )

    # 申报要素：详情页常为「申报要素 / 0 / 品牌类型 / 1 / … / 监管条件」分行
    if "申报要素" in text:
        idx = text.find("申报要素")
        end = text.find("监管条件", idx + 4)
        if end == -1:
            end = idx + 500
        raw_lines = [ln.strip() for ln in text[idx:end].splitlines() if ln.strip()]
        elems: list[str] = []
        i = 0
        while i < len(raw_lines):
            ln = raw_lines[i]
            if ln == "申报要素" or ln in {"[", "]", "?", "[?]", "[ ? ]"}:
                i += 1
                continue
            if re.fullmatch(r"\d{1,2}", ln):
                name_parts: list[str] = []
                j = i + 1
                while j < len(raw_lines):
                    nxt = raw_lines[j]
                    if re.fullmatch(r"\d{1,2}", nxt) or nxt == "监管条件":
                        break
                    if nxt in {"[", "]", "?", "[?]", "[ ? ]"}:
                        j += 1
                        continue
                    name_parts.append(nxt.strip(" []"))
                    j += 1
                name = "".join(name_parts).strip(" []")
                if name:
                    elems.append(f"{ln} {name}")
                i = j
                continue
            i += 1
        if elems:
            facts.append(
                ValidatedFact(
                    field="elements",
                    value=("；".join(elems[:12]))[:500],
                    sources=[source],
                    confidence=Confidence.MEDIUM,
                    needs_official_verify=True,
                )
            )

    # 证件：仅在监管条件段落后文出现时记录
    for doc_name in ("出口许可证", "进口许可证", "两用物项", "自动进口许可证"):
        if doc_name in text:
            facts.append(
                ValidatedFact(
                    field="documents",
                    value=doc_name + (f"（关联编码 {code}）" if code else ""),
                    sources=[source],
                    confidence=Confidence.LOW,
                    needs_official_verify=True,
                )
            )

    return facts
