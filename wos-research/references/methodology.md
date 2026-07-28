# 方法论 — 相关性判断的理论与算法

本文件是 wos-research 每个"为什么这么做"的依据。核心目标：**在无人工标注下，给一次 WoS 检索结果集一个"主题相关性系数"评判检索质量**，并据此迭代改写 query。整套方法 = 把信息检索（IR）的无监督相关性评估 + Rocchio 伪相关反馈，嫁接到 ASReview 的 active-learning 委员会框架上（用人造伪标签替代人打标）。

## 一、问题与约束

- **无标签**：用户给一个主题，WoS 返回 N 篇，但无"哪些真相关"的标注。经典 Precision/Recall 需要分母（total relevant）未知 → 必须用无监督估计。
- **Starter API 限制**：WoS Starter 不返回摘要、Keywords Plus、WC 类别。摘要通过 OpenAlex/Crossref/S2 富化（见 [tool-map.md](tool-map.md)）；缺摘要的条目降权打分（见 §五）。
- **目标产物**：① 每篇 per_doc ∈[0,1]；② 集合级 Q ∈[0,1]（用户要的"相关性系数"）；③ 下一轮 query 的改写建议。

## 二、逐篇相关性 per_doc（委员会，[0,1]）

两路打分加权融合：

### 2.1 BM25（词法通道，主）
$$\text{score}(D,Q)=\sum_{i}\text{IDF}(q_i)\cdot\frac{f(q_i,D)(k_1+1)}{f(q_i,D)+k_1(1-b+b\,\frac{|D|}{\text{avgdl}})}$$
- k1=1.5（词频饱和）、b=0.75（长度归一）；IDF 用 `ln(1+(N-n+0.5)/(n+0.5))` 平滑，永不负。
- 文档 = title + 富化摘要 + 作者关键词拼接；query = 主题句切词（去停用词）。
- N/df 用本批结果集估算（批内 IDF）。分数 min-max 归一化到 [0,1]。
- 选 BM25 而非纯 TF-IDF：BM25 是 WoS `TS=` 内部排序的事实标准，对长文档更稳。
- 出处：Robertson & Zaragoza 2009；Elastic "Practical BM25"。

### 2.2 SPECTER2（语义通道）
$$\text{sem}(q,d)=\cos(\mathbf v_q,\mathbf v_d),\quad \mathbf v=E_{\text{SPECTER2}}(\cdot)$$
- 模型 `allenai/specter2_base`（768 维，citation 训练，论文专用）。
- 文档编码 `"<title> [SEP] <abstract>"`（SPECTER 约定）；query 编码为主题句（无 [SEP]）。
- cosine 截断到 [0,1]。首次运行下载权重到 HF 缓存。
- 选 SPECTER2 而非通用 SBERT：citation 训练使其对"同主题不同表述"更鲁棒。
- 出处：Cohan et al. ACL 2020 (SPECTER)；SPECTER2 on HuggingFace。

### 2.3 融合
$$\text{per\_doc}=w_{\text{bm25}}\cdot\text{BM25}_{\text{norm}}+w_{\text{sem}}\cdot\text{sem}$$
- 默认 0.5/0.5；quick 档偏 BM25（0.7/0.3，省时），deep 等权。
- 记 disagreement = |bm25_norm − sem_cos|：两路分歧大的篇优先送 LLM 精排。

### 2.4 LLM 精排（边界/分歧篇）
对两类条目调 Claude 调分：(a) disagreement > 0.2；(b) per_doc ∈ [τ−0.1, τ+0.1]。主 agent 读 title+abstract+关键词，按聚焦问题判相关性 ∈[0,1] + 一词理由，**替换**委员会分作最终 per_doc。仅精排边界子集，token 可控。

## 三、集合相关性系数 Q（无标签，[0,1]）

四个无监督信号加权合成：

| 信号 | 计算 | 含义 |
|---|---|---|
| `topk_score` | top-K per_doc 均值（K 默认 50） | 头部命中质量 |
| `share_relevant` | per_doc ≥ τ 的占比 | 相关密度 |
| `centroid_cos` | 文档向量质心 vs query 向量 cosine | 整体贴题度（漂移检测）|
| `kw_jaccard` | query 词 ∩ 结果集聚合词 / 并集 | 术语对齐 |

$$Q=0.35\cdot\text{topk}+0.30\cdot\text{share}+0.25\cdot\text{centroid}+0.10\cdot\text{jaccard}$$

**理论依据**：
- centroid-based relevance（Patel et al. Polibits 2019；Lamsiyah et al. ESWA 2021 的 IWCS）——结果集质心与 query 的余弦是无标签相关性的标准估计。
- Jaccard 退化 = 漂移信号（DIALOGUE 2023 topic-drift survey）。
- share_relevant = Precision 的无标签代理（用 τ 阈值化 per_doc 当伪标签）。
- topk_score = 头部精度代理（WoS 自身按相关性排序，头部质量反映 query 命中度）。

