#!/usr/bin/env python3
"""wos_pool.py — deterministic candidate pool for the wos-research skill.

Forked from lit-review's litpool.py (same bookkeeping discipline: dedup,
provenance, [@id] citation verification, saturation-via-add-counts). Adds WoS
fields (UT/UID, times_cited, author_keywords, abstract_source), per-doc
relevance scoring (relevance_score + components), and iteration audit trail.

The pool is the anti-hallucination backbone: it holds ONLY records actually
retrieved from WoS (each with a real UID/DOI). Every citation in the final
deliverable must resolve to an entry here with relevance_score >= tau.

Pure standard library — no third-party deps. Run portably with:
    uv run --no-project python wos_pool.py <command> [args]

Pool file defaults to ./pool.json (override with --pool PATH). All writes are
UTF-8; stdout is reconfigured to UTF-8 so non-ASCII output does not crash a gbk
console on Windows.
"""

import argparse
import json
import math
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

RELEVANCE = ("unscreened", "maybe", "included", "excluded")
QUALITY = ("", "high", "med", "low")
ACQUISITION = ("pending", "acquired", "failed", "abstract-only")
VIA = ("query", "seed", "wos", "backward", "forward", "similar", "manual")
ABSTRACT_SOURCE = ("", "wos", "openalex", "crossref", "s2", "none")


# --------------------------------------------------------------------------- #
# normalization / identity
# --------------------------------------------------------------------------- #
def norm_doi(doi):
    if not doi:
        return ""
    d = doi.strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d.strip().rstrip(".")


def norm_arxiv(a):
    if not a:
        return ""
    a = a.strip().lower()
    a = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", a)
    a = re.sub(r"^arxiv:\s*", "", a)
    a = re.sub(r"v\d+$", "", a)
    return a.strip()


def norm_title(t):
    if not t:
        return ""
    t = unicodedata.normalize("NFKC", t).lower()
    t = re.sub(r"[^a-z0-9一-鿿]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def norm_ut(ut):
    if not ut:
        return ""
    u = ut.strip().upper()
    return u


def slugify_id(authors, year):
    fam = "anon"
    if authors:
        first = authors[0]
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


def match_existing(pool, ut, doi, arxiv, title):
    """Return an existing entry that is the same work, else None. UT first."""
    nut, ndoi, narx, ntit = (norm_ut(ut), norm_doi(doi), norm_arxiv(arxiv),
                             norm_title(title))
    for e in pool["entries"]:
        if nut and norm_ut(e.get("ut")) == nut:
            return e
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


def new_entry(pool, rec, via, detail, query_round=None):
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
        "abstract_source": rec.get("abstract_source", ""),
        "author_keywords": list(rec.get("author_keywords") or []),
        "ut": rec.get("ut", ""),
        "times_cited": rec.get("times_cited"),
        "wc_categories": list(rec.get("wc_categories") or []),
        "source_db": rec.get("source_db", "WOS"),
        "sub_questions": list(rec.get("sub_questions") or []),
        "provenance": [{"via": via, "detail": detail}],
        "relevance": "unscreened",
        "exclusion_reason": "",
        "quality": "",
        "acquisition": "pending",
        "acq_reason": "",
        "pdf_path": "",
        "ocr_path": "",
        "relevance_score": None,
        "relevance_components": {},
        "query_round": query_round,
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
    for field in ("doi", "arxiv", "url", "venue", "abstract", "ut"):
        if not entry.get(field) and rec.get(field):
            entry[field] = rec[field]
    if entry.get("times_cited") is None and rec.get("times_cited") is not None:
        entry["times_cited"] = rec["times_cited"]
    for kw in rec.get("author_keywords") or []:
        if kw and kw not in entry["author_keywords"]:
            entry["author_keywords"].append(kw)
    for wc in rec.get("wc_categories") or []:
        if wc and wc not in entry["wc_categories"]:
            entry["wc_categories"].append(wc)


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
        "iterations": [],
        "entries": [],
    }
    save_pool(args.pool, pool)
    print("initialized pool at {} (topic: {})".format(args.pool, args.topic or "—"))


def read_maybe_stdin(val):
    if val == "-":
        return sys.stdin.read()
    if os.path.exists(val):
        with open(val, "r", encoding="utf-8-sig") as fh:
            return fh.read()
    return val


