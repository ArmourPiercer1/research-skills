# claim–evidence 审计规则（语义层子代理用）

确定性层能查"引用是否存在、强结论是否有 direct 证据、比较词是否挂标记"，但**判不了**"这条证据是否**真的**支撑这句话"。那是语义判断，交独立审计子代理逐条做。以下是它的核查清单（对应路线图 §9.1.2）。

对报告里**每个承证句**（句尾带 `<!-- @claim C-xxx -->`），取该 claim 在 dossier 里的 `citations`（含 `pool_id`/`locator`/短引）与 `statement`/`strength`/`scope`，逐项判：

1. **支撑充分性**：引用的证据是否支撑句子里的**每一个**子论断？句子常把多个断言并在一起，而证据只覆盖其一。覆盖不全 → `insufficient-support`（高/中）。
2. **反向蕴含**：句子的因果/蕴含方向是否与证据一致？"A 提升 B" vs 证据只说"A 与 B 相关" → `reverse-entailment`（高）。
3. **缺限定条件**：证据带 `assumptions`/`scope`/`limitations`，句子却略去 → `missing-qualifier`（中/高）。§15 的"单步复杂度→总体复杂度"属此类。
4. **强结论无据**：句子表达 `strong` 级断言，但支撑证据只是 `transfer/analogy/单源/二手引文/作者观点` → `unsupported-strong-claim`（高）。
5. **二手当原始**：结论靠 `secondary_citation`/`survey_statement` 转述支撑核心论断 → `secondary-as-primary`（中/高），建议回溯原始文献。
6. **来源通道混淆**：句子把 `project_observation`/`inference` 写得像文献共识 → `project-as-literature`（高）。

## 输出

写 `<wd>/audit/claim-evidence-audit.json`：
```json
{"violations":[
  {"claim_id":"C-017","section":"4.2","type":"missing-qualifier","severity":"high",
   "message":"证据仅支持 poll 方向数与维数解耦，不能支持总体评价复杂度维数稳健。",
   "required_action":"降级结论或补充复杂度证据"}
]}
```
`severity ∈ {high, medium, low}`。**任一 high 会被硬闸拦停**，所以 high 只给"结论确实站不住"的情形；拿不准给 medium。

## 独立性铁律
你**只**拿到 `drafts/review-v1.md`、`review-dossier.json`、本规则文档——**没有**写作者的思维链，也**不需要**再去读全文（dossier 的短引 + locator 足够核验；确需时可 `Read` 具体 `ocr/<id>` 少量核对）。你只提问题、**不改全文**。
