---
name: mineru-ocr
description: MinerU OCR Skill — 使用 MinerU 云端 API 对 PDF 或图片文件进行 OCR 识别，输出 Markdown 格式的解析结果，支持表格、公式识别。
license: MITNC-1.0
---

# MinerU OCR Skill

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中的 `uv run --no-project` 是零配置兜底。直接调用脚本时请把这两个占位符替换为实际绝对路径（或先 export），不要硬编码 `~/.claude`。

使用 MinerU 云端 API 对 PDF 或图片文件进行 OCR 识别，输出 Markdown 格式的解析结果。

<!-- preflight-contract:v1 -->
## Mandatory preflight contract（开工前必跑，唯一检测入口）

执行任何 OCR **业务命令前**，必须先运行本 skill 的 preflight——它是**唯一合法**的环境/依赖/secret 检测入口（确定性、只读、无副作用；不调 MinerU、不落盘）：

```powershell
uv run --no-project python "${SKILL_DIR}/scripts/preflight.py" --json-only
```

**不得自行**：读/打印/搜索 `MINERU_API_KEY`；打开 `.env` 判断 key 在否；查注册表 secret；`echo $env:MINERU_API_KEY` / `Get-ChildItem Env:`；用 `os.getenv()` / `Test-Path .env` / `python -c "import requests"` 代替 preflight；枚举 / 挑选 / 验证 Python 解释器 / conda 环境；因用户口头"已配置"而跳过 preflight；preflight 返回 `unavailable` 后继续自探。

**只依据 preflight JSON 决策**（字段/CLI 见 [schemas/preflight.schema.json](schemas/preflight.schema.json) 与 [权威契约](../shared/references/preflight-contract.md)）：
- `status=available`（`capabilities.ocr=true`）→ 用 `runtime.resolved_command_prefix` 拼 OCR 命令跑（见下）。
- `status=unavailable` → **不再探测 key**；`blocking` 指出缺口（缺 token → `who:user` 按 [SETUP.md](SETUP.md) 引导；缺 requests → `who:agent`，**先征得用户同意**再装）；上层需要时按预定 fallback 处理并记进 run-manifest。
- `status=error`（或 `--strict` 退出 2）→ 标配置故障、**别**当成"key 缺失"、不自探；仅当 preflight 本身坏了才走 [references/manual-recovery.md](references/manual-recovery.md)（人类逃生通道，agent 正常运行不用）。

Secret 只报 `{present, source}`，绝不出明文/掩码/`.env` 内容。

## 使用方式

用户调用此 skill 时，指定要 OCR 的文件路径。如果用户未指定文件，则在当前工作区查找 PDF 文件供用户选择。

## 运行 OCR

preflight 返回 `status=available` 后，用它给出的 `runtime.resolved_command_prefix` 拼命令——**不要**自行挑解释器。典型（有 uv，规范形态）：

```powershell
uv run --no-project --with requests python "<skill_dir>\ocr.py" "<文件路径>"
```

其中 `<skill_dir>` 为当前 skill 安装目录（`SKILL.md` 所在目录），`ocr.py` 在其根；命令前缀取自 preflight 的 `runtime.resolved_command_prefix`（无 uv 时它会给一个装了 requests 的解释器路径）。缺 uv/requests 或缺 token 的处置见上「Mandatory preflight contract」；手工排查见 [references/manual-recovery.md](references/manual-recovery.md)。

常用参数：
- `--output <path>` — 输出路径，每份文件会解压到独立子文件夹 `<parent>/<basename>/`
- `--language ch` — 文档语言（默认中文）
- `--timeout 600` — 超时秒数（默认 600）
- `--page-range "1-10"` — 指定页面范围
- `--no-table` — 禁用表格识别
- `--no-formula` — 禁用公式识别

### 输出结构

指定 `--output "References/ocr/PaperName.md"` 时，结果解压到独立文件夹：

```
References/ocr/PaperName/
├── PaperName.md
└── images/
    └── ...
```

## API 说明

使用 MinerU 云端 API v4（`https://mineru.net/api/v4`），需要 Bearer Token 认证。

### 工作流程

1. 从 `MINERU_API_KEY` 环境变量或 `.env` 文件读取 Token
2. 调用 `POST /api/v4/file-urls/batch` 获取签名上传 URL 和 batch_id
3. 用 `PUT` 方法将文件上传到签名 URL
4. 轮询 `GET /api/v4/extract-results/batch/{batch_id}` 查询任务状态
5. 任务完成后下载 `full_zip_url`，从中提取 `full.md`

### 关键参数

| 参数 | 说明 |
|------|------|
| `is_ocr` | **必须设为 `true`** 以启用 OCR |
| `model_version` | `vlm`（推荐）或 `pipeline` |
| `language` | `ch`（中文）、`en`（英文）等 |
| `enable_table` | 表格识别，默认 true |
| `enable_formula` | 公式识别，默认 true |

### 任务状态

- `waiting-file` — 等待文件上传
- `pending` — 排队中
- `running` — 解析中（含 `extract_progress` 进度信息）
- `converting` — 格式转换中
- `done` — 完成，返回 `full_zip_url`
- `failed` — 失败，返回 `err_msg`