def _add_one(pool, rec, via, detail, query_round=None):
    existing = match_existing(pool, rec.get("ut"), rec.get("doi"),
                              rec.get("arxiv"), rec.get("title"))
    if existing:
        merge_into(existing, rec, via, detail)
        return ("merged", existing["id"])
    entry = new_entry(pool, rec, via, detail, query_round=query_round)
    return ("new", entry["id"])


def cmd_add(args):
    pool = load_pool(args.pool)
    records = []
    if args.json:
        data = json.loads(read_maybe_stdin(args.json))
        if isinstance(data, list):
            records = data
        elif isinstance(data, dict) and isinstance(data.get("records"), list):
            # search / search-all write {query, total_found, records:[...]}
            records = data["records"]
        else:
            records = [data]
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
            "ut": args.ut or "",
            "author_keywords": args.keywords.split(";") if args.keywords else [],
            "times_cited": args.times_cited,
            "sub_questions": args.subq.split(";") if args.subq else [],
        }]
    qr = args.round
    new_n = merged_n = 0
    ids = []
    for rec in records:
        status, eid = _add_one(pool, rec, args.via, args.detail or "", query_round=qr)
        ids.append(eid)
        if status == "new":
            new_n += 1
        else:
            merged_n += 1
    save_pool(args.pool, pool)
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


def cmd_setscore(args):
    pool = load_pool(args.pool)
    e = find_entry(pool, args.id) or sys.exit("error: no entry {}".format(args.id))
    e["relevance_score"] = args.score
    if args.components:
        e["relevance_components"] = json.loads(read_maybe_stdin(args.components))
    if args.reason is not None:
        e["exclusion_reason"] = args.reason
    # auto-tag relevance from score vs tau (optional convenience)
    if args.tau is not None and e["relevance_score"] is not None:
        e["relevance"] = "included" if e["relevance_score"] >= args.tau else "excluded"
    save_pool(args.pool, pool)
    print("{}: relevance_score={} components={}".format(
        e["id"], e["relevance_score"],
        json.dumps(e["relevance_components"], ensure_ascii=False)))


def cmd_setabstract(args):
    pool = load_pool(args.pool)
    e = find_entry(pool, args.id) or sys.exit("error: no entry {}".format(args.id))
    e["abstract"] = args.abstract
    if args.source:
        if args.source not in ABSTRACT_SOURCE:
            sys.exit("error: abstract_source must be one of {}".format(ABSTRACT_SOURCE))
        e["abstract_source"] = args.source
    save_pool(args.pool, pool)
    print("{}: abstract_source={} ({} chars)".format(
        e["id"], e["abstract_source"] or "—", len(e["abstract"])))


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


def _scored(e):
    return e["relevance_score"] is not None


def _cite(e):
    fam = "anon"
    if e["authors"]:
        first = e["authors"][0]
        fam = first.split(",")[0] if "," in first else (
            first.split()[-1] if first.split() else first)
    return "{} ({})".format(fam, e.get("year") or "n.d.")


def cmd_stats(args):
    pool = load_pool(args.pool)
    entries = pool["entries"]
    by_rel = {r: 0 for r in RELEVANCE}
    by_acq = {a: 0 for a in ACQUISITION}
    by_abs = {a: 0 for a in ABSTRACT_SOURCE}
    scored = [e for e in entries if _scored(e)]
    for e in entries:
        by_rel[e["relevance"]] = by_rel.get(e["relevance"], 0) + 1
        by_acq[e["acquisition"]] = by_acq.get(e["acquisition"], 0) + 1
        src = e.get("abstract_source") or ""
        by_abs[src] = by_abs.get(src, 0) + 1
    print("pool: {} entries ({} scored)".format(len(entries), len(scored)))
    print("  relevance: " + ", ".join("{}={}".format(k, by_rel[k]) for k in RELEVANCE))
    print("  acquisition: " + ", ".join("{}={}".format(k, by_acq[k]) for k in ACQUISITION))
    print("  abstract_source: " + ", ".join(
        "{}={}".format(k, by_abs.get(k, 0)) for k in ABSTRACT_SOURCE if by_abs.get(k, 0)))
    iters = pool.get("iterations", [])
    if iters:
        print("  iterations: {}".format(len(iters)))
        for it in iters:
            stop = " [STOP: {}]".format(it["stop_reason"]) if it.get("stop_reason") else ""
            print("    round {}: records_added={} Q={}{}".format(
                it["round"], it.get("records_added", "—"),
                it.get("Q", "—"), stop))
    tau = pool["meta"].get("protocol", {}).get("budget", {}).get("tau")
    if tau is not None and scored:
        ge = sum(1 for e in scored if e["relevance_score"] >= tau)
        print("  relevance_score >= tau({}): {}/{} scored".format(tau, ge, len(scored)))


