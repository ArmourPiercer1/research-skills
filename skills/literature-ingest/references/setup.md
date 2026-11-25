# literature-ingest — 环境配置引导


## 推荐：统一依赖根（一条命令搞定）

```bash
python <repo>/scripts/rs.py deps init
python <repo>/scripts/rs.py deps install literature-ingest
python <repo>/scripts/rs.py deps secrets check
```

之后用 `rs run literature-ingest scripts/check_env.py`。密钥写在
`<deps_root>/secrets/.env`（默认 `~/research-skills-dependencies/secrets/.env`），
不要放进 skill 目录。下面的手工步骤仍然有效，适合已有自选解释器 / 不想用依赖根的场景。

开工前先跑**确定性、只读**的自检（它对本地端口只做 TCP 连通探测，不发任何请求体或凭证）。用**你选定的 Python 解释器**跑（不依赖 uv；uv 用户可用 `uv run --no-project python …` 作等价快捷方式）：

```powershell
python "${SKILL_DIR}/scripts/check_env.py"   # 或 py -3.12 …，或某个 conda env 的 python.exe
```

它打印 ✓/✗/⚠ 清单 + 最后一行 JSON。按 `id` 分节补齐：`who: agent`（装包、建缺失子目录）可让 Claude 代做（**先问你**）；`who: user` 按下面步骤自己配。密钥只报"在不在 + 掩码"。

## Python

`import_pdf.py` 用 pyzotero 写 Zotero，建议 **Python ≥ 3.9**（skill 内示例用 3.12）。选一个解释器，记下路径（`python -c "import sys; print(sys.executable)"`），后续脚本与自检都用它。

## Zotero key

`ZOTERO_API_KEY` + `ZOTERO_LIBRARY_ID`（都**必需**；`ZOTERO_LIBRARY_TYPE` 个人库默认 `user`，group 库才设 `group`）。

1. 登录 https://www.zotero.org/settings/keys ，点 **Create new private key**。
2. 勾 **Allow library access** 与 **Allow write access**（写入必须），保存并复制 key。
3. `ZOTERO_LIBRARY_ID`：个人库 = 你的 **userID**（纯数字，见 https://www.zotero.org/settings/security 或 keys 页）；group 库填 group 号并把 `ZOTERO_LIBRARY_TYPE` 设成 `group`。
4. 让脚本读到：`setx ZOTERO_API_KEY "..."`（重开终端）等，或填 `literature-ingest/.env`（拷 `.env.example` 为 `.env`）。解析顺序 进程 env → `<deps_root>/secrets/.env` → `.env` → 注册表；key 已 gitignore，别贴进命令行。

## Obsidian vault

`OBSIDIAN_VAULT` = 你的 vault 根目录**绝对路径**（如 `D:\ResearchLibrary\ObsidianVault`）；笔记路径据此计算。设置方式同上。

## Zotero desktop

本 skill 是 **desktop-required** 模式：查重 + 读正式 Better BibTeX citekey 要走 Zotero 本地 API（`127.0.0.1:23119`）。

1. **打开 Zotero 桌面端并保持运行**——关着时自检 `svc.zotero` 会 `[MISS]`，实际写入会报 `WinError 10061`。
2. 装 **Better BibTeX** 插件（否则拿不到正式 citekey）：下载 zotero-better-bibtex 的 `.xpi` → Zotero → Tools → Plugins → 齿轮 → Install Plugin From File。

## Obsidian REST

建 / 更笔记通过 Obsidian 的 **Local REST API** 社区插件（`mcp__obsidian__*` 走它）。

1. Obsidian → Settings → Community plugins → Browse → 搜 **Local REST API** → Install → Enable。
2. 保持 Obsidian 打开着**该 vault**。自检探测 `127.0.0.1:27124`(https) / `27123`(http)，任一在监听即 `[ OK ]`。

## Vault folders

vault 下需要 `10-Literature/`（文献笔记）和 `20-OCR/`（OCR 全文）两个目录。缺了可让 Claude 代建（`who: agent`），或自己在 vault 里新建同名文件夹。

## Packages

在你选定的解释器里装（可让 Claude 代装）：

```powershell
python -m pip install pyzotero pymupdf python-dotenv
# uv 用户：uv pip install pyzotero pymupdf python-dotenv（可选）
```

`pyzotero` **必需**（写 Zotero）；`pymupdf` 仅在没传 `--title` 时兜底读 PDF 内嵌标题（可选）；`python-dotenv` 缺了也能用进程环境 / 注册表（`import_pdf.py` 内置降级）。
