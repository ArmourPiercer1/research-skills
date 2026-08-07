#!/usr/bin/env python3
"""plan.py — plan gate + revise-loop bookkeeping for review-writer (the plan-first writer).

review-writer no longer goes dossier -> one-pass draft. It first PLANS (reader-brief,
message-map, text-plan, terminology-map under <wd>/writing/), and this script is the
deterministic gate on that plan — the writer's own precondition, the mirror of
`synth.py check` gating the claim ledger before the dossier. It also owns the two bits
of revise-loop bookkeeping so the worklist and the revision are auditable:

  check    fail-closed validation of the plan against the dossier. Mode is read from the
           dossier's projected writing_pipeline.narrative_planning (default `legacy`):
             * legacy       — unchanged: every dossier claim is planned into a paragraph OR
                              listed in omitted_claims (with a reason); every section has a
                              reader_question + takeaway; every paragraph has exactly one
                              primary role from the enum; claim-bearing paragraphs carry a
                              citation_budget; message-map has 3-5 takeaways bound to real
                              claims; terminology-map is placement-only.
             * selection_v1 — Narrative Selection v1 (plan doc 20260807): additionally require
                              writing/narrative-plan.json giving EXACTLY one disposition per
                              dossier claim (100% coverage), 3-6 core arguments with an acyclic
                              depends_on DAG, a comparison main/appendix criteria split contract,
                              and message-map/text-plan cross-validated against the narrative
                              plan. Writes writing/narrative-plan-check.json + narrative-metrics.json.
           It does NOT judge whether prose matches a role or whether an axis switches — that
           needs the draft and is the readability auditor's job.

  outline-gate  selection_v1 only: fail-closed merge of narrative-plan-check.json (must pass)
                with the independent semantic-outline-audit.json (must have zero HIGH). Emits
                writing/outline-gate.json and exits non-zero unless status=pass — the pre-draft
                gate (§8.3).

  metrics  emit writing/narrative-metrics.json (destination counts, core-argument count, table
           split sizes …). Folded into `check` in selection_v1; also standalone (§8.4).

  combine  deterministically merge the factual audit (audit/audit.json) and the readability
           audit (audit/readability-audit.json) into one id-namespaced worklist
           (writing/combined-violations.json) so the constrained-revise stage fixes exactly
           what the two gates will re-check.

  revlog   fail-closed validation of writing/revision-log.json: every HIGH violation is
           addressed, every entry preserves citations & strength, and no entry addresses a
           phantom violation id.

Pure standard library.

    uv run --no-project python plan.py check        --dossier <wd>/synthesis/review-dossier.json [--writing <wd>/writing] [--out ...]
    uv run --no-project python plan.py outline-gate  --plan-check <wd>/writing/narrative-plan-check.json --semantic <wd>/writing/semantic-outline-audit.json [--out ...]
    uv run --no-project python plan.py metrics       --dossier <wd>/synthesis/review-dossier.json [--writing <wd>/writing] [--out ...]
    uv run --no-project python plan.py combine       --factual <wd>/audit/audit.json --readability <wd>/audit/readability-audit.json [--out ...]
    uv run --no-project python plan.py revlog        --revlog <wd>/writing/revision-log.json --violations <wd>/writing/combined-violations.json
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

# --- Narrative Selection v1 vocabulary (plan doc 20260807 §5) ---------------
DESTINATIONS = ("main_narrative", "comparison_table", "appendix", "audit_only", "omit_with_reason")
PRIORITIES = ("core", "supporting", "detail", "traceability")
# priority -> the destinations it may legally take (§5.3).
PRIORITY_DEST = {
    "core": {"main_narrative", "comparison_table"},
    "supporting": {"main_narrative", "comparison_table", "appendix"},
    "detail": {"comparison_table", "appendix", "omit_with_reason"},
    "traceability": {"appendix", "audit_only", "omit_with_reason"},
}
SURFACE_ENUM = ("front_matter", "main_narrative", "comparison_table", "appendix", "coverage_limitations")
# per-surface claim destinations a section's paragraphs may realize (§6.2). front_matter /
# coverage_limitations are structural: any claim except audit_only/omit_with_reason (which are
# banned everywhere) is tolerated.
SURFACE_ALLOWED_DEST = {
    "main_narrative": {"main_narrative"},
    "comparison_table": {"comparison_table", "main_narrative"},
    "appendix": {"appendix", "comparison_table"},
    "front_matter": {"main_narrative", "comparison_table", "appendix"},
    "coverage_limitations": {"main_narrative", "comparison_table", "appendix"},
}
BANNED_IN_BODY = {"audit_only", "omit_with_reason"}


def _load(path, what="file"):
    if not path or not os.path.exists(path):
        sys.exit("error: {} not found: {}".format(what, path))
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _writing_dir(args):
    if getattr(args, "writing", None):
        return args.writing
    # dossier lives at <wd>/synthesis/review-dossier.json -> <wd>/writing
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(args.dossier))), "writing")


def _mode(dossier):
    wp = dossier.get("writing_pipeline") or {}
    return wp.get("narrative_planning") or "legacy"


def _nsel_cfg(dossier):
    wp = dossier.get("writing_pipeline") or {}
    ns = wp.get("narrative_selection") or {}
    return (int(ns.get("min_core_arguments", 3)),
            int(ns.get("max_core_arguments", 6)),
            int(ns.get("max_main_table_criteria", 3)))


def _dossier_has_comparison(dossier):
    for alt in ((dossier.get("comparison") or {}).get("alternatives") or {}).values():
        if alt.get("cells"):
            return True
    return False


def cmd_check(args):
    dossier = _load(args.dossier, "review-dossier.json")
    wdir = _writing_dir(args)
    if _mode(dossier) == "selection_v1":
        _check_selection(args, dossier, wdir)
    else:
        _check_legacy(args, dossier, wdir)


# ---------------------------------------------------------------------------
# Legacy check — VERBATIM behaviour of the pre-selection gate (do not change).
# ---------------------------------------------------------------------------

def _check_legacy(args, dossier, wdir):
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


# ---------------------------------------------------------------------------
# Selection v1 check — narrative plan + cross-artifact consistency (§8.2).
# ---------------------------------------------------------------------------

def _has_cycle(edges):
    """edges: {node -> set(prereqs)}. Return True if a cycle exists (DFS w/ colors)."""
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {n: WHITE for n in edges}
    stack = []

    def visit(n):
        color[n] = GRAY
        for m in edges.get(n, ()):  # m is a prerequisite of n
            if m not in color:
                continue
            if color[m] == GRAY:
                return True
            if color[m] == WHITE and visit(m):
                return True
        color[n] = BLACK
        return False

    for n in list(edges):
        if color[n] == WHITE and visit(n):
            return True
    return False


def _selection_metrics(dossier, np_doc, tp):
    dispo = np_doc.get("claim_dispositions") or []
    dest_counts = {d: 0 for d in DESTINATIONS}
    for d in dispo:
        pd = d.get("primary_destination")
        if pd in dest_counts:
            dest_counts[pd] += 1
    total = len(dossier.get("claims", []))
    core_args = np_doc.get("core_arguments") or []
    # duplicate primary claims = core claims declared in >1 argument's core_claim_ids
    seen, dup = set(), 0
    for a in core_args:
        for cid in (a.get("core_claim_ids") or []):
            if cid in seen:
                dup += 1
            seen.add(cid)
    cs = np_doc.get("comparison_strategy") or {}
    mm_path = None
    tk = 0
    cfg = None
    return {
        "total_claims": total,
        "destination_counts": dest_counts,
        "main_narrative_ratio": round(dest_counts["main_narrative"] / total, 3) if total else 0,
        "core_argument_count": len(core_args),
        "summary_takeaway_count": tk,  # filled by caller (needs message-map)
        "main_table_criteria_count": len(cs.get("main_table_criteria") or []),
        "appendix_criteria_count": len(cs.get("appendix_criteria") or []),
        "duplicate_primary_claims": dup,
        "planned_section_count": len(tp.get("sections", []) if tp else []),
    }


def _check_selection(args, dossier, wdir):
    V = []  # structured violations: {"code","location","message"}

    def add(code, loc, msg):
        V.append({"code": code, "location": loc, "message": msg})

    dossier_ids = [c.get("claim_id") for c in dossier.get("claims", [])]
    dossier_set = set(dossier_ids)
    dterms = set(t.get("term") for t in dossier.get("terminology", []) if t.get("term"))
    min_ca, max_ca, max_main_crit = _nsel_cfg(dossier)

    np_path = os.path.join(wdir, "narrative-plan.json")
    tp_path = os.path.join(wdir, "text-plan.json")
    mm_path = os.path.join(wdir, "message-map.json")
    rb_path = os.path.join(wdir, "reader-brief.json")
    tmap_path = os.path.join(wdir, "terminology-map.json")

    if not os.path.exists(np_path):
        add("narrative-plan-missing", "narrative-plan",
            "selection_v1 requires writing/narrative-plan.json (not found)")
        _emit_selection_report(args, wdir, dossier, None, None, V)
        return
    np_doc = _load(np_path, "narrative-plan.json")
    tp = _load(tp_path, "text-plan.json")
    mm = _load(mm_path, "message-map.json")
    rb = _load(rb_path, "reader-brief.json")
    tmap = _load(tmap_path, "terminology-map.json") if os.path.exists(tmap_path) else None

    # ---- 1/2. dispositions: exactly one per dossier claim (100% coverage) ----
    dispo = np_doc.get("claim_dispositions") or []
    dispo_by_cid = {}
    for d in dispo:
        cid = d.get("claim_id")
        if cid not in dossier_set:
            add("disposition-unknown-claim", "narrative-plan",
                "disposition references '{}' not in dossier".format(cid))
            continue
        if cid in dispo_by_cid:
            add("disposition-duplicate", cid, "claim '{}' has more than one disposition".format(cid))
        dispo_by_cid[cid] = d
    for cid in dossier_ids:
        if cid not in dispo_by_cid:
            add("disposition-missing", cid, "dossier claim '{}' has no disposition".format(cid))

    # ---- 3/4. destination/priority legality + omit reason + summary_eligible ----
    dest_of = {}
    for cid, d in dispo_by_cid.items():
        pd = d.get("primary_destination")
        pr = d.get("priority")
        dest_of[cid] = pd
        if pd not in DESTINATIONS:
            add("bad-destination", cid, "'{}' has bad primary_destination '{}'".format(cid, pd))
        if pr not in PRIORITIES:
            add("bad-priority", cid, "'{}' has bad priority '{}'".format(cid, pr))
        if pd in DESTINATIONS and pr in PRIORITIES and pd not in PRIORITY_DEST[pr]:
            add("illegal-combo", cid, "priority={} may not take destination={} (§5.3)".format(pr, pd))
        if pd == "omit_with_reason" and not (d.get("reason") or "").strip():
            add("omit-no-reason", cid, "omit_with_reason claim '{}' has no reason".format(cid))
        if pd in ("audit_only", "appendix", "omit_with_reason") and d.get("summary_eligible"):
            add("summary-eligible-illegal", cid,
                "'{}' is {} but summary_eligible=true (must be false, §6.1)".format(cid, pd))
        if pr == "core" and not (d.get("primary_argument_id") or "").strip():
            add("core-no-argument", cid, "core claim '{}' has no primary_argument_id".format(cid))

    # ---- 6/7. core arguments: count, unique primary, core-claim consistency, DAG ----
    core_args = np_doc.get("core_arguments") or []
    arg_ids = set()
    for a in core_args:
        aid = a.get("argument_id")
        if aid in arg_ids:
            add("argument-duplicate-id", aid or "?", "duplicate argument_id '{}'".format(aid))
        arg_ids.add(aid)
    n = len(core_args)
    if not (min_ca <= n <= max_ca):
        add("core-argument-count", "core_arguments",
            "core_arguments count {} not in [{},{}]".format(n, min_ca, max_ca))
    core_claim_owner = {}
    for a in core_args:
        aid = a.get("argument_id")
        ccs = a.get("core_claim_ids") or []
        if not ccs:
            add("argument-no-core-claim", aid or "?", "argument '{}' has no core_claim_ids".format(aid))
        for cid in ccs:
            if cid in core_claim_owner:
                add("core-claim-two-arguments", cid,
                    "core claim '{}' is a core_claim of both {} and {}".format(cid, core_claim_owner[cid], aid))
            core_claim_owner[cid] = aid
            if cid not in dossier_set:
                add("argument-unknown-claim", aid or "?", "core_claim '{}' not in dossier".format(cid))
                continue
            dd = dispo_by_cid.get(cid, {})
            if dd.get("primary_destination") != "main_narrative":
                add("core-claim-not-main", cid,
                    "core claim '{}' of {} must have destination main_narrative".format(cid, aid))
            if dd.get("priority") != "core":
                add("core-claim-not-core-priority", cid,
                    "core claim '{}' of {} must have priority=core".format(cid, aid))
            if dd.get("primary_argument_id") != aid:
                add("core-claim-argument-mismatch", cid,
                    "core claim '{}' primary_argument_id={} but listed under {}".format(
                        cid, dd.get("primary_argument_id"), aid))
        # referenced claim_id sanity
        for key in ("supporting_claim_ids", "boundary_claim_ids", "cross_reference_claim_ids"):
            for cid in (a.get(key) or []):
                if cid not in dossier_set:
                    add("argument-unknown-claim", aid or "?", "{} '{}' not in dossier".format(key, cid))
    # primary_argument_id must reference a real argument
    for cid, d in dispo_by_cid.items():
        pa = d.get("primary_argument_id")
        if pa and pa not in arg_ids:
            add("primary-argument-unknown", cid, "primary_argument_id '{}' is not a core_argument".format(pa))
    # depends_on DAG
    edges = {}
    for a in core_args:
        aid = a.get("argument_id")
        deps = a.get("depends_on") or []
        edges[aid] = set()
        for dref in deps:
            if dref not in arg_ids:
                add("depends-on-unknown", aid or "?", "depends_on '{}' is not a core_argument".format(dref))
            else:
                edges[aid].add(dref)
    if _has_cycle(edges):
        add("argument-cycle", "core_arguments", "core_argument depends_on graph has a cycle")

    # ---- 11. comparison split contract (§5.5) ----
    cs = np_doc.get("comparison_strategy") or {}
    if _dossier_has_comparison(dossier):
        criteria = list((dossier.get("comparison") or {}).get("criteria") or [])
        main_c = list(cs.get("main_table_criteria") or [])
        app_c = list(cs.get("appendix_criteria") or [])
        if set(main_c) & set(app_c):
            add("comparison-overlap", "comparison_strategy",
                "main_table_criteria and appendix_criteria overlap: {}".format(sorted(set(main_c) & set(app_c))))
        if set(main_c) | set(app_c) != set(criteria):
            add("comparison-not-partition", "comparison_strategy",
                "main+appendix criteria must equal dossier criteria {} (got main={} appendix={})".format(
                    criteria, main_c, app_c))
        if len(criteria) > max_main_crit and len(main_c) > max_main_crit:
            add("comparison-main-too-wide", "comparison_strategy",
                "main_table_criteria {} exceeds max {} while dossier has {} criteria — must split".format(
                    len(main_c), max_main_crit, len(criteria)))
        for c in main_c + app_c:
            if c not in criteria:
                add("comparison-unknown-criterion", "comparison_strategy",
                    "criterion '{}' is not in dossier.comparison.criteria".format(c))

    # ---- shared structural checks (sections/paragraphs/roles) ----
    seen_sid, seen_pid = set(), set()
    sections = tp.get("sections", [])
    body_para_claim_sections = {}   # claim -> set(section_id) where role==main_claim
    main_claim_in_body = set()      # claims appearing in any body-surface paragraph
    arg_realized_sections = {}      # argument_id -> [section_index] (main_narrative sections)
    for idx, sec in enumerate(sections):
        sid = sec.get("section_id") or "?"
        if sid in seen_sid:
            add("duplicate-section-id", "text-plan", "duplicate section_id '{}'".format(sid))
        seen_sid.add(sid)
        surface = sec.get("surface")
        if surface not in SURFACE_ENUM:
            add("bad-surface", sid, "section surface '{}' not in {}".format(surface, SURFACE_ENUM))
        if not (sec.get("reader_question") or "").strip():
            add("section-no-reader-question", sid, "section missing reader_question")
        if not (sec.get("takeaway") or "").strip():
            add("section-no-takeaway", sid, "section missing takeaway")
        if not isinstance(sec.get("heading_level"), int):
            add("section-no-heading-level", sid, "section missing integer heading_level")
        # main_narrative sections must declare knowledge deltas (§6.2 / N15)
        if surface == "main_narrative":
            for k in ("reader_enters_knowing", "reader_leaves_knowing"):
                vals = [x for x in (sec.get(k) or []) if (x or "").strip()]
                if not vals:
                    add("section-no-knowledge-delta", sid, "main_narrative section missing {}".format(k))
            for aid in (sec.get("argument_ids") or []):
                arg_realized_sections.setdefault(aid, []).append(idx)
        allowed = SURFACE_ALLOWED_DEST.get(surface, set(DESTINATIONS))
        for para in sec.get("paragraphs", []):
            pid = para.get("paragraph_id") or "?"
            if pid in seen_pid:
                add("duplicate-paragraph-id", "text-plan", "duplicate paragraph_id '{}'".format(pid))
            seen_pid.add(pid)
            role = para.get("role")
            if role not in ROLE_ENUM:
                add("bad-role", pid, "role '{}' not in role enum".format(role))
            sr = para.get("secondary_role")
            if sr and sr not in ROLE_ENUM:
                add("bad-secondary-role", pid, "secondary_role '{}' not in role enum".format(sr))
            cids = para.get("claim_ids") or []
            for cid in cids:
                if cid not in dossier_set:
                    add("paragraph-unknown-claim", pid, "claim_ids references '{}' not in dossier".format(cid))
                    continue
                d = dest_of.get(cid)
                if d in BANNED_IN_BODY:
                    add("banned-claim-in-plan", pid,
                        "'{}' is {} and must never appear in text-plan paragraphs".format(cid, d))
                elif d not in allowed:
                    add("destination-surface-mismatch", pid,
                        "claim '{}' (dest {}) may not appear in a {} section".format(cid, d, surface))
                if surface in ("main_narrative", "front_matter") and role == "main_claim":
                    body_para_claim_sections.setdefault(cid, set()).add(sid)
                if surface == "main_narrative":
                    main_claim_in_body.add(cid)
            if cids and not isinstance(para.get("citation_budget"), int):
                add("no-citation-budget", pid, "claim-bearing paragraph needs an integer citation_budget")

    # ---- 12. main-narrative claim coverage: every main_narrative-dest claim in body; core covered ----
    for cid, d in dispo_by_cid.items():
        if d.get("primary_destination") == "main_narrative" and cid not in main_claim_in_body:
            sev = "core" if d.get("priority") == "core" else "main"
            add("main-narrative-claim-unplanned" if sev == "main" else "core-claim-unplanned", cid,
                "main_narrative claim '{}' is not realized in any body paragraph".format(cid))
    # same core claim as main_claim in >1 section
    for cid, secs in body_para_claim_sections.items():
        if dest_of.get(cid) == "main_narrative" and dispo_by_cid.get(cid, {}).get("priority") == "core" and len(secs) > 1:
            add("core-claim-duplicated-section", cid,
                "core claim '{}' is a main_claim in multiple sections {}".format(cid, sorted(secs)))
    # every core argument realized by >=1 main_narrative section
    for a in core_args:
        aid = a.get("argument_id")
        if aid not in arg_realized_sections:
            add("core-argument-not-realized", aid or "?",
                "core argument '{}' is not realized by any main_narrative section".format(aid))

    # ---- 13. heading tree continuity (no H2->H4 skip) ----
    levels = [s.get("heading_level") for s in sections if isinstance(s.get("heading_level"), int)]
    for a_lv, b_lv in zip(levels, levels[1:]):
        if b_lv - a_lv > 1:
            add("heading-tree-gap", "text-plan", "heading level jumps H{}->H{} (must step by 1)".format(a_lv, b_lv))
            break

    # ---- 15. section order respects argument dependencies (§6.2) ----
    def _first_section(aid):
        idxs = arg_realized_sections.get(aid)
        return min(idxs) if idxs else None
    for a in core_args:
        aid = a.get("argument_id")
        ai = _first_section(aid)
        for dref in (a.get("depends_on") or []):
            di = _first_section(dref)
            if ai is not None and di is not None and di >= ai:
                add("dependency-order-invalid", aid or "?",
                    "argument '{}' depends on '{}' but its section is not after it".format(aid, dref))

    # ---- 9. message-map cross-validation (§6.1) ----
    tk = mm.get("top_takeaways") or []
    if not (3 <= len(tk) <= 5):
        add("message-map-takeaway-count", "message-map", "top_takeaways must be 3-5, got {}".format(len(tk)))
    if not (mm.get("one_sentence_answer") or "").strip():
        add("message-map-no-answer", "message-map", "missing one_sentence_answer")
    np_answer = (np_doc.get("one_sentence_answer") or "").strip()
    mm_answer = (mm.get("one_sentence_answer") or "").strip()
    if np_answer and mm_answer and np_answer != mm_answer:
        add("summary-answer-mismatch", "message-map",
            "message-map.one_sentence_answer differs from narrative-plan.one_sentence_answer")
    for t in tk:
        tid = t.get("id", "?")
        aid = t.get("argument_id")
        if aid not in arg_ids:
            add("takeaway-no-argument", tid, "takeaway {} argument_id '{}' is not a core_argument".format(tid, aid))
        for cid in (t.get("claim_ids") or []):
            if cid not in dossier_set:
                add("takeaway-unknown-claim", tid, "takeaway {} claim '{}' not in dossier".format(tid, cid))
                continue
            if not dispo_by_cid.get(cid, {}).get("summary_eligible"):
                add("takeaway-ineligible-claim", tid,
                    "takeaway {} uses claim '{}' which is not summary_eligible".format(tid, cid))

    # ---- reader-brief + terminology-map (shared) ----
    if not (rb.get("primary_audience") or []):
        add("reader-brief-no-audience", "reader-brief", "primary_audience is empty")
    if not (rb.get("reading_goals") or []):
        add("reader-brief-no-goals", "reader-brief", "reading_goals is empty")
    if tmap is not None:
        entries = tmap.get("terms") if isinstance(tmap, dict) else tmap
        for e in (entries or []):
            term = e.get("term")
            if "definition" in e:
                add("terminology-has-definition", "terminology-map",
                    "'{}' must NOT carry a definition (placement only)".format(term))
            if dterms and term not in dterms:
                add("terminology-unknown-term", "terminology-map",
                    "'{}' is not a term in dossier.terminology".format(term))
            fus = e.get("first_use_section")
            if fus and fus not in seen_sid:
                add("terminology-bad-section", "terminology-map",
                    "'{}' first_use_section '{}' is not a section_id".format(term, fus))

    _emit_selection_report(args, wdir, dossier, np_doc, mm, V, tp=tp)


def _emit_selection_report(args, wdir, dossier, np_doc, mm, V, tp=None):
    status = "pass" if not V else "fail"
    dest_counts = {d: 0 for d in DESTINATIONS}
    for d in ((np_doc or {}).get("claim_dispositions") or []):
        pd = d.get("primary_destination")
        if pd in dest_counts:
            dest_counts[pd] += 1
    summary = {
        "total_claims": len(dossier.get("claims", [])),
        "main_narrative": dest_counts["main_narrative"],
        "comparison_table": dest_counts["comparison_table"],
        "appendix": dest_counts["appendix"],
        "audit_only": dest_counts["audit_only"],
        "omitted": dest_counts["omit_with_reason"],
        "core_arguments": len((np_doc or {}).get("core_arguments") or []),
    }
    report = {"status": status, "mode": "selection_v1", "summary": summary, "violations": V}
    os.makedirs(wdir, exist_ok=True)
    out = getattr(args, "out", None) or os.path.join(wdir, "narrative-plan-check.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    # fold-in metrics (§8.4)
    if np_doc is not None:
        metrics = _selection_metrics(dossier, np_doc, tp)
        metrics["summary_takeaway_count"] = len((mm or {}).get("top_takeaways") or [])
        with open(os.path.join(wdir, "narrative-metrics.json"), "w", encoding="utf-8") as fh:
            json.dump(metrics, fh, ensure_ascii=False, indent=2)
    print("checked narrative plan (selection_v1): {} claim(s) -> main {}/table {}/appendix {}/audit {}/omit {}; "
          "{} core argument(s)".format(summary["total_claims"], summary["main_narrative"],
                                       summary["comparison_table"], summary["appendix"],
                                       summary["audit_only"], summary["omitted"], summary["core_arguments"]))
    for v in V:
        print("  ERR [{}] {} — {}".format(v["location"], v["code"], v["message"]))
    print("wrote {}".format(out))
    if V:
        sys.exit("\nFAIL: {} narrative-plan violation(s) — fix narrative-plan/message-map/text-plan "
                 "before drafting (selection_v1)".format(len(V)))
    print("\nOK: 100% claim disposition; {}-{} core arguments; comparison split valid; "
          "message-map/text-plan aligned with the narrative plan.".format(*_nsel_cfg(dossier)[:2]))


def cmd_metrics(args):
    dossier = _load(args.dossier, "review-dossier.json")
    wdir = _writing_dir(args)
    np_path = os.path.join(wdir, "narrative-plan.json")
    if not os.path.exists(np_path):
        sys.exit("error: metrics needs writing/narrative-plan.json (selection_v1) — not found")
    np_doc = _load(np_path, "narrative-plan.json")
    tp_path = os.path.join(wdir, "text-plan.json")
    tp = _load(tp_path, "text-plan.json") if os.path.exists(tp_path) else None
    mm_path = os.path.join(wdir, "message-map.json")
    mm = _load(mm_path, "message-map.json") if os.path.exists(mm_path) else {}
    metrics = _selection_metrics(dossier, np_doc, tp)
    metrics["summary_takeaway_count"] = len((mm or {}).get("top_takeaways") or [])
    out = args.out or os.path.join(wdir, "narrative-metrics.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)
    print("wrote narrative metrics -> {} ({})".format(out, json.dumps(metrics, ensure_ascii=False)))


def cmd_outline_gate(args):
    errors = []
    pc = None
    if not args.plan_check or not os.path.exists(args.plan_check):
        errors.append("narrative-plan-check.json not found: {}".format(args.plan_check))
    else:
        try:
            with open(args.plan_check, "r", encoding="utf-8") as fh:
                pc = json.load(fh)
        except Exception as e:
            errors.append("narrative-plan-check.json is not valid JSON: {}".format(e))
    if pc is not None and pc.get("status") != "pass":
        errors.append("narrative-plan-check.status != pass ({})".format(pc.get("status")))

    sem = None
    if not args.semantic or not os.path.exists(args.semantic):
        errors.append("semantic-outline-audit.json not found: {}".format(args.semantic))
    else:
        try:
            with open(args.semantic, "r", encoding="utf-8") as fh:
                sem = json.load(fh)
        except Exception as e:
            errors.append("semantic-outline-audit.json is not valid JSON: {}".format(e))
    sem_high = 0
    if sem is not None:
        if not isinstance(sem.get("violations"), list):
            errors.append("semantic-outline-audit.json missing violations[]")
        else:
            sem_high = sum(1 for v in sem["violations"] if v.get("severity") == "high")
            if sem_high:
                errors.append("{} HIGH semantic outline violation(s) — zero required to draft".format(sem_high))

    status = "pass" if not errors else "fail"
    report = {"status": status,
              "plan_check_status": (pc or {}).get("status"),
              "semantic_high": sem_high,
              "errors": errors}
    out = args.out
    if not out:
        base = os.path.dirname(os.path.abspath(args.plan_check)) if args.plan_check else os.getcwd()
        out = os.path.join(base, "outline-gate.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("outline gate: {} (plan-check={}, semantic high={})".format(
        status.upper(), (pc or {}).get("status"), sem_high))
    for e in errors:
        print("  ERR {}".format(e))
    print("wrote {}".format(out))
    if status != "pass":
        sys.exit("\nFAIL(outline gate): the pre-draft narrative outline did not pass — do not draft "
                 "(selection_v1 is fail-closed)")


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
    s = sub.add_parser("check", help="fail-closed validate the text plan (and narrative plan in selection_v1) against the dossier")
    s.add_argument("--dossier", required=True, help="<wd>/synthesis/review-dossier.json")
    s.add_argument("--writing", help="dir holding text-plan/reader-brief/message-map/terminology-map(/narrative-plan).json "
                                     "(default: <wd>/writing)")
    s.add_argument("--out", help="selection_v1: report path (default: <wd>/writing/narrative-plan-check.json)")
    s.set_defaults(func=cmd_check)
    s = sub.add_parser("outline-gate", help="selection_v1: gate the draft on plan-check pass + zero HIGH semantic outline violations")
    s.add_argument("--plan-check", required=True, help="<wd>/writing/narrative-plan-check.json")
    s.add_argument("--semantic", required=True, help="<wd>/writing/semantic-outline-audit.json")
    s.add_argument("--out", help="default: <writing dir>/outline-gate.json")
    s.set_defaults(func=cmd_outline_gate)
    s = sub.add_parser("metrics", help="selection_v1: emit narrative-metrics.json (ablation seed, §8.4)")
    s.add_argument("--dossier", required=True, help="<wd>/synthesis/review-dossier.json")
    s.add_argument("--writing", help="default: <wd>/writing")
    s.add_argument("--out", help="default: <wd>/writing/narrative-metrics.json")
    s.set_defaults(func=cmd_metrics)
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
