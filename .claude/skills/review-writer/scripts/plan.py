#!/usr/bin/env python3
"""plan.py — plan gate + revise-loop bookkeeping for review-writer (the plan-first writer).

review-writer no longer goes dossier -> one-pass draft. It first PLANS (reader-brief,
message-map, text-plan, terminology-map under <wd>/writing/), and this script is the
deterministic gate on that plan — the writer's own precondition, the mirror of
`synth.py check` gating the claim ledger before the dossier. It also owns the two bits
of revise-loop bookkeeping so the worklist and the revision are auditable:

  check    fail-closed validation of the plan against the dossier: every dossier claim
           is planned into a paragraph OR listed in omitted_claims (with a reason); every
           section has a reader_question + takeaway; every paragraph has exactly one primary
           role from the enum; claim-bearing paragraphs carry a citation_budget; message-map
           has 3-5 takeaways bound to real claims; terminology-map is placement-only (never
           redefines a term). It does NOT judge whether prose matches a role or whether an
           axis switches — that needs the draft and is the readability auditor's job.

  combine  deterministically merge the factual audit (audit/audit.json) and the readability
           audit (audit/readability-audit.json) into one id-namespaced worklist
           (writing/combined-violations.json) so the constrained-revise stage fixes exactly
           what the two gates will re-check.

  revlog   fail-closed validation of writing/revision-log.json: every HIGH violation is
           addressed, every entry preserves citations & strength, and no entry addresses a
           phantom violation id.

Pure standard library.

    uv run --no-project python plan.py check   --dossier <wd>/synthesis/review-dossier.json [--writing <wd>/writing]
    uv run --no-project python plan.py combine --factual <wd>/audit/audit.json --readability <wd>/audit/readability-audit.json [--out ...]
    uv run --no-project python plan.py revlog  --revlog <wd>/writing/revision-log.json --violations <wd>/writing/combined-violations.json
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

# The paragraph rhetorical-role enum (upgrade doc §5.4). Mirror in SKILL.md / paragraph-roles note.
ROLE_ENUM = (
    "orientation", "main_claim", "evidence", "comparison", "mechanism_or_warrant",
    "counterevidence", "boundary", "project_implication", "transition", "section_takeaway",
)
# Roles that carry evidence/citations and therefore need a citation budget.
CLAIM_BEARING_ROLES = (
    "main_claim", "evidence", "comparison", "mechanism_or_warrant",
    "counterevidence", "boundary", "project_implication",
)


def _load(path, what="file"):
    if not path or not os.path.exists(path):
        sys.exit("error: {} not found: {}".format(what, path))
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _writing_dir(args):
    if args.writing:
        return args.writing
    # dossier lives at <wd>/synthesis/review-dossier.json -> <wd>/writing
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(args.dossier))), "writing")


def cmd_check(args):
    dossier = _load(args.dossier, "review-dossier.json")
    wdir = _writing_dir(args)
    tp = _load(os.path.join(wdir, "text-plan.json"), "text-plan.json")
    rb = _load(os.path.join(wdir, "reader-brief.json"), "reader-brief.json")
    mm = _load(os.path.join(wdir, "message-map.json"), "message-map.json")
    tmap_path = os.path.join(wdir, "terminology-map.json")
    tmap = _load(tmap_path, "terminology-map.json") if os.path.exists(tmap_path) else None

    errors = []
    dossier_ids = set(c.get("claim_id") for c in dossier.get("claims", []))
    dterms = set(t.get("term") for t in dossier.get("terminology", []) if t.get("term"))

    covered, seen_pid, seen_sid = set(), set(), set()
    for sec in tp.get("sections", []):
        sid = sec.get("section_id") or "?"
        if sid in seen_sid:
            errors.append(("text-plan", "duplicate section_id '{}'".format(sid)))
        seen_sid.add(sid)
        if not (sec.get("reader_question") or "").strip():
            errors.append((sid, "section missing reader_question"))
        if not (sec.get("takeaway") or "").strip():
            errors.append((sid, "section missing takeaway"))
        for para in sec.get("paragraphs", []):
            pid = para.get("paragraph_id") or "?"
            if pid in seen_pid:
                errors.append(("text-plan", "duplicate paragraph_id '{}'".format(pid)))
            seen_pid.add(pid)
            role = para.get("role")
            if role not in ROLE_ENUM:
                errors.append((pid, "role '{}' not in role enum {}".format(role, ROLE_ENUM)))
            sr = para.get("secondary_role")
            if sr and sr not in ROLE_ENUM:
                errors.append((pid, "secondary_role '{}' not in role enum".format(sr)))
            cids = para.get("claim_ids") or []
            for cid in cids:
                if cid not in dossier_ids:
                    errors.append((pid, "claim_ids references '{}' not in dossier".format(cid)))
                covered.add(cid)
            if cids and not isinstance(para.get("citation_budget"), int):
                errors.append((pid, "claim-bearing paragraph needs an integer citation_budget"))

    omitted = set()
    for o in tp.get("omitted_claims", []):
        cid = o.get("claim_id")
        omitted.add(cid)
        if cid not in dossier_ids:
            errors.append(("omitted_claims", "'{}' not in dossier".format(cid)))
        if not (o.get("reason") or "").strip():
            errors.append(("omitted_claims", "'{}' omitted without a reason".format(cid)))
    missing = dossier_ids - covered - omitted
    for cid in sorted(missing):
        errors.append(("coverage", "claim '{}' neither planned into a paragraph nor listed in "
                                   "omitted_claims".format(cid)))

    tk = mm.get("top_takeaways") or []
    if not (3 <= len(tk) <= 5):
        errors.append(("message-map", "top_takeaways must be 3-5, got {}".format(len(tk))))
    if not (mm.get("one_sentence_answer") or "").strip():
        errors.append(("message-map", "missing one_sentence_answer"))
    for t in tk:
        for cid in (t.get("claim_ids") or []):
            if cid not in dossier_ids:
                errors.append(("message-map", "takeaway {} claim '{}' not in dossier".format(
                    t.get("id", "?"), cid)))

    if not (rb.get("primary_audience") or []):
        errors.append(("reader-brief", "primary_audience is empty"))
    if not (rb.get("reading_goals") or []):
        errors.append(("reader-brief", "reading_goals is empty"))

    if tmap is not None:
        entries = tmap.get("terms") if isinstance(tmap, dict) else tmap
        for e in (entries or []):
            term = e.get("term")
            if "definition" in e:
                errors.append(("terminology-map", "'{}' must NOT carry a definition (placement only; "
                                                   "the definition lives in dossier.terminology)".format(term)))
            if dterms and term not in dterms:
                errors.append(("terminology-map", "'{}' is not a term in dossier.terminology".format(term)))
            fus = e.get("first_use_section")
            if fus and fus not in seen_sid:
                errors.append(("terminology-map", "'{}' first_use_section '{}' is not a section_id".format(term, fus)))

    print("checked plan: {} section(s), {} paragraph(s), {}/{} dossier claim(s) covered, "
          "{} omitted".format(len(tp.get("sections", [])), len(seen_pid),
                              len(covered & dossier_ids), len(dossier_ids), len(omitted)))
    for cid, msg in errors:
        print("  ERR [{}] {}".format(cid, msg))
    if errors:
        sys.exit("\nFAIL: {} plan violation(s) — fix text-plan/reader-brief/message-map before "
                 "drafting".format(len(errors)))
    print("\nOK: coverage complete; every section has reader_question+takeaway; one role per "
          "paragraph; message-map has 3-5 bound takeaways.")


def _norm_violations(doc, source, start):
    out, n = [], start
    for v in (doc.get("violations") or []):
        n += 1
        vid = v.get("id") or ("R-{:03d}".format(n) if source == "readability" else "F-{:03d}".format(n))
        out.append({"id": vid, "source": source, "type": v.get("type", ""),
                    "severity": v.get("severity", "medium"), "location": v.get("location", ""),
                    "message": v.get("message", ""), "required_action": v.get("required_action", ""),
                    "protected_claim_ids": v.get("protected_claim_ids", [])})
    return out


def cmd_combine(args):
    fac = _load(args.factual, "factual audit.json")
    rea = _load(args.readability, "readability-audit.json")
    violations = _norm_violations(fac, "factual", 0) + _norm_violations(rea, "readability", 0)
    summary = {s: sum(1 for v in violations if v["severity"] == s) for s in ("high", "medium", "low")}
    combined = {
        "factual_status": fac.get("status", ""),
        "readability_status": rea.get("status", ""),
        "both_pass": fac.get("status") == "pass" and rea.get("status") == "pass",
        "summary": summary,
        "violations": violations,
    }
    out = args.out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(args.factual))),
                                   "writing", "combined-violations.json")
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(combined, fh, ensure_ascii=False, indent=2)
    print("combined {} factual + {} readability violation(s) -> {} ({} high, {} medium, {} low; "
          "both_pass={})".format(len(_norm_violations(fac, 'factual', 0)),
                                 len(_norm_violations(rea, 'readability', 0)), out,
                                 summary["high"], summary["medium"], summary["low"], combined["both_pass"]))


def cmd_revlog(args):
    rl = _load(args.revlog, "revision-log.json")
    cv = _load(args.violations, "combined-violations.json")
    entries = rl.get("entries") or []
    v_by_id = {v.get("id"): v for v in (cv.get("violations") or [])}
    addressed = set(e.get("violation_id") for e in entries)
    errors = []
    for v in (cv.get("violations") or []):
        if v.get("severity") == "high" and v.get("id") not in addressed:
            errors.append(("unaddressed", "high violation '{}' ({}) not addressed in revision-log".format(
                v.get("id"), v.get("type"))))
    for e in entries:
        vid = e.get("violation_id")
        if vid not in v_by_id:
            errors.append((vid or "?", "revision-log entry addresses unknown violation_id"))
        if e.get("citations_preserved") is not True:
            errors.append((vid, "citations_preserved must be true (revision may not drop/repoint citations)"))
        if e.get("strength_preserved") is not True:
            errors.append((vid, "strength_preserved must be true (revision may not change claim strength)"))
    print("checked revision-log: {} ent/entries against {} violation(s) ({} high)".format(
        len(entries), len(v_by_id), sum(1 for v in v_by_id.values() if v.get("severity") == "high")))
    for cid, msg in errors:
        print("  ERR [{}] {}".format(cid, msg))
    if errors:
        sys.exit("\nFAIL: {} revision-log violation(s) — the constrained revision is not clean".format(len(errors)))
    print("\nOK: every high violation addressed; citations & strength preserved on every edit.")


def build_parser():
    p = argparse.ArgumentParser(description="Plan gate + revise-loop bookkeeping for review-writer.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("check", help="fail-closed validate the text plan against the dossier")
    s.add_argument("--dossier", required=True, help="<wd>/synthesis/review-dossier.json")
    s.add_argument("--writing", help="dir holding text-plan/reader-brief/message-map/terminology-map.json "
                                     "(default: <wd>/writing)")
    s.set_defaults(func=cmd_check)
    s = sub.add_parser("combine", help="merge factual + readability audits into one revise worklist")
    s.add_argument("--factual", required=True, help="<wd>/audit/audit.json")
    s.add_argument("--readability", required=True, help="<wd>/audit/readability-audit.json")
    s.add_argument("--out", help="default: <wd>/writing/combined-violations.json")
    s.set_defaults(func=cmd_combine)
    s = sub.add_parser("revlog", help="fail-closed validate the revision log")
    s.add_argument("--revlog", required=True, help="<wd>/writing/revision-log.json")
    s.add_argument("--violations", required=True, help="<wd>/writing/combined-violations.json")
    s.set_defaults(func=cmd_revlog)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
