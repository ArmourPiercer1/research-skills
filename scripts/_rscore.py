"""Shared primitives for the research-skills toolchain.

Two problems this module solves:

1. **Vendor-neutral layout.**  A skill is just a directory with ``SKILL.md``.
   Different agents look for that directory in different places (``.agents``,
   ``.claude``, ``.cursor``, ``.gemini``, ``.github``).  The canonical source
   lives in ``<repo>/skills/`` and ``rs install`` projects it into whichever
   client directories the user chooses.  Nothing else in the repo needs to know
   about a specific vendor.

2. **One dependency root.**  Python environments, model weights, caches, API
   keys and install state all live under a single configurable directory
   (``~/research-skills-dependencies`` by default) instead of being scattered
   across ``~/.claude``, individual skill folders and tool-specific caches.

The module is deliberately standard-library only so it can bootstrap itself
before any virtualenv exists.  ``tomllib`` is used when available (3.11+); a
small fallback parser keeps the installer usable on 3.9/3.10.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

SCHEMA_VERSION = 1
CONFIG_FILENAME = "research-skills.toml"
AGENTS_FILENAME = "config/agents.json"
DEPS_MANIFEST = "deps.json"
INSTALL_MARKER = ".rs-install.json"

#: Environment variables understood by every entry point.
ENV_DEPS_ROOT = "RS_DEPS_ROOT"
ENV_DEPS_ROOT_LEGACY = "RESEARCH_SKILLS_HOME"
ENV_CONFIG = "RS_CONFIG"
ENV_SKILLS_ROOT = "RS_SKILLS_ROOT"
ENV_SKILL_DIR = "RS_SKILL_DIR"

DEFAULTS: Dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "paths": {
        "deps_root": "~/research-skills-dependencies",
        "skills_root": "skills",
    },
    "python": {
        "base": "",
        "prefer_uv": True,
    },
    "models": {
        "specter2": "models/specter2_base",
    },
    "install": {
        "agents": ["agents"],
        "mode": "auto",
    },
}

#: Directories never scanned for ``SKILL.md``.
SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__",
    ".venv", "venv", "env", "dist", "build",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
    ".agents", ".claude", ".cursor", ".gemini", ".copilot",
    ".idea", ".vscode",
}

_SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


# --------------------------------------------------------------------------- #
# Small utilities
# --------------------------------------------------------------------------- #

def repo_root() -> Path:
    """Return the repository root (parent of ``scripts/``)."""
    return Path(__file__).resolve().parent.parent


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def expand_path(value: str, base: Optional[Path] = None) -> Path:
    """Expand ``~`` and environment variables, then make the path absolute."""
    raw = os.path.expandvars(os.path.expanduser(str(value)))
    p = Path(raw)
    if not p.is_absolute():
        p = (base or Path.cwd()) / p
    return p.resolve()


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge ``override`` into ``base`` (returns a new dict)."""
    out: Dict[str, Any] = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def env_deps_root() -> Optional[str]:
    return (os.environ.get(ENV_DEPS_ROOT)
            or os.environ.get(ENV_DEPS_ROOT_LEGACY)
            or "").strip() or None


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 256), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# TOML: prefer stdlib, fall back to a tiny parser for 3.9/3.10
# --------------------------------------------------------------------------- #

def _strip_comment(line: str) -> str:
    in_single = in_double = False
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i]
    return line


