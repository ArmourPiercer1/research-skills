#!/usr/bin/env python3
"""test_outline_gate.py — deterministic tests for the pre-draft outline gate (WP4)
and the post-draft narrative-realization checks (WP5), plan doc 20260807 §16.

  N16  semantic audit has a HIGH        -> plan.py outline-gate fails
  N17  selection_v1 missing semantic    -> plan.py outline-gate fails
  N18  audit_only marker injected       -> readability.py gate fails
  N19  core main_narrative marker gone  -> readability.py gate fails
  N20  main table not split (wide)      -> readability.py gate fails
  plus the positive controls (outline gate passes; the fixture draft passes).

Pure stdlib; runs the real scripts as subprocesses under the same interpreter:

    uv run --no-project python -m unittest discover -s .claude/skills/readability-auditor/tests
"""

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
READ = os.path.join(ROOT, ".claude", "skills", "readability-auditor", "scripts", "readability.py")
FIX = os.path.join(ROOT, "benchmarks", "readability", "narrative-selection-v1", "fixtures")


def _load(name):
    with open(os.path.join(FIX, name + ".json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _draft():
    with open(os.path.join(FIX, "draft-v1.md"), "r", encoding="utf-8") as fh:
        return fh.read()


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        if isinstance(obj, str):
            fh.write(obj)
        else:
            json.dump(obj, fh, ensure_ascii=False)


def _run(argv):
    return subprocess.run([sys.executable] + argv, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


class TestOutlineGate(unittest.TestCase):
    def _gate(self, semantic_obj, write_semantic=True):
        wd = tempfile.mkdtemp(prefix="og_")
        pc = os.path.join(wd, "writing", "narrative-plan-check.json")
        sem = os.path.join(wd, "writing", "semantic-outline-audit.json")
        _write(pc, {"status": "pass", "mode": "selection_v1", "violations": []})
        if write_semantic:
            _write(sem, semantic_obj)
        r = _run([PLAN, "outline-gate", "--plan-check", pc, "--semantic", sem])
        report = None
        og = os.path.join(wd, "writing", "outline-gate.json")
        if os.path.exists(og):
            with open(og, "r", encoding="utf-8") as fh:
                report = json.load(fh)
        return r.returncode, report

    def test_positive_zero_high_passes(self):
        rc, report = self._gate({"status": "done", "violations": [{"id": "O-1", "severity": "medium"}]})
        self.assertEqual(rc, 0)
        self.assertEqual(report["status"], "pass")

    def test_N16_semantic_high_fails(self):
        rc, report = self._gate({"status": "done", "violations": [{"id": "O-2", "severity": "high"}]})
        self.assertEqual(rc, 1)
        self.assertEqual(report["status"], "fail")
        self.assertEqual(report["semantic_high"], 1)

    def test_N17_missing_semantic_audit_fails(self):
        rc, report = self._gate(None, write_semantic=False)
        self.assertEqual(rc, 1)
        self.assertEqual(report["status"], "fail")


class TestDraftRealization(unittest.TestCase):
    def _gate(self, draft_text, np_doc=None):
        wd = tempfile.mkdtemp(prefix="rd_")
        _write(os.path.join(wd, "synthesis", "review-dossier.json"), _load("dossier"))
        _write(os.path.join(wd, "writing", "narrative-plan.json"), np_doc or _load("narrative-plan"))
        _write(os.path.join(wd, "writing", "message-map.json"), _load("message-map"))
        _write(os.path.join(wd, "writing", "text-plan.json"), _load("text-plan"))
        _write(os.path.join(wd, "drafts", "review-v1.md"), draft_text)
        r = _run([READ, "gate",
                  "--draft", os.path.join(wd, "drafts", "review-v1.md"),
                  "--text-plan", os.path.join(wd, "writing", "text-plan.json"),
                  "--dossier", os.path.join(wd, "synthesis", "review-dossier.json"),
                  "--narrative-plan", os.path.join(wd, "writing", "narrative-plan.json"),
                  "--message-map", os.path.join(wd, "writing", "message-map.json")])
        with open(os.path.join(wd, "audit", "readability-audit.json"), "r", encoding="utf-8") as fh:
            report = json.load(fh)
        highs = [v["type"] for v in report["violations"] if v.get("severity") == "high"]
        return r.returncode, report["status"], highs

    def test_positive_draft_passes(self):
        rc, status, highs = self._gate(_draft())
        self.assertEqual(rc, 0, "positive draft must pass; highs={}".format(highs))
        self.assertEqual(status, "pass")

    def test_N18_audit_only_marker_in_draft_fails(self):
        # flip C-01 (present in the table) to audit_only; its marker is now a leak
        np_doc = _load("narrative-plan")
        for d in np_doc["claim_dispositions"]:
            if d["claim_id"] == "C-01":
                d["primary_destination"] = "audit_only"
                d["priority"] = "traceability"
                d["summary_eligible"] = False
        rc, status, highs = self._gate(_draft(), np_doc)
        self.assertEqual(rc, 1)
        self.assertIn("narrative-audit-only-in-draft", highs)

    def test_N19_missing_core_marker_fails(self):
        draft = _draft().replace(
            "适合作首版传感器，规避 CNN 反演的 sim-to-real 数据成本。<!-- @claim C-03 @strength moderate -->",
            "适合作首版传感器，规避 CNN 反演的 sim-to-real 数据成本。")
        self.assertNotEqual(draft, _draft(), "N19 mutation must apply")
        rc, status, highs = self._gate(draft)
        self.assertEqual(rc, 1)
        self.assertIn("core-argument-missing", highs)

    def test_N20_wide_table_not_split_fails(self):
        draft = _draft().replace(
            "| 方案 | 精度证据 | 直接性 | 样本效率 | 主要边界 | 本项目角色 |",
            "| 方案 | 精度证据 | 直接性 | 样本效率 | 实时性 | 数据成本 | 鲁棒性 | 主要边界 | 本项目角色 |")
        draft = draft.replace(
            "| --- | --- | --- | --- | --- | --- |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        self.assertNotEqual(draft, _draft(), "N20 mutation must apply")
        rc, status, highs = self._gate(draft)
        self.assertEqual(rc, 1)
        self.assertIn("plan-not-realized", highs)


if __name__ == "__main__":
    unittest.main()
