#!/usr/bin/env python3
"""evidence.py — authoritative fail-closed validator for evidence sidecars (v2).

The extraction sub-agents write one `<wd>/extract/<id>.json` per paper, following
evidence-extraction/schemas/evidence.schema.json. This validator is the Stage-5
gate that runs BEFORE `litpool.py ingest`: it enforces the evidence-ledger v2
contract so malformed / dishonest / firewall-violating sidecars never reach the
pool. Pure standard library, cross-platform.

    uv run --no-project python evidence.py validate --dir <wd>/extract [--concepts "a;b;c"]

Exit code is non-zero if any sidecar has an ERROR (fail-closed). Warnings (e.g. a
suspiciously long quote) print but do not fail the gate.

Checks (roadmap §5 / §11.3 extraction unit tests):
  - schema_version == 2; id present; acquisition in enum.
  - each concept column is a LIST of evidence units.
  - each unit: non-empty claim; claim_type in enum; directness in enum.
  - claim_type == theoretical  => non-empty assumptions (keep the conditions).
  - acquisition == acquired     => every unit has a locator.
  - acquisition in {abstract-only, failed, pending} => concepts MUST be empty
    (no full text => no core evidence; abstract may not masquerade as full text).
  - --concepts given => no self-added concept columns (only protocol columns).
  - firewall guard: quote longer than --quote-max chars is a WARNING (never a
    long passage should ride in a sidecar).
"""

import argparse
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ACQUISITION = ("pending", "acquired", "failed", "abstract-only")
CLAIM_TYPES = ("theoretical", "empirical", "methodological", "benchmark",
               "case_study", "survey_statement", "author_opinion",
               "secondary_citation", "project_observation")
DIRECTNESS = ("direct", "partially_direct", "transfer", "analogy", "background_only")


def _read_maybe_stdin(val):
    if val == "-":
        return sys.stdin.read()
    if os.path.exists(val):
        with open(val, "r", encoding="utf-8") as fh:
            return fh.read()
    return val


def _load(args):
    """Return list of (label, obj_or_None, read_err_or_None)."""
    if args.json:
        data = json.loads(_read_maybe_stdin(args.json))
        recs = data if isinstance(data, list) else [data]
        return [("--json[{}]".format(i), r, None) for i, r in enumerate(recs)]
    d = args.dir
    if not d or not os.path.isdir(d):
        sys.exit("error: --dir not found: {}".format(d))
    items = []
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), "r", encoding="utf-8") as fh:
                items.append((name, json.load(fh), None))
        except (json.JSONDecodeError, OSError) as ex:
            items.append((name, None, "invalid JSON: {}".format(ex)))
    return items


def validate_obj(obj, allowed_concepts, quote_max):
    """Return (errors[], warnings[]) for one sidecar object."""
    errs, warns = [], []
    if not isinstance(obj, dict):
        return (["not a JSON object"], warns)
    if obj.get("schema_version") != 2:
        errs.append("schema_version must be 2 (got {!r})".format(obj.get("schema_version")))
    if not (obj.get("id") or "").strip():
        errs.append("missing 'id'")
    acq = obj.get("acquisition")
    if acq not in ACQUISITION:
        errs.append("bad/missing acquisition (one of {})".format(ACQUISITION))
    concepts = obj.get("concepts", {})
    if not isinstance(concepts, dict):
        return (errs + ["'concepts' must be an object"], warns)
    # honesty: no full text => no core evidence
    if acq in ("abstract-only", "failed", "pending") and any(concepts.values()):
        errs.append("acquisition={} but concepts are non-empty — abstract/none "
                    "may not produce core evidence".format(acq))
    for cn, cell in concepts.items():
        if allowed_concepts is not None and cn not in allowed_concepts:
            errs.append("self-added concept column '{}' (not in protocol)".format(cn))
        if not isinstance(cell, list):
            errs.append("concept[{}] must be a list of evidence units (v2)".format(cn))
            continue
        for i, u in enumerate(cell):
            w = "concept[{}][{}]".format(cn, i)
            if not isinstance(u, dict):
                errs.append(w + " not an object")
                continue
            if not (u.get("claim") or "").strip():
                errs.append(w + " missing non-empty 'claim'")
            if u.get("claim_type") not in CLAIM_TYPES:
                errs.append(w + " bad/missing claim_type")
            if u.get("directness") not in DIRECTNESS:
                errs.append(w + " bad/missing directness")
            if u.get("claim_type") == "theoretical" and not (u.get("assumptions") or []):
                errs.append(w + " theoretical claim requires non-empty assumptions")
            if acq == "acquired" and not (u.get("locator") or "").strip():
                errs.append(w + " acquired evidence requires a locator")
            q = u.get("quote") or ""
            if len(q) > quote_max:
                warns.append(w + " quote is {} chars (> {}); keep it <=1-2 "
                             "sentences (firewall)".format(len(q), quote_max))
    for j, ef in enumerate(obj.get("emergent_findings", []) or []):
        if not isinstance(ef, dict) or not (ef.get("candidate_concept") or "").strip():
            errs.append("emergent_findings[{}] missing candidate_concept".format(j))
    return (errs, warns)


def cmd_validate(args):
    allowed = None
    if args.concepts:
        allowed = set(c.strip() for c in args.concepts.split(";") if c.strip())
    items = _load(args)
    n_ok = n_err = n_warn = 0
    for label, obj, read_err in items:
        if read_err:
            print("ERR  {} <- {}".format(label, read_err))
            n_err += 1
            continue
        errs, warns = validate_obj(obj, allowed, args.quote_max)
        tag = obj.get("id", label) if isinstance(obj, dict) else label
        for w in warns:
            print("warn {} <- {}".format(tag, w))
            n_warn += 1
        if errs:
            for e in errs:
                print("ERR  {} <- {}".format(tag, e))
            n_err += 1
        else:
            print("ok   {}".format(tag))
            n_ok += 1
    print("\nvalidated {} sidecar(s): {} ok, {} with errors, {} warning(s)".format(
        len(items), n_ok, n_err, n_warn))
    if n_err:
        sys.exit("FAIL: {} sidecar(s) have errors — fix before ingest".format(n_err))


def build_parser():
    p = argparse.ArgumentParser(description="Validate evidence sidecars (v2).")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("validate", help="fail-closed validate extract/*.json")
    s.add_argument("--dir", help="directory of <id>.json sidecars")
    s.add_argument("--json", help="alternatively an inline/file/- JSON record or array")
    s.add_argument("--concepts", help="semicolon-separated protocol concept columns "
                                      "(rejects self-added columns)")
    s.add_argument("--quote-max", type=int, default=400,
                   help="warn when a quote exceeds this many chars (default 400)")
    s.set_defaults(func=cmd_validate)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
