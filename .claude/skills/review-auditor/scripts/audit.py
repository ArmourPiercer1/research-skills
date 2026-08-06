#!/usr/bin/env python3
"""audit.py — deterministic auditor + hard gate for review-auditor.

Two layers guard the draft review:
  * DETERMINISTIC (this script): citation audit (orphan + non-fulltext core),
    claim-marker resolution, strong-claim structural check, high-risk comparative
    language, scope-overgeneralization heuristic, coverage-limitations presence.
  * SEMANTIC (an INDEPENDENT auditor sub-agent, spawned by the orchestrator, not
    the writer): claim<->evidence support, missing qualifiers, reverse entailment.
    Its findings arrive as audit/claim-evidence-audit.json.

`gate` merges both into audit/audit.json and exits non-zero unless status=pass.
The block/allow decision is a DETERMINISTIC function over the sub-agent's JSON
(any high-severity finding blocks) — the realistic stand-in for a harness gate.
`strip` refuses to produce the clean review.md unless audit.json says pass; with
`--readability audit/readability-audit.json` it additionally requires the readability
gate to pass, so a clean report is unobtainable without passing BOTH gates.

Pure standard library.

    audit.py scan  --draft d.md --claims c.json --ledger e.jsonl --pool pool.json [--high-risk f]
    audit.py gate  --draft d.md --claims c.json --ledger e.jsonl --pool pool.json --subagent s.json [--out a.json]
    audit.py strip --draft d.md --audit audit/audit.json [--readability audit/readability-audit.json] --out review.md [--force]
"""

import argparse
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

CITE_RE = re.compile(r"\[@([A-Za-z0-9_\-]+)\]")
_CITE_GROUP = re.compile(r"\[([^\]]*?@[^\]]*?)\]")
_CITE_KEY = re.compile(r"@([A-Za-z0-9_\-]+)")
MARKER_RE = re.compile(r"<!--\s*@claim\s+([A-Za-z0-9_\-]+)(?:\s+@strength\s+(\w+))?\s*-->")


def _cites(text):
    ids = []
    for g in _CITE_GROUP.findall(text):
        ids += _CITE_KEY.findall(g)
    return ids

# The authoritative gate word list. references/high-risk-language.md mirrors it
# for humans + the sub-agent; --high-risk <file> extends it (one term per line).
DEFAULT_HIGH_RISK = [
    "最成熟", "最佳", "最优", "最稳健", "最强", "最可靠", "天然绕开", "天然规避",
    "显著优于", "显著好于", "远超", "碾压", "完胜", "唯一可行", "唯一选择",
    "维数稳健", "理论最完整", "无一例外", "必然优于", "本质上更", "完全覆盖",
    "significantly outperform", "state-of-the-art", "strictly better", "the best",
]
UNIVERSAL_TOKENS = ["所有", "一切", "任意", "全部", "普遍", "任何", "总是", "无论",
                    " all ", " every ", " always ", " general "]


def _load_json(path):
    if not path or not os.path.exists(path):
        sys.exit("error: file not found: {}".format(path))
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _load_ledger(path):
    rows = []
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if ln:
                    rows.append(json.loads(ln))
    return rows


