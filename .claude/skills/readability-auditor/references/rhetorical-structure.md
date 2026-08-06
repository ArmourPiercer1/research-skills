# 修辞结构（RST：nucleus / satellite）

> 判据来源：升级文档 §8.3（Mann & Thompson, Rhetorical Structure Theory）。连贯文本 = 层级化的修辞关系；每个单元要么是主干（**nucleus**），要么是支持/限定它的 **satellite**。dossier 的 `claim_relations` 已把这层关系落成数据，语义层据此判"限定/反例到底修饰哪条主结论、一段是否挂了多个互不从属的 nucleus"。

## 关系类型（对应 dossier.claim_relations.relation）

`supports`（证据） · `contrasts`（对照/反例） · `qualifies`（限定/条件） · `causes`（因果） · `enables`（使能） · `limits`（约束边界）。

## 判据

- **每节只能有少数 nucleus**；反证、限定、示例、机制作为 satellite 挂接到它的 nucleus 上。
- 若一段包含**多个互不从属的 nucleus** → 拆段（= `paragraph-overload`）。
- 一条限定/反例必须能明确对应到它所修饰的**那一条**主结论；对应不清 → `weak-cohesion` 或要求显式挂接。
- 检查 `claim_relations`：正文里 satellite claim（qualifies/contrasts）是否被放在其 nucleus 附近，还是被拆散到别处让读者自己拼。

## 示例

```json
{ "nucleus": "GP-BO 是路线 C 首批闭环候选",
  "satellites": [
    {"relation": "supports", "claim_id": "C-11"},
    {"relation": "qualifies", "claim_id": "C-12"},
    {"relation": "contrasts", "claim_id": "C-13"}
  ] }
```
正文应把 C-11/C-12/C-13 组织在"GP-BO 候选"这条 nucleus 周围（主结论→证据→限定→反例），而不是把它们平铺进一个承担五种功能的长段。
