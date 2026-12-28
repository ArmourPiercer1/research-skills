#!/usr/bin/env python3
"""preflight.py - the single, read-only capability preflight for mineru-ocr.

THE ONLY legitimate environment / dependency / secret detection entry for this
skill. Callers (the agent, sibling skills like evidence-extraction, orchestrators)
must NOT read .env, print env vars, enumerate Python, or import-test packages
themselves - run this and consume its JSON. See the "Mandatory preflight contract"
section in SKILL.md.

Deterministic, read-only, side-effect-free: never writes, installs, downloads, or
calls any OCR service. Secrets are reported as {present, source} ONLY - never a
plaintext, prefixed, suffixed, or masked value.

Since the skill gained local backends there is no single mandatory secret any
more. Capabilities are layered:

    capabilities.ocr         any usable path (cloud OR local) - the umbrella
    capabilities.ocr_cloud   MinerU cloud API reachable (key + requests)
    capabilities.ocr_local   at least one local OCR CLI found

`status=available` therefore means "something can OCR", not "the cloud key is
set". Callers that specifically need the cloud should gate on `ocr_cloud`:

    python preflight.py --json-only --strict --capability ocr_cloud

Env resolution: process env -> <deps_root>/secrets/.env -> <skill>/.env -> Windows
registry (HKCU/HKLM). Output schema: <skill>/schemas/preflight.schema.json.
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

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import _catalog as cat_lib  # noqa: E402

SKILL = "mineru-ocr"
SCHEMA_VERSION = 1
_SKILL_DIR = _HERE.parent
DOTENV = _SKILL_DIR / ".env"
SETUP_DOC = "SETUP.md"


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
    """<deps_root>/secrets/.env - machine-wide secrets, outside the skill."""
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


CHECKS = []


def add(cid, group, status, who=None, detail="", fix="", doc="", blocks=False):
    CHECKS.append({"id": cid, "group": group, "status": status, "who": who,
                   "detail": detail, "fix": fix, "doc": doc, "blocks": blocks})


def check_interpreter():
    v = sys.version_info
    meets = (v.major, v.minor) >= (3, 8)
    add("py.version", "interpreter", "ok" if meets else "warn",
        who=None if meets else "user",
        detail="{}.{}.{} at {}".format(v.major, v.minor, v.micro, sys.executable),
        fix="" if meets else "ocr.py 需要 Python >= 3.8（uv-with 自带解释器，通常无需在意）",
        doc=SETUP_DOC + "#python")


def check_packages(requests_ok, requests_source):
    if requests_ok:
        add("pkg.requests", "python", "ok",
            detail="satisfiable via {}".format(requests_source))
    else:
        add("pkg.requests", "python", "missing", who="agent",
            detail="无 uv 且当前解释器 import requests 失败（仅云端后端需要）",
            fix="装 uv（推荐）或 pip install requests；纯本地后端不需要 requests",
            doc=SETUP_DOC + "#packages")


def check_cloud(*, local_ok):
    val, src = resolve("MINERU_API_KEY")
    if val:
        add("secret.MINERU_API_KEY", "secret", "ok",
            detail="present ({})".format(src))
    else:
        add("secret.MINERU_API_KEY", "secret", "missing",
            who=None if local_ok else "user",
            detail="未在 env/.env/registry 找到",
            fix=("云端路线需要 MinerU API Token（mineru.net 申请）：设为环境变量、写 "
                 "<deps_root>/secrets/.env，或填 <skill>/.env。不用云端就别配，本地方案免 key。"),
            doc=SETUP_DOC + "#mineru-token")


LOCAL_FAMILIES = (
    ("mineru", ("mineru-kit",),
     "pip install 'mineru>=4.0,<5'（需 Python >=3.11,<3.15，建议单独 venv）"),
    ("paddle", ("paddleocr",),
     "pip install 'paddlepaddle-gpu>=3.2' 'paddleocr[doc-parser]>=3.4'"),
    ("marker", ("marker_single",),
     "pip install marker-pdf（注意 GPL + 权重商用限制）"),
)


def check_local(binaries):
    for family, names, fix in LOCAL_FAMILIES:
        hits = {n: binaries[n] for n in names if n in binaries}
        if hits:
            add("local." + family, "local", "ok",
                detail=", ".join("{}={}".format(k, v) for k, v in hits.items()))
        else:
            add("local." + family, "local", "missing", who=None,
                detail="未在 PATH 或依赖根 venvs/ 里找到 {}".format(" / ".join(names)),
                fix=fix, doc="references/local-models.md")


def _resolve_runtime():
    """Resolve the command prefix for ocr.py itself.

    Prefer THIS interpreter when it already has requests (e.g. the per-skill venv
    from `rs deps install`); otherwise fall back to uv, which supplies requests
    via `--with`. Local backends need neither, but keeping one prefix keeps the
    caller's contract uniform.
    """
    if have("requests"):
        return ({"strategy": "python", "executable": sys.executable,
                 "resolved_command_prefix": [sys.executable]}, True, "interpreter")
    if shutil.which("uv"):
        return ({"strategy": "uv-with", "executable": "uv",
                 "resolved_command_prefix": ["uv", "run", "--no-project",
                                             "--with", "requests", "python"]},
                True, "uv-with")
    return ({"strategy": "none", "executable": "",
             "resolved_command_prefix": []}, False, None)


def build_report():
    catalog = cat_lib.load()
    binaries = cat_lib.discover_binaries()
    runtime, requests_ok, requests_source = _resolve_runtime()

    local_ok = any(cat_lib.runtime_ready(p, binaries)
                   for p in catalog["providers"] if p.get("kind") == "local")
    key_present = resolve("MINERU_API_KEY")[0] is not None
    cloud_ok = bool(key_present and requests_ok)

    check_interpreter()
    check_cloud(local_ok=local_ok)
    check_local(binaries)
    check_packages(requests_ok, requests_source)

    caps = {
        "ocr": bool(cloud_ok or local_ok),
        "ocr_cloud": cloud_ok,
        "ocr_local": bool(local_ok),
    }
    if caps["ocr"]:
        status = "available"
    else:
        status = "unavailable"
        add("capability.any", "capability", "missing", who="user",
            detail="云端没 key、本地又没装任何 OCR 运行时",
            fix="二选一：配 MINERU_API_KEY（云端，零安装），或按 references/local-models.md "
                "装一个本地模型。先跑 `python scripts/recommend.py` 看本机适合哪个。",
            doc="SETUP.md", blocks=True)

    blocking = [c["id"] for c in CHECKS if c["blocks"] and c["status"] == "missing"]
    warnings = [c["id"] for c in CHECKS if c["status"] == "warn"]
    needs_user = [c["id"] for c in CHECKS if c["who"] == "user" and c["status"] != "ok"]
    agent_can_offer = [c["id"] for c in CHECKS if c["who"] == "agent" and c["status"] != "ok"]

    try:
        _mtimes = [Path(p).stat().st_mtime for p in _DOTENV_PATHS
                   if Path(p).exists()]
        cfg_mtime = max(_mtimes) if _mtimes else None
    except OSError:
        cfg_mtime = None

    secrets = {}
    for p in catalog["providers"]:
        for name in p.get("secrets") or []:
            if name not in secrets:
                secrets[name] = present(name)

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
        "runtime": dict(runtime, local_backends=binaries,
                        catalog_as_of=catalog.get("as_of")),
        "secrets": secrets,
        "dependencies": {
            "requests": {"available": requests_ok, "source": requests_source},
        },
        "checks": CHECKS,
        "recommended_actions": [c["fix"] for c in CHECKS
                                if c["status"] == "missing" and c["fix"]][:4],
        "fingerprint": {
            "skill_commit": _git_head(),
            "runtime": "{} {}".format(sys.version.split()[0], sys.executable),
            "config_mtime": cfg_mtime,
        },
    }


_MARK = {"ok": "[ OK ]", "warn": "[warn]", "missing": "[MISS]"}
_GROUP_TITLE = {
    "interpreter": "解释器",
    "secret": "云端密钥 / 环境变量",
    "local": "本地 OCR 运行时",
    "python": "Python 依赖（云端后端）",
    "capability": "能力总览",
}


def print_human(report):
    v = sys.version_info
    print("== {} preflight ==".format(SKILL))
    print("解释器: {}.{}.{}  ({})".format(v.major, v.minor, v.micro, sys.executable))
    for group in ("interpreter", "secret", "local", "python", "capability"):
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
    print("status: {}  (available={})".format(report["status"], report["available"]))
    print("capabilities: " + ", ".join(
        "{}={}".format(k, v) for k, v in report["capabilities"].items()))
    print("runtime: {}".format(" ".join(report["runtime"].get("resolved_command_prefix", [])) or "<none>"))
    local = report["runtime"].get("local_backends") or {}
    print("local_backends: " + (", ".join(sorted(local)) or "<none>"))
    if report["needs_user"]:
        print("需你协助（who=user）: " + ", ".join(report["needs_user"]))
    if report["agent_can_offer"]:
        print("agent 可代做（先征得你同意再执行）: " + ", ".join(report["agent_can_offer"]))
    print("配置步骤见 {}/{}".format(SKILL, SETUP_DOC))


def _strict_exit(report, capability):
    if report["status"] == "error":
        return 2
    if capability:
        return 0 if report.get("capabilities", {}).get(capability) else 1
    return 0 if report["available"] else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="mineru-ocr read-only capability preflight")
    ap.add_argument("--json-only", action="store_true", help="emit only one strict-JSON line")
    ap.add_argument("--strict", action="store_true",
                    help="map availability to exit code (0 available, 1 unavailable, 2 error)")
    ap.add_argument("--capability", default=None,
                    choices=["ocr", "ocr_cloud", "ocr_local"],
                    help="under --strict, gate this sub-capability instead of overall availability")
    ap.add_argument("--refresh", action="store_true",
                    help="force recompute (this script always recomputes; accepted for a uniform caller vocabulary)")
    args = ap.parse_args(argv)

    try:
        report = build_report()
    except Exception as exc:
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
