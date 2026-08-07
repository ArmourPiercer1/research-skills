#!/usr/bin/env python3
"""test_narrative_plan.py — deterministic tests for plan.py selection_v1 check (WP2).

Covers the negative matrix N1-N15 (plan doc 20260807 §16) plus the selection_v1
positive fixture and a legacy-regression positive. Each negative mutates exactly one
thing on a deep copy of the passing fixtures and asserts the check fails (exit 1) with
the expected violation code present. Pure stdlib; runs the real plan.py as a subprocess
under the SAME interpreter, so:

    uv run --no-project python -m unittest discover -s .claude/skills/review-writer/tests
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest


def _repo_root():
    d = os.path.dirname(os.path.abspath(__file__))
    while d != os.path.dirname(d):
        if os.path.isdir(os.path.join(d, ".claude")) and os.path.isdir(os.path.join(d, "benchmarks")):
            return d
        d = os.path.dirname(d)
    raise RuntimeError("repo root not found")


ROOT = _repo_root()
PLAN = os.path.join(ROOT, ".claude", "skills", "review-writer", "scripts", "plan.py")
FIX = os.path.join(ROOT, "benchmarks", "readability", "narrative-selection-v1", "fixtures")
ARTIFACTS = ("narrative-plan", "text-plan", "message-map", "reader-brief", "terminology-map")


def _load(name):
    with open(os.path.join(FIX, name + ".json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _base():
    b = {n: _load(n) for n in ARTIFACTS}
    b["dossier"] = _load("dossier")
    return b


def _run_check(bundle):
    """Write the bundle to a fresh wd, run plan.py check, return (rc, report_or_None)."""
    wd = tempfile.mkdtemp(prefix="nsv1_")
    os.makedirs(os.path.join(wd, "synthesis"))
    os.makedirs(os.path.join(wd, "writing"))
    with open(os.path.join(wd, "synthesis", "review-dossier.json"), "w", encoding="utf-8") as fh:
        json.dump(bundle["dossier"], fh, ensure_ascii=False)
    for n in ARTIFACTS:
        if n in bundle and bundle[n] is not None:
            with open(os.path.join(wd, "writing", n + ".json"), "w", encoding="utf-8") as fh:
                json.dump(bundle[n], fh, ensure_ascii=False)
    r = subprocess.run([sys.executable, PLAN, "check", "--dossier",
                        os.path.join(wd, "synthesis", "review-dossier.json")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    report = None
    p = os.path.join(wd, "writing", "narrative-plan-check.json")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as fh:
            report = json.load(fh)
    return r.returncode, report, wd


def _codes(report):
    return [v["code"] for v in (report or {}).get("violations", [])]


def _dispo(bundle, cid):
    for d in bundle["narrative-plan"]["claim_dispositions"]:
        if d["claim_id"] == cid:
            return d
    raise KeyError(cid)


class TestPositive(unittest.TestCase):
    def test_selection_positive_passes(self):
        rc, report, _ = _run_check(_base())
        self.assertEqual(rc, 0, "selection_v1 positive fixture must pass")
        self.assertIsNotNone(report)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["summary"]["core_arguments"], 3)

    def test_legacy_positive_passes_and_writes_no_narrative_report(self):
        dossier = {"header": {"review_type": "narrative_review"},
                   "claims": [{"claim_id": "C-1", "statement": "s1", "strength": "moderate"},
                              {"claim_id": "C-2", "statement": "s2", "strength": "moderate"}]}
        tp = {"organizing_axis": "x", "sections": [
            {"section_id": "S1", "title": "T1", "reader_question": "q?", "takeaway": "t.",
             "paragraphs": [{"paragraph_id": "S1-P1", "role": "main_claim", "topic_sentence": "ts",
                             "claim_ids": ["C-1"], "citation_budget": 1}]}],
            "omitted_claims": [{"claim_id": "C-2", "reason": "out of scope"}]}
        mm = {"one_sentence_answer": "ans", "top_takeaways": [
            {"id": "T1", "statement": "a", "claim_ids": ["C-1"]},
            {"id": "T2", "statement": "b"}, {"id": "T3", "statement": "c"}]}
        rb = {"primary_audience": ["x"], "reading_goals": ["g"]}
        bundle = {"dossier": dossier, "text-plan": tp, "message-map": mm, "reader-brief": rb,
                  "narrative-plan": None, "terminology-map": None}
        rc, report, wd = _run_check(bundle)
        self.assertEqual(rc, 0, "legacy positive must pass unchanged")
        self.assertIsNone(report, "legacy must NOT write narrative-plan-check.json")


class TestNegatives(unittest.TestCase):
    def _assert_fail(self, mutate, expected_code):
        b = _base()
        mutate(b)
        rc, report, _ = _run_check(b)
        self.assertEqual(rc, 1, "expected fail for {}".format(expected_code))
        self.assertIn(expected_code, _codes(report),
                      "expected code {} in {}".format(expected_code, _codes(report)))

    def test_N1_missing_disposition(self):
        self._assert_fail(lambda b: b["narrative-plan"]["claim_dispositions"].pop(),
                          "disposition-missing")

    def test_N2_duplicate_disposition(self):
        self._assert_fail(lambda b: b["narrative-plan"]["claim_dispositions"].append(
            copy.deepcopy(b["narrative-plan"]["claim_dispositions"][0])), "disposition-duplicate")

    def test_N3_omit_without_reason(self):
        def m(b):
            d = _dispo(b, "C-04")
            d["primary_destination"] = "omit_with_reason"
            d["priority"] = "traceability"
            d["summary_eligible"] = False
            d.pop("reason", None)
        self._assert_fail(m, "omit-no-reason")

    def test_N4_audit_only_claim_in_message_map(self):
        def m(b):
            d = _dispo(b, "C-06")
            d["primary_destination"] = "audit_only"
            d["priority"] = "traceability"
            d["summary_eligible"] = False
        self._assert_fail(m, "takeaway-ineligible-claim")

    def test_N5_appendix_claim_marked_summary_eligible(self):
        def m(b):
            d = _dispo(b, "C-06")
            d["primary_destination"] = "appendix"
            d["priority"] = "supporting"
            d["summary_eligible"] = True
        self._assert_fail(m, "summary-eligible-illegal")

    def test_N6_core_claim_not_bound_to_argument(self):
        self._assert_fail(lambda b: _dispo(b, "C-03").pop("primary_argument_id", None),
                          "core-no-argument")

    def test_N7_core_claim_in_two_primary_arguments(self):
        self._assert_fail(lambda b: b["narrative-plan"]["core_arguments"][1]["core_claim_ids"].append("C-03"),
                          "core-claim-two-arguments")

    def test_N8_argument_cycle(self):
        self._assert_fail(lambda b: b["narrative-plan"]["core_arguments"][0].__setitem__("depends_on", ["A3"]),
                          "argument-cycle")

    def test_N9_summary_eligible_false_used_in_message_map(self):
        self._assert_fail(lambda b: _dispo(b, "C-02").__setitem__("summary_eligible", False),
                          "takeaway-ineligible-claim")

    def test_N10_text_plan_uses_audit_only_claim(self):
        def m(b):
            d = _dispo(b, "C-01")
            d["primary_destination"] = "audit_only"
            d["priority"] = "traceability"
            d["summary_eligible"] = False
        self._assert_fail(m, "banned-claim-in-plan")

    def test_N11_main_narrative_core_claim_unplanned(self):
        def m(b):
            for sec in b["text-plan"]["sections"]:
                for p in sec.get("paragraphs", []):
                    if "C-03" in (p.get("claim_ids") or []):
                        p["claim_ids"] = [c for c in p["claim_ids"] if c != "C-03"]
        self._assert_fail(m, "core-claim-unplanned")

    def test_N12_comparison_split_incomplete(self):
        self._assert_fail(lambda b: b["narrative-plan"]["comparison_strategy"]["appendix_criteria"].pop(),
                          "comparison-not-partition")

    def test_N13_main_table_over_three_criteria(self):
        def m(b):
            cs = b["narrative-plan"]["comparison_strategy"]
            cs["main_table_criteria"] = ["精度证据", "直接性", "样本效率", "实时性"]
            cs["appendix_criteria"] = ["数据成本"]
        self._assert_fail(m, "comparison-main-too-wide")

    def test_N14_heading_tree_gap(self):
        def m(b):
            # S2 is H2; make it H4 to force a jump from the H2 before it
            for sec in b["text-plan"]["sections"]:
                if sec["section_id"] == "S2":
                    sec["heading_level"] = 4
        self._assert_fail(m, "heading-tree-gap")

    def test_N15_section_missing_reader_leaves_knowing(self):
        def m(b):
            for sec in b["text-plan"]["sections"]:
                if sec["section_id"] == "S2":
                    sec.pop("reader_leaves_knowing", None)
        self._assert_fail(m, "section-no-knowledge-delta")


if __name__ == "__main__":
    unittest.main()
