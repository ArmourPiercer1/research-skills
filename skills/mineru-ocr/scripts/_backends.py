#!/usr/bin/env python3
"""_backends.py - run a catalogue provider's CLI and normalise its output.

The catalogue (catalog.json) declares, per provider, a command template and an
output strategy:

    native : the tool writes exactly `{md}`            (e.g. mineru-kit -o out.md)
    glob   : the tool decides the filename, we find it (e.g. paddleocr --save_path)

Everything here is a thin adapter: we never re-implement inference and never
import a model library. If the executable is missing we raise MissingBinary so
the caller can print an install hint instead of a stack trace.

Normalisation guarantee: afterwards the Markdown sits at
`<output_dir>/<md_name>` and any `images/` the tool produced sits next to it, so
relative image links inside the Markdown keep resolving.
"""

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


class MissingBinary(RuntimeError):
    """The provider's CLI is not installed / not discoverable."""


class BackendFailed(RuntimeError):
    """The provider's CLI ran but did not produce a Markdown file."""


def expand(command, input_path, md_path=None, dir_path=None):
    out = []
    for part in command:
        part = part.replace("{input}", input_path)
        if md_path is not None:
            part = part.replace("{md}", md_path)
        if dir_path is not None:
            part = part.replace("{dir}", dir_path)
        out.append(part)
    return out


def resolve_executable(name, binaries=None):
    if binaries and name in binaries:
        return binaries[name]
    found = shutil.which(name)
    if found:
        return found
    raise MissingBinary(name)


def _snapshot_md(root):
    """(abs_path, mtime) of every Markdown already under root before we run."""
    seen = set()
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            if fn.lower().endswith(".md"):
                full = os.path.abspath(os.path.join(dirpath, fn))
                try:
                    seen.add((full, os.path.getmtime(full)))
                except OSError:
                    continue
    return seen


def _newest_markdown(root, before):
    """Newest Markdown the tool created (ignoring files that predate the run)."""
    candidates = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for fn in filenames:
            if not fn.lower().endswith(".md"):
                continue
            full = os.path.abspath(os.path.join(dirpath, fn))
            try:
                mtime = os.path.getmtime(full)
            except OSError:
                continue
            if (full, mtime) in before:
                continue
            depth = full.count(os.sep)
            candidates.append((mtime, -depth, full))
    if not candidates:
        return None
    candidates.sort(reverse=True)   # newest first, then shallowest
    return candidates[0][2]


def _adopt_assets(found_md, output_dir):
    """Move a sibling `images/` next to the Markdown we are about to relocate."""
    src_dir = os.path.dirname(found_md)
    if os.path.abspath(src_dir) == os.path.abspath(output_dir):
        return
    for asset in ("images", "figures"):
        src = os.path.join(src_dir, asset)
        dst = os.path.join(output_dir, asset)
        if not os.path.isdir(src):
            continue
        if not os.path.exists(dst):
            shutil.move(src, dst)
        else:
            print("[OCR] 提示: {} 里已有 {}，未合并 {}".format(
                output_dir, asset, src))


def run(provider, input_path, output_dir, md_name, binaries=None,
        dry_run=False, timeout=3600, echo=True):
    """Execute one cli provider. Returns a result dict with `md_path`.

    Raises MissingBinary when the tool is absent, BackendFailed when it exited
    non-zero or produced no Markdown.
    """
    invoke = provider.get("invoke") or {}
    strategy = invoke.get("strategy", "native")
    command = invoke.get("command") or []
    if not command:
        raise BackendFailed("provider '{}' has no command template".format(provider.get("id")))

    os.makedirs(output_dir, exist_ok=True)
    output_dir = os.path.abspath(output_dir)
    md_path = os.path.abspath(os.path.join(output_dir, md_name))

    argv = expand(command, os.path.abspath(input_path), md_path=md_path, dir_path=output_dir)
    if dry_run:
        try:
            argv[0] = resolve_executable(argv[0], binaries)
        except MissingBinary:
            pass          # preview is still useful before installing anything
        return {"argv": argv, "md_path": md_path, "dry_run": True}

    argv[0] = resolve_executable(argv[0], binaries)

    if echo:
        print("[OCR] 后端 {}: {}".format(provider["id"], " ".join(argv)))

    before = _snapshot_md(output_dir)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise BackendFailed("{} 超过 {} 秒未完成（可用 --run-timeout 放宽）".format(
            provider["id"], timeout))

    stdout = proc.stdout or ""
    stderr = proc.stderr or ""

    found = None
    if strategy == "native" and os.path.isfile(md_path):
        # native means the tool was told exactly where to write: trust it
        found = md_path
    if found is None:
        found = _newest_markdown(output_dir, before)

    if proc.returncode != 0 or not found:
        tail = (stdout + "\n" + stderr).strip().splitlines()[-25:]
        raise BackendFailed(
            "{} 退出码 {}，{}。命令: {}\n{}".format(
                provider["id"], proc.returncode,
                "未找到任何 Markdown 输出" if not found else "输出可用",
                " ".join(argv), "\n".join(tail)))

    if os.path.abspath(found) != md_path:
        _adopt_assets(found, output_dir)
        if os.path.exists(md_path):
            os.remove(md_path)
        shutil.move(found, md_path)

    return {"argv": argv, "md_path": md_path, "stdout": stdout[-4000:],
            "stderr": stderr[-4000:]}
