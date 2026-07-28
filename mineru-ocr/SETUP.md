# mineru-ocr — 环境配置引导

开工前先跑**确定性、只读**的自检（不调用 MinerU、不落盘）。用**你选定的 Python 解释器**跑（不依赖 uv；uv 用户可 `uv run --no-project python …` 作等价快捷方式）：

```powershell
python "${CLAUDE_SKILL_DIR}/check_env.py"   # 或 py -3.12 …，或任意解释器
```

它打印 ✓/✗/⚠ 清单 + 最后一行 JSON。按缺项补：`who: agent`（装 requests）可让 Claude 代做（**先问你**）；`who: user`（拿 token）照下面做。token 只报"在不在 + 掩码"。

## Python

`ocr.py` 只用 `requests`，**Python ≥ 3.8** 即可。选一个解释器，后续 `ocr.py` 与自检都用它。

## MinerU token

`MINERU_API_KEY`（**必需**）——MinerU 云端 API 的 Bearer Token。

1. 打开 https://mineru.net/ ，注册 / 登录。
2. 在账户 / API 页申请 **API Token**（对应 v4 API）。
3. 让脚本读到：`setx MINERU_API_KEY "你的token"`（**重开**终端），或填 `mineru-ocr/.env`（拷 `.env.example` 为 `.env`，写 `MINERU_API_KEY=你的token`）。解析顺序 进程 env → `.env` → 注册表；`.env` 已 gitignore，别把 token 贴进命令行 / 日志。

## Packages

在你选定的解释器里装（可让 Claude 代装）：

```powershell
python -m pip install requests
# uv 用户：uv pip install requests（可选）
```
