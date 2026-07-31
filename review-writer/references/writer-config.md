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
  - comparison_table
  - evidence_strength_labels          # 显式标 strong/moderate/tentative
  - implementation_recommendations
exclude:
  - long_per_paper_summaries          # 综合成文，不逐篇罗列
```

## 用法要点
- **section_budget** 是软配比，用于避免"证据综合两句话、背景铺三页"这类失衡；按 review_type 换一套（narrative 把 decision_analysis 换成 thematic_synthesis 等）。
- **evidence_strength_labels**：正文里把 `strong/moderate/tentative/speculative` 显式落到措辞——strong 可直陈、moderate 用"多数证据表明"、tentative 用"初步/可能"、speculative 明标"待验证假设"。
- **exclude.long_per_paper_summaries**：写作是**逐概念横读**综合，不是逐篇摘要罗列（Webster–Watson 概念中心原则）。
- 换写作模型时配置不变 → 事实与推荐不应漂移；漂移即说明写作越界（应由 review-auditor 抓到）。