def cmd_list(args):
    pool = load_pool(args.pool)
    rows = pool["entries"]
    if args.relevance:
        rows = [e for e in rows if e["relevance"] == args.relevance]
    if args.scored_only:
        rows = [e for e in rows if _scored(e)]
    if args.round is not None:
        rows = [e for e in rows if e.get("query_round") == args.round]
    rows.sort(key=lambda e: (-(e.get("relevance_score") or -1), e["id"]))
    for e in rows:
        sc = "{:.3f}".format(e["relevance_score"]) if _scored(e) else "—"
        print("[@{}] {} | score={} rel={} | {}".format(
            e["id"], _cite(e), sc, e["relevance"], (e["title"] or "")[:60]))


def cmd_readinglist(args):
    pool = load_pool(args.pool)
    tau = pool["meta"].get("protocol", {}).get("budget", {}).get("tau", 0.0)
    rows = [e for e in pool["entries"] if _scored(e) and e["relevance_score"] >= tau]
    rows.sort(key=lambda e: (-(e.get("relevance_score") or 0), -(e.get("year") or 0)))
    lines = ["# 相关文献清单 (Relevant Records — relevance_score >= {})".format(tau), ""]
    if not rows:
        lines.append("_(尚无达标的文献；先运行 relevance.py score)_")
    for e in rows:
        acq = {"acquired": "✓ 全文", "abstract-only": "◐ 仅摘要",
               "failed": "✗ 未获取", "pending": "… 待获取"}.get(e["acquisition"], "")
        score = "{:.3f}".format(e["relevance_score"])
        head = "## `[@{}]` {} — {}  (score {})".format(
            e["id"], e["title"] or "(无标题)", _cite(e), score)
        meta = "- 质量: {} | 获取: {}".format(e["quality"] or "—", acq)
        if e.get("doi"):
            meta += " | DOI: {}".format(e["doi"])
        if e.get("ut"):
            meta += " | UT: {}".format(e["ut"])
        if e.get("times_cited") is not None:
            meta += " | cited: {}".format(e["times_cited"])
        kw = ", ".join(e.get("author_keywords") or [])
        kw_line = "- 关键词: {}".format(kw) if kw else ""
        note = "- {}".format((e.get("abstract") or "").strip()[:400] or "（无摘要）")
        lines.append(head)
        lines.append(meta)
        if kw_line:
            lines.append(kw_line)
        lines.append(note)
        lines.append("")
    write_or_print(args.out, "\n".join(lines) + "\n")


def cmd_quality_report(args):
    pool = load_pool(args.pool)
    lines = ["# 检索质量审计 (Iteration Audit)", ""]
    tau = pool["meta"].get("protocol", {}).get("budget", {}).get("tau")
    q_threshold = pool["meta"].get("protocol", {}).get("budget", {}).get("Q_threshold")
    mode = pool["meta"].get("protocol", {}).get("mode", "—")
    lines.append("- mode: {} | tau: {} | Q_threshold: {}".format(mode, tau, q_threshold))
    lines.append("- topic: {}".format(pool["meta"].get("topic", "—")))
    lines.append("")
    iters = pool.get("iterations", [])
    if not iters:
        lines.append("_(尚无迭代记录)_")
    for it in iters:
        lines.append("## Round {}".format(it["round"]))
        lines.append("- query: `{}`".format(it.get("query", "—")))
        lines.append("- records_found: {} | records_added: {}".format(
            it.get("records_found", "—"), it.get("records_added", "—")))
        q = it.get("Q")
        lines.append("- Q: {}".format("{:.4f}".format(q) if isinstance(q, (int, float)) else "—"))
        comps = it.get("Q_components", {})
        if comps:
            lines.append("  components: " + ", ".join(
                "{}={:.3f}".format(k, v) for k, v in comps.items()
                if isinstance(v, (int, float))))
        if it.get("delta_Q") is not None:
            lines.append("- ΔQ vs prev: {:.4f}".format(it["delta_Q"]))
        ref = it.get("refinement", {})
        if ref:
            exp = ref.get("expansion", [])
            exc = ref.get("exclusion", [])
            if exp:
                lines.append("- suggested expansion: " + ", ".join(exp))
            if exc:
                lines.append("- suggested exclusion: " + ", ".join(exc))
            if ref.get("applied"):
                lines.append("- applied rewrite: `{}`".format(ref["applied"]))
        if it.get("stop_reason"):
            lines.append("- **STOP: {}**".format(it["stop_reason"]))
        lines.append("")
    write_or_print(args.out, "\n".join(lines) + "\n")


