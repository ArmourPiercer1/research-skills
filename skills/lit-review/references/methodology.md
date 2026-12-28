# 方法论 — 借鉴的核心调研思路

本文件是每个阶段"为什么这么做"的依据。整套流程 = 把经典文献综述方法（SALSA / 滚雪球 / 概念矩阵 / 饱和）用 AI deep-research 的**带反思迭代回路**串起来，并叠加所有严肃 AI 调研工具的共同地基——**检索接地**。

## 一、跨项目反复出现的通用套路（可复用 playbook）

从 STORM、GPT-Researcher、LangChain Open Deep Research、PaperQA2、AutoSurvey/SurveyForge、Elicit、Consensus、ResearchRabbit、Undermind 等提炼：

1. **先规划再检索** — 主题先拆成子问题 / 多视角 / 提纲，再逐项去查。对应**阶段 0**。（STORM 的多视角提问、GPT-R 的 planner、Open Deep Research 的 supervisor 分解。）
2. **检索接地、模型其次** — 只从真实检索到的候选池里引用；模型从命中结果中"挑"，铸不出 DOI。这是**防幻觉的地基**，对应**候选池 + 阶段 7 check**。（Elicit / Consensus / PaperQA 的共性：先搜真实库，再让模型开口。）
3. **带反思的迭代** — search → read → 反思"还缺什么" → 生成新查询，循环 N 轮；多轮胜过一次过。对应**阶段 6 回到 1/3**。（local-deep-researcher、PaperQA agent loop、dzhng/deep-research 的 breadth/depth 递归。）
4. **引用图谱滚雪球** — 从种子沿 后向参考 + 前向被引 + 相似/共被引 扩展，命中回灌种子再滚。对应**阶段 3**。（ResearchRabbit、Connected Papers = Wohlin snowballing。）
5. **先做带引用的证据笔记 / 概念矩阵，写作只看笔记** — 每篇先变成"打分/带定位的证据片段"，综述只在这些片段上写。对应**阶段 5→6**，是**最强的接地/防伪造杠杆**。（PaperQA 的 "gather evidence + score"、GPT-R 的 per-source notes = Webster & Watson 概念矩阵。）
6. **两段式相关性** — 便宜的高召回（关键词 / embedding / 图邻近）→ 昂贵的高精度（LLM 按纳入标准逐篇打分）。对应**阶段 1（召回）→ 阶段 2（精排）**。（Consensus 三段式、PaperQA 的 RCS 打分。）
7. **显式停止 / 饱和** — 完备性估计、滚雪球饱和、概念饱和、预算上限；到顶就报告置信度与缺口，不假装完整。对应**阶段 3 与阶段 6 的停止判据**。（Undermind 的完备性估计。）

## 二、四个经典方法（实用重述 + 对应阶段）

### SALSA — 综述四步骨架（Grant & Booth 2009）
**Search → AppraisaL → Synthesis → Analysis**。轻量版的诀窍不是砍步骤，而是四步都做、都做浅：少量高质量查询、快速启发式评估、一张矩阵综合、三五段主题分析。用参数（查询数 / 源上限 / 迭代轮数）调节深浅。→ 顶层阶段划分（1=Search，2=AppraisaL，5–6=Synthesis+Analysis）。
- 出处：Grant, M. J., & Booth, A. (2009). *Health Information & Libraries Journal*, 26(2), 91–108. DOI: `10.1111/j.1471-1842.2009.00848.x`。

### Snowballing — 引用滚雪球（Wohlin 2014）
先靠关键词检索得到**多样化的种子集**（刻意跨作者/期刊，降偏倚），再对每篇纳入项做**后向**（扫参考文献）+ **前向**（看谁引用它）；新命中用同一套准入标准即时筛。省力技巧：读**引用出现处的上下文**（被当背景带过还是被重点讨论）判去留。**停止 = 一整轮前后向不再产出新的相关论文（饱和）**。→ 阶段 3。
- 出处：Wohlin, C. (2014). *EASE '14*, Article 38. DOI: `10.1145/2601248.2601268`。
- 本环境用 zotero MCP 的 `get_references`(后向) / `get_citations`(前向) / `find_related`(相似) 落地。

### Concept Matrix — 概念矩阵（Webster & Watson 2002）
综合要**以概念为中心**（concept-centric）而非以作者为中心：不写"A 说 X，B 说 Y"，而是 **行=论文、列=概念/维度**，单元格填"这篇在此维度说了什么"；写作时**逐列横读**自然得到分主题综合。→ 阶段 5（抽取）→ 阶段 6（按列综合）。矩阵单元格的 原句+定位 也是"每条结论可溯源"的载体。
- 出处：Webster, J., & Watson, R. T. (2002). *MIS Quarterly*, 26(2), xiii–xxiii.（AIS eLibrary 可获取。）

