#!/usr/bin/env python3
"""deps — one dependency root for every research skill.

Why this exists
---------------
Skills used to install into whatever directory the running agent happened to
use: ``uv --with`` caches, the user's global site-packages, ``<skill>/models``
(which a redeploy wipes), or ``~/.claude``.  That is neither reproducible nor
portable across agents.

This CLI pins everything to one configurable root (default
``~/research-skills-dependencies``)::

    <deps_root>/
    ├─ config.toml            machine-local overrides
    ├─ bin/rs                 launcher (symlink or wrapper)
    ├─ state/installs.json    where each skill was projected
    ├─ venvs/<skill>/         one virtualenv per skill that needs packages
    ├─ models/specter2_base/  SPECTER2 weights (one copy per machine)
    ├─ cache/{huggingface,pip,uv}/
    ├─ secrets/.env           API keys (chmod 600), never inside a skill
    └─ logs/, tmp/

Usage
-----
    python scripts/rs.py deps init
    python scripts/rs.py deps status
    python scripts/rs.py deps install --all
    python scripts/rs.py deps install wos-research
    python scripts/rs.py deps model
    python scripts/rs.py deps env --shell bash
    python scripts/rs.py deps secrets check
    python scripts/rs.py run wos-research scripts/preflight.py --json-only

Resolution order for values is documented in ``design/dependencies.md``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import _rscore as core  # noqa: E402

MODEL_REQUIRED = ("config.json", "tokenizer_config.json", "vocab.txt")
MODEL_WEIGHTS = ("pytorch_model.bin", "model.safetensors")

MACHINE_CONFIG_TEMPLATE = """\
# research-skills — machine-local overrides.
# Commented keys show the defaults; uncomment only what you need.
# Repo defaults live in <repo>/research-skills.toml.

[paths]
# deps_root = "~/research-skills-dependencies"

[python]
# base = "python3.12"        # base interpreter for per-skill venvs
# prefer_uv = true

[models]
# specter2 = "models/specter2_base"

[install]
# agents = ["agents"]
# mode = "auto"
"""

ROOT_README = """\
# research-skills dependencies

Everything machine-local for the research skills lives here, so that skill
folders stay pure source and can be re-projected into any agent.

- `venvs/<skill>/` — one virtualenv per skill that declares Python packages.
- `models/specter2_base/` — SPECTER2 weights (~441 MB, downloaded once).
- `cache/` — HuggingFace / pip / uv caches (safe to delete).
- `secrets/.env` — API keys (chmod 600). Never commit; never copy into a skill.
- `state/installs.json` — where `rs install` projected each skill.
- `config.toml` — machine overrides.

Regenerate / repair with:

    python <repo>/scripts/rs.py deps init
    python <repo>/scripts/rs.py deps install --all
    python <repo>/scripts/rs.py deps doctor
