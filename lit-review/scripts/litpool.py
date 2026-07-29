#!/usr/bin/env python3
"""litpool.py — deterministic candidate pool for the lit-review skill.

The pool is the anti-hallucination backbone: it holds ONLY records that were
actually retrieved by a search/snowball tool (each with a real DOI/URL). Every
citation in the final review must resolve to an *included* entry here, or `check`
fails. The skill orchestrates; this script owns the deterministic bookkeeping:
dedup, provenance, screening tags, acquisition status, matrix/list export, and
citation verification.

Pure standard library — no third-party deps. Run portably with:
    uv run --no-project python litpool.py <command> [args]

Pool file defaults to ./pool.json (override with --pool PATH). All writes are
UTF-8; stdout is reconfigured to UTF-8 so non-ASCII output does not crash a gbk
console on Windows.

Commands (see `litpool.py <command> -h`):
    init        create a pool with topic + optional protocol
    add         add one entry (flags) or many (--json); dedup + provenance
    tag         set relevance / quality / one-word exclusion reason
    setpath     record acquisition status + pdf/ocr paths
    setcell     fill one concept-matrix cell (claim + source quote + locator)
    ingest      apply per-paper extraction sidecars to the pool (single writer)
    matrix      export the concept matrix (Markdown table)
    readinglist export an annotated reading list (Markdown)
    unacquired  export included-but-unacquired papers + reasons + manual hints
    check       verify every [@id] citation resolves to an included entry
                (with --require-fulltext: also that its full text was acquired)
    stats       coverage per sub-question + counts (saturation signal)
    list        list entries (optionally filtered)
"""

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone

try:  # keep non-ASCII output alive on a legacy Windows console
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

RELEVANCE = ("unscreened", "maybe", "included", "excluded")
QUALITY = ("", "high", "med", "low")
ACQUISITION = ("pending", "acquired", "failed", "abstract-only")
VIA = ("query", "seed", "backward", "forward", "similar", "manual", "wos")


# --------------------------------------------------------------------------- #
# normalization / identity
# --------------------------------------------------------------------------- #
def norm_doi(doi):
    if not doi:
        return ""
    d = doi.strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d.strip()


def norm_arxiv(a):
    if not a:
        return ""
    a = a.strip().lower()
    a = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", a)
    a = re.sub(r"^arxiv:\s*", "", a)
    a = re.sub(r"v\d+$", "", a)  # drop version suffix
    return a.strip()


def norm_title(t):
    if not t:
        return ""
    t = unicodedata.normalize("NFKC", t).lower()
    t = re.sub(r"[^a-z0-9一-鿿]+", " ", t)  # keep alnum + CJK
    return re.sub(r"\s+", " ", t).strip()


def slugify_id(authors, year):
    fam = "anon"
    if authors:
        first = authors[0]
        # accept "Family, Given" or "Given Family" or a bare token
        if "," in first:
            fam = first.split(",")[0]
        else:
            fam = first.split()[-1] if first.split() else first
    fam = unicodedata.normalize("NFKD", fam).encode("ascii", "ignore").decode()
    fam = re.sub(r"[^A-Za-z0-9]", "", fam).lower() or "anon"
    return "{}{}".format(fam, year or "nd")