### Saturation — 饱和 / 停止判据
三条互补信号取先到者：**① 滚雪球饱和**（新一轮无新相关文献）；**② 概念饱和**（矩阵不再加新列、也不再给已有列加实质新证据）；**③ 预算硬顶**（max_sources / iterations / queries）。规则：**（饱和 OR 预算到顶）且覆盖检查通过 → 停**；预算到顶但覆盖不达标 → **显式标注缺口**，不假装完整。→ 阶段 3、阶段 6。

## 三、来源质量评估（阶段 2 用的轻量启发式）
别做重型 critical appraisal，用快速打分（CRAAP 变体 + 学术信号）：
- **Currency 时效** — 是否在协议时间窗内（+ 少量奠基性旧文例外）。
- **Relevance 相关** — 是否直接回答某个子问题。
- **Authority 权威** — 同行评审？出版商/作者背景？**arXiv 等预印本标注"未经同行评审"**。
- **Accuracy 可核验** — 有数据/方法、可复核。
- **Purpose 目的** — 原始研究 vs 软文/立场文。
- 叠加学术信号：**引用速率**（citations/year，抵消新论文引用少）、**venue 完整性**（是否被 DOAJ/Scopus 收录；掠夺性红旗：假影响因子、承诺极快录用——参考 Think-Check-Submit / DOAJ）、**是否被 ≥2 个独立来源印证**（候选池 provenance 有多条路径即为佐证信号）。
- 打成 `high / med / low` 三档写回候选池；low 且单一来源的结论在综述里加置信标注。

## 四、防幻觉引用（最重要，写死在 SKILL.md guardrail）
所有严肃工具的共性，本 skill 用**候选池 + `litpool.py check`** 落地：
- **检索接地**：只引用候选池里存在的真实记录；模型无法凭空造 DOI。
- **全文接地**：正式报告（standard/deep）只引用**已获取全文**的文献（`acquisition=acquired`）——报告须基于全文撰写，仅摘要/未获取者进"覆盖局限"、不作论据。由 `litpool.py check --require-fulltext` 强制（quick 速览是摘要级例外）。
- **抽取式接地**：每个概念单元格附来源**原句 + 定位**（章节/页），原句来自**全文**；综述只在矩阵上写。
- **说"未找到"**：证据缺失就显式标注，不补全。
- **工具不可用即声明**：若某检索工具或本地全文缺失，明确声明限制，不用记忆里的链接冒充"检索所得"。

## 五、WoS 强化检索的方法论依据（可选增强）

