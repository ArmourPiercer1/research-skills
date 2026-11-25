#!/usr/bin/env python3
"""Deterministic Zotero write entry point for the ``/literature-ingest`` skill.

This is the ONLY component allowed to write to Zotero. The skill performs all
read-only checks, metadata extraction and dedup decisions, then calls this
script with structured arguments. The script:

  1. validates the source PDF and computes its SHA-256 (audit) and MD5 (Zotero
     attachment dedup),
  2. (web API) double-checks for an existing parent item by DOI / normalized
     title and reuses it instead of creating a duplicate,
  3. creates the parent item (unless reusing / ``--only-attach``),
  4. attaches the PDF as a child attachment, skipping the upload when an
     attachment with the same MD5 already hangs off the parent,
  5. prints a single strict-JSON result object to **stdout** (human logs go to
     **stderr**) matching
     ``skills/literature-ingest/schemas/import-result.schema.json``.

Credentials come from the environment ONLY (never the command line):
``ZOTERO_LIBRARY_ID``, ``ZOTERO_LIBRARY_TYPE`` (default ``user``),
``ZOTERO_API_KEY``. ``OBSIDIAN_VAULT`` is used to compute ``note_path``.
On Windows, variables missing from the process environment are recovered from
the HKCU/HKLM registry, so a Claude/VS Code session started *before* the
variables were set still resolves them without a restart (process env and a
project ``.env`` keep priority over the registry).

Exit codes: 0 ok (incl. dry-run) · 1 unexpected · 2 input/validation ·
3 missing credentials (non-dry-run) · 4 Zotero API failure.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover - dotenv is a declared dep, but stay robust
    def load_dotenv(*_a: Any, **_k: Any) -> bool:
        return False

EXIT_OK, EXIT_UNEXPECTED, EXIT_INPUT, EXIT_CREDS, EXIT_ZOTERO = 0, 1, 2, 3, 4
REQUIRED_ENV = ("ZOTERO_LIBRARY_ID", "ZOTERO_LIBRARY_TYPE", "ZOTERO_API_KEY")


def _deps_secrets_path() -> Path | None:
    """The shared dependency root's secrets file, if the root exists."""
    root = (os.environ.get("RS_DEPS_ROOT")
            or os.environ.get("RESEARCH_SKILLS_HOME")
            or "").strip()
    if not root:
        candidate = Path.home() / "research-skills-dependencies"
        if not candidate.is_dir():
            return None
        root = str(candidate)
    return Path(root) / "secrets" / ".env"

# Force UTF-8 I/O so arbitrary (incl. CJK) titles/paths survive on Windows,
# where stdout/stderr otherwise default to the ANSI code page.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except (AttributeError, ValueError):  # pragma: no cover - non-reconfigurable stream
        pass


def log(*args: Any) -> None:
    """Human-readable progress -> stderr (stdout is reserved for the JSON result)."""
    print(*args, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- #
# Environment resolution (Windows registry fallback)
# --------------------------------------------------------------------------- #
def _read_registry_env(name: str) -> str | None:
    """Best-effort read of a Windows user/machine env var straight from the registry.

    A process inherits its environment at launch, so a Claude/VS Code session
    started *before* the user set ZOTERO_*/OBSIDIAN_VAULT will not see them in
    ``os.environ`` even though they are persisted. Reading HKCU/HKLM Environment
    recovers the current value without a restart. No-op off Windows.
    """
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:  # pragma: no cover - winreg is stdlib on Windows
        return None
    for root, subkey in (
        (winreg.HKEY_CURRENT_USER, "Environment"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ):
        try:
            with winreg.OpenKey(root, subkey) as key:
                value, regtype = winreg.QueryValueEx(key, name)
        except OSError:
            continue
        if value:
            if regtype == winreg.REG_EXPAND_SZ:
                value = os.path.expandvars(value)
            return value
    return None


def hydrate_env_from_registry(names: tuple[str, ...]) -> list[str]:
    """Fill vars missing from ``os.environ`` (and any loaded ``.env``) from the
    Windows registry, so a stale process still sees freshly-set user variables.
    Process env and ``.env`` keep priority; the registry is only a fallback.
    Returns the list of names that were hydrated (for logging — never values)."""
    hydrated: list[str] = []
    for name in names:
        if not os.environ.get(name):
            value = _read_registry_env(name)
            if value:
                os.environ[name] = value
                hydrated.append(name)
    return hydrated


# --------------------------------------------------------------------------- #
# Pure helpers (no Zotero, no side effects)
# --------------------------------------------------------------------------- #
def normalize_doi(doi: str | None) -> str:
    if not doi:
        return ""
    d = doi.strip()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d, flags=re.IGNORECASE)
    d = re.sub(r"^doi:\s*", "", d, flags=re.IGNORECASE)
    return d.strip().rstrip(".").lower()


def strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )


