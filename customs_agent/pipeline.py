"""管线编排：Planner → Retriever → Validator → Deduper → Writer。

策略：
1. 官方站（海关总署/单一窗口等）→ 只生成可点击链接，不抓正文。
2. 可爬第三方白名单 → 抓取 HS/税率/监管等材料，文中标注非官方。
3. 冲突并列；模糊描述先澄清。
"""

from __future__ import annotations

from typing import Optional

from customs_agent.config import Settings, get_settings
from customs_agent.deduper.deduper import Deduper
from customs_agent.llm.dashscope_client import DashScopeClient
from customs_agent.models.schemas import PipelineResult
from customs_agent.planner.planner import Planner
from customs_agent.retriever.retriever import Retriever
from customs_agent.validator.validator import Validator
from customs_agent.writer.writer import Writer


class CustomsQueryAgent:
    """报关信息查询 Agent 主入口。"""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.llm = DashScopeClient(self.settings)
        self.planner = Planner(self.llm)
        self.retriever = Retriever(self.settings)
        self.validator = Validator(self.settings, self.llm)
        self.deduper = Deduper()
        self.writer = Writer(self.llm)

    def run(
        self,
        product_name: str,
        extra_context: str = "",
        *,
        skip_clarify_gate: bool = False,
        export_json: bool = False,
    ) -> PipelineResult:
        planner = self.planner.plan(product_name, extra_context)
        name = planner.product_name or product_name
        official_links = self.retriever.build_official_links(name, planner.search_queries)

        if planner.is_vague and planner.clarifying_questions and not skip_clarify_gate:
            article = self.writer.write(
                name,
                facts=[],
                conflicts=[],
                clarifying_questions=planner.clarifying_questions,
                retrieval_warnings=[],
                official_links=official_links,
                force_clarify_only=True,
            )
            return PipelineResult(
                planner=planner,
                raw_documents=[],
                facts=[],
                official_links=official_links,
                article=article,
                skipped_finalize=True,
            )

        # 内容检索：仅可爬第三方；官方链接已在上方生成
        raw_docs = self.retriever.retrieve(planner.search_queries, name)
        kept, warnings = self.validator.filter_documents(raw_docs)
        facts = self.validator.extract_facts(kept, name)
        merged, conflicts = self.deduper.merge(facts)

        article = self.writer.write(
            name,
            facts=merged,
            conflicts=conflicts,
            clarifying_questions=planner.clarifying_questions,
            retrieval_warnings=warnings,
            official_links=official_links,
        )

        _ = export_json
        return PipelineResult(
            planner=planner,
            raw_documents=raw_docs,
            facts=merged,
            official_links=official_links,
            article=article,
            skipped_finalize=False,
        )