def _split_top_level(value: str) -> List[str]:
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    in_single = in_double = False
    escaped = False
    for ch in value:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_double:
            buf.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif not in_single and not in_double:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
                continue
        buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if not value:
        return ""
    if value.startswith('"') and value.endswith('"'):
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1]
    low = value.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(p) for p in _split_top_level(inner)]
    if value.startswith("{") and value.endswith("}"):
        inner = value[1:-1].strip()
        out: Dict[str, Any] = {}
        for part in _split_top_level(inner):
            if "=" in part:
                k, v = part.split("=", 1)
                out[k.strip().strip('"').strip("'")] = _parse_scalar(v)
        return out
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def parse_toml_fallback(text: str) -> Dict[str, Any]:
    """Parse the TOML subset used by this repo's config files."""
    data: Dict[str, Any] = {}
    current: Dict[str, Any] = data
    for raw in text.splitlines():
        line = _strip_comment(raw).strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]") and not line.startswith("[["):
            table: Dict[str, Any] = data
            for key in line[1:-1].strip().split("."):
                table = table.setdefault(key.strip(), {})
            current = table
            continue
        if "=" not in line:
            raise ValueError("unsupported TOML line: {!r}".format(raw))
        key, value = line.split("=", 1)
        keys = key.strip().split(".")
        target = current
        for part in keys[:-1]:
            target = target.setdefault(part.strip(), {})
        target[keys[-1].strip()] = _parse_scalar(value)
    return data


def load_toml(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    try:
        import tomllib  # type: ignore[import-not-found]
    except ImportError:
        return parse_toml_fallback(text)
    return tomllib.loads(text)


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #

def user_config_path(deps_root: Path) -> Path:
    return deps_root / "config.toml"


def config_search_path(repo: Optional[Path] = None) -> Path:
    """The repo-level defaults file."""
    return (repo or repo_root()) / CONFIG_FILENAME


def load_config(repo: Optional[Path] = None,
                cli_overrides: Optional[Dict[str, Any]] = None
                ) -> Dict[str, Any]:
    """Load layered configuration.

    Precedence (low -> high):
      built-in defaults < ``<repo>/research-skills.toml`` <
      ``$RS_CONFIG`` or ``<deps_root>/config.toml`` (machine-wide) <
      ``RS_DEPS_ROOT`` env < explicit ``cli_overrides``.

    The deps root is needed to find the machine config, so it is resolved in a
    first pass from the repo config + env, then the machine config is loaded and
    the deps root recomputed if that file overrides it.
    """
    repo = repo or repo_root()
    cfg = deep_merge(DEFAULTS, load_toml(config_search_path(repo)))

    env_root = env_deps_root()
    if env_root:
        cfg = deep_merge(cfg, {"paths": {"deps_root": env_root}})

    explicit = os.environ.get(ENV_CONFIG, "").strip()
    first_root = expand_path(cfg["paths"]["deps_root"], repo)
    machine_cfg = Path(explicit).expanduser() if explicit else user_config_path(first_root)
    if machine_cfg.is_file():
        cfg = deep_merge(cfg, load_toml(machine_cfg))

    # The machine config may itself point at a different root; reload from there
    # once so a single config.toml can relocate everything. $RS_CONFIG stays the
    # highest-precedence file and is never re-read from the relocated root.
    if not explicit:
        second_root = expand_path(cfg["paths"]["deps_root"], repo)
        if second_root != first_root:
            alt = user_config_path(second_root)
            if alt.is_file() and alt != machine_cfg:
                cfg = deep_merge(cfg, load_toml(alt))

    if env_root:
        cfg = deep_merge(cfg, {"paths": {"deps_root": env_root}})

    if cli_overrides:
        cfg = deep_merge(cfg, cli_overrides)

    cfg.setdefault("schema_version", SCHEMA_VERSION)
    return cfg


def deps_root(cfg: Dict[str, Any], repo: Optional[Path] = None) -> Path:
    return expand_path(cfg["paths"]["deps_root"], repo or repo_root())


def skills_root(cfg: Dict[str, Any], repo: Optional[Path] = None) -> Path:
    repo = repo or repo_root()
    return expand_path(cfg["paths"]["skills_root"], repo)


def deps_layout(root: Path) -> Dict[str, Path]:
    """Canonical layout of the dependency root."""
    return {
        "root": root,
        "config": root / "config.toml",
        "bin": root / "bin",
        "state": root / "state",
        "venvs": root / "venvs",
        "models": root / "models",
        "cache": root / "cache",
        "hf_home": root / "cache" / "huggingface",
        "pip_cache": root / "cache" / "pip",
        "uv_cache": root / "cache" / "uv",
        "secrets": root / "secrets",
        "secrets_env": root / "secrets" / ".env",
        "logs": root / "logs",
        "tmp": root / "tmp",
    }


def venv_dir(root: Path, skill: str) -> Path:
    return root / "venvs" / skill


def venv_python(root: Path, skill: str) -> Path:
    if os.name == "nt":
        return venv_dir(root, skill) / "Scripts" / "python.exe"
    return venv_dir(root, skill) / "bin" / "python"


# --------------------------------------------------------------------------- #
# Agent registry
# --------------------------------------------------------------------------- #

def load_agents(repo: Optional[Path] = None) -> Dict[str, Any]:
    repo = repo or repo_root()
    path = repo / AGENTS_FILENAME
    data = read_json(path, None)
    if not data or "agents" not in data:
        raise SystemExit("缺少 agent 注册表: {}".format(path))
    return data


def resolve_agent_target(agent: str, scope: str, repo: Path,
                         project_dir: Optional[Path] = None) -> Path:
    registry = load_agents(repo)
    agents = registry["agents"]
    if agent not in agents:
        raise SystemExit(
            "未知 agent: {}（可用: {}）".format(agent, ", ".join(sorted(agents))))
    spec = agents[agent]
    if scope == "user":
        return expand_path(spec["user_dir"])
    base = project_dir or repo
    return (base / spec["project_dir"]).resolve()


def agent_notes(agent: str, repo: Optional[Path] = None) -> str:
    spec = load_agents(repo)["agents"].get(agent, {})
    return spec.get("note", "")


# --------------------------------------------------------------------------- #
# Skill discovery
# --------------------------------------------------------------------------- #

class Skill:
    __slots__ = ("name", "path", "description", "manifest")

    def __init__(self, name: str, path: Path, description: str = ""):
        self.name = name
        self.path = path
        self.description = description
        self.manifest = read_json(path / DEPS_MANIFEST, {}) or {}

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return "Skill({!r}, {!r})".format(self.name, str(self.path))


def render_table(headers: List[str], rows: List[List[str]]) -> str:
    """Plain-text table; shared by ``rs`` and ``deps`` so both look the same."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    lines = ["  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)).rstrip()]
    lines.append("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in rows:
        lines.append("  ".join(str(c).ljust(widths[i])
                               for i, c in enumerate(row)).rstrip())
    return "\n".join(lines)


def _frontmatter_description(skill_md: Path) -> str:
    try:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    if end == -1:
        return ""
    block = text[3:end]
    for line in block.splitlines():
        if line.startswith("description:"):
            value = line.split(":", 1)[1].strip()
            if value in (">", "|"):
                continue
            return value.strip('"').strip("'")
    return ""


def discover_skills(repo: Optional[Path] = None,
                    cfg: Optional[Dict[str, Any]] = None) -> List[Skill]:
    """Find every ``SKILL.md`` under the repo, excluding install projections.

    A skill's name is the basename of the directory containing ``SKILL.md`` —
    the same rule Agent Skills clients use, and the rule the repo already
    follows for its vendored subtrees.
    """
    repo = repo or repo_root()
    root_deps = deps_root(cfg or load_config(repo), repo)
    found: Dict[str, Skill] = {}
    for dirpath, dirnames, filenames in os.walk(repo):
        current = Path(dirpath)
        # prune
        dirnames[:] = [
            d for d in dirnames
            if d not in SKIP_DIRS
            and not d.startswith(".")
            and (current / d).resolve() != root_deps
        ]
        if "SKILL.md" not in filenames:
            continue
        name = current.name
        if name in found:
            raise SystemExit(
                "skill 名称冲突: {!r}\n  {}\n  {}\n"
                "请让每个 SKILL.md 的父目录名唯一。".format(
                    name, found[name].path, current))
        found[name] = Skill(name, current.resolve(),
                            _frontmatter_description(current / "SKILL.md"))
    return sorted(found.values(), key=lambda s: s.name)


def find_skill(name: str, repo: Optional[Path] = None) -> Skill:
    repo = repo or repo_root()
    for skill in discover_skills(repo, load_config(repo)):
        if skill.name == name:
            return skill
    raise SystemExit("未找到 skill: {}（先运行 `rs list`）".format(name))


# --------------------------------------------------------------------------- #
# Install / uninstall
# --------------------------------------------------------------------------- #

def _is_link_to(target: Path, source: Path) -> bool:
    try:
        if not target.exists() and not target.is_symlink():
            return False
        return target.resolve() == source.resolve()
    except OSError:
        return False


def _is_our_copy(target: Path) -> bool:
    return (target / INSTALL_MARKER).is_file()


def _make_link(source: Path, target: Path) -> str:
    """Create a directory symlink (POSIX) or junction (Windows)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        # Junctions do not need admin rights and are followed by all agents.
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(target), str(source)],
            capture_output=True, text=True)
        if proc.returncode != 0:
            raise OSError((proc.stderr or proc.stdout or "").strip()
                          or "mklink /J failed")
        return "junction"
    os.symlink(str(source), str(target), target_is_directory=True)
    return "symlink"


def _remove_target(target: Path) -> None:
    if target.is_symlink():
        target.unlink()
        return
    if os.name == "nt" and target.is_dir():
        # A junction reports as a directory but has no contents of its own.
        proc = subprocess.run(["cmd", "/c", "rmdir", str(target)],
                              capture_output=True, text=True)
        if proc.returncode == 0:
            return
    if target.is_dir():
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()


def install_skill(skill: Skill, target: Path, mode: str = "auto",
                  force: bool = False, dry_run: bool = False) -> Dict[str, Any]:
    """Project one skill into ``target``.

    ``mode`` is ``link``, ``copy`` or ``auto`` (link, falling back to copy when
    the platform/filesystem refuses).  Existing installs are reused unless
    ``force``; an unrelated directory is never deleted without ``force``.
    """
    source = skill.path
    record: Dict[str, Any] = {
        "skill": skill.name,
        "source": str(source),
        "target": str(target),
        "requested_mode": mode,
        "mode": None,
        "action": None,
    }

    if target.exists() or target.is_symlink():
        if _is_link_to(target, source):
            record.update(mode="link", action="unchanged")
            return record
        if _is_our_copy(target):
            marker = read_json(target / INSTALL_MARKER, {}) or {}
            if marker.get("source") == str(source) and not force:
                record.update(mode="copy", action="unchanged")
                return record
        if not force:
            raise SystemExit(
                "目标已存在且不是本工具安装的副本: {}\n"
                "确认可覆盖后加 --force。".format(target))
        if dry_run:
            record.update(action="would-replace")
            return record
        _remove_target(target)

    record["action"] = "would-install" if dry_run else "installed"
    if dry_run:
        record["mode"] = "link" if mode in ("link", "auto") else "copy"
        return record

    chosen = mode
    if mode in ("auto", "link"):
        try:
            record["mode"] = "link"
            _make_link(source, target)
            return record
        except OSError as exc:
            if mode == "link":
                raise SystemExit("无法创建链接 {} -> {}: {}".format(
                    target, source, exc))
            shutil.rmtree(target, ignore_errors=True)
            chosen = "copy"

    if chosen == "copy":
        shutil.copytree(str(source), str(target),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        atomic_write_json(target / INSTALL_MARKER, {
            "schema_version": SCHEMA_VERSION,
            "skill": skill.name,
            "source": str(source),
            "source_sha": sha256_file(source / "SKILL.md"),
            "installed_at": now_iso(),
        })
        record["mode"] = "copy"
        return record

    raise SystemExit("未知安装模式: {}".format(mode))


def uninstall_skill(skill_name: str, target: Path) -> bool:
    if not (target.exists() or target.is_symlink()):
        return False
    if _is_our_copy(target) or target.is_symlink():
        _remove_target(target)
        return True
    raise SystemExit(
        "拒绝删除非本工具安装的目录: {}\n"
        "如确需删除，请手工处理。".format(target))


# --------------------------------------------------------------------------- #
# Install state
# --------------------------------------------------------------------------- #

def state_path(root: Path) -> Path:
    return root / "state" / "installs.json"


def load_state(root: Path) -> Dict[str, Any]:
    return read_json(state_path(root), {
        "schema_version": SCHEMA_VERSION,
        "updated_at": None,
        "installs": {},
    }) or {"schema_version": SCHEMA_VERSION, "installs": {}}


def save_state(root: Path, state: Dict[str, Any]) -> None:
    state["schema_version"] = SCHEMA_VERSION
    state["updated_at"] = now_iso()
    atomic_write_json(state_path(root), state)


def record_install(root: Path, record: Dict[str, Any]) -> None:
    """Best-effort install ledger. A read-only deps root must not fail install."""
    state = load_state(root)
    key = record["target"]
    state.setdefault("installs", {})[key] = {
        "skill": record["skill"],
        "agent": record.get("agent", ""),
        "scope": record.get("scope", ""),
        "source": record["source"],
        "target": record["target"],
        "mode": record["mode"],
        "installed_at": now_iso(),
    }
    try:
        save_state(root, state)
    except OSError as exc:
        sys.stderr.write(
            "warning: 无法写入安装台账 {}: {}\n"
            "         （安装本身已成功；用 `rs status` 仍可检查）\n".format(
                state_path(root), exc))


# --------------------------------------------------------------------------- #
# Python / manifest helpers
# --------------------------------------------------------------------------- #

def parse_version(text: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:3]) or (0,)


def version_satisfies(version: Tuple[int, ...], spec: str) -> bool:
    """Check a small subset of PEP 440: ``>=X.Y``, ``<X.Y``, ``==X.Y``, ``~=X.Y``.

    Multiple comma-separated clauses are ANDed.  An empty spec always passes.
    """
    spec = (spec or "").strip()
    if not spec:
        return True
    for clause in spec.split(","):
        clause = clause.strip()
        if not clause:
            continue
        m = re.match(r"(>=|<=|==|!=|>|<|~=)\s*(.+)", clause)
        if not m:
            continue
        op, raw = m.group(1), m.group(2).strip()
        want = parse_version(raw)
        have = version[: len(want)]
        if op == ">=" and not have >= want:
            return False
        if op == "<=" and not have <= want:
            return False
        if op == ">" and not have > want:
            return False
        if op == "<" and not have < want:
            return False
        if op == "==" and not have == want:
            return False
        if op == "!=" and have == want:
            return False
        if op == "~=":
            # ~=3.11 means >=3.11, <4.0 (compatible release)
            if not have >= want:
                return False
            if len(want) >= 2 and not version[: len(want) - 1] == want[: len(want) - 1]:
                return False
    return True
