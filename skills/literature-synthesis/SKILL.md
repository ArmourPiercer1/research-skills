---
name: literature-synthesis
description: 把结构化证据账本（evidence-ledger.jsonl）组织成可审计的论证骨架——claim ledger（每条论点带强度校准 + 支持/反对/限定证据 + 文献/项目/推断三通道分离）、argument map（决策方案×判据×论点）、review dossier（写作者的唯一输入）。是 lit-review 阶段 6 的综合层，介于证据抽取与报告写作之间。Use when synthesizing extracted evidence into an argument structure before writing a review, especially a decision review comparing alternatives. 直接从概念矩阵写文章 → 正是本 skill 要取代的做法；写成稿 → 交给 review-writer。
license: MITNC-1.0
---

# literature-synthesis

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中的 `uv run --no-project` 是零配置兜底。直接调用脚本时请把这两个占位符替换为实际绝对路径（或先 export），不要硬编码 `~/.claude`。

路线图最看重的新增模块——**不检索、不下载、不定文风**，只做一件事：**把证据变成论证**。当前 lit-review 从概念矩阵直接生成文章，于是 §15 里那些毛病（把单步复杂度写成整体、把项目观察混进文献共识、把"可能"写成"显著优于"）没有任何一层去挡。本 skill 在证据与写作之间插一层**可核验的论证骨架**：先把证据组织成带强度、带适用范围、区分来源通道的 claim，写作只在这些 claim 上进行。

## 三个产物

1. **`synthesis/claim-ledger.json`**（[schema](schemas/claim-ledger.schema.json)）——每条 claim：`statement` + `strength(strong/moderate/tentative/speculative)` + `supporting/contradicting/qualifying_evidence[]`（引 evidence-ledger 的 id）+ `project_observations[]` + `inference_steps[]` + `scope` + `uncertainty`。
2. **`synthesis/argument-map.json`**（[schema](schemas/argument-map.schema.json)，decision_review 必需）——`decision / criteria[] / alternatives{名:{supports:[claim_id], risks:[claim_id]}}`。
3. **`synthesis/review-dossier.json`**（[schema](schemas/review-dossier.schema.json)）——**写作者的唯一输入**：报告头 + 按章节排序的 claim 集（每条带强度 + 解析好的 `[@id]`/定位/短引）+ 内嵌比较块 + 覆盖局限。

## 子代理写、脚本校（职责分工）

- **综合子代理**（独立上下文、强推理、**不需 MCP**——只读本地产物）读 `pool.json` 的 `meta.protocol` + `evidence/evidence-ledger.jsonl`（+ 可选 `project-observations.json`），**写** claim-ledger 与 argument-map。聚类同义证据、分离支持/反对/限定、校准强度、区分文献/项目/推断——这些是判断，归子代理。契约见 [references/synthesis-subagent.md](references/synthesis-subagent.md)、规则见 [references/strength-rules.md](references/strength-rules.md)。
- **`synth.py check`**（确定性 fail-closed 闸）校验子代理的产物；**`synth.py dossier`**（确定性装配）把校验过的账本 + argument-map + 协议头拼成 dossier——结构由脚本保证，子代理只供内容。

## 闸：`synth.py check`（= 综合版的 litpool check）

```powershell
uv run --no-project python "${SKILLS_ROOT}/literature-synthesis/scripts/synth.py" check `
  --claims "<wd>/synthesis/claim-ledger.json" --ledger "<wd>/evidence/evidence-ledger.jsonl" `
  --pool "<wd>/pool.json" --argmap "<wd>/synthesis/argument-map.json"
```

强制四条（任一违反非零退出）：
1. **证据可解析 + 已获取**：每个 `*_evidence` id 都在 evidence-ledger 里；**supporting 证据的论文必须 `acquisition=acquired`**（无 abstract-only 支撑 claim）。
2. **强度校准**：`strong` claim 需 **≥2 条 `direct` 且来自 ≥2 个不同 pool id**；间接/单源不得为 strong（依据见 strength-rules）。
3. **通道分离**：`project_observations` 不得混进 `*_evidence`；`E-*` 文献证据不得进 `project_observations`。
4. **argument-map 绑定**：每个 `supports/risks` 的 claim_id 都存在于账本。

> **独立性局限（诚实标注）**：真正的作品级（Work）独立性去重需 Work/Report 书目模型（本轮延期）。`check` 用**不同 pool id**作独立性代理，`dossier` 自动盖一句"同团队/同实验独立性未验证"进覆盖局限——不假装做到了更强的独立性判定。

## 装配 dossier

```powershell
uv run --no-project python "${SKILLS_ROOT}/literature-synthesis/scripts/synth.py" dossier `
  --claims "<wd>/synthesis/claim-ledger.json" --ledger "<wd>/evidence/evidence-ledger.jsonl" `
  --pool "<wd>/pool.json" --argmap "<wd>/synthesis/argument-map.json" `
  --out "<wd>/synthesis/review-dossier.json"
```

dossier 里带 `≤1–2 句`短引 + 定位（供写作者落 `[@id]`），**从不含全文**——防火墙延续到写作层。
