#!/usr/bin/env python3
"""conceptual.py — deterministic gate on writing/conceptual-architecture.json.

Conceptual Architecture & Rhetorical Signaling v1 (plan doc 20260810 §12). This is a
SEPARATE script from plan.py on purpose (§12): plan.py already owns narrative selection +
the outline gate, and the conceptual layer is a distinct concern (concept levels, axes,
route crosswalk, discourse commitments, signaling) — folding it into plan.py would keep
growing one file. It mirrors plan.py's conventions: pure stdlib, fail-closed via sys.exit,
writes a JSON report, mode-gated on the dossier's projected writing_pipeline.

  check    fail-closed validation of conceptual-architecture.json against the dossier and
           the text-plan. Runs ONLY when dossier.writing_pipeline.conceptual_architecture ==
           'conceptual_v1'; otherwise it is a no-op (the off/legacy path is untouched, §37.12).
           It checks ONLY what is decidable from ids and counts (§12.1): section/claim/axis/
           category/route id existence + uniqueness, route references resolve, same-axis
           contrasts really share an axis, enumeration count == member count, comparison
           items exist, signal targets exist, every 'complex' text-plan section has an
           architecture, and text-plan conceptual_structure_id references resolve. It does
           NOT judge whether a given object is 'really' an extraction operator vs a method —
           that is word-sense, and goes to the semantic-outline-reviewer (§12.2).

  metrics  emit writing/conceptual-metrics.json (axis/category/route counts, commitments by
           type, routes fully specified) — the ablation seed for the A/B run.

Pure standard library.

    uv run --no-project python conceptual.py check   --architecture <wd>/writing/conceptual-architecture.json --dossier <wd>/synthesis/review-dossier.json --text-plan <wd>/writing/text-plan.json [--out ...]
    uv run --no-project python conceptual.py metrics --architecture <wd>/writing/conceptual-architecture.json [--out ...]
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

LOGIC_SHAPES = ("simple_argument", "taxonomy", "two_axis_matrix", "pipeline",
                "causal_chain", "comparison", "process", "problem_solution")
CONCEPT_LEVELS = ("acquisition_modality", "physical_observable", "feature_representation",
                  "extraction_operator", "inference_mechanism", "optimizer", "method_workflow",
                  "output_semantics", "evaluation_metric", "boundary_condition", "enabler")
COMMITMENT_TYPES = ("enumeration", "contrast", "composition", "comparison", "shared_property")
SIGNALS = ("bold_leadin", "bullet_list", "subheading", "comparison_table",
           "transition_sentence", "definition_sentence", "caveat_callout")
# text-plan sections at these complexities must carry a conceptual architecture (§4.1/L10).
COMPLEX_LEVELS = ("complex", "high", "moderate")


def _load(path, what="file"):
    if not path or not os.path.exists(path):
        sys.exit("error: {} not found: {}".format(what, path))
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _mode(dossier):
    wp = dossier.get("writing_pipeline") or {}
    return wp.get("conceptual_architecture") or "off"


def _axis_of_category(section):
    """category id -> axis_id it belongs to (first wins)."""
    out = {}
    for ax in (section.get("axes") or []):
        for cat in (ax.get("categories") or []):
            out.setdefault(cat.get("id"), ax.get("axis_id"))
    return out


def _check_section(sec, dossier_ids, V):
    """Validate one architecture section; append {code,location,message} to V."""
    sid = sec.get("section_id") or sec.get("id") or "?"

    def add(code, msg):
        V.append({"code": code, "location": sid, "message": msg})

    shape = sec.get("logic_shape")
    if shape not in LOGIC_SHAPES:
        add("bad-logic-shape", "logic_shape '{}' not in {}".format(shape, LOGIC_SHAPES))
    if not (sec.get("classification_question") or "").strip():
        add("no-classification-question", "section missing classification_question")

    # ---- axes: unique axis_id; unique category id across axes; claim refs exist ----
    axis_ids, cat_ids = set(), set()
    for ax in (sec.get("axes") or []):
        aid = ax.get("axis_id")
        if aid in axis_ids:
            add("duplicate-axis-id", "duplicate axis_id '{}'".format(aid))
        axis_ids.add(aid)
        if ax.get("concept_level") not in CONCEPT_LEVELS:
            add("bad-concept-level", "axis '{}' concept_level '{}' invalid".format(aid, ax.get("concept_level")))
        for cat in (ax.get("categories") or []):
            cid = cat.get("id")
            if cid in cat_ids:
                add("duplicate-category-id", "duplicate category id '{}'".format(cid))
            cat_ids.add(cid)
            for clid in (cat.get("claim_ids") or []):
                if clid not in dossier_ids:
                    add("unknown-claim", "category '{}' claim '{}' not in dossier".format(cid, clid))

    if sec.get("primary_axis") and sec.get("primary_axis") not in axis_ids:
        add("bad-primary-axis", "primary_axis '{}' is not an axis_id".format(sec.get("primary_axis")))
    for sa in (sec.get("secondary_axes") or []):
        if sa not in axis_ids:
            add("bad-secondary-axis", "secondary_axis '{}' is not an axis_id".format(sa))

    cat_axis = _axis_of_category(sec)
    for cl in (sec.get("concept_levels") or []):
        if cl.get("level") not in CONCEPT_LEVELS:
            add("bad-concept-level", "concept_levels object '{}' bad level '{}'".format(cl.get("object"), cl.get("level")))
        for clid in (cl.get("claim_ids") or []):
            if clid not in dossier_ids:
                add("unknown-claim", "concept_levels '{}' claim '{}' not in dossier".format(cl.get("object"), clid))

    # ---- routes: unique id; observable/mechanism refs resolve; output non-empty ----
    route_ids = set()
    for r in (sec.get("routes") or []):
        rid = r.get("route_id")
        if rid in route_ids:
            add("duplicate-route-id", "duplicate route_id '{}'".format(rid))
        route_ids.add(rid)
        for oid in (r.get("observable_ids") or []):
            if oid not in cat_ids:
                add("route-bad-observable", "route '{}' observable '{}' is not a category".format(rid, oid))
        mid = r.get("inference_mechanism_id")
        if mid not in (None, "") and mid not in cat_ids:
            add("route-bad-mechanism", "route '{}' inference_mechanism_id '{}' is not a category".format(rid, mid))
        if not (r.get("outputs") or []):
            add("route-no-output", "route '{}' declares no outputs (an incomplete route)".format(rid))
        for clid in (r.get("claim_ids") or []) + (r.get("boundary_claim_ids") or []):
            if clid not in dossier_ids:
                add("unknown-claim", "route '{}' claim '{}' not in dossier".format(rid, clid))

    # ---- discourse commitments ----
    commit_ids = set()
    for dc in (sec.get("discourse_commitments") or []):
        typ = dc.get("type")
        cmid = dc.get("id")
        if cmid:
            commit_ids.add(cmid)
        if typ not in COMMITMENT_TYPES:
            add("bad-commitment-type", "commitment '{}' type '{}' invalid".format(cmid, typ))
            continue
        if typ == "enumeration":
            members = dc.get("member_ids") or []
            cnt = dc.get("count")
            if isinstance(cnt, int) and cnt != len(members):
                add("enumeration-count-mismatch", "enumeration '{}' count {} != {} member_ids".format(cmid, cnt, len(members)))
            for m in members:
                if m not in cat_ids:
                    add("enumeration-bad-member", "enumeration '{}' member '{}' is not a category".format(cmid, m))
        elif typ == "contrast":
            left, right = dc.get("left"), dc.get("right")
            for side in (left, right):
                if side not in cat_ids:
                    add("contrast-bad-member", "contrast '{}' side '{}' is not a category".format(cmid, side))
            if dc.get("same_axis") is True and left in cat_axis and right in cat_axis and cat_axis[left] != cat_axis[right]:
                add("contrast-axis-mismatch", "contrast '{}' claims same_axis but '{}'/'{}' are on different axes ({}/)".format(
                    cmid, left, right, cat_axis.get(left), cat_axis.get(right)))
        elif typ == "composition":
            for comp in (dc.get("component_a"), dc.get("component_b")):
                if comp not in cat_ids:
                    add("composition-bad-component", "composition '{}' component '{}' is not a category".format(cmid, comp))
            if dc.get("result") and dc.get("result") not in route_ids:
                add("composition-bad-result", "composition '{}' result '{}' is not a route".format(cmid, dc.get("result")))
        elif typ in ("comparison", "shared_property"):
            for it in (dc.get("items") or []):
                if it not in route_ids and it not in cat_ids:
                    add("comparison-bad-item", "{} '{}' item '{}' is neither a route nor a category".format(typ, cmid, it))

    # ---- signal plan: every target exists for its kind ----
    kinds = {"axis": axis_ids, "category": cat_ids, "route": route_ids, "commitment": commit_ids,
             "section": {sec.get("id"), sec.get("section_id")}}
    for sg in (sec.get("signal_plan") or []):
        if sg.get("signal") not in SIGNALS:
            add("bad-signal", "signal '{}' invalid".format(sg.get("signal")))
        tk = sg.get("target_kind")
        universe = kinds.get(tk)
        if universe is None:
            add("bad-signal-target-kind", "signal target_kind '{}' invalid".format(tk))
        elif sg.get("target") not in universe:
            add("signal-bad-target", "signal target '{}' (kind {}) does not exist".format(sg.get("target"), tk))


def _metrics(arch):
    secs = arch.get("sections") or []
    by_type = {t: 0 for t in COMMITMENT_TYPES}
    sig_by_type = {s: 0 for s in SIGNALS}
    n_ax = n_cat = n_route = n_full = 0
    for s in secs:
        for ax in (s.get("axes") or []):
            n_ax += 1
            n_cat += len(ax.get("categories") or [])
        for r in (s.get("routes") or []):
            n_route += 1
            if (r.get("observable_ids") or []) and r.get("inference_mechanism_id") and (r.get("outputs") or []):
                n_full += 1
        for dc in (s.get("discourse_commitments") or []):
            if dc.get("type") in by_type:
                by_type[dc["type"]] += 1
        for sg in (s.get("signal_plan") or []):
            if sg.get("signal") in sig_by_type:
                sig_by_type[sg["signal"]] += 1
    return {
        "sections_with_architecture": len(secs),
        "total_axes": n_ax,
        "total_categories": n_cat,
        "total_routes": n_route,
        "routes_fully_specified": n_full,
        "commitments_by_type": by_type,
        "signals_by_type": sig_by_type,
    }


def cmd_check(args):
    dossier = _load(args.dossier, "review-dossier.json")
    if _mode(dossier) != "conceptual_v1":
        print("conceptual_architecture=off — nothing to check (legacy/off path untouched)")
        return
    arch = _load(args.architecture, "conceptual-architecture.json")
    dossier_ids = set(c.get("claim_id") for c in dossier.get("claims", []))
    V = []

    sections = arch.get("sections") or []
    arch_by_secid, arch_ids, seen_arch_id = {}, set(), set()
    for sec in sections:
        aid = sec.get("id")
        if aid in seen_arch_id:
            V.append({"code": "duplicate-architecture-id", "location": aid or "?",
                      "message": "duplicate architecture section id '{}'".format(aid)})
        seen_arch_id.add(aid)
        arch_ids.add(aid)
        arch_by_secid[sec.get("section_id")] = sec
        _check_section(sec, dossier_ids, V)

    # cross-check with text-plan (L9/L10 + section_id existence)
    tp = _load(args.text_plan, "text-plan.json") if args.text_plan and os.path.exists(args.text_plan) else None
    if tp is not None:
        tp_ids = set(s.get("section_id") for s in tp.get("sections", []))
        for sec in sections:
            if sec.get("section_id") not in tp_ids:
                V.append({"code": "section-unknown", "location": sec.get("section_id") or "?",
                          "message": "architecture section_id '{}' is not a text-plan section".format(sec.get("section_id"))})
        for s in tp.get("sections", []):
            csid = s.get("conceptual_structure_id")
            if csid and csid not in arch_ids:
                V.append({"code": "conceptual-structure-id-unknown", "location": s.get("section_id") or "?",
                          "message": "text-plan conceptual_structure_id '{}' has no architecture section".format(csid)})
            complexity = (s.get("classification_complexity") or "").lower()
            if complexity in COMPLEX_LEVELS and s.get("section_id") not in arch_by_secid:
                V.append({"code": "section-no-architecture", "location": s.get("section_id") or "?",
                          "message": "text-plan section '{}' is classification_complexity={} but has no conceptual architecture".format(
                              s.get("section_id"), complexity)})

    _emit(args, dossier, arch, V)


def _emit(args, dossier, arch, V):
    status = "pass" if not V else "fail"
    metrics = _metrics(arch)
    report = {"status": status, "mode": "conceptual_v1", "summary": metrics, "violations": V}
    wdir = os.path.dirname(os.path.abspath(args.architecture))
    out = getattr(args, "out", None) or os.path.join(wdir, "conceptual-architecture-check.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("checked conceptual architecture (conceptual_v1): {} section(s), {} axes, {} categories, "
          "{} routes ({} fully specified)".format(metrics["sections_with_architecture"], metrics["total_axes"],
                                                   metrics["total_categories"], metrics["total_routes"],
                                                   metrics["routes_fully_specified"]))
    for v in V:
        print("  ERR [{}] {} — {}".format(v["location"], v["code"], v["message"]))
    print("wrote {}".format(out))
    if V:
        sys.exit("\nFAIL: {} conceptual-architecture violation(s) — fix before drafting "
                 "(conceptual_v1 is fail-closed)".format(len(V)))
    print("\nOK: ids resolve & unique; routes reference real categories; same-axis contrasts hold; "
          "enumeration counts match; signal targets exist.")


def cmd_metrics(args):
    arch = _load(args.architecture, "conceptual-architecture.json")
    metrics = _metrics(arch)
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.architecture)), "conceptual-metrics.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)
    print("wrote conceptual metrics -> {} ({})".format(out, json.dumps(metrics, ensure_ascii=False)))


def build_parser():
    p = argparse.ArgumentParser(description="Deterministic gate on writing/conceptual-architecture.json (conceptual_v1).")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("check", help="fail-closed validate the conceptual architecture against dossier + text-plan")
    s.add_argument("--architecture", required=True, help="<wd>/writing/conceptual-architecture.json")
    s.add_argument("--dossier", required=True, help="<wd>/synthesis/review-dossier.json")
    s.add_argument("--text-plan", help="<wd>/writing/text-plan.json (enables L9/L10 cross-checks)")
    s.add_argument("--out", help="default: <writing dir>/conceptual-architecture-check.json")
    s.set_defaults(func=cmd_check)
    s = sub.add_parser("metrics", help="emit conceptual-metrics.json (ablation seed)")
    s.add_argument("--architecture", required=True, help="<wd>/writing/conceptual-architecture.json")
    s.add_argument("--out", help="default: <writing dir>/conceptual-metrics.json")
    s.set_defaults(func=cmd_metrics)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()


