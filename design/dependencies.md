# 依赖根设计

> 状态：v1 已实现（`scripts/deps.py` + 各 skill 的 `deps.json`）。
> 相关：[`portability.md`](portability.md)、[`config/agents.json`](../config/agents.json)、[`research-skills.toml`](../research-skills.toml)。

## 1. 问题：安装为什么"落在很随机的位置"

旧状态下，一个 skill 的运行时依赖可能出现在至少六个地方：

| 依赖 | 旧落点 | 问题 |
|------|--------|------|
| Python 包 | 用户全局 site-packages / `uv --with` 临时环境 / conda env | 版本不可复现；换解释器就"坏"；污染全局 |
| SPECTER2 权重 | `~/.cache/huggingface` 或 `<skill>/models/` | 前者路径依赖用户目录，后者被 cc-switch 重部署清空 |
| API key | 各 skill 的 `.env` / Windows 注册表 / shell profile | 跟着 skill 目录走，重装即丢；容易误提交 |
| 浏览器/下载缓存 | 当前工作目录 / 仓库根 | 不可控，可能污染 git 工作树 |
| MCP server | `~/.claude.json` | 客户端私有，换 agent 不通用 |
| 安装状态 | 无 | 不知道哪个版本装到了哪 |

更糟的是，`pip install` 的默认目标取决于**当前解释器**。Agent 可能用系统 Python、uv 临时 Python、conda Python 或某个 venv 运行，导致"同一个 skill，昨天能跑今天不能"。

## 2. 目标

1. 所有机器本地状态在**一个可配置根**下，可整体备份/删除/迁移。
2. 依赖**按清单安装**，不靠临时命令。
3. 每个 skill 的 Python 环境**相互隔离**，且可重建。
4. 密钥与源码分离，永不入库。
5. 不绑定 `uv`；没有 uv 也能用 `venv + pip`。
6. 旧配置（`WOS_SPECTER_PATH`、skill 内 `.env`、HF 缓存）继续可用。

非目标：容器化、锁文件级别的完全可复现（当前只记录包名与安装时间；需要时再引入 `uv lock` / `pip freeze`）。

## 3. 目录布局

默认根：`~/research-skills-dependencies`（用户建议的推荐项）。

> 注意：根下放的是**依赖**，不是 skill 目录本身。agent 只扫描自己的发现目录；
> 把 `SKILL.md` 放进依赖根不会被任何客户端加载。skill 源码由 `rs install` 投影出去，
> 依赖根只保证 venv/模型/密钥/缓存有唯一落点。

```
<deps_root>/
├─ config.toml              # 机器级覆盖
├─ README.md                # 自动生成，解释布局
├─ bin/
│  ├─ rs                    # POSIX 启动器
│  └─ rs.cmd                # Windows 启动器
├─ state/installs.json      # rs 的安装台账
├─ venvs/
│  └─ <skill>/              # 每个声明了 packages 的 skill 一个 venv
├─ models/
│  └─ specter2_base/        # HF snapshot（config/tokenizer/weights）
├─ cache/
│  ├─ huggingface/          # HF_HOME
│  ├─ pip/                  # PIP_CACHE_DIR
│  └─ uv/                   # UV_CACHE_DIR
├─ secrets/.env             # chmod 600；API keys
├─ logs/
└─ tmp/
```

设计取舍：

- **venv 按 skill 隔离**，而不是一个大 venv。理由：wos 需要 Python 3.11/3.12 + torch 系依赖，mineru 只要 requests；混在一起会让小 skill 背上 2 GB 依赖，也会让版本冲突无解。
- **模型放根下 `models/`**，不放 skill 内。理由：skill 目录是"可重新投影的源代码"，重装/换 agent 不应触发 441 MB 重下载。
- **缓存放根下**。理由：`rs deps status` 能看到占用；删除缓存不影响正确性。
- **密钥放 `secrets/.env`**。理由：与源码生命周期解耦；一个文件管所有 skill；权限可收紧。

## 4. 配置与优先级

仓库默认值在 [`research-skills.toml`](../research-skills.toml)：

```toml
[paths]
deps_root = "~/research-skills-dependencies"
skills_root = "skills"

[python]
base = ""          # 空 = 自动找满足 requires 的解释器
prefer_uv = true

[models]
specter2 = "models/specter2_base"

[install]
agents = ["agents"]
mode = "auto"
```

解析优先级（低 → 高）：

1. 内置 `DEFAULTS`（`scripts/_rscore.py`）
2. `<repo>/research-skills.toml`
3. `$RS_CONFIG` 指定的文件，或 `<deps_root>/config.toml`
4. `RS_DEPS_ROOT`（兼容旧名 `RESEARCH_SKILLS_HOME`）
5. `rs` 命令行参数

`deps_root` 有点自举：先由 1–2 算出默认根，才能找到第 3 层的机器配置；若机器配置又改了根，则重新计算布局。实现见 `_rscore.load_config()`。

## 5. `deps.json` 清单

每个 skill 根目录一份：