"""


# --------------------------------------------------------------------------- #
# Generic helpers
# --------------------------------------------------------------------------- #

def _say(msg: str = "") -> None:
    print(msg)


def _run(cmd: List[str], env: Optional[Dict[str, str]] = None) -> int:
    proc = subprocess.run(cmd, env=env)
    return proc.returncode


def _which_python() -> str:
    return sys.executable


def _load_env_file(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not path.is_file():
        return out
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            out[key] = value
    return out


def _ensure_dirs(root: Path) -> Dict[str, Path]:
    layout = core.deps_layout(root)
    for key, path in layout.items():
        if key in ("root", "config", "secrets_env"):
            continue
        path.mkdir(parents=True, exist_ok=True)
    (root / "secrets").mkdir(parents=True, exist_ok=True)
    return layout


def _base_env(root: Path) -> Dict[str, str]:
    layout = core.deps_layout(root)
    env = dict(os.environ)
    env["RS_DEPS_ROOT"] = str(root)
    env.setdefault("HF_HOME", str(layout["hf_home"]))
    env.setdefault("HUGGINGFACE_HUB_CACHE", str(layout["hf_home"] / "hub"))
    env.setdefault("TRANSFORMERS_CACHE", str(layout["hf_home"] / "transformers"))
    env.setdefault("PIP_CACHE_DIR", str(layout["pip_cache"]))
    env.setdefault("UV_CACHE_DIR", str(layout["uv_cache"]))
    return env


def _secret_env(root: Path, skill_dir: Optional[Path] = None) -> Dict[str, str]:
    """Secrets without ever printing a value.

    Process environment wins; then ``<deps>/secrets/.env``; then a legacy
    ``<skill>/.env`` kept for backwards compatibility.
    """
    merged: Dict[str, str] = dict(os.environ)
    for path in (core.deps_layout(root)["secrets_env"],
                 (skill_dir / ".env") if skill_dir else None):
        if path is None:
            continue
        for key, value in _load_env_file(path).items():
            merged.setdefault(key, value)
    return merged


def _python_version(exe: str) -> Optional[Tuple[int, int, int]]:
    try:
        proc = subprocess.run(
            [exe, "-c",
             "import sys; print('%d.%d.%d' % sys.version_info[:3])"],
            capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    try:
        parts = [int(p) for p in proc.stdout.strip().split(".")]
    except ValueError:
        return None
    return tuple(parts)  # type: ignore[return-value]


def _find_base_python(requires: str, cfg: Dict[str, Any]) -> str:
    """Find an interpreter satisfying the manifest's version requirement."""
    candidates: List[str] = []
    configured = (cfg.get("python", {}).get("base") or "").strip()
    env_py = (os.environ.get("RS_PYTHON") or "").strip()
    for item in (env_py, configured, _which_python()):
        if item:
            candidates.append(item)
    for name in ("python3.13", "python3.12", "python3.11", "python3.10",
                 "python3", "python"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    # Interactive `uv python find` can point at a uv-managed interpreter that is
    # not on PATH. Only use versions that are already installed; the error
    # message below tells the user how to install one with uv.
    uv = shutil.which("uv")
    if uv:
        uv_env = dict(os.environ)
        try:
            uv_env.setdefault("UV_CACHE_DIR",
                              str(core.deps_layout(core.deps_root(cfg))["uv_cache"]))
        except Exception:
            pass
        for ver in ("3.12", "3.11", "3.13"):
            try:
                proc = subprocess.run([uv, "python", "find", ver],
                                      capture_output=True, text=True,
                                      timeout=20, env=uv_env)
            except (OSError, subprocess.SubprocessError):
                break
            if proc.returncode == 0 and proc.stdout.strip():
                candidates.append(proc.stdout.strip())
    seen = set()
    for exe in candidates:
        if exe in seen:
            continue
        seen.add(exe)
        ver = _python_version(exe)
        if ver and core.version_satisfies(ver, requires):
            return exe
    raise SystemExit(
        "找不到满足 Python {} 的解释器。\n"
        "  - 用 uv 装一个：uv python install 3.12\n"
        "  - 或在 <deps_root>/config.toml 里设 [python] base = \"/path/to/python3.12\"\n"
        "  - 或设环境变量 RS_PYTHON".format(requires or "(任意)"))


# --------------------------------------------------------------------------- #
# init
# --------------------------------------------------------------------------- #

def _write_launchers(root: Path, python_exe: str) -> None:
    bin_dir = core.deps_layout(root)["bin"]
    bin_dir.mkdir(parents=True, exist_ok=True)
    target = _HERE / "rs.py"
    if os.name == "nt":
        (bin_dir / "rs.cmd").write_text(
            "@echo off\r\n\"{}\" \"{}\" %*\r\n".format(python_exe, target),
            encoding="utf-8")
    else:
        launcher = bin_dir / "rs"
        launcher.write_text(
            "#!/bin/sh\nexec \"{}\" \"{}\" \"$@\"\n".format(python_exe, target),
            encoding="utf-8")
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP)