def normalize_title(title: str | None) -> str:
    """Lowercase, collapse whitespace, drop punctuation differences; keep digits."""
    if not title:
        return ""
    t = strip_accents(title).lower()
    t = re.sub(r"[‐-―\-]", " ", t)          # all dashes -> space
    t = re.sub(r"[^\w\s]", "", t)                      # drop punctuation, keep word chars
    t = re.sub(r"\s+", " ", t).strip()
    return t


def sanitize_token(text: str) -> str:
    """Filesystem-safe ASCII token: letters and digits only."""
    return re.sub(r"[^A-Za-z0-9]", "", strip_accents(text or ""))


def parse_authors(authors_json: str | None) -> list[dict[str, str]]:
    """Accept ``[{"family","given"}]``, ``[{"lastName","firstName"}]`` or
    ``["Family, Given"]`` / ``["Given Family"]`` and normalize to family/given."""
    if not authors_json:
        return []
    data = json.loads(authors_json)  # may raise -> caller turns into input error
    if not isinstance(data, list):
        raise ValueError("--authors-json must be a JSON array")
    out: list[dict[str, str]] = []
    for entry in data:
        if isinstance(entry, dict):
            family = (entry.get("family") or entry.get("lastName") or "").strip()
            given = (entry.get("given") or entry.get("firstName") or "").strip()
            if not family and entry.get("name"):
                family = str(entry["name"]).strip()
        elif isinstance(entry, str):
            if "," in entry:
                family, _, given = entry.partition(",")
                family, given = family.strip(), given.strip()
            else:
                parts = entry.split()
                family = parts[-1] if parts else ""
                given = " ".join(parts[:-1])
        else:
            continue
        if family or given:
            out.append({"family": family, "given": given})
    return out


def gen_citekey(authors: list[dict[str, str]], year: str | None, title: str | None) -> str:
    family = sanitize_token(authors[0]["family"]).lower() if authors else "anon"
    family = family or "anon"
    yr = sanitize_token(str(year)) if year else "nd"
    yr = yr or "nd"
    words = re.findall(r"[A-Za-z0-9]+", strip_accents(title or ""))
    stop = {"a", "an", "the", "on", "of", "in", "and", "for", "to"}
    word = next((w for w in words if w.lower() not in stop), words[0] if words else "untitled")
    return f"{family}{yr}{word.capitalize()}"


def file_hashes(path: Path) -> tuple[str, str, int]:
    sha, md5, size = hashlib.sha256(), hashlib.md5(), 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            sha.update(chunk)
            md5.update(chunk)
            size += len(chunk)
    return sha.hexdigest(), md5.hexdigest(), size


def validate_pdf(pdf: Path) -> list[str]:
    errors: list[str] = []
    if not pdf.exists():
        return [f"PDF does not exist: {pdf}"]
    if not pdf.is_file():
        errors.append(f"Not a regular file: {pdf}")
    if pdf.suffix.lower() != ".pdf":
        errors.append(f"Extension is not .pdf: {pdf.name}")
    if not os.access(pdf, os.R_OK):
        errors.append(f"PDF is not readable: {pdf}")
    try:
        if pdf.is_file() and pdf.stat().st_size == 0:
            errors.append("PDF is empty (0 bytes)")
    except OSError as exc:
        errors.append(f"Cannot stat PDF: {exc}")
    return errors


