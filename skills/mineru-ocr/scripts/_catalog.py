#!/usr/bin/env python3
"""_catalog.py - the OCR plan catalogue: load, validate, score, discover.

Single data source is `catalog.json` next to this file. Nothing here performs
network I/O, installs anything, or imports a heavy ML package: it is safe to
import from `preflight.py`, `recommend.py`, `probe.py` and `ocr.py`, and safe to
run on a machine that has no OCR runtime at all.

Vocabulary
----------
provider : one concrete way to turn a PDF/image into Markdown. `kind` is
           "cloud" (vendor HTTP API, needs a key) or "local" (weights on disk).
adapter  : how THIS skill can run it - "builtin" (in ocr.py), "cli" (declared
           command template, we shell out), "manual" (catalogue + recipe only;
           ocr.py refuses to pretend it can run it).

Fit is computed from a hardware probe (see probe.py), never from guesses about
the current machine.
"""

import json
import os
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG_PATH = HERE / "catalog.json"

KINDS = ("cloud", "local")
ADAPTERS = ("builtin", "cli", "manual")
QUALITIES = ("flagship", "strong", "good", "basic")
CONFIDENCE = ("verified", "reported", "estimate")

QUALITY_SCORE = {"flagship": 40.0, "strong": 32.0, "good": 22.0, "basic": 12.0}

#: locals that a single executable can satisfy; used for runtime discovery.
KNOWN_BINARIES = ("mineru-kit", "paddleocr", "marker_single", "vllm", "olmocr")


def load(path=None):
    p = Path(path) if path else CATALOG_PATH
    with open(str(p), encoding="utf-8") as fh:
        return json.load(fh)


def get(cat, provider_id):
    for p in cat.get("providers", []):
        if p.get("id") == provider_id:
            return p
    return None


def ids(cat):
    return [p["id"] for p in cat.get("providers", [])]


# --------------------------------------------------------------------------- #
# validation
# --------------------------------------------------------------------------- #