def _read_text(path):
    if not path or not os.path.exists(path):
        sys.exit("error: draft not found: {}".format(path))
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _high_risk_terms(extra_path):
    terms = list(DEFAULT_HIGH_RISK)
    if extra_path and os.path.exists(extra_path):
        with open(extra_path, "r", encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if ln and not ln.startswith("#"):
                    terms.append(ln)
    return terms


def _has_direct(claim, ev_by_id):
    return any(ev_by_id.get(e, {}).get("directness") == "direct"
               for e in (claim.get("supporting_evidence") or []))


def _has_direct_acquired(claim, ev_by_id, acq_by_pool):
    for e in (claim.get("supporting_evidence") or []):
        r = ev_by_id.get(e)
        if r and r.get("directness") == "direct" and acq_by_pool.get(r.get("id")) == "acquired":
            return True
    return False


def _marker_after(text, pos, window=260):
    return MARKER_RE.search(text, pos, min(len(text), pos + window))


def deterministic_scan(draft, claims_doc, ledger, pool, high_risk_terms):
    """Return (violations[], gates{}, citation_detail{})."""
    text = draft
    claims = claims_doc.get("claims", [])
    claims_by_id = {c.get("claim_id"): c for c in claims}
    ev_by_id = {r.get("evidence_id"): r for r in ledger if r.get("evidence_id")}
    by_id = {e["id"]: e for e in pool.get("entries", [])}
    included = {e["id"] for e in pool.get("entries", []) if e.get("relevance") == "included"}
    violations = []
    gates = {"orphan_citations": 0, "non_fulltext_core_citations": 0,
             "unsupported_strong_claims": 0, "comparatives_unaudited": 0,
             "coverage_limitations_present": False, "high_severity_unresolved": 0}

    # 1. citation audit (internal — mirrors litpool check --require-fulltext)
    cited = sorted(set(_cites(text)))
    orphans = [c for c in cited if c not in included]
    non_ft = [(c, by_id.get(c, {}).get("acquisition") or "?")
              for c in cited if c in included and by_id.get(c, {}).get("acquisition") != "acquired"]
    gates["orphan_citations"] = len(orphans)
    gates["non_fulltext_core_citations"] = len(non_ft)
    for c in orphans:
        where = "excluded/known" if c in by_id else "UNKNOWN — not in pool"
        violations.append({"type": "orphan-citation", "severity": "high", "source": "deterministic",
                           "message": "[@{}] 不是 included 池条目（{}）".format(c, where),
                           "required_action": "删除或改引已纳入且已获取全文的文献"})
    for c, acq in non_ft:
        violations.append({"type": "non-fulltext-citation", "severity": "high", "source": "deterministic",
                           "message": "[@{}] 被引但全文未获取（acquisition={}）".format(c, acq),
                           "required_action": "换成已获取全文的文献，或先补到全文"})

    # 2. claim-marker resolution
    for cid, _s in MARKER_RE.findall(text):
        if cid not in claims_by_id:
            violations.append({"type": "orphan-marker", "severity": "high", "source": "deterministic",
                               "claim_id": cid, "message": "@claim {} 不在 claim-ledger 中".format(cid),
                               "required_action": "改引真实 claim_id 或移除该标记"})

    # 3. strong-claim structural check
    for c in claims:
        if c.get("strength") == "strong" and not _has_direct_acquired(c, ev_by_id, by_id_acq(by_id)):
            gates["unsupported_strong_claims"] += 1
            violations.append({"type": "unsupported-strong-claim", "severity": "high", "source": "deterministic",
                               "claim_id": c.get("claim_id"),
                               "message": "strong claim 缺少 direct+acquired 支撑",
                               "required_action": "补足直接证据或降级 strength"})

    # 4. high-risk comparative language
    for term in high_risk_terms:
        pos = 0
        while True:
            idx = text.find(term, pos)
            if idx < 0:
                break
            pos = idx + len(term)
            m = _marker_after(text, idx)
            ok = False
            if m:
                c = claims_by_id.get(m.group(1))
                if c and c.get("strength") in ("strong", "moderate") and _has_direct(c, ev_by_id):
                    ok = True
            if not ok:
                gates["comparatives_unaudited"] += 1
                violations.append({"type": "comparative-unaudited", "severity": "high", "source": "deterministic",
                                   "message": "高风险比较词『{}』所在句缺少已裁定(≥moderate 且有 direct 证据)的 "
                                              "claim 标记".format(term.strip()),
                                   "required_action": "补直接比较证据并标注，或改中性表述/降级"})

    # 5. scope-overgeneralization heuristic (universal token over a scoped claim)
    for tok in UNIVERSAL_TOKENS:
        pos = 0
        while True:
            idx = text.find(tok, pos)
            if idx < 0:
                break
            pos = idx + len(tok)
            m = _marker_after(text, idx)
            if m:
                c = claims_by_id.get(m.group(1))
                if c and (c.get("scope") or "").strip():
                    violations.append({"type": "overgeneralization", "severity": "medium",
                                       "source": "deterministic", "claim_id": c.get("claim_id"),
                                       "message": "全称词『{}』陈述了一个带 scope 的条件性 claim（scope: {}）".format(
                                           tok.strip(), (c.get("scope") or "")[:40]),
                                       "required_action": "保留适用范围限定，或改为条件化表述"})

    # 6. coverage-limitations presence
    gates["coverage_limitations_present"] = bool(re.search(r"覆盖局限|coverage limitation", text, re.I))
    if not gates["coverage_limitations_present"]:
        violations.append({"type": "missing-coverage-limitations", "severity": "high", "source": "deterministic",
                           "message": "报告缺少『覆盖局限』小节", "required_action": "补写覆盖局限（含 unacquired）"})

    citation_detail = {"cited": cited, "orphans": orphans,
                       "non_fulltext": [c for c, _ in non_ft],
                       "uncited": sorted(included - set(cited))}
    return violations, gates, citation_detail


def by_id_acq(by_id):
    return {k: v.get("acquisition") for k, v in by_id.items()}


def _audit_dir(args):
    return args.out_dir or os.path.join(
        os.path.dirname(os.path.abspath(args.pool)), "audit")


def cmd_scan(args):
    violations, gates, cites = deterministic_scan(
        _read_text(args.draft), _load_json(args.claims), _load_ledger(args.ledger),
        _load_json(args.pool), _high_risk_terms(args.high_risk))
    adir = _audit_dir(args)
    os.makedirs(adir, exist_ok=True)
    with open(os.path.join(adir, "citation-audit.json"), "w", encoding="utf-8") as fh:
        json.dump(cites, fh, ensure_ascii=False, indent=2)
    print("deterministic scan: {} violation(s)".format(len(violations)))
    for v in violations:
        print("  [{}] {} — {}".format(v["severity"], v["type"], v["message"]))
    print("gates: " + json.dumps(gates, ensure_ascii=False))


def cmd_gate(args):
    violations, gates, cites = deterministic_scan(
        _read_text(args.draft), _load_json(args.claims), _load_ledger(args.ledger),
        _load_json(args.pool), _high_risk_terms(args.high_risk))
    # merge the independent auditor sub-agent's semantic findings
    if args.subagent and os.path.exists(args.subagent):
        sub = _load_json(args.subagent)
        for v in (sub.get("violations") or sub if isinstance(sub, list) else sub.get("violations", [])):
            v = dict(v)
            v.setdefault("source", "subagent")
            v.setdefault("severity", "medium")
            v.setdefault("type", "claim-evidence")
            violations.append(v)
    summary = {"high": 0, "medium": 0, "low": 0}
    for v in violations:
        summary[v.get("severity", "low")] = summary.get(v.get("severity", "low"), 0) + 1
    gates["high_severity_unresolved"] = summary["high"]
    ok = (summary["high"] == 0 and gates["coverage_limitations_present"]
          and gates["orphan_citations"] == 0 and gates["non_fulltext_core_citations"] == 0
          and gates["unsupported_strong_claims"] == 0 and gates["comparatives_unaudited"] == 0)
    report = {"status": "pass" if ok else "fail", "summary": summary,
              "gates": gates, "violations": violations, "citations": cites}
    adir = _audit_dir(args)
    os.makedirs(adir, exist_ok=True)
    out = args.out or os.path.join(adir, "audit.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("audit: {} — high={} medium={} low={}".format(
        report["status"].upper(), summary["high"], summary["medium"], summary["low"]))
    for v in violations:
        print("  [{}] {} {} — {}".format(v.get("severity"), v.get("source"),
                                         v.get("type"), v.get("message", "")))
    print("wrote {}".format(out))
    if not ok:
        sys.exit("\nFAIL(gate): report is not clean — fix violations (or revise draft) before publishing")


