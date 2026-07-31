# claim_type / directness / evidence_type — 取值与释义

抽取子代理给**每条证据单元**标 `claim_type` 与 `directness`。这两个维度不是装饰——它们决定下游 literature-synthesis **允许把这条证据用到多强的结论上**，也是 review-auditor 挡"过强结论"的依据。

## `claim_type`（9 类，必填其一）

| 值 | 含义 | 单独可撑强结论？ |
| --- | --- | --- |
| `theoretical` | 定理/证明/复杂度/收敛性等理论结果（**必带 `assumptions`**） | 可（在其假设范围内） |
| `empirical` | 受控实验/测量得到的实证结果 | 可 |
| `methodological` | 提出/描述一种方法或机制本身 | 可（对"方法存在/如何做"类结论） |
| `benchmark` | 标准数据集/基准上的对比结果 | 可（注意基线公平性与任务范围） |
| `case_study` | 单个案例/应用的观察 | 否（样本=1，只作佐证） |
| `survey_statement` | 综述/二手总结里的**转述性**陈述 | 否（降级；尽量回溯原始证据） |
| `author_opinion` | 作者的判断/展望/主张，非其数据直接支持 | 否（不得写成领域共识） |
| `secondary_citation` | 该文**转引**他人结论（非本文原始证据） | 否（须回到原文取原始证据） |
| `project_observation` | 本项目内部观察（非外部文献） | 否（**须与文献证据分通道**，见 strength-rules） |

**要点**：`survey_statement / author_opinion / secondary_citation` 是最容易被误当"事实"的三类——如实标注，synthesis 就不会让它们单独支撑一个 `strong` claim；`project_observation` 必须走独立通道，绝不混进文献 `supporting_evidence`。

## `directness`（这条证据多直接回答该概念/子问题）

| 值 | 含义 |
| --- | --- |
| `direct` | 直接就该问题/该概念给出证据 |
| `partially_direct` | 相关但只覆盖问题的一部分/近似设定 |
| `transfer` | 来自相邻问题/别的设定，需迁移假设才适用 |
| `analogy` | 类比性支持，非同类证据 |
| `background_only` | 仅背景，不构成对该结论的支持 |

**强度门槛（由 literature-synthesis 的 `synth.py check` 强制）**：一个 `strong` claim 需 **≥2 条 `direct` 且来自 ≥2 个不同 pool id** 的证据；只有 `transfer/analogy/background_only` 或单源 → 最多 `moderate`/`tentative`。`ingest` 投影池单元格时取**最直接**的一条作代表。

## `evidence_type`（可选，更细的证据体裁）

自由字符串，给同一 `claim_type` 内更细的标签，便于审计与筛选，例如 `complexity_result` / `convergence_proof` / `ablation` / `user_study` / `dataset_release`。不参与强度门槛，仅作溯源与阅读线索。