_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def validate(cat):
    """Return a list of human-readable problems; empty list means valid.

    Cheap structural guard so a hand-edited catalog.json cannot silently ship a
    provider that no runner can execute or that a recommender mis-scores.
    """
    errs = []
    if not isinstance(cat, dict):
        return ["catalog root is not an object"]
    if cat.get("schema_version") != 1:
        errs.append("schema_version must be 1")
    tags = cat.get("task_tags") or {}
    if not tags:
        errs.append("task_tags is empty")
    scale = cat.get("quality_scale") or {}
    for q in QUALITIES:
        if q not in scale:
            errs.append("quality_scale missing '{}'".format(q))

    seen = set()
    provs = cat.get("providers")
    if not isinstance(provs, list) or not provs:
        return errs + ["providers must be a non-empty list"]

    for i, p in enumerate(provs):
        where = "providers[{}]".format(i)
        if not isinstance(p, dict):
            errs.append(where + " is not an object")
            continue
        pid = p.get("id") or ""
        where = "provider '{}'".format(pid or where)
        if not _ID_RE.match(pid):
            errs.append(where + ": id must be kebab-case")
        if pid in seen:
            errs.append(where + ": duplicate id")
        seen.add(pid)

        for key in ("display_name", "vendor", "summary"):
            if not (p.get(key) or "").strip():
                errs.append(where + ": missing " + key)
        if p.get("kind") not in KINDS:
            errs.append(where + ": kind must be one of " + ",".join(KINDS))
        if p.get("quality") not in QUALITIES:
            errs.append(where + ": quality must be one of " + ",".join(QUALITIES))
        if p.get("confidence") not in CONFIDENCE:
            errs.append(where + ": confidence must be one of " + ",".join(CONFIDENCE))

        for key in ("best_for", "weak_for"):
            val = p.get(key, [])
            if not isinstance(val, list):
                errs.append(where + ": " + key + " must be a list")
                continue
            for t in val:
                if t not in tags:
                    errs.append(where + ": " + key + " has unknown task '{}'".format(t))
        overlap = set(p.get("best_for") or []) & set(p.get("weak_for") or [])
        if overlap:
            errs.append(where + ": task(s) both best and weak: " + ",".join(sorted(overlap)))

        out = p.get("output")
        if not isinstance(out, dict) or not all(
                isinstance(out.get(k), bool) for k in ("markdown", "images", "json", "bbox")):
            errs.append(where + ": output must be {markdown,images,json,bbox} booleans")
        if p.get("formula") not in ("latex", "text", "none"):
            errs.append(where + ": formula must be latex|text|none")

        effort = p.get("setup_effort")
        if not isinstance(effort, int) or not 1 <= effort <= 5:
            errs.append(where + ": setup_effort must be an int 1..5")

        ev = p.get("evidence") or []
        if not isinstance(ev, list) or not ev or not all(
                isinstance(u, str) and u.startswith("http") for u in ev):
            errs.append(where + ": evidence must be a non-empty list of http(s) URLs")

        adapter = p.get("adapter")
        if adapter not in ADAPTERS:
            errs.append(where + ": adapter must be one of " + ",".join(ADAPTERS))
        inv = p.get("invoke")
        if adapter == "cli":
            if not isinstance(inv, dict):
                errs.append(where + ": cli adapter needs an invoke object")
            else:
                cmd = inv.get("command") or []
                strat = inv.get("strategy")
                if not isinstance(cmd, list) or not cmd:
                    errs.append(where + ": invoke.command must be a non-empty list")
                else:
                    if "{input}" not in cmd:
                        errs.append(where + ": invoke.command must contain {input}")
                    if strat == "native" and "{md}" not in cmd:
                        errs.append(where + ": native strategy needs {md}")
                    if strat == "glob" and "{dir}" not in cmd:
                        errs.append(where + ": glob strategy needs {dir}")
                    if strat not in ("native", "glob"):
                        errs.append(where + ": invoke.strategy must be native|glob")
                bins = (p.get("requires") or {}).get("binaries") or []
                if not bins:
                    errs.append(where + ": cli adapter must declare requires.binaries")
                elif cmd and cmd[0] not in bins:
                    errs.append(where + ": invoke.command[0] '{}' not in requires.binaries"
                                .format(cmd[0]))
        elif inv is not None:
            errs.append(where + ": only cli adapters declare invoke")

        if p.get("kind") == "cloud":
            if p.get("resource") is not None:
                errs.append(where + ": cloud provider must have resource=null")
            if p.get("offline"):
                errs.append(where + ": cloud provider cannot be offline")
            if not p.get("secrets"):
                errs.append(where + ": cloud provider must declare secrets")
        elif p.get("kind") == "local":
            res = p.get("resource")
            if not isinstance(res, dict):
                errs.append(where + ": local provider needs a resource object")
            else:
                for k in ("vram_min_gb", "vram_rec_gb", "ram_min_gb", "ram_rec_gb",
                          "disk_gb"):
                    v = res.get(k)
                    if not isinstance(v, (int, float)) or v < 0:
                        errs.append(where + ": resource.{} must be a number >= 0".format(k))
                if res.get("vram_rec_gb", 0) < res.get("vram_min_gb", 0):
                    errs.append(where + ": vram_rec_gb < vram_min_gb")
                if res.get("ram_rec_gb", 0) < res.get("ram_min_gb", 0):
                    errs.append(where + ": ram_rec_gb < ram_min_gb")
                if not isinstance(res.get("cpu_capable"), bool):
                    errs.append(where + ": resource.cpu_capable must be a boolean")
            if not p.get("offline"):
                errs.append(where + ": local provider must have offline=true")
    return errs


# --------------------------------------------------------------------------- #
# hardware normalisation
# --------------------------------------------------------------------------- #

