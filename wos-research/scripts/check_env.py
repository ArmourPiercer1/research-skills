#!/usr/bin/env python3
"""check_env.py - deterministic, read-only environment self-check for wos-research.

Run it with the SAME Python interpreter you intend to use for this skill's
scripts. No uv required - `uv run` is only an optional shortcut:

    python check_env.py                # or: py -3.11 check_env.py, or any interpreter

It validates THAT interpreter plus your key / packages / model, prints a human
checklist, then a final strict-JSON line for the agent to act on. It is
READ-ONLY: it never writes, installs, downloads, or calls any external API.
The API key is only ever reported as present/absent + masked - never printed.

Env resolution mirrors `_common.hydrate_env`: process env -> <skill>/.env ->
Windows registry (HKCU/HKLM). The model check reuses `model_tool._resolved_model`.

Exit code: 0 = no blocking gaps, 1 = at least one blocking gap.
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

try:  # keep non-ASCII output alive on a legacy Windows (gbk) console
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

SKILL = "wos-research"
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


_DOTENV = _load_dotenv(DOTENV)


def resolve(name):
    """Return (value_or_None, source). source in {env, .env, registry, None}."""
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


def mask(v):
    if not v:
        return "<empty>"
    return "***" if len(v) <= 8 else v[:4] + "…" + v[-4:]


def have(mod):
    """True if `mod` is importable in THIS interpreter (without importing it)."""
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


# --------------------------------------------------------------------------- #
# Check accumulator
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
        add("secret.WOS_API_KEY", "secret", "ok",
            detail="present ({}), {}".format(src, mask(val)))
    else:
        add("secret.WOS_API_KEY", "secret", "missing", who="user",
            detail="未在 env/.env/registry 找到",
            fix="到 Clarivate Developer Portal 申请 WoS Starter key，再设为环境变量或填 <skill>/.env",
            doc=SETUP_DOC + "#wos-api-key")
    # Optional politeness / rate-limit knobs - warn only, never blocking.
    for name, note in (
        ("CROSSREF_MAILTO", "Crossref polite pool（可选，提速）"),
        ("OPENALEX_EMAIL", "OpenAlex polite pool（可选）"),
        ("S2_API_KEY", "Semantic Scholar 提额（可选）"),
    ):
        v2, s2 = resolve(name)
        if v2:
            add("secret." + name, "secret", "ok", detail="present ({})".format(s2))
        else:
            # purely optional niceties -> informational warn, not a user to-do
            add("secret." + name, "secret", "warn", who=None,
                detail="未设 - " + note, doc=SETUP_DOC + "#optional")


def check_packages():
    # requests: core WoS/Crossref search path -> blocking if missing.
    if have("requests"):
        add("pkg.requests", "python", "ok", detail="importable")
    else:
        add("pkg.requests", "python", "missing", who="agent",
            detail="当前解释器 import 失败",
            fix="pip install requests（或 uv pip install requests）",
            doc=SETUP_DOC + "#packages")
    # numpy + sentence-transformers: relevance semantic channel -> recommended.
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
    # let model_tool see WOS_SPECTER_PATH even if it lives only in .env/registry
    sp, _ = resolve("WOS_SPECTER_PATH")
    if sp and not os.environ.get("WOS_SPECTER_PATH"):
        os.environ["WOS_SPECTER_PATH"] = sp
    try:
        import model_tool
        path, source = model_tool._resolved_model()
    except Exception as exc:
        add("model.specter2", "model", "warn", who="agent",
            detail="无法判定 SPECTER2 是否已置备：{}".format(type(exc).__name__),
            fix="model_tool.py where / provision",
            doc=SETUP_DOC + "#specter2")
        return
    if path:
        add("model.specter2", "model", "ok",
            detail="provisioned [{}]".format(source))
    else:
        add("model.specter2", "model", "warn", who="agent",
            detail="SPECTER2 未置备（首次相关性打分会临时下载 ~441MB）",
            fix='用 huggingface_hub 跑一次 model_tool.py provision（每机一次，幂等）',
            doc=SETUP_DOC + "#specter2")


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
_MARK = {"ok": "[ OK ]", "warn": "[warn]", "missing": "[MISS]"}
_GROUP_TITLE = {
    "interpreter": "解释器", "secret": "密钥 / 环境变量",
    "python": "Python 依赖（在当前解释器）", "model": "模型（SPECTER2 语义通道）",
}


def emit():
    blocking = [c["id"] for c in CHECKS if c["status"] == "missing"]
    needs_user = [c["id"] for c in CHECKS if c["who"] == "user" and c["status"] != "ok"]
    agent_can_offer = [c["id"] for c in CHECKS if c["who"] == "agent" and c["status"] != "ok"]
    ok = not blocking

    v = sys.version_info
    print("== {} 环境自检 ==".format(SKILL))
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
    print("总体: {}".format("OK（无阻塞项）" if ok else
          "阻塞 {} 项，需先解决".format(len(blocking))))
    if needs_user:
        print("需你协助（who=user）: " + ", ".join(needs_user))
    if agent_can_offer:
        print("agent 可代做（先征得你同意再执行）: " + ", ".join(agent_can_offer))
    print("配置步骤见 {}/{}".format(SKILL, SETUP_DOC))

    report = {
        "skill": SKILL,
        "ok": ok,
        "interpreter": {
            "executable": sys.executable,
            "version": "{}.{}.{}".format(v.major, v.minor, v.micro),
            "meets": (v.major, v.minor) in ((3, 11), (3, 12)),
            "requirement": "3.11 or 3.12 for relevance.py; any for wos_pool/wos_search",
        },
        "checks": CHECKS,
        "blocking": blocking,
        "needs_user": needs_user,
        "agent_can_offer": agent_can_offer,
    }
    print(json.dumps(report, ensure_ascii=False))
    return 0 if ok else 1


def main():
    check_interpreter()
    check_secret()
    check_packages()
    check_model()
    return emit()


if __name__ == "__main__":
    sys.exit(main())
