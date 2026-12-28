#!/usr/bin/env python3
"""recommend.py - rank OCR backends for THIS machine and THIS kind of document.

Combines the hardware probe (probe.py) with the catalogue (catalog.json) and
prints a ranked shortlist plus the exact install/run commands. Nothing is
installed and no network call is made: it is advice, not action.

    python recommend.py                          # every task, any privacy
    python recommend.py --task paper            # academic papers
    python recommend.py --task scan --privacy local   # scans that must stay local
    python recommend.py --json --top 3
    python recommend.py --probe snapshot.json    # reuse an earlier probe

Scoring is deliberately simple and documented in references/model-catalog.md:
quality tier + task fit + hardware headroom + setup effort + runnability.
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import _catalog as cat_lib  # noqa: E402
import probe as probe_lib  # noqa: E402


def build(hw, task=None, privacy="any", top=None, catalog=None, binaries=None):
    cat = catalog if catalog is not None else cat_lib.load()
    errs = cat_lib.validate(cat)
    if errs:
        raise ValueError("catalog.json invalid: " + "; ".join(errs))
    result = cat_lib.rank(cat, hw, task=task, privacy=privacy,
                          binaries=binaries, limit=top)
    result["task"] = task
    result["task_label"] = ((cat.get("task_tags") or {}).get(task) or {}).get("label") if task else None
    result["privacy"] = privacy
    result["as_of"] = cat.get("as_of")
    return result


def _table(result):
    rows = []
    for i, r in enumerate(result["recommended"], 1):
        rows.append({
            "#": i,
            "backend": r["id"],
            "kind": "云" if r["kind"] == "cloud" else "本地",
            "quality": r["quality"],
            "score": r["score"],
            "ready": "可跑" if r["ready"] else ("待安装" if r["adapter"] != "manual" else "仅配方"),
        })
    return cat_lib.render_table(rows)


def print_human(result):
    hw = result["hardware"]
    print("== OCR 方案推荐 ==")
    print("硬件: {} 核 | 内存 {} GB | 显存 {} GB{} | 可用磁盘 {} GB".format(
        hw["cores"], hw["ram_gb"], hw["vram_gb"],
        " (" + hw["gpu_name"] + ")" if hw.get("gpu_name") else "",
        hw["disk_gb"]))
    if result.get("task"):
        print("任务: {} ({})".format(result["task"], result.get("task_label") or ""))
    print("隐私: {}".format({"any": "不限", "local": "只在本机",
                              "cloud": "只用云端"}.get(result["privacy"], result["privacy"])))
    print("目录版本: {}".format(result.get("as_of")))

    rec = result["recommended"]
    if rec:
        print("\n-- 推荐（分数越高越合适）--")
        print(_table(result))
        top = rec[0]
        print("\n首选: {}  [{}]".format(top["display_name"], top["id"]))
        for reason in top["reasons"]:
            print("  · " + reason)
        for w in top["warnings"]:
            print("  ! " + w)
        print("  许可: {}".format(top["license"] +
                                 ("" if top["license_verified"] else "（未核实，商用前须自查）")))
        if top["install"]:
            print("  安装:")
            for cmd in top["install"]:
                print("    " + cmd)
        if top["run"]:
            print("  运行: " + top["run"])
        else:
            print("  运行: 本 skill 不代跑，配方见 references/local-models.md")
    else:
        print("\n没有可用方案。")

    if result["rejected"]:
        print("\n-- 被排除 --")
        for r in result["rejected"][:8]:
            print("  {} ({}): {}".format(r["id"], r.get("kind"), r.get("reason")))

    for note in result["notes"]:
        print("\n注意: " + note)
    print("\n按 id 跑: python ocr.py <file> --backend <id>   （--backend auto = 有 key 走云端，否则最佳本地）")


def main(argv=None):
    ap = argparse.ArgumentParser(description="rank OCR backends for this machine")
    ap.add_argument("--task", help="document type; see catalog.json task_tags")
    ap.add_argument("--privacy", default="any", choices=["any", "local", "cloud"],
                    help="local = never send the document out (default any)")
    ap.add_argument("--top", type=int, default=None, help="keep only the first N")
    ap.add_argument("--json", action="store_true", help="emit only one strict-JSON line")
    ap.add_argument("--probe", default=None, help="reuse a probe JSON file instead of probing")
    ap.add_argument("--path", default=None, help="measure free disk space at this path")
    ap.add_argument("--catalog", default=None, help="override catalog.json path")
    args = ap.parse_args(argv)

    try:
        if args.probe:
            with open(args.probe, encoding="utf-8") as fh:
                hw = json.load(fh)
        else:
            hw = probe_lib.probe(path=args.path)
        cat = cat_lib.load(args.catalog) if args.catalog else None
        result = build(hw, task=args.task, privacy=args.privacy, top=args.top,
                       catalog=cat)
    except (ValueError, OSError) as exc:
        print("recommend.py 出错: {}".format(exc), file=sys.stderr)
        return 2

    if not args.json:
        print_human(result)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
