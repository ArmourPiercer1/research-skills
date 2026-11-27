# 跨 agent 可移植性设计

> 状态：v1 已实现（`scripts/rs.py` + `config/agents.json`）。
> 相关：仓库根 [`AGENTS.md`](../AGENTS.md)、[`dependencies.md`](dependencies.md)。

## 1. 问题

这套 skills 最初以 Claude Code 为唯一目标：

- 规范源放在 `.claude/skills/`，只有扫描该目录的客户端才会发现；
- 文档里的脚本调用硬编码 `${HOME}/.claude/skills/<sibling>/...`；
- 安装依赖 cc-switch 把仓库递归"部署"到 `~/.claude/skills/`。

一旦换到 Codex、Cursor、Gemini CLI 或 VS Code，skill 根本不会被加载；即便被加载，跨 skill 调用也仍指向 `~/.claude`。

## 2. 设计目标

1. **一份源码，任意客户端。** skill 目录不携带任何客户端私有结构。
2. **客户端差异只存在于数据里。** 新增客户端 = 往 `config/agents.json` 加一项，不改代码。
3. **安装可逆、可检查、不覆盖用户内容。**
4. **文档不出现某个客户端的环境变量作为必需项。**
5. **保留既有用法。** cc-switch 用户不被打断。

非目标：统一各客户端的 hooks、slash command、权限模型、子代理工具名。这些**本来就不可移植**（见 [Agent Skills 规范](https://agentskills.io/specification)），本仓库只依赖"读 `SKILL.md` + 跑本地脚本"这一最小交集。

## 3. 规范源布局

```
skills/<name>/SKILL.md                 自研
paper-fetch-skill/skills/<name>/SKILL.md   第三方 subtree
scansci-pdf/skills/<name>/SKILL.md         第三方 subtree
```

**skill 名 = `SKILL.md` 直接父目录的 basename。** 这不是本仓库的发明：Agent Skills 规范要求 `name` 与父目录一致，各客户端也按目录发现。`frontmatter.name` 只作为一致性校验，不作为安装路径来源。

为什么从 `.claude/skills` 迁到 `skills/`：

- `.claude` 是**客户端私有命名空间**，把规范源放进去等于让其他客户端"猜"；
- `.gitignore` 因此需要"忽略 `.claude/*` 但放行 `.claude/skills`"的特例，容易误伤；
- 迁移后路径更短，缓解 Windows `MAX_PATH`；
- cc-switch 的递归扫描不关心顶层目录名，仍能发现 `skills/lit-review/SKILL.md`。

## 4. 客户端发现目录

数据源：[`config/agents.json`](../config/agents.json)。当前已登记：

| key | 客户端 | 用户级 | 项目级 | 依据 |
|-----|--------|--------|--------|------|
| `agents` | 通用 Agent Skills | `~/.agents/skills` | `.agents/skills` | [agentskills.io/specification](https://agentskills.io/specification) |
| `claude` | Claude Code | `~/.claude/skills` | `.claude/skills` | [Claude skills docs](https://code.claude.com/docs/en/skills) |
| `codex` | OpenAI Codex | `~/.agents/skills` | `.agents/skills` | [OpenAI skills discovery](https://learn.chatgpt.com/docs/build-skills) |
| `cursor` | Cursor | `~/.cursor/skills` | `.cursor/skills` | [Cursor skills](https://cursor.com/docs/skills) |
| `copilot` | Copilot / VS Code | `~/.copilot/skills` | `.github/skills` | [VS Code agent skills](https://code.visualstudio.com/docs/agent-customization/agent-skills) |
| `gemini` | Gemini CLI | `~/.gemini/skills` | `.gemini/skills` | [Gemini CLI skills](https://geminicli.com/docs/cli/skills/) |
| `dsh` | DeepSeek Harness | `~/.dsh/skills` | `.dsh/skills` | `@deepseek-ai/dsh-skill-filesystem` roots（user-dsh rank 400 / project-dsh rank 100） |

DSH 的 filesystem provider 同时扫描 `.dsh/skills` 与 `.agents/skills`，rank 小者优先：项目级 `.dsh/skills`(100) > 项目级 `.agents/skills`(200) > 用户级 `~/.dsh/skills`(400) > 用户级 `~/.agents/skills`(500)。因此 `--agents dsh` 装的是优先级更高的那棵树；没有 `SKILL.md` 的目录（如投影出来的 `shared/`）会被跳过，不产生幽灵 skill。

Codex 与 `agents` 指向同一棵树，因此 `--agents all` 会对同一路径去重，不会装两遍。

> 客户端的发现规则会随版本变化。**以本机实际版本为准**：装完用 `rs status` 确认路径，再在客户端里显式触发一次 skill 做冒烟测试。`design` 不承诺某个版本的行为。

## 5. 安装机制

`rs install` 为每个 `(agent, skill)` 生成一个投影：

- **link（`auto` 的首选）**
  - POSIX：`os.symlink(..., target_is_directory=True)`
  - Windows：`cmd /c mklink /J`（junction，不需要管理员权限）
  - 优点：改源码立即生效；只有一份真相；删除投影不影响源码。
- **copy**
  - `shutil.copytree` + 在目标根写 `.rs-install.json`（源路径、`SKILL.md` 哈希、时间）。
  - 适用：文件系统不支持链接、或需要把 skill 打包进只读镜像。
  - `rs status` 比对哈希，标出 `copy(stale)`；`rs install --force` 刷新。
- **auto**：先试 link，失败（跨卷 junction、权限、FAT 等）自动回退 copy。

安全约束：

1. 目标已存在且指向正确源码 → `unchanged`，不重复写。
2. 目标已存在但是本工具装的 copy → 标记匹配则 `unchanged`，否则需 `--force`。
3. 目标存在但**不是**本工具装的（用户自己的 skill）→ 默认报错拒绝；`--force` 才替换。
4. `uninstall` 只删链接或带 `.rs-install.json` 的目录，绝不 `rm -rf` 一个陌生目录。
5. 状态记录在 `<deps_root>/state/installs.json`，便于审计"谁装到了哪"。

`skills/shared/` 没有 `SKILL.md`，不是 skill，但被作为**支持目录**一并投影为
`<target_root>/shared`，这样 `../shared/references/preflight-contract.md`、
`../shared/schemas/*.json` 在安装后仍然可用。

## 6. 路径解析契约

跨 skill / 跨目录调用有三层，按优先级：

1. **`rs run <skill> <script>`** —— 推荐。解析 skill 绝对路径、选 venv、注入依赖根环境变量，调用方不需要知道安装位置。
2. **`${SKILLS_ROOT}/<sibling>/...`** —— shell 层可读写法；`${SKILLS_ROOT}` 是当前 skill 目录的父目录（所有兄弟 skill 的公共安装根）。Claude Code 下等价于 `${CLAUDE_SKILL_DIR}/../<sibling>`。
3. **`${SKILL_DIR}`** —— 仅指当前 skill 自身；文档中作为占位符，客户端应替换为实际路径。

禁止：`${HOME}/.claude/skills/...`、`~/.claude/...`、以及任何"部署后必然存在"的绝对路径。

这条契约同时解决了一个旧 bug：项目模式测试时，自身脚本跑仓库源码，但兄弟 skill 仍跑 `~/.claude` 的旧副本。现在二者都从同一个 `${SKILLS_ROOT}` 解析。

## 7. frontmatter 可移植性

规范字段：

| 字段 | 必填 | 本仓库用法 |
|------|------|-----------|
| `name` | 是 | 与目录名一致，小写 + 连字符 |
| `description` | 是 | 中英双语触发词；≤1024 字符 |
| `license` / `compatibility` / `metadata` | 否 | 暂未使用 |
| `allowed-tools` | 否（实验） | **不使用**——各客户端工具名不通用 |

现有 `argument-hint`（`literature-ingest`）是 Claude 扩展字段。其他客户端会忽略未知字段，不影响加载；但它只影响 slash command 的提示，不承载行为，因此可以保留。

`description` 是唯一的发现入口。迁移时不要为了"更通用"删掉中文/英文触发词；跨语言触发依赖它。

## 8. 与 cc-switch 的关系

cc-switch 仍可用：它递归扫描仓库中所有 `SKILL.md`，把每个部署到 `~/.claude/skills/<basename>/`。迁移到 `skills/` 后行为不变。

但推荐 `rs`：

- 支持非 Claude 客户端；
- 不复制整棵仓库（只投影 skill 目录）；
- 依赖根与密钥位置可控；
- 有 `status` / `doctor` / `uninstall`。

两者不要同时管理同一目标目录，否则会互相覆盖。若已用 cc-switch，先清掉旧部署，再用 `rs install --agents claude`。

## 9. 迁移步骤（从旧布局）

```bash
# 1) 源码已迁移（git mv .claude/skills skills）
# 2) 清理旧部署（cc-switch 的 ~/.claude/skills/<name>），或直接让 rs 覆盖
python scripts/rs.py install --agents claude --scope user --force

# 3) 文档/脚本里的硬编码路径已改为 ${SKILLS_ROOT} / rs run
# 4) 验证
python scripts/rs.py status
python scripts/rs.py doctor
```

## 10. 验证清单

- [ ] `rs list` 找到 12 个 skill，无重名。
- [ ] `rs install --agents all --scope project --mode copy` 后每个目标都有 `SKILL.md`。
- [ ] 再跑一次 install，全部 `unchanged`（幂等）。
- [ ] `rs status` 对 link / copy / stale / missing 判断正确。
- [ ] 目标目录有用户自己的同名 skill 时，不加 `--force` 拒绝覆盖。
- [ ] `rs uninstall` 不删陌生目录。
- [ ] 在至少两个客户端里显式触发同一个 skill，确认能读到 `references/` 与脚本。
- [ ] 跨 skill 调用在"仅项目级安装"下仍能解析（用 `rs run`）。