`wos-research` 的三个触点（见 [SKILL.md「WoS 强化检索」](../SKILL.md#wos-boost)）不是另起炉灶，而是把三条检索学原理接到既有回路上：

- **摸底 vs 系统检索（scoping vs comprehensive）** — 情报学与循证综述指南（Booth et al. 2022；Cochrane ch.4；EUnetHTA）一致区分二者：不熟悉领域时应**先做 scoping**（少量精准词、偏精确），目的是学术语、锚定种子、探量级，而非穷尽召回。这正是**触点 A 用 wos-research `quick` 档而非 `deep` 档**的理由——先建立领域理解，把"判断深度是否匹配"留到懂了之后（触点 C），而不是在还不懂时就深检。
- **混合检索（database + snowballing）** — Mourão et al.(2020) 表明"数据库检索建种子 + 一轮前后向滚雪球"可达 90–100% 召回；Wohlin(2014) 强调多样高质量种子集是滚雪球成败关键。lit-review 现有 = 宽数据库（OpenAlex/S2）+ 滚雪球；WoS **触点 A/B** 补的是"严谨、相关性分级"的那条数据库臂，并给滚雪球提供更纯的种子（呼应 §二 Snowballing）。
- **Q 是精度/主题一致性代理，不是召回或饱和** — wos-research 的 Q（`0.35·topk + 0.30·share + 0.25·centroid + 0.10·jaccard`，无标签）度量的是**结果集主题一致性/精度**，**不能**代表召回率或领域完备性（高 Q 可能只是查询过窄、文献同质、漏掉另一套术语）。故 **触点 C** 里 Q 只作两用：判查询是否漂移、给"这批检索有多聚焦"一个可辩护的数字。真正的**饱和信号是滚雪球/数据库臂的边际新增 included ≈ 0**（§二 Saturation ①）——Q 至多在覆盖局限里佐证"这条臂主题聚焦"，**绝不**据单一 Q 声称"已检索完整/达到召回/领域饱和"。（这正是路线图 §4 要求把 Q 与 coverage 分开的点。）
- 出处：Booth, A. (2010). *Int J Technol Assess Health Care*, 26(4), 431–435；Mourão, E., et al. (2020). *Information and Software Technology*, 123, 106294；Booth, A., Sutton, A., & Papaioannou, D. (2022). *Systematic Approaches to a Successful Literature Review* (3rd ed.), SAGE。

## 六、证据链与综述类型（质量升级的方法论依据）

把"检索接地"往前推一层——不止**引用**要接地，**结论**也要接地、且**强度可校准、来源可分离、成稿可审计**。这是本轮质量升级的方法论主线（对应路线图 §5–§9），落成"证据账本 → 论点账本 → 独立审计"链：

- **证据账本（evidence ledger）** — 把 Webster–Watson 概念矩阵的单元格从"一句 claim"细化为**多条带 `claim_type / directness / assumptions / limitations / setting` 的证据单元**。理由：过度压缩会丢掉方法适用条件、样本/基线、理论假设、正反结果——而"把某设定下成立说成普遍成立"正是最常见的越界。保留这些字段，下游才判得了"这条证据能撑多强的结论"。
- **论点账本（claim ledger）+ 强度校准** — 综合不再"从矩阵直接写文章"，而先把证据组织成 claim，按证据**定级**（strong 需多条独立直接证据；间接/单源/二手/作者观点撑不起 strong），并把**文献证据 / 项目观察 / 工程推断 / 待验证假设**分四通道。理由：区分"文献说的"与"我推断的"是研究诚实性的底线；强度校准让"可能"不被写成"显著优于"。
- **独立审计（review-auditor）** — 写作与审计**不共享思维链**（独立子代理），逐句核验引用证据是否真支撑论断、是否缺限定、范围是否被放大，并对高风险比较词强制额外审计。理由：自己写、自己查抓不出自己的越界；一道结构上独立的关卡才挡得住 §15 那类过强结论。
- **篇章计划 + 可读性审计（plan-first writer + readability-auditor）** — `证据正确 ≠ 论证清楚 ≠ 人类易读`。事实链完善后仍会放行"正确但难读"（超长段、引用墙、限定淹没主线、论据到工程结论缺显式 warrant）。故写作先 **plan 再 draft**：把 reader model、message hierarchy、修辞角色、warrant 变成一等磁盘产物（`plan.py check` 门控），再由**独立于事实审计**的 `readability-auditor` 并行把守第二道闸（密度指标 + 结构存在性 + 语义连贯 + 修订对事实的保护）。理由：两审计优化目标不同，同一 agent 兼判会把"正确"误当"清楚"；且**不加自由重写节点**（会破坏 claim↔证据↔引用↔强度），只做受约束修订。依据：Gopen–Swan 读者期望、Kintsch 构建–整合、Mann–Thompson RST、Toulmin warrant、Webster–Watson 概念中心（升级文档 §8）。
- **综述类型（review type）** — quick/standard/deep 只表**工作量**，不表**方法学类型与用途**。同一主题，为决策选型 vs 为引言综述 vs 为申请找缺口，应有不同结构与不同"可下什么结论"的边界（`claim_scope`）。故立题即定 `review_type` 并在报告头声明用途——避免"用领域级口吻表达项目级判断""以综述形式输出技术决策备忘"。
- **可观测性与 fail-closed** — 关键约束若只写在 skill 自然语言里，会因上下文压缩/子代理换模型/gate 未跑而静默失效。故每道闸由**脚本非零退出**兜底、每次运行写 `run-manifest.json` 记 skill commit/模型/工具/gate 退出码/fallback——事后可归因是 skill 还是 harness 出问题（路线图 §10 Phase 0）。
- 出处：Webster & Watson (2002) 概念矩阵；Booth et al. (2022) 证据分级与 appraisal；本链的工程化（确定性脚本闸 + 类型化磁盘接缝 + 独立审计上下文）是本仓库对这些方法的落地。

> 环境注记：本机 `WebSearch`/`WebFetch` 可能被网关拦截；联网检索优先用 `mcp__deepseek_search__research`（实测可用）。学术检索主用 OpenAlex / Semantic Scholar / 引用图谱 MCP，本就比通用网页搜索更接地。
