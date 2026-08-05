---
type: wos-search-report
topic: "<主题>"
date: "<YYYY-MM-DD>"
mode: "<quick|standard|deep>"
queries_run: "<迭代轮数>"
final_Q: "<最终 Q>"
stop_reason: "<Q_threshold_reached|converged|consecutive_irrelevant|budget>"
records_relevant: "<per_doc≥τ 篇数> / <候选池总数>"
acquired: "<全文篇数> 全文 · <仅摘要篇数> 仅摘要 · <未获取篇数> 未获取"
---

# <主题> — Web of Science 检索报告

> 填写指引：引用一律写 `[@<id>]`（对应候选池 per_doc≥τ 条目）；完稿后用 `wos_pool.py check` 核验零孤儿引用。删除所有《…》指引行。

## 一、调研问题与范围
- **聚焦问题**：《…》
- **子问题**：1)《…》 2)《…》 3)《…》
- **纳入/排除标准**：《…》
- **档位与预算**：mode=《…》 | max_queries=《…》 | max_records=《…》 | Q_threshold=《…》 | τ=《…》
- **WoS 检索范围**：库=WOS Core Collection | 时间窗=《…》 | 文献类型=《…》

## 二、检索过程（迭代审计）
> 完整轨迹见 `quality.md`（`wos_pool.py quality-report` 生成）。此处摘要每轮 query→Q→改写。

| 轮 | query | 命中 | 新增 | Q | ΔQ | 改写决策 | 停止 |
|---|---|---|---|---|---|---|---|
| 1 | `TS=(...)` | 《》 | 《》 | 《》 | — | 扩展 X / 排除 Y | |
| 2 | `TS=(...)` | 《》 | 《》 | 《》 | 《》 | … | |
| … | | | | | | | 《停止原因》 |

## 三、相关性评估
- **最终 Q**：《…》（达标 / 未达标）
- **四分量**：topk=《》 share=《》 centroid=《》 jaccard=《》
- **相关性方法**：BM25(k1=1.5,b=0.75) + SPECTER2 委员会融合 + LLM 精排边界/分歧篇（见 [references/methodology.md](../references/methodology.md)）
- **摘要富化**：OpenAlex 《篇》/ Crossref 《篇》/ S2 《篇》/ 无摘要 《篇》（降权打分）

## 四、相关文献清单
> `results.md`（`wos_pool.py readinglist` 生成）的摘要版。每条带 `[@id]` + score + 一句注释。

### 4.1 《子主题 A》
- `[@id]` Title — Author (Year) (score 《》)：《一句注释》

### 4.2 《子主题 B》

## 五、覆盖局限
- **未闭合缺口**：《若因预算到顶而 Q 未达标，明说哪些子问题覆盖不足；哪些方向无足够相关文献》
- **检索质量局限**：《如 Q 偏低、centroid_cos 漂移、摘要富化失败比例高等》
- **可手动补充**：《若需更深覆盖，建议的下一步 query 或数据源》
