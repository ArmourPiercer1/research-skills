#!/usr/bin/env python3
"""wos_search.py — Web of Science Starter API client for the wos-research skill.

Product: WoS Starter API (Free Institutional Member Plan).
  Base:  https://api.clarivate.com/apis/wos-starter/v1
  Auth:  X-APIKey header (resolved via _common.get_secret — env -> .env -> registry).
  Page:  limit 1..50, page from 1.
  Rate:  5 req/s, 5000 req/day (Member tier).
  Query: same field-tag syntax as Expanded (TS=, TI=, AU=, PY=, WC=, DT=, ...).
  CRITICAL: Starter returns NO abstract, NO Keywords Plus, NO WoS Categories.
            Use abstract_enrich.py to fill abstracts by DOI (OpenAlex/Crossref/S2).

Commands:
    health            ping with a tiny query to confirm key/network/quota
    search            one page (limit records) -> records.json
    search-all        page until --max records or no more hits -> records.json
    raw               one request, dump raw JSON (debug)

Run with:
    uv run --no-project --with requests python wos_search.py <cmd> [...]
"""

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import get_secret, mask_key, request_with_retry  # noqa: E402

BASE = "https://api.clarivate.com/apis/wos-starter/v1"
DOCUMENTS = BASE + "/documents"

# Starter caps page size at 50.
MAX_LIMIT = 50


def _headers():
    key = get_secret("WOS_API_KEY")
    return {"X-APIKey": key, "Accept": "application/json"}


def _params(q, limit, page, sort_field=None, edition=None, publish_time_span=None,
            db="WOS"):
    p = {"db": db, "q": q, "limit": str(limit), "page": str(page)}
    if sort_field:
        p["sortField"] = sort_field
    if edition:
        p["edition"] = edition
    if publish_time_span:
        p["publishTimeSpan"] = publish_time_span
    return p


def _get(params):
    return request_with_retry("GET", DOCUMENTS, headers=_headers(), params=params)


def _hits(data):
    """Total records found for the query (vs returned this page)."""
    md = (data or {}).get("metadata") or {}
    return int(md.get("total", 0) or 0)


def _records(data):
    """List of record objects from the response.

    WoS Starter's /documents endpoint returns records under "hits"; keep
    "records" as a fallback in case a future edition/version uses that key.
    """
    d = data or {}
    return d.get("hits") or d.get("records") or []


def parse_record(rec):
    """Flatten a Starter record into the dict wos_pool.add expects."""
    if not isinstance(rec, dict):
        return None
    uid = rec.get("uid") or ""
    title = rec.get("title") or ""
    src = rec.get("source") or {}
    names = rec.get("names") or {}
    authors_raw = names.get("authors") or []
    authors = []
    for a in authors_raw:
        nm = a.get("displayName") or a.get("wosStandard") or ""
        if nm:
            authors.append(nm)
    ids = rec.get("identifiers") or {}
    doi = ids.get("doi") or ""
    citations = rec.get("citations") or []
    times_cited = None
    if citations:
        # citations is [{db, count}]; take the WOS count if present
        for c in citations:
            if isinstance(c, dict) and "count" in c:
                try:
                    times_cited = int(c["count"])
                    break
                except (TypeError, ValueError):
                    pass
    keywords = rec.get("keywords") or {}
    author_kw = list(keywords.get("authorKeywords") or [])
    year = None
    try:
        year = int(src.get("publishYear")) if src.get("publishYear") else None
    except (TypeError, ValueError):
        year = None
    venue = src.get("sourceTitle") or ""
    # Starter returns links as a dict {record, citingArticles, references, ...}
    # (older/other shapes: a list of {type, url}). Prefer the DOI URL; fall back
    # to the WoS record gateway link.
    url = ""
    if doi:
        url = "https://doi.org/" + doi
    else:
        links = rec.get("links") or {}
        if isinstance(links, dict):
            url = links.get("record") or ""
        elif isinstance(links, list):
            for ln in links:
                if isinstance(ln, dict) and ln.get("type") == "record" and ln.get("url"):
                    url = ln["url"]
                    break
    return {
        "ut": uid,
        "title": title,
        "authors": authors,
        "year": year,
        "venue": venue,
        "doi": doi,
        "url": url,
        "author_keywords": author_kw,
        "times_cited": times_cited,
        "wc_categories": [],   # Starter does not return WC
        "abstract": "",        # Starter does not return abstract -> enrich
        "abstract_source": "",  # filled by abstract_enrich.py
        "source_db": "WOS",
    }


def cmd_health(args):
    """Tiny query to confirm the key works and quota is alive."""
    params = _params(args.query or "PY=2024", limit=1, page=1)
    try:
        resp = _get(params)
    except Exception as e:
        sys.exit("health: request failed: {}".format(type(e).__name__))
    if resp.status_code != 200:
        sys.exit("health: HTTP {} — key/quota/network issue (key {}).".format(
            resp.status_code, mask_key(_headers().get("X-APIKey", ""))))
    data = resp.json()
    hits = _hits(data)
    recs = _records(data)
    print("health: OK | HTTP 200 | total hits for {!r}: {} | returned: {}".format(
        args.query or "PY=2024", hits, len(recs)))
    if recs:
        print("  sample: {} — {}".format(
            (recs[0].get("uid") or ""), (recs[0].get("title") or "")[:60]))
    return 0


