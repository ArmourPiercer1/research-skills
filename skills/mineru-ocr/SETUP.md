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

开工前先跑**确定性、只读**的 preflight（不调用 MinerU、不落盘）：

```powershell
uv run --no-project python "${SKILL_DIR}/scripts/preflight.py" --json-only
```

它输出结构化 JSON（`status / capabilities / runtime.resolved_command_prefix / blocking / needs_user / agent_can_offer`）。按缺项补：`who: agent`（装 requests）可让 Claude 代做（**先问你**）；`who: user`（拿 token）照下面做。token 只报 `{present, source}`，**无明文、无掩码**。

## Python

`ocr.py` 只用 `requests`，**Python ≥ 3.8** 即可。选一个解释器，后续 `ocr.py` 与自检都用它。

## MinerU token

`MINERU_API_KEY`（**必需**）——MinerU 云端 API 的 Bearer Token。

1. 打开 https://mineru.net/ ，注册 / 登录。
2. 在账户 / API 页申请 **API Token**（对应 v4 API）。
3. 让脚本读到：`setx MINERU_API_KEY "你的token"`（**重开**终端），或填 `mineru-ocr/.env`（拷 `.env.example` 为 `.env`，写 `MINERU_API_KEY=你的token`）。解析顺序 进程 env → `<deps_root>/secrets/.env` → `.env` → 注册表；`.env` 已 gitignore，别把 token 贴进命令行 / 日志。

## Packages

在你选定的解释器里装（可让 Claude 代装）：

```powershell
python -m pip install requests
# uv 用户：uv pip install requests（可选）
```
