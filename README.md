# research-skills

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

一套**科研文献工作流** Agent Skills 源码仓库。围绕一条主线组织：**从"想查一个主题"到"拿到可核验的结构化综述与整理好的文献库"**——检索、OCR、证据抽取、综合、审计、入库，每一环各由一个 skill 负责，彼此可独立使用，也可被上层 skill 编排成完整回路。

仓库遵循 [Agent Skills 规范](https://agentskills.io/specification)：每个 skill 就是一个含 `SKILL.md` 的目录，因此**不绑定某个特定 agent**。规范源统一放在 `skills/`，由 `scripts/rs.py` 按需投影到 `.agents/skills`（Codex / Cursor / Gemini CLI / VS Code 通用）、`.claude/skills`、`.cursor/skills`、`.dsh/skills`（DeepSeek Harness）等客户端目录；所有机器本地的依赖（Python venv、SPECTER2 权重、缓存、密钥）统一收进一个**依赖根**，默认 `~/research-skills-dependencies`。详见[跨 agent 部署](#跨-agent-部署)与[依赖根](#依赖根research-skills-dependencies)。

> **本仓库不提供文献下载能力。** 下载/全文获取方案请自备——机构正版渠道、你自己写的脚本、订阅服务或任何合规来源都行；仓库的 skill 只消费**本地已有的 PDF / Markdown**，不内置、不代管任何下载器、镜像站、代理或绕过付费墙的配置。把语料放进工作目录，`mineru-ocr`、`evidence-extraction`、`literature-ingest` 与 `lit-review` 就能直接用。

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
   上层的 `lit-review` 本身几乎不直接检索或取全文——它把真正的搜索、OCR、证据抽取、入库都**委托给下层 skill**，语料则由**你自备的下载方案**提供；它只负责把这些串成"规划 → 接地检索 → 引用滚雪球 → 语料接入 → 反思迭代"的回路。每个下层 skill 因此保持单一职责、可独立调用。

3. **有副作用的操作只走确定性脚本。**
   写 Zotero、维护候选池、算相关性分数这类"必须可复现、不能靠模型即兴发挥"的动作，一律由随 skill 附带的 Python 脚本完成（`import_pdf.py`、`litpool.py`、`wos_pool.py`、`relevance.py` …）。模型负责判断与编排，脚本负责落地与校验，职责分明且幂等。

---

## Skills 一览

| Skill | 角色 | 一句话 | 来源 |
|-------|------|--------|------|
| **wos-research** | 检索 | Web of Science 迭代式检索——按相关性反馈自动改写 query 直到检索质量达标 | 自研 |
| **mineru-ocr** | OCR | PDF/图片 → Markdown：云端 API 与本机模型二选一，按硬件推荐后端（表格/公式识别） | 自研 |
| **literature-ingest** | 入库 | 单篇本地 PDF(+OCR) 幂等入库 Zotero，并在 Obsidian 建/更文献笔记 | 自研 |
| **lit-review** | 编排 | 把一个主题做成"真实文献语料 + 引用可核验的结构化综述"的端到端回路 | 自研 |

---

## 该用哪个 Skill？

按需求分流（各 skill 的 `description` 里也内建了同样的路由）：

- **想判断一个 idea / 课题方向是否已被做过，或要为课题做严谨的 WoS 检索** → `wos-research`
  （松/严三档：`quick` 查重、`standard` 通用、`deep` 为课题设计方向；核心是"检索质量系数 Q"不达标就自动改写 query 再搜。）
- **要把论文下载下来、或按 DOI/arXiv 抓全文** → 用**你自己的下载方案**；本仓库不提供，下载完把 PDF 放进工作目录即可
- **手上有一份本地 PDF，想把它规范地存进 Zotero 并在 Obsidian 建文献笔记** → `literature-ingest`
- **给一个开放主题，要产出一篇多篇文献综合、每条引用可核验的综述** → `lit-review`
- **需要把扫描件/无文本层 PDF 或图片转成可检索的 Markdown** → `mineru-ocr`
- **需要 PRISMA / meta 级别的重型系统性综述** → 交给仓库外的 `deep-research`（本仓库不重复造）

---

## 各 Skill 详解

### 检索层

**`wos-research` — 相关性驱动的迭代检索。**
把"搜一次就完"升级成"带相关性反馈的闭环检索"：一条宽 query 可能返回上千篇但真相关只 ~10%，本 skill 在**无人工标注**的前提下用 BM25 + SPECTER2 委员会 + LLM 精排，给出逐篇相关性分和集合级的**检索质量系数 Q**；Q 不达标就用 Rocchio 伪相关反馈据上一轮结果改写 query（扩同义词、排噪声词）再搜，直到 ΔQ 收敛。交付一个相关性达标的 WoS 文献集 + 一份检索质量审计。需要 WoS Starter API key 和一次性置备的 SPECTER2 权重（~441MB，每机一次）。

### 全文与 OCR 层

**`mineru-ocr` — 版面还原 OCR（云端或本地）。**
把 PDF 或图片转成带图片、可检索的 Markdown 全文，供 `literature-ingest` / `lit-review` 消费。**两条路线、一个入口**：

- **云端**：交给 [MinerU](https://github.com/opendatalab/MinerU) v4 API（`MINERU_API_KEY`）——从 key 取 Bearer Token → `POST /file-urls/batch` 拿签名上传 URL 与 `batch_id` → `PUT` 上传 → 轮询 → 下载 ZIP，把 `full.md` 落到 `<原名>_ocr/<原名>.md`（同级 `images/`）。零安装，仅依赖 `requests`；文档会上送第三方。
- **本地**：`scripts/catalog.json` 里登记的本机模型——MinerU 本地档（basic / standard+advanced VLM）、PaddleOCR-VL 0.9B、PP-StructureV3、Marker 由本 skill 直接驱动；DeepSeek-OCR / dots.ocr / olmOCR-2 / Granite-Docling 给配方。**免 key、可离线、版本可复现**。

选型不靠猜：`scripts/probe.py` 只读探测 CPU/内存/显存/磁盘，`scripts/recommend.py` 按文档类型（论文/扫描件/公式/表格/多语种…）与 `--privacy local` 给排序、门槛与安装命令。`--backend <id>` 分发；`--list` 看本机就绪状态。三种 adapter 决定这 skill 能否替你把活干完：`builtin`（云端）、`cli`（厂商 CLI + 产物归一化）、`manual`（只给配方，选到它退出码 3，不假装成功）。每次运行都写 `_ocr.json`（后端/命令/耗时/许可）作为可审计证据。整体只依赖标准库与 `requests`；示例 `testFile.pdf` 及其 OCR 输出 `testFile_ocr/` 仍在仓库内作参照。详见 [skills/mineru-ocr/references/local-models.md](skills/mineru-ocr/references/local-models.md) 与 [cloud-providers.md](skills/mineru-ocr/references/cloud-providers.md)。

### 入库与编排层

**`literature-ingest` — 单篇本地 PDF → Zotero + Obsidian。**
把一份本地 PDF（可选 OCR 文件夹）**安全、幂等**地入库：抽元数据 → Zotero 查重（DOI→标题→哈希，绝不产生重复父条目/附件）→ 只经确定性脚本 `import_pdf.py`（Web API）写入 → 取回正式 Better BibTeX citekey → 在 Obsidian `10-Literature/<citekey>.md` 建一篇**只铺骨架、不自动写总结**的规范文献笔记，双向链接 Zotero/OCR。不覆盖人工正文、不删源 PDF、不回显 API key。运行需 **Zotero 桌面端 + Obsidian 同时在跑**。可由 `lit-review` 的归档阶段自动调用，也可 `/literature-ingest "<PDF 路径>"` 单独使用。

**`lit-review` — 端到端综述编排。**
仓库的"总指挥"。给一个研究主题，产出两个一等交付物：**① 你自备的 PDF 经 OCR 后的真实文献语料**，**② 基于该语料、每条引用都可核验的结构化综述**。它本身只做编排，检索/OCR/入库全部复用上面的 skill，按"规划 → 接地检索 → 引用滚雪球 → 语料接入 → 证据账本 → 论点账本 → 成稿 → 独立审计"推进，每阶段有明确完成判据，gate 失败即停。三档 `quick/standard/deep` 对应不同的滚雪球深度与严谨度。

---

## 仓库结构

```
research-skills/
├─ skills/                    ← 规范源：自研 skill（每个目录一个 SKILL.md）
│  ├─ lit-review/             自研 · 综述编排      SKILL.md + scripts/litpool.py + schemas + templates + references
│  ├─ wos-research/           自研 · WoS 迭代检索  SKILL.md + scripts/{wos_pool,wos_search,relevance,model_tool,…}.py
│  ├─ literature-ingest/      自研 · 入库 Zotero    SKILL.md + scripts/import_pdf.py + schemas + templates
│  ├─ mineru-ocr/             自研 · OCR（云/本地）  SKILL.md + ocr.py + scripts/{catalog.json,probe,recommend}.py
│  ├─ evidence-extraction/    自研 · 证据抽取      ┐
│  ├─ literature-synthesis/   自研 · 论证综合      │ lit-review 的证据链质量子 skill
│  ├─ review-writer/          自研 · 成稿写作      │（各含 SKILL.md + scripts + references/templates）
│  ├─ review-auditor/         自研 · 独立审计      │
│  ├─ readability-auditor/    自研 · 可读性审计    │
│  ├─ prose-editor/           自研 · 句级编辑诊断  ┘
│  └─ shared/                 跨 skill 权威副本（preflight 契约文本 + schema；无 SKILL.md，不是 skill）
├─ config/agents.json         agent 发现目录注册表（加新客户端只改这里）
├─ research-skills.toml       仓库级默认配置（依赖根、Python、安装目标）
├─ scripts/
│  ├─ rs.py                   安装 / 路径 CLI（list/path/install/status/doctor/run）
│  ├─ deps.py                 依赖根管理（init/install/model/env/secrets）
│  ├─ _rscore.py              两者共享的配置、发现、链接实现（纯标准库）
│  └─ lint-preflight-contract.py  强制统一 preflight 契约（扫描 skills/）
├─ tests/                     安装器 / 配置 / 路径解析的单元测试
├─ design/                    设计说明：portability.md、dependencies.md
├─ benchmarks/                preflight 行为规格
├─ LICENSE                    MITNC-1.0（MIT + 排除 Anthropic 相关实体）
├─ AGENTS.md                  通用 agent 入口（所有客户端都读）
└─ README.md
```

> **`.agents/`、`.claude/`、`.cursor/`、`.gemini/`、`.github/skills/` 都是安装产物，已 gitignore。** 规范源永远只在 `skills/` 里；安装产物可随时删除重建。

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
- **不带任何下载器或 MCP 下载服务**：本仓库只投影 skill 目录。检索类 MCP（Semantic Scholar、引用图谱、Zotero 等）由你按各自宿主的文档自行接入；`rs install` 不碰 MCP 配置。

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

## 语料从哪来（自带下载方案）

仓库**不含**下载组件，这是有意的合规选择。`lit-review` 与 `evidence-extraction` 只认一个约定：

| 约定 | 说明 |
|------|------|
| `<工作目录>/pdfs/<id>.pdf` | 你下载/导出的 PDF，`<id>` 用池内 citekey（或 DOI 规范化后的标识） |
| `<工作目录>/ocr/<id>/<id>.md` | PDF 的 Markdown 全文（自有工具产出，或由 `mineru-ocr` OCR 得到） |
| 池字段 `setpath --pdf/--ocr` | 把上述真实路径登记进 `pool.json`，之后所有校验都以它为准 |

`mineru-ocr` 只负责"本地 PDF → Markdown"，不负责取 PDF。任何"缺全文"的条目一律降级为 `abstract-only` 并记 `reason`，绝不会用搜索摘要冒充全文——这条闸门与下载器无关，链路里始终成立。

---

## 许可（MITNC-1.0）

本仓库以 **MIT + NO CLAUDE License（MITNC-1.0）** 发布：除 **Anthropic, PBC 及其关联实体**（含其雇员/承包商代表其行事，以及其运营的爬虫、训练/评测流水线、模型与产品）之外，任何人获得与 MIT 相同的权利——可自由使用、复制、修改、合并、发布、分发、再许可和销售，包括商业用途。

对 Anthropic 相关实体**不授予任何权利**，并明确保留文本与数据挖掘权（含 EU DSM 指令 2019/790 第 4(3) 条）。完整条款见 [LICENSE](LICENSE)；原文与版本说明见 [the-shop/mitnc](https://github.com/the-shop/mitnc)（其上另有面向"任何限制公共研究的 AI 实验室"的 MITNC-1.1，本仓库选用点名排除 Anthropic 的 1.0）。

SPDX 标识：`LicenseRef-MITNC-1.0`。

---

## 约定

- **一个 skill 一个目录，目录名即 skill 名。** 规范源在 `skills/<name>/`。安装器按 `SKILL.md` 的父目录名投影，不读 frontmatter `name`；每个 `SKILL.md` 的 `license` 字段统一写 `MITNC-1.0`。
- **依赖声明显式化。** 需要 Python 包 / 模型 / 密钥的 skill 在根目录放 `deps.json`；安装与自检只按清单执行，不靠临时 `pip install`。不需要包的 skill 也写一份空清单，便于 `rs deps doctor` 统一检查。
- **先自检、再开工。** `wos-research`、`literature-ingest`、`mineru-ocr` 各带一个确定性、只读的 preflight（`scripts/preflight.py`，旧的 `check_env.py` 是兼容 shim）+ 一份配置引导：它把"缺什么、谁能修、怎么修"报成清单 + 一行 JSON——能自动的（装包、置备模型、建目录）由 agent **先征得你同意再代做**，需你亲自做的（拿 key、开桌面应用）按 setup 引导逐步配。
- **Python 环境不绑 uv，也不绑某个解释器。** 首选 `rs deps install` 建的 per-skill venv；没有 uv 就用 `venv + pip`。临时命令仍可用 `uv run --no-project [--with …]`，但正式运行建议 `rs run <skill> <script>`（wos 的相关性打分须 Python 3.11/3.12）。
- **密钥只从环境读，绝不入库/回显。** 推荐放在 `<deps_root>/secrets/.env`（chmod 600）；解析顺序为 进程 env → 依赖根 `.env` → skill 旧 `.env`（兼容）→ Windows 注册表。三者都附 `.env.example` 作模板。
- **运行前置各不相同：** `wos-research` 需 `WOS_API_KEY` + SPECTER2 权重；`literature-ingest` 需 Zotero 桌面端 + Obsidian 同时在跑；`mineru-ocr` **需要"云端 key"或"本地 OCR 运行时"中的一个**（两条路互补，`capabilities.ocr` 是二者的并集）；而**取全文**这件事不在本仓库内——用你自己的下载方案拿到 PDF 后再交给下游 skill。各 skill 的 SKILL.md 开头都写明了自己的环境闸门，并先引导你跑 preflight。
