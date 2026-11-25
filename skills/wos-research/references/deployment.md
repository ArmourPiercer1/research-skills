# 部署 — SPECTER2 模型的放置

`relevance.py` 的语义通道需要 `allenai/specter2_base`（约 441 MB）。**推荐放到统一依赖根**：
`<deps_root>/models/specter2_base`（默认 `~/research-skills-dependencies/models/specter2_base`）。
它每机一份、跨 agent / 重装存活，且 `relevance.py` 自动发现，不需要环境变量。

## 模型加载优先级（`relevance.py` 的 `get_specter`）

1. **`WOS_SPECTER_PATH`** —— 显式覆盖（共享盘、只读镜像、临时验证）；
2. **`<deps_root>/models/specter2_base/`** —— **推荐默认**；`rs deps model` 的落点；
3. **`<skill>/models/specter2_base/`** —— 旧 air-gap 自带目录（仍兼容，但重装 skill 会丢）；
4. **`allenai/specter2_base`** —— HF 缓存 / 联网下载（最后兜底）。

命中 1–3 时，进程内自动设 `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1`，**完全不联网**；
命中 4 时 HF 缓存已有完整快照即复用，否则首次运行会下载。

## 推荐：用依赖根（每机一次）

```bash
python <repo>/scripts/rs.py deps init
python <repo>/scripts/rs.py deps model            # 下载并校验到 <deps_root>/models/specter2_base
python <repo>/scripts/rs.py deps model           # 再跑一次会幂等返回
```

`deps model` 先跳过 `*.safetensors`（主 revision 通常带 `pytorch_model.bin`），
缺权重时自动全量重拉；校验 `config.json`、`tokenizer_config.json`、`vocab.txt` + 一种权重。
之后 `rs run wos-research ...` 会自动设置 `WOS_SPECTER_PATH`。

手工等价命令（仍可用）：

```bash
# 默认也落到依赖根（若 RS_DEPS_ROOT 已设置或默认目录存在）
python "${SKILL_DIR}/scripts/model_tool.py" provision
python "${SKILL_DIR}/scripts/model_tool.py" where
python "${SKILL_DIR}/scripts/model_tool.py" verify
```

## 受控目录 / 共享盘

想让多台机器共用一份模型：

```bash
python "${SKILL_DIR}/scripts/model_tool.py" provision --to /shared/models/specter2_base
export WOS_SPECTER_PATH=/shared/models/specter2_base
```

`WOS_SPECTER_PATH` 优先级最高，适合只读挂载或不想放进用户 home 的场景。

## air-gap：拷贝而不是下载

1. 联网机器：`rs deps model`（产物在 `<deps_root>/models/specter2_base`）。
2. 把整个 `specter2_base/` 拷到离线机器的同一相对位置（或任意目录 + `WOS_SPECTER_PATH`）。
3. 离线机器验证（纯标准库即可查文件齐全）：

```bash
python "${SKILL_DIR}/scripts/model_tool.py" verify --path <deps_root>/models/specter2_base
# 真正离线加载一次（需 sentence-transformers + numpy）
python "${SKILL_DIR}/scripts/model_tool.py" verify --path <deps_root>/models/specter2_base --load
```

也可只拷 HF 缓存目录 `models--allenai--specter2_base/` 到目标机 `HF_HOME/hub`，但路径结构更复杂，不如直接搬 `specter2_base/`。

## 需要哪些文件（最小集）

`model_tool.py verify` 检查：

- `config.json`
- `tokenizer_config.json`
- `vocab.txt`
- 权重二选一：`pytorch_model.bin` **或** `model.safetensors`
- 建议一并带上：`special_tokens_map.json`、`tokenizer.json`

## 完全不用语义通道

`relevance.py score` / `quality` 支持 `--no-sem`：仅 BM25 + 关键词 Jaccard，跳过 SPECTER2。
质量会下降（同义/术语漂移识别变弱、Q 的 centroid_cos 记 0），但流程完整可用。
这是降级兜底，不作默认。
