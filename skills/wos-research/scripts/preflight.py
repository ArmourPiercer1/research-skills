#!/usr/bin/env python3
"""preflight.py - the single, read-only capability preflight for wos-research.

THE ONLY legitimate environment / dependency / model / secret detection entry for
this skill. Callers (the agent, sibling skills, orchestrators) must NOT read .env,
print env vars, enumerate Python, or import-test packages themselves - run this and
consume its JSON. See the "Mandatory preflight contract" section in SKILL.md.

Deterministic, read-only, side-effect-free: never writes, installs, downloads, or
calls any external API. Secrets are reported as {present, source} ONLY - never a
plaintext, prefixed, suffixed, or masked value.

Run it with the SAME Python interpreter you intend to use for this skill's scripts
(the semantic tier - relevance.py - needs Python 3.11/3.12 + numpy +
sentence-transformers, so preflight reports that tier honestly only when run under
that interpreter):

    python preflight.py                                    # human checklist + JSON line
    python preflight.py --json-only                        # one strict-JSON line
    python preflight.py --json-only --strict               # exit 1 if unavailable, 2 if error
    python preflight.py --capability specter2_scoring --strict   # gate a sub-capability

Default exit is ALWAYS 0 when the check completes (availability lives in the JSON);
only --strict maps availability to an exit code.

Env resolution mirrors _common.hydrate_env: process env -> <deps_root>/secrets/.env -> <skill>/.env ->
Windows registry (HKCU/HKLM). Output schema: <skill>/schemas/preflight.schema.json.
"""

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

try:  # keep non-ASCII output alive on a legacy Windows (gbk) console
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

SKILL = "wos-research"
SCHEMA_VERSION = 1
_HERE = Path(__file__).resolve().parent      # .../wos-research/scripts
_SKILL_DIR = _HERE.parent                     # .../wos-research
DOTENV = _SKILL_DIR / ".env"
SETUP_DOC = "references/setup.md"


