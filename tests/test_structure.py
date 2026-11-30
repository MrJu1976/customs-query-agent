"""无 API Key 的结构与规则自测。"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT))

from customs_agent.cli import run_structure_check
from customs_agent.validator.domain_allowlist import (
    is_crawlable_url,
    is_official_link_only_url,
)
from customs_agent.deduper.deduper import Deduper
from customs_agent.models.schemas import Confidence, SourceRef, ValidatedFact
from customs_agent.validator.hsbianma_parser import parse_hsbianma_text


def test_domain_policy():
    assert is_official_link_only_url("https://www.customs.gov.cn/path")
    assert is_official_link_only_url("https://china.singlewindow.cn/")
    assert not is_crawlable_url("https://www.customs.gov.cn/path")
    assert is_crawlable_url("https://www.hsbianma.com/Code/1.html")
    assert is_crawlable_url("https://zh.wikipedia.org/wiki/协调制度")
    assert not is_crawlable_url("https://www.baidu.com/s?wd=hs")


def test_hsbianma_parser():
    sample = """
    商品编码 7307210000
    商品名称 不锈钢制法兰
    最惠国税率 8%
    进口普通税率 20%
    监管条件 4,x
    申报要素
    0 品牌类型
    1 出口享惠情况
    2 用途
    监管条件
    出口许可证
    """
    src = SourceRef(
        title="t",
        url="https://www.hsbianma.com/Code/7307210000.html",
        domain="hsbianma.com",
        source_kind="third_party",
    )
    facts = parse_hsbianma_text(sample, src)
    fields = {f.field for f in facts}
    assert "hs_code" in fields
    assert "tariff" in fields


def test_dedupe_conflict():
    facts, conflicts = Deduper().merge(
        [
            ValidatedFact(
                field="tariff",
                value="最惠国 5%",
                sources=[
                    SourceRef(
                        title="a",
                        url="https://www.hsbianma.com/a",
                        domain="hsbianma.com",
                    )
                ],
                confidence=Confidence.MEDIUM,
            ),
            ValidatedFact(
                field="tariff",
                value="最惠国 8%",
                sources=[
                    SourceRef(
                        title="b",
                        url="https://www.hsbianma.com/b",
                        domain="hsbianma.com",
                    )
                ],
                confidence=Confidence.MEDIUM,
            ),
        ]
    )
    assert len(facts) == 2
    assert len(conflicts) == 1


def test_structure_check():
    assert run_structure_check() == 0


if __name__ == "__main__":
    test_domain_policy()
    test_hsbianma_parser()
    test_dedupe_conflict()
    test_structure_check()
    print("tests ok")