def resolve_title(arg_title: str | None, pdf: Path) -> tuple[str, list[str]]:
    """Authoritative title from the skill; fall back to PDF metadata / filename."""
    warnings: list[str] = []
    if arg_title and arg_title.strip():
        return re.sub(r"\s+", " ", arg_title).strip(), warnings
    fallback = ""
    try:
        import fitz  # PyMuPDF, declared dependency

        with fitz.open(pdf) as doc:
            fallback = (doc.metadata or {}).get("title", "") or ""
    except Exception as exc:  # pragma: no cover - best effort only
        log(f"[warn] could not read embedded PDF title: {exc}")
    if fallback.strip():
        warnings.append("title not provided; used embedded PDF metadata title")
        return re.sub(r"\s+", " ", fallback).strip(), warnings
    warnings.append("title not provided and PDF has none; used filename stem")
    return pdf.stem, warnings


def compute_note_path(citekey: str, vault: str | None) -> str:
    if not vault:
        return ""
    return str(Path(vault) / "10-Literature" / f"{citekey}.md")


# --------------------------------------------------------------------------- #
# Zotero (web API) helpers
# --------------------------------------------------------------------------- #
def connect_zotero():
    from pyzotero import zotero

    return zotero.Zotero(
        os.environ["ZOTERO_LIBRARY_ID"],
        os.environ.get("ZOTERO_LIBRARY_TYPE", "user"),
        os.environ["ZOTERO_API_KEY"],
    )


def find_duplicate(zot, doi_norm: str, title_raw: str, title_norm: str):
    """Best-effort read-only dedup; returns (item_dict_or_None, reason)."""
    candidates: dict[str, dict] = {}
    queries = []
    if doi_norm:
        queries.append({"q": doi_norm, "qmode": "everything"})
    if title_raw:
        queries.append({"q": title_raw})
    for kw in queries:
        try:
            for it in zot.items(limit=25, **kw):
                candidates[it["key"]] = it
        except Exception as exc:
            log(f"[warn] dedup search failed ({kw}): {exc}")
    for it in candidates.values():
        data = it.get("data", {})
        if data.get("itemType") in ("attachment", "note"):
            continue
        if doi_norm and normalize_doi(data.get("DOI", "")) == doi_norm:
            return it, "doi"
        if title_norm and normalize_title(data.get("title", "")) == title_norm:
            return it, "title"
    return None, ""


def existing_attachment_by_md5(zot, parent_key: str, pdf_md5: str) -> str | None:
    try:
        for child in zot.children(parent_key):
            data = child.get("data", {})
            if data.get("itemType") == "attachment" and (data.get("md5") or "").lower() == pdf_md5:
                return child["key"]
    except Exception as exc:
        log(f"[warn] could not list children of {parent_key}: {exc}")
    return None


def build_parent_template(zot, args, title: str, creators_raw: list[dict[str, str]],
                          doi_norm: str) -> dict[str, Any]:
    tmpl = zot.item_template(args.item_type)
    tmpl["title"] = title
    tmpl["creators"] = [
        {"creatorType": "author", "firstName": a["given"], "lastName": a["family"]}
        for a in creators_raw
    ]
    if args.year:
        tmpl["date"] = str(args.year)
    if doi_norm and "DOI" in tmpl:
        tmpl["DOI"] = doi_norm
    if args.publication and "publicationTitle" in tmpl:
        tmpl["publicationTitle"] = args.publication
    for field, value in (("volume", args.volume), ("issue", args.issue), ("pages", args.pages)):
        if value and field in tmpl:
            tmpl[field] = value
    return tmpl


def created_key(resp: dict) -> str | None:
    try:
        return resp["successful"]["0"]["key"]
    except (KeyError, TypeError):
        pass
    try:
        return resp["success"]["0"]
    except (KeyError, TypeError):
        return None


