"""配置：从环境变量 / .env 加载，密钥不硬编码。

检索策略（重要）：
- 海关总署 / 单一窗口等「官方反爬站」→ 只生成可点击链接，绝不抓取正文。
- HS/税率/监管等内容 → 仅从可爬取第三方白名单抓取，并在文中标明非官方、需与官方核对。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT / ".env")
load_dotenv()


# ---------- 官方站：仅出链、禁止抓取正文 ----------
OFFICIAL_LINK_ONLY_DOMAINS: tuple[str, ...] = (
    "customs.gov.cn",
    "www.customs.gov.cn",
    "online.customs.gov.cn",
    "singlewindow.cn",
    "www.singlewindow.cn",
    "china.singlewindow.cn",
    "swapp.singlewindow.cn",
    "gss.mof.gov.cn",  # 财政部税政司公告入口（反爬常见，仅出链）
    "www.mof.gov.cn",
    "mof.gov.cn",
    "mofcom.gov.cn",
    "www.mofcom.gov.cn",
    "tax.gov.cn",
    "www.tax.gov.cn",
)


# ---------- 可爬取第三方内容源（抓取正文用） ----------
# 均为公开可访问页；内容非海关正式裁定，报告中必须标注。
CRAWLABLE_CONTENT_DOMAINS: tuple[str, ...] = (
    "hsbianma.com",
    "www.hsbianma.com",
    "zh.wikipedia.org",
    "en.wikipedia.org",
    "wcoomd.org",
    "www.wcoomd.org",
    "hts.usitc.gov",
)


# Validator / URL 校验：链接类官方 + 可爬第三方均允许出现在结果中
ALLOWED_DOMAINS: tuple[str, ...] = tuple(
    dict.fromkeys([*OFFICIAL_LINK_ONLY_DOMAINS, *CRAWLABLE_CONTENT_DOMAINS])
)


@dataclass
class Settings:
    """运行时配置。"""

    dashscope_api_key: str = field(default_factory=lambda: os.getenv("DASHSCOPE_API_KEY", "").strip())
    dashscope_model: str = field(
        default_factory=lambda: os.getenv("DASHSCOPE_MODEL", "qwen-plus").strip() or "qwen-plus"
    )
    http_timeout: float = field(
        default_factory=lambda: float(os.getenv("HTTP_TIMEOUT", "30") or "30")
    )
    enable_playwright: bool = field(
        default_factory=lambda: os.getenv("ENABLE_PLAYWRIGHT", "false").lower() in ("1", "true", "yes")
    )
    max_detail_pages: int = field(
        default_factory=lambda: int(os.getenv("MAX_DETAIL_PAGES", "4") or "4")
    )
    official_link_only_domains: tuple[str, ...] = OFFICIAL_LINK_ONLY_DOMAINS
    crawlable_domains: tuple[str, ...] = CRAWLABLE_CONTENT_DOMAINS
    allowed_domains: tuple[str, ...] = ALLOWED_DOMAINS
    user_agent: str = (
        "CustomsQueryAgent/0.2 (+research; respectful; no official-site scrape)"
    )

    @property
    def has_api_key(self) -> bool:
        return bool(self.dashscope_api_key)


def get_settings() -> Settings:
    return Settings()
