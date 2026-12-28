"""Tests for the mineru-ocr provider catalogue, recommender and CLI dispatch.

Run with:

    python3 -m unittest discover -s tests -v

Everything here is offline and stdlib-only: no OCR runtime is imported, no
network call is made, and no model weight is touched. The point is that the
catalogue cannot silently rot (a provider nobody can run, a resource threshold
that inverts, a recommender that ranks a 7B model onto an 8 GB laptop) and that
the preflight contract shape survives future edits.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "mineru-ocr"
SCRIPTS = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS))

import _backends  # noqa: E402
import _catalog as cat  # noqa: E402
import probe as probe_lib  # noqa: E402
import recommend as rec  # noqa: E402


def hw(vram=16.0, ram=64.0, disk=500.0, cores=16, gpu=True):
    gpus = [{"vendor": "nvidia", "name": "fake", "vram_gb": vram,
             "driver": "0", "unified_memory": False}] if gpu else []
    return {
        "ram_gb": ram,
        "cpu": {"cores_logical": cores, "cores_physical": cores},
        "gpus": gpus,
        "disk": {"free_gb": disk, "total_gb": disk * 2, "path": "/tmp"},
        "python": {"version": "3.12.0", "executable": "/usr/bin/python3"},
    }


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.cat = cat.load()

    def test_catalog_validates(self):
        self.assertEqual(cat.validate(self.cat), [])

    def test_expected_providers_present(self):
        ids = set(cat.ids(self.cat))
        for pid in ("mineru-cloud", "paddleocr-vl", "mineru-local-basic",
                    "mineru-local-vlm", "ppstructurev3", "marker", "olmocr-2"):
            self.assertIn(pid, ids)

    def test_builtin_and_cli_adapters_cover_both_routes(self):
        kinds = {p["kind"] for p in self.cat["providers"]}
        self.assertEqual(kinds, {"cloud", "local"})
        self.assertTrue(any(p["adapter"] == "builtin" for p in self.cat["providers"]))
        self.assertTrue(any(p["adapter"] == "cli" for p in self.cat["providers"]))

    def test_every_task_has_a_candidate_or_is_flagged(self):
        """A task tag either has a specialist or the recommender says so."""
        for tag in self.cat["task_tags"]:
            hits = [p["id"] for p in self.cat["providers"] if tag in p["best_for"]]
            if hits:
                continue
            result = cat.rank(self.cat, hw(), task=tag, privacy="local", binaries={})
            self.assertTrue(any("必须人工复核" in n for n in result["notes"]),
                            "task '{}' has no specialist but was not flagged".format(tag))

    def test_validation_catches_broken_provider(self):
        broken = json.loads(json.dumps(self.cat))
        broken["providers"][0]["kind"] = "cloudy"
        cli = next(p for p in broken["providers"] if p["adapter"] == "cli")
        cli["invoke"] = None
        broken["providers"][2]["best_for"] = ["no-such-task"]
        errs = "\n".join(cat.validate(broken))
        self.assertIn("kind must be one of", errs)
        self.assertIn("cli adapter needs an invoke object", errs)
        self.assertIn("unknown task", errs)

    def test_local_thresholds_are_ordered(self):
        for p in self.cat["providers"]:
            res = p.get("resource")
            if not res:
                continue
            self.assertLessEqual(res["vram_min_gb"], res["vram_rec_gb"], p["id"])
            self.assertLessEqual(res["ram_min_gb"], res["ram_rec_gb"], p["id"])


class RecommendTest(unittest.TestCase):
    def setUp(self):
        self.cat = cat.load()

    def run_rank(self, **kwargs):
        binaries = kwargs.pop("binaries", {})
        return cat.rank(self.cat, kwargs.pop("hw"), binaries=binaries, **kwargs)

    def test_small_laptop_rejects_big_models(self):
        result = self.run_rank(hw=hw(vram=0, ram=8, disk=80, cores=4), privacy="local")
        recommended = {r["id"] for r in result["recommended"]}
        rejected = {r["id"] for r in result["rejected"]}
        self.assertIn("mineru-local-basic", recommended)
        for big in ("olmocr-2", "dots-ocr", "deepseek-ocr"):
            self.assertIn(big, rejected)
        # reasons are human-readable, not just an id
        reason = next(r["reason"] for r in result["rejected"] if r["id"] == "olmocr-2")
        self.assertIn("显存", reason)

    def test_cpu_only_box_still_gets_a_local_option(self):
        result = self.run_rank(hw=hw(gpu=False), privacy="local")
        recommended = {r["id"] for r in result["recommended"]}
        self.assertIn("mineru-local-basic", recommended)
        self.assertIn("granite-docling-258m", recommended)
        self.assertNotIn("paddleocr-vl", recommended)

    def test_16gb_card_fits_flagship_locals(self):
        result = self.run_rank(hw=hw(vram=16, ram=64, disk=500, cores=16), privacy="local")
        recommended = {r["id"]: r for r in result["recommended"]}
        self.assertIn("paddleocr-vl", recommended)
        self.assertIn("mineru-local-vlm", recommended)
        # olmOCR-2 needs 16 GB minimum -> fits but must warn about the 24 GB ideal
        self.assertIn("olmocr-2", recommended)
        self.assertTrue(any("显存" in w for w in recommended["olmocr-2"]["warnings"]))

    def test_privacy_local_excludes_cloud(self):
        result = self.run_rank(hw=hw(), privacy="local")
        self.assertFalse([r for r in result["recommended"] if r["kind"] == "cloud"])
        self.assertIn("mineru-cloud", {r["id"] for r in result["rejected"]})

    def test_privacy_cloud_returns_only_cloud(self):
        result = self.run_rank(hw=hw(), privacy="cloud")
        self.assertTrue(result["recommended"])
        self.assertTrue(all(r["kind"] == "cloud" for r in result["recommended"]))

    def test_task_specialist_ranks_high(self):
        formula = self.run_rank(hw=hw(), task="formula", privacy="cloud")
        self.assertEqual(formula["recommended"][0]["id"], "mathpix")
        multi = self.run_rank(hw=hw(), task="multilingual", privacy="local")
        top_ids = [r["id"] for r in multi["recommended"][:3]]
        self.assertIn("paddleocr-vl", top_ids)

    def test_task_without_specialist_is_flagged(self):
        """handwriting: every local model lists it as a weakness on purpose."""
        result = self.run_rank(hw=hw(), task="handwriting", privacy="local")
        self.assertTrue(result["recommended"])
        self.assertTrue(any("必须人工复核" in n for n in result["notes"]))
        self.assertTrue(all("明确不擅长" in " ".join(r["reasons"])
                            for r in result["recommended"][:3]))

    def test_unknown_task_raises(self):
        with self.assertRaises(ValueError):
            self.run_rank(hw=hw(), task="poetry")

    def test_runnable_bonus_marks_ready_providers(self):
        nothing = self.run_rank(hw=hw(), privacy="local", binaries={})
        with_bins = self.run_rank(hw=hw(), privacy="local",
                                  binaries={"mineru-kit": "/usr/bin/mineru-kit"})
        ready_before = {r["id"]: r["ready"] for r in nothing["recommended"]}
        ready_after = {r["id"]: r["ready"] for r in with_bins["recommended"]}
        self.assertFalse(ready_before["mineru-local-vlm"])
        self.assertTrue(ready_after["mineru-local-vlm"])

    def test_build_reports_metadata(self):
        result = rec.build(hw(), task="paper", privacy="any", catalog=self.cat)
        self.assertEqual(result["task"], "paper")
        self.assertTrue(result["task_label"])
        self.assertEqual(result["as_of"], self.cat["as_of"])


class ProbeTest(unittest.TestCase):
    def test_hw_summary_picks_best_gpu(self):
        snap = hw(vram=0)
        snap["gpus"] = [{"vram_gb": 8}, {"vram_gb": 24}]
        s = cat.hw_summary(snap)
        self.assertEqual(s["vram_gb"], 24.0)
        self.assertEqual(s["gpu_count"], 2)

    def test_nvidia_output_parsing(self):
        csv = "NVIDIA GeForce RTX 4090, 24564, 550.54\n"
        with mock.patch.object(probe_lib, "_run", return_value=csv):
            gpus = probe_lib._nvidia_gpus()
        self.assertEqual(len(gpus), 1)
        self.assertEqual(gpus[0]["vendor"], "nvidia")
        self.assertAlmostEqual(gpus[0]["vram_gb"], 24.0, places=1)

    def test_garbage_nvidia_output_is_ignored(self):
        with mock.patch.object(probe_lib, "_run", return_value="oops\n\n"):
            self.assertEqual(probe_lib._nvidia_gpus(), [])

    def test_probe_shape(self):
        snap = probe_lib.probe(include_integrated=False)
        for key in ("os", "arch", "cpu", "ram_gb", "gpus", "disk", "python", "warnings"):
            self.assertIn(key, snap)
        self.assertIsInstance(snap["gpus"], list)
        self.assertGreaterEqual(snap["ram_gb"], 0)


class BackendTest(unittest.TestCase):
    def provider(self, strategy, command, binaries=("tool",)):
        return {"id": "fake", "adapter": "cli",
                "invoke": {"strategy": strategy, "command": list(command)},
                "requires": {"binaries": list(binaries)}}

    def test_expand_substitutes_all_placeholders(self):
        argv = _backends.expand(["tool", "{input}", "-o", "{md}", "--dir", "{dir}"],
                                "/in/a.pdf", md_path="/out/a.md", dir_path="/out")
        self.assertEqual(argv, ["tool", "/in/a.pdf", "-o", "/out/a.md", "--dir", "/out"])

    def test_missing_binary_raises(self):
        prov = self.provider("native", ["nope-binary", "{input}", "-o", "{md}"],
                             binaries=("nope-binary",))
        with self.assertRaises(_backends.MissingBinary):
            _backends.run(prov, __file__, tempfile.mkdtemp(), "x.md", binaries={})

    def test_glob_strategy_adopts_nested_output(self):
        tmp = tempfile.mkdtemp()
        outside = Path(tmp) / "work.pdf"
        outside.write_text("x", encoding="utf-8")
        tool = Path(tmp) / "bin" / "tool"
        tool.parent.mkdir(parents=True)
        tool.write_text(
            "#!/usr/bin/env python3\n"
            "import os,sys\n"
            "out=sys.argv[sys.argv.index('--dir')+1]\n"
            "d=os.path.join(out,'nested')\n"
            "os.makedirs(os.path.join(d,'images'))\n"
            "open(os.path.join(d,'nested.md'),'w').write('# hi')\n",
            encoding="utf-8")
        tool.chmod(0o755)
        prov = self.provider("glob", ["tool", "{input}", "--dir", "{dir}"])
        out = Path(tmp) / "out"
        result = _backends.run(prov, str(outside), str(out), "final.md",
                               binaries={"tool": str(tool)}, echo=False)
        self.assertEqual(Path(result["md_path"]).name, "final.md")
        self.assertTrue((out / "final.md").is_file())
        self.assertTrue((out / "images").is_dir())

    def test_missing_output_raises_backend_failed(self):
        tmp = tempfile.mkdtemp()
        tool = Path(tmp) / "tool"
        tool.write_text("#!/usr/bin/env python3\nprint('did nothing')\n", encoding="utf-8")
        tool.chmod(0o755)
        prov = self.provider("glob", ["tool", "{input}", "--dir", "{dir}"])
        with self.assertRaises(_backends.BackendFailed):
            _backends.run(prov, __file__, str(Path(tmp) / "out"), "x.md",
                          binaries={"tool": str(tool)}, echo=False)

    def test_dry_run_does_not_need_the_binary(self):
        prov = self.provider("native", ["ghost", "{input}", "-o", "{md}"],
                             binaries=("ghost",))
        result = _backends.run(prov, __file__, tempfile.mkdtemp(), "x.md",
                               binaries={}, dry_run=True, echo=False)
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["argv"][0], "ghost")


class CliContractTest(unittest.TestCase):
    """Smoke the user-facing entry points, without touching the network."""

    def run_cli(self, *args, timeout=60):
        env = dict(os.environ)
        env.pop("MINERU_API_KEY", None)
        return subprocess.run([sys.executable, str(SKILL_DIR / "ocr.py")] + list(args),
                              capture_output=True, text=True, timeout=timeout,
                              cwd=str(ROOT), env=env)

    def test_list_shows_local_and_cloud(self):
        out = self.run_cli("--list")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("paddleocr-vl", out.stdout)
        self.assertIn("mineru-cloud", out.stdout)

    def test_unknown_backend_exits_2(self):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as fh:
            fh.write(b"%PDF-1.4\n")
            path = fh.name
        try:
            out = self.run_cli(path, "--backend", "does-not-exist")
            self.assertEqual(out.returncode, 2)
        finally:
            os.unlink(path)

    def test_manual_backend_refuses_to_pretend(self):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as fh:
            fh.write(b"%PDF-1.4\n")
            path = fh.name
        try:
            out = self.run_cli(path, "--backend", "olmocr-2")
            self.assertEqual(out.returncode, 3)
            self.assertIn("不代跑", out.stdout)
        finally:
            os.unlink(path)

    def test_dry_run_prints_command(self):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as fh:
            fh.write(b"%PDF-1.4\n")
            path = fh.name
        try:
            out = self.run_cli(path, "--backend", "mineru-local-vlm", "--dry-run")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("mineru-kit", out.stdout)
            self.assertIn("--tier", out.stdout)
        finally:
            os.unlink(path)


class PreflightContractTest(unittest.TestCase):
    REQUIRED = ("schema_version", "skill", "checked_at", "check_completed",
                "status", "available", "capabilities", "runtime",
                "blocking", "secrets")

    def test_preflight_emits_contract_json(self):
        out = subprocess.run([sys.executable, str(SCRIPTS / "preflight.py"), "--json-only"],
                             capture_output=True, text=True, timeout=120,
                             cwd=str(ROOT))
        self.assertEqual(out.returncode, 0, out.stderr)
        lines = [ln for ln in out.stdout.splitlines() if ln.strip().startswith("{")]
        self.assertTrue(lines, "no JSON line emitted")
        report = json.loads(lines[-1])
        for key in self.REQUIRED:
            self.assertIn(key, report)
        caps = report["capabilities"]
        for key in ("ocr", "ocr_cloud", "ocr_local"):
            self.assertIn(key, caps)
            self.assertIsInstance(caps[key], bool)
        self.assertIsInstance(report["runtime"]["resolved_command_prefix"], list)
        # secrets must stay a presence projection: no value can leak through
        for name, info in report["secrets"].items():
            self.assertEqual(set(info) - {"present", "source"}, set(), name)
            self.assertIsInstance(info["present"], bool)
        if report["status"] == "available":
            self.assertTrue(caps["ocr"])
        else:
            self.assertEqual(report["status"], "unavailable")
            self.assertFalse(caps["ocr"])
            self.assertIn("capability.any", report["blocking"])

    def test_strict_capability_gating(self):
        out = subprocess.run([sys.executable, str(SCRIPTS / "preflight.py"),
                              "--json-only", "--strict", "--capability", "ocr_local"],
                             capture_output=True, text=True, timeout=120, cwd=str(ROOT))
        self.assertIn(out.returncode, (0, 1))
        report = json.loads([ln for ln in out.stdout.splitlines()
                             if ln.strip().startswith("{")][-1])
        self.assertEqual(out.returncode, 0 if report["capabilities"]["ocr_local"] else 1)


if __name__ == "__main__":
    unittest.main()