# --------------------------------------------------------------------------- #
# Env resolution (process env -> .env -> Windows registry). Never prints values.
# --------------------------------------------------------------------------- #
def _read_registry_env(name):
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    for root, sub in (
        (winreg.HKEY_CURRENT_USER, "Environment"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ):
        try:
            with winreg.OpenKey(root, sub) as key:
                val, regtype = winreg.QueryValueEx(key, name)
        except OSError:
            continue
        if val:
            if regtype == winreg.REG_EXPAND_SZ:
                val = os.path.expandvars(val)
            return val
    return None


def _load_dotenv(path):
    out = {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def _deps_env_path():
    """<deps_root>/secrets/.env — machine-wide secrets, outside the skill."""
    root = (os.environ.get("RS_DEPS_ROOT")
            or os.environ.get("RESEARCH_SKILLS_HOME")
            or "").strip()
    if not root:
        candidate = os.path.join(os.path.expanduser("~"),
                                 "research-skills-dependencies")
        if not os.path.isdir(candidate):
            return None
        root = candidate
    return os.path.join(root, "secrets", ".env")


_DOTENV_PATHS = [p for p in (_deps_env_path(), str(DOTENV)) if p]
_DOTENV = {}
for _p in _DOTENV_PATHS:
    for _k, _v in _load_dotenv(_p).items():
        _DOTENV.setdefault(_k, _v)


def resolve(name):
    """Return (value_or_None, source). source in {env, .env, registry, None}.

    The value never leaves this function's callers except as a boolean presence.
    """
    v = os.environ.get(name)
    if v:
        return v, "env"
    v = _DOTENV.get(name)
    if v:
        return v, ".env"
    v = _read_registry_env(name)
    if v:
        return v, "registry"
    return None, None


def present(name):
    """Presence + source ONLY - the sole secret projection this script emits."""
    _v, src = resolve(name)
    return {"present": bool(_v), "source": src}


def have(mod):
    """True if `mod` is importable in THIS interpreter (without importing it)."""
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _git_head():
    try:
        out = subprocess.run(
            ["git", "-C", str(_SKILL_DIR), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


# --------------------------------------------------------------------------- #
# Check accumulator (kept for the human console + checks[] array)
# --------------------------------------------------------------------------- #
CHECKS = []


def add(cid, group, status, who=None, detail="", fix="", doc=""):
    # status: "ok" | "missing" (required, blocking) | "warn" (recommended)
    CHECKS.append({"id": cid, "group": group, "status": status, "who": who,
                   "detail": detail, "fix": fix, "doc": doc})


def check_interpreter():
    v = sys.version_info
    ver = "{}.{}.{}".format(v.major, v.minor, v.micro)
    meets = (v.major, v.minor) in ((3, 11), (3, 12))
    add("py.version", "interpreter", "ok" if meets else "warn",
        who=None if meets else "user",
        detail="{} at {}".format(ver, sys.executable),
        fix="" if meets else "relevance.py 需 Python 3.11 或 3.12（3.13/3.14 上 numpy BLAS 会崩）；"
            "wos_pool.py/wos_search.py 任意版本可跑",
        doc=SETUP_DOC + "#python")
    return meets


def check_secret():
    val, src = resolve("WOS_API_KEY")
    if val:
        add("secret.WOS_API_KEY", "secret", "ok", detail="present ({})".format(src))
    else:
        add("secret.WOS_API_KEY", "secret", "missing", who="user",
            detail="未在 env/.env/registry 找到",
            fix="到 Clarivate Developer Portal 申请 WoS Starter key，再设为环境变量、写 <deps_root>/secrets/.env，或填 <skill>/.env",
            doc=SETUP_DOC + "#wos-api-key")
    for name, note in (
        ("CROSSREF_MAILTO", "Crossref polite pool（可选，提速）"),
        ("OPENALEX_EMAIL", "OpenAlex polite pool（可选）"),
        ("S2_API_KEY", "Semantic Scholar 提额（可选）"),
    ):
        v2, s2 = resolve(name)
        if v2:
            add("secret." + name, "secret", "ok", detail="present ({})".format(s2))
        else:
            add("secret." + name, "secret", "warn", who=None,
                detail="未设 - " + note, doc=SETUP_DOC + "#optional")


def check_packages():
    if have("requests"):
        add("pkg.requests", "python", "ok", detail="importable")
    else:
        add("pkg.requests", "python", "missing", who="agent",
            detail="当前解释器 import 失败",
            fix="pip install requests（或 uv pip install requests）",
            doc=SETUP_DOC + "#packages")
    for mod, label in (("numpy", "numpy"), ("sentence_transformers", "sentence-transformers")):
        if have(mod):
            add("pkg." + mod, "python", "ok", detail="importable")
        else:
            add("pkg." + mod, "python", "warn", who="agent",
                detail="relevance.py 相关性打分需要 {}（缺则只能 --no-sem 降级为 BM25）".format(label),
                fix="pip install numpy sentence-transformers（需 Python 3.11/3.12）",
                doc=SETUP_DOC + "#packages")


def check_model():
    """SPECTER2 provisioned? Reuse model_tool; recommended, not blocking."""
    sp, _ = resolve("WOS_SPECTER_PATH")
    if sp and not os.environ.get("WOS_SPECTER_PATH"):
        os.environ["WOS_SPECTER_PATH"] = sp
    try:
        import model_tool
        path, source = model_tool._resolved_model()
    except Exception as exc:
        add("model.specter2", "model", "warn", who="agent",
            detail="无法判定 SPECTER2 是否已置备：{}".format(type(exc).__name__),
            fix="model_tool.py where / provision", doc=SETUP_DOC + "#specter2")
        return False
    if path:
        add("model.specter2", "model", "ok", detail="provisioned [{}]".format(source))
        return True
    add("model.specter2", "model", "warn", who="agent",
        detail="SPECTER2 未置备（首次相关性打分会临时下载 ~441MB）",
        fix="用 huggingface_hub 跑一次 model_tool.py provision（每机一次，幂等）",
        doc=SETUP_DOC + "#specter2")
    return False


# --------------------------------------------------------------------------- #
# Capability + runtime derivation
# --------------------------------------------------------------------------- #
def _resolve_runtime():
    """The interpreter to run wos_pool.py / wos_search.py / relevance.py with.

    preflight validates the interpreter it runs under, so callers use exactly it
    (no ad-hoc Python enumeration). uv is offered only as an equivalent launcher.
    """
    return {
        "strategy": "python",
        "executable": sys.executable,
        "resolved_command_prefix": [sys.executable],
    }


def build_report():
    interp_ok = check_interpreter()
    check_secret()
    check_packages()
    model_ok = check_model()

    key_present = resolve("WOS_API_KEY")[0] is not None
    requests_ok = have("requests")
    numpy_ok = have("numpy")
    st_ok = have("sentence_transformers")

    caps = {
        "wos_search": bool(key_present and requests_ok),
        "bm25_scoring": bool(interp_ok and numpy_ok),
        "specter2_scoring": bool(interp_ok and numpy_ok and st_ok and model_ok),
    }
    caps["full_quality_loop"] = caps["wos_search"] and caps["specter2_scoring"]

    if not caps["wos_search"]:
        status = "unavailable"
    elif not caps["specter2_scoring"]:
        status = "degraded"
    else:
        status = "available"

    blocking = [c["id"] for c in CHECKS if c["status"] == "missing"]
    warnings = [c["id"] for c in CHECKS if c["status"] == "warn"]
    needs_user = [c["id"] for c in CHECKS if c["who"] == "user" and c["status"] != "ok"]
    agent_can_offer = [c["id"] for c in CHECKS if c["who"] == "agent" and c["status"] != "ok"]

    rt = _resolve_runtime()
    rt["semantic_ready"] = caps["specter2_scoring"]

    try:
        _mtimes = [Path(p).stat().st_mtime for p in _DOTENV_PATHS
                   if Path(p).exists()]
        cfg_mtime = max(_mtimes) if _mtimes else None
    except OSError:
        cfg_mtime = None

    return {
        "schema_version": SCHEMA_VERSION,
        "skill": SKILL,
        "checked_at": now_iso(),
        "check_completed": True,
        "status": status,
        "available": status in ("available", "degraded"),
        "degraded": status == "degraded",
        "blocking": blocking,
        "warnings": warnings,
        "needs_user": needs_user,
        "agent_can_offer": agent_can_offer,
        "capabilities": caps,
        "runtime": rt,
        "secrets": {
            "WOS_API_KEY": present("WOS_API_KEY"),
            "S2_API_KEY": present("S2_API_KEY"),
        },
        "dependencies": {
            "requests": {"available": requests_ok, "source": "interpreter" if requests_ok else None},
            "numpy": {"available": numpy_ok, "source": "interpreter" if numpy_ok else None},
            "sentence_transformers": {"available": st_ok, "source": "interpreter" if st_ok else None},
        },
        "checks": CHECKS,
        "recommended_actions": [c["fix"] for c in CHECKS if c["status"] != "ok" and c["fix"]],
        "fingerprint": {
            "skill_commit": _git_head(),
            "runtime": "{} {}".format(sys.version.split()[0], sys.executable),
            "config_mtime": cfg_mtime,
        },
    }


# --------------------------------------------------------------------------- #
# Human report
# --------------------------------------------------------------------------- #
_MARK = {"ok": "[ OK ]", "warn": "[warn]", "missing": "[MISS]"}
_GROUP_TITLE = {
    "interpreter": "解释器", "secret": "密钥 / 环境变量",
    "python": "Python 依赖（在当前解释器）", "model": "模型（SPECTER2 语义通道）",
}


def print_human(report):
    v = sys.version_info
    print("== {} preflight ==".format(SKILL))
    print("解释器: {}  ({})".format(
        "{}.{}.{}".format(v.major, v.minor, v.micro), sys.executable))
    for group in ("interpreter", "secret", "python", "model"):
        rows = [c for c in CHECKS if c["group"] == group]
        if not rows:
            continue
        print("\n[{}]".format(_GROUP_TITLE[group]))
        for c in rows:
            line = "  {} {}".format(_MARK[c["status"]], c["id"])
            if c["detail"]:
                line += " - " + c["detail"]
            print(line)
            if c["status"] != "ok" and c["fix"]:
                print("        -> {}".format(c["fix"]))
    print("\n-- 小结 --")
    print("status: {}  (available={}, degraded={})".format(
        report["status"], report["available"], report["degraded"]))
    caps = report["capabilities"]
    print("capabilities: " + ", ".join("{}={}".format(k, v) for k, v in caps.items()))
    if report["needs_user"]:
        print("需你协助（who=user）: " + ", ".join(report["needs_user"]))
    if report["agent_can_offer"]:
        print("agent 可代做（先征得你同意再执行）: " + ", ".join(report["agent_can_offer"]))
    print("配置步骤见 {}/{}".format(SKILL, SETUP_DOC))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _strict_exit(report, capability):
    if report["status"] == "error":
        return 2
    if capability:
        return 0 if report.get("capabilities", {}).get(capability) else 1
    return 0 if report["available"] else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="wos-research read-only capability preflight")
    ap.add_argument("--json-only", action="store_true", help="emit only one strict-JSON line")
    ap.add_argument("--strict", action="store_true",
                    help="map availability to exit code (0 available, 1 unavailable, 2 error)")
    ap.add_argument("--capability", help="under --strict, gate this sub-capability instead of overall availability")
    ap.add_argument("--refresh", action="store_true",
                    help="force recompute (this script always recomputes; accepted for a uniform caller vocabulary)")
    args = ap.parse_args(argv)

    try:
        report = build_report()
    except Exception as exc:  # preflight itself failed -> status=error, still emit
        report = {
            "schema_version": SCHEMA_VERSION, "skill": SKILL, "checked_at": now_iso(),
            "check_completed": False, "status": "error", "available": False, "degraded": False,
            "blocking": [], "warnings": [], "needs_user": [], "agent_can_offer": [],
            "capabilities": {}, "runtime": {}, "secrets": {}, "dependencies": {},
            "checks": [], "recommended_actions": [],
            "error": "{}: {}".format(type(exc).__name__, exc),
            "fingerprint": {},
        }

    if not args.json_only:
        if report.get("check_completed"):
            print_human(report)
        else:
            print("== {} preflight ERROR ==\n{}".format(SKILL, report.get("error", "")))
    print(json.dumps(report, ensure_ascii=False))

    return _strict_exit(report, args.capability) if args.strict else 0


if __name__ == "__main__":
    sys.exit(main())