# --------------------------------------------------------------------------- #
# pool io
# --------------------------------------------------------------------------- #
def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_pool(path):
    if not os.path.exists(path):
        sys.exit("error: pool not found at {} — run `init` first".format(path))
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_pool(path, pool):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(pool, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def find_entry(pool, id_):
    for e in pool["entries"]:
        if e["id"] == id_:
            return e
    return None


def match_existing(pool, doi, arxiv, title):
    """Return an existing entry that is the same work, else None."""
    ndoi, narx, ntit = norm_doi(doi), norm_arxiv(arxiv), norm_title(title)
    for e in pool["entries"]:
        if ndoi and norm_doi(e.get("doi")) == ndoi:
            return e
        if narx and norm_arxiv(e.get("arxiv")) == narx:
            return e
        if ntit and norm_title(e.get("title")) == ntit:
            return e
    return None


def unique_id(pool, base):
    if not find_entry(pool, base):
        return base
    for suffix in "abcdefghijklmnopqrstuvwxyz":
        cand = base + suffix
        if not find_entry(pool, cand):
            return cand
    n = 2
    while find_entry(pool, "{}{}".format(base, n)):
        n += 1
    return "{}{}".format(base, n)


def new_entry(pool, rec, via, detail):
    eid = unique_id(pool, slugify_id(rec.get("authors") or [], rec.get("year")))
    entry = {
        "id": eid,
        "title": rec.get("title", "").strip(),
        "authors": rec.get("authors") or [],
        "year": rec.get("year"),
        "venue": rec.get("venue", ""),
        "doi": rec.get("doi", ""),
        "arxiv": rec.get("arxiv", ""),
        "url": rec.get("url", ""),
        "abstract": rec.get("abstract", ""),
        "summary": rec.get("summary", ""),
        "sub_questions": list(rec.get("sub_questions") or []),
        "provenance": [{"via": via, "detail": detail}],
        "relevance": "unscreened",
        "exclusion_reason": "",
        "quality": "",
        "acquisition": "pending",
        "acq_reason": "",
        "pdf_path": "",
        "ocr_path": "",
        "concepts": {},
    }
    pool["entries"].append(entry)
    return entry


def merge_into(entry, rec, via, detail):
    """Fold a duplicate hit into an existing entry (new provenance, fill gaps)."""
    if not any(p["via"] == via and p["detail"] == detail for p in entry["provenance"]):
        entry["provenance"].append({"via": via, "detail": detail})
    for sq in rec.get("sub_questions") or []:
        if sq not in entry["sub_questions"]:
            entry["sub_questions"].append(sq)
    for field in ("doi", "arxiv", "url", "venue", "abstract"):
        if not entry.get(field) and rec.get(field):
            entry[field] = rec[field]


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #
def cmd_init(args):
    if os.path.exists(args.pool) and not args.force:
        sys.exit("error: {} exists — use --force to overwrite".format(args.pool))
    protocol = {}
    if args.protocol_json:
        protocol = json.loads(read_maybe_stdin(args.protocol_json))
    pool = {
        "meta": {
            "topic": args.topic or "",
            "created": now_iso(),
            "protocol": protocol,
        },
        "entries": [],
    }
    save_pool(args.pool, pool)
    print("initialized pool at {} (topic: {})".format(args.pool, args.topic or "—"))


def read_maybe_stdin(val):
    if val == "-":
        return sys.stdin.read()
    if os.path.exists(val):
        with open(val, "r", encoding="utf-8") as fh:
            return fh.read()
    return val  # treat as inline JSON string


def _add_one(pool, rec, via, detail):
    existing = match_existing(pool, rec.get("doi"), rec.get("arxiv"), rec.get("title"))
    if existing:
        merge_into(existing, rec, via, detail)
        return ("merged", existing["id"])
    entry = new_entry(pool, rec, via, detail)
    return ("new", entry["id"])


def cmd_add(args):
    pool = load_pool(args.pool)
    records = []
    if args.json:
        data = json.loads(read_maybe_stdin(args.json))
        records = data if isinstance(data, list) else [data]
    else:
        if not args.title:
            sys.exit("error: provide --title (single) or --json (batch)")
        records = [{
            "title": args.title,
            "authors": args.authors.split(";") if args.authors else [],
            "year": args.year,
            "venue": args.venue or "",
            "doi": args.doi or "",
            "arxiv": args.arxiv or "",
            "url": args.url or "",
            "abstract": args.abstract or "",
            "sub_questions": args.subq.split(";") if args.subq else [],
        }]
    new_n = merged_n = 0
    ids = []
    for rec in records:
        status, eid = _add_one(pool, rec, args.via, args.detail or "")
        ids.append(eid)
        if status == "new":
            new_n += 1
        else:
            merged_n += 1
    save_pool(args.pool, pool)
    # new-vs-duplicate counts ARE the saturation signal for a snowball round
    print("added: {} new, {} merged (duplicates) | ids: {}".format(
        new_n, merged_n, ", ".join(ids)))


def cmd_tag(args):
    pool = load_pool(args.pool)
    e = find_entry(pool, args.id) or sys.exit("error: no entry {}".format(args.id))
    if args.relevance:
        if args.relevance not in RELEVANCE:
            sys.exit("error: relevance must be one of {}".format(RELEVANCE))
        e["relevance"] = args.relevance
    if args.quality is not None:
        if args.quality not in QUALITY:
            sys.exit("error: quality must be one of {}".format(QUALITY))
        e["quality"] = args.quality
    if args.reason is not None:
        e["exclusion_reason"] = args.reason
    save_pool(args.pool, pool)
    print("{}: relevance={} quality={} reason={}".format(
        e["id"], e["relevance"], e["quality"] or "—", e["exclusion_reason"] or "—"))


def cmd_setpath(args):
    pool = load_pool(args.pool)
    e = find_entry(pool, args.id) or sys.exit("error: no entry {}".format(args.id))
    if args.status:
        if args.status not in ACQUISITION:
            sys.exit("error: status must be one of {}".format(ACQUISITION))
        e["acquisition"] = args.status
    if args.pdf is not None:
        e["pdf_path"] = args.pdf
    if args.ocr is not None:
        e["ocr_path"] = args.ocr
    if args.reason is not None:
        e["acq_reason"] = args.reason
    save_pool(args.pool, pool)
    print("{}: acquisition={} pdf={} ocr={} reason={}".format(
        e["id"], e["acquisition"], e["pdf_path"] or "—",
        e["ocr_path"] or "—", e["acq_reason"] or "—"))


def cmd_setcell(args):
    pool = load_pool(args.pool)
    e = find_entry(pool, args.id) or sys.exit("error: no entry {}".format(args.id))
    e["concepts"][args.concept] = {
        "claim": args.claim,
        "quote": args.quote or "",
        "locator": args.locator or "",
    }
    save_pool(args.pool, pool)
    print("{}: concept[{}] set (locator: {})".format(
        e["id"], args.concept, args.locator or "—"))


def _included(pool):
    return [e for e in pool["entries"] if e["relevance"] == "included"]


def _cite(e):
    fam = "anon"
    if e["authors"]:
        first = e["authors"][0]
        fam = first.split(",")[0] if "," in first else (
            first.split()[-1] if first.split() else first)
    return "{} ({})".format(fam, e.get("year") or "n.d.")


def _load_sidecars(args):
    """Return a list of (label, obj_or_None, read_err_or_None)."""
    if args.json:
        data = json.loads(read_maybe_stdin(args.json))
        recs = data if isinstance(data, list) else [data]
        return [("--json[{}]".format(i), r, None) for i, r in enumerate(recs)]
    d = args.dir or os.path.join(os.path.dirname(os.path.abspath(args.pool)), "extract")
    if not os.path.isdir(d):
        sys.exit("error: extraction dir not found: {}".format(d))
    items = []
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(d, name), "r", encoding="utf-8") as fh:
                items.append((name, json.load(fh), None))
        except (json.JSONDecodeError, OSError) as ex:
            items.append((name, None, "invalid JSON: {}".format(ex)))
    return items


