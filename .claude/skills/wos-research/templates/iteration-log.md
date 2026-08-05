# 迭代审计日志模板 (iteration-log)

本文件说明 `wos_pool.py quality-report` 生成的 `quality.md` 的形态。一般不手写——脚本从 `pool.iterations` 自动生成：

```powershell
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/wos_pool.py" quality-report --pool "<wd>/pool.json" --out "<wd>/quality.md"
```

生成的形态（每轮一块）：

```markdown
# 检索质量审计 (Iteration Audit)

- mode: standard | tau: 0.6 | Q_threshold: 0.65
- topic: <主题>

## Round 1
- query: `TS=("graph neural network" AND "drug-drug interaction") AND PY=2020-2025`
- records_found: 137 | records_added: 137
- Q: 0.5821
  components: topk_score=0.712, share_relevant=0.410, centroid_cos=0.680, kw_jaccard=0.231
- ΔQ vs prev: —
- suggested expansion: drug interaction prediction, molecular graph, GNN, message passing
- suggested exclusion: survey, review, tutorial
- applied rewrite: `TS=(... ) NOT DT=Review`

## Round 2
- query: `TS=(...) NOT DT=Review`
- records_found: 119 | records_added: 14
- Q: 0.6743
  components: topk_score=0.748, share_relevant=0.521, centroid_cos=0.710, kw_jaccard=0.250
- ΔQ vs prev: 0.0922
- **STOP: Q_threshold_reached (0.6743>=0.65)**
```

字段含义见 [references/methodology.md](../references/methodology.md) §三（Q 四分量）与 §四（Rocchio 改写）。
