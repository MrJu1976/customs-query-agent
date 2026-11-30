"""Streamlit 中文 Web UI：澄清问答 + MD/JSON 展示。"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

import streamlit as st

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from customs_agent.config import CRAWLABLE_CONTENT_DOMAINS, get_settings
from customs_agent.pipeline import CustomsQueryAgent

st.set_page_config(page_title="报关信息查询 Agent", page_icon="🛃", layout="wide")

st.title("报关信息查询 Agent")
st.caption(
    "第三方可爬源摘录 HS/税率/监管等信息 · 官方站只给链接不抓正文 · 冲突并列 · 不臆造"
)

settings = get_settings()

# ---------- session ----------
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "last_error" not in st.session_state:
    st.session_state.last_error = None
if "clarify_answers" not in st.session_state:
    st.session_state.clarify_answers = {}

with st.sidebar:
    st.header("运行状态")
    if settings.has_api_key:
        st.success(f"已配置 DashScope · `{settings.dashscope_model}`")
    else:
        st.warning("未配置 DASHSCOPE_API_KEY：仍可用启发式规划 + HS编码网解析。")
        st.markdown("复制项目内 `.env.example` 为 `.env` 并填入百炼 Key。")
    st.markdown("---")
    st.markdown("**可爬内容源（正文）**")
    for d in sorted({x.lstrip("www.") for x in CRAWLABLE_CONTENT_DOMAINS}):
        st.markdown(f"- `{d}`")
    st.markdown("---")
    st.markdown(
        "**官方站（仅链接）**\n"
        "- customs.gov.cn\n"
        "- singlewindow.cn\n"
        "- gss.mof.gov.cn 等"
    )

st.subheader("1. 输入商品")
product = st.text_input("商品名称 / 描述", placeholder="例如：304 不锈钢对焊法兰 DN50", key="product_input")
extra = st.text_area(
    "补充信息（材质、用途、成分、形态、品牌型号等）",
    height=90,
    key="extra_input",
    help="描述越具体，归类越准。若触发澄清问题，可在下方继续填写。",
)

col1, col2, col3 = st.columns(3)
with col1:
    force = st.checkbox("跳过澄清、强制检索", value=False, key="force_cb")
with col2:
    want_json = st.checkbox("显示 JSON", value=True, key="json_cb")
with col3:
    if st.button("清空结果", key="clear_btn"):
        st.session_state.last_result = None
        st.session_state.last_error = None
        st.session_state.clarify_answers = {}
        st.rerun()

run_clicked = st.button("开始查询", type="primary", disabled=not bool((product or "").strip()))

# ---------- 澄清区（若上次结果需要澄清） ----------
prev = st.session_state.last_result
if prev is not None and prev.skipped_finalize and prev.article.clarifying_questions:
    st.subheader("2. 请回答澄清问题后继续")
    st.info("商品描述偏模糊。填写下方答案后点击「根据澄清继续查询」。")
    answers: list[str] = []
    for i, q in enumerate(prev.article.clarifying_questions):
        ans = st.text_input(q, key=f"clarify_{i}")
        if ans and ans.strip():
            answers.append(f"{q} → {ans.strip()}")
    continue_clicked = st.button("根据澄清继续查询", type="primary", key="continue_btn")
else:
    continue_clicked = False
    answers = []

# ---------- 执行管线 ----------
def _run_agent(prod: str, ctx: str, skip_gate: bool) -> None:
    st.session_state.last_error = None
    try:
        with st.spinner("规划 → 生成官方链接 → 抓取可爬第三方 → 校验去重 → 成文…"):
            agent = CustomsQueryAgent(settings)
            result = agent.run(prod, extra_context=ctx, skip_clarify_gate=skip_gate)
        st.session_state.last_result = result
    except Exception as exc:  # noqa: BLE001
        st.session_state.last_error = f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}"
        st.session_state.last_result = None


if run_clicked:
    _run_agent(product.strip(), extra or "", force)

if continue_clicked:
    merged_extra = (extra or "").strip()
    if answers:
        merged_extra = (merged_extra + "\n" + "\n".join(answers)).strip()
    _run_agent(product.strip(), merged_extra, skip_gate=True)

# ---------- 错误 ----------
if st.session_state.last_error:
    st.error("查询失败，请检查依赖、网络或 API Key。")
    with st.expander("错误详情", expanded=True):
        st.code(st.session_state.last_error)

# ---------- 展示结果 ----------
result = st.session_state.last_result
if result is None:
    st.markdown("---")
    st.markdown(
        "填写商品后点击 **开始查询**。官方站不会被抓取正文，报告中会给出可点击官方网址；"
        "HS/税率等来自第三方可爬源，请务必与官方核对。"
    )
else:
    article = result.article
    st.subheader("3. 查询结果")

    if result.skipped_finalize:
        st.warning("需要先澄清（见上方问答），或勾选「跳过澄清、强制检索」。")
    elif article.not_found:
        st.error(article.not_found_reason or "未找到结构化信息")
    else:
        st.success("已生成报告（第三方摘录 + 官方核对链接）。")

    if article.official_links:
        with st.expander("官方核对入口（可点击，未抓取正文）", expanded=True):
            for lk in article.official_links:
                st.markdown(f"- [{lk.title}]({lk.url}) — {lk.purpose}")

    if article.retrieval_warnings:
        with st.expander("检索告警", expanded=False):
            for w in article.retrieval_warnings:
                st.write(f"- {w}")

    if article.conflicts:
        st.warning("检测到来源冲突，正文已并列展示，未静默择一。")

    tab_md, tab_json, tab_meta = st.tabs(["报告正文 (Markdown)", "JSON 导出", "管线元数据"])
    with tab_md:
        st.markdown(article.markdown)
        st.download_button(
            "下载 Markdown",
            data=article.markdown.encode("utf-8"),
            file_name=f"customs-{(product or 'report').strip()[:20]}.md",
            mime="text/markdown",
            key="dl_md",
        )
    with tab_json:
        payload = article.to_export_dict()
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        if want_json:
            st.code(text, language="json")
        st.download_button(
            "下载 JSON",
            data=text.encode("utf-8"),
            file_name=f"customs-{(product or 'report').strip()[:20]}.json",
            mime="application/json",
            key="dl_json",
        )
    with tab_meta:
        st.json(
            {
                "planner": result.planner.model_dump(),
                "raw_doc_count": len(result.raw_documents),
                "fact_count": len(result.facts),
                "official_link_count": len(result.official_links),
                "skipped_finalize": result.skipped_finalize,
            }
        )
        with st.expander("原始抓取文档状态"):
            for d in result.raw_documents:
                st.write(
                    f"`{d.status}` · `{d.source_kind}` · {d.url} · {d.error or ''}"
                )