```json
{
  "schema_version": 1,
  "skill": "wos-research",
  "python": {
    "requires": ">=3.11,<3.13",
    "packages": ["requests>=2.31", "numpy", "sentence-transformers", "huggingface_hub"]
  },
  "models": [{
    "id": "allenai/specter2_base",
    "path": "models/specter2_base",
    "size_mb": 441,
    "env": "WOS_SPECTER_PATH"
  }],
  "secrets": {
    "required": ["WOS_API_KEY"],
    "optional": ["CROSSREF_MAILTO", "OPENALEX_EMAIL", "S2_API_KEY"]
  },
  "apps": [],
  "mcp": []
}
```

字段语义：

| 字段 | 用途 |
|------|------|
| `python.requires` | PEP 440 子集（`>=`、`<`、`==`、`~=`，逗号 AND）。`deps install` 用它挑解释器。 |
| `python.packages` | 交给 pip/uv 的 requirement 列表；空数组 = 纯标准库，不建 venv。 |
| `models[].path` | 相对 `<deps_root>`；`deps model` 下载到这里，脚本自动发现。 |
| `secrets.required/optional` | `deps secrets check` 只报 present/missing，不打印值。 |
| `apps` | 需要用户手工运行的外部应用（Zotero、Obsidian）；只作文档提示。 |
| `mcp` | 预留：MCP server 的注册信息；当前由第三方 skill 自行管理（宿主接线见 §13）。 |

约定：**所有 skill 都写 `deps.json`**，即使为空。这样 `rs deps doctor` 能统一遍历，新增依赖时也有固定落点。

## 6. Python 环境策略

`rs deps install`：

1. 读取清单的 `requires`；
2. 依次尝试：`RS_PYTHON` → `python.base` → 当前解释器 → `python3.13/3.12/3.11/3.10/3`；
3. 用第一个满足版本约束的解释器 `python -m venv <deps>/venvs/<skill>`；
4. 装包：有 `uv` 且 `prefer_uv=true` → `uv pip install --python <venv-python>`；否则 `<venv-python> -m pip install`。
5. 写 `<venv>/.rs-deps.json`（基解释器、约束、包列表、时间），便于审计。

运行时 `rs run`：

- 有 venv → 用 venv 的 python；
- 无 venv → 按 `requires` 找基解释器（纯标准库 skill 不需要 venv）；
- 注入统一环境变量（见 §8）。

没有 `uv` 时完全可用；`uv` 只加速创建/安装，不改变最终布局。

## 7. 模型策略

`deps model`：

1. 目标 `<deps_root>/models/specter2_base`；
2. 已完整（`config.json`、`tokenizer_config.json`、`vocab.txt` + 一种权重）→ 幂等返回；
3. 否则在 `<deps_root>/venvs/_tools` 装 `huggingface_hub`，用 `snapshot_download(repo_id="allenai/specter2_base", local_dir=...)` 下载；
4. 先跳过 `*.safetensors`（主 revision 通常有 `pytorch_model.bin`），缺权重时再全量拉一次；
5. 校验必需文件。

解析顺序（`relevance.py` 与 `model_tool.py` 一致）：

1. `WOS_SPECTER_PATH`（显式覆盖，最高）
2. `<deps_root>/models/specter2_base`（推荐默认）
3. `<skill>/models/specter2_base`（旧 air-gap 包，兼容）
4. `allenai/specter2_base`（HF 缓存/联网，最后兜底）

离线机器：在联网机器跑 `deps model`，把整个 `<deps_root>/models/` 拷过去，或设 `WOS_SPECTER_PATH` 指向共享盘。不需要重新下载。

## 8. 密钥策略

解析顺序：

1. 进程环境变量（最高；适合 CI / 临时会话）
2. `<deps_root>/secrets/.env`
3. `<skill>/.env`（旧布局，兼容）
4. Windows 注册表 HKCU/HKLM（旧行为，兼容）

`deps init` 会合并各 skill 的 `.env.example` 生成 secrets 模板（只写 key 名，不写值），并 `chmod 600`。

安全规则：

- `deps secrets check`、preflight、`deps doctor` 只输出 `present/missing`；
- 任何日志/错误信息不包含值；
- 不建议 `--token` 命令行传参（仍保留兼容，但会告警）；
- `.gitignore` 忽略 `.env`、`.claude/`、`.agents/` 等安装产物。

## 9. 运行时注入

`rs run <skill> <script>` 会设置：

| 变量 | 值 |
|------|----|
| `RS_DEPS_ROOT` | 依赖根 |
| `RS_SKILL_DIR` | 当前 skill 绝对路径 |
| `RS_SKILLS_ROOT` | 所有 skill 的公共根 |
| `HF_HOME` | `<deps>/cache/huggingface` |
| `HUGGINGFACE_HUB_CACHE` | `<deps>/cache/huggingface/hub` |
| `TRANSFORMERS_CACHE` | `<deps>/cache/huggingface/transformers` |
| `PIP_CACHE_DIR` / `UV_CACHE_DIR` | 对应缓存 |
| `WOS_SPECTER_PATH` | 模型已就绪时指向依赖根模型 |

