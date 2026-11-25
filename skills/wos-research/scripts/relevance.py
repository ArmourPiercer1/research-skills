#!/usr/bin/env python3
"""relevance.py — unsupervised relevance scoring for the wos-research skill.

Three jobs, exposed as subcommands:

  score    Per-doc relevance score in [0,1] for every (unscored) pool entry:
           committee of BM25 (lexical) + SPECTER2 cosine (semantic), fused,
           min-max normalized, then written back via wos_pool setscore.
           Also records committee disagreement (|bm25_norm - sem_cos|) so the
           skill can route borderline/disagreement records to LLM re-ranking.

  quality  Set-level "search quality coefficient" Q in [0,1] for one round,
           from four label-free signals:
             topk_score      mean per_doc of top-K
             share_relevant  share of docs with per_doc >= tau
             centroid_cos    centroid of doc embeddings vs query embedding
             kw_jaccard      query keywords vs aggregate doc keywords
           Q = 0.35*topk + 0.30*share + 0.25*centroid + 0.10*jaccard.
           Appends a record to pool['iterations'] (with delta_Q vs prev round).

  suggest  Rocchio-style query rewrite hints from this round's pseudo-labels
           (top-k relevant Dr, bottom-k irrelevant Dnr): ranked expansion terms
           (beta * tfidf in Dr) and exclusion terms (gamma * tfidf in Dnr, rare
           in Dr). The skill's LLM turns these into the next TS=(...) query.

Design notes (see references/methodology.md for theory & citations):
  - No ground-truth labels: relevance is estimated unsupervised, ASReview-style
    committee. ASReview's supervised active-learning loop is replaced by:
      * pseudo-labels = per_doc >= tau (relevant) / < tau (irrelevant)
      * LLM re-ranks the borderline/disagreement subset (done by the skill, not here)
  - BM25 (k1=1.5, b=0.75) is the lexical channel — matches WoS's internal ranking.
  - SPECTER2 (allenai/specter2_base) is the semantic channel; encodes
    "<title> [SEP] <abstract>" per the SPECTER convention.
  - ASReview's Tfidf (vendored) is used ONLY for candidate-term extraction in
    `suggest` (Rocchio term scoring) — not as a BM25 substitute.
  - The NConsecutiveIrrelevant stopper (vendored) implements stopping rule 3.

Python note: numpy import crashes on Python 3.14 + numpy 2.4 in this env
(a BLAS FPE bug). Run with Python 3.11/3.12:
    uv run --no-project --python 3.11 --with numpy --with sentence-transformers \
        python relevance.py score --pool <pool.json> --topic "<...>" --round 1
"""

import argparse
import json
import math
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


# --------------------------------------------------------------------------- #
# text utils
# --------------------------------------------------------------------------- #
STOPWORDS = set("""
a an the of and or not to in on for with by from as is are was were be been being
this that these those it its their our we i you they he she his her our your
at into over under between within without via per using based using used use
study studies research paper article review approach method methods result results
show shown propose proposed demonstrate demonstrate present introduces introduce
which while however therefore thus hence moreover furthermore also can could may
might will would should shall do does did done has have had having
""".split())

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]+|\d+")


def tokenize(text):
    if not text:
        return []
    toks = TOKEN_RE.findall(text.lower())
    return [t for t in toks if t not in STOPWORDS and len(t) > 1]


def doc_text(entry):
    """Concatenate the text fields used for lexical scoring."""
    parts = [entry.get("title") or "",
             entry.get("abstract") or ""]
    parts.extend(entry.get("author_keywords") or [])
    return " ".join(p for p in parts if p)


