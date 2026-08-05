# research-skills

一套自用的**科研文献工作流** Claude Code / Claude Agent Skills 源码仓库。围绕一条主线组织：**从"想查一个主题"到"拿到可核验的结构化综述与整理好的文献库"**——检索、下载、OCR、入库、综述，每一环各由一个 skill 负责，彼此可独立使用，也可被上层 skill 编排成完整回路。

仓库通过 [cc-switch](https://github.com/farion1231/cc-switch) 部署到本机的 `~/.claude/skills/`；其中两个第三方 skill（`paper-fetch-skill`、`scansci-pdf`）额外注册了各自的 MCP 服务。详见下文[部署模型](#部署模型cc-switch)。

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
一个 MCP 服务（21 个工具）驱动的学术论文下载器：13+ 下载源并行、100+ 中国高校 WebVPN、Tor、Sci-Hub 兜底，支持按 DOI/arXiv 单篇与批量（可断点续传）下载、OpenAlex 关键词/作者搜索、BibTeX/RIS/EndNote 引文导出、`.bib` 批量导入。它是 `lit-review` 下载环节的主力，也可单独当"论文下载器"用。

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
├─ .claude/skills/          ← 自研 skill（既是 cc-switch 个人 skill，也是本工作区的项目 skill）
│  ├─ lit-review/           自研 · 综述编排        SKILL.md + scripts/litpool.py + schemas + templates + references
│  ├─ wos-research/         自研 · WoS 迭代检索    SKILL.md + scripts/{wos_pool,wos_search,relevance,model_tool,…}.py + …
│  ├─ literature-ingest/    自研 · 入库 Zotero      SKILL.md + scripts/import_pdf.py + schemas + templates
│  ├─ mineru-ocr/           自研 · 云端 OCR         SKILL.md + ocr.py（MinerU v4 API）+ 示例 PDF/输出
│  ├─ evidence-extraction/  自研 · 证据抽取        ┐
│  ├─ literature-synthesis/ 自研 · 论证综合        │ lit-review 的证据链质量子 skill
│  ├─ review-writer/        自研 · 成稿写作        │（各含 SKILL.md + scripts + references/templates）
│  ├─ review-auditor/       自研 · 独立审计        ┘
│  └─ shared/               跨 skill 权威副本（preflight 契约文本 + schema；无 SKILL.md，非 skill）
├─ paper-fetch-skill/       subtree ← pf-fork/main        全文获取 skill + paper_fetch 包 + MCP 服务
├─ scansci-pdf/             subtree ← scansci-fork/master 下载 skill + scansci_pdf 包 + MCP 服务
├─ scripts/
│  ├─ pull-upstream.ps1     同步两个 subtree 并归一化仓库布局（见下）
│  └─ lint-preflight-contract.py  强制统一 preflight 契约（扫描 .claude/skills/ 下各 skill）
├─ benchmarks/              preflight 行为规格
├─ .gitignore
└─ README.md
```

> **本地暂存目录（已 gitignore，不随仓库分发）：** `references/`（Obsidian vault 组织范式、Zotero+Obsidian 工作流草稿）与 `backup/`（`wos-research` 的备份）是本机设计参考/备份，不是仓库的一部分；克隆时不会带上。

---

## 部署模型（cc-switch）

cc-switch 把本仓库注册为一个 skill 源，同步时**递归扫描仓库里所有名为 `SKILL.md` 的文件**，并把每个部署到 `~/.claude/skills/<该 SKILL.md 所在文件夹的 basename>/`。也就是说——**部署后的 skill 文件夹名 = SKILL.md 直接父文件夹的名字**，而非 frontmatter 里的 `name`。因此本仓库遵循一条布局约定，让二者始终一致：

- **自研 skill**：`.claude/skills/<skill-name>/SKILL.md`（如 `.claude/skills/lit-review/SKILL.md` → 部署为 `lit-review`）。递归扫描照样命中；部署目录 = SKILL.md 直接父文件夹 basename = `<skill-name>`，与迁进 `.claude/skills/` 之前完全一致。
- **subtree skill**：`<skill-name>/skills/<skill-name>/SKILL.md`（仍在仓库根，如 `scansci-pdf/skills/scansci-pdf/SKILL.md` → 部署为 `scansci-pdf`）。上游把 skill 放在 `scansci-pdf/skill/SKILL.md`，会被部署成一个叫 `skill` 的 skill——所以本仓库刻意把它挪到 `skills/scansci-pdf/` 下。

两个 subtree skill 的 **MCP 服务**（`paper-fetch`、`scansci-pdf`）是另行手工注册在 `~/.claude.json` 里的，**不由 cc-switch 管理**。

> `.gitignore` 用 `.claude/*` + `!.claude/skills/` 精确放行：`.claude/skills/**` 被跟踪/推送（cc-switch 才扫得到），`.claude/` 下其余本地态（settings、worktrees、缓存）仍被忽略。

> **Windows 长路径**：迁进 `.claude/skills/` 让路径整体加深约 15 字符，`wos-research/references/papers/` 里打包的 ASReview 论文 OCR（长文件夹名 + 64 字符 SHA256 图片名）个别路径因此越过 260 字符 `MAX_PATH`，`git add` 会报 `Filename too long`。仓库已在本机设 `git config core.longpaths true` 解决；**该设置存于本地 `.git/config`、不随 clone/push 携带**——在 Windows 上把本仓库克隆到较深目录时需再设一次（或斟酌这份 OCR 参考件是否仍要入库）。

---

## 项目 skills（本地测试）

因为自研 skill 现在就位于仓库内的 `.claude/skills/<name>/`，在本工作区打开 Claude Code 时它们**同时**被识别为**项目 skill**——无需 push、无需 cc-switch 同步。这带来两个测试上的便利：

- **项目 skill 遮蔽同名个人 skill**：本工作区里 `/lit-review` 等命中的是仓库源码副本，而非 `~/.claude/skills/` 下 cc-switch 部署的旧副本；改完即测。
- **`${CLAUDE_SKILL_DIR}` 解析到仓库副本**：各 skill 引用自身脚本一律用 `${CLAUDE_SKILL_DIR}/scripts/...`，项目模式下它指向 `.claude/skills/<name>/`，跑的就是当前源码。

一处边界要知道：**跨 skill 调用**（如 `lit-review` 起 `wos-research` / `mineru-ocr` 的脚本或子代理）用的是硬编码的 `${HOME}/.claude/skills/<sibling>/...`，仍命中 **cc-switch 已部署副本**。所以单 skill 测试跑仓库源码，但全链路编排测试里的**兄弟 skill 仍是已部署版本**——要让兄弟也更新，push 后让 cc-switch 重新同步即可。

> 发现时机：项目 skill 在**会话启动时**加载。迁移后请**重开一个会话**（或重载窗口），`/` 列表里才会出现仓库副本。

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

- **先自检、再开工。** `wos-research`、`literature-ingest`、`mineru-ocr` 各带一个确定性、只读的 `check_env.py` + 一份配置引导（`references/setup.md` 或 `SETUP.md`）：用你指定的解释器跑自检，它把"缺什么、谁能修、怎么修"报成清单 + 一行 JSON——能自动的（装包、置备模型、建目录）由 agent **先征得你同意再代做**，需你亲自做的（拿 key、开桌面应用）按 setup 引导逐步配。
- **Python 环境不绑 uv。** 各 skill 脚本可用**任一你指定的解释器**运行，`check_env.py` 会校验你选的那个；仓库内既有命令用 `uv run --no-project [--with …]` 作免装依赖的便捷默认，但不强制——没 uv 就"指定一个解释器 + `pip install` 所需包"即可（`wos-research` 的相关性打分须 Python 3.11/3.12）。
- **密钥只从环境读，绝不入库/回显。** WoS / Zotero / MinerU 的 key 走进程环境变量或各 skill 目录下的 `.env`（均已 gitignore）；三者都附 `.env.example` 作模板，解析顺序统一为 进程 env → `.env` → Windows 注册表。
- **运行前置各不相同：** `wos-research` 需 `WOS_API_KEY` + SPECTER2 权重；`literature-ingest` 需 Zotero 桌面端 + Obsidian 同时在跑；`mineru-ocr` 需 `MINERU_API_KEY`；`paper-fetch`/`scansci-pdf` 需对应 MCP 服务已注册。各 skill 的 SKILL.md 开头都写明了自己的环境闸门，并先引导你跑 `check_env.py`。
