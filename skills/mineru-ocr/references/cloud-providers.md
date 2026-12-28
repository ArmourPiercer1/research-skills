# 云端 OCR 服务目录

给"文档可以出本机、但不想装显卡环境"的场景。**本 skill 只内置了 MinerU 云端适配器**
（`--backend mineru-cloud`，adapter=`builtin`）；其余家是"目录 + 配方"（adapter=`manual`），
`--backend` 选到它们会明确告诉你"不代跑"，并打印安装与请求形态。

选云端前先问一句：**这批文档允许上送第三方吗？** 不允许就直接
`python scripts/recommend.py --privacy local`，别在这里纠结价格。

| 服务 | 公式 | 表格 | 输出 | 计费 | 合规/隐私 | 本 skill 代跑 |
|---|---|---|---|---|---|---|
| **MinerU 云端 v4** | LaTeX | HTML 表 | MD + 图片 + ZIP | 免费额度 + 付费 | 境内（上海AI实验室） | ✅ |
| **Mistral Document AI** | LaTeX | Markdown 表 | MD + 每页 bbox | 按页，便宜 | 欧盟/美国 | ✗ 配方 |
| **Mathpix** | **最强** | Markdown 表 | LaTeX/MD + bbox | 按页，**贵** | 美国 | ✗ 配方 |
| **Azure Document Intelligence** | LaTeX | Markdown 表 | MD/JSON + 坐标 | 按页 | 可选区域/企业合规 | ✗ 配方 |
| **Google Document AI** | 弱 | JSON | JSON + 坐标 | 按页（有免费额度） | GCP 区域 | ✗ 配方 |
| **LlamaParse** | 一般 | Markdown 表 | MD + 图片 | 按 credit | 美国 | ✗ 配方 |

## MinerU 云端（默认，已内置）

- **要什么**：`MINERU_API_KEY`（[mineru.net](https://mineru.net/apiManage/docs) 申请）+ `requests`。
- **怎么跑**：`python ocr.py paper.pdf --backend mineru-cloud`；参数 `--language ch|en|…`、
  `--page-range 1-10`、`--no-table`、`--no-formula`。
- **能力**：`model_version=vlm`（推荐）或 `pipeline`；公式→LaTeX、表格→HTML 表、抽图；
  轮询有 `extract_progress`（已解析/总页数）。
- **坑**：① 免费额度与并发以账户页为准，不要按博客里的旧数字承诺；② 大文件先分页传，超时时间给够；
  ③ 服务端模型会滚动升级，同一篇论文隔月跑结果可能不同——要可复现就走本地固定版本。
- **隐私**：文件上传到第三方。综述里若有 embargo/未发表数据，走本地。

## Mistral Document AI

- **要什么**：`MISTRAL_API_KEY`。接口 `POST https://api.mistral.ai/v1/ocr`，`model="mistral-ocr-latest"`，
  文档以 base64 或 URL 传入。
- **给什么**：`pages[].markdown`（整页正文 + 公式 LaTeX + 表格 Markdown）与 `pages[].dimensions`/图片框，
  适合"要把每页内容映射回原文位置"的引用场景。
- **什么时候选它**：要每页 bbox、要多语种、按页计费价格敏感，且不需要中英混排的最优解。
- 官方文档：<https://docs.mistral.ai/capabilities/document_ai/basic_ocr/>

## Mathpix

- **要什么**：`MATHPIX_APP_ID` + `MATHPIX_APP_KEY`（请求头 `app_id` / `app_key`）。
- **给什么**：`POST /v3/pdf` 提交 → 轮询 → 取 `.mmd`（Markdown+LaTeX）或 `.tex.zip`；也支持单图 `POST /v3/text`。
- **什么时候选它**：公式是成败关键（数学/物理/化学），且预算允许。**它是这份清单里单价最高的**，
  整库跑之前先拿 5 页试样算钱。
- 官方文档：<https://docs.mathpix.com/>

## Azure AI Document Intelligence

- **要什么**：`AZURE_DOC_INTELLIGENCE_ENDPOINT` + `AZURE_DOC_INTELLIGENCE_KEY`；模型 `prebuilt-layout`，
  请求里指定 `outputContentFormat=markdown` 才出 Markdown。
- **给什么**：段落/表格（Markdown 表）/公式（LaTeX）/选区坐标，`analyze` 是异步的（提交拿 operation-location 再轮询）。
- **什么时候选它**：企业合规与区域驻留是硬要求，或已经在 Azure 生态里。
- 官方文档：<https://learn.microsoft.com/azure/ai-services/document-intelligence/>

## Google Document AI

- **要什么**：`GOOGLE_APPLICATION_CREDENTIALS`（服务账号 JSON 的**绝对路径**）+ `DOCUMENT_AI_PROJECT_ID`
  + `DOCUMENT_AI_LOCATION` + `DOCUMENT_AI_PROCESSOR_ID`。
- **给什么**：Layout Parser 出结构化 document（段落/表格/列表），Enterprise OCR 出文本+坐标。**不直接产 Markdown**，要自己转。
- **什么时候选它**：已经在 GCP、要大规模稳定跑、版式以报告/表单为主。公式不是它的强项。
- 官方文档：<https://cloud.google.com/document-ai/docs>

## LlamaParse

- **要什么**：`LLAMA_CLOUD_API_KEY`。上传 → 轮询 job → 下载结果；`mode` 可选快速解析或 agentic。
- **给什么**：Markdown（含表格），面向 RAG 入库；复杂版式容错好。
- **什么时候选它**：目标是"进向量库/知识库"，而不是"逐句可引用的学术精读"。
- 官方文档：<https://docs.cloud.llamaindex.ai/llamaparse/>

## 其它（本次未核实，选前自己读官方文档）

- **百度智能云 / 千帆**：有 PaddleOCR-VL 的托管服务形态，若你要"百度模型 + 免运维"，值得先查它；
  但**本仓库未核实其接口与计费**，所以没有写进 `catalog.json`。
- **阿里云文档智能 / 腾讯云 OCR**：国内合规场景的常见选择，同样未核实，按需自查。
- **OpenAI / Gemini 通用多模态**：能读图，但**不是文档解析器**——没有版面、没有稳定的公式/表格结构，
  长文档成本也高。只适合"就这一张截图"的临时场景。

## 云端 vs 本地：一句话决策

- **文档不能外传 / 要可复现固定版本 / 数据量大到按页计费肉疼** → 本地（[local-models.md](local-models.md)）。
- **偶尔几十页、机器没显卡、要立刻出结果** → 云端（首选 `mineru-cloud`）。
- **两条都要**：用 `--backend` 显式切换，并让 `_ocr.json` 记下每次用的是哪条——综述的每个引用都该能说清它是怎么变成文字的。
