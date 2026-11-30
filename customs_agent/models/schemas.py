"""结构化数据模型：检索结果、校验事实、成文输出与 JSON Schema。"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Confidence(str, Enum):
    HIGH = "high"  # 多源一致
    MEDIUM = "medium"  # 单源第三方较完整
    LOW = "low"  # 摘要/不完整
    UNKNOWN = "unknown"


class SourceRef(BaseModel):
    """来源引用。"""

    title: str
    url: str
    domain: str
    fetched_at: Optional[str] = None
    snippet: Optional[str] = None
    source_kind: str = "third_party"  # third_party | official_link
    is_official: bool = False
    note: str = ""


class OfficialLink(BaseModel):
    """官方核对入口（不抓取正文）。"""

    title: str
    url: str
    purpose: str = ""


class RawDocument(BaseModel):
    """Retriever 原始文档。"""

    title: str
    url: str
    domain: str
    content: str
    query_used: str = ""
    status: str = "ok"  # ok | blocked | error | empty | skipped_official
    error: Optional[str] = None
    source_kind: str = "third_party"
    raw_html: Optional[str] = None  # 仅内部解析用，不进入 JSON 导出大字段
    fetched_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class PlannerResult(BaseModel):
    """Planner 输出。"""

    product_name: str
    is_vague: bool = False
    clarifying_questions: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    assumed_attributes: dict[str, str] = Field(default_factory=dict)
    notes: str = ""


class ValidatedFact(BaseModel):
    """经白名单过滤后的事实片段（通常来自第三方可爬源）。"""

    field: str  # hs_code / regulatory / tariff / elements / documents / other
    value: str
    sources: list[SourceRef] = Field(default_factory=list)
    confidence: Confidence = Confidence.UNKNOWN
    needs_official_verify: bool = True


class ConflictItem(BaseModel):
    """来源冲突：并列展示，不静默择一。"""

    field: str
    variants: list[dict[str, Any]] = Field(default_factory=list)
    note: str = "以下来源表述不一致，请人工核对，并与官方入口交叉验证。"


class DocumentRequirement(BaseModel):
    name: str
    when_required: str = ""
    sources: list[SourceRef] = Field(default_factory=list)


class ArticleOutput(BaseModel):
    """固定结构文章 + 可选 JSON。"""

    product_name: str
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    markdown: str = ""
    clarifying_questions: list[str] = Field(default_factory=list)
    hs_codes: list[ValidatedFact] = Field(default_factory=list)
    regulatory_conditions: list[ValidatedFact] = Field(default_factory=list)
    tariff_rates: list[ValidatedFact] = Field(default_factory=list)
    declaration_elements: list[ValidatedFact] = Field(default_factory=list)
    required_documents: list[DocumentRequirement] = Field(default_factory=list)
    conflicts: list[ConflictItem] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    official_links: list[OfficialLink] = Field(default_factory=list)
    not_found: bool = False
    not_found_reason: str = ""
    disclaimer: str = ""
    retrieval_warnings: list[str] = Field(default_factory=list)

    def to_export_dict(self) -> dict[str, Any]:
        """JSON 导出结构。"""
        return {
            "product_name": self.product_name,
            "generated_at": self.generated_at,
            "not_found": self.not_found,
            "not_found_reason": self.not_found_reason,
            "clarifying_questions": self.clarifying_questions,
            "hs_codes": [f.model_dump() for f in self.hs_codes],
            "regulatory_conditions": [f.model_dump() for f in self.regulatory_conditions],
            "tariff_rates": [f.model_dump() for f in self.tariff_rates],
            "declaration_elements": [f.model_dump() for f in self.declaration_elements],
            "required_documents": [d.model_dump() for d in self.required_documents],
            "conflicts": [c.model_dump() for c in self.conflicts],
            "sources": [s.model_dump() for s in self.sources],
            "official_links": [o.model_dump() for o in self.official_links],
            "retrieval_warnings": self.retrieval_warnings,
            "disclaimer": self.disclaimer,
            "markdown": self.markdown,
        }


class PipelineResult(BaseModel):
    """管线总结果。"""

    planner: PlannerResult
    raw_documents: list[RawDocument] = Field(default_factory=list)
    facts: list[ValidatedFact] = Field(default_factory=list)
    official_links: list[OfficialLink] = Field(default_factory=list)
    article: ArticleOutput
    skipped_finalize: bool = False
