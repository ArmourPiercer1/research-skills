# 离线部署 — SPECTER2 模型的放置与拷贝

`relevance.py` 的语义通道需要 `allenai/specter2_base`（约 440MB）。联网机器首次运行会自动下载到 HuggingFace 缓存；**离线/内网机器**无法下载，需手动把模型拷进技能。本文件说明放哪、怎么拷、怎么验证。

## 模型加载优先级（`relevance.py` 的 `get_specter`）

1. **`WOS_SPECTER_PATH`** 环境变量指向的目录（显式覆盖）；
2. **`<skill>/models/specter2_base/`** —— 技能自带目录（**推荐**，拷这里技能即自包含）；
3. **`allenai/specter2_base`** —— 走 HF 缓存 / 联网下载（默认，离线机器用不了）。

命中 1 或 2 时，进程内自动设 `HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1`，**完全不联网**。

## 推荐做法：把模型打包进技能目录

### 在联网机器上（一次）

先跑一次让权重进 HF 缓存（或你已经跑过），然后用 `model_tool.py` 导出到技能内：

```powershell
# 1) 确保缓存里有模型（若没跑过，先跑一次 score，或直接 verify 会提示）
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" where

# 2) 从 HF 缓存复制到 <skill>/models/specter2_base/
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" export
#   done: 6 files, 441 MB
#   OK: bundle is complete.
```

### 拷到离线机器

把**整个 `wos-research/` 技能文件夹**（含 `models/specter2_base/`）拷到离线机器的技能目录即可；或只拷 `models/` 子目录，放到离线机器的 `wos-research/models/`。

放置后目录形如：
```
wos-research/
├── scripts/
├── models/
│   └── specter2_base/
│       ├── config.json
│       ├── pytorch_model.bin          # ~439MB
│       ├── tokenizer.json
│       ├── tokenizer_config.json
│       ├── special_tokens_map.json
│       └── vocab.txt
└── ...
```

### 在离线机器上验证

```powershell
# 只检查文件齐全（纯标准库，秒回）
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" verify

# 真正离线加载一次（需 sentence-transformers；确认能 encode）
uv run --no-project --python 3.11 --with numpy --with sentence-transformers `
    python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" verify --load
#   OK: loaded (dim 768); sanity cos(unrelated)=0.78
```

`where` 子命令随时可查技能实际会加载哪个路径：
```powershell
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" where
#   skill will load  : ...\models\specter2_base  [bundled in skill]
```

## 备选做法：不动技能，改放 HF 缓存 或 用环境变量

- **复制 HF 缓存**：把联网机器的
  `~/.cache/huggingface/hub/models--allenai--specter2_base/`
  整个拷到离线机器**相同路径**，并设 `HF_HUB_OFFLINE=1`。缺点：路径依赖用户目录、含 blobs/refs/snapshots 结构，不如打包进技能干净。
- **`WOS_SPECTER_PATH`**：模型放任意目录（如共享盘 `D:\models\specter2_base`），设
  `WOS_SPECTER_PATH=D:\models\specter2_base`。适合多技能共用一份模型、或不想让 440MB 进技能文件夹。

## 需要哪些文件（最小集）

`model_tool.py verify` 检查的必需文件：
- `config.json`、`tokenizer_config.json`、`vocab.txt`
- 权重二选一：`pytorch_model.bin` **或** `model.safetensors`
- 建议一并带上：`special_tokens_map.json`、`tokenizer.json`

## 完全不用语义通道（无模型也能跑）

若离线机器实在不便放模型，`relevance.py score` / `quality` 支持 `--no-sem`：仅用 BM25（词法）+ 关键词 Jaccard 算 per_doc 与 Q，跳过 SPECTER2。质量会下降（同义/术语漂移识别变弱、Q 的 centroid_cos 记 0），但流程完整可用。作为降级兜底，不作默认。