def _merge_env_templates(root: Path, skills: List[core.Skill]) -> Path:
    layout = core.deps_layout(root)
    env_path = layout["secrets_env"]
    env_path.parent.mkdir(parents=True, exist_ok=True)
    if env_path.exists():
        return env_path

    seen: set = set()
    lines = [
        "# research-skills — API keys and machine-local values.",
        "# Generated from each skill's .env.example; fill in what you need.",
        "# Never commit this file, never pass these values on a command line.",
        "",
    ]
    for skill in skills:
        example = skill.path / ".env.example"
        if not example.is_file():
            continue
        lines.append("# ---- {} ----".format(skill.name))
        for line in example.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            key = stripped.split("=", 1)[0].strip()
            if not key or key in seen:
                continue
            seen.add(key)
            lines.append("{}=".format(key))
        lines.append("")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        env_path.chmod(0o600)
    except OSError:
        pass
    return env_path


def cmd_init(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    root = core.deps_root(cfg)
    layout = _ensure_dirs(root)

    if not layout["config"].exists() or args.force:
        layout["config"].write_text(MACHINE_CONFIG_TEMPLATE, encoding="utf-8")
    if not (root / "README.md").exists() or args.force:
        (root / "README.md").write_text(ROOT_README, encoding="utf-8")

    skills = core.discover_skills(cfg=cfg)
    _write_launchers(root, _which_python())
    env_path = _merge_env_templates(root, skills)

    state = core.load_state(root)
    core.save_state(root, state)

    _say("dependency root: {}".format(root))
    for key in ("venvs", "models", "cache", "state", "bin", "logs"):
        _say("  {:<8} {}".format(key, layout[key]))
    _say("  {:<8} {}".format("secrets", env_path))
    _say("  config   {}".format(layout["config"]))
    _say("")
    _say("下一步：")
    _say("  1. 编辑 {} 填入 API key".format(env_path))
    _say("  2. python scripts/rs.py deps install --all")
    _say("  3. python scripts/rs.py deps model")
    _say("  4. python scripts/rs.py install --agents all --scope user")
    _say("")
    _say("把 {}/bin 加到 PATH 后即可用 `rs` 代替 `python scripts/rs.py`。"
         .format(root))
    return 0


# --------------------------------------------------------------------------- #
# status
# --------------------------------------------------------------------------- #

def _dir_size(path: Path) -> int:
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, name))
            except OSError:
                pass
    return total