def _validate_ext(obj):
    """Return an error string if the extraction sidecar is malformed, else None."""
    if not isinstance(obj, dict):
        return "not a JSON object"
    if not (obj.get("id") or "").strip():
        return "missing 'id'"
    if obj.get("acquisition") not in ACQUISITION:
        return "bad/missing acquisition (must be one of {})".format(ACQUISITION)
    concepts = obj.get("concepts", {})
    if not isinstance(concepts, dict):
        return "'concepts' must be an object"
    for cn, cell in concepts.items():
        if not isinstance(cell, dict):
            return "concept[{}] not an object".format(cn)
        if not (cell.get("claim") or "").strip():
            return "concept[{}] missing non-empty 'claim'".format(cn)
    return None


def _apply_ext(entry, obj):
    """Apply one validated sidecar to an entry (key-merge cells). Returns #cells."""
    entry["acquisition"] = obj["acquisition"]
    for f in ("acq_reason", "pdf_path", "ocr_path", "summary"):
        if obj.get(f) is not None:
            entry[f] = obj[f]
    entry.setdefault("concepts", {})
    n = 0
    for cn, cell in obj.get("concepts", {}).items():
        entry["concepts"][cn] = {
            "claim": cell["claim"],
            "quote": cell.get("quote", "") or "",
            "locator": cell.get("locator", "") or "",
        }
        n += 1
    return n


