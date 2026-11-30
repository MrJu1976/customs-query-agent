"""命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="报关信息查询 Agent")
    parser.add_argument("product", nargs="?", help="商品名称/描述")
    parser.add_argument("--extra", default="", help="补充说明（材质/用途等）")
    parser.add_argument("--force", action="store_true", help="跳过模糊描述门禁，强制检索")
    parser.add_argument("--json", dest="json_out", default="", help="将 JSON 导出到文件路径")
    parser.add_argument("--md", dest="md_out", default="", help="将 Markdown 导出到文件路径")
    parser.add_argument(
        "--check",
        action="store_true",
        help="结构自检（不调用外部 API / 可不配置 Key）",
    )
    args = parser.parse_args(argv)

    if args.check:
        return run_structure_check()

    if not args.product:
        parser.error("请提供商品名称，或使用 --check 做结构自检")

    from customs_agent.pipeline import CustomsQueryAgent

    agent = CustomsQueryAgent()
    result = agent.run(
        args.product,
        extra_context=args.extra,
        skip_clarify_gate=args.force,
    )
    print(result.article.markdown)
    if args.md_out:
        Path(args.md_out).write_text(result.article.markdown, encoding="utf-8")
        print(f"\n[已写入 Markdown] {args.md_out}", file=sys.stderr)
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result.article.to_export_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"[已写入 JSON] {args.json_out}", file=sys.stderr)
    return 0


def run_structure_check() -> int:
    """无 API Key 也可验证包导入与管线骨架。"""
    from customs_agent import __version__
    from customs_agent.config import (
        CRAWLABLE_CONTENT_DOMAINS,
        OFFICIAL_LINK_ONLY_DOMAINS,
        get_settings,
    )
    from customs_agent.deduper.deduper import Deduper
    from customs_agent.models.schemas import Confidence, OfficialLink, SourceRef, ValidatedFact
    from customs_agent.planner.planner import Planner
    from customs_agent.retriever.official_sources import build_official_links
    from customs_agent.validator.domain_allowlist import (
        is_allowed_url,
        is_crawlable_url,
        is_official_link_only_url,
    )
    from customs_agent.writer.writer import Writer

    settings = get_settings()

    # 官方域：可出现在结果链接中，但是 link-only
    assert is_official_link_only_url("https://www.customs.gov.cn/foo")
    assert is_official_link_only_url("https://www.singlewindow.cn/")
    assert not is_crawlable_url("https://www.customs.gov.cn/foo")

    # 可爬第三方
    assert is_crawlable_url("https://www.hsbianma.com/Code/7307210000.html")
    assert is_crawlable_url("https://zh.wikipedia.org/wiki/协调制度")
    assert not is_crawlable_url("https://example-blog.com/hs")
    assert not is_allowed_url("https://example-blog.com/hs")

    links = build_official_links("不锈钢法兰", ["不锈钢法兰 税则"])
    assert links and all(lk.url.startswith("http") for lk in links)

    planner = Planner()
    plan = planner.plan("不锈钢法兰")
    assert plan.search_queries, "规划应生成检索词"

    deduper = Deduper()
    facts, conflicts = deduper.merge(
        [
            ValidatedFact(
                field="hs_code",
                value="7307210000",
                sources=[
                    SourceRef(
                        title="a",
                        url="https://www.hsbianma.com/Code/7307210000.html",
                        domain="hsbianma.com",
                        source_kind="third_party",
                    )
                ],
                confidence=Confidence.MEDIUM,
            ),
            ValidatedFact(
                field="hs_code",
                value="7307210000",
                sources=[
                    SourceRef(
                        title="b",
                        url="https://www.hsbianma.com/search?keywords=x",
                        domain="hsbianma.com",
                        source_kind="third_party",
                    )
                ],
                confidence=Confidence.MEDIUM,
            ),
            ValidatedFact(
                field="hs_code",
                value="7307910000",
                sources=[
                    SourceRef(
                        title="c",
                        url="https://www.hsbianma.com/Code/7307910000.html",
                        domain="hsbianma.com",
                        source_kind="third_party",
                    )
                ],
                confidence=Confidence.MEDIUM,
            ),
        ]
    )
    assert len(facts) == 2
    assert conflicts and conflicts[0].field == "hs_code"

    article = Writer().write(
        "不锈钢法兰",
        facts=facts,
        conflicts=conflicts,
        clarifying_questions=[],
        retrieval_warnings=["演示告警"],
        official_links=[
            OfficialLink(title="海关总署", url="https://www.customs.gov.cn/", purpose="核对")
        ],
    )
    assert "免责声明" in article.markdown
    assert "官方核对入口" in article.markdown
    assert "7307" in article.markdown
    assert "customs.gov.cn" in article.markdown
    export = article.to_export_dict()
    assert "official_links" in export
    assert "hs_codes" in export

    print("结构自检通过")
    print(f"  version={__version__}")
    print(f"  has_api_key={settings.has_api_key}")
    print(f"  model={settings.dashscope_model}")
    print(f"  official_link_domains={len(OFFICIAL_LINK_ONLY_DOMAINS)}")
    print(f"  crawlable_domains={len(CRAWLABLE_CONTENT_DOMAINS)}")
    print(f"  planner_queries={len(plan.search_queries)}")
    print(f"  official_links_sample={len(links)}")
    print(f"  dedupe_facts={len(facts)} conflicts={len(conflicts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