# --------------------------------------------------------------------------- #
# BM25 (lexical channel)
# --------------------------------------------------------------------------- #
class BM25:
    def __init__(self, k1=1.5, b=0.75):
        self.k1 = k1
        self.b = b

    def fit(self, docs_tokens):
        self.docs = docs_tokens
        self.N = len(docs_tokens)
        self.dl = [len(d) for d in docs_tokens]
        self.avgdl = (sum(self.dl) / self.N) if self.N else 0.0
        df = Counter()
        for d in docs_tokens:
            for t in set(d):
                df[t] += 1
        self.df = df
        # idf with +1 smoothing (BM25+ style, never negative)
        self.idf = {t: math.log(1 + (self.N - n + 0.5) / (n + 0.5))
                    for t, n in df.items()}

    def score(self, query_tokens, idx):
        d = self.docs[idx]
        dl = self.dl[idx] or 0
        denom_norm = self.k1 * (1 - self.b + self.b * (dl / self.avgdl if self.avgdl else 0))
        freq = Counter(d)
        s = 0.0
        for q in query_tokens:
            f = freq.get(q, 0)
            if f == 0:
                continue
            idf = self.idf.get(q, 0.0)
            s += idf * (f * (self.k1 + 1)) / (f + denom_norm)
        return s


def minmax(vals):
    if not vals:
        return []
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-9:
        return [0.5] * len(vals)
    return [(v - lo) / (hi - lo) for v in vals]


# --------------------------------------------------------------------------- #
# SPECTER2 (semantic channel) — lazy import; downloads weights on first run
# --------------------------------------------------------------------------- #
_SPECTER = None

# Files a self-contained local model dir must contain (the HF "main" snapshot).
_MODEL_FILES = ("config.json", "tokenizer_config.json", "vocab.txt")


def _local_model_dir():
    """Resolve a bundled/offline model directory, or None to use the HF hub.

    Priority:
      1. $WOS_SPECTER_PATH (explicit override)
      2. <deps_root>/models/specter2_base/  (shared dependency root — survives
         skill redeploys; populated by `rs deps model`)
      3. <skill>/models/specter2_base/  (legacy bundled copy, still supported)
    Returns an absolute path string if a usable dir is found, else None.
    """
    cand = []
    env = os.environ.get("WOS_SPECTER_PATH", "").strip()
    if env:
        cand.append(env)
    deps_root = (os.environ.get("RS_DEPS_ROOT")
                 or os.environ.get("RESEARCH_SKILLS_HOME")
                 or "").strip()
    if not deps_root:
        default = os.path.join(os.path.expanduser("~"),
                               "research-skills-dependencies")
        if os.path.isdir(default):
            deps_root = default
    if deps_root:
        cand.append(os.path.join(deps_root, "models", "specter2_base"))
    here = os.path.dirname(os.path.abspath(__file__))
    cand.append(os.path.join(os.path.dirname(here), "models", "specter2_base"))
    for d in cand:
        if os.path.isdir(d) and all(
                os.path.exists(os.path.join(d, f)) for f in _MODEL_FILES):
            return os.path.abspath(d)
    return None


def get_specter():
    global _SPECTER
    if _SPECTER is not None:
        return _SPECTER
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        sys.exit("error: sentence-transformers not installed. Run with "
                 "`uv run --no-project --python 3.11 --with sentence-transformers "
                 "--with numpy python ...`")
    local = _local_model_dir()
    if local:
        # A bundled/offline model dir was found: load from the path directly and
        # forbid any network lookup so it works on a fully air-gapped machine.
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        sys.stderr.write("[info] loading SPECTER2 from local dir: {}\n".format(local))
        _SPECTER = SentenceTransformer(local)
        return _SPECTER
    # No bundled model: load by repo id (uses HF cache, downloads on first run).
    # This machine can reach HF through its local proxy (verified); if HF is
    # blocked, set HF_ENDPOINT to a mirror (e.g. https://hf-mirror.com) or unset
    # HTTP_PROXY/HTTPS_PROXY. Weights cache in ~/.cache/huggingface. For an
    # offline deploy, copy the model into <skill>/models/specter2_base/ instead
    # (see references/deployment.md).
    sys.stderr.write("[info] no bundled model; loading allenai/specter2_base from "
                     "HF (first run downloads weights; set "
                     "HF_ENDPOINT=https://hf-mirror.com if HF is blocked)...\n")
    _SPECTER = SentenceTransformer("allenai/specter2_base")
    return _SPECTER


