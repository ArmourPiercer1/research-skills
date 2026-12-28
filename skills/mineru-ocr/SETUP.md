# mineru-ocr — 环境配置引导


## 推荐：统一依赖根（一条命令搞定）

```bash
python <repo>/scripts/rs.py deps init
python <repo>/scripts/rs.py deps install mineru-ocr
python <repo>/scripts/rs.py deps secrets check
```

之后用 `rs run mineru-ocr scripts/preflight.py --json-only`，再用同一前缀跑 `ocr.py`。
密钥写在 `<deps_root>/secrets/.env`（默认 `~/research-skills-dependencies/secrets/.env`）。
下面的手工步骤仍然有效，适合已有自选解释器 / 不想用依赖根的场景。

> **本文档解释 `scripts/preflight.py` 的判断依据与人工配置步骤，不是 agent 可自行执行的替代检测流程。** 检测只走 preflight（见 [SKILL.md](SKILL.md) 的 *Mandatory preflight contract*）；本页是"preflight 报了缺口、该怎么补"的配置手册。

## 先选路线：云端还是本地

自 v2 起本 skill 有两条互不依赖的路线，**只需要一条通就能干活**：

| 路线 | 需要什么 | 什么时候选 |
|---|---|---|
| 云端 | `MINERU_API_KEY` + `requests` | 不想装显卡环境、文档可以上送第三方 |
| 本地 | 任一 OCR CLI（见下）+ 足够显存/内存 | 文档不能外传、要固定版本可复现、量大 |

拿不准就先跑：

```bash
python "${SKILL_DIR}/scripts/recommend.py"            # 按本机硬件排序
python "${SKILL_DIR}/scripts/recommend.py" --privacy local --task paper
```

它读 `scripts/catalog.json` + 本机探测结果，给出前几名、各自的门槛与安装命令，**不装任何东西**。

开工前先跑**确定性、只读**的 preflight（不调用任何 OCR 服务、不落盘）：

```powershell
uv run --no-project python "${SKILL_DIR}/scripts/preflight.py" --json-only
```

它输出结构化 JSON（`status / capabilities.{ocr,ocr_cloud,ocr_local} / runtime.resolved_command_prefix / blocking / needs_user / agent_can_offer`）。按缺项补：`who: agent`（装 requests）可让 Claude 代做（**先问你**）；`who: user`（拿 token / 装本地运行时）照下面做。secret 只报 `{present, source}`，**无明文、无掩码**。

## Python

- **云端路线**：`ocr.py` 只用 `requests`，**Python ≥ 3.8** 即可。
- **本地路线**：MinerU 要求 **Python ≥ 3.11, < 3.15**，PaddleOCR 3.x 也有自己的区间——
  **不要装进你的项目环境**，按下面单独建 venv。

## 路线 A：MinerU token（云端）

`MINERU_API_KEY` —— MinerU 云端 API 的 Bearer Token。

1. 打开 https://mineru.net/ ，注册 / 登录。
2. 在账户 / API 页申请 **API Token**（对应 v4 API）。
3. 让脚本读到：`setx MINERU_API_KEY "你的token"`（**重开**终端），或填 `mineru-ocr/.env`（拷 `.env.example` 为 `.env`），或写进 `<deps_root>/secrets/.env`（推荐）。解析顺序 进程 env → `<deps_root>/secrets/.env` → `.env` → 注册表；`.env` 已 gitignore，别把 token 贴进命令行 / 日志。

不想用云端就不用配这个 key——**本地方案不需要任何密钥**。

## 路线 B：本地 OCR 运行时

全部装进依赖根下的独立 venv，用完删掉不影响系统 Python：

```bash
# MinerU（basic 档 CPU 可跑；standard/advanced 要 VLM）
uv venv ~/research-skills-dependencies/venvs/mineru-ocr-local --python 3.12
uv pip install --python ~/research-skills-dependencies/venvs/mineru-ocr-local/bin/python -U "mineru>=4.0,<5"
# Linux 追高吞吐再加 mineru[full]（vLLM）；Windows 用 LMDeploy

# PaddleOCR-VL / PP-StructureV3（显存小的首选）
uv venv ~/research-skills-dependencies/venvs/mineru-ocr-paddle --python 3.12
uv pip install --python ~/research-skills-dependencies/venvs/mineru-ocr-paddle/bin/python "paddlepaddle-gpu>=3.2" "paddleocr[doc-parser]>=3.4"

# Marker（注意许可：GPL + 权重商用限制）
uv venv ~/research-skills-dependencies/venvs/marker --python 3.12
uv pip install --python ~/research-skills-dependencies/venvs/marker/bin/python marker-pdf
```

装完 preflight 的 `capabilities.ocr_local` 会变成 `true`（它会去 `venvs/*/bin/` 里找可执行文件，
**不需要**你手动激活 venv）。首次运行模型会**下载权重**（需要联网一次）。

各模型的门槛、精度证据与选型建议见 [references/local-models.md](references/local-models.md)。

## Packages

云端路线在你选定的解释器里装（可让 Claude 代装）：

```powershell
python -m pip install requests
# uv 用户：uv pip install requests（可选）
```

本地路线不需要 `requests`（`ocr.py` 会跳过云端依赖），但 preflight 的 `pkg.requests` 仍会提示 ——
只要 `capabilities.ocr_local=true` 就可以忽略它。

## 常见问题

| 现象 | 原因 / 处置 |
|---|---|
| preflight `status=unavailable`，`capability.any` 缺失 | 既没 key 也没本地运行时；二选一，别反复探测 |
| `capabilities.ocr_cloud=true` 但跑起来 401 | key 过期/额度用尽，去 mineru.net 账户页看，别猜 |
| `--backend` 退出码 4 | 该本地 CLI 没装；preflight 的 `runtime.local_backends` 能看到实际找到的路径 |
| `--backend` 退出码 3 | 选到了 `manual` 后端（vLLM 类），本 skill 只给配方 |
| 本地后端跑完找不到 .md | 厂商 CLI 参数在小版本间变了；`--dry-run` 看实际命令，必要时改 `catalog.json` 的 `invoke.command` |
