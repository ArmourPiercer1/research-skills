#!/usr/bin/env python3
"""check_env.py - deterministic, read-only environment self-check for mineru-ocr.

Run it with the SAME Python interpreter you intend to use for ocr.py. No uv
required - `uv run` is only an optional shortcut:

    python check_env.py                # or: py -3.12 check_env.py, or any interpreter

It validates THAT interpreter plus your MinerU token and the `requests` package,
prints a human checklist, then a final strict-JSON line for the agent. READ-ONLY:
it never writes, installs, downloads, or calls the MinerU API. The token is only
ever reported as present/absent + masked - never printed.

Env resolution: process env -> <skill>/.env -> Windows registry (HKCU/HKLM),
the same order ocr.py's load_token uses.

Exit code: 0 = no blocking gaps, 1 = at least one blocking gap.
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

SKILL = "mineru-ocr"
_SKILL_DIR = Path(__file__).resolve().parent   # check_env.py sits at the skill root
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


_DOTENV = _load_dotenv(DOTENV)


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


def mask(v):
    if not v:
        return "<empty>"
    return "***" if len(v) <= 8 else v[:4] + "…" + v[-4:]


def have(mod):
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


CHECKS = []


def add(cid, group, status, who=None, detail="", fix="", doc=""):
    CHECKS.append({"id": cid, "group": group, "status": status, "who": who,
                   "detail": detail, "fix": fix, "doc": doc})


def check_interpreter():
    v = sys.version_info
    ver = "{}.{}.{}".format(v.major, v.minor, v.micro)
    meets = (v.major, v.minor) >= (3, 8)
    add("py.version", "interpreter", "ok" if meets else "warn",
        who=None if meets else "user",
        detail="{} at {}".format(ver, sys.executable),
        fix="" if meets else "ocr.py 建议 Python >= 3.8", doc=SETUP_DOC + "#python")


def check_secret():
    val, src = resolve("MINERU_API_KEY")
    if val:
        add("secret.MINERU_API_KEY", "secret", "ok",
            detail="present ({}), {}".format(src, mask(val)))
    else:
        add("secret.MINERU_API_KEY", "secret", "missing", who="user",
            detail="未在 env/.env/registry 找到",
            fix="到 mineru.net 申请 API Token，设为环境变量或填 <skill>/.env（模板见 .env.example）",
            doc=SETUP_DOC + "#mineru-token")


def check_packages():
    if have("requests"):
        add("pkg.requests", "python", "ok", detail="importable")
    else:
        add("pkg.requests", "python", "missing", who="agent",
            detail="当前解释器 import 失败（ocr.py 无法运行）",
            fix="pip install requests（或 uv pip install requests）",
            doc=SETUP_DOC + "#packages")


_MARK = {"ok": "[ OK ]", "warn": "[warn]", "missing": "[MISS]"}
_GROUP_TITLE = {
    "interpreter": "解释器", "secret": "密钥 / 环境变量",
    "python": "Python 依赖（在当前解释器）",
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
    for group in ("interpreter", "secret", "python"):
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
            "meets": (v.major, v.minor) >= (3, 8),
            "requirement": ">=3.8",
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
    return emit()


if __name__ == "__main__":
    sys.exit(main())
