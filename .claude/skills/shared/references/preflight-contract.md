<!-- preflight-contract:v1 -->
# Mandatory preflight contract (canonical source)

> 这是**权威副本**。每个 external-API skill 的 `SKILL.md` 顶部**内嵌**本段的一个 skill 专属实例（把 `<skill-name>` 换成自己）。`scripts/lint-preflight-contract.py` 校验每个此类 SKILL.md 都带 `<!-- preflight-contract:v1 -->` marker + 下面的禁探清单。
>
> 为什么内嵌而非引用：cc-switch 只按"含 SKILL.md 的文件夹"部署到 `~/.claude/skills/<name>/`，repo 根的 `shared/` 运行时不可达——故契约文本必须随各 SKILL.md 走。

---

## Mandatory preflight contract

执行本 skill 的任何**业务命令**（网络检索、OCR、模型打分、外部 API 调用）前，调用方**必须先**运行：

```powershell
uv run --no-project python "${HOME}/.claude/skills/<skill-name>/scripts/preflight.py" --json-only
```

这是本 skill **唯一合法**的环境、依赖、模型与 secret 检测入口。它确定性、只读、无副作用：只报告能力，从不写盘/安装/下载/调外部 API。

**调用方不得自行**（这些动作一律改由 preflight 完成）：

- 读取、打印或搜索 API key；
- 打开 `.env` 判断 key 是否存在；
- 查询注册表 secret；
- 执行 `echo $env:<KEY>`、`Get-ChildItem Env:` 或同类命令显示环境变量；
- 用 `os.getenv()`、`Test-Path .env`、`python -c "import <pkg>"` 代替 preflight 判断 secret/依赖；
- 自行枚举、选择或验证 Python 解释器 / conda 环境；
- 因用户口头声称"已配置"而跳过 preflight；
- 在 preflight 返回 `unavailable` 后继续自行诊断 secret / 依赖 / 解释器。

**调用方只能依据 preflight JSON 的这些字段决策：**
`status` / `available` / `degraded` / `blocking` / `needs_user` / `agent_can_offer` / `capabilities` / `runtime.resolved_command_prefix`。

- `status=available` → 直接用 `runtime.resolved_command_prefix` 拼业务命令跑。
- `status=degraded` → 可跑，但按 `capabilities` 决定走哪条降级路径（如 wos 的 BM25-only），并在报告里注明降级。
- `status=unavailable` → **不再做任何 secret 探测**，按上层预定 fallback 处理（缺口见 `blocking`），并把降级写进 `run-manifest.fallbacks_triggered`。
- `status=error`（或 `--strict` 退出码 2）→ 标记配置故障、**不要**解释成"key 缺失"、**不自探**，停或按上层策略报告。

**处置缺口**：`needs_user` 项按该 skill 的 setup 文档引导用户；`agent_can_offer` 项（装包、置备模型）**先征得用户同意再代做**。setup 文档只解释 preflight 的判断与人工配置步骤，**不是 agent 可自行执行的替代检测流程**。

**Secret 边界**：preflight 对每个 key 只输出 `{present, source}`（source ∈ env/.env/registry），**绝不**输出明文 / 前后缀 / 掩码 / `.env` 内容。key 绝不进命令行、日志、报告。

---

## CLI（所有 preflight 一致）

| 参数 | 语义 |
|---|---|
| （无参） | 人类可读清单 + 末行严格 JSON |
| `--json-only` | 仅输出一行严格 JSON（agent/脚本消费） |
| `--strict` | `available`→exit 0；`unavailable`→exit 1；`error`→exit 2 |
| `--capability <name>` | strict 下改为门控该子能力（如 `--capability specter2_scoring --strict`） |
| `--refresh` | 强制重算（脚本本就每次重算；预留给上层缓存词表） |

**默认恒 exit 0**：只要检测正常完成即 0，`available=false` 也 0——可用性由 JSON 表达，避免 harness 把"缺配置"误判为"脚本崩溃"。仅 `--strict` 用退出码表达门控。

输出契约见 [`shared/schemas/preflight.schema.json`](../schemas/preflight.schema.json)（各 skill 本地副本 `<skill>/schemas/preflight.schema.json` 与之一致）。
