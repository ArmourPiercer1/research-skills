# 示例：一次 standard 模式的走查

> 说明：下方数据为**示例**（展示产物形态），真实运行时全部来自实际 WoS 检索。主题：**图神经网络用于药物-药物相互作用预测（GNN for DDI prediction）**。

## 工作目录
```
wos-research-gnn-ddi/
├── pool.json          # 候选池（唯一真相源，含 relevance_score + iterations）
├── records_r1.json    # wos_search.py search-all 落盘的原始检索结果
├── results.md         # 相关文献清单（wos_pool readinglist，per_doc≥τ）
└── quality.md         # 迭代审计（wos_pool quality-report）
```

## 阶段 0 · 协议
```powershell
uv run --no-project python "$env:CLAUDE_SKILL_DIR/scripts/wos_pool.py" init `
  --pool wos-research-gnn-ddi/pool.json --topic "GNN for DDI prediction" `
  --protocol-json '{"question":"图神经网络如何用于药物-药物相互作用预测？","sub_questions":["GNN 建模方法","DDI 数据集与评测","与基线方法对比"],"inclusion":["主题相关","2020年后","同行评审"],"wos_filters":{"PY":"2020-2025","DT":"Article"},"mode":"standard","budget":{"max_queries":4,"max_records":300,"Q_threshold":0.65,"tau":0.60}}'
```

## 阶段 1 · 首检索
```powershell
uv run --no-project --with requests python "$env:CLAUDE_SKILL_DIR/scripts/wos_search.py" search-all `
  --query 'TS=("graph neural network" AND "drug-drug interaction") AND PY=2020-2025 AND DT=Article' `
  --max 300 --out wos-research-gnn-ddi/records_r1.json
# -> collected 137 of 137 found
```
入池：
```powershell
uv run --no-project python "$env:CLAUDE_SKILL_DIR/scripts/wos_pool.py" add `
  --pool wos-research-gnn-ddi/pool.json --json wos-research-gnn-ddi/records_r1.json `
  --via wos --detail "round1:TS=(\"graph neural network\" AND \"drug-drug interaction\") AND PY=2020-2025 AND DT=Article" --round 1
# -> added: 137 new, 0 merged
```

## 阶段 1b · 摘要富化（Starter 无摘要，必须）
```powershell
uv run --no-project --with requests python "$env:CLAUDE_SKILL_DIR/scripts/abstract_enrich.py" enrich `
  --pool wos-research-gnn-ddi/pool.json
# -> enrich: 137/137 entries need abstracts
# -> enrich: done. enriched=129 none=8 (total 137)
```

## 阶段 2 · 打分
```powershell
uv run --no-project --with sentence-transformers --with numpy python "$env:CLAUDE_SKILL_DIR/scripts/relevance.py" score `
  --pool wos-research-gnn-ddi/pool.json --topic "graph neural networks for drug-drug interaction prediction" --round 1
# -> score: 137 entries (round=1) | mean=0.482 max=0.891 | >=tau(0.6)=61
# ->   borderline/disagreement (route to LLM re-rank): wang2022, li2023, chen2021
```
主 agent 对 3 个边界篇调 Claude 精排，`setscore --id wang2022 --score 0.71 --components '{"llm":0.71}' --tau 0.6` 覆写。

## 阶段 3 · 质量评估
```powershell
uv run --no-project --with sentence-transformers --with numpy python "$env:CLAUDE_SKILL_DIR/scripts/relevance.py" quality `
  --pool wos-research-gnn-ddi/pool.json --round 1 --topic "graph neural networks for drug-drug interaction prediction" `
  --query 'TS=("graph neural network" AND "drug-drug interaction") AND PY=2020-2025 AND DT=Article' --records-found 137
# -> quality round 1: Q=0.5821 (Δ=None) | topk=0.712 share=0.410 centroid=0.680 jaccard=0.231
# (Q=0.58 < 0.65 threshold -> 不停，继续改写)
```

## 阶段 4 · 改写
```powershell
uv run --no-project --with sentence-transformers --with numpy python "$env:CLAUDE_SKILL_DIR/scripts/relevance.py" suggest `
  --pool wos-research-gnn-ddi/pool.json --round 1 --topic "graph neural networks for drug-drug interaction prediction"
# -> expansion (add as OR / synonyms):
#     + molecular graph  (score 0.0821)
#     + message passing  (score 0.0710)
#     + drug interaction prediction  (score 0.0655)
#   exclusion (wrap in NOT):
#     - survey  (dnr-weight 0.143)
#     - review  (dnr-weight 0.121)
```
主 agent 据此改写 round 2 query：
`TS=(("graph neural network" OR "molecular graph" OR "message passing") AND "drug-drug interaction") AND PY=2020-2025 AND DT=Article NOT DT=Review`，回阶段 1。

## 阶段 5 · 迭代到停止
- Round 2：Q=0.6743，ΔQ=+0.092 → **STOP: Q_threshold_reached (0.6743>=0.65)**。

## 阶段 6 · 交付
```powershell
uv run --no-project python "$env:CLAUDE_SKILL_DIR/scripts/wos_pool.py" readinglist `
  --pool wos-research-gnn-ddi/pool.json --out wos-research-gnn-ddi/results.md
uv run --no-project python "$env:CLAUDE_SKILL_DIR/scripts/wos_pool.py" quality-report `
  --pool wos-research-gnn-ddi/pool.json --out wos-research-gnn-ddi/quality.md
uv run --no-project python "$env:CLAUDE_SKILL_DIR/scripts/wos_pool.py" stats --pool wos-research-gnn-ddi/pool.json
```
`stats` 输出：
```
pool: 151 entries (151 scored)
  relevance: unscreened=0, maybe=0, included=68, excluded=83
  acquisition: pending=151, acquired=0, failed=0, abstract-only=0
  abstract_source: openalex=121, crossref=8, s2=0, none=8
  iterations: 2
    round 1: records_added=137 Q=0.5821
    round 2: records_added=14 Q=0.6743 [STOP: Q_threshold_reached (0.6743>=0.65)]
  relevance_score >= tau(0.6): 68/151 scored
```
`results.md` 节选（per_doc≥τ 的 68 篇，按分降序）：
```markdown
## `[@wang2022]` Graph Neural Networks for Drug-Drug Interaction Prediction — Wang (2022)  (score 0.871)
- 质量: — | 获取: … 待获取 | DOI: 10.1016/... | UT: WOS:0007... | cited: 87
- 关键词: drug-drug interaction, graph neural network, molecular graph
- <摘要前 400 字>
```
最终按 [templates/search-report.md](../templates/search-report.md) 写 `search-report.md`，引用 `[@id]`，`wos_pool.py check` 核验零孤儿通过。
