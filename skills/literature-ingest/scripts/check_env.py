#!/usr/bin/env python3
"""check_env.py - deterministic, read-only environment self-check for literature-ingest.

Run it with the SAME Python interpreter you intend to use for import_pdf.py.
No uv required - `uv run` is only an optional shortcut:

    python check_env.py                # or: py -3.12 check_env.py, or any interpreter

It validates THAT interpreter plus your Zotero/Obsidian env, packages, and
whether the Zotero desktop + Obsidian Local REST API are actually listening.
READ-ONLY: it never writes, installs, or calls any *external* API. The only
network it does is a local TCP connect to 127.0.0.1 (to see if the desktop apps
are up) - it sends no request body and no credentials. API keys are only ever
reported as present/absent + masked, never printed.

Env resolution: process env -> <deps_root>/secrets/.env -> <skill>/.env -> Windows registry (HKCU/HKLM),
the same order import_pdf.py uses.

Exit code: 0 = no blocking gaps, 1 = at least one blocking gap.
"""

import importlib.util
import json
import os
import socket
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

SKILL = "literature-ingest"
_HERE = Path(__file__).resolve().parent
_SKILL_DIR = _HERE.parent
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


def mask(v):
    if not v:
        return "<empty>"
    return "***" if len(v) <= 8 else v[:4] + "…" + v[-4:]