Q 跨迭代成时间序列，ΔQ < ε 即收敛（见 §六）。

## 四、Rocchio 风格 query 改写（每轮）

经典 Rocchio 相关反馈（α=1, β=0.75, γ=0.2，PRF 一轮）：
$$\vec q_m=\alpha\vec q_0+\beta\frac{1}{|D_r|}\sum_{d\in D_r}\vec d-\gamma\frac{1}{|D_{nr}|}\sum_{d\in D_{nr}}\vec d$$
- **伪标签**：per_doc 高的 top-k = Dr（伪相关），per_doc 低的 bottom-k = Dnr（伪不相关）。
- **扩展词**：`β·tfidf_Dr` 高且当前 query 未含的词 → OR 加入 TS=（提召回）。
- **排除词**：`γ·tfidf_Dnr` 高且 Dr 中罕见的词 → `NOT (...)` 追加（提精度）。
- 候选词用 vendored ASReview `Tfidf`（ngram=(1,2), sublinear_tf, max_df=0.95，ELAS u4 配置）抽取词表与 tf-idf。
- relevance.py `suggest` 产出两个排序列表 + 理由；主 agent（LLM）组织成合法 WoS query。
- 出处：Rocchio 1971；Buckley/Salton/Allan TREC；PRF 一轮安全、二轮边际。

## 五、ASReview 复用与适配（关键差异）

ASReview v2 是**有监督** active learning（人打标→重训分类器→重排）。本 skill **无人工标签**，适配：

| ASReview 概念 | 本 skill 替代 |
|---|---|
| 人打标 label∈{0,1} | per_doc ≥ τ 阈值化伪标签 + LLM 精排边界篇 |
| 分类器 predict_proba | 委员会 per_doc（BM25+SPECTER2 融合）|
| querier Max（按 proba 降序）| 直接用 Max 按 per_doc 重排结果 |
| querier HybridMaxUncertainty | 启发"分歧篇优先送 LLM 精排" |
| stopper NConsecutiveIrrelevant | 直接 vendor 作停止准则 3 |
| feature Tfidf | 仅作 Rocchio 候选词源，**非** BM25 替代 |
| metrics wss | v2 已删，自写 `wss_at_recall`（备选评估）|

ASReview 默认 ELAS u4 = SVM + TF-IDF bigrams + max querier + balanced(ratio=9.8)，SYNERGY 调参 + 专家启发式选定。本 skill 不照搬 SVM（无标签下 SVM 无监督训练意义有限），但采纳其"TF-IDF bigrams 候选词 + max 重排 + 连续无关停止"的工程经验。

vendor 的类（Apache-2.0，版权头保留）：`scripts/asreview_compat/{feature_extractors,queriers,stoppers,balancers,metrics,mixin}.py`。

## 六、停止准则（三档，见 [modes.md](modes.md)）

每轮后判停，任一触发即停：
1. **Q 达标**：Q ≥ Q_threshold[mode]。
2. **收敛**：连续 2 轮 |ΔQ| < ε（ε=0.03）——再迭代无收益。
3. **连续不相关**：本轮新入库中连续 N 篇 per_doc < τ（vendor `NConsecutiveIrrelevant`）。
4. **预算硬顶**：max_queries / max_records 触顶。

预算到顶但 Q 不达标 → 显式"覆盖不足"，交付已达最大相关性子集 + 缺口，**不假装完整**（照搬 lit-review 覆盖局限声明）。

停止理论依据：SAFE procedure（Boeije & van de Schoot, Syst Rev 2024）、连续无关规则（HTA 综述中 7% 规则达 ~98% 召回）、统计停止（点过程拟合 95% 召回秩）。

## 七、缺摘要降级规则（Starter 约束）

WoS Starter 不返回摘要。abstract_enrich.py 按 DOI 三级回退（OpenAlex→Crossref→S2）补齐后：
- 有摘要：BM25 + SPECTER2 双通道融合，正常 per_doc。
- 无摘要（富化失败）：仅 BM25（title+keywords），per_doc 降权 ×0.7，标 `abstract_source:"none"`，优先送 LLM 精排。
- Q 的 `share_relevant` 分母仍含无摘要篇（反映真实覆盖），但 `centroid_cos` 与 `topk_score` 在无摘要篇比例过高时下降，自然拉低 Q——这正是"检索质量不佳"的信号。

## 八、防幻觉引用（写死在 SKILL.md guardrail）

- 最终交付清单每条引用 `[@id]` 必须解析到池中 per_doc ≥ τ 的真实 WoS 记录（`wos_pool.py check` 强制）。
- 池只装真实检索到的记录（带真实 UT/DOI），模型无法凭空造。
- 缺摘要/未富化的条目不据其编造内容，只引 title+keywords。
