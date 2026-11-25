# Attribution — SciWrite 方法来源与许可

本 skill 的句级科学散文编辑方法改写自：

- **上游**：[labarba/sciwrite](https://github.com/labarba/sciwrite)（"Manuscript Writing Review — Scientific Clarity and Precision"，基于 Dr. Kristin Sainani 的 *Writing in the Sciences* 方法论）
- **许可证**：Creative Commons Attribution 4.0 International（CC BY 4.0）
- **固定 commit**：`64b128b`（2026-08-06 检出于 `references/agent-skill-reference-sources/sciwrite/`）
- **改写范围**：把上游的五道 audit pass（clutter / voice & verbs / sentence architecture / terminology & abbreviations / numbers & citations）适配为**中文技术综述/决策报告**的句级诊断合同；把上游的"full/section/targeted/interactive 四种模式"收敛为"只产诊断与建议、不回改稿文本"；severity 语义从 CRITICAL/MAJOR/MINOR（针对投稿）改为 high/medium/low（建议优先级，**非闸**）。改写细节见 [sciwrite-derived-method.md](sciwrite-derived-method.md)。

## 许可要求（CC BY 4.0）

- 署名：本文件保留上游名称与许可链接，即满足 attribution 要求。
- 共享方式：允许修改与再分发，须以相同方式标注来源（本文件随 skill 部署即达）。
- 非背书：不得暗示上游认可本改编。

## 仓库内其他外部方法源

| 源 | 用途 | 许可证 | 归因位置 |
| --- | --- | --- | --- |
| [andrehuang/academic-writing-agents](https://github.com/andrehuang/academic-writing-agents)（d4d9d3a） | global-logic-reviewer 方法 + 30 条写作原则 A 类 | MIT | `readability-auditor/references/global-logic-reviewer.md` |
| [lira-workflow/auto-review-writing](https://github.com/lira-workflow/auto-review-writing)（2bc77a6） | LiRA outline→subsection→editor→reviewer 架构参考 | MIT | 仅设计参考，未落代码 |
| [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills)（d767725） | writer/publication-surface 规范参考 | MIT | 仅设计参考 |
| [bytedance/deer-flow](https://github.com/bytedance/deer-flow)（99c926b7） | claim/section budget、scope split | MIT | 仅设计参考 |
| [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent)（863e31318） | narrative design、section context、独立 reviewer | MIT | 仅设计参考 |
| [Imbad0202/academic-research-skills](https://github.com/Imbad0202/academic-research-skills)（5769d7b） | style calibration 设计思路 | **CC BY-NC 4.0** | **只读参考，仓库内不逐字摘抄**；任何改编须保留归属并遵守 NonCommercial |
