# 高风险语言词表（high-risk comparative language）

这些词一旦出现，`audit.py` 就要求所在句挂一个**已裁定**的 claim 标记（`strength ≥ moderate` 且有 `direct` 证据），否则报 `comparative-unaudited`、硬闸拦停。理由见 literature-synthesis `strength-rules.md` 规则 C：比较级/最高级/"天然"类断言必须有明确比较对象 + 相同问题设定 + 足够直接证据 + 适用边界。

## 内置词表（与 `audit.py` 的 `DEFAULT_HIGH_RISK` 同步）

```text
最成熟  最佳  最优  最稳健  最强  最可靠
天然绕开  天然规避
显著优于  显著好于  远超  碾压  完胜
唯一可行  唯一选择
维数稳健  理论最完整
无一例外  必然优于  本质上更  完全覆盖
significantly outperform  state-of-the-art  strictly better  the best
```

> 改词表时**两处一起改**：`review-auditor/scripts/audit.py` 的 `DEFAULT_HIGH_RISK`（闸的权威来源）与本文件（给人和审计子代理看）。临时扩充可用 `audit.py gate --high-risk <文件>`（每行一词、`#` 注释）。

## 为什么这些词危险
- **"维数稳健""天然绕开维数诅咒"**：把"某条件/某指标下的优势"说成普适、无条件——§15 的典型过泛。
- **"显著优于""最佳"**：隐含统计显著性或全局最优，须有相同设定下的直接对比证据与基线公平性。
- **"唯一可行"**：排他性断言，须有对备选的明确排除依据。

命中这些词不等于错——等于**必须被证据兜住并接受额外审计**。兜不住就换中性表述（"在 X 设定下表现更好 [@id]"）或降级。
