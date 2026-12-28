---
name: mineru-ocr
description: 把本地 PDF 或图片 OCR 成 Markdown——云端 API（MinerU）与本机模型（MinerU 本地档 / PaddleOCR-VL / PP-StructureV3 / Marker 等）二选一，按本机显存内存自动推荐并用 `--backend` 分发；支持表格转 HTML、公式转 LaTeX、图片抽取。Use when OCR'ing a PDF or scanned page to Markdown for a literature pipeline, when the user asks which OCR model fits their hardware, or when MinerU/PaddleOCR/VLM OCR needs to run offline with no API key.
license: MITNC-1.0
---

# mineru-ocr — PDF/图片 → Markdown（云端或本地）

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中 `uv run --no-project` 是零配置兜底。直接调用脚本时请把占位符替换为实际绝对路径，不要硬编码 `~/.claude`。

一个入口，多种后端。默认行为与旧版一致（MinerU 云端 API → `<stem>_ocr/<stem>.md` + `images/`），新增的是**本机模型**与被证成的**选型建议**：

| 你想要 | 用 |
|---|---|
| 什么都不装，马上出结果 | `--backend mineru-cloud`（要 `MINERU_API_KEY`） |
| 文档不能出本机 | `--privacy local` 选本地方案 |
| 不知道本机适合哪个 | `python scripts/recommend.py` |
| 看现在能跑什么 | `python ocr.py --list` |

本仓库**不含**下载器；文件由使用者自备，本 skill 只把本地文件转成 Markdown。

<!-- preflight-contract:v1 -->
## Mandatory preflight contract（开工前必跑，唯一检测入口）

执行任何 OCR **业务命令前**，必须先运行本 skill 的 preflight——它是**唯一合法**的环境/依赖/secret 检测入口（确定性、只读、无副作用；不调任何 OCR 服务、不落盘）：

```powershell
uv run --no-project python "${SKILL_DIR}/scripts/preflight.py" --json-only
```

**不得自行**：读/打印/搜索 `MINERU_API_KEY` 或任何云端 key；打开 `.env` 判断 key 在否；查注册表 secret；`echo $env:MINERU_API_KEY` / `Get-ChildItem Env:`；用 `os.getenv()` / `Test-Path .env` / `python -c "import requests"` 代替 preflight；枚举 / 挑选 / 验证 Python 解释器 / conda 环境；因用户口头"已配置"而跳过 preflight；preflight 返回 `unavailable` 后继续自探。

**只依据 preflight JSON 决策**（字段/CLI 见 [schemas/preflight.schema.json](schemas/preflight.schema.json) 与 [权威契约](../shared/references/preflight-contract.md)）。自本 skill 支持本地后端起，能力是分层的：

| 字段 | 含义 | 该怎么做 |
|---|---|---|
| `capabilities.ocr=true` | **任一路径**可用（云端或本地） | 按下面的「先问用户要哪条路」选后端跑 |
| `capabilities.ocr_cloud=true` | MinerU 云端可用（key + requests） | 可直接 `--backend mineru-cloud` |
| `capabilities.ocr_local=true` | 至少一个本地 OCR CLI 在场 | `ocr.py --list` 看具体哪个，或 `--backend auto` |
| `status=unavailable` | 两条路都没有 | **停止探测**；`blocking` 指缺口，`who:user` 按 [SETUP.md](SETUP.md) 引导；先跑 `scripts/recommend.py` 给用户选项 |
| `status=error`（或 `--strict` 退出 2） | preflight 自身故障 | 标配置故障、**别**当成"key 缺失"；走 [references/manual-recovery.md](references/manual-recovery.md) |

Secret 只报 `{present, source}`，绝不出明文/掩码/`.env` 内容。需要单独卡云端时用 `--strict --capability ocr_cloud`（退出 1 = 云端不可用，本地可能仍可用）。

## 先问用户要哪条路（只在需要决策时问）

`capabilities.ocr_cloud` 与 `ocr_local` 都可用、或都不可用时，**不要替用户拍板花钱或装几个 GB 的权重**。先跑：

```powershell
python "${SKILL_DIR}/scripts/recommend.py" --task paper            # 或 --privacy local
```

把返回的前 2–3 个方案（`display_name` + 一句 `reasons` + 显存/内存门槛 + 是否已装）摆给用户，让他选一个。用户明确说过"只用本地 / 不用云端 / 随便"的，按他的意思直接走，不必再问。

