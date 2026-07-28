# WoS 高级检索 query 语法速查（Starter / Expanded 通用）

WoS Starter 与 Expanded API 的 `q`/`usrQuery` 接受**相同的字段标签语法**。差异只在返回字段（Starter 无摘要/KP/WC）与分页（Starter `limit`≤50 + `page`，Expanded `count`≤100 + `firstRecord` + `queryId`）。本文件是构造 `TS=(...)` 的实操参考。

## 字段标签（常用）

| 标签 | 字段 | 示例 |
|---|---|---|
| **TS** | Topic = 标题 + 摘要 + 作者关键词 + Keywords Plus（主用） | `TS=("graph neural network")` |
| TI | Document Title | `TI=(over-smoothing)` |
| AU / AI | Author / Author Identifier (ORCID/ResearcherID) | `AU=(Smith, J)` |
| PY | Publication Year | `PY=2020-2025` 或 `PY=(2020 OR 2021)` |
| WC | Web of Science Category | `WC=(Computer Science*)` |
| AK / KP | Author Keywords / Keywords Plus | `AK=(federated learning)` |
| SO | Publication / Source Title（期刊） | `SO=(Nature Machine Intelligence)` |
| DO | DOI | `DO=(10.1038/...)` |
| DT | Document Type | `DT=Article`（Article/Review/Proceedings Paper/...） |
| LA | Language | `LA=English` |
| OG | Organization-Enhanced | `OG=(Imperial College London)` |

## 布尔算子与语法

- `AND` / `OR` / `NOT`（大写）。
- `NEAR/n`：邻近算子，两词在 n 词内。`TS=(transformer NEAR/5 architecture)`。
- `SAME`：同句/同关键词短语。`TS=(federated SAME learning)`。
- 短语用**双引号**：`TS=("drug-drug interaction")`。
- 括号分组：`TS=(("graph neural network" OR GNN) AND "drug-drug interaction")`。
- 通配 `*`：`TS=(pharmacokinetic*)`。
- 字段值用 `=` 或 `=(...)`：`PY=2024` 或 `PY=(2020-2025)`。

## 完整示例

主题检索 + 时间窗 + 文献类型：
```
TS=("graph neural network" AND "drug-drug interaction") AND PY=2020-2025 AND DT=Article
```

排除噪声（NOT）：
```
TS=("federated learning" AND healthcare) NOT TS=(survey OR review)
```

同义扩展（OR）：
```
TS=(("large language model" OR LLM OR "foundation model") AND "knowledge graph")
```

学科收窄（WC）：
```
TS=("reinforcement learning" AND robotics) AND WC=(Computer Science*)
```

## 构造 query 的工程要点

1. **从聚焦问题 + 子问题拆词**：每个子问题产 2–5 个核心词组，用 OR 同义、AND 交叉。
2. **短语加引号**：多词概念必须 `"..."`，否则按 AND 拆词。
3. **时间窗用 PY**：`PY=2020-2025` 比逐年 OR 简洁。
4. **DT=Article/Review 排除会议摘要/勘误**等噪声。
5. **NOT 谨慎**：`NOT survey` 可能误杀含 survey 的实质研究；优先用 AND 收窄而非 NOT 排除。
6. **Starter 翻页**：`limit`≤50，`page=1,2,...`；`wos_search.py search-all` 自动翻页到 `--max`。
7. **改写时保留上轮有效部分**：Rocchio suggest 给扩展/排除词，主 agent 组织成新 query，**不要推倒重来**——在原 query 基础上 OR 扩展、NOT 排除。

## 与相关性算法的衔接

- `TS=` 的内容 = BM25 的 query 词 + SPECTER2 的 query 编码文本。`relevance.py score --topic "<TS= 内的核心语义句>"`。
- 建议 `--topic` 用**自然语言主题句**（如 "graph neural networks for drug-drug interaction prediction"）而非裸 `TS=(...)` 串，语义编码更准。