def uploaded_attachment_key(resp: dict) -> tuple[str | None, bool]:
    """Return (attachment_key, newly_uploaded)."""
    for status, fresh in (("success", True), ("unchanged", False)):
        items = resp.get(status) or []
        if items and isinstance(items[0], dict) and items[0].get("key"):
            return items[0]["key"], fresh
    return None, False


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Import a local PDF into Zotero (deterministic write step).")
    p.add_argument("--pdf", required=True, help="Path to the source PDF (preserved, never moved/deleted).")
    p.add_argument("--title", help="Authoritative title (from the skill). Falls back to PDF metadata/filename.")
    p.add_argument("--authors-json", help='JSON array, e.g. [{"family":"Smith","given":"Jane"}].')
    p.add_argument("--year")
    p.add_argument("--doi")
    p.add_argument("--publication", help="Journal or conference name.")
    p.add_argument("--volume")
    p.add_argument("--issue")
    p.add_argument("--pages", help="Page range or article number.")
    p.add_argument("--citekey", help="Proposed/known citation key (final value may come from Zotero/BBT).")
    p.add_argument("--item-type", default="journalArticle")
    p.add_argument("--only-attach", action="store_true", help="Parent exists; only attach the PDF (needs --parent-key).")
    p.add_argument("--parent-key", help="Existing Zotero parent item key (for --only-attach).")
    p.add_argument("--sha256", help="Expected SHA-256 of the PDF; mismatch is a hard error.")
    p.add_argument("--vault", help="Obsidian vault root (else OBSIDIAN_VAULT) used to compute note_path.")
    p.add_argument("--dry-run", action="store_true", help="Validate and plan only; perform no writes.")
    return p