def hw_summary(hw):
    """Collapse a probe snapshot into the few numbers scoring needs."""
    hw = hw or {}
    gpus = hw.get("gpus") or []
    best_vram = 0.0
    for g in gpus:
        try:
            best_vram = max(best_vram, float(g.get("vram_gb") or 0))
        except (TypeError, ValueError):
            continue
    cpu = hw.get("cpu") or {}
    disk = hw.get("disk") or {}
    return {
        "vram_gb": best_vram,
        "ram_gb": float(hw.get("ram_gb") or 0),
        "disk_gb": float(disk.get("free_gb") or 0),
        "cores": int(cpu.get("cores_logical") or 0),
        "gpu_count": len(gpus),
        "gpu_name": (gpus[0].get("name") if gpus else ""),
    }


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def resource_fit(provider, hw_s):
    """(fits, hard_reasons, warnings, headroom).

    `fits` is False only on a hard gap the user cannot work around by patience:
    not enough VRAM for a GPU-only model, not enough RAM, not enough disk.
    Slow-but-runnable (CPU-capable model on a CPU box) still fits.
    """
    res = provider.get("resource")
    if provider.get("kind") == "cloud" or not res:
        return True, [], [], 1.0

    hard, warn = [], []
    vram_min = _num(res.get("vram_min_gb"))
    vram_rec = _num(res.get("vram_rec_gb"))
    ram_min = _num(res.get("ram_min_gb"))
    ram_rec = _num(res.get("ram_rec_gb"))
    disk = _num(res.get("disk_gb"))
    cpu_capable = bool(res.get("cpu_capable"))

    if vram_min > 0 and hw_s["vram_gb"] < vram_min:
        if cpu_capable:
            warn.append("无独显/显存不足（需 {} GB，本机 {} GB），走 CPU 会很慢"
                        .format(_fmt(vram_min), _fmt(hw_s["vram_gb"])))
        else:
            hard.append("显存不足：需要 {} GB，本机 {} GB"
                        .format(_fmt(vram_min), _fmt(hw_s["vram_gb"])))
    elif vram_min == 0 and not cpu_capable and hw_s["vram_gb"] <= 0:
        hard.append("必须 GPU，本机未探测到可用显卡")

    if ram_min and hw_s["ram_gb"] < ram_min:
        hard.append("内存不足：需要 {} GB，本机 {} GB"
                    .format(_fmt(ram_min), _fmt(hw_s["ram_gb"])))
    if disk and hw_s["disk_gb"] < disk:
        hard.append("磁盘不足：权重需约 {} GB，可用 {} GB"
                    .format(_fmt(disk), _fmt(hw_s["disk_gb"])))
    elif disk and hw_s["disk_gb"] < disk * 3:
        warn.append("磁盘偏紧：权重约 {} GB，可用 {} GB（含推理中间产物）"
                    .format(_fmt(disk), _fmt(hw_s["disk_gb"])))

    if hard:
        return False, hard, warn, 0.0

    ratios = []
    if vram_rec:
        ratios.append(hw_s["vram_gb"] / vram_rec)
    if ram_rec:
        ratios.append(hw_s["ram_gb"] / ram_rec)
    if disk:
        ratios.append(hw_s["disk_gb"] / disk)
    headroom = min(ratios) if ratios else 1.0
    if hw_s["vram_gb"] and vram_rec and hw_s["vram_gb"] < vram_rec:
        warn.append("显存低于推荐值（建议 {} GB，本机 {} GB）：需降分辨率/并发"
                    .format(_fmt(vram_rec), _fmt(hw_s["vram_gb"])))
    return True, [], warn, headroom


def _fmt(x):
    x = _num(x)
    return "{:g}".format(x)


# --------------------------------------------------------------------------- #
# discovery
# --------------------------------------------------------------------------- #

def deps_root():
    root = (os.environ.get("RS_DEPS_ROOT")
            or os.environ.get("RESEARCH_SKILLS_HOME")
            or "").strip()
    if root:
        return Path(root)
    candidate = Path(os.path.expanduser("~")) / "research-skills-dependencies"
    return candidate if candidate.is_dir() else None


def discover_binaries(root=None):
    """Locate OCR CLIs without importing anything or touching the network.

    Search order: PATH first, then `<deps_root>/venvs/*/bin/` (or Scripts/ on
    Windows) so a `rs deps`-managed venv is found without activation.
    Returns {name: absolute path}. Read-only and cheap.
    """
    found = {}
    for name in KNOWN_BINARIES:
        p = shutil.which(name)
        if p:
            found[name] = p
    root = Path(root) if root else deps_root()
    if root:
        venvs = root / "venvs"
        if venvs.is_dir():
            subdirs = ("Scripts", "bin")
            for venv in sorted(venvs.iterdir()):
                if not venv.is_dir():
                    continue
                for sd in subdirs:
                    base = venv / sd
                    if not base.is_dir():
                        continue
                    for name in KNOWN_BINARIES:
                        if name in found:
                            continue
                        for cand in (base / name, base / (name + ".exe"),
                                     base / (name + ".cmd")):
                            if cand.is_file():
                                found[name] = str(cand)
                                break
    return found