并把 `secrets/.env` 与 skill 旧 `.env` 合并进子进程环境（进程 env 优先）。

这样同一个脚本在 Claude、Codex、CI 里跑，看到的缓存/模型/密钥位置一致。

## 10. 离线 / 内网

- **有网机器**：`deps init && deps install --all && deps model`。
- **打包**：整个 `<deps_root>` 可压缩迁移；`venvs` 与平台绑定，跨 OS 时只迁 `models/` + `secrets/`，在目标机重跑 `deps install --all`。
- **纯离线**：`models/` 与 Python 包需提前准备 wheelhouse；当前 `deps install` 不支持 `--find-links`，后续可加（见 §14）。
- **降级**：wos 无模型时 `relevance.py --no-sem` 只跑 BM25；mineru 无 key 时走 PDF 文本层 fallback。

## 11. 迁移与兼容

旧布局可以继续工作：

| 旧物 | 新行为 |
|------|--------|
| `WOS_SPECTER_PATH` | 仍最优先 |
| `<skill>/.env` | 仍读取，但优先级低于依赖根 |
| `~/.cache/huggingface` | `model_tool.py` 仍能发现；但新装建议 `deps model` |
| `uv run --no-project --with ...` | 仍可临时用；正式运行建议 `rs run` |
| cc-switch 部署 | 仍可；不要与 `rs` 管同一目标目录 |

迁移一个已有机器：

```bash
python scripts/rs.py deps init
# 把旧 <skill>/.env 的内容合并进 <deps>/secrets/.env
python scripts/rs.py deps install --all
python scripts/rs.py deps model
python scripts/rs.py install --agents claude --scope user --force
python scripts/rs.py doctor
```

## 12. 回滚

- 删除 `<deps_root>`：所有机器本地状态清空；源码不受影响。
- 删除安装投影：`rs uninstall --agents all --scope user`。
- 恢复旧行为：设 `WOS_SPECTER_PATH`、把 key 放回 `<skill>/.env`，即可绕过依赖根。

## 13. MCP server 注册

MCP server 既不是 skill 也不是依赖包，`rs install` 只做目录投影，**不会**替宿主
写 MCP 配置（各宿主 schema 不同）。两个 vendored 子树各自带 server：

| server | 包 | 启动命令 | 工具数 |
|--------|-----|----------|--------|
| `paper_fetch` | `paper-fetch[full]` | `venvs/paper-fetch-mcp/bin/paper-fetch-mcp` | 10 |
| `scansci_pdf` | `scansci-pdf[vpnsci,fast]` | `venvs/scansci-mcp/bin/scansci-pdf run` | 45 |

**为什么两个 venv**：`paper-fetch` 要求 `mcp>=2`，而 `scansci-pdf` 1.9.0 仍
`import mcp.server.fastmcp`（MCP SDK 2.x 已移除），必须 `mcp[cli]<2`。同环境无法共存。

DeepSeek Harness 的接线已作为**纯配置 bundle** 落在
[`integrations/dsh-mcp-bundle/`](../integrations/dsh-mcp-bundle/)：`cordis.patch.yml`
用 `insert` 行挂两个 `@deepseek-ai/dsh-mcp-client` 实例（`transport: stdio`），
`serverName` 决定工具前缀 `mcp__paper_fetch__*` / `mcp__scansci_pdf__*`。注意：

- stdio 子进程环境是**清洗过的**，密钥路径必须显式传（`PAPER_FETCH_ENV_FILE`）；
- bundle 里的绝对路径是**机器本地**的（依赖根 + venv），换机需改 `cordis.patch.yml`
  后 `plugin_manager action: install_bundle`；
- `failOnStartupError: true`：任一 server 起不来会让该行显式失败，而不是静默少工具。
- 浏览器面还要三个**系统库**（`libasound2` / `libnspr4` / `libnss3`）。无 root 时用
  `apt-get download` + `dpkg-deb -x` 解到 `<deps>/lib`，再通过 `LD_LIBRARY_PATH`
  给两个 server；否则 camoufox 起不来、publisher HTML 路径全废。

其它宿主（Claude 的 `.mcp.json`、Codex 的 `config.toml`）仍需照各自 README 手工注册。

## 14. 已知限制 / 后续

1. **无锁文件**：只记录包名，不 pin 版本。后续可让 `deps install` 生成 `requirements.lock` / `uv.lock`。
2. **无 wheelhouse**：离线安装需手工准备。
3. **第三方 subtree 以 `managed: false` 标记**：`paper-fetch-skill` / `scansci-pdf` 的依赖与 MCP 由各自 `pyproject.toml` / README 管理，`deps install` 会跳过而不是误报"纯标准库"。若要统一，需要支持 `project_root` + editable 安装。
4. **Windows 路径**：junction 仅支持本地卷；跨卷时自动回退 copy。venv 路径过长时仍可能触发 `MAX_PATH`，建议把 `deps_root` 放在较短路径（如 `C:\rs-deps`）。
5. **MCP 注册**：仍是客户端私有配置，未抽象；目前只有 DSH 有可复用的 bundle（§13），Claude/Codex 等仍需手工注册。
