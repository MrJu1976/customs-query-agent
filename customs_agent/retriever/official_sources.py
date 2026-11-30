"""官方入口：只生成可点击链接，不发起正文抓取。"""

from __future__ import annotations

from urllib.parse import quote

from customs_agent.models.schemas import OfficialLink


def build_official_links(product_name: str, queries: list[str] | None = None) -> list[OfficialLink]:
    """为用户生成海关总署 / 单一窗口 / 税则公告等核对入口。"""
    name = (product_name or "").strip() or "商品"
    q = quote(name)
    q_full = quote(f"{name} 税则 HS")
    links: list[OfficialLink] = [
        OfficialLink(
            title="海关总署 — 首页",
            url="https://www.customs.gov.cn/",
            purpose="进入海关总署门户，查阅最新公告与政策",
        ),
        OfficialLink(
            title="海关总署 — 站内搜索（商品关键词）",
            url=f"https://www.customs.gov.cn/customs/search/pcRender.html?pageId=478859&q={q}",
            purpose="用商品名在海关总署站内检索法规/公告",
        ),
        OfficialLink(
            title="海关总署 — 政策法规栏目",
            url="https://www.customs.gov.cn/customs/302249/302266/index.html",
            purpose="浏览政策法规与规范性文件",
        ),
        OfficialLink(
            title="中国国际贸易单一窗口 — 门户",
            url="https://www.singlewindow.cn/",
            purpose="单一窗口业务办理与公开信息入口（请登录后使用正式查询）",
        ),
        OfficialLink(
            title="中国国际贸易单一窗口 — 标准版入口",
            url="https://www.singlewindow.cn/swProxy/deskteamapp/sw/desk/indexFrame",
            purpose="单一窗口业务桌面（需实名登录）",
        ),
        OfficialLink(
            title="财政部税政司 — 关税/税则相关公开信息",
            url="https://gss.mof.gov.cn/",
            purpose="查阅税则调整、暂定税率等财政税政公告",
        ),
        OfficialLink(
            title="商务部 — 首页（进出口管理相关公开信息）",
            url="https://www.mofcom.gov.cn/",
            purpose="进出口许可、贸易管理公开信息入口",
        ),
    ]
    # 附加基于规划 query 的海关搜索链接（仍不抓取）
    for extra in (queries or [])[:2]:
        eq = quote(extra)
        links.append(
            OfficialLink(
                title=f"海关总署搜索 — {extra[:40]}",
                url=f"https://www.customs.gov.cn/customs/search/pcRender.html?pageId=478859&q={eq}",
                purpose="按规划检索词打开海关总署搜索结果页，供人工核对",
            )
        )
    # 去重保序
    seen: set[str] = set()
    out: list[OfficialLink] = []
    for lk in links:
        if lk.url in seen:
            continue
        seen.add(lk.url)
        out.append(lk)
    _ = q_full
    return out
