#!/usr/bin/env python3
"""readability.py — deterministic readability metrics + hard gate for readability-auditor.

The factual auditor (review-auditor) guards that the report is CORRECT; this one guards
that it is READABLE — the two run in parallel on the same draft and optimize different
things (§4.2), so merging them would conflate 'correct' with 'clear'. Two layers, like
review-auditor:
  * DETERMINISTIC (this script): density metrics (paragraph/sentence/parenthesis/citation),
    structural presence (decision snapshot, comparison table when cells exist, section
    realization, heading continuity, unacquired-id list out of main text), and — on the
    v2 pass with --baseline — AUDIT-PROTECTION (the readability revision must not change the
    @claim marker/strength set, drop citations or numbers, or drop channel labels).
  * SEMANTIC (an INDEPENDENT auditor sub-agent): paragraph rhetorical overload, axis
    switching, missing warrants, abstract==body, etc. → audit/readability-semantic-audit.json.

Input contract is draft + text-plan + dossier: 'is there a table', 'did each section
realize its reader_question' are only decidable against the PLAN, so this is a
draft-vs-plan auditor, not draft-scoped. `gate` merges both layers into
audit/readability-audit.json and exits non-zero unless status=pass (metrics are alerts,
§10.4; the high-severity blockers are the unambiguous structural rules + protection +
whatever the semantic auditor rules high).

Pure standard library.

    readability.py scan --draft d.md --text-plan tp.json --dossier dj.json [--baseline v1.md]
    readability.py gate --draft d.md --text-plan tp.json --dossier dj.json [--baseline v1.md] [--subagent s.json] [--out a.json]
"""

import argparse
import json
import os
import re
import sys
from collections import Counter

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# Shared with audit.py — keep the marker/citation grammar identical.
MARKER_RE = re.compile(r"<!--\s*@claim\s+([A-Za-z0-9_\-]+)(?:\s+@strength\s+(\w+))?\s*-->")
_CITE_GROUP = re.compile(r"\[([^\]]*?@[^\]]*?)\]")
_CITE_KEY = re.compile(r"@([A-Za-z0-9_\-]+)")

# Density thresholds (upgrade doc §6.4/§6.5). Mirror in references/density-thresholds.md — change both.
PARA_HARD = 600      # >600 chars: must split (high)
PARA_SOFT = 450      # >450 chars: audit alert (medium)
SENT_HIGH = 150      # >150 chars: alert (medium)
SENT_WARN = 100      # >100 chars: counted only
PAREN_MAX = 3        # >3 parenthetical groups/paragraph: alert
CITE_CLUSTER_MAX = 4  # >4 citation groups/paragraph: citation-wall
UNACQ_BODY_MAX = 8   # >8 unacquired ids in the body: move to appendix
CHANNEL_LABELS = ["工程推断", "项目观察", "待验证假设", "文献证据"]


def _read_text(path, what="draft"):
    if not path or not os.path.exists(path):
        sys.exit("error: {} not found: {}".format(what, path))
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _load_json(path, what="file"):
    if not path or not os.path.exists(path):
        sys.exit("error: {} not found: {}".format(what, path))
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _v(sev, typ, loc, msg, action, **extra):
    d = {"type": typ, "severity": sev, "source": "deterministic",
         "location": loc, "message": msg, "required_action": action}
    d.update(extra)
    return d


def _cites(text):
    ids = []
    for g in _CITE_GROUP.findall(text):
        ids += _CITE_KEY.findall(g)
    return ids


_SKIP_LINE = re.compile(r"^\s*(#{1,6}\s|\||>|[-*+]\s|\d+\.\s|-{3,}\s*$|```)")


def _paragraphs(text):
    """Body prose paragraphs (markers stripped so they don't inflate length; headings/
    tables/quotes/lists/code excluded)."""
    t = MARKER_RE.sub("", text)
    paras = []
    for block in re.split(r"\n\s*\n", t):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        prose = [ln.strip() for ln in lines if not _SKIP_LINE.match(ln)]
        if prose:
            paras.append(" ".join(prose).strip())
    return paras


def _sentences(para):
    return [s.strip() for s in re.split(r"[。！？!?]+", para) if s.strip()]


