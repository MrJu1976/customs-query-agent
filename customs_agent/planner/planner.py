"""Planner：判断描述是否模糊、生成澄清问题与官方检索 query。"""

from __future__ import annotations

from typing import Optional

from customs_agent.llm.dashscope_client import DashScopeClient
from customs_agent.models.schemas import PlannerResult

SYSTEM = """你是中国海关报关信息查询规划助手。
任务：根据用户输入的商品名称/描述，判断是否足够具体以便查询 HS 编码与监管条件；
并生成面向「海关总署 / 单一窗口 / 官方税则公告」的检索 query。

规则：
1. 若材质、用途、成分、形态（粉末/液体/制成品）、品牌型号等关键信息缺失且会影响归类，标记 is_vague=true 并给出澄清问题。
2. search_queries 面向官方站点检索，中文，含「税则」「HS」「申报要素」「监管条件」等关键词。
3. 不要编造 HS 编码；只做规划。
4. 输出 JSON：product_name, is_vague, clarifying_questions[], search_queries[], assumed_attributes{}, notes
"""


class Planner:
    def __init__(self, llm: Optional[DashScopeClient] = None) -> None:
        self.llm = llm or DashScopeClient()

    def plan(self, product_name: str, extra_context: str = "") -> PlannerResult:
        product_name = (product_name or "").strip()
        if not product_name:
            return PlannerResult(
                product_name="",
                is_vague=True,
                clarifying_questions=["请提供商品中文名称或详细描述。"],
                search_queries=[],
                notes="空输入",
            )

        # 无 LLM 时走启发式规则（结构检查 / 离线演示）
        if not self.llm.available:
            return self._heuristic(product_name, extra_context)

        user = f"商品描述：{product_name}\n补充信息：{extra_context or '无'}"
        data = self.llm.chat_json(SYSTEM, user)
        return PlannerResult(
            product_name=str(data.get("product_name") or product_name),
            is_vague=bool(data.get("is_vague", False)),
            clarifying_questions=list(data.get("clarifying_questions") or []),
            search_queries=list(data.get("search_queries") or [])[:8],
            assumed_attributes=dict(data.get("assumed_attributes") or {}),
            notes=str(data.get("notes") or ""),
        )

    def _heuristic(self, product_name: str, extra_context: str) -> PlannerResult:
        vague_signals = len(product_name) < 4 or product_name in ("东西", "货物", "商品", "产品")
        questions: list[str] = []
        if vague_signals or not extra_context:
            questions = [
                "主要材质/成分是什么？（如棉、不锈钢、塑料牌号）",
                "主要用途是什么？（工业原料 / 日用消费品 / 零部件等）",
                "商品形态？（整机、零件、粉末、液体、纺织品等）",
                "是否有品牌型号或执行标准编号？",
            ]
        queries = [
            f"{product_name} HS编码 税则",
            f"{product_name} 申报要素 海关",
            f"{product_name} 监管条件 进出口",
            f"site:customs.gov.cn {product_name} 税则",
            f"site:singlewindow.cn {product_name}",
        ]
        return PlannerResult(
            product_name=product_name,
            is_vague=vague_signals and not bool(extra_context.strip()),
            clarifying_questions=questions if vague_signals and not extra_context.strip() else [],
            search_queries=queries,
            notes="离线启发式规划（未配置 DASHSCOPE_API_KEY）",
        )