def cmd_ingest(args):
    """Single-writer reducer: fold per-paper extraction sidecars into the pool.

    Run ONCE by the orchestrator after the per-paper sub-agents finish. Reads
    <wd>/extract/*.json (or --json), validates each, and applies acquisition +
    paths + summary + concept cells in one load->apply-many->save pass. Idempotent.
    """
    pool = load_pool(args.pool)
    applied, skipped, malformed, warned = [], [], [], []
    items = _load_sidecars(args)
    for label, obj, read_err in items:
        if read_err:
            malformed.append((label, read_err))
            continue
        err = _validate_ext(obj)
        if err:
            malformed.append((label, err))
            continue
        entry = find_entry(pool, obj["id"])
        if entry is None:
            skipped.append((obj["id"], "no pool entry"))
            continue
        if obj.get("concepts") and obj["acquisition"] != "acquired":
            warned.append((obj["id"], "{} cell(s) but acquisition={}".format(
                len(obj["concepts"]), obj["acquisition"])))
        applied.append((obj["id"], obj["acquisition"], _apply_ext(entry, obj)))
    save_pool(args.pool, pool)  # single writer, atomic os.replace
    print("ingested {} sidecar(s): {} applied, {} skipped, {} malformed".format(
        len(items), len(applied), len(skipped), len(malformed)))
    for eid, acq, n in applied:
        print("  applied {} (acq={}, {} cell(s))".format(eid, acq, n))
    for eid, why in warned:
        print("  WARN  {} <- {}".format(eid, why))
    for eid, why in skipped:
        print("  skipped {} <- {}".format(eid, why))
    for lb, why in malformed:
        print("  MALFORMED {} <- {}".format(lb, why))
    tally = {a: 0 for a in ACQUISITION}
    for e in pool["entries"]:
        tally[e["acquisition"]] = tally.get(e["acquisition"], 0) + 1
    print("acquisition now: " + " ".join("{}={}".format(a, tally[a]) for a in ACQUISITION))
    if args.strict and (skipped or malformed):
        sys.exit("\nFAIL(strict): {} skipped, {} malformed".format(len(skipped), len(malformed)))


def cmd_matrix(args):
    pool = load_pool(args.pool)
    inc = _included(pool)
    # columns: protocol concepts first, then any extra concepts seen on entries
    cols = list(pool["meta"].get("protocol", {}).get("concepts", []))
    for e in inc:
        for c in e["concepts"]:
            if c not in cols:
                cols.append(c)
    lines = ["# 概念矩阵 (Concept Matrix)", ""]
    if not inc:
        lines.append("_(尚无纳入文献)_")
    elif not cols:
        lines.append("_(尚未定义概念列 / 尚未抽取证据)_")
    else:
        header = "| id | 文献 | " + " | ".join(cols) + " |"
        sep = "| --- | --- | " + " | ".join(["---"] * len(cols)) + " |"
        lines += [header, sep]
        for e in inc:
            cells = []
            for c in cols:
                cell = e["concepts"].get(c)
                if cell:
                    txt = cell["claim"].replace("\n", " ").replace("|", "\\|")
                    if cell.get("locator"):
                        txt += " ({})".format(cell["locator"])
                    cells.append(txt or "—")
                else:
                    cells.append("—")
            lines.append("| `[@{}]` | {} | {} |".format(
                e["id"], _cite(e).replace("|", "\\|"), " | ".join(cells)))
    out = "\n".join(lines) + "\n"
    write_or_print(args.out, out)


def cmd_readinglist(args):
    pool = load_pool(args.pool)
    inc = _included(pool)
    lines = ["# 阅读清单 / 注释书目 (Annotated Reading List)", ""]
    if not inc:
        lines.append("_(尚无纳入文献)_")
    for e in sorted(inc, key=lambda x: (-(x.get("year") or 0), x["id"])):
        acq = {"acquired": "✓ 全文", "abstract-only": "◐ 仅摘要",
               "failed": "✗ 未获取", "pending": "… 待获取"}.get(e["acquisition"], "")
        head = "## `[@{}]` {} — {}".format(e["id"], e["title"] or "(无标题)", _cite(e))
        meta = "- 质量: {} | 获取: {}".format(e["quality"] or "—", acq)
        if e.get("doi"):
            meta += " | DOI: {}".format(e["doi"])
        elif e.get("url"):
            meta += " | URL: {}".format(e["url"])
        note = "- {}".format(
            (e.get("summary") or "").strip()[:800]
            or (e.get("abstract") or "").strip()[:400]
            or "（无摘要）")
        lines += [head, meta, note, ""]
    write_or_print(args.out, "\n".join(lines) + "\n")


