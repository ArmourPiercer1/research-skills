# 强度校准规则（claim strength calibration）

综合子代理给每条 claim 定强度、审计器据此挡"过强结论"。三条规则，`synth.py check` 强制其中可确定性判定的部分。

## 规则 A · 结论强度由证据决定

| 强度 | 判据 | `synth.py check` 强制 |
| --- | --- | --- |
| `strong` | **≥2 条 `direct` 证据，且来自 ≥2 个不同 pool id** | ✅ 强制（不满足即非零退出） |
| `moderate` | 少量直接证据，或主要为 `partially_direct`/`transfer` | — |
| `tentative` | 主要靠 `analogy` 或项目经验/工程推断 | — |
| `speculative` | 尚无直接证据，仅作可检验假设 | — |

**为什么是"不同 pool id"**：把"多篇独立证据支持"落到可判定的地基上。理想判据是"来自不同 **independence group**（不同研究团队/不同实验）"，但那需要 Work/Report 书目模型（本轮延期）。故用**不同 pool id**作代理——它能挡住"同一篇论文的两处引用冒充两项独立证据"这种最常见错误；但**挡不住**同团队多篇、会议版+期刊版重复计权。`dossier` 因此自动盖一句"同团队/同实验独立性未验证"进覆盖局限，诚实标注这条局限，不假装做到了更强的独立性。

**证据体裁门槛**：`secondary_citation`（二手转引）、`author_opinion`（作者主张）、`survey_statement`（综述转述）**不得作为 `strong` 的唯一支撑**——它们不是原始证据。综合时应回溯原始文献取 `direct` 证据，或把结论降级。

## 规则 B · 项目观察不得伪装成文献共识

报告里三种来源**必须显式分通道**，绝不用同一引用语法混写（§15 的"CMA-ES 恰好能学 31:1 各向异性"就是把算法一般能力与项目局部观察混了）：

| 通道 | 账本字段 | 报告里的标签 |
| --- | --- | --- |
| 文献证据 | `supporting/contradicting/qualifying_evidence`（`E-*`） | 文献证据：…`[@id]` |
| 项目观察 | `project_observations`（`P-*`） | 项目观察：… |
| 工程推断 | `inference_steps` | 工程推断：… |
| 待验证假设 | `strength=speculative` | 待验证假设：… |

`synth.py check` 强制：`P-*` 不进 `*_evidence`、`E-*` 不进 `project_observations`。

## 规则 C · 比较级需满足额外条件

出现下列词语时，claim 必须能扛住 review-auditor 的额外审计（高风险词表见 review-auditor/references/high-risk-language.md）：

> 最成熟 / 最佳 / 最稳健 / 天然 / 完整 / 显著优于 / 唯一可行 / 维数稳健 / 理论最完整 …

用这类词的 claim 必须同时具备：**明确的比较对象** + **相同的问题设定** + **足够的直接证据（≥moderate、direct）** + **反例或适用边界说明**。达不到就换中性表述或降级——否则审计器报 `comparative-unaudited`，硬闸拦停。

## 规则 D · 保留适用范围

理论结论必须带 `assumptions`（抽取层已强制），综合时 `scope` 必须复述其成立条件。**禁止**把"某设定/某 benchmark 下成立"综合成"普遍成立"（§15 的"单步方向数与维数解耦 → 算法整体维数稳健"就是这种越界）。范围扩大由 scope audit 挡。

## 规则 E · 工程迁移 claim 必带 warrant（§12）

凡 `claim_class == engineering_assessment`（把跨域文献结论迁到本项目的判断），必须显式写出 Toulmin warrant，三件齐全：

| 字段 | 内容 | `synth.py check` 强制 |
| --- | --- | --- |
| `warrant` | "为什么这些证据足以支撑对本项目的这条结论"——证据→结论的桥 | ✅ 缺则非零退出 |
| `target_conditions` | 该 warrant 成立的项目条件（如"四维可控变量""每次测量代价高"） | ✅ 空则非零退出 |
| `rebuttal_or_boundary` | 何时不成立——显式边界/反驳 | —（建议必写） |

**为什么强制**：现报告最缺的正是 warrant——"文献发现→路线 C 工程判断"的推理桥常隐含在长句里，读者（和 writer）只能自行补。把 warrant 落成账本字段，writer 就**照抄迁移理由而非临场发明**（自由发明迁移理由 = §12 要挡的越界）。writer 可不显示 "warrant" 标签，但必须把它写进正文。
