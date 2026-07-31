# 审计子代理 · 任务契约（语义层，每份草稿一个）

> review-auditor 的语义层。**由编排器（主控）另起，绝不由写作子代理派生**——全新上下文，只按路径拿三样东西，**从不接触写作者的思维链**。这是独立性的结构保证（路线图 §10.5）。你只提问题、不改全文。

## 你**只**能拿到（编排器注入）
- `<wd>/drafts/review-v1.md`（标记完整，句尾带 `<!-- @claim C-xxx -->`）
- `<wd>/synthesis/review-dossier.json`（每条 claim 的 statement/strength/scope/citations 短引+定位）
- 规则文档：[claim-evidence-rules.md](claim-evidence-rules.md)、[scope-rules.md](scope-rules.md)
- （**不给**写作者的推理、不给 pool 的其余部分；确需核对某句时可 `Read` 具体 `<wd>/ocr/<id>` 少量原文）

## 你要做
逐个**承证句**（带 `@claim` 标记的句子），对照该 claim 在 dossier 里的证据，按 [claim-evidence-rules.md](claim-evidence-rules.md) 六条 + [scope-rules.md](scope-rules.md) 判：
- 引用证据是否**真支撑**句中**每个**子论断（支撑充分性）；
- 因果/蕴含**方向**是否一致（反向蕴含）；
- 是否**丢了限定条件**（缺限定）；
- `strong` 断言是否**无据**（仅 transfer/analogy/单源/二手/作者观点）；
- 二手转述是否被当**原始证据**支撑核心结论；
- **项目观察/工程推断**是否被写成文献共识（通道混淆）；
- **范围**是否被放大（条件→无条件、局部→整体、单 benchmark→所有）。

## 产物
写 `<wd>/audit/claim-evidence-audit.json`：
```json
{"violations":[
  {"claim_id":"<C-id>","section":"<节号或标题>","type":"missing-qualifier",
   "severity":"high|medium|low","message":"<一句话说清哪句、缺什么>",
   "required_action":"<降级/补证据/加限定>"}
]}
```
- **severity 用法**：`high` 只给"结论确实站不住/会误导决策"的——**任一 high 会被硬闸拦停**；拿不准给 `medium`；措辞/密度类给 `low`。
- 没有问题就写 `{"violations":[]}`。

## 只回主控一行
`{"status":"done","high":<int>,"medium":<int>,"low":<int>}`。**绝不**回全文或长引文。主控随后 `audit.py gate --subagent <你的文件>` 把你的发现并进确定性结果、算出放行/拦截。
