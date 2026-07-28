#!/usr/bin/env python3
"""abstract_enrich.py — fill abstracts for pool entries that lack them.

WoS Starter API returns NO abstract. This script fetches abstracts by DOI from
three free sources, in priority order, stopping at the first hit:

  1. OpenAlex     GET https://api.openalex.org/works/doi:{doi}
                  -> abstract_inverted_index {token: [positions]} (reconstruct)
                  (single-entity lookups effectively unlimited with a polite mailto)
  2. Crossref     GET https://api.crossref.org/works/{doi}  (+mailto for polite pool)
                  -> abstract as JATS XML (strip tags)
  3. Semantic Scholar  GET .../paper/DOI:{doi}?fields=abstract
                  -> abstract as plain string (opt-in via fields=)

Entries with no DOI are marked abstract_source="none" and skipped.
Entries already enriched (abstract_source set, non-empty) are skipped by default.

Writes the abstract back into the pool via wos_pool semantics (in-place JSON
edit of the entry's `abstract` + `abstract_source`). Does NOT touch relevance.

Run with:
    uv run --no-project --with requests python abstract_enrich.py enrich --pool <pool.json>
"""

import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import hydrate_env, request_with_retry  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

OPENALEX = "https://api.openalex.org/works/doi:{}"
CROSSREF = "https://api.crossref.org/works/{}"
S2 = "https://api.semanticscholar.org/graph/v1/paper/DOI:{}?fields=abstract"


def _mailto():
    hydrate_env(("CROSSREF_MAILTO", "OPENALEX_EMAIL", "S2_API_KEY"))
    return (os.environ.get("OPENALEX_EMAIL")
            or os.environ.get("CROSSREF_MAILTO") or "")


def _norm_doi(doi):
    if not doi:
        return ""
    d = doi.strip()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d, flags=re.IGNORECASE)
    d = re.sub(r"^doi:\s*", "", d, flags=re.IGNORECASE)
    return d.strip().rstrip(".")


def reconstruct_inverted_index(inv):
    """OpenAlex abstract_inverted_index {token: [positions]} -> plain text."""
    if not isinstance(inv, dict):
        return ""
    positions = []
    for token, idxs in inv.items():
        for i in idxs:
            positions.append((i, token))
    if not positions:
        return ""
    positions.sort()
    return " ".join(tok for _, tok in positions)


_JATS_TAGS = re.compile(r"<[^>]+>")


def strip_jats(xml):
    if not xml:
        return ""
    # collapse <jats:p> etc. into spaces, then drop any stray tags
    txt = re.sub(r"</jats:p>", " ", xml)
    txt = _JATS_TAGS.sub("", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def from_openalex(doi, mailto):
    url = OPENALEX.format(doi)
    params = {}
    if mailto:
        params["mailto"] = mailto
    resp = request_with_retry("GET", url, params=params, headers={"Accept": "application/json"})
    if resp.status_code != 200:
        return ""
    data = resp.json()
    inv = data.get("abstract_inverted_index")
    return reconstruct_inverted_index(inv)


def from_crossref(doi, mailto):
    url = CROSSREF.format(doi)
    headers = {"Accept": "application/json"}
    if mailto:
        headers["User-Agent"] = "wos-research/0.1 (mailto:{})".format(mailto)
    resp = request_with_retry("GET", url, headers=headers)
    if resp.status_code != 200:
        return ""
    data = resp.json()
    msg = data.get("message") or {}
    return strip_jats(msg.get("abstract") or "")


def from_s2(doi):
    url = S2.format(doi)
    resp = request_with_retry("GET", url, headers={"Accept": "application/json"})
    if resp.status_code != 200:
        return ""
    data = resp.json()
    return (data.get("abstract") or "").strip()


def enrich_one(doi, mailto, pace=0.2):
    """Return (abstract, source). source in {openalex, crossref, s2, none}."""
    doi = _norm_doi(doi)
    if not doi:
        return "", "none"
    try:
        abs_txt = from_openalex(doi, mailto)
        if abs_txt:
            return abs_txt, "openalex"
        time.sleep(pace)
        abs_txt = from_crossref(doi, mailto)
        if abs_txt:
            return abs_txt, "crossref"
        time.sleep(pace)
        abs_txt = from_s2(doi)
        if abs_txt:
            return abs_txt, "s2"
    except Exception as e:
        sys.stderr.write("[warn] enrich {} failed: {}\n".format(doi, type(e).__name__))
    return "", "none"


def cmd_enrich(args):
    import json
    pool_path = args.pool
    with open(pool_path, "r", encoding="utf-8") as fh:
        pool = json.load(fh)
    mailto = _mailto()
    entries = pool["entries"]
    todo = [e for e in entries
            if not (e.get("abstract") and e.get("abstract_source")
                    and e["abstract_source"] != "none")]
    print("enrich: {}/{} entries need abstracts (mailto={!r})".format(
        len(todo), len(entries), mailto or "(none)"))
    n_ok = n_none = 0
    for i, e in enumerate(todo, 1):
        doi = _norm_doi(e.get("doi"))
        if not doi:
            e["abstract"] = ""
            e["abstract_source"] = "none"
            n_none += 1
            continue
        abs_txt, src = enrich_one(doi, mailto, pace=args.pace)
        e["abstract"] = abs_txt
        e["abstract_source"] = src
        if abs_txt:
            n_ok += 1
        else:
            n_none += 1
        if i % 10 == 0 or i == len(todo):
            print("  [{}/{}] enriched={} none={}".format(i, len(todo), n_ok, n_none))
        time.sleep(args.pace)
    # atomic write
    tmp = pool_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(pool, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, pool_path)
    print("enrich: done. enriched={} none={} (total {})".format(
        n_ok, n_none, len(todo)))


def build_parser():
    p = argparse.ArgumentParser(description="Enrich pool abstracts by DOI.")
    p.add_argument("--pool", default="pool.json")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("enrich", help="fetch abstracts for entries lacking them")
    s.add_argument("--pace", type=float, default=0.2, help="seconds between requests")
    s.set_defaults(func=cmd_enrich)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