- 用户选**云端**：按 [references/cloud-providers.md](references/cloud-providers.md) 确认 key 配好（仍由 preflight 判定），再 `--backend mineru-cloud`。
- 用户选**本地**：给出该后端 `install` 命令让他自己装（**先征得同意**，别直接 pip install 进任意环境），装完重跑 preflight，`--backend <id>`。
- 用户只关心"哪种最准/最省"：读 [references/local-models.md](references/local-models.md) 的对比表，按文档类型（论文/扫描件/公式/表格/多语种/手写）回答。

## 运行 OCR

preflight 给出 `runtime.resolved_command_prefix` 后，用它拼命令——**不要**自行挑解释器：

```powershell
uv run --no-project --with requests python "${SKILL_DIR}/ocr.py" "<文件路径>" --backend mineru-cloud
```

`--backend auto`（默认）= 有云端 key 走 `mineru-cloud`（保持旧行为），否则按 `mineru-local-vlm → paddleocr-vl → mineru-local-basic → ppstructurev3 → marker` 挑第一个装好的；都没有就报错并提示跑 `--recommend`。

常用参数：

| 参数 | 说明 |
|---|---|
| `--backend <id>` | `auto` / `mineru-cloud` / `paddleocr-vl` / `mineru-local-vlm` / … （`--list` 看全量） |
| `--output <path>` | 输出 Markdown 路径；结果写入同名子文件夹 `<parent>/<basename>/` |
| `--task <type>` / `--privacy <p>` | 配合 `--recommend`：文档类型、是否允许出本机 |
| `--dry-run` | 只打印将要执行的命令，不真跑（本地后端） |
| `--language ch` | 文档语言（云端后端用） |
| `--timeout 600` | 云端轮询超时秒数 |
| `--run-timeout 3600` | 本地后端单次推理超时秒数 |
| `--page-range "1-10"` | 页面范围（云端） |
| `--no-table` / `--no-formula` | 关掉表格 / 公式（云端） |

### 输出结构

`--output "References/ocr/PaperName.md"` 时：

```
References/ocr/PaperName/
├── PaperName.md     # Markdown，公式 $...$，表格 HTML 表
├── images/          # 抽出的图（相对链接指向这里）
└── _ocr.json        # 运行记录：后端、命令、耗时、模型目录版本、许可
```

`_ocr.json` 是给上游（evidence-extraction / lit-review 的 run manifest）留的证据：哪条路径、哪个后端、什么时候、什么许可。云端与本地产出的目录结构一致，下游不必分支。

## 后端清单

完整字段（显存/内存/磁盘门槛、权重来源、推理栈、许可、基准证据）在 [scripts/catalog.json](scripts/catalog.json)，人类可读版在：

- [references/local-models.md](references/local-models.md) — 本机模型：MinerU 本地档、PaddleOCR-VL、PP-StructureV3、DeepSeek-OCR、dots.ocr、olmOCR-2、Granite-Docling、Marker，含**MinerU 本地推理到底要什么**与**百度系怎么选**
- [references/cloud-providers.md](references/cloud-providers.md) — 云端：MinerU、Mistral、Mathpix、Azure、Google、LlamaParse

三种 adapter，决定这 skill 能不能替你把活干完：

- `builtin` — 本文件内实现（MinerU 云端 API v4）。
- `cli` — 调用厂商 CLI 并把产物**归一化**到 `<dir>/<name>.md` + `images/`（MinerU 本地、PaddleOCR、Marker）。
- `manual` — **只给配方不代跑**（vLLM 类：DeepSeek-OCR / dots.ocr / olmOCR）。`--backend` 选到它时退出码 3 并打印安装与请求样例，不会假装成功。

## API 说明（MinerU 云端 v4）

`https://mineru.net/api/v4`，Bearer Token 认证。流程：`POST /file-urls/batch` 拿签名上传 URL 与 `batch_id` → `PUT` 上传 → 轮询 `GET /extract-results/batch/{batch_id}` → 下载 `full_zip_url` 取 `full.md`。

关键参数：`is_ocr=true`（必须）、`model_version=vlm|pipeline`、`language`、`enable_table`、`enable_formula`。状态：`waiting-file` / `pending` / `running`（带 `extract_progress`）/ `converting` / `done` / `failed`。

## 出问题先看

- 退出码 `1`：文件不存在 / 云端解析失败 / 本地后端报错（stderr 尾部已打印）。
- 退出码 `2`：`--backend` 名字不认识，或 `catalog.json` 自检不过。
- 退出码 `3`：选到了 `manual` 后端（本 skill 不代跑）。
- 退出码 `4`：本地 CLI 没装（会打印该后端的 `install` 命令）。
- 云端 401/403：key 无效或额度用尽——回到 preflight，不要自己猜。
- 其他异常：preflight 本身坏了才走 [references/manual-recovery.md](references/manual-recovery.md)（人类逃生通道，agent 正常运行不用）。
