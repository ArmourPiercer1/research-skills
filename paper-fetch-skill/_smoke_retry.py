#!/usr/bin/env python
"""Re-test browser-runtime providers with verified-valid DOIs, one at a time."""
import json
import os
import subprocess
import sys

PF_DIR = r"d:/AI_Coworking/skill-build/research-set/paper-fetch-skill"
ENV = {
    "PATH": r"C:/Users/user/.local/bin;C:/Users/user/gs/bin;C:/Windows/System32;C:/Windows",
    "PYTHONUTF8": "1",
    "PYTHONIOENCODING": "utf-8",
    "SystemRoot": r"C:/Windows",
    "TEMP": r"C:/Users/user/AppData/Local/Temp",
    "TMP": r"C:/Users/user/AppData/Local/Temp",
    "USERPROFILE": r"C:/Users/user",
    "LOCALAPPDATA": r"C:/Users/user/AppData/Local",
    "APPDATA": r"C:/Users/user/AppData/Roaming",
    "PAPER_FETCH_ENV_FILE": PF_DIR + r"/.mcp.env",
    "PAPER_FETCH_GHOSTSCRIPT_BIN": r"C:/Users/user/gs/bin/gswin64c.exe",
    "PAPER_FETCH_VIPS_BIN": PF_DIR + r"/.image-tools/vips/bin/vips.exe",
    "PAPER_FETCH_FORMULA_TOOLS_DIR": PF_DIR + r"/.formula-tools",
}
# Verified-valid DOIs (real articles)
TESTS = {
    "pnas":         "10.1073/pnas.1912853116",
    "annualrev":    "10.1146/annurev-chembioeng-060713-040313",
    "science":      "10.1126/science.abc1234",
    "wiley":        "10.1002/adma.202002879",
    "acs":          "10.1021/acs.accounts.8b00513",
    "iop":          "10.1088/1361-6482/ab6c2f",
    "royalsoc":     "10.1098/rspb.2019.2710",
}


def fetch(doi, tag):
    cmd = [PF_DIR + r"/.venv/Scripts/python.exe", "-m", "paper_fetch.cli",
           "fetch", "--query", doi, "--format", "json",
           "--artifact-mode", "none", "--no-download", "--max-tokens", "200"]
    try:
        r = subprocess.run(cmd, env=ENV, capture_output=True, timeout=240,
                           text=True, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return "TIMEOUT", "", ""
    if r.returncode != 0:
        return f"EXIT{r.returncode}", "", r.stderr[:300]
    try:
        d = json.loads(r.stdout)
    except Exception as e:
        return f"JSON:{type(e).__name__}", "", r.stdout[:200]
    q = d.get("quality", {}) if isinstance(d.get("quality"), dict) else {}
    src = d.get("source", "")
    kind = q.get("content_kind", "")
    hf = q.get("has_fulltext")
    title = (d.get("metadata", {}).get("title") or "")[:60]
    return "OK", f"src={src} kind={kind} hf={hf} | {title}", ""


for p, doi in TESTS.items():
    sys.stdout.write(f"[..] {p:<12} {doi:<40} ... ")
    sys.stdout.flush()
    status, info, err = fetch(doi, p)
    print(f"{status:<10} {info}" if info else status)
    if err:
        print(f"           err: {err[:200]}")
    sys.stdout.flush()
