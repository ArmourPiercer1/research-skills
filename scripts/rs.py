#!/usr/bin/env python3
"""rs — install research skills into any agent, and manage their dependencies.

The repository keeps skills once, in ``skills/`` (plus two vendored subtrees).
This CLI projects them into the directory each agent actually reads:

    .agents/skills   vendor-neutral (Codex, Cursor, Gemini CLI, VS Code)
    .claude/skills   Claude Code
    .cursor/skills   Cursor
    .github/skills   GitHub Copilot / VS Code
    .gemini/skills   Gemini CLI

It also owns the single dependency root (``~/research-skills-dependencies``
by default): venvs, models, caches, secrets and install state.

Usage
-----
    python scripts/rs.py list
    python scripts/rs.py path <skill>
    python scripts/rs.py install --agents all --scope user
    python scripts/rs.py install --agents claude --scope project
    python scripts/rs.py status
    python scripts/rs.py doctor
    python scripts/rs.py deps init
    python scripts/rs.py deps install wos-research
    python scripts/rs.py deps model
    python scripts/rs.py run <skill> <script.py> [args...]

Exit codes: 0 success, 1 check failed, 2 usage/internal error.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import _rscore as core  # noqa: E402


# --------------------------------------------------------------------------- #
# Rendering helpers
# --------------------------------------------------------------------------- #

def _parse_csv(value: str) -> List[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _selected_agents(cfg: Dict[str, Any], raw: str) -> List[str]:
    registry = core.load_agents()["agents"]
    if raw.strip().lower() == "all":
        return sorted(registry)
    names = _parse_csv(raw)
    return names or list(cfg.get("install", {}).get("agents", ["agents"]))


def _selected_skills(raw: str) -> List[core.Skill]:
    all_skills = core.discover_skills()
    if not raw or raw.strip().lower() == "all":
        return all_skills
    wanted = set(_parse_csv(raw))
    chosen = [s for s in all_skills if s.name in wanted]
    missing = wanted - {s.name for s in chosen}
    if missing:
        raise SystemExit("未知 skill: {}".format(", ".join(sorted(missing))))
    return chosen


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def cmd_list(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    skills = core.discover_skills(cfg=cfg)
    if args.json:
        print(json.dumps([{
            "name": s.name,
            "path": str(s.path),
            "description": s.description,
            "dependencies": bool(s.manifest),
        } for s in skills], ensure_ascii=False, indent=2))
        return 0
    rows = []
    for s in skills:
        deps = s.manifest.get("python", {}).get("packages", []) if s.manifest else []
        extras = []
        if s.manifest and s.manifest.get("managed") is False:
            extras.append("external")
        if deps:
            extras.append("py:{}".format(len(deps)))
        if s.manifest.get("models"):
            extras.append("model")
        rows.append([s.name, str(s.path.relative_to(core.repo_root())),
                     ",".join(extras) or "-"])
    print(core.render_table(["SKILL", "PATH", "DEPS"], rows))
    print("\n共 {} 个 skill。用 `rs path <name>` 取绝对路径。".format(len(skills)))
    return 0


def cmd_path(args: argparse.Namespace) -> int:
    print(core.find_skill(args.skill).path)
    return 0


def cmd_root(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    print(core.skills_root(cfg))
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    repo = core.repo_root()
    cfg = core.load_config()
    root = core.deps_root(cfg)
    skills = _selected_skills(args.skills)
    agents = _selected_agents(cfg, args.agents)
    mode = args.mode or cfg.get("install", {}).get("mode", "auto")
    if mode not in ("auto", "link", "copy"):
        raise SystemExit("--mode 只能是 auto|link|copy")

    plan = []
    seen_targets: Dict[Path, str] = {}
    root_agents: Dict[Path, str] = {}
    for agent in agents:
        target_root = core.resolve_agent_target(
            agent, args.scope, repo,
            Path(args.project_dir).resolve() if args.project_dir else None)
        root_agents.setdefault(target_root, agent)
        for skill in skills:
            target = target_root / skill.name
            if target in seen_targets:
                continue  # codex/agents resolve to the same tree
            seen_targets[target] = agent
            plan.append((agent, skill, target))

    if not plan:
        raise SystemExit("没有可安装的 skill/agent 组合")

    results = []
    for agent, skill, target in plan:
        record = core.install_skill(skill, target, mode=mode,
                                    force=args.force, dry_run=args.dry_run)
        record["agent"] = agent
        record["scope"] = args.scope
        results.append(record)
        if not args.dry_run:
            core.record_install(root, record)

    # `skills/shared/` is a support directory (no SKILL.md): schemas + the
    # canonical preflight contract. Project it as a sibling so relative links
    # like ../shared/references/preflight-contract.md keep working after install.
    shared_src = repo / "skills" / "shared"
    if shared_src.is_dir():
        support_skill = core.Skill("shared", shared_src.resolve())
        for target_root, agent in sorted(root_agents.items()):
            record = core.install_skill(support_skill, target_root / "shared",
                                        mode=mode, force=args.force,
                                        dry_run=args.dry_run)
            record["agent"] = agent
            record["scope"] = args.scope
            results.append(record)
            if not args.dry_run:
                core.record_install(root, record)

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    rows = [[r["agent"], r["skill"], r["mode"] or "-", r["action"],
             str(r["target"])] for r in results]
    print(core.render_table(["AGENT", "SKILL", "MODE", "ACTION", "TARGET"], rows))
    changed = sum(1 for r in results
                  if r["action"] in ("installed", "would-install",
                                     "would-replace"))
    unchanged = sum(1 for r in results if r["action"] == "unchanged")
    if args.dry_run:
        summary = "{} would install or replace, {} unchanged."
    else:
        summary = "{} installed, {} unchanged."
    print("\n" + summary.format(changed, unchanged))
    if args.dry_run:
        print("dry-run：未写文件。去掉 --dry-run 才会真正安装。")
    return 0


def cmd_uninstall(args: argparse.Namespace) -> int:
    repo = core.repo_root()
    cfg = core.load_config()
    root = core.deps_root(cfg)
    skills = _selected_skills(args.skills)
    agents = _selected_agents(cfg, args.agents)
    removed = 0
    for agent in agents:
        target_root = core.resolve_agent_target(
            agent, args.scope, repo,
            Path(args.project_dir).resolve() if args.project_dir else None)
        for skill in skills:
            target = target_root / skill.name
            if core.uninstall_skill(skill.name, target):
                removed += 1
                print("removed  {}".format(target))
        if args.skills.strip().lower() == "all":
            support = target_root / "shared"
            if core.uninstall_skill("shared", support):
                removed += 1
                print("removed  {}".format(support))
    state = core.load_state(root)
    state["installs"] = {
        k: v for k, v in state.get("installs", {}).items()
        if Path(k).exists()
    }
    core.save_state(root, state)
    print("\n{} removed.".format(removed))
    return 0


def _describe_install(target: Path, source: Path) -> str:
    if not (target.exists() or target.is_symlink()):
        return "missing"
    try:
        if target.resolve() == source.resolve():
            return "link"
    except OSError:
        pass
    marker = core.read_json(target / core.INSTALL_MARKER, {}) or {}
    if marker:
        if marker.get("source") != str(source):
            return "copy(other-source)"
        if marker.get("source_sha") and marker["source_sha"] != \
                core.sha256_file(source / "SKILL.md"):
            return "copy(stale)"
        return "copy"
    return "foreign"


def cmd_status(args: argparse.Namespace) -> int:
    repo = core.repo_root()
    cfg = core.load_config()
    root = core.deps_root(cfg)
    skills = _selected_skills(args.skills)
    registry = core.load_agents()["agents"]
    agents = _selected_agents(cfg, args.agents)

    rows = []
    problems = 0
    for agent in agents:
        for scope in (["user", "project"] if args.scope == "all" else [args.scope]):
            target_root = core.resolve_agent_target(
                agent, scope, repo,
                Path(args.project_dir).resolve() if args.project_dir else None)
            for skill in skills:
                target = target_root / skill.name
                status = _describe_install(target, skill.path)
                if status not in ("link", "copy"):
                    problems += 1
                rows.append([agent, scope, skill.name, status, str(target_root)])

    print(core.render_table(["AGENT", "SCOPE", "SKILL", "STATUS", "ROOT"], rows))
    print("\nstate file: {}".format(core.state_path(root)))
    print("deps root : {}".format(root))
    if problems:
        print("\n{} 个目标未安装。运行 `rs install --agents ... --scope ...`。".format(problems))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = core.load_config()
    repo = core.repo_root()
    root = core.deps_root(cfg)
    layout = core.deps_layout(root)
    checks = []

    def check(name: str, ok: bool, detail: str = "", hint: str = "") -> None:
        checks.append((name, ok, detail, hint))

    check("repo", (repo / "skills").is_dir(), str(repo / "skills"))
    check("config", (repo / core.CONFIG_FILENAME).is_file(),
          str(repo / core.CONFIG_FILENAME))
    check("agent registry", (repo / core.AGENTS_FILENAME).is_file(),
          str(repo / core.AGENTS_FILENAME))
    try:
        skills = core.discover_skills(repo, cfg)
        check("skill discovery", bool(skills), "{} skills".format(len(skills)))
    except SystemExit as exc:
        check("skill discovery", False, str(exc))
        skills = []
    check("deps root", root.is_dir(), str(root),
          "运行 `rs deps init`")
    check("secrets file", layout["secrets_env"].is_file(),
          str(layout["secrets_env"]), "运行 `rs deps init`")
    check("python", sys.version_info >= (3, 9),
          "{}.{}".format(sys.version_info[0], sys.version_info[1]),
          "需要 Python 3.9+（3.11+ 可直接读 TOML）")
    check("uv (optional)", shutil.which("uv") is not None,
          shutil.which("uv") or "not found")

    for name, ok, detail, hint in checks:
        mark = "OK  " if ok else "WARN"
        line = "{}  {}".format(mark, name)
        if detail:
            line += "  " + detail
        print(line)
        if not ok and hint:
            print("      -> " + hint)

    print("\ndeps root : {}".format(root))
    print("skills    : {}".format(core.skills_root(cfg)))
    required = list(checks[:4]) + [c for c in checks if c[0] == "deps root"]
    return 0 if all(ok for _n, ok, _d, _h in required) else 1


def cmd_deps(args: argparse.Namespace) -> int:
    import deps  # noqa: WPS433 - local import keeps rs.py bootstrap light
    return deps.main(args.deps_argv)


def cmd_run(args: argparse.Namespace) -> int:
    import deps
    return deps.run_command(args.skill, args.script, args.args)


# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="rs",
        description="Install research skills into any agent and manage the "
                    "shared dependency root.")
    p.add_argument("--json", action="store_true", help="机器可读输出")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("list", help="列出所有 skill")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("path", help="打印某个 skill 的绝对路径")
    s.add_argument("skill")
    s.set_defaults(func=cmd_path)

    s = sub.add_parser("root", help="打印 skills 根目录")
    s.set_defaults(func=cmd_root)

    s = sub.add_parser("install", help="安装 skill 到 agent 目录")
    s.add_argument("--agents", default="",
                   help="逗号分隔或 all：agents,claude,codex,cursor,copilot,gemini")
    s.add_argument("--scope", choices=["user", "project"], default="user")
    s.add_argument("--project-dir", help="project scope 的基准目录（默认仓库根）")
    s.add_argument("--skills", default="all", help="逗号分隔或 all")
    s.add_argument("--mode", choices=["auto", "link", "copy"])
    s.add_argument("--force", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(func=cmd_install)

    s = sub.add_parser("uninstall", help="移除本工具安装的投影")
    s.add_argument("--agents", default="")
    s.add_argument("--scope", choices=["user", "project"], default="user")
    s.add_argument("--project-dir")
    s.add_argument("--skills", default="all")
    s.set_defaults(func=cmd_uninstall)

    s = sub.add_parser("status", help="检查安装状态")
    s.add_argument("--agents", default="")
    s.add_argument("--scope", choices=["user", "project", "all"], default="all")
    s.add_argument("--project-dir", help="project scope 的基准目录（默认仓库根）")
    s.add_argument("--skills", default="all")
    s.set_defaults(func=cmd_status)

    s = sub.add_parser("doctor", help="环境自检")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("deps", help="依赖根管理（init/install/model/env/...）")
    s.add_argument("deps_argv", nargs=argparse.REMAINDER)
    s.set_defaults(func=cmd_deps)

    s = sub.add_parser("run", help="在 skill 的 venv 与依赖环境中运行脚本")
    s.add_argument("skill")
    s.add_argument("script")
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.set_defaults(func=cmd_run)
    return p


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args) or 0
    except SystemExit:
        raise
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # pragma: no cover - top-level guard
        print("rs: error: {}".format(exc), file=sys.stderr)
        if os.environ.get("RS_DEBUG"):
            raise
        return 2


if __name__ == "__main__":
    sys.exit(main())