def scan_density(text):
    paras = _paragraphs(text)
    violations, plens, sent_lens, cg_total = [], [], [], 0
    for i, p in enumerate(paras):
        loc = "§para{}".format(i + 1)
        plen = len(p)
        plens.append(plen)
        if plen > PARA_HARD:
            violations.append(_v("high", "paragraph-overload", loc,
                                 "段落 {} 字符（>{} 必须拆分）".format(plen, PARA_HARD),
                                 "按单一修辞角色拆为 主判断/证据/边界/项目含义 多段"))
        elif plen > PARA_SOFT:
            violations.append(_v("medium", "paragraph-long", loc,
                                 "段落 {} 字符（>{} 触发审计）".format(plen, PARA_SOFT),
                                 "检查是否承担多个修辞任务，考虑拆段"))
        for s in _sentences(p):
            sent_lens.append(len(s))
            if len(s) > SENT_HIGH:
                violations.append(_v("medium", "sentence-too-long", loc,
                                     "句子 {} 字符（>{}）".format(len(s), SENT_HIGH),
                                     "拆句：一句一个主 claim + 一个主要限定 + 一个证据簇"))
        paren = len(re.findall(r"（[^（）]*）", p))
        if paren > PAREN_MAX:
            violations.append(_v("medium", "parenthetical-overload", loc,
                                 "段内 {} 组括号限定（>{}）".format(paren, PAREN_MAX),
                                 "把括号里的限定提为独立句"))
        cg = len(_CITE_GROUP.findall(p))
        cg_total += cg
        if cg > CITE_CLUSTER_MAX:
            violations.append(_v("medium", "citation-wall", loc,
                                 "段内 {} 个引用簇（>{}）".format(cg, CITE_CLUSTER_MAX),
                                 "只保留代表性来源，完整集合留 claim ledger"))
    metrics = {
        "paragraphs": len(paras),
        "paragraphs_over_450": sum(1 for x in plens if x > PARA_SOFT),
        "paragraphs_over_600": sum(1 for x in plens if x > PARA_HARD),
        "max_paragraph_chars": max(plens) if plens else 0,
        "sentences": len(sent_lens),
        "avg_sentence_chars": round(sum(sent_lens) / len(sent_lens), 1) if sent_lens else 0,
        "sentences_over_100": sum(1 for x in sent_lens if x > SENT_WARN),
        "sentences_over_150": sum(1 for x in sent_lens if x > SENT_HIGH),
        "citation_groups": cg_total,
    }
    return violations, metrics


def _has_cells(dossier):
    for alt in ((dossier.get("comparison") or {}).get("alternatives") or {}).values():
        if alt.get("cells"):
            return True
    return False


def scan_structural(text, text_plan, dossier):
    violations = []
    rtype = (dossier.get("header") or {}).get("review_type", "")
    if rtype in ("decision_review", "state_of_the_art"):
        if not re.search(r"决策摘要|执行摘要|摘要|decision snapshot", text[:1600], re.I):
            violations.append(_v("high", "missing-decision-snapshot", "§head",
                                 "决策/SOTA 报告开篇缺决策摘要（一句话结论 + 3–5 关键发现 + 下一步）",
                                 "按 message-map 在开篇补决策摘要"))
    if _has_cells(dossier):
        has_table = (bool(re.search(r"^\s*\|.*\|\s*$", text, re.M))
                     and bool(re.search(r"^\s*\|?\s*:?-{2,}", text, re.M)))
        if not has_table:
            violations.append(_v("high", "missing-comparison-table", "§body",
                                 "dossier.comparison.cells 存在但正文没有比较表",
                                 "据 comparison.cells 生成 行=方案×列=判据 的表"))
    headings = [m.group(2).strip() for m in re.finditer(r"^(#{1,6})\s+(.*)$", text, re.M)]
    hset = set(headings)
    for sec in text_plan.get("sections", []):
        title = (sec.get("title") or "").strip()
        if title and not any(title in h for h in hset):
            violations.append(_v("medium", "section-not-realized", sec.get("section_id", "?"),
                                 "text-plan 的节『{}』未在正文成为标题".format(title),
                                 "补该节标题与内容，或修正 text-plan"))
    levels = [len(m.group(1)) for m in re.finditer(r"^(#{1,6})\s+", text, re.M)]
    for a, b in zip(levels, levels[1:]):
        if b - a > 1:
            violations.append(_v("low", "heading-skip", "§headings",
                                 "标题层级从 H{} 跳到 H{}".format(a, b), "补中间层级或降级标题"))
            break
    unacq = (dossier.get("coverage_limitations") or {}).get("unacquired_ids", [])
    if len(unacq) > UNACQ_BODY_MAX:
        m = re.search(r"附录|appendix", text, re.I)
        body = text[:m.start()] if m else text
        in_body = sum(1 for i in unacq if i and i in body)
        if in_body > UNACQ_BODY_MAX:
            violations.append(_v("high", "unacquired-ids-in-main-text", "§coverage",
                                 "{} 个未获取 ID 出现在正文（应移附录，正文只给计数与'哪些主题证据偏薄'）".format(in_body),
                                 "把完整未获取 ID 清单移入附录 A"))
    return violations