def runtime_ready(provider, binaries):
    """Can this skill actually execute the provider right now?"""
    adapter = provider.get("adapter")
    if adapter == "builtin":
        return True
    if adapter != "cli":
        return False
    bins = (provider.get("requires") or {}).get("binaries") or []
    return any(b in binaries for b in bins)


# --------------------------------------------------------------------------- #
# scoring / ranking
# --------------------------------------------------------------------------- #

def _task_score(provider, task):
    best = provider.get("best_for") or []
    weak = provider.get("weak_for") or []
    if task is None:
        return 15.0, None
    if task in best:
        return 25.0, None
    if task in weak:
        return 0.0, "明确不擅长 '{}' 类文档".format(task)
    return 8.0, None


def _resource_score(provider, headroom):
    if provider.get("kind") == "cloud":
        return 15.0
    if headroom >= 2.0:
        return 20.0
    if headroom >= 1.5:
        return 17.0
    if headroom >= 1.15:
        return 13.0
    if headroom >= 1.0:
        return 9.0
    return 0.0


def score(provider, hw_s, task=None, binaries=None):
    """Return a dict with the score, sub-scores and human reasons."""
    binaries = binaries or {}
    fits, hard, warn, headroom = resource_fit(provider, hw_s)
    t_score, t_note = _task_score(provider, task)
    q_score = QUALITY_SCORE.get(provider.get("quality"), 10.0)
    r_score = _resource_score(provider, headroom)
    setup = provider.get("setup_effort") or 3
    s_score = max(0.0, 6 - setup) * 1.2
    ready = runtime_ready(provider, binaries)
    runnable = 6.0 if ready else 0.0

    total = q_score + t_score + r_score + s_score + runnable
    if hard:
        total = 0.0

    reasons = []
    reasons.append("质量档 {}{}".format(provider.get("quality"),
                                       "（" + provider.get("quality_evidence", "") + "）"
                                       if provider.get("quality_evidence") else ""))
    if task and task in (provider.get("best_for") or []):
        reasons.append("擅长 '{}' 类文档".format(task))
    if t_note:
        reasons.append(t_note)
    if provider.get("kind") == "cloud":
        reasons.append("云端 API：不占本机算力，但文档要上送")
    else:
        res = provider.get("resource") or {}
        if _num(res.get("vram_min_gb")) <= 0:
            reasons.append("本地推理：无显存门槛（CPU 可跑）/ 内存 {} GB / 磁盘 {} GB".format(
                _fmt(res.get("ram_min_gb")), _fmt(res.get("disk_gb"))))
        else:
            reasons.append("本地推理：显存门槛 {} GB / 内存 {} GB / 磁盘 {} GB".format(
                _fmt(res.get("vram_min_gb")), _fmt(res.get("ram_min_gb")),
                _fmt(res.get("disk_gb"))))
        if headroom >= 2.0:
            reasons.append("硬件余量充足（>=2x 推荐配置）")
        elif headroom >= 1.5:
            reasons.append("硬件够用（约 {:d}% 推荐配置）".format(int(headroom * 100)))
        elif headroom >= 1.15:
            reasons.append("硬件偏紧（约 {:d}% 推荐配置）".format(int(headroom * 100)))
        else:
            reasons.append("硬件刚好卡在推荐配置线上（{:d}%）：需降分辨率或并发"
                           .format(int(headroom * 100)))
    if not ready:
        if provider.get("adapter") == "manual":
            reasons.append("本 skill 只给配方，不代跑")
        else:
            reasons.append("缺可执行文件（装好后可一键跑）")

    return {
        "score": round(total, 1),
        "fits": fits,
        "ready": ready,
        "headroom": round(headroom, 2),
        "hard_blockers": hard,
        "warnings": warn,
        "reasons": reasons,
        "sub": {
            "quality": q_score,
            "task": t_score,
            "resource": r_score,
            "setup": round(s_score, 1),
            "runnable": runnable,
        },
    }