def have(mod):
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def port_open(host, port, timeout=0.3):
    """True if something is listening on host:port. Local-only, no payload sent."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #
CHECKS = []


def add(cid, group, status, who=None, detail="", fix="", doc=""):
    CHECKS.append({"id": cid, "group": group, "status": status, "who": who,
                   "detail": detail, "fix": fix, "doc": doc})


def check_interpreter():
    v = sys.version_info
    ver = "{}.{}.{}".format(v.major, v.minor, v.micro)
    meets = (v.major, v.minor) >= (3, 9)
    add("py.version", "interpreter", "ok" if meets else "warn",
        who=None if meets else "user",
        detail="{} at {}".format(ver, sys.executable),
        fix="" if meets else "import_pdf.py 建议 Python >= 3.9（示例用 3.12）",
        doc=SETUP_DOC + "#python")


def check_secret():
    required = (
        ("ZOTERO_API_KEY", "Zotero Web API key（写入用）", "#zotero-key"),
        ("ZOTERO_LIBRARY_ID", "Zotero 数字 library id", "#zotero-key"),
        ("OBSIDIAN_VAULT", "Obsidian vault 根目录（算笔记路径）", "#obsidian-vault"),
    )
    for name, note, anchor in required:
        val, src = resolve(name)
        if val:
            shown = mask(val) if name == "ZOTERO_API_KEY" else val
            add("secret." + name, "secret", "ok",
                detail="present ({}), {}".format(src, shown))
        else:
            add("secret." + name, "secret", "missing", who="user",
                detail="未找到 - " + note,
                fix="设为环境变量、写 <deps_root>/secrets/.env，或填 <skill>/.env（模板见 .env.example）",
                doc=SETUP_DOC + anchor)
    # library type defaults to "user" when unset -> warn, not blocking.
    val, src = resolve("ZOTERO_LIBRARY_TYPE")
    if val:
        add("secret.ZOTERO_LIBRARY_TYPE", "secret", "ok",
            detail="present ({}): {}".format(src, val))
    else:
        add("secret.ZOTERO_LIBRARY_TYPE", "secret", "warn", who="user",
            detail="未设，脚本按默认 'user' 处理（group 库才需显式设 'group'）",
            doc=SETUP_DOC + "#zotero-key")


def check_packages():
    # pyzotero: the actual Zotero writer -> blocking.
    if have("pyzotero"):
        add("pkg.pyzotero", "python", "ok", detail="importable")
    else:
        add("pkg.pyzotero", "python", "missing", who="agent",
            detail="当前解释器 import 失败（import_pdf.py 无法写 Zotero）",
            fix="pip install pyzotero（或 uv pip install pyzotero）",
            doc=SETUP_DOC + "#packages")
    # pymupdf (fitz): best-effort embedded-title fallback only -> recommended.
    if have("fitz") or have("pymupdf"):
        add("pkg.pymupdf", "python", "ok", detail="importable")
    else:
        add("pkg.pymupdf", "python", "warn", who="agent",
            detail="缺则无法从 PDF 元数据兜底取标题（--title 已给时不影响）",
            fix="pip install pymupdf", doc=SETUP_DOC + "#packages")
    # python-dotenv: import_pdf has a no-op fallback if absent -> recommended.
    if have("dotenv"):
        add("pkg.python-dotenv", "python", "ok", detail="importable")
    else:
        add("pkg.python-dotenv", "python", "warn", who="agent",
            detail="缺则不读 .env（仍可用进程环境/注册表；import_pdf 内置降级）",
            fix="pip install python-dotenv", doc=SETUP_DOC + "#packages")


def check_services():
    # Zotero desktop Local API (mcp__zotero__* uses it; needed for dedup + citekey).
    if port_open("127.0.0.1", 23119):
        add("svc.zotero", "service", "ok", detail="127.0.0.1:23119 在监听")
    else:
        add("svc.zotero", "service", "missing", who="user",
            detail="127.0.0.1:23119 未监听 - Zotero 桌面端没开（会报 WinError 10061）",
            fix="打开 Zotero 桌面端（并装 Better BibTeX 插件）",
            doc=SETUP_DOC + "#zotero-desktop")
    # Obsidian Local REST API plugin (mcp__obsidian__* uses it): https 27124 / http 27123.
    https_up, http_up = port_open("127.0.0.1", 27124), port_open("127.0.0.1", 27123)
    if https_up or http_up:
        which = "27124(https)" if https_up else "27123(http)"
        add("svc.obsidian", "service", "ok", detail=which + " 在监听")
    else:
        add("svc.obsidian", "service", "missing", who="user",
            detail="27124/27123 都未监听 - Obsidian 未开或未启用 Local REST API 插件",
            fix="打开 Obsidian（该 vault）并安装/启用 Local REST API 社区插件",
            doc=SETUP_DOC + "#obsidian-rest")


def check_filesystem():
    vault, _ = resolve("OBSIDIAN_VAULT")
    if not vault:
        return  # already flagged as a missing secret above
    root = Path(vault)
    if not root.is_dir():
        add("fs.vault", "filesystem", "missing", who="user",
            detail="OBSIDIAN_VAULT 指向的目录不存在: {}".format(vault),
            fix="确认路径拼写 / vault 是否已在这台机器上",
            doc=SETUP_DOC + "#obsidian-vault")
        return
    add("fs.vault", "filesystem", "ok", detail=str(root))
    for sub in ("10-Literature", "20-OCR"):
        if (root / sub).is_dir():
            add("fs." + sub, "filesystem", "ok", detail="存在")
        else:
            add("fs." + sub, "filesystem", "warn", who="agent",
                detail="vault 缺子目录 {}/".format(sub),
                fix="在 vault 下新建 {}/ 目录".format(sub),
                doc=SETUP_DOC + "#vault-folders")


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
_MARK = {"ok": "[ OK ]", "warn": "[warn]", "missing": "[MISS]"}
_GROUP_TITLE = {
    "interpreter": "解释器", "secret": "密钥 / 环境变量",
    "python": "Python 依赖（在当前解释器）",
    "service": "本地服务（端口探测）", "filesystem": "Vault 目录",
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
    for group in ("interpreter", "secret", "python", "service", "filesystem"):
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
            "meets": (v.major, v.minor) >= (3, 9),
            "requirement": ">=3.9 (example uses 3.12)",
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
    check_services()
    check_filesystem()
    return emit()


if __name__ == "__main__":
    sys.exit(main())
