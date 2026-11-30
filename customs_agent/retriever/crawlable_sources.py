"""可爬取第三方信息源模板（稳定公开页）。

注意：下列站点内容**不是**海关正式裁定，仅作交叉参考材料。
"""

from __future__ import annotations

from urllib.parse import quote

# 名称 → 构造搜索/专题 URL
CRAWL_SOURCE_CATALOG: tuple[dict[str, str], ...] = (
    {
        "name": "HS编码网 (hsbianma.com)",
        "domain": "hsbianma.com",
        "note": "国内常用第三方税则编码查询站，含监管条件/税率/申报要素摘录",
    },
    {
        "name": "维基百科 · 协调制度",
        "domain": "zh.wikipedia.org",
        "note": "HS 协调制度背景说明（一般不含具体中国监管证件）",
    },
    {
        "name": "Wikipedia · Harmonized System",
        "domain": "en.wikipedia.org",
        "note": "国际 HS 制度介绍",
    },
    {
        "name": "世界海关组织 WCO · Nomenclature",
        "domain": "wcoomd.org",
        "note": "国际 HS 工具与说明（非中国税率）",
    },
    {
        "name": "美国 ITC · HTS",
        "domain": "hts.usitc.gov",
        "note": "美国协调关税税则公开站（编号体系相关，税率地区不同）",
    },
)


def build_crawl_urls(product_name: str) -> list[dict[str, str]]:
    """根据商品名生成待抓取 URL 列表。"""
    name = (product_name or "").strip()
    if not name:
        return []
    q = quote(name)
    q_en = quote(name)  # 英文站仍用原词；无翻译时可能命中弱
    return [
        {
            "name": "HS编码网搜索",
            "url": f"https://www.hsbianma.com/search?keywords={q}",
            "domain": "hsbianma.com",
            "kind": "search",
        },
        {
            "name": "维基百科·协调制度",
            "url": "https://zh.wikipedia.org/wiki/协调制度",
            "domain": "zh.wikipedia.org",
            "kind": "background",
        },
        {
            "name": "Wikipedia·Harmonized System",
            "url": "https://en.wikipedia.org/wiki/Harmonized_System",
            "domain": "en.wikipedia.org",
            "kind": "background",
        },
        {
            "name": "WCO Nomenclature tools",
            "url": "https://www.wcoomd.org/en/topics/nomenclature/instrument-and-tools.aspx",
            "domain": "wcoomd.org",
            "kind": "background",
        },
        {
            "name": "USITC HTS",
            "url": "https://hts.usitc.gov/",
            "domain": "hts.usitc.gov",
            "kind": "background",
        },
    ]