def main(argv: list[str]) -> int:
    # Shared dependency root first (process env still wins), then the legacy
    # per-skill / cwd .env for backwards compatibility.
    deps_env = _deps_secrets_path()
    if deps_env is not None:
        load_dotenv(dotenv_path=str(deps_env), override=False)
    load_dotenv(override=False)
    hydrated = hydrate_env_from_registry(REQUIRED_ENV + ("OBSIDIAN_VAULT", "LITERATURE_INBOX"))
    if hydrated:
        log(f"[info] resolved from Windows registry (process env was stale): {', '.join(hydrated)}")
    args = build_arg_parser().parse_args(argv)

    result: dict[str, Any] = {
        "success": False, "duplicate": False, "citekey": "", "item_key": None,
        "attachment_key": None, "note_path": "", "errors": [], "warnings": [],
        "dry_run": bool(args.dry_run), "sha256": "",
    }

    def emit(code: int) -> int:
        print(json.dumps(result, ensure_ascii=False))
        return code

    # --- input validation -------------------------------------------------- #
    pdf = Path(args.pdf).expanduser()
    pdf_errors = validate_pdf(pdf)
    if pdf_errors:
        result["errors"] = pdf_errors
        return emit(EXIT_INPUT)
    pdf = pdf.resolve()

    sha256, md5, size = file_hashes(pdf)
    result["sha256"] = sha256
    log(f"[info] PDF {pdf.name} | {size} bytes | sha256 {sha256[:12]}...")
    if args.sha256 and args.sha256.lower() != sha256:
        result["errors"].append("Provided --sha256 does not match the PDF on disk.")
        return emit(EXIT_INPUT)

    try:
        authors = parse_authors(args.authors_json)
    except (json.JSONDecodeError, ValueError) as exc:
        result["errors"].append(f"Invalid --authors-json: {exc}")
        return emit(EXIT_INPUT)
    if not authors:
        result["warnings"].append("no authors provided")

    title, title_warnings = resolve_title(args.title, pdf)
    result["warnings"].extend(title_warnings)
    doi_norm = normalize_doi(args.doi)
    title_norm = normalize_title(title)

    citekey = sanitize_token(args.citekey) if args.citekey else gen_citekey(authors, args.year, title)
    if not args.citekey:
        result["warnings"].append(f"no citekey provided; generated temporary key '{citekey}' (final = Zotero/BBT value)")
    result["citekey"] = citekey

    if args.only_attach and not args.parent_key:
        result["errors"].append("--only-attach requires --parent-key")
        return emit(EXIT_INPUT)

    vault = args.vault or os.environ.get("OBSIDIAN_VAULT")
    result["note_path"] = compute_note_path(citekey, vault)
    if not vault:
        result["warnings"].append("OBSIDIAN_VAULT not set; note_path left empty for the skill to resolve")

    # --- dry-run: plan only ------------------------------------------------ #
    if args.dry_run:
        plan = {
            "would_create_parent": not args.only_attach,
            "would_attach_pdf": True,
            "item_type": args.item_type,
            "title": title, "doi": doi_norm, "year": args.year,
            "authors": authors, "pdf_md5": md5,
        }
        creds_present = all(os.environ.get(k) for k in REQUIRED_ENV)
        if creds_present:
            try:
                dup, reason = find_duplicate(connect_zotero(), doi_norm, title, title_norm)
                if dup:
                    result["duplicate"] = True
                    result["item_key"] = dup["key"]
                    plan["would_create_parent"] = False
                    plan["matched_existing_parent"] = {"key": dup["key"], "reason": reason}
            except Exception as exc:
                result["warnings"].append(f"dry-run dedup skipped: {exc}")
        else:
            result["warnings"].append("ZOTERO_* not set; dry-run could not perform live dedup")
        result["planned"] = plan
        result["success"] = True
        log("[info] dry-run complete; no writes performed.")
        return emit(EXIT_OK)

    # --- real write: credentials required ---------------------------------- #
    missing = [k for k in REQUIRED_ENV if not os.environ.get(k)]
    if missing:
        result["errors"].append("Missing required environment variable(s): " + ", ".join(missing))
        return emit(EXIT_CREDS)

    try:
        zot = connect_zotero()
    except Exception as exc:
        result["errors"].append(f"Could not initialize Zotero client: {exc}")
        return emit(EXIT_ZOTERO)

    try:
        # 1) resolve parent (reuse on duplicate, honor --only-attach)
        if args.only_attach:
            item_key = args.parent_key  # presence validated during input checks
            log(f"[info] only-attach mode: using parent {item_key}")
        else:
            dup, reason = find_duplicate(zot, doi_norm, title, title_norm)
            if dup:
                item_key = dup["key"]
                result["duplicate"] = True
                log(f"[info] reusing existing parent {item_key} (match: {reason}); not creating a new item")
            else:
                resp = zot.create_items([build_parent_template(zot, args, title, authors, doi_norm)])
                item_key = created_key(resp)
                if not item_key:
                    result["errors"].append(f"Zotero did not return a created item key: {resp}")
                    return emit(EXIT_ZOTERO)
                log(f"[info] created parent item {item_key}")
        result["item_key"] = item_key

        # 2) attach PDF, skipping when an attachment with the same MD5 exists
        existing = existing_attachment_by_md5(zot, item_key, md5)
        if existing:
            result["attachment_key"] = existing
            result["duplicate"] = True
            result["warnings"].append("PDF with identical MD5 already attached; skipped re-upload")
            log(f"[info] attachment {existing} already holds this file; not re-uploading")
        else:
            up = zot.attachment_simple([str(pdf)], item_key)
            att_key, fresh = uploaded_attachment_key(up)
            if not att_key:
                result["errors"].append(f"PDF attachment failed: {up}")
                return emit(EXIT_ZOTERO)
            result["attachment_key"] = att_key
            log(f"[info] {'uploaded' if fresh else 'reused'} attachment {att_key}")

        result["success"] = True
        return emit(EXIT_OK)
    except Exception as exc:
        result["errors"].append(f"Zotero write failed: {exc}")
        return emit(EXIT_ZOTERO)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as exc:  # last-resort: still emit valid JSON on stdout
        print(json.dumps({
            "success": False, "duplicate": False, "citekey": "", "item_key": None,
            "attachment_key": None, "note_path": "", "errors": [f"Unexpected error: {exc}"],
            "warnings": [], "dry_run": False, "sha256": "",
        }, ensure_ascii=False))
        sys.exit(EXIT_UNEXPECTED)
