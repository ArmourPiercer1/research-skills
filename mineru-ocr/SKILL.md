---
name: mineru-ocr
description: MinerU OCR Skill — 使用 MinerU 云端 API 对 PDF 或图片文件进行 OCR 识别，输出 Markdown 格式的解析结果，支持表格、公式识别。
---

# MinerU OCR Skill

使用 MinerU 云端 API 对 PDF 或图片文件进行 OCR 识别，输出 Markdown 格式的解析结果。

## 环境自检与配置（开工前先跑）

用**你选定的 Python 解释器**跑一次确定性、只读的自检（不依赖 uv；`uv run` 只是等价快捷方式，不调用 MinerU）：

```powershell
python "${CLAUDE_SKILL_DIR}/check_env.py"   # 或 py -3.12 …，或任意解释器
```

它只读地查：解释器版本、`MINERU_API_KEY` 在否（掩码，**不打印明文**）、当前解释器能否 import requests；输出清单 + 最后一行 JSON。`who:agent`（装 requests）**先征得用户同意再代做**；`who:user`（拿 MinerU token）按 [SETUP.md](SETUP.md) 引导。有 `blocking` 未清即先配好再跑 OCR。下面「运行脚本」里的环境阶梯可作为无自检时的手动兜底。

## 使用方式

用户调用此 skill 时，指定要 OCR 的文件路径。如果用户未指定文件，则在当前工作区查找 PDF 文件供用户选择。

当用户提供 `.env` 文件中的 API key 时，直接读取并运行 OCR。

## 运行脚本

### 1. 检测 Python 环境

按以下阶梯式流程检查：

**第一优先：工作区 `.venv`**

```powershell
if (Test-Path .venv\Scripts\python.exe) { Write-Host ".venv\Scripts\python.exe" }
```

若存在，**直接使用**，无需确认。跳过后面的步骤。

**第二优先：conda 与系统 Python**（仅在无 `.venv` 时执行）

```powershell
# 查找 conda 环境
if (Get-Command conda -ErrorAction SilentlyContinue) {
    conda info --envs
}
# 查找系统 Python
Get-Command python -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
Get-Command python3 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
```

环境选择规则：
- 收集所有可用的 Python 解释器路径（conda 环境 + 系统 Python）
- 在选项末尾**始终增加一项：「使用 uv 创建 .venv」**，命令：`uv venv .venv && uv pip install requests`
- **列出所有选项，要求用户确认使用哪一个**
- 若无 conda 也无系统 Python 且无 uv，提示用户安装 Python 或 uv

### 2. 确保依赖

在选定的 Python 环境中检查并安装 `requests`，**优先使用 `uv`**：

```powershell
# 检查依赖
<python> -c "import requests" 2>&1
if ($LASTEXITCODE -ne 0) {
    # 优先使用 uv pip
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv pip install requests
    } else {
        <python> -m pip install requests
    }
}
```

### 3. 运行 OCR

```powershell
<python> "<skill_dir>\ocr.py" "<文件路径>"
```

其中 `<skill_dir>` 为当前 skill 的安装目录（即 `skill.md` 所在目录）。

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
