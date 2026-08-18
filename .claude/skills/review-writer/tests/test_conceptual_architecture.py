#!/usr/bin/env python3
"""test_conceptual_architecture.py — deterministic tests for the Conceptual Architecture
v1 layer (plan doc 20260810). Two script gates are exercised:

  conceptual.py check — the pre-draft structural gate (negative matrix L1-L12, §28):
    L1  duplicate axis id                 -> duplicate-axis-id
    L2  duplicate category id             -> duplicate-category-id
    L3  route observable ref missing      -> route-bad-observable
    L4  route mechanism ref missing       -> route-bad-mechanism
    L5  enumeration count != members      -> enumeration-count-mismatch
    L6  same_axis contrast, diff axes     -> contrast-axis-mismatch
    L7  comparison item missing           -> comparison-bad-item
    L8  signal target missing             -> signal-bad-target
    L9  text-plan conceptual_structure_id dangling -> conceptual-structure-id-unknown
    L10 complex section, no architecture  -> section-no-architecture
    L11 route with no output              -> route-no-output
    L12 duplicate route id                -> duplicate-route-id
    plus the positive fixture (passes) and an off-mode no-op.

  readability.py gate --conceptual-architecture — post-draft realization (§16.2):
    CN1 caveat after the ranking table    -> comparison-caveat-too-late (high)
    CN2 reader-map sentence deleted        -> missing-reader-map (medium)
    CN3 enumeration lead-ins un-bolded     -> enumeration-under-signaled (medium)
    CN4 conceptual_v1 but flag omitted     -> conceptual-architecture-missing (high, fail-closed)
    plus the positive good-draft (no conceptual high).

Pure stdlib; runs the real scripts as subprocesses under the SAME interpreter, with
encoding='utf-8' (subprocess text default is GBK on this box -> decode crash otherwise):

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
CONCEPTUAL = os.path.join(ROOT, ".claude", "skills", "review-writer", "scripts", "conceptual.py")
READ = os.path.join(ROOT, ".claude", "skills", "readability-auditor", "scripts", "readability.py")
FIX = os.path.join(ROOT, "benchmarks", "readability", "conceptual-architecture-v1", "ued-misorientation")


def _load(name):
    with open(os.path.join(FIX, name + ".json"), "r", encoding="utf-8") as fh:
        return json.load(fh)


def _draft():
    with open(os.path.join(FIX, "good-draft.md"), "r", encoding="utf-8") as fh:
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


def _sec(arch):
    return arch["sections"][0]


def _commit(arch, cid):
    for dc in _sec(arch)["discourse_commitments"]:
        if dc.get("id") == cid:
            return dc
    raise KeyError(cid)


class TestConceptualCheck(unittest.TestCase):
    def _check(self, dossier=None, arch=None, text_plan=None):
        wd = tempfile.mkdtemp(prefix="ca_")
        dj = dossier if dossier is not None else _load("dossier")
        ar = arch if arch is not None else _load("expected-conceptual-architecture")
        tp = text_plan if text_plan is not None else _load("text-plan")
        _write(os.path.join(wd, "synthesis", "review-dossier.json"), dj)
        _write(os.path.join(wd, "writing", "conceptual-architecture.json"), ar)
        _write(os.path.join(wd, "writing", "text-plan.json"), tp)
        r = _run([CONCEPTUAL, "check",
                  "--architecture", os.path.join(wd, "writing", "conceptual-architecture.json"),
                  "--dossier", os.path.join(wd, "synthesis", "review-dossier.json"),
                  "--text-plan", os.path.join(wd, "writing", "text-plan.json")])
        report = None
        p = os.path.join(wd, "writing", "conceptual-architecture-check.json")
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as fh:
                report = json.load(fh)
        return r.returncode, report

    def _codes(self, report):
        return [v["code"] for v in (report or {}).get("violations", [])]

    def _assert_fail(self, mutate_arch=None, mutate_tp=None, code=None):
        arch = _load("expected-conceptual-architecture")
        tp = _load("text-plan")
        if mutate_arch:
            mutate_arch(arch)
        if mutate_tp:
            mutate_tp(tp)
        rc, report = self._check(arch=arch, text_plan=tp)
        self.assertEqual(rc, 1, "expected fail for {}".format(code))
        self.assertIn(code, self._codes(report), "want {} in {}".format(code, self._codes(report)))

    # ---- positives ----
    def test_positive_passes(self):
        rc, report = self._check()
        self.assertEqual(rc, 0, "positive fixture must pass; got {}".format(self._codes(report)))
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["summary"]["total_categories"], 7)

    def test_off_mode_is_noop(self):
        dj = _load("dossier")
        dj["writing_pipeline"] = {"conceptual_architecture": "off"}
        rc, report = self._check(dossier=dj)
        self.assertEqual(rc, 0)
        self.assertIsNone(report, "off mode must not write a check report")

    # ---- L1-L12 ----
    def test_L1_duplicate_axis_id(self):
        self._assert_fail(lambda a: _sec(a)["axes"].append(copy.deepcopy(_sec(a)["axes"][0])),
                          code="duplicate-axis-id")

    def test_L2_duplicate_category_id(self):
        def m(a):
            _sec(a)["axes"][1]["categories"].append({"id": "O1", "label": "dup"})
        self._assert_fail(m, code="duplicate-category-id")

    def test_L3_route_bad_observable(self):
        def m(a):
            _sec(a)["routes"][0]["observable_ids"] = ["O-NOPE"]
        self._assert_fail(m, code="route-bad-observable")

    def test_L4_route_bad_mechanism(self):
        def m(a):
            _sec(a)["routes"][0]["inference_mechanism_id"] = "M-NOPE"
        self._assert_fail(m, code="route-bad-mechanism")

    def test_L5_enumeration_count_mismatch(self):
        self._assert_fail(lambda a: _commit(a, "E1").__setitem__("count", 2),
                          code="enumeration-count-mismatch")

    def test_L6_contrast_axis_mismatch(self):
        # K1 is M1 vs M2 (both inference); flip right to O1 (observable axis)
        self._assert_fail(lambda a: _commit(a, "K1").__setitem__("right", "O1"),
                          code="contrast-axis-mismatch")

    def test_L7_comparison_bad_item(self):
        self._assert_fail(lambda a: _commit(a, "CMP1")["items"].append("R-NOPE"),
                          code="comparison-bad-item")

    def test_L8_signal_bad_target(self):
        def m(a):
            _sec(a)["signal_plan"][1]["target"] = "O-NOPE"
        self._assert_fail(m, code="signal-bad-target")

    def test_L9_conceptual_structure_id_unknown(self):
        def m(tp):
            for s in tp["sections"]:
                if s.get("section_id") == "S3":
                    s["conceptual_structure_id"] = "CA-GHOST"
        self._assert_fail(mutate_tp=m, code="conceptual-structure-id-unknown")

    def test_L10_section_no_architecture(self):
        # drop the only architecture section; S3 is still complex in text-plan
        self._assert_fail(lambda a: a.__setitem__("sections", []),
                          code="section-no-architecture")

    def test_L11_route_no_output(self):
        def m(a):
            _sec(a)["routes"][0]["outputs"] = []
        self._assert_fail(m, code="route-no-output")

    def test_L12_duplicate_route_id(self):
        self._assert_fail(lambda a: _sec(a)["routes"].append(copy.deepcopy(_sec(a)["routes"][0])),
                          code="duplicate-route-id")


class TestConceptualRealization(unittest.TestCase):
    def _gate(self, draft_text, pass_flag=True):
        wd = tempfile.mkdtemp(prefix="cr_")
        _write(os.path.join(wd, "synthesis", "review-dossier.json"), _load("dossier"))
        _write(os.path.join(wd, "writing", "text-plan.json"), _load("text-plan"))
        _write(os.path.join(wd, "writing", "conceptual-architecture.json"),
               _load("expected-conceptual-architecture"))
        _write(os.path.join(wd, "drafts", "review-v1.md"), draft_text)
        argv = [READ, "gate",
                "--draft", os.path.join(wd, "drafts", "review-v1.md"),
                "--text-plan", os.path.join(wd, "writing", "text-plan.json"),
                "--dossier", os.path.join(wd, "synthesis", "review-dossier.json")]
        if pass_flag:
            argv += ["--conceptual-architecture", os.path.join(wd, "writing", "conceptual-architecture.json")]
        _run(argv)
        with open(os.path.join(wd, "audit", "readability-audit.json"), "r", encoding="utf-8") as fh:
            report = json.load(fh)
        return [v["type"] for v in report["violations"]]

    _CONCEPTUAL = {"missing-reader-map", "enumeration-under-signaled",
                   "comparison-caveat-too-late", "signal-not-realized",
                   "conceptual-architecture-missing"}

    def test_positive_no_conceptual_high(self):
        types = self._gate(_draft())
        conceptual = [t for t in types if t in self._CONCEPTUAL]
        self.assertEqual(conceptual, [], "good-draft must raise no conceptual violation; got {}".format(conceptual))

    def test_CN1_caveat_too_late(self):
        cav = ("需要先说明：下列各路线所用的采集模态、任务目标与误差定义并不相同，其报告的角度误差只能作数量级参照，"
               "不构成统一 benchmark。<!-- @claim C-10 @strength moderate --> 在这一前提下，其精度尺度大致如下表。")
        d = _draft().replace(cav, "其精度尺度大致如下表。")
        d = d.replace("| 菊池几何显式构造 | ~0.1° | orientation/tilt | 需清晰菊池带 |",
                      "| 菊池几何显式构造 | ~0.1° | orientation/tilt | 需清晰菊池带 |\n\n" + cav)
        self.assertNotEqual(d, _draft(), "CN1 mutation must apply")
        self.assertIn("comparison-caveat-too-late", self._gate(d))

    def test_CN2_missing_reader_map(self):
        rm = ("以下先按图样中携带状态信息的物理 observable 分为三组，再按如何从 observable 求解状态的 "
              "inference mechanism 说明各方法路线如何跨这两轴组合。")
        d = _draft().replace(rm, "")
        self.assertNotEqual(d, _draft(), "CN2 mutation must apply")
        self.assertIn("missing-reader-map", self._gate(d))

    def test_CN3_enumeration_under_signaled(self):
        d = (_draft().replace("**菊池带几何**", "菊池带几何")
                     .replace("**斑点/圆盘积分强度**", "斑点/圆盘积分强度")
                     .replace("**圆盘内部强度结构**", "圆盘内部强度结构"))
        self.assertNotEqual(d, _draft(), "CN3 mutation must apply")
        self.assertIn("enumeration-under-signaled", self._gate(d))

    def test_CN4_missing_flag_fail_closed(self):
        # conceptual_v1 dossier but no --conceptual-architecture
        self.assertIn("conceptual-architecture-missing", self._gate(_draft(), pass_flag=False))


if __name__ == "__main__":
    unittest.main()
