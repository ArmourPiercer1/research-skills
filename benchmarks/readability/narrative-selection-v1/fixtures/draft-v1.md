# MeV-UED 四轴样品自动对中 — 技术景观、证据边界与路线建议

**报告类型**：SOTA / 技术景观报告（sota_evidence_class=fragmented_evidence）· **目的**：为 MeV-UED 四轴样品自动对中选型（路线 C）· **受众**：项目负责人、路线 C 算法开发人员 · **结论适用范围**：多为跨模态迁移证据，结论须在本装置实测。

## 报告头与决策摘要

- **一句话结论**：首版传感器采用解析几何路线、闭环决策器首选 GP-BO，并以 VAE/OOD 作独立安全监督层，但所有结论须在本装置实测校准。<!-- @claim C-02 @strength moderate -->
- **推荐架构**：解析几何/角向傅里叶作首版传感器，可从可见结构连续估计误倾。<!-- @claim C-03 @strength moderate -->
- **关键发现**：跨模态迁移风险高，需以 VAE/OOD 作与主决策器解耦的独立守卫。<!-- @claim C-05 @strength tentative -->
- **最大证据缺口**：目前无直接面向 MeV-UED 四轴样品对中的统一 benchmark，结论须实测。<!-- @claim C-06 @strength strong -->
- **不可过度解读**：不声称解析法在本任务已优于学习法。

## 首版传感器路线

首版传感器的核心约束是少真实数据下即可用。解析几何/角向傅里叶可从可见结构连续估计误倾，适合作首版传感器，规避 CNN 反演的 sim-to-real 数据成本。<!-- @claim C-03 @strength moderate --> 因此首版采用解析路线；CNN 反演的迁移边界见下节比较矩阵。

## 方案比较矩阵

主表按精度证据、直接性、样本效率三判据对照三条方案族；完整判据（含实时性、数据成本）见附录 B。

| 方案 | 精度证据 | 直接性 | 样本效率 | 主要边界 | 本项目角色 |
| --- | --- | --- | --- | --- | --- |
| 解析几何/角向傅里叶 | 高 [@zhaoSTEM2021] | 迁移 | — | 信号源迁移须实测 | 首版传感器 |
| CNN 反演 | 中 [@chenEBSD2018] | 迁移 | — | 受 sim-to-real/OOD 限制 <!-- @claim C-04 @strength moderate --> | 备选 |
| GP-BO | — | 相邻仪器证据 | 高 [@linBO2020] <!-- @claim C-01 @strength moderate --> | 目标函数须实测 | 闭环决策器 |

## 闭环决策器选型

在选定解析传感器后，闭环决策器首选 GP-BO：四个可控变量、每次实验代价高，样本效率是首要约束，GP-BO 适合作为路线 C 首批闭环决策器候选。<!-- @claim C-02 @strength moderate --> 但目前无直接面向 MeV-UED 四轴样品对中的统一 benchmark，故该结论须在本装置实测校准。<!-- @claim C-06 @strength strong -->

## 安全监督层

跨模态迁移风险高，需要独立守卫兜底。正常运行数据充足时 VAE 可学正常流形、对异常打分，可作与主决策器解耦的独立安全监督层，其阈值须在本装置域内校准。<!-- @claim C-05 @strength tentative -->

## 覆盖局限

直接面向本任务的证据很少，多为跨模态迁移：纳入 12 篇、未获取全文 12 篇（其中 2 篇仅摘要）。哪些主题因而证据偏薄见附录 A 计数；强结论独立性以不同 pool id 为代理判定，未做 Work 级去重。

## 附录 A：未获取全文清单

未获取：wangUED2019、liTEM2020、zhaoSTEM2021、chenEBSD2018、guoDSTEM2022、sunACOM2020、heCBED2019、zhouPACBED2021、wuVAE2022、xuOOD2021、yangCMA2019、linBO2020。仅摘要：wangUED2019、liTEM2020。

## 附录 B：详细证据矩阵

完整判据矩阵（含实时性、数据成本等附录判据）与每格 claim 绑定、locator、strength 的机器视图。
