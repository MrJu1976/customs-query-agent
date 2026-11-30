# 报关信息查询 Agent

根据商品名称，从**可爬取第三方公开源**摘录 HS/监管/税率/申报要素等信息，并给出**海关总署 / 单一窗口等官方可点击链接**供人工核对。冲突并列、不臆造。

## 检索策略（重要）

| 类型 | 行为 |
|------|------|
| 海关总署、单一窗口、财政税政等官方站 | **不抓取正文**，报告中只给出可点击具体网址 |
| 可爬第三方（见下表） | 抓取公开页，提取结构化字段，**文中标注非官方、需核对** |

### 可爬内容源（正文白名单）

- `hsbianma.com` — HS编码网（搜索 + 编码详情）
- `zh.wikipedia.org` / `en.wikipedia.org` — 协调制度背景
- `wcoomd.org` — 世界海关组织 HS 工具说明
- `hts.usitc.gov` — 美国 ITC 公开 HTS（编号体系参考，税率地区不同）

### 官方仅出链域名

- `customs.gov.cn`、`singlewindow.cn`
- `gss.mof.gov.cn` / `mof.gov.cn`、`mofcom.gov.cn`、`tax.gov.cn`

## 硬性规则

1. 官方反爬站不抓正文，只给链接。
2. 正文材料来自可爬第三方，必须标注非官方。
3. 来源冲突并列，不静默择一。
4. 查无则明确说明；不臆造 HS/税率。
5. 描述模糊先澄清。
6. 文末固定免责声明；支持 Markdown + JSON。

## 架构

```
Planner → Retriever → Validator → Deduper → Writer
 规划/澄清   官方出链      可爬白名单     合并溯源     固定结构
            第三方抓取     剔除非白名单   冲突并列     MD + JSON
```

## 环境变量

```bash
cp .env.example .env
```

| 变量 | 必填 | 说明 |
|------|------|------|
| `DASHSCOPE_API_KEY` | 推荐 | 百炼 API Key（无 Key 时 HS编码网启发式解析仍可用） |
| `DASHSCOPE_MODEL` | 否 | 默认 `qwen-plus` |
| `HTTP_TIMEOUT` | 否 | 默认 `30` |
| `MAX_DETAIL_PAGES` | 否 | 第三方详情页跟进上限，默认 `4` |
| `ENABLE_PLAYWRIGHT` | 否 | 预留，默认 `false`；官方站仍禁止抓取 |

## 安装与运行

```bash
cd /cursor/stores/self/docs/customs-query-agent
pip install -r requirements.txt
```

### 结构自检（无需 API Key）

```bash
python main.py --check
python -m customs_agent --check
python tests/test_structure.py
```

### CLI

```bash
python main.py "304不锈钢对焊法兰" --extra "材质304，管道连接" --force
python main.py "棉质T恤" --json out.json --md out.md --force
```

### Web UI（Streamlit）

```bash
cd /cursor/stores/self/docs/customs-query-agent
streamlit run app/streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

浏览器打开 `http://127.0.0.1:8501`。支持澄清问答、错误提示、Markdown/JSON 下载。

## 输出结构

1. 商品概述  
2. **官方核对入口（仅链接，未抓取）**  
3. HS/税则号列（第三方摘录）  
4. 监管条件（第三方摘录）  
5. 关税税率（第三方摘录）  
6. 申报要素（第三方摘录）  
7. 所需单证（第三方摘录）  
8. 来源冲突说明  
9. 第三方信息来源  
10. 免责声明  

JSON 含 `official_links`、`hs_codes`、`conflicts`、`markdown` 等字段。

## 已知限制

- 第三方数据可能滞后或有误，**必须以官方为准**。
- 可爬源也可能偶发 403/超时；系统会写入检索告警并降级，不臆造填补。
- 无 API Key 时主要依赖 HS编码网页面解析 + 启发式规划。
- 不能替代海关预裁定或持证报关行意见。
