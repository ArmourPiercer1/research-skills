#!/usr/bin/env python3
"""lint-preflight-contract.py - enforce the unified preflight contract across the repo.

Runnable, pure-stdlib guard that fails (non-zero exit) when the preflight
convergence is violated, so a future edit cannot silently reintroduce ad-hoc
secret probing. It checks:

  1. every external-API skill has scripts/preflight.py;
  2. every external-API skill's SKILL.md embeds the contract marker
     (<!-- preflight-contract:v1 -->);
  3. every external-API skill's local schemas/preflight.schema.json is JSON-equal
     to the canonical shared/schemas/preflight.schema.json;
  4. no authored skill doc instructs the agent to probe secrets/env directly
     (echo $env:, Get-ChildItem Env:, cat/type/Test-Path .env, os.getenv, ...).

For (4) the embedded contract region (marker -> next heading) is stripped first,
and lines carrying a negation cue (不得/绝不/禁止/never/must not/...) are skipped,
so the contract's OWN forbidden-list is not flagged as a violation. Setup /
manual-recovery / deployment docs and the vendored asreview tree are exempt -
they are human config/recovery guides, not agent instructions.

Usage:
    uv run --no-project python scripts/lint-preflight-contract.py [--verbose]

Exit 0 = clean; 1 = at least one violation; 2 = internal error.
"""

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS_ROOT = REPO / ".claude" / "skills"

EXTERNAL_API_SKILLS = ["wos-research", "mineru-ocr"]
# skills whose authored docs must not instruct the agent to probe secrets/env
SKILLS_TO_SCAN = EXTERNAL_API_SKILLS + [
    "lit-review", "evidence-extraction", "literature-synthesis",
    "review-writer", "review-auditor", "readability-auditor", "literature-ingest",
    "prose-editor",
]

CANONICAL_SCHEMA = SKILLS_ROOT / "shared" / "schemas" / "preflight.schema.json"
CONTRACT_MARKER = "preflight-contract:v1"

# basenames that are human config/recovery guides (allowed to discuss secrets)
EXEMPT_BASENAMES = {"setup.md", "manual-recovery.md", "deployment.md",
                    "preflight-contract.md"}

FORBIDDEN = [
    (re.compile(r"echo\s+\$env:", re.I), "echo $env:<KEY>"),
    (re.compile(r"get-childitem\s+env:", re.I), "Get-ChildItem Env:"),
    (re.compile(r"\bgci\s+env:", re.I), "gci env:"),
    (re.compile(r"\bcat\s+\.env\b", re.I), "cat .env"),
    (re.compile(r"\btype\s+\.env\b", re.I), "type .env"),
    (re.compile(r"test-path\s+\.env\b", re.I), "Test-Path .env"),
    (re.compile(r"os\.getenv\(", re.I), "os.getenv("),
    (re.compile(r"os\.environ\b", re.I), "os.environ"),
]

_NEG_ZH = ("不", "绝", "禁", "勿", "别", "无需", "严禁")
_NEG_EN = ("never", "must not", "do not", "don't", "deprecated", "forbidden",
           "禁探", "not an alternative")


def _has_negation(line):
    low = line.lower()
    return any(c in line for c in _NEG_ZH) or any(w in low for w in _NEG_EN)


def _strip_contract_region(lines):
    """Drop the embedded contract (marker -> next h1/h2) so its own forbidden-list
    (which literally quotes echo $env:, os.getenv, Test-Path .env as prohibitions)
    is not scanned."""
    out, i, n = [], 0, len(lines)
    while i < n:
        if CONTRACT_MARKER in lines[i]:
            j = i + 1
            while j < n and not lines[j].lstrip().startswith("#"):
                j += 1                      # j = the contract heading
            k = j + 1
            while k < n and not (lines[k].lstrip().startswith("## ")
                                 or lines[k].lstrip().startswith("# ")):
                k += 1                      # k = next h1/h2 after the contract
            i = k
            continue
        out.append(lines[i])
        i += 1
    return out


def _doc_files(skill_dir):
    files = []
    skill_md = skill_dir / "SKILL.md"
    if skill_md.exists():
        files.append(skill_md)
    for sub in ("references", "templates"):
        base = skill_dir / sub
        if not base.exists():
            continue
        for p in base.rglob("*.md"):
            parts = {x.lower() for x in p.parts}
            if "asreview" in parts:
                continue
            if p.name.lower() in EXEMPT_BASENAMES:
                continue
            files.append(p)
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description="lint the unified preflight contract")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    failures = []
    warnings = []

    # 0. canonical schema exists
    if not CANONICAL_SCHEMA.exists():
        print("FAIL: missing canonical schema {}".format(
            CANONICAL_SCHEMA.relative_to(REPO)))
        return 1
    canonical = json.loads(CANONICAL_SCHEMA.read_text(encoding="utf-8"))

    # 1-3. per external-API skill: preflight.py, marker, schema parity
    for skill in EXTERNAL_API_SKILLS:
        sd = SKILLS_ROOT / skill
        pf = sd / "scripts" / "preflight.py"
        if not pf.exists():
            failures.append("{}: missing scripts/preflight.py".format(skill))
        skill_md = sd / "SKILL.md"
        if not skill_md.exists():
            failures.append("{}: missing SKILL.md".format(skill))
        elif CONTRACT_MARKER not in skill_md.read_text(encoding="utf-8"):
            failures.append("{}: SKILL.md missing contract marker <!-- {} -->".format(
                skill, CONTRACT_MARKER))
        local_schema = sd / "schemas" / "preflight.schema.json"
        if not local_schema.exists():
            failures.append("{}: missing schemas/preflight.schema.json".format(skill))
        else:
            try:
                if json.loads(local_schema.read_text(encoding="utf-8")) != canonical:
                    failures.append(
                        "{}: schemas/preflight.schema.json differs from canonical "
                        "shared/schemas/preflight.schema.json".format(skill))
            except json.JSONDecodeError as exc:
                failures.append("{}: local schema not valid JSON: {}".format(skill, exc))

    # 4. no probing instructions in authored docs
    scanned = 0
    for skill in SKILLS_TO_SCAN:
        for doc in _doc_files(SKILLS_ROOT / skill):
            scanned += 1
            lines = doc.read_text(encoding="utf-8").splitlines()
            for ln in _strip_contract_region(lines):
                if _has_negation(ln):
                    continue
                for rx, label in FORBIDDEN:
                    if rx.search(ln):
                        failures.append("{}: probing instruction '{}' -> {}".format(
                            doc.relative_to(REPO), label, ln.strip()[:80]))

    # report
    if args.verbose:
        print("scanned {} authored doc(s); {} external-API skill(s) checked".format(
            scanned, len(EXTERNAL_API_SKILLS)))
    for w in warnings:
        print("WARN: " + w)
    if failures:
        print("FAIL: {} preflight-contract violation(s):".format(len(failures)))
        for f in failures:
            print("  - " + f)
        return 1
    print("OK: preflight contract satisfied ({} docs scanned, {} skills).".format(
        scanned, len(EXTERNAL_API_SKILLS)))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # internal error -> exit 2 (distinct from a lint failure)
        print("ERROR: {}: {}".format(type(exc).__name__, exc))
        sys.exit(2)
