# 阅读清单 / 注释书目 — 形态说明

本清单**由脚本自动生成**，一般不手写：

```powershell
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/litpool.py" readinglist --pool "<wd>/pool.json" --out "<wd>/reading-list.md"
```

生成的每个 included 条目形如（按年份倒序）：

```markdown
## `[@smith2020]` A Foundational Study — Smith (2020)
- 质量: high | 获取: ✓ 全文 | DOI: 10.1000/abc
- <摘要前 400 字，作一句话注释>
```

获取状态图标：`✓ 全文` = acquired，`◐ 仅摘要` = abstract-only，`✗ 未获取` = failed，`… 待获取` = pending。

需要人工润色注释时，在生成后直接编辑该文件即可；`[@id]` 与候选池一一对应，可直接用作综述的「参考文献」小节来源。未获取的文献不在此清单，见 `unacquired.md`。
