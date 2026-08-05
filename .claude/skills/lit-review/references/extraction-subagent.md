# 抽取子代理契约 —— 已迁移

> 本契约已升级为 **v2** 并迁入独立 skill `evidence-extraction`。请用：
>
> **[`${HOME}/.claude/skills/evidence-extraction/references/extraction-subagent.md`](../../evidence-extraction/references/extraction-subagent.md)**
>
> v2 变化：每概念列产出**多条证据单元**（带 `claim_type / directness / assumptions / limitations / setting`）+ `emergent_findings`，schema 见 [`evidence-extraction/schemas/evidence.schema.json`](../../evidence-extraction/schemas/evidence.schema.json)；归约前由 `evidence.py validate` 把关，`litpool.py ingest` 落库并吐 `evidence/evidence-ledger.jsonl`。
>
> lit-review 阶段 4–5 的调用见 [SKILL.md](../SKILL.md) 与 [tool-map.md](tool-map.md)。本文件仅作旧链接的转发指针。
