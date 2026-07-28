#!/usr/bin/env python
"""Per-provider fetch smoke test — uses uv run to inherit a correct env."""
import json
import os
import subprocess
import sys

PF_DIR = r"d:/AI_Coworking/skill-build/research-set/paper-fetch-skill"
ENV = {
    "PATH": r"C:/Users/user/.local/bin;C:/Users/user/gs/bin;C:/Windows/System32;C:/Windows",
    "PYTHONUTF8": "1",
    "PYTHONIOENCODING": "utf-8",
    # Windows runtime essentials (asyncio IOCP / sockets fail without SystemRoot).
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
    "UV_PROJECT_DIR": PF_DIR,
}
try:
    sc = json.load(open(r"C:/Users/user/.scansci-pdf/config.json", encoding="utf-8"))
    if sc.get("network_proxy"):
        ENV["HTTP_PROXY"] = sc["network_proxy"]
        ENV["HTTPS_PROXY"] = sc["network_proxy"]
except Exception:
    pass

TESTS = {
    "arxiv":      "10.48550/arXiv.2401.00001",
    "crossref":   "10.1038/nature12373",
    "elsevier":   "10.1016/j.actamat.2013.11.046",
    "springer":   "10.1007/s10853-013-7605-x",
    "science":    "10.1126/science.aad5221",
    "wiley":      "10.1002/adma.201904057",
    "ieee":       "10.1109/TMTT.2013.2278549",
    "acs":        "10.1021/acs.nanolett.5b01414",
    "aip":        "10.1063/1.4922331",
    "iop":        "10.1088/0957-0233/26/9/094002",
    "plos":       "10.1371/journal.pone.0123456",
    "frontiers":  "10.3389/fmars.2020.00450",
    "copernicus": "10.5194/amt-13-1-2020",
    "mdpi":       "10.3390/nano10010001",
    "royalsoc":   "10.1098/rsos.150487",
    "pnas":       "10.1073/pnas.1501234112",
    "ams":        "10.1175/jamc-d-24-0048.1",
    "annualrev":  "10.1146/annurev-matsci-070115-031730",
    "oxford":     "10.1093/mnras/staa180",
}


def fetch(doi):
    # Use the venv python directly. CRITICAL: env must NOT contain VIRTUAL_ENV /
    # PYTHONHOME / PYTHONPATH at all (even empty-string values pollute sys.path
    # and break `python -m paper_fetch.cli`); delete them rather than blanking.
    cmd = [r"d:/AI_Coworking/skill-build/research-set/paper-fetch-skill/.venv/Scripts/python.exe",
           "-m", "paper_fetch.cli", "fetch", "--query", doi, "--format", "json",
           "--artifact-mode", "none", "--no-download", "--max-tokens", "800"]
    env = {k: v for k, v in ENV.items()
           if k not in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH")}
    try:
        r = subprocess.run(cmd, env=env, capture_output=True, timeout=180,
                           text=True, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT"
    except Exception as e:
        return None, f"EXC:{type(e).__name__}"
    if r.returncode != 0:
        return None, f"EXIT{r.returncode}:{r.stderr.strip()[:240]}"
    try:
        return json.loads(r.stdout), None
    except Exception as e:
        return None, f"JSON:{type(e).__name__}:{r.stdout[:240]}"


def summarize(d, doi):
    src = d.get("source", "")
    md = d.get("metadata") or {}
    title = (md.get("title") or "")[:60]
    secs = d.get("sections")
    chars = 0
    if isinstance(secs, list):
        chars = sum(len(s.get("text", "")) for s in secs if isinstance(s, dict))
    elif isinstance(secs, dict):
        chars = sum(len(s.get("text", "")) for s in secs.values() if isinstance(s, dict))
    q = d.get("quality") or {}
    return src, q.get("has_fulltext"), q.get("content_kind"), chars, title


def main():
    results = []
    for provider, doi in TESTS.items():
        sys.stdout.write(f"[..] {provider:<12} {doi:<36} ... ")
        sys.stdout.flush()
        d, err = fetch(doi)
        if err:
            print(f"ERR {err}")
            results.append((provider, doi, err, "", "", "", 0))
        else:
            src, hf, kind, chars, title = summarize(d, doi)
            print(f"src={src:<16} kind={kind:<18} chars={chars:<6} | {title}")
            results.append((provider, doi, "", src, hf, kind, chars))
    print("\n=== SUMMARY ===")
    ok = 0
    for provider, doi, err, src, hf, kind, chars in results:
        good = (not err) and (chars > 50 or hf)
        if good:
            ok += 1
        tag = "OK " if good else "?? "
        line = f"{tag} {provider:<12} src={src:<16} kind={kind:<18} chars={chars:<6}"
        if err:
            line += f"  {err[:80]}"
        print(line)
    print(f"\n{ok}/{len(results)} providers returned content")


if __name__ == "__main__":
    main()
