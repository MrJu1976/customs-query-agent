"""Deduper：合并重复事实，保留来源溯源；冲突并列，不静默择一。"""

from __future__ import annotations

import re
from collections import defaultdict

from customs_agent.models.schemas import (
    Confidence,
    ConflictItem,
    SourceRef,
    ValidatedFact,
)


def _norm(text: str) -> str:
    t = text.strip().lower()
    t = re.sub(r"\s+", "", t)
    t = t.replace("－", "-").replace("—", "-")
    return t


class Deduper:
    def merge(self, facts: list[ValidatedFact]) -> tuple[list[ValidatedFact], list[ConflictItem]]:
        by_field: dict[str, list[ValidatedFact]] = defaultdict(list)
        for f in facts:
            by_field[f.field].append(f)

        merged: list[ValidatedFact] = []
        conflicts: list[ConflictItem] = []

        for field, items in by_field.items():
            groups: dict[str, ValidatedFact] = {}
            for item in items:
                key = _norm(item.value)
                if not key:
                    continue
                if key in groups:
                    # 合并来源
                    existing = groups[key]
                    existing.sources = _merge_sources(existing.sources, item.sources)
                    existing.confidence = _better_confidence(existing.confidence, item.confidence)
                else:
                    groups[key] = ValidatedFact(
                        field=item.field,
                        value=item.value.strip(),
                        sources=list(item.sources),
                        confidence=item.confidence,
                    )

            uniq = list(groups.values())
            merged.extend(uniq)

            # 同字段多值 → 冲突（尤其 hs_code / tariff / regulatory）
            if field in {"hs_code", "tariff", "regulatory", "elements"} and len(uniq) > 1:
                conflicts.append(
                    ConflictItem(
                        field=field,
                        variants=[
                            {
                                "value": u.value,
                                "sources": [s.model_dump() for s in u.sources],
                                "confidence": u.confidence.value,
                            }
                            for u in uniq
                        ],
                        note="不同来源对该字段存在不同表述，已并列列出，请人工核对并与官方入口交叉验证；系统未择一。",
                    )
                )

        return merged, conflicts


def _merge_sources(a: list[SourceRef], b: list[SourceRef]) -> list[SourceRef]:
    seen = {s.url for s in a}
    out = list(a)
    for s in b:
        if s.url not in seen:
            out.append(s)
            seen.add(s.url)
    return out


_CONF_RANK = {
    Confidence.UNKNOWN: 0,
    Confidence.LOW: 1,
    Confidence.MEDIUM: 2,
    Confidence.HIGH: 3,
}


def _better_confidence(a: Confidence, b: Confidence) -> Confidence:
    return a if _CONF_RANK[a] >= _CONF_RANK[b] else b