def cmd_strip(args):
    if not args.force:
        audit = _load_json(args.audit)
        if audit.get("status") != "pass":
            sys.exit("refusing to strip: factual audit status is {!r}, not 'pass' (use --force to "
                     "override)".format(audit.get("status")))
        if args.readability:
            rd = _load_json(args.readability)
            if rd.get("status") != "pass":
                sys.exit("refusing to strip: readability audit status is {!r}, not 'pass' — BOTH the "
                         "factual and readability gate must pass to produce a clean review.md (use "
                         "--force to override)".format(rd.get("status")))
    text = _read_text(args.draft)
    clean = MARKER_RE.sub("", text)
    clean = re.sub(r"[ \t]+\n", "\n", clean)  # tidy trailing spaces left by removed markers
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(clean)
    print("stripped {} marker(s) -> {}".format(len(MARKER_RE.findall(text)), args.out))


def build_parser():
    p = argparse.ArgumentParser(description="Deterministic auditor + hard gate for review-auditor.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("scan", cmd_scan), ("gate", cmd_gate)):
        s = sub.add_parser(name, help="deterministic checks over the draft")
        s.add_argument("--draft", required=True)
        s.add_argument("--claims", required=True)
        s.add_argument("--ledger", required=True, help="evidence/evidence-ledger.jsonl")
        s.add_argument("--pool", required=True)
        s.add_argument("--high-risk", help="extra high-risk terms file (one per line)")
        s.add_argument("--out-dir", help="audit output dir (default: <pool dir>/audit)")
        if name == "gate":
            s.add_argument("--subagent", help="audit/claim-evidence-audit.json from the auditor sub-agent")
            s.add_argument("--out", help="merged audit report (default: <audit dir>/audit.json)")
        s.set_defaults(func=fn)
    s = sub.add_parser("strip", help="remove @claim markers -> clean review.md (only if audit passed)")
    s.add_argument("--draft", required=True)
    s.add_argument("--audit", required=True, help="audit/audit.json (must be status=pass)")
    s.add_argument("--readability", help="audit/readability-audit.json — if given, BOTH gates must be status=pass")
    s.add_argument("--out", required=True)
    s.add_argument("--force", action="store_true", help="strip even if a gate did not pass")
    s.set_defaults(func=cmd_strip)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
