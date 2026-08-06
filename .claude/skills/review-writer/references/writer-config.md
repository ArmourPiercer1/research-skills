# writer-config — 写作配置

主控（或用户）给写作子代理一份配置，定文体、受众、长度与章节配比。写作**只按此配置组织表达**，不动事实与强度。多数字段可从 `dossier.header` + 协议 `expected_output` 推得。

```yaml
genre: technical_decision_review     # 对应 review_type 的成稿体裁
audience: advisor_and_project_team    # 受众；决定信息密度与术语深度
language: zh-CN
tone: technical                       # technical / accessible
length:
  target_chars: 8000                  # 目标字数（来自 expected_output.target_length）
section_budget:                       # 各节篇幅占比（decision_review 示例）
  executive_summary: 0.10
  scope_and_method: 0.12
  evidence_synthesis: 0.38
  decision_analysis: 0.28
  limitations: 0.12
citation_style: pandoc                # [@id] / [@a; @b]
include:
  - comparison_table                  # 软提示；能否真出表由 dossier.comparison.cells 决定（见用法要点）
  - evidence_strength_labels          # 显式标 strong/moderate/tentative
  - implementation_recommendations
exclude:
  - long_per_paper_summaries          # 综合成文，不逐篇罗列
readability_pipeline: external_fastpath   # default / external_fastpath（Fast Track 试验，见下文）
external_fastpath:                    # 仅 readability_pipeline=external_fastpath 时生效
  logic_reviewer: academic-writing-agents  # 跨节逻辑诊断来源（MIT）
  prose_method: sciwrite                  # 句级散文诊断来源（CC BY 4.0，见 prose-editor/references/attribution.md）
  max_global_issues: 5                    # 全局问题上限 3–5
  max_prose_issues: 20                    # 句级问题上限
  regenerate_summary_after_edit: true     # 正文与编辑完成后重写摘要（摘要后置）
```

## 用法要点
- **先 plan 再 draft**：写作前先据 dossier 产出 `<wd>/writing/{reader-brief,message-map,text-plan,terminology-map}.json` 并过 `plan.py check`；本配置的 `audience/tone/length/section_budget` 是 plan 阶段定篇章骨架的输入，不是绕过 text-plan 的许可。
- **comparison_table 的硬触发是 `dossier.comparison.cells`**，不是这里的 include 开关。include 只是"想要表"的软意愿；`cells` 不存在就没有格值可填、也不该硬造空表（readability-auditor 的"须有表"检查同样以 `cells` 存在为准）。二者冲突时以 dossier 为准。
- **section_budget** 是软配比，用于避免"证据综合两句话、背景铺三页"这类失衡；按 review_type 换一套（narrative 把 decision_analysis 换成 thematic_synthesis 等）。
- **evidence_strength_labels**：正文里把 `strong/moderate/tentative/speculative` 显式落到措辞——strong 可直陈、moderate 用"多数证据表明"、tentative 用"初步/可能"、speculative 明标"待验证假设"。
- **引用密度**：引用紧邻其支持的最小论断，一个引用簇不跨多个不同 claim，>4 篇共同支持时正文只留代表性来源、完整集合在 claim ledger（§6.10）；每段引用簇数受 text-plan 的 `citation_budget` 约束。
- **exclude.long_per_paper_summaries**：写作是**逐概念横读**综合，不是逐篇摘要罗列（Webster–Watson 概念中心原则）。
- **readability_pipeline=external_fastpath（Fast Track 试验）**：Stage 7 在双审计之后、受约束修订之前，额外起两个**只读诊断角色**——global-logic-reviewer（跨节逻辑，输出 `writing/global-edit-plan.json`）与 prose-editor（句级五道 pass，输出 `writing/prose-review.json`）。**它们是编辑建议、不是闸**：不进 `combined-violations.json`、不进 `revision-log` 必填项；双闸（事实+可读性）与 strip 绑定不变。writer 在受约束修订时按 critical→important→minor 优先级采纳；`regenerate_summary_after_edit: true` 时摘要按最终正文重写（**保持每条 takeaway 的 claim 绑定不变**——`scan_protection` 的 marker-set-changed 会拦增删摘要结论）。协议里的 `writing_pipeline` 是跨 skill 判定开关；本配置是其叙述镜像，二者保持一致。
- 换写作模型时配置不变 → 事实与推荐不应漂移；漂移即说明写作越界（应由 review-auditor 抓到）。
