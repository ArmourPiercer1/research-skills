# mineru-ocr — 手工兜底（manual recovery）

> **仅当 `scripts/preflight.py` 本身损坏 / 无法启动时，由用户人工执行本页。**
> agent 正常运行**不得**走这里——环境、依赖、secret、解释器一律由 preflight 唯一负责（见 [SKILL.md](../SKILL.md) 的 *Mandatory preflight contract*）。本页是"检测器坏了"时的人类逃生通道，不是可自动化的替代检测流程。

preflight 已把下面这些判断收敛成一次 `preflight.py --json-only` 并在 JSON 里给出 `runtime.resolved_command_prefix`。以下手工阶梯只在你需要绕过 preflight 亲自排查时参考。

## 1. 解释器 / 运行时

`ocr.py` 只依赖 `requests`。业务命令的规范形态是 **uv 自带解释器 + `--with requests`**（无需在意本机 Python 版本）：

```powershell
uv run --no-project --with requests python "<skill_dir>\ocr.py" "<文件路径>"
```

无 uv 时，用一个装了 `requests` 的解释器：

```powershell
# 工作区 .venv 优先
if (Test-Path .venv\Scripts\python.exe) { .venv\Scripts\python.exe "<skill_dir>\ocr.py" "<文件路径>" }
# 或系统 / conda 里某个装了 requests 的解释器
```

装依赖（优先 uv）：

```powershell
uv pip install requests      # 或：<python> -m pip install requests
```

## 2. MinerU token

`MINERU_API_KEY`（必需）。解析顺序 进程 env → `<skill>/.env` → Windows 注册表。配置步骤见 [SETUP.md](../SETUP.md#mineru-token)。**别把 token 贴进命令行 / 日志**；`.env` 已 gitignore。

## 3. 修好 preflight 后

一旦 `preflight.py --json-only` 能正常输出，回到 SKILL.md 的正常路径：由它解析 `runtime.resolved_command_prefix` 与 `capabilities.ocr`，不要再手工枚举解释器或探测 key。