def specter_embed_texts(texts):
    """Encode a list of strings with SPECTER2. Returns numpy array (n, 768)."""
    import numpy as np
    model = get_specter()
    # SPECTER expects title[SEP]abstract; for a bare query/topic we pass it as-is.
    embs = model.encode(texts, convert_to_numpy=True, show_progress_bar=False,
                        normalize_embeddings=True)
    return np.asarray(embs, dtype="float32")


def cosine_to_query(doc_embs, query_emb):
    """doc_embs (n,d) normalized, query_emb (d,) normalized -> cosines (n,)."""
    import numpy as np
    if doc_embs.size == 0:
        return np.zeros((0,), dtype="float32")
    q = query_emb / (np.linalg.norm(query_emb) + 1e-9)
    return doc_embs @ q


# --------------------------------------------------------------------------- #
# pool helpers (lightweight; wos_pool.py owns the canonical pool)
# --------------------------------------------------------------------------- #
def load_pool(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_pool(path, pool):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(pool, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _protocol(pool):
    return pool.get("meta", {}).get("protocol", {}) or {}


def _budget(pool):
    return _protocol(pool).get("budget", {}) or {}


def _tau(pool, default=0.6):
    return _budget(pool).get("tau", default)


# --------------------------------------------------------------------------- #
# score
# --------------------------------------------------------------------------- #
def cmd_score(args):
    pool = load_pool(args.pool)
    entries = pool["entries"]
    # score entries added this round (or all unscored if --all)
    if args.all:
        targets = [e for e in entries]
    else:
        targets = [e for e in entries if e.get("relevance_score") is None]
    if not targets:
        print("score: nothing to score (all entries already have relevance_score).")
        return 0

    # --- BM25 lexical channel ---
    docs_tokens = [tokenize(doc_text(e)) for e in targets]
    bm = BM25(k1=1.5, b=0.75)
    bm.fit(docs_tokens)
    q_toks = tokenize(args.topic)
    bm25_raw = [bm.score(q_toks, i) for i in range(len(targets))]
    bm25_norm = minmax(bm25_raw)

    # --- SPECTER2 semantic channel ---
    import numpy as np
    if args.no_sem:
        sem_cos = [0.0] * len(targets)
        centroid_ready = False
    else:
        spec_texts = ["{} [SEP] {}".format(e.get("title") or "", e.get("abstract") or "")
                      for e in targets]
        # query encoded as the topic sentence (no [SEP])
        all_texts = [args.topic] + spec_texts
        embs = specter_embed_texts(all_texts)
        query_emb = embs[0]
        doc_embs = embs[1:]
        sem_cos = list(cosine_to_query(doc_embs, query_emb))
        # SPECTER cosines are in [-1,1] but mostly positive; clip to [0,1]
        sem_cos = [max(0.0, min(1.0, float(c))) for c in sem_cos]
        centroid_ready = True

    # --- fuse ---
    w_bm, w_sem = args.w_bm25, args.w_sem
    for i, e in enumerate(targets):
        b = bm25_norm[i]
        s = sem_cos[i]
        # degrade-score rule: entries without an abstract get only the lexical
        # channel on title+keywords; penalize so they don't dominate Q.
        if not (e.get("abstract") or "").strip():
            # no abstract: rely on bm25 (title+keywords) only, penalized
            per_doc = 0.7 * b
            comp = {"bm25": round(b, 4), "sem": None, "disagreement": 0.0,
                    "note": "no_abstract_degraded"}
        else:
            per_doc = w_bm * b + w_sem * s
            comp = {"bm25": round(b, 4), "sem": round(s, 4),
                    "disagreement": round(abs(b - s), 4)}
        e["relevance_score"] = round(float(per_doc), 4)
        e["relevance_components"] = comp
        if args.round is not None:
            e["query_round"] = args.round

    save_pool(args.pool, pool)
    # summary
    scored = [e["relevance_score"] for e in targets]
    tau = _tau(pool)
    ge = sum(1 for v in scored if v >= tau)
    print("score: {} entries (round={}) | mean={:.3f} max={:.3f} | >=tau({})={}".format(
        len(scored), args.round, sum(scored) / len(scored), max(scored),
        tau, ge))
    # flag borderline/disagreement for LLM re-ranking
    border = [e["id"] for e in targets
              if (e.get("abstract") and (
                  abs((e["relevance_components"].get("bm25") or 0) -
                      (e["relevance_components"].get("sem") or 0)) > 0.2
                  or abs(e["relevance_score"] - tau) <= 0.1))]
    if border:
        print("  borderline/disagreement (route to LLM re-rank): " + ", ".join(border))
    return 0


# --------------------------------------------------------------------------- #
# quality (set-level Q)
# --------------------------------------------------------------------------- #
def cmd_quality(args):
    import numpy as np
    pool = load_pool(args.pool)
    entries = pool["entries"]
    round_n = args.round
    tau = _tau(pool)
    # consider entries from this round (or all scored if --all)
    if args.all:
        scored = [e for e in entries if e.get("relevance_score") is not None]
    else:
        scored = [e for e in entries
                  if e.get("relevance_score") is not None
                  and e.get("query_round") == round_n]
    if not scored:
        print("quality: no scored entries for round {} (run `score --round {}` first).".format(
            round_n, round_n))
        return 0

    per_docs = [e["relevance_score"] for e in scored]
    K = args.top_k if args.top_k else 50
    K = min(K, len(per_docs))
    topk_score = float(sum(sorted(per_docs, reverse=True)[:K]) / K) if K else 0.0
    share_relevant = float(sum(1 for v in per_docs if v >= tau) / len(per_docs))

    # centroid cosine (semantic) — recompute on the round's docs vs topic
    topic = args.topic or _protocol(pool).get("question", "")
    centroid_cos = 0.0
    kw_jaccard = 0.0
    if args.no_sem:
        sys.stderr.write("[info] --no-sem: skipping centroid_cos (set to 0)\n")
    else:
        try:
            spec_texts = ["{} [SEP] {}".format(e.get("title") or "", e.get("abstract") or "")
                          for e in scored]
            embs = specter_embed_texts([topic] + spec_texts)
            q = embs[0]
            centroid = embs[1:].mean(axis=0)
            nq = np.linalg.norm(q)
            nc = np.linalg.norm(centroid)
            centroid_cos = float((q @ centroid) / (nq * nc + 1e-9)) if nq and nc else 0.0
            centroid_cos = max(0.0, min(1.0, centroid_cos))
        except SystemExit:
            raise
        except Exception as e:
            sys.stderr.write("[warn] centroid_cos failed: {}\n".format(type(e).__name__))

    # keyword jaccard: query tokens vs aggregate doc tokens (top-frequency)
    qset = set(tokenize(topic))
    agg = Counter()
    for e in scored:
        agg.update(tokenize(doc_text(e)))
    # take top 50 doc terms by frequency as the "aggregate keyword set"
    dset = {t for t, _ in agg.most_common(50)}
    if qset or dset:
        inter = len(qset & dset)
        union = len(qset | dset)
        kw_jaccard = float(inter / union) if union else 0.0

    Q = (0.35 * topk_score + 0.30 * share_relevant
         + 0.25 * centroid_cos + 0.10 * kw_jaccard)
    comps = {"topk_score": round(topk_score, 4),
             "share_relevant": round(share_relevant, 4),
             "centroid_cos": round(centroid_cos, 4),
             "kw_jaccard": round(kw_jaccard, 4)}

    # append / update iteration record
    iters = pool.setdefault("iterations", [])
    prev = next((it for it in iters if it.get("round") == round_n), None)
    delta = None
    if len(iters) >= 1:
        prevQ = iters[-1].get("Q") if iters[-1].get("round") != round_n else None
        if prevQ is None and len(iters) >= 2:
            prevQ = iters[-2].get("Q")
        if prevQ is not None:
            delta = round(Q - prevQ, 4)
    rec = {
        "round": round_n,
        "query": args.query or (prev or {}).get("query", ""),
        "records_found": args.records_found if args.records_found is not None
                         else (prev or {}).get("records_found"),
        "records_added": len(scored) if prev is None else prev.get("records_added", len(scored)),
        "Q": round(Q, 4),
        "Q_components": comps,
        "delta_Q": delta,
        "refinement": (prev or {}).get("refinement", {}),
        "stop_reason": (prev or {}).get("stop_reason"),
    }
    if prev:
        prev.update(rec)
    else:
        iters.append(rec)
    save_pool(args.pool, pool)

    print("quality round {}: Q={:.4f} (Δ={}) | topk={:.3f} share={:.3f} centroid={:.3f} jaccard={:.3f}".format(
        round_n, Q, delta, topk_score, share_relevant, centroid_cos, kw_jaccard))
    # stopping hints
    q_thr = _budget(pool).get("Q_threshold")
    stop = None
    if q_thr is not None and Q >= q_thr:
        stop = "Q_threshold_reached ({:.3f}>={})".format(Q, q_thr)
    elif delta is not None and abs(delta) < args.epsilon and round_n >= 2:
        stop = "converged (|ΔQ|={:.4f} < {})".format(abs(delta), args.epsilon)
    if stop:
        print("  STOP hint: " + stop)
    return 0


# --------------------------------------------------------------------------- #
# suggest (Rocchio-style query rewrite hints)
# --------------------------------------------------------------------------- #
def cmd_suggest(args):
    from asreview_compat.feature_extractors import Tfidf
    import numpy as np
    pool = load_pool(args.pool)
    entries = pool["entries"]
    round_n = args.round
    scored = [e for e in entries
              if e.get("relevance_score") is not None
              and (e.get("query_round") == round_n or args.all)]
    if len(scored) < 4:
        print("suggest: need >=4 scored entries (have {} for round {}).".format(
            len(scored), round_n))
        return 0
    tau = _tau(pool)
    scored.sort(key=lambda e: e["relevance_score"], reverse=True)
    k = max(2, min(args.k, len(scored) // 3))
    Dr = scored[:k]            # pseudo-relevant
    Dnr = scored[-k:]          # pseudo-irrelevant

    # build a dataframe-like dict for the vendored Tfidf TextMerger
    import pandas as pd
    all_idx = list(range(len(scored)))
    df = pd.DataFrame({
        "title": [e.get("title") or "" for e in scored],
        "abstract": [e.get("abstract") or "" for e in scored],
    })
    # ELAS u4 config: ngram (1,2), sublinear_tf, max_df 0.95
    fe = Tfidf(columns=["title", "abstract"], ngram_range=(1, 2),
               sublinear_tf=True, max_df=0.95, min_df=1, stop_words="english")
    fm = fe.fit_transform(df)
    vocab = fe.named_steps["tfidf"].vocabulary_
    idf = fe.named_steps["tfidf"].idf_

    Dr_rows = set(i for i, e in enumerate(scored) if e in Dr)
    Dnr_rows = set(i for i, e in enumerate(scored) if e in Dnr)

    # mean tf-idf per term in Dr and Dnr
    n_dr = max(1, len(Dr_rows))
    n_dnr = max(1, len(Dnr_rows))
    sum_dr = np.zeros(len(vocab))
    sum_dnr = np.zeros(len(vocab))
    for i in Dr_rows:
        row = fm[i]
        if hasattr(row, "toarray"):
            row = row.toarray().ravel()
        sum_dr += np.asarray(row).ravel()
    for i in Dnr_rows:
        row = fm[i]
        if hasattr(row, "toarray"):
            row = row.toarray().ravel()
        sum_dnr += np.asarray(row).ravel()
    mean_dr = sum_dr / n_dr
    mean_dnr = sum_dnr / n_dnr

    # Rocchio term score: beta*Dr - gamma*Dnr ; rank
    beta, gamma = 0.75, 0.20
    term_scores = beta * mean_dr - gamma * mean_dnr

    inv_vocab = {i: t for t, i in vocab.items()}
    # expansion candidates: high positive score, present in Dr, not already in query
    q_terms = set(tokenize(args.topic or _protocol(pool).get("question", "")))
    expansion = []
    for i in range(len(vocab)):
        if mean_dr[i] <= 0:
            continue
        t = inv_vocab[i]
        if t in q_terms:
            continue
        if " " in t:  # ngram — keep as a phrase candidate
            expansion.append((t, float(term_scores[i]), int(sum_dr[i] > 0)))
        else:
            expansion.append((t, float(term_scores[i]), int(sum_dr[i] > 0)))
    expansion.sort(key=lambda x: x[1], reverse=True)

    # exclusion candidates: high in Dnr, near-zero in Dr
    exclusion = []
    for i in range(len(vocab)):
        if mean_dnr[i] <= 0 or mean_dr[i] > 1e-6:
            continue
        t = inv_vocab[i]
        exclusion.append((t, float(mean_dnr[i])))
    exclusion.sort(key=lambda x: x[1], reverse=True)

    n_exp = args.n_expansion or 8
    n_exc = args.n_exclusion or 5
    exp_out = [t for t, _, _ in expansion[:n_exp]]
    exc_out = [t for t, _ in exclusion[:n_exc]]

    # store into the iteration record's refinement field
    iters = pool.setdefault("iterations", [])
    rec = next((it for it in iters if it.get("round") == round_n), None)
    if rec is None:
        rec = {"round": round_n, "query": ""}
        iters.append(rec)
    rec.setdefault("refinement", {})
    rec["refinement"]["expansion"] = exp_out
    rec["refinement"]["exclusion"] = exc_out
    save_pool(args.pool, pool)

    print("suggest round {} (Dr={}, Dnr={})".format(round_n, len(Dr_rows), len(Dnr_rows)))
    print("  expansion (add as OR / synonyms):")
    for t, sc, _ in expansion[:n_exp]:
        print("    + {}  (score {:.4f})".format(t, sc))
    print("  exclusion (wrap in NOT):")
    for t, sc in exclusion[:n_exc]:
        print("    - {}  (dnr-weight {:.4f})".format(t, sc))
    return 0


# --------------------------------------------------------------------------- #
def build_parser():
    p = argparse.ArgumentParser(description="Unsupervised relevance scoring for wos-research.")
    p.add_argument("--pool", default="pool.json")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("score", help="per-doc BM25+SPECTER2 relevance -> pool")
    s.add_argument("--topic", required=True, help="the focused topic sentence (query embedding + BM25 query)")
    s.add_argument("--round", type=int, default=None)
    s.add_argument("--all", action="store_true", help="rescore all entries, not just unscored")
    s.add_argument("--no-sem", action="store_true", help="skip SPECTER2 (BM25 only)")
    s.add_argument("--w-bm25", type=float, default=0.5)
    s.add_argument("--w-sem", type=float, default=0.5)
    s.set_defaults(func=cmd_score)

    s = sub.add_parser("quality", help="set-level Q for a round -> pool.iterations")
    s.add_argument("--topic", default=None, help="topic sentence (defaults to protocol.question)")
    s.add_argument("--round", type=int, required=True)
    s.add_argument("--query", default=None, help="the TS= query used this round (audit)")
    s.add_argument("--records-found", type=int, default=None)
    s.add_argument("--top-k", type=int, default=None)
    s.add_argument("--epsilon", type=float, default=0.03, help="convergence threshold on |ΔQ|")
    s.add_argument("--all", action="store_true", help="use all scored entries, not just this round")
    s.add_argument("--no-sem", action="store_true", help="skip SPECTER2 centroid (BM25/Jaccard only Q)")
    s.set_defaults(func=cmd_quality)

    s = sub.add_parser("suggest", help="Rocchio expansion/exclusion terms -> pool")
    s.add_argument("--round", type=int, required=True)
    s.add_argument("--topic", default=None)
    s.add_argument("--k", type=int, default=10, help="top/bottom k pseudo-labelled docs")
    s.add_argument("--n-expansion", type=int, default=8)
    s.add_argument("--n-exclusion", type=int, default=5)
    s.add_argument("--all", action="store_true")
    s.set_defaults(func=cmd_suggest)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