def rank(cat, hw, task=None, privacy="any", binaries=None, limit=None):
    """Rank providers for this hardware/task/privacy.

    privacy: "any" | "local" (never let a document leave the machine) | "cloud".
    Returns {"hardware": {...}, "recommended": [...], "rejected": [...],
             "notes": [...]}.
    """
    if privacy not in ("any", "local", "cloud"):
        raise ValueError("privacy must be any|local|cloud")
    hw_s = hw_summary(hw)
    binaries = binaries if binaries is not None else discover_binaries()
    recommended, rejected, notes = [], [], []

    if task is not None and task not in (cat.get("task_tags") or {}):
        raise ValueError("unknown task '{}'; choose from {}".format(
            task, ",".join(sorted(cat.get("task_tags") or {}))))

    for p in cat.get("providers", []):
        if privacy == "local" and p.get("kind") != "local":
            rejected.append({"id": p["id"], "display_name": p.get("display_name"),
                             "reason": "要求本地处理，云端 API 被排除",
                             "kind": p.get("kind")})
            continue
        if privacy == "cloud" and p.get("kind") != "cloud":
            continue
        s = score(p, hw_s, task=task, binaries=binaries)
        row = {
            "id": p["id"],
            "display_name": p.get("display_name"),
            "vendor": p.get("vendor"),
            "kind": p.get("kind"),
            "adapter": p.get("adapter"),
            "quality": p.get("quality"),
            "offline": bool(p.get("offline")),
            "secrets": p.get("secrets") or [],
            "run": run_hint(p),
            "install": p.get("install") or [],
            "notes": p.get("notes", ""),
            "license": p.get("license"),
            "license_verified": bool(p.get("license_verified")),
            "cost": p.get("cost"),
            "confidence": p.get("confidence"),
        }
        row.update(s)
        if s["fits"]:
            recommended.append(row)
        else:
            row["reason"] = "；".join(s["hard_blockers"]) or "不满足硬件要求"
            rejected.append(row)

    recommended.sort(key=lambda r: (-r["score"], r["id"]))

    if task and not any(task in (p.get("best_for") or [])
                        for p in cat.get("providers", [])):
        notes.append("没有任何后端把 '{}' 列为强项：下面的排序只是相对最优，"
                     "结果必须人工复核（这类文档建议先小样本试，或考虑专用模型/云端更强的服务）。"
                     .format(task))
    if hw_s["vram_gb"] <= 0:
        notes.append("未探测到 NVIDIA/AMD 显卡：只能用 CPU 可跑的方案，或走云端 API。")
    if privacy == "local" and not any(r["ready"] for r in recommended):
        notes.append("本地方案都还没装好：按上面任一家的 install 命令装进依赖根，再重跑。")
    if task and not recommended:
        notes.append("没有同时满足任务与硬件的方案：放宽 --task 或改用云端。")
    if limit:
        recommended = recommended[:limit]
    return {"hardware": hw_s, "recommended": recommended, "rejected": rejected,
            "notes": notes}


def run_hint(provider):
    """The exact command a caller can run through this skill, if any."""
    if provider.get("adapter") == "builtin":
        return "python ocr.py <file> --backend {}".format(provider["id"])
    if provider.get("adapter") == "cli":
        return "python ocr.py <file> --backend {}".format(provider["id"])
    return None


def render_table(rows):
    """Plain-text table for console output (no external deps)."""
    if not rows:
        return ""
    heads = list(rows[0].keys())
    widths = [len(h) for h in heads]
    for r in rows:
        for i, h in enumerate(heads):
            widths[i] = max(widths[i], len(str(r.get(h, ""))))
    out = ["  ".join(h.ljust(widths[i]) for i, h in enumerate(heads)).rstrip(),
           "  ".join("-" * widths[i] for i in range(len(heads)))]
    for r in rows:
        out.append("  ".join(str(r.get(h, "")).ljust(widths[i])
                             for i, h in enumerate(heads)).rstrip())
    return "\n".join(out)
