# research-skills

一套自用的**科研文献工作流** Agent Skills 源码仓库。围绕一条主线组织：**从"想查一个主题"到"拿到可核验的结构化综述与整理好的文献库"**——检索、下载、OCR、入库、综述，每一环各由一个 skill 负责，彼此可独立使用，也可被上层 skill 编排成完整回路。

仓库遵循 [Agent Skills 规范](https://agentskills.io/specification)：每个 skill 就是一个含 `SKILL.md` 的目录，因此**不绑定某个特定 agent**。规范源统一放在 `skills/`，由 `scripts/rs.py` 按需投影到 `.agents/skills`（Codex / Cursor / Gemini CLI / VS Code 通用）、`.claude/skills`、`.cursor/skills`、`.dsh/skills`（DeepSeek Harness）等客户端目录；所有机器本地的依赖（Python venv、SPECTER2 权重、缓存、密钥）统一收进一个**依赖根**，默认 `~/research-skills-dependencies`。详见[跨 agent 部署](#跨-agent-部署)与[依赖根](#依赖根research-skills-dependencies)。

两个第三方 skill（`paper-fetch-skill`、`scansci-pdf`）额外注册了各自的 MCP 服务，不由本仓库的安装器代管。

---

## 快速开始

```bash
# 1) 建依赖根（Python venv / 模型 / 缓存 / 密钥的唯一落点）
python scripts/rs.py deps init

# 2) 按各 skill 的 deps.json 安装依赖（无 uv 也行）
python scripts/rs.py deps install --all

# 3) 置备 SPECTER2（~441 MB，每机一次）
python scripts/rs.py deps model

# 4) 投影到所有支持的 agent（link 优先，失败自动 copy）
python scripts/rs.py install --agents all --scope user

# 5) 自检
python scripts/rs.py doctor
```

具体目录、配置优先级、link/copy 的差别见[跨 agent 部署](#跨-agent-部署)与[依赖根](#依赖根research-skills-dependencies)；agent 侧的通用约定见 [`AGENTS.md`](AGENTS.md)。

---

## 设计理念

这些 skill 不是一堆孤立脚本，而是共享同一套方法论。理解这三点，就理解了整个仓库为什么长这样：

1. **候选池 + 接地（grounding）是硬约束。**
   `lit-review` 和 `wos-research` 都把检索到的每一篇文献先写进一个确定性维护的**候选池** `pool.json`（去重、出处台账、相关性/质量标签、获取状态）。综述里的每一条引用 `[@id]` 都必须能在池中找到一条**真实检索到、带真实 DOI/URL 的记录**——由脚本强制校验，出现"孤儿引用"即失败。这从机制上杜绝了"凭记忆编造文献"。

2. **编排复用，而非重复造轮子。**
   上层的 `lit-review` 本身几乎不直接检索或下载——它把真正的搜索、下载、OCR、入库都**委托给下层 skill 与 MCP 工具**，自己只负责把它们串成"规划 → 接地检索 → 引用滚雪球 → 概念矩阵 → 反思迭代"的回路。每个下层 skill 因此保持单一职责、可独立调用。

3. **有副作用的操作只走确定性脚本。**
   写 Zotero、维护候选池、算相关性分数这类"必须可复现、不能靠模型即兴发挥"的动作，一律由随 skill 附带的 Python 脚本完成（`import_pdf.py`、`litpool.py`、`wos_pool.py`、`relevance.py` …）。模型负责判断与编排，脚本负责落地与校验，职责分明且幂等。

---

## Skills 一览

| Skill | 角色 | 一句话 | 来源 |
|-------|------|--------|------|
| **wos-research** | 检索 | Web of Science 迭代式检索——按相关性反馈自动改写 query 直到检索质量达标 | 自研 |
| **scansci-pdf** | 检索 / 下载 | OpenAlex 搜索 + 按 DOI/arXiv 下载（13+ 源、WebVPN、Tor、Sci-Hub）+ 引文导出 | 第三方 subtree |
| **paper-fetch-skill** | 全文获取 | 已知论文的全文抓取、总结、比较、翻译、可读性核验 | 第三方 subtree |
| **mineru-ocr** | OCR | PDF/图片 → Markdown 的云端 OCR（MinerU v4 API，支持表格/公式识别） | 自研 |
| **literature-ingest** | 入库 | 单篇本地 PDF(+OCR) 幂等入库 Zotero，并在 Obsidian 建/更文献笔记 | 自研 |
| **lit-review** | 编排 | 把一个主题做成"真实文献语料 + 引用可核验的结构化综述"的端到端回路 | 自研 |

---

## 该用哪个 Skill？

按需求分流（各 skill 的 `description` 里也内建了同样的路由）：

- **想判断一个 idea / 课题方向是否已被做过，或要为课题做严谨的 WoS 检索** → `wos-research`
  （松/严三档：`quick` 查重、`standard` 通用、`deep` 为课题设计方向；核心是"检索质量系数 Q"不达标就自动改写 query 再搜。）
- **只是要按 DOI/arXiv 把论文下载下来，或按关键词/作者搜一批候选，或导出 BibTeX/RIS** → `scansci-pdf`
- **已经锁定某一篇论文，要读它、总结它、翻译它、拿它的全文** → `paper-fetch-skill`
- **手上有一份本地 PDF，想把它规范地存进 Zotero 并在 Obsidian 建文献笔记** → `literature-ingest`
- **给一个开放主题，要产出一篇多篇文献综合、每条引用可核验的综述** → `lit-review`
- **需要把扫描件/无文本层 PDF 或图片转成可检索的 Markdown** → `mineru-ocr`
- **需要 PRISMA / meta 级别的重型系统性综述** → 交给仓库外的 `deep-research`（本仓库不重复造）

---

## 各 Skill 详解

### 检索层

**`wos-research` — 相关性驱动的迭代检索。**
把"搜一次就完"升级成"带相关性反馈的闭环检索"：一条宽 query 可能返回上千篇但真相关只 ~10%，本 skill 在**无人工标注**的前提下用 BM25 + SPECTER2 委员会 + LLM 精排，给出逐篇相关性分和集合级的**检索质量系数 Q**；Q 不达标就用 Rocchio 伪相关反馈据上一轮结果改写 query（扩同义词、排噪声词）再搜，直到 ΔQ 收敛。交付一个相关性达标的 WoS 文献集 + 一份检索质量审计。需要 WoS Starter API key 和一次性置备的 SPECTER2 权重（~441MB，每机一次）。

**`scansci-pdf` — 下载与检索的重装工具（第三方）。**
一个 MCP 服务（45 个工具）驱动的学术论文下载器：13+ 下载源并行、100+ 中国高校 WebVPN、Tor、Sci-Hub 兜底，支持按 DOI/arXiv 单篇与批量（可断点续传）下载、OpenAlex 关键词/作者搜索、BibTeX/RIS/EndNote 引文导出、`.bib` 批量导入。它是 `lit-review` 下载环节的主力，也可单独当"论文下载器"用。

### 全文与 OCR 层

**`paper-fetch-skill` — 已知论文的全文获取与核验（第三方）。**
面向"我知道是哪篇，想读它"的场景：先用 `resolve_paper` 确认论文身份，再按任务意图（阅读/总结/比较/翻译/批判/核验）选择执行面，抓取后**必须验收**——绝不用搜索摘要或网页片段冒充全文，也不把 abstract-only 谎报成全文成功。附带完整的 `paper_fetch` Python 包与 `paper-fetch` MCP 服务。**不替代**开放式主题检索。

**`mineru-ocr` — 云端版面还原 OCR。**
把 PDF 或图片交给 [MinerU](https://github.com/opendatalab/MinerU) 云端 API（v4）做 OCR + 版面还原，产出带图片、可检索的 Markdown 全文，供 `literature-ingest` / `lit-review` 消费。驱动脚本 `ocr.py` 的流程：从 `MINERU_API_KEY`（环境变量或 `.env`）取 Bearer Token → `POST /file-urls/batch` 拿签名上传 URL 与 `batch_id` → `PUT` 上传 → 轮询任务状态 → 下载结果 ZIP 解压，把 `full.md` 重命名后落到独立子文件夹 `<原名>_ocr/<原名>.md`（同级 `images/`）。支持表格/公式识别（默认开）与 `--language`/`--page-range`/`--timeout` 等参数，仅依赖 `requests`。仓库内附一份示例 `testFile.pdf` 及其 OCR 输出 `testFile_ocr/` 作参照。

### 入库与编排层

**`literature-ingest` — 单篇本地 PDF → Zotero + Obsidian。**
把一份本地 PDF（可选 OCR 文件夹）**安全、幂等**地入库：抽元数据 → Zotero 查重（DOI→标题→哈希，绝不产生重复父条目/附件）→ 只经确定性脚本 `import_pdf.py`（Web API）写入 → 取回正式 Better BibTeX citekey → 在 Obsidian `10-Literature/<citekey>.md` 建一篇**只铺骨架、不自动写总结**的规范文献笔记，双向链接 Zotero/OCR。不覆盖人工正文、不删源 PDF、不回显 API key。运行需 **Zotero 桌面端 + Obsidian 同时在跑**。可由 `lit-review` 的归档阶段自动调用，也可 `/literature-ingest "<PDF 路径>"` 单独使用。

**`lit-review` — 端到端综述编排。**
仓库的"总指挥"。给一个研究主题，产出两个一等交付物：**① 经下载 + OCR 的真实文献语料**，**② 基于该语料、每条引用都可核验的结构化综述**。它本身只做编排，检索/下载/OCR/入库全部复用上面的 skill 与 MCP 工具，按"规划 → 接地检索 → 引用滚雪球 → 概念矩阵 → 反思迭代 → 接地综合"推进，每阶段有明确完成判据，gate 失败即停。三档 `quick/standard/deep` 对应不同的滚雪球深度与严谨度。

---

## 仓库结构

```
research-skills/
├─ skills/                    ← 规范源：自研 skill（每个目录一个 SKILL.md）
│  ├─ lit-review/             自研 · 综述编排      SKILL.md + scripts/litpool.py + schemas + templates + references
│  ├─ wos-research/           自研 · WoS 迭代检索  SKILL.md + scripts/{wos_pool,wos_search,relevance,model_tool,…}.py
│  ├─ literature-ingest/      自研 · 入库 Zotero    SKILL.md + scripts/import_pdf.py + schemas + templates
│  ├─ mineru-ocr/             自研 · 云端 OCR       SKILL.md + ocr.py（MinerU v4 API）+ 示例 PDF/输出
│  ├─ evidence-extraction/    自研 · 证据抽取      ┐
│  ├─ literature-synthesis/   自研 · 论证综合      │ lit-review 的证据链质量子 skill
│  ├─ review-writer/          自研 · 成稿写作      │（各含 SKILL.md + scripts + references/templates）
│  ├─ review-auditor/         自研 · 独立审计      │
│  ├─ readability-auditor/    自研 · 可读性审计    │
│  ├─ prose-editor/           自研 · 句级编辑诊断  ┘
│  └─ shared/                 跨 skill 权威副本（preflight 契约文本 + schema；无 SKILL.md，不是 skill）
├─ paper-fetch-skill/         subtree ← pf-fork/main        全文获取 skill + paper_fetch 包 + MCP 服务
├─ scansci-pdf/               subtree ← scansci-fork/master 下载 skill + scansci_pdf 包 + MCP 服务
├─ config/agents.json         agent 发现目录注册表（加新客户端只改这里）
├─ research-skills.toml       仓库级默认配置（依赖根、Python、安装目标）
├─ scripts/
│  ├─ rs.py                   安装 / 路径 CLI（list/path/install/status/doctor/run）
│  ├─ deps.py                 依赖根管理（init/install/model/env/secrets）
│  ├─ _rscore.py              两者共享的配置、发现、链接实现（纯标准库）
│  ├─ pull-upstream.ps1       同步两个 subtree 并归一化仓库布局
│  └─ lint-preflight-contract.py  强制统一 preflight 契约（扫描 skills/）
├─ tests/                     安装器 / 配置 / 路径解析的单元测试
├─ design/                    设计说明：portability.md、dependencies.md
├─ benchmarks/                preflight 行为规格
├─ AGENTS.md                  通用 agent 入口（所有客户端都读）
└─ README.md
```

> **`.agents/`、`.claude/`、`.cursor/`、`.gemini/`、`.github/skills/` 都是安装产物，已 gitignore。** 规范源永远只在 `skills/` 与两个 subtree 里；安装产物可随时删除重建。

> **本地暂存目录（已 gitignore，不随仓库分发）：** `references/`（Obsidian vault 组织范式、Zotero+Obsidian 工作流草稿）与 `backup/`（`wos-research` 的备份）是本机设计参考/备份，不是仓库的一部分；克隆时不会带上。

---

## 跨 agent 部署

**唯一规则：skill 名 = `SKILL.md` 直接父目录的 basename。** 这与 [Agent Skills 规范](https://agentskills.io/specification)一致，也是各客户端发现 skill 的方式。仓库只保留一份源码，安装器把它投影到各客户端的发现目录：

| 客户端 | 用户级目录 | 项目级目录 |
|--------|-----------|-----------|
| 通用目录（Codex / Cursor / Gemini CLI） | `~/.agents/skills/` | `.agents/skills/` |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` |
| Cursor | `~/.cursor/skills/` | `.cursor/skills/` |
| GitHub Copilot / VS Code | `~/.copilot/skills/` | `.github/skills/` |
| Gemini CLI | `~/.gemini/skills/` | `.gemini/skills/` |
| DeepSeek Harness (DSH) | `~/.dsh/skills/` | `.dsh/skills/` |

注册表在 [`config/agents.json`](config/agents.json)；新增客户端只需加一项，不用改代码。

```bash
# 1) 建依赖根（一次）
python scripts/rs.py deps init

# 2) 装到所有客户端（link 优先，失败自动 copy）
python scripts/rs.py install --agents all --scope user

# 只想装到通用目录 + Claude Code
python scripts/rs.py install --agents agents,claude --scope user --mode link

# 查看装到哪、是不是最新的
python scripts/rs.py status
python scripts/rs.py doctor
```

- **`link`（默认 `auto`）**：POSIX 建 symlink，Windows 建 junction（无需管理员权限）。源码改完即生效，单一真相源；仓库搬家后 `rs install --force` 重建即可。
- **`copy`**：物化副本，适合不允许符号链接的环境；`rs status` 会按 `SKILL.md` 哈希标出 stale，`rs install --force` 刷新。
- **`rs install` 只动自己装的东西**：目标目录存在且不是它装的副本时拒绝覆盖，除非 `--force`。
- **DSH 同时读两棵树**：`.dsh/skills` 与 `.agents/skills`，前者优先（project-dsh rank 100 / user-dsh rank 400，`.agents` 为 200 / 500）。装到 `--agents dsh` 即 `.dsh/skills`，无需再装通用目录；`rs install --agents all` 两处都会装，DSH 按优先级取 `.dsh/skills` 那份。
- **MCP 服务不在投影范围内**：`paper-fetch-skill` 与 `scansci-pdf` 的 MCP server 需要各自的启动命令与密钥，`rs install` 不代管。DSH 的接线已做成配置型 bundle：[`integrations/dsh-mcp-bundle/`](integrations/dsh-mcp-bundle/)（两个 server 共 55 个工具，装好后以 `mcp__paper_fetch__*` / `mcp__scansci_pdf__*` 出现）；其它宿主照各自 subtree 的 README 手工注册。

> **cc-switch 仍然可用，但不再是必需。** 它递归扫描仓库里所有 `SKILL.md`，因此 `skills/lit-review/SKILL.md` 仍会被部署为 `lit-review`；不过 `rs` 支持更多客户端、可指定依赖根，也不需要 cc-switch 常驻。

> **frontmatter 可移植性**：只依赖规范字段 `name` + `description`（两者必填）。`argument-hint` 等 Claude 扩展字段会被其他客户端忽略，不影响加载；不写 `allowed-tools`，避免把某家的权限模型当成通用契约。

---

## 依赖根（`research-skills-dependencies`）

所有**机器本地**的东西都放在一个目录里，默认 `~/research-skills-dependencies`，可用 `RS_DEPS_ROOT` 或 `research-skills.toml` 改：

> **为什么 skill 本身不放在这里？** 各 agent 只扫描自己的发现目录（`.claude/skills`、`.agents/skills` 等），把 skill 目录放进依赖根反而不会被发现。所以这里放的是 skill 的**依赖**（venv / 模型 / 密钥 / 缓存），skill 源码由 `rs install` 投影到各 agent 目录。如果你想要单一位置，可以把仓库 clone 到 `~/research-skills-dependencies/research-skills`，再用 `rs install --mode link` 把投影指过去。

```
~/research-skills-dependencies/
├─ config.toml              # 机器级覆盖（可选）
├─ bin/rs                   # 启动器，加进 PATH 后可直接 `rs`
├─ state/installs.json      # 每个 skill 投影到了哪里
├─ venvs/<skill>/           # 每个需要包的 skill 一个 venv
├─ models/specter2_base/    # SPECTER2 权重（~441 MB，每机一份）
├─ cache/{huggingface,pip,uv}/
├─ secrets/.env             # API key（chmod 600），不再散落在 skill 目录
└─ logs/  tmp/
```

```bash
python scripts/rs.py deps install --all     # 建 venv、装各 skill 声明的包
python scripts/rs.py deps model             # 下载 / 校验 SPECTER2
python scripts/rs.py deps env --shell bash  # 打印一致的 HF_HOME / PIP_CACHE_DIR / WOS_SPECTER_PATH
python scripts/rs.py deps secrets check     # 只报 present/missing，绝不打印值
python scripts/rs.py deps doctor            # 逐 skill 检查 venv / model / secret
```

- **每个 skill 用 `deps.json` 声明依赖**（Python 版本与包、模型、必需/可选密钥、外部应用）。`deps.py` 只按清单装，不猜。
- **Python 环境不再漂移**：`rs run <skill> <script>` 用该 skill 的 venv 运行，并注入统一的 `HF_HOME`、`PIP_CACHE_DIR`、`UV_CACHE_DIR`、`WOS_SPECTER_PATH`、`RS_SKILL_DIR`、`RS_SKILLS_ROOT`。没有 `uv` 也能用（普通 `venv` + `pip`）。
- **密钥解析顺序**：进程 env → `<deps>/secrets/.env` → 各 skill 旧 `.env`（兼容）→ Windows 注册表。仓库与 skill 目录都不应出现真实 key。
- **旧布局仍兼容**：`WOS_SPECTER_PATH`、`<skill>/.env`、`~/.cache/huggingface` 都继续被读取；只是新装机器走依赖根。

配置优先级（低 → 高）：

```
内置默认 < <repo>/research-skills.toml
        < $RS_CONFIG 或 <deps_root>/config.toml
        < RS_DEPS_ROOT 环境变量
        < 命令行参数
```

完整设计、迁移与回滚见 [`design/dependencies.md`](design/dependencies.md)；跨客户端细节见 [`design/portability.md`](design/portability.md)。

---

## 本地开发与测试

规范源在 `skills/`，开发时不必先装到全局。用 **项目级 link** 把当前工作区投影给目标客户端：

```bash
# Claude Code：让本工作区的 .claude/skills 指向 skills/（junction/symlink）
python scripts/rs.py install --agents claude --scope project --mode link

# 通用客户端：.agents/skills
python scripts/rs.py install --agents agents --scope project --mode link
```

- 投影是链接，改 `skills/` 立即生效；项目级产物已 gitignore，不污染提交。
- 跨 skill 调用用 `rs run <sibling> <script>` 或相对路径 `<skills_root>/<sibling>/...`，**不再硬编码 `~/.claude/skills`**；因此单 skill 与全链路测试看到的是同一份源码。
- 重开一个会话（或重载窗口）后，客户端才会重新扫描 skill 列表。



---

## 维护第三方 subtree

`paper-fetch-skill` 与 `scansci-pdf` 以 `git subtree` 形式 vendored 进来，分别跟踪你自己在 GitHub 上的 fork：

| 目录 | 远端 | fork |
|------|------|------|
| `paper-fetch-skill/` | `pf-fork/main` | `ArmourPiercer1/paper-fetch-skill` |
| `scansci-pdf/` | `scansci-fork/master` | `ArmourPiercer1/scansci-pdf` |

**更新流程：**先在 GitHub 上把 fork 与原作者仓库同步（fork 页面 "Sync fork" 或 `gh repo sync`），然后运行：

```powershell
pwsh scripts/pull-upstream.ps1
```

该脚本在 `git subtree pull` 之后会**重新归一化仓库布局**——这一步是必需的，因为 `git subtree pull` 通过 merge 引入上游的一切、**绕过 `.gitignore`**，会把上游提交的运行时垃圾（浏览器缓存 `GrShaderCache/`、`GraphiteDawnCache/`、`Local State`、`BrowserMetrics*`、下载的 `*.txt`、`.codex/` …）当作被跟踪文件重新塞进来。脚本因此会 untrack 一切命中 ignore 规则的文件、移除 `scansci-pdf/skill/`，再完成 merge 或补一个清理提交。它**永远不会 untrack 任何 `SKILL.md`**，所以规范 skill 始终安全。

---

## 约定

- **一个 skill 一个目录，目录名即 skill 名。** 规范源在 `skills/<name>/`；第三方 subtree 在 `<name>/skills/<name>/`。安装器按 `SKILL.md` 的父目录名投影，不读 frontmatter `name`。
- **依赖声明显式化。** 需要 Python 包 / 模型 / 密钥的 skill 在根目录放 `deps.json`；安装与自检只按清单执行，不靠临时 `pip install`。不需要包的 skill 也写一份空清单，便于 `rs deps doctor` 统一检查。
- **先自检、再开工。** `wos-research`、`literature-ingest`、`mineru-ocr` 各带一个确定性、只读的 preflight（`scripts/preflight.py`，旧的 `check_env.py` 是兼容 shim）+ 一份配置引导：它把"缺什么、谁能修、怎么修"报成清单 + 一行 JSON——能自动的（装包、置备模型、建目录）由 agent **先征得你同意再代做**，需你亲自做的（拿 key、开桌面应用）按 setup 引导逐步配。
- **Python 环境不绑 uv，也不绑某个解释器。** 首选 `rs deps install` 建的 per-skill venv；没有 uv 就用 `venv + pip`。临时命令仍可用 `uv run --no-project [--with …]`，但正式运行建议 `rs run <skill> <script>`（wos 的相关性打分须 Python 3.11/3.12）。
- **密钥只从环境读，绝不入库/回显。** 推荐放在 `<deps_root>/secrets/.env`（chmod 600）；解析顺序为 进程 env → 依赖根 `.env` → skill 旧 `.env`（兼容）→ Windows 注册表。三者都附 `.env.example` 作模板。
- **运行前置各不相同：** `wos-research` 需 `WOS_API_KEY` + SPECTER2 权重；`literature-ingest` 需 Zotero 桌面端 + Obsidian 同时在跑；`mineru-ocr` 需 `MINERU_API_KEY`；`paper-fetch`/`scansci-pdf` 需对应 MCP 服务已注册。各 skill 的 SKILL.md 开头都写明了自己的环境闸门，并先引导你跑 preflight。