def cmd_unacquired(args):
    pool = load_pool(args.pool)
    rows = [e for e in _included(pool)
            if e["acquisition"] in ("failed", "pending", "abstract-only")]
    lines = ["# 未获取全文清单 (Unacquired — relevant but no full text)", ""]
    if not rows:
        lines.append("_(全部纳入文献均已获取全文)_")
    else:
        lines.append("下列文献经筛选判定为**相关/纳入**，但**未获取到全文**（含仅有摘要者），"
                     "故**不可作正式报告引用**——供手动补全文或调整检索，并列入综述“覆盖局限”：")
        lines.append("")
        for e in rows:
            lines.append("## `[@{}]` {} — {}".format(
                e["id"], e["title"] or "(无标题)", _cite(e)))
            ident = e.get("doi") or e.get("arxiv") or e.get("url") or "（无标识）"
            lines.append("- 标识: {}".format(ident))
            lines.append("- 状态: {} / {}".format(
                e["acquisition"], e.get("acq_reason") or "未记录原因"))
            hint = e.get("url") or (
                "https://doi.org/" + e["doi"] if e.get("doi") else "尝试关键词 + 机构 vpnsci 登录")
            lines.append("- 手动获取建议: {}".format(hint))
            lines.append("")
    write_or_print(args.out, "\n".join(lines) + "\n")


CITE_RE = re.compile(r"\[@([A-Za-z0-9_\-]+)\]")


def cmd_check(args):
    pool = load_pool(args.pool)
    by_id = {e["id"]: e for e in pool["entries"]}
    included_ids = {e["id"] for e in _included(pool)}
    all_ids = set(by_id)
    text = read_maybe_stdin(args.review)
    cited = CITE_RE.findall(text)
    cited_set = set(cited)
    orphans = sorted(c for c in cited_set if c not in included_ids)
    uncited = sorted(included_ids - cited_set)
    # cited-but-not-full-text: included yet full text was not acquired
    non_fulltext = []
    if args.require_fulltext:
        non_fulltext = sorted(
            (c, by_id[c].get("acquisition") or "?")
            for c in cited_set
            if c in included_ids and by_id[c].get("acquisition") != "acquired")
    print("citations found: {} ({} unique)".format(len(cited), len(cited_set)))
    if orphans:
        print("\nORPHAN CITATIONS (cited but not an included pool entry):")
        for o in orphans:
            where = "excluded/known" if o in all_ids else "UNKNOWN — not in pool"
            print("  [@{}]  <- {}".format(o, where))
    if non_fulltext:
        print("\nNON-FULLTEXT CITATIONS (cited but full text not acquired — "
              "report must be written from full text, not abstracts):")
        for cid, acq in non_fulltext:
            print("  [@{}]  <- acquisition={}".format(cid, acq))
    if uncited:
        print("\nincluded but never cited (informational):")
        print("  " + ", ".join(uncited))
    problems = []
    if orphans:
        problems.append("{} orphan citation(s)".format(len(orphans)))
    if non_fulltext:
        problems.append("{} non-fulltext citation(s)".format(len(non_fulltext)))
    if problems:
        req = "included, full-text-acquired" if args.require_fulltext else "included"
        sys.exit("\nFAIL: {} — every [@id] must resolve to an {} pool entry.".format(
            "; ".join(problems), req))
    ok = "\nOK: all citations resolve to included pool entries."
    if args.require_fulltext:
        ok += " (full text acquired for every citation)"
    print(ok)


def cmd_stats(args):
    pool = load_pool(args.pool)
    entries = pool["entries"]
    by_rel = {r: 0 for r in RELEVANCE}
    by_acq = {a: 0 for a in ACQUISITION}
    for e in entries:
        by_rel[e["relevance"]] = by_rel.get(e["relevance"], 0) + 1
        by_acq[e["acquisition"]] = by_acq.get(e["acquisition"], 0) + 1
    print("pool: {} entries".format(len(entries)))
    print("  relevance: " + ", ".join("{}={}".format(k, by_rel[k]) for k in RELEVANCE))
    print("  acquisition: " + ", ".join("{}={}".format(k, by_acq[k]) for k in ACQUISITION))
    subqs = pool["meta"].get("protocol", {}).get("sub_questions", [])
    if subqs:
        print("  coverage per sub-question (included only):")
        inc = _included(pool)
        for i, sq in enumerate(subqs):
            key = str(i + 1)
            n = sum(1 for e in inc if key in [str(s) for s in e["sub_questions"]]
                    or sq in e["sub_questions"])
            flag = "  <-- GAP" if n == 0 else ""
            print("    [{}] {} : {} paper(s){}".format(key, sq[:60], n, flag))


