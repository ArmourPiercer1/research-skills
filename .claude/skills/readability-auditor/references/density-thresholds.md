# 密度阈值（deterministic alerts）

> **两处一起改**：这些常量同时写死在 `scripts/readability.py` 顶部（`PARA_HARD` 等）与本表。改一处必改另一处——脚本是执行、本表是人/子代理的判据说明。数字不是中文科学写作的普适合格线，只用于暴露**极端密度**（升级文档 §6.4/§6.5、§10.4：metrics = alerts，不是硬语法律）。

| 指标 | 阈值 | 严重度 | 类型 | 说明 |
| --- | --- | --- | --- | --- |
| 段落字符 | > 600 | **high** | `paragraph-overload` | 原则上必须拆分——这是唯一确定性可判的硬结构违规 |
| 段落字符 | 450–600 | medium | `paragraph-long` | 触发审计：检查是否承担多个修辞任务 |
| 句子字符 | > 150 | medium | `sentence-too-long` | 拆句：一句 = 一个主 claim + 一个主要限定 + 一个证据簇 |
| 句子字符 | > 100 | （仅计数） | — | 计入 `sentences_over_100`，不单独报 violation |
| 段内括号组 | > 3 | medium | `parenthetical-overload` | 把限定提为独立句，别在括号里维护支线 |
| 段内引用簇 | > 4 | medium | `citation-wall` | 只留代表性来源，完整集合留 claim ledger |
| 正文未获取 ID | > 8 | **high** | `unacquired-ids-in-main-text` | 完整清单移附录，正文只给计数 |
| 比较表列数 | > 6 | medium | `wide-table` | 固定 3 列（直接性/主要边界/本项目角色）+ 判据列 ≤6；超限拆 简表+附录 B |

**目标区间（供子代理判断，不硬闸）**：常规技术段约 180–350 中文字符；目标句长 35–80 字符。**不设"越短越好"**——全文长度可变，关键是层级与认知负担下降。

**为什么密度多是 medium（alert）而非 high**：确定性指标是**警报**，真正的"这段是否过载"由语义子代理据修辞角色裁定（§10.4）。确定性层只把不含糊的极端（>600 段、须有表却没有、未获取 ID 堆正文、审计保护破损）判 high。

**发布面（post-strip review.md）**：黑名单（内部 schema 术语，强词 high / 弱词 medium）与表宽规则见 [internal-language-leakage.md](internal-language-leakage.md) 与 [table-readability.md](table-readability.md)；`readability.py surface` 只在 strip 后跑，只查正文区（附录 B 机器视图豁免）。
