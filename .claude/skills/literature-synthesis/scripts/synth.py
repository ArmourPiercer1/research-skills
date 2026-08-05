#!/usr/bin/env python3
"""synth.py — deterministic gate + assembler for literature-synthesis.

The synthesis sub-agent (reasoning) writes synthesis/claim-ledger.json and
synthesis/argument-map.json. This script does the two DETERMINISTIC jobs around
that judgment:

  check    fail-closed validation of the claim ledger (the synthesis analog of
           `litpool.py check`): every evidence id resolves to a real unit in the
           evidence ledger; every SUPPORTING evidence's paper is acquired (no
           abstract-only backing a claim); strength is calibrated (a `strong`
           claim needs >=2 DIRECT units from >=2 distinct papers); literature
           and project channels are kept separate; argument-map claim refs exist.

  dossier  deterministically assemble synthesis/review-dossier.json (the writer's
           ONLY input) from the validated ledger + argument map + pool protocol,
           resolving evidence ids to short-quote citations and deriving coverage
           limitations from the pool. Structure is script-guaranteed; the sub-
           agent supplies only content.

Pure standard library. Independence note: true independence-group dedup needs the
Work model (deferred); `check` uses the distinct-pool-id proxy and `dossier`
stamps an explicit caveat.

    uv run --no-project python synth.py check   --claims c.json --ledger e.jsonl --pool pool.json [--argmap a.json] [--observations p.json]
    uv run --no-project python synth.py dossier --claims c.json --ledger e.jsonl --pool pool.json [--argmap a.json] [--sections s.json] [--out d.json]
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

STRENGTHS = ("strong", "moderate", "tentative", "speculative")


def _load_json(path):
    if not path or not os.path.exists(path):
        sys.exit("error: file not found: {}".format(path))
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _load_ledger(path):
    if not path or not os.path.exists(path):
        sys.exit("error: evidence ledger not found: {} — run `litpool.py ingest` first".format(path))
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.strip()
            if ln:
                rows.append(json.loads(ln))
    return rows


def _obs_ids(path):
    if not path or not os.path.exists(path):
        return set()
    doc = _load_json(path)
    recs = doc.get("observations") if isinstance(doc, dict) else doc
    return set((o.get("id") or "") for o in (recs or []) if isinstance(o, dict))


def cmd_check(args):
    claims = _load_json(args.claims).get("claims", [])
    ledger = _load_ledger(args.ledger)
    ev_by_id = {r.get("evidence_id"): r for r in ledger if r.get("evidence_id")}
    acq_by_pool = {e["id"]: e.get("acquisition") for e in _load_json(args.pool).get("entries", [])}
    obs_ids = _obs_ids(args.observations)
    errors = []
    claim_ids = set()
    for c in claims:
        cid = c.get("claim_id") or "?"
        claim_ids.add(cid)
        if not (c.get("statement") or "").strip():
            errors.append((cid, "missing statement"))
        strength = c.get("strength")
        if strength not in STRENGTHS:
            errors.append((cid, "bad/missing strength (one of {})".format(STRENGTHS)))
        sup = c.get("supporting_evidence") or []
        con = c.get("contradicting_evidence") or []
        qual = c.get("qualifying_evidence") or []
        proj = c.get("project_observations") or []
        # 1. evidence resolution (+ supporting must be acquired)
        for lst, label in ((sup, "supporting"), (con, "contradicting"), (qual, "qualifying")):
            for eid in lst:
                if eid not in ev_by_id:
                    errors.append((cid, "{}_evidence '{}' not in evidence ledger".format(label, eid)))
                elif label == "supporting":
                    pid = ev_by_id[eid].get("id")
                    if acq_by_pool.get(pid) != "acquired":
                        errors.append((cid, "supporting evidence '{}' backs the claim but paper "
                                            "{} is not acquired ({})".format(eid, pid, acq_by_pool.get(pid))))
        # 2. channel separation
        for eid in sup + con + qual:
            if isinstance(eid, str) and eid.startswith("P-"):
                errors.append((cid, "project observation '{}' in *_evidence — must be in project_observations".format(eid)))
        for pid in proj:
            if isinstance(pid, str) and pid.startswith("E-"):
                errors.append((cid, "literature evidence '{}' in project_observations".format(pid)))
            if obs_ids and pid not in obs_ids:
                errors.append((cid, "project_observation '{}' not in project-observations.json".format(pid)))
        # 3. strength calibration (distinct-pool-id proxy for independence)
        if strength == "strong":
            direct_pids = set(ev_by_id[eid].get("id") for eid in sup
                              if eid in ev_by_id and ev_by_id[eid].get("directness") == "direct")
            if len(direct_pids) < 2:
                errors.append((cid, "strength=strong needs >=2 DIRECT supporting units from >=2 "
                                    "distinct papers; got {} {}".format(len(direct_pids), sorted(direct_pids))))
    # 4. argument-map claim refs
    if args.argmap and os.path.exists(args.argmap):
        am = _load_json(args.argmap)
        for name, alt in (am.get("alternatives") or {}).items():
            for key in ("supports", "risks"):
                for ref in (alt.get(key) or []):
                    if ref not in claim_ids:
                        errors.append(("argmap:" + name, "{} references unknown claim_id '{}'".format(key, ref)))
    print("checked {} claim(s) against {} evidence unit(s)".format(len(claims), len(ev_by_id)))
    for cid, msg in errors:
        print("  ERR [{}] {}".format(cid, msg))
    if errors:
        sys.exit("\nFAIL: {} synthesis violation(s) — fix the claim ledger before writing".format(len(errors)))
    print("\nOK: evidence resolves & acquired; strengths calibrated; channels separated; argument-map bound.")


def cmd_dossier(args):
    claims = _load_json(args.claims).get("claims", [])
    ledger = _load_ledger(args.ledger)
    ev_by_id = {r.get("evidence_id"): r for r in ledger if r.get("evidence_id")}
    pool = _load_json(args.pool)
    proto = pool.get("meta", {}).get("protocol", {})
    included = [e for e in pool.get("entries", []) if e.get("relevance") == "included"]
    header = {
        "review_type": proto.get("review_type", ""),
        "purpose": proto.get("purpose", ""),
        "audience": proto.get("audience", []),
        "question": proto.get("question", ""),
        "sub_questions": proto.get("sub_questions", []),
        "claim_scope": proto.get("claim_scope", {}),
    }
    dossier_claims, by_cid = [], {}
    for c in claims:
        cites = []
        for eid in (c.get("supporting_evidence") or []):
            r = ev_by_id.get(eid)
            if r:
                cites.append({"pool_id": r.get("id"), "evidence_id": eid,
                              "locator": r.get("locator", ""), "quote": r.get("quote", "")})
        rec = {"claim_id": c.get("claim_id"), "statement": c.get("statement", ""),
               "strength": c.get("strength", ""), "claim_class": c.get("claim_class", ""),
               "scope": c.get("scope", ""), "uncertainty": c.get("uncertainty", ""),
               "citations": cites}
        dossier_claims.append(rec)
        by_cid[c.get("claim_id")] = rec
    if args.sections and os.path.exists(args.sections):
        sec = _load_json(args.sections)
        sections = ([{"title": k, "claim_ids": v} for k, v in sec.items()]
                    if isinstance(sec, dict) else sec)
    else:
        sections = [{"title": "证据综合", "claim_ids": [c.get("claim_id") for c in claims]}]
    dossier = {"header": header, "sections": sections, "claims": dossier_claims}
    if args.argmap and os.path.exists(args.argmap):
        am = _load_json(args.argmap)

        def _proj(ids):
            out = []
            for cid in (ids or []):
                cc = by_cid.get(cid, {})
                out.append({"claim_id": cid, "statement": cc.get("statement", ""),
                            "strength": cc.get("strength", "")})
            return out
        alts = {name: {"supports": _proj(alt.get("supports")), "risks": _proj(alt.get("risks"))}
                for name, alt in (am.get("alternatives") or {}).items()}
        dossier["comparison"] = {"decision": am.get("decision", ""),
                                 "criteria": am.get("criteria", []), "alternatives": alts}
    dossier["coverage_limitations"] = {
        "unacquired_ids": [e["id"] for e in included if e.get("acquisition") != "acquired"],
        "abstract_only_ids": [e["id"] for e in included if e.get("acquisition") == "abstract-only"],
        "gap_notes": [],
        "independence_caveat": "强结论独立性以‘不同 pool id’为代理判定；未做作品级(Work)去重，"
                               "同团队/同实验的独立性未验证。",
    }
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.pool)),
                                   "synthesis", "review-dossier.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(dossier, fh, ensure_ascii=False, indent=2)
    print("wrote dossier -> {} ({} claim(s), {} section(s){})".format(
        out, len(dossier_claims), len(sections),
        ", + comparison" if "comparison" in dossier else ""))


def build_parser():
    p = argparse.ArgumentParser(description="Deterministic gate + assembler for literature-synthesis.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("check", help="fail-closed validate the claim ledger")
    s.add_argument("--claims", required=True)
    s.add_argument("--ledger", required=True, help="evidence/evidence-ledger.jsonl")
    s.add_argument("--pool", required=True)
    s.add_argument("--argmap")
    s.add_argument("--observations", help="project-observations.json (optional)")
    s.set_defaults(func=cmd_check)
    s = sub.add_parser("dossier", help="assemble review-dossier.json (writer's only input)")
    s.add_argument("--claims", required=True)
    s.add_argument("--ledger", required=True)
    s.add_argument("--pool", required=True)
    s.add_argument("--argmap")
    s.add_argument("--sections", help="optional section->claim_ids mapping (JSON file)")
    s.add_argument("--out", help="default: <pool dir>/synthesis/review-dossier.json")
    s.set_defaults(func=cmd_dossier)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