def cmd_list(args):
    pool = load_pool(args.pool)
    for e in pool["entries"]:
        if args.relevance and e["relevance"] != args.relevance:
            continue
        if args.acquisition and e["acquisition"] != args.acquisition:
            continue
        print("[@{}] {} | rel={} q={} acq={} | {}".format(
            e["id"], _cite(e), e["relevance"], e["quality"] or "—",
            e["acquisition"], (e["title"] or "")[:60]))


def write_or_print(out, text):
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote {} ({} bytes)".format(out, len(text.encode("utf-8"))))
    else:
        print(text, end="")


# --------------------------------------------------------------------------- #
# cli
# --------------------------------------------------------------------------- #
def build_parser():
    p = argparse.ArgumentParser(description="Deterministic candidate pool for lit-review.")
    p.add_argument("--pool", default="pool.json", help="pool file (default: pool.json)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create a pool")
    s.add_argument("--topic", default="")
    s.add_argument("--protocol-json", help="protocol JSON (inline, file, or -)")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("add", help="add one entry (flags) or many (--json)")
    s.add_argument("--json", help="JSON array/object of records (inline, file, or -)")
    s.add_argument("--title")
    s.add_argument("--authors", help="semicolon-separated")
    s.add_argument("--year", type=int)
    s.add_argument("--venue")
    s.add_argument("--doi")
    s.add_argument("--arxiv")
    s.add_argument("--url")
    s.add_argument("--abstract")
    s.add_argument("--subq", help="semicolon-separated sub-question ids/labels")
    s.add_argument("--via", default="query", choices=VIA)
    s.add_argument("--detail", default="", help="provenance detail, e.g. the query")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("tag", help="set relevance/quality/exclusion reason")
    s.add_argument("--id", required=True)
    s.add_argument("--relevance", choices=RELEVANCE)
    s.add_argument("--quality", choices=QUALITY)
    s.add_argument("--reason", help="one-word exclusion reason")
    s.set_defaults(func=cmd_tag)

    s = sub.add_parser("setpath", help="record acquisition status + paths")
    s.add_argument("--id", required=True)
    s.add_argument("--status", choices=ACQUISITION)
    s.add_argument("--pdf")
    s.add_argument("--ocr")
    s.add_argument("--reason", help="failure reason if status=failed")
    s.set_defaults(func=cmd_setpath)

    s = sub.add_parser("setcell", help="fill one concept-matrix cell")
    s.add_argument("--id", required=True)
    s.add_argument("--concept", required=True)
    s.add_argument("--claim", required=True)
    s.add_argument("--quote", help="source quote (grounding)")
    s.add_argument("--locator", help="e.g. §3.2 p.5 or 摘要")
    s.set_defaults(func=cmd_setcell)

    s = sub.add_parser("ingest",
                       help="apply per-paper extraction sidecars to the pool "
                            "(single-writer reducer for the Stage 4-5 fan-out)")
    s.add_argument("--dir", help="dir of *.json extraction sidecars (default: <pool dir>/extract)")
    s.add_argument("--json", help="alternatively JSON array/object of extraction records (inline/file/-)")
    s.add_argument("--strict", action="store_true",
                   help="exit non-zero if any sidecar is unknown-id or malformed")
    s.set_defaults(func=cmd_ingest)

    s = sub.add_parser("matrix", help="export concept matrix (Markdown)")
    s.add_argument("--out", help="write to file (default: stdout)")
    s.set_defaults(func=cmd_matrix)

    s = sub.add_parser("readinglist", help="export annotated reading list")
    s.add_argument("--out")
    s.set_defaults(func=cmd_readinglist)

    s = sub.add_parser("unacquired", help="export included-but-unacquired list")
    s.add_argument("--out")
    s.set_defaults(func=cmd_unacquired)

    s = sub.add_parser("check", help="verify [@id] citations resolve to included entries")
    s.add_argument("--review", required=True, help="review text (file, -, or inline)")
    s.add_argument("--require-fulltext", action="store_true",
                   help="also fail if any cited entry's full text was not acquired "
                        "(acquisition != acquired) — report must be full-text-based")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("stats", help="counts + per-sub-question coverage")
    s.set_defaults(func=cmd_stats)

    s = sub.add_parser("list", help="list entries")
    s.add_argument("--relevance", choices=RELEVANCE)
    s.add_argument("--acquisition", choices=ACQUISITION)
    s.set_defaults(func=cmd_list)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