CITE_RE = re.compile(r"\[@([A-Za-z0-9_\-]+)\]")


def cmd_check(args):
    pool = load_pool(args.pool)
    tau = pool["meta"].get("protocol", {}).get("budget", {}).get("tau", 0.0)
    ok_ids = {e["id"] for e in pool["entries"]
              if _scored(e) and e["relevance_score"] >= tau}
    all_ids = {e["id"] for e in pool["entries"]}
    text = read_maybe_stdin(args.review)
    cited = CITE_RE.findall(text)
    cited_set = set(cited)
    orphans = sorted(c for c in cited_set if c not in ok_ids)
    uncited = sorted(ok_ids - cited_set)
    print("citations found: {} ({} unique)".format(len(cited), len(cited_set)))
    print("eligible (score >= {}): {}".format(tau, len(ok_ids)))
    if orphans:
        print("\nORPHAN CITATIONS (cited but not an eligible pool entry):")
        for o in orphans:
            where = "in pool but below tau" if o in all_ids else "UNKNOWN — not in pool"
            print("  [@{}]  <- {}".format(o, where))
    if uncited:
        print("\neligible but never cited (informational):")
        print("  " + ", ".join(uncited))
    if orphans:
        sys.exit("\nFAIL: {} orphan citation(s) — every [@id] must resolve to an "
                 "entry with relevance_score >= {}.".format(len(orphans), tau))
    print("\nOK: all citations resolve to eligible pool entries.")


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
    p = argparse.ArgumentParser(
        description="Deterministic candidate pool for wos-research.")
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
    s.add_argument("--ut", help="WoS UID/accession number")
    s.add_argument("--keywords", help="semicolon-separated author keywords")
    s.add_argument("--times-cited", type=int)
    s.add_argument("--subq", help="semicolon-separated sub-question ids/labels")
    s.add_argument("--via", default="query", choices=VIA)
    s.add_argument("--detail", default="", help="provenance detail, e.g. the query")
    s.add_argument("--round", type=int, help="query round number (query_round)")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("tag", help="set relevance/quality/exclusion reason")
    s.add_argument("--id", required=True)
    s.add_argument("--relevance", choices=RELEVANCE)
    s.add_argument("--quality", choices=QUALITY)
    s.add_argument("--reason")
    s.set_defaults(func=cmd_tag)

    s = sub.add_parser("setscore", help="set per-doc relevance score + components")
    s.add_argument("--id", required=True)
    s.add_argument("--score", type=float, required=True)
    s.add_argument("--components", help="JSON {bm25,sem,disagreement,llm?}")
    s.add_argument("--reason", help="one-word exclusion reason if score low")
    s.add_argument("--tau", type=float, help="auto-tag included/excluded vs tau")
    s.set_defaults(func=cmd_setscore)

    s = sub.add_parser("setabstract", help="set abstract + source (after enrichment)")
    s.add_argument("--id", required=True)
    s.add_argument("--abstract", required=True)
    s.add_argument("--source", choices=ABSTRACT_SOURCE)
    s.set_defaults(func=cmd_setabstract)

    s = sub.add_parser("setpath", help="record acquisition status + paths")
    s.add_argument("--id", required=True)
    s.add_argument("--status", choices=ACQUISITION)
    s.add_argument("--pdf")
    s.add_argument("--ocr")
    s.add_argument("--reason")
    s.set_defaults(func=cmd_setpath)

    s = sub.add_parser("readinglist", help="export eligible records (score>=tau)")
    s.add_argument("--out")
    s.set_defaults(func=cmd_readinglist)

    s = sub.add_parser("quality-report", help="export iteration audit (Markdown)")
    s.add_argument("--out")
    s.set_defaults(func=cmd_quality_report)

    s = sub.add_parser("check", help="verify [@id] citations resolve to eligible entries")
    s.add_argument("--review", required=True, help="text (file, -, or inline)")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("stats", help="counts + iteration summary")
    s.set_defaults(func=cmd_stats)

    s = sub.add_parser("list", help="list entries (sorted by score desc)")
    s.add_argument("--relevance", choices=RELEVANCE)
    s.add_argument("--scored-only", action="store_true")
    s.add_argument("--round", type=int)
    s.set_defaults(func=cmd_list)

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