def scan_protection(v2_text, v1_text):
    """v1->v2 diff guard: the readability revision must preserve the facts (§10.2)."""
    violations = []
    m1 = Counter(MARKER_RE.findall(v1_text))
    m2 = Counter(MARKER_RE.findall(v2_text))
    if m1 != m2:
        lost, added = m1 - m2, m2 - m1
        violations.append(_v("high", "marker-set-changed", "§revision",
                             "修订改变了 @claim(id,strength) 标记集合（丢 {} 增 {}）".format(
                                 sum(lost.values()), sum(added.values())),
                             "恢复被删/被改的 claim 标记与强度——修订不得动 claim↔strength"))
    lost_c = set(_cites(v1_text)) - set(_cites(v2_text))
    if lost_c:
        violations.append(_v("high", "citation-lost", "§revision",
                             "修订丢失引用：{}".format(sorted(lost_c)[:6]),
                             "恢复被删引用（拆句/合并不得丢引用）"))
    n1 = Counter(re.findall(r"\d+(?:\.\d+)?", MARKER_RE.sub("", v1_text)))
    n2 = Counter(re.findall(r"\d+(?:\.\d+)?", MARKER_RE.sub("", v2_text)))
    lost_n = n1 - n2
    if lost_n:
        violations.append(_v("high", "number-changed", "§revision",
                             "修订丢失/改变数字：{}".format(list(lost_n.elements())[:6]),
                             "恢复原数字——修订不得改数值"))
    for lab in CHANNEL_LABELS:
        if v1_text.count(lab) > v2_text.count(lab):
            violations.append(_v("high", "channel-label-dropped", "§revision",
                                 "修订减少了通道标签『{}』（{}→{}）".format(
                                     lab, v1_text.count(lab), v2_text.count(lab)),
                                 "恢复三通道/待验证假设标签——为流畅而删标签即越界"))
    return violations


def _audit_dir(args):
    if args.out_dir:
        return args.out_dir
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(args.dossier))), "audit")


def _run_scan(args):
    text = _read_text(args.draft)
    dossier = _load_json(args.dossier, "review-dossier.json")
    text_plan = _load_json(args.text_plan, "text-plan.json")
    dv, metrics = scan_density(text)
    sv = scan_structural(text, text_plan, dossier)
    pv = scan_protection(text, _read_text(args.baseline, "baseline")) if (args.baseline and os.path.exists(args.baseline)) else []
    return dv + sv + pv, metrics


def cmd_scan(args):
    violations, metrics = _run_scan(args)
    adir = _audit_dir(args)
    os.makedirs(adir, exist_ok=True)
    with open(os.path.join(adir, "readability-metrics.json"), "w", encoding="utf-8") as fh:
        json.dump({"metrics": metrics, "violations": violations}, fh, ensure_ascii=False, indent=2)
    print("readability scan: {} violation(s); metrics={}".format(len(violations), json.dumps(metrics, ensure_ascii=False)))
    for v in violations:
        print("  [{}] {} @ {} — {}".format(v["severity"], v["type"], v.get("location", ""), v["message"]))


def cmd_gate(args):
    violations, metrics = _run_scan(args)
    violations = [dict(v) for v in violations]
    if args.subagent and os.path.exists(args.subagent):
        sub = _load_json(args.subagent)
        for v in (sub.get("violations") or []):
            v = dict(v)
            v.setdefault("source", "subagent")
            v.setdefault("severity", "medium")
            v.setdefault("type", "readability-semantic")
            violations.append(v)
    summary = {"high": 0, "medium": 0, "low": 0}
    for v in violations:
        summary[v.get("severity", "low")] = summary.get(v.get("severity", "low"), 0) + 1
    ok = summary["high"] == 0
    report = {"status": "pass" if ok else "fail", "summary": summary,
              "metrics": metrics, "violations": violations}
    adir = _audit_dir(args)
    os.makedirs(adir, exist_ok=True)
    out = args.out or os.path.join(adir, "readability-audit.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("readability audit: {} — high={} medium={} low={}".format(
        report["status"].upper(), summary["high"], summary["medium"], summary["low"]))
    for v in violations:
        print("  [{}] {} {} @ {} — {}".format(v.get("severity"), v.get("source"),
                                              v.get("type"), v.get("location", ""), v.get("message", "")))
    print("wrote {}".format(out))
    if not ok:
        sys.exit("\nFAIL(readability gate): report is correct-but-unreadable — fix high-severity "
                 "readability violations (or revise draft) before publishing")


def build_parser():
    p = argparse.ArgumentParser(description="Deterministic readability metrics + hard gate for readability-auditor.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("scan", cmd_scan), ("gate", cmd_gate)):
        s = sub.add_parser(name, help="deterministic readability checks over the draft (draft vs plan)")
        s.add_argument("--draft", required=True)
        s.add_argument("--text-plan", required=True, help="<wd>/writing/text-plan.json")
        s.add_argument("--dossier", required=True, help="<wd>/synthesis/review-dossier.json")
        s.add_argument("--baseline", help="<wd>/drafts/review-v1.md — enables v1->v2 audit-protection (v2 pass only)")
        s.add_argument("--out-dir", help="audit output dir (default: <wd>/audit)")
        if name == "gate":
            s.add_argument("--subagent", help="audit/readability-semantic-audit.json from the readability sub-agent")
            s.add_argument("--out", help="merged report (default: <audit dir>/readability-audit.json)")
        s.set_defaults(func=fn)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
