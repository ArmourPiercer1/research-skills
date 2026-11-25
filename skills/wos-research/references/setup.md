# wos-research — 环境配置引导


## 推荐：统一依赖根（一条命令搞定）

```bash
python <repo>/scripts/rs.py deps init                 # 建 ~/research-skills-dependencies
python <repo>/scripts/rs.py deps install wos-research # Python 3.11/3.12 venv + 依赖
python <repo>/scripts/rs.py deps model                # SPECTER2 -> 依赖根
python <repo>/scripts/rs.py deps secrets check        # 只看 present/missing
```

之后用 `rs run wos-research scripts/preflight.py --json-only` 运行（自动用该 venv 与依赖根环境）。
密钥写在 `<deps_root>/secrets/.env`（默认 `~/research-skills-dependencies/secrets/.env`），不要放进 skill 目录。
下面的手工步骤仍然有效，适合已有自选解释器 / 不想用依赖根的场景。

> **本文档解释 `scripts/preflight.py` 的判断依据与人工配置步骤，不是 agent 可自行执行的替代检测流程。** 检测只走 preflight（见 [SKILL.md](../SKILL.md) 的 *Mandatory preflight contract*）；本页是"preflight 报了缺口、该怎么补"的 who=user 配置手册。

开工前先跑**确定性、只读**的 preflight，再按它报的缺项照做。用**你选定的 Python 解释器**跑（语义层需 3.11/3.12；用 uv 的话 `uv run --no-project python …` 只是等价启动器）：

```powershell
python "${SKILL_DIR}/scripts/preflight.py" --json-only   # 或 py -3.11 …，或某个 conda env 的 python.exe
```

它打印一份 ✓/✗/⚠ 清单和最后一行 JSON（含 `blocking / needs_user / agent_can_offer`）。下面按 JSON 里的 `id` 分节说明各项怎么补：标 `who: agent` 的（装包、置备模型）可以让 Claude 代做——它会**先征得你同意再执行**；标 `who: user` 的按下面步骤自己配。密钥全程只报"在不在 + 掩码"，绝不打印明文。

## Python

`relevance.py`（相关性打分）用到 numpy + sentence-transformers，**必须 Python 3.11 或 3.12**（3.13/3.14 上 numpy 的 BLAS 会崩）。`wos_pool.py` / `wos_search.py` 任意版本都行。

1. 备一个 3.11 或 3.12 的解释器：已有 conda 可 `conda create -n wos python=3.12`；或系统单独装一个 3.12；或复用你已有的任意 3.11/3.12。
2. 记下它的路径：用该解释器跑 `python -c "import sys; print(sys.executable)"`。
3. 之后所有 wos 脚本都用这个解释器；再用它跑一遍自检，确认 `py.version` 变 `[ OK ]`。

## WOS API key

`WOS_API_KEY`（**必需**）——WoS Starter API，Clarivate 免费发。

1. 打开 https://developer.clarivate.com/ ，注册 / 登录。
2. 申请 **Web of Science Starter API**，拿到 API key。
3. 让脚本能读到（二选一）：
   - **用户级持久（推荐）**：PowerShell 跑 `setx WOS_API_KEY "你的key"`，然后**重开**终端 / VS Code（`setx` 只对新开的进程生效）；当前会话临时用可 `$env:WOS_API_KEY="..."`。
   - **或**填进 `wos-research/.env`：把 `.env.example` 拷成 `.env`，写 `WOS_API_KEY=你的key`。`.env` 已被 gitignore，不会提交。
4. 解析顺序是 进程 env → `<deps_root>/secrets/.env` → `<skill>/.env` → Windows 注册表。**别**把 key 贴进命令行 / 日志。

## Optional

`CROSSREF_MAILTO`、`OPENALEX_EMAIL`（填你的邮箱即可进"礼貌池"，无需申请、提速）、`S2_API_KEY`（Semantic Scholar 提额，可选申请）。都不填也能跑，只是限速更紧。设置方式同上。

## Packages

在你选定的解释器里装（`who: agent`，可让 Claude 代装）：

```powershell
python -m pip install requests numpy sentence-transformers
# 用 uv 的话：uv pip install requests numpy sentence-transformers（可选，非必需）
```

`requests` 是检索必需；`numpy` + `sentence-transformers` 供相关性的语义通道，缺了只能 `relevance.py --no-sem` 降级为 BM25（质量下降）。

## SPECTER2

相关性语义通道需要 `allenai/specter2_base`（~441MB）。**每台机器置备一次**即可，之后运行时不再下载。让 Claude 代跑（`who: agent`）或自己跑：

```powershell
# 一次性置备（幂等；仅需 huggingface_hub，不必加载 torch）
python "${SKILL_DIR}/scripts/model_tool.py" provision      # 该解释器需能 import huggingface_hub
# 查状态（将加载哪条路径 / 是否已置备）
python "${SKILL_DIR}/scripts/model_tool.py" where
```

离线 / 内网机器的拷贝与 `WOS_SPECTER_PATH` 方案见 [deployment.md](deployment.md)。实在不便放模型，可全程 `relevance.py --no-sem` 跳过语义通道。