def _fetch_page(q, limit, page, **kw):
    params = _params(q, limit, page, **{k: v for k, v in kw.items() if v})
    resp = _get(params)
    if resp.status_code == 401:
        sys.exit("error: HTTP 401 — WOS_API_KEY invalid or expired ({}).".format(
            mask_key(_headers().get("X-APIKey", ""))))
    if resp.status_code == 429:
        sys.exit("error: HTTP 429 — rate limit / daily quota exceeded.")
    if resp.status_code != 200:
        sys.exit("error: HTTP {} — {}".format(resp.status_code,
                                               _safe_body(resp)))
    return resp.json()


def _safe_body(resp):
    try:
        txt = resp.text or ""
    except Exception:
        return "(no body)"
    # never echo the api key; it shouldn't be in the body, but be safe
    return txt[:300]


def cmd_search(args):
    kw = dict(sort_field=args.sort_field, edition=args.edition,
              publish_time_span=args.publish_time_span)
    data = _fetch_page(args.query, args.limit, args.page, **kw)
    recs = _records(data)
    flat = [r for r in (parse_record(r) for r in recs) if r]
    out = {
        "query": args.query,
        "page": args.page,
        "limit": args.limit,
        "total_found": _hits(data),
        "records": flat,
    }
    _write_out(args.out, out)
    print("search: page {} | returned {} | total_found {}".format(
        args.page, len(flat), out["total_found"]))


def cmd_search_all(args):
    """Page until --max records collected or no more hits. Respects rate limit."""
    limit = min(args.limit, MAX_LIMIT)
    kw = dict(sort_field=args.sort_field, edition=args.edition,
              publish_time_span=args.publish_time_span)
    collected = []
    total_found = None
    page = args.page
    seen_uids = set()
    while True:
        data = _fetch_page(args.query, limit, page, **kw)
        if total_found is None:
            total_found = _hits(data)
        recs = _records(data)
        if not recs:
            break
        for r in recs:
            flat = parse_record(r)
            if not flat:
                continue
            uid = flat.get("ut") or flat.get("doi") or flat.get("title")
            if uid in seen_uids:
                continue
            seen_uids.add(uid)
            collected.append(flat)
            if len(collected) >= args.max:
                break
        print("  page {}: +{} (total collected {}/{})".format(
            page, len(recs), len(collected),
            total_found if total_found is not None else "?"))
        if len(collected) >= args.max:
            break
        if len(recs) < limit:
            break
        page += 1
        # gentle pacing: 5 req/s allowed; sleep a little between pages
        time.sleep(args.pace)
        if page > 10000:  # hard safety cap
            break
    out = {
        "query": args.query,
        "limit": limit,
        "total_found": total_found,
        "collected": len(collected),
        "records": collected,
    }
    _write_out(args.out, out)
    print("search-all: collected {} of {} found (capped at {}) -> {}".format(
        len(collected), total_found, args.max, args.out))


def cmd_raw(args):
    kw = dict(sort_field=args.sort_field, edition=args.edition,
              publish_time_span=args.publish_time_span)
    data = _fetch_page(args.query, args.limit, args.page, **kw)
    _write_out(args.out, data)
    print("raw: wrote {} bytes".format(len(json.dumps(data).encode("utf-8"))))


def _write_out(out, obj):
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=2)
    else:
        print(json.dumps(obj, ensure_ascii=False, indent=2))


def build_parser():
    p = argparse.ArgumentParser(description="WoS Starter API client.")
    sub = p.add_subparsers(dest="cmd", required=True)

    common = dict()
    s = sub.add_parser("health", help="ping the API with a tiny query")
    s.add_argument("--query", default="PY=2024", help="test query (default PY=2024)")
    s.set_defaults(func=cmd_health)

    s = sub.add_parser("search", help="one page of results")
    s.add_argument("--query", required=True, help="WoS query, e.g. TS=(...) AND PY=2024")
    s.add_argument("--limit", type=int, default=50, help="records per page (max 50)")
    s.add_argument("--page", type=int, default=1)
    s.add_argument("--sort-field")
    s.add_argument("--edition")
    s.add_argument("--publish-time-span", help="yyyy-mm-dd+yyyy-mm-dd")
    s.add_argument("--out", help="write JSON to file (default: stdout)")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("search-all", help="page until --max records or no more")
    s.add_argument("--query", required=True)
    s.add_argument("--max", type=int, default=100, help="max records to collect")
    s.add_argument("--limit", type=int, default=50, help="page size (max 50)")
    s.add_argument("--page", type=int, default=1, help="start page")
    s.add_argument("--sort-field")
    s.add_argument("--edition")
    s.add_argument("--publish-time-span")
    s.add_argument("--pace", type=float, default=0.25, help="seconds between pages")
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_search_all)

    s = sub.add_parser("raw", help="dump raw JSON response (debug)")
    s.add_argument("--query", required=True)
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--page", type=int, default=1)
    s.add_argument("--sort-field")
    s.add_argument("--edition")
    s.add_argument("--publish-time-span")
    s.add_argument("--out")
    s.set_defaults(func=cmd_raw)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