def cmd_status(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    root = core.deps_root(cfg)
    layout = core.deps_layout(root)
    exists = root.is_dir()
    _say("deps root : {}  [{}]".format(root, "OK" if exists else "MISSING"))
    if not exists:
        _say("  -> python scripts/rs.py deps init")
        return 1

    rows: List[List[str]] = []
    for skill in core.discover_skills(cfg=cfg):
        manifest = skill.manifest or {}
        py = manifest.get("python", {})
        packages = py.get("packages", []) or []
        if manifest.get("managed") is False:
            rows.append([skill.name, "external", "-", "-"])
            continue
        venv = core.venv_dir(root, skill.name)
        venv_state = "-"
        if venv.is_dir():
            venv_state = "yes ({:.0f} MB)".format(_dir_size(venv) / 1e6)
        elif packages:
            venv_state = "missing"
        models = manifest.get("models", []) or []
        model_state = "-"
        if models:
            rel = models[0].get("path", "")
            target = root / rel
            model_state = "ok" if _model_complete(target) else "missing"
        rows.append([skill.name, str(len(packages)), venv_state, model_state])

    _say(core.render_table(["SKILL", "PKGS", "VENV", "MODEL"], rows))
    _say("")
    _say("cache    {:.0f} MB".format(_dir_size(layout["cache"]) / 1e6))
    _say("models   {:.0f} MB".format(_dir_size(layout["models"]) / 1e6))
    _say("state    {}".format(core.state_path(root)))
    return 0


# --------------------------------------------------------------------------- #
# install
# --------------------------------------------------------------------------- #

def _ensure_venv(root: Path, name: str, base: str, force: bool) -> Path:
    venv = core.venv_dir(root, name)
    py = core.venv_python(root, name)
    if py.exists() and not force:
        return py
    if force and venv.exists():
        shutil.rmtree(venv)
    _say("  creating venv: {}".format(venv))
    proc = subprocess.run([base, "-m", "venv", str(venv)])
    if proc.returncode != 0 or not py.exists():
        raise SystemExit("创建虚拟环境失败: {}".format(venv))
    return py


def _install_packages(root: Path, venv_py: Path, packages: List[str],
                      cfg: Dict[str, Any]) -> int:
    if not packages:
        return 0
    env = _base_env(root)
    uv = shutil.which("uv")
    prefer_uv = bool(cfg.get("python", {}).get("prefer_uv", True))
    if uv and prefer_uv:
        cmd = [uv, "pip", "install", "--python", str(venv_py)]
        cmd += list(packages)
    else:
        cmd = [str(venv_py), "-m", "pip", "install",
               "--disable-pip-version-check", "--no-input"]
        cmd += list(packages)
    _say("  {}".format(" ".join(cmd)))
    return _run(cmd, env=env)


def cmd_install(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    root = core.deps_root(cfg)
    if not root.is_dir():
        raise SystemExit("依赖根不存在，先运行 `rs deps init`")
    layout = _ensure_dirs(root)

    wanted = args.skills or []
    all_skills = core.discover_skills(cfg=cfg)
    if args.all or not wanted:
        targets = all_skills
    else:
        by_name = {s.name: s for s in all_skills}
        missing = [n for n in wanted if n not in by_name]
        if missing:
            raise SystemExit("未知 skill: {}".format(", ".join(missing)))
        targets = [by_name[n] for n in wanted]

    failures = 0
    for skill in targets:
        manifest = skill.manifest or {}
        py = manifest.get("python", {})
        packages = py.get("packages", []) or []
        requires = py.get("requires", "")
        if manifest.get("managed") is False:
            _say("{}: 第三方 skill，依赖由其 pyproject / README 管理（跳过）".format(skill.name))
            continue
        if not packages:
            _say("{}: 纯标准库，无需虚拟环境".format(skill.name))
            continue
        try:
            base = _find_base_python(requires, cfg)
        except SystemExit as exc:
            _say("{}: {}".format(skill.name, exc))
            failures += 1
            continue
        ver = _python_version(base)
        _say("{}: Python {} via {}".format(
            skill.name, ".".join(map(str, ver or ())), base))
        if args.dry_run:
            _say("  would install: {}".format(", ".join(packages)))
            continue
        venv_py = _ensure_venv(root, skill.name, base, args.force)
        rc = _install_packages(root, venv_py, packages, cfg)
        if rc != 0:
            _say("  安装失败 (exit {})".format(rc))
            failures += 1
            continue
        core.atomic_write_json(core.venv_dir(root, skill.name) / ".rs-deps.json", {
            "schema_version": core.SCHEMA_VERSION,
            "skill": skill.name,
            "base_python": base,
            "requires": requires,
            "packages": packages,
            "installed_at": core.now_iso(),
        })
        _say("  OK")

    if not args.dry_run:
        _say("\n完成。用 `rs run <skill> <script>` 以对应 venv 运行。")
    return 1 if failures else 0


# --------------------------------------------------------------------------- #
# model
# --------------------------------------------------------------------------- #

def _model_complete(path: Path) -> bool:
    if not path.is_dir():
        return False
    if not all((path / f).exists() for f in MODEL_REQUIRED):
        return False
    return any((path / w).exists() for w in MODEL_WEIGHTS)


def _tools_python(root: Path, cfg: Dict[str, Any]) -> Path:
    """A small venv for tooling (huggingface_hub)."""
    name = "_tools"
    py = core.venv_python(root, name)
    if py.exists():
        return py
    base = _find_base_python(">=3.9", cfg)
    _say("creating tooling venv: {}".format(core.venv_dir(root, name)))
    _ensure_venv(root, name, base, False)
    _install_packages(root, py, ["huggingface_hub"], cfg)
    return py


def cmd_model(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    root = core.deps_root(cfg)
    if not root.is_dir():
        raise SystemExit("依赖根不存在，先运行 `rs deps init`")
    rel = cfg.get("models", {}).get("specter2", "models/specter2_base")
    target = (root / rel).resolve()
    if _model_complete(target) and not args.force:
        _say("SPECTER2 已就绪: {}".format(target))
        _say("WOS_SPECTER_PATH={}".format(target))
        return 0
    if args.dry_run:
        _say("would download allenai/specter2_base -> {}".format(target))
        return 0

    target.mkdir(parents=True, exist_ok=True)
    py = _tools_python(root, cfg)
    env = _base_env(root)
    env["HF_HOME"] = str(core.deps_layout(root)["hf_home"])
    code = r"""
import sys
from huggingface_hub import snapshot_download
target = sys.argv[1]
ignore = ["*.safetensors"] if sys.argv[2] == "skip-safetensors" else None
snapshot_download(repo_id="allenai/specter2_base", local_dir=target,
                  ignore_patterns=ignore)
print("downloaded")
"""
    _say("downloading allenai/specter2_base (~441 MB) ...")
    rc = _run([str(py), "-c", code, str(target), "skip-safetensors"], env=env)
    if rc != 0:
        raise SystemExit("模型下载失败")
    if not _model_complete(target):
        # main revision may be safetensors-only; fetch everything as a fallback.
        _run([str(py), "-c", code, str(target), "all"], env=env)
    if not _model_complete(target):
        raise SystemExit("模型文件不完整: {}".format(target))
    _say("OK: {}".format(target))
    _say("WOS_SPECTER_PATH={}".format(target))
    return 0


# --------------------------------------------------------------------------- #
# env / secrets
# --------------------------------------------------------------------------- #

def _env_exports(root: Path, cfg: Dict[str, Any]) -> Dict[str, str]:
    layout = core.deps_layout(root)
    values = {
        "RS_DEPS_ROOT": str(root),
        "RS_SKILLS_ROOT": str(core.skills_root(cfg)),
        "HF_HOME": str(layout["hf_home"]),
        "HUGGINGFACE_HUB_CACHE": str(layout["hf_home"] / "hub"),
        "PIP_CACHE_DIR": str(layout["pip_cache"]),
        "UV_CACHE_DIR": str(layout["uv_cache"]),
    }
    rel = cfg.get("models", {}).get("specter2", "models/specter2_base")
    model = (root / rel).resolve()
    if _model_complete(model):
        values["WOS_SPECTER_PATH"] = str(model)
    return values


def cmd_env(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    root = core.deps_root(cfg)
    values = _env_exports(root, cfg)
    if args.shell == "json":
        print(json.dumps(values, ensure_ascii=False, indent=2))
    elif args.shell == "powershell":
        for key, value in values.items():
            print('$env:{} = "{}"'.format(key, value))
    else:
        for key, value in values.items():
            print("export {}='{}'".format(key, value))
    return 0


def cmd_secrets(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    root = core.deps_root(cfg)
    env_path = core.deps_layout(root)["secrets_env"]
    if args.action == "init":
        skills = core.discover_skills(cfg=cfg)
        path = _merge_env_templates(root, skills)
        _say("secrets file: {} (chmod 600)".format(path))
        _say("填入需要的 key；进程环境变量优先级更高。")
        return 0

    rows = []
    missing_required = 0
    for skill in core.discover_skills(cfg=cfg):
        loaded = _secret_env(root, skill.path)
        spec = (skill.manifest or {}).get("secrets", {}) or {}
        for kind, names in (("required", spec.get("required", [])),
                            ("optional", spec.get("optional", []))):
            for name in names:
                present = bool(loaded.get(name))
                if kind == "required" and not present:
                    missing_required += 1
                rows.append([skill.name, name, kind,
                             "present" if present else "missing"])
    _say(core.render_table(["SKILL", "SECRET", "KIND", "STATUS"], rows))
    _say("\nsecrets file: {}".format(env_path))
    return 1 if missing_required else 0


# --------------------------------------------------------------------------- #
# doctor
# --------------------------------------------------------------------------- #

def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    root = core.deps_root(cfg)
    problems = 0
    _say("deps root: {}".format(root))
    if not root.is_dir():
        _say("  MISSING -> python scripts/rs.py deps init")
        return 1

    for skill in core.discover_skills(cfg=cfg):
        manifest = skill.manifest or {}
        if manifest.get("managed") is False:
            _say("  SKIP {:<22} external (pyproject/MCP)".format(skill.name))
            continue
        packages = (manifest.get("python", {}) or {}).get("packages", []) or []
        issues = []
        if packages:
            py = core.venv_python(root, skill.name)
            if not py.exists():
                issues.append("venv missing")
        for model in manifest.get("models", []) or []:
            target = root / model.get("path", "")
            if not _model_complete(target):
                issues.append("model missing")
        status = "OK" if not issues else "WARN"
        if issues:
            problems += 1
        _say("  {:<4} {:<22} {}".format(status, skill.name, ", ".join(issues)))
    if problems:
        _say("\n修复: python scripts/rs.py deps install --all && "
             "python scripts/rs.py deps model")
    return 1 if problems else 0


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #

def run_command(skill_name: str, script: str, args: List[str]) -> int:
    """Run a skill script with that skill's venv and the shared env."""
    cfg = core.load_config()
    root = core.deps_root(cfg)
    skill = core.find_skill(skill_name)

    venv_py = core.venv_python(root, skill.name)
    if venv_py.exists():
        python_exe = str(venv_py)
    else:
        requires = ((skill.manifest or {}).get("python", {}) or {}).get("requires", "")
        python_exe = _find_base_python(requires, cfg)

    env = _secret_env(root, skill.path)
    for key, value in _base_env(root).items():
        env.setdefault(key, value)
    env["RS_SKILL_DIR"] = str(skill.path)
    env["RS_SKILLS_ROOT"] = str(skill.path.parent)
    env["RS_DEPS_ROOT"] = str(root)
    model = (root / cfg.get("models", {}).get("specter2", "models/specter2_base")).resolve()
    if _model_complete(model):
        env.setdefault("WOS_SPECTER_PATH", str(model))

    script_path = Path(script)
    if not script_path.is_absolute():
        candidate = skill.path / script_path
        if candidate.exists():
            script_path = candidate
    cmd = [python_exe, str(script_path)] + [a for a in args if a != "--"]
    return _run(cmd, env=env)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="deps",
        description="Manage the single research-skills dependency root.")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("init", help="创建依赖根（幂等）")
    s.add_argument("--force", action="store_true",
                   help="覆盖 config.toml / README / secrets 模板")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("status", help="查看各 skill 的依赖状态")
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("install", help="为 skill 创建 venv 并安装包")
    s.add_argument("skills", nargs="*", help="skill 名；缺省配合 --all")
    s.add_argument("--all", action="store_true", help="安装所有带 Python 依赖的 skill")
    s.add_argument("--force", action="store_true", help="重建 venv")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(func=cmd_install)

    s = sub.add_parser("model", help="下载/校验 SPECTER2 权重")
    s.add_argument("--force", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(func=cmd_model)

    s = sub.add_parser("env", help="打印环境变量导出")
    s.add_argument("--shell", choices=["bash", "powershell", "json"], default="bash")
    s.set_defaults(func=cmd_env)

    s = sub.add_parser("secrets", help="密钥模板与状态（不打印值）")
    s.add_argument("action", choices=["init", "check"], nargs="?", default="check")
    s.set_defaults(func=cmd_secrets)

    s = sub.add_parser("doctor", help="依赖自检")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("run", help="在 skill 环境中运行脚本")
    s.add_argument("skill")
    s.add_argument("script")
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.set_defaults(func=lambda a: run_command(a.skill, a.script, a.args))
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args) or 0
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - top-level guard
        print("deps: error: {}".format(exc), file=sys.stderr)
        if os.environ.get("RS_DEBUG"):
            raise
        return 2


if __name__ == "__main__":
    sys.exit(main())
