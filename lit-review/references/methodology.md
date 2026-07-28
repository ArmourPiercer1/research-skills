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
- **抽取式接地**：每个概念单元格附来源**原句 + 定位**（章节/页/摘要），综述只在矩阵上写。
- **说"未找到"**：证据缺失就显式标注，不补全。
- **工具不可用即声明**：若某检索/下载工具不可用，明确声明限制，不用记忆里的链接冒充"检索所得"。

> 环境注记：本机 `WebSearch`/`WebFetch` 可能被网关拦截；联网检索优先用 `mcp__deepseek_search__research`（实测可用）。学术检索主用 OpenAlex / Semantic Scholar / 引用图谱 MCP，本就比通用网页搜索更接地。
