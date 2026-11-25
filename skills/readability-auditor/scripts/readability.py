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
    readability.py surface --review wd/review.md --dossier dj.json [--out s.json]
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

# Publication surface (post-strip review.md) — Fast Track (§4.1). Mirror the
# blacklist in references/internal-language-leakage.md and prose-editor/references/publication-surface.md.
TABLE_MAX_COLS = 6      # >6 columns: wide table (medium alert) — body only
FIXED_TABLE_COLS = 3    # template fixed columns (直接性/主要边界/本项目角色)
# STRONG = internal-schema machinery leaking into the human surface (high, fail-closed).
SURFACE_BLACKLIST_STRONG = [
    "claim_id", "dossier", "warrant", "warrants", "reader_question",
    "citation_budget", "sota_evidence_class", "fragmented_evidence",
    "@claim", "@strength", "message-map", "message_map", "text-plan", "text_plan",
    "machine audit view", "机器审计视图",
]
# WEAK = template phrasing leftovers (medium, alert only).
SURFACE_BLACKLIST_WEAK = ["不再重复", "第二组织轴线"]
WRITING_GUIDE_MARKERS = ["写作指引", "完稿后连同本行删除", "完稿后连同本行一并删除"]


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


# ---------------------------------------------------------------------------
# Fast Track (§4.1): publication-surface check + wide-table check.
# `scan_table_width` runs on the DRAFT (surface also re-runs it on the final
# review.md); `scan_surface` runs ONLY on the post-strip review.md — the draft
# legitimately contains the template writing-guide block (dossier/message-map/…)
# which must not trigger the blacklist.
# ---------------------------------------------------------------------------

def _body_region(text):
    """The main-text region of a review: everything before '## 附录' (if any).
    Appendix B is the template-sanctioned machine view — blacklist + table-width
    rules do not apply there (S1/S5 exemption)."""
    m = re.search(r"^#{1,6}\s*附录", text, re.M)
    return text[:m.start()] if m else text


def _strip_writing_guide(text):
    """Blank out the template writing-guide block (starts with '**写作指引' and
    runs until the next blank line / section heading) so blacklist scans do not
    flag words that legitimately live in the guide (which 'surface-writing-guide-residue'
    catches separately on the final review.md)."""
    return re.sub(r"\*\*写作指引.*?(\n\n|(?=^#))", "\n\n", text, flags=re.S | re.M)


def _parse_tables(text):
    """Parse markdown tables into [{index, n_cols, header, row_count}]. Pure
    stdlib; escape-aware cell split (escaped bar does not split); skips
    separator rows; only bodies actually containing '|' data rows are counted."""
    out = []
    idx = 0
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not re.match(r"^\s*\|.*\|\s*$", line):
            i += 1
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if not cells or all(re.fullmatch(r":?-{2,}", c) for c in cells):
            i += 1
            continue
        header = cells
        j = i + 1
        rows = 0
        ncols = len(header)
        while j < len(lines):
            l2 = lines[j]
            if not re.match(r"^\s*\|.*\|\s*$", l2):
                break
            c2 = [c.strip() for c in re.split(r"(?<!\\)\|", l2.strip().strip("|"))]
            if all(re.fullmatch(r":?-{2,}", c) for c in c2):
                j += 1
                continue
            rows += 1
            j += 1
        idx += 1
        out.append({"index": idx, "n_cols": ncols, "header": header, "row_count": rows})
        i = j
    return out


def scan_table_width(text, dossier):
    """Wide-table alert (medium): a comparison table must be ≤ TABLE_MAX_COLS.
    Expected width = FIXED_TABLE_COLS (直接性/主要边界/本项目角色) + len(comparison.criteria);
    '须有表' is triggered only when dossier.comparison.cells exist (mirror of
    missing-comparison-table), so a legit report without cells is never flagged.
    Body region only — appendix machine views are exempt."""
    violations = []
    if not _has_cells(dossier):
        return violations
    criteria = (dossier.get("comparison") or {}).get("criteria") or []
    expected = FIXED_TABLE_COLS + len(criteria)
    body = _body_region(text)
    for t in _parse_tables(body):
        if t["n_cols"] > TABLE_MAX_COLS:
            hint = ""
            if expected <= TABLE_MAX_COLS and t["n_cols"] > expected:
                hint = "（模板契约列数：固定 {} + 判据 {} = {}；超出说明多加了非模板列）".format(
                    FIXED_TABLE_COLS, len(criteria), expected)
            violations.append(_v("medium", "wide-table", "§table{}".format(t["index"]),
                                 "比较表 {} 列（>{} 需拆）{}".format(t["n_cols"], TABLE_MAX_COLS, hint),
                                 "主文留 ≤{} 列的简表，完整判据进附录 B 详细矩阵".format(TABLE_MAX_COLS)))
    return violations


def scan_surface(review_text, dossier):
    """Publication-surface check on the post-strip review.md (Fast Track §4.1).
    S1 blacklist (strong words → high / weak → medium, body region, writing-guide
    block blanked), S2 residual @claim markers (high), S3 writing-guide residue
    (high), S4 heading-skip (medium), S5 wide table (medium), S6 missing decision
    snapshot (high, decision/SOTA reports)."""
    violations = []
    rtype = (dossier.get("header") or {}).get("review_type", "")
    body = _strip_writing_guide(_body_region(review_text))

    found = []
    for w in SURFACE_BLACKLIST_STRONG:
        if w in body:
            found.append(w)
    if found:
        violations.append(_v("high", "surface-blacklist-word", "§surface",
                             "最终成品残留内部 schema 术语：{}".format("、".join(found)),
                             "删除内部术语，改用人类措辞（黑名单见 internal-language-leakage.md）"))
    for w in SURFACE_BLACKLIST_WEAK:
        if w in body:
            violations.append(_v("medium", "surface-blacklist-word", "§surface",
                                 "最终成品残留模板措辞：{}".format(w),
                                 "改写为人类措辞（强 schema 词才拦停；此类为提醒）"))

    mcount = len(MARKER_RE.findall(review_text))
    if mcount:
        violations.append(_v("high", "surface-marker-residue", "§surface",
                             "{} 个 @claim 标记残留（strip 应已删除）".format(mcount),
                             "重新 strip 或检查发布管线——成品不得含内部标记"))

    guide = re.search(r"\*\*写作指引.*?(\n\n|(?=^#))", review_text, re.S | re.M)
    if guide:
        violations.append(_v("high", "surface-writing-guide-residue", "§surface",
                             "模板写作指引块未删除",
                             "删除整块写作指引（含内部术语与字段名）"))

    levels = [len(m.group(1)) for m in re.finditer(r"^(#{1,6})\s+", review_text, re.M)]
    for a, b in zip(levels, levels[1:]):
        if b - a > 1:
            violations.append(_v("medium", "heading-skip", "§headings",
                                 "标题层级从 H{} 跳到 H{}".format(a, b),
                                 "补中间层级或降级标题"))
            break

    violations += scan_table_width(review_text, dossier)

    if rtype in ("decision_review", "state_of_the_art"):
        if not re.search(r"决策摘要|执行摘要|摘要|decision snapshot", _body_region(review_text)[:1600], re.I):
            violations.append(_v("high", "surface-missing-summary", "§head",
                                 "决策/SOTA 报告开篇缺决策摘要",
                                 "据最终正文重写决策摘要（摘要后置）"))
    return violations


def cmd_surface(args):
    review_text = _read_text(args.review, "review.md")
    dossier = _load_json(args.dossier, "review-dossier.json")
    violations = scan_surface(review_text, dossier)
    summary = {"high": 0, "medium": 0, "low": 0}
    for v in violations:
        summary[v.get("severity", "low")] = summary.get(v.get("severity", "low"), 0) + 1
    ok = summary["high"] == 0
    report = {"status": "pass" if ok else "fail", "summary": summary,
              "checks": ["blacklist", "marker-residue", "writing-guide-residue",
                         "heading-skip", "table-width", "decision-snapshot"],
              "violations": violations}
    adir = _audit_dir(args)
    os.makedirs(adir, exist_ok=True)
    out = args.out or os.path.join(adir, "surface-check.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("surface check: {} — high={} medium={} low={}".format(
        report["status"].upper(), summary["high"], summary["medium"], summary["low"]))
    for v in violations:
        print("  [{}] {} @ {} — {}".format(v.get("severity"), v.get("type"),
                                           v.get("location", ""), v.get("message", "")))
    print("wrote {}".format(out))
    if not ok:
        sys.exit("\nFAIL(surface check): the publication surface leaks internal machinery — "
                 "fix the blacklist/marker/guide/summary issues before publishing")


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


# ---------------------------------------------------------------------------
# Narrative Selection v1 (plan doc 20260807 §10): draft-realization checks —
# does the DRAFT honour writing/narrative-plan.json? Only run when a narrative
# plan is supplied (required when dossier.writing_pipeline.narrative_planning ==
# selection_v1). Legacy runs pass no --narrative-plan and are unaffected.
# ---------------------------------------------------------------------------

def _heading_iter(text):
    return [(m.start(), len(m.group(1)), m.group(2).strip())
            for m in re.finditer(r"^(#{1,6})\s+(.*)$", text, re.M)]


def _span_after_heading(text, pattern):
    heads = _heading_iter(text)
    for i, (pos, _lv, txt) in enumerate(heads):
        if re.search(pattern, txt, re.I):
            nxt = heads[i + 1][0] if i + 1 < len(heads) else len(text)
            return (pos, nxt)
    return None


def _marker_regions(text):
    """Classify every @claim marker into a markdown region (§10.2): summary /
    body / markdown table / appendix / coverage limitations. Returns
    (claim_id -> set(region), claim_id -> body-prose occurrence count)."""
    m = re.search(r"^#{1,6}\s*附录", text, re.M)
    ap = m.start() if m else None
    sm = _span_after_heading(text, r"决策摘要|执行摘要|摘要|decision snapshot")
    cov = _span_after_heading(text, r"覆盖局限|coverage limitation")
    regions, body_count = {}, {}
    for mk in MARKER_RE.finditer(text):
        cid, o = mk.group(1), mk.start()
        ls = text.rfind("\n", 0, o) + 1
        le = text.find("\n", o)
        line = text[ls:(le if le != -1 else len(text))]
        if re.match(r"^\s*\|", line):
            reg = "table"
        elif ap is not None and o >= ap:
            reg = "appendix"
        elif sm and sm[0] <= o < sm[1]:
            reg = "summary"
        elif cov and cov[0] <= o < cov[1]:
            reg = "coverage"
        else:
            reg = "body"
        regions.setdefault(cid, set()).add(reg)
        if reg == "body":
            body_count[cid] = body_count.get(cid, 0) + 1
    return regions, body_count


def _nsel_max_main(dossier):
    ns = (dossier.get("writing_pipeline") or {}).get("narrative_selection") or {}
    return int(ns.get("max_main_table_criteria", 3))


def scan_narrative_realization(text, np_doc, dossier, mm):
    """Audit that the draft executed the approved narrative plan (§10.2)."""
    V = []
    dispo = {d.get("claim_id"): d for d in (np_doc.get("claim_dispositions") or [])}
    regions, body_count = _marker_regions(text)
    sm = _span_after_heading(text, r"决策摘要|执行摘要|摘要|decision snapshot")
    for cid, d in dispo.items():
        dest = d.get("primary_destination")
        elig = bool(d.get("summary_eligible"))
        regs = regions.get(cid, set())
        if dest == "audit_only" and regs:
            V.append(_v("high", "narrative-audit-only-in-draft", "§draft",
                        "audit_only claim {} 出现在成稿（marker 泄漏）".format(cid),
                        "从正文/表/摘要移除该 claim 与其标记——audit_only 不进人类报告",
                        protected_claim_ids=[cid]))
        if dest == "omit_with_reason" and regs:
            V.append(_v("high", "narrative-omitted-in-draft", "§draft",
                        "omit_with_reason claim {} 出现在成稿".format(cid),
                        "移除被省略 claim；若确需保留，改其 disposition 后回 PLAN 重跑",
                        protected_claim_ids=[cid]))
        if dest == "main_narrative" and d.get("priority") == "core" and "body" not in regs:
            V.append(_v("high", "core-argument-missing", "§body",
                        "core main_narrative claim {} 在正文缺失".format(cid),
                        "在对应节把该核心 claim 写进正文", protected_claim_ids=[cid]))
        if "summary" in regs and not elig:
            V.append(_v("high", "summary-ineligible-claim", "§summary",
                        "摘要用了 summary_eligible=false 的 claim {}（{}）".format(cid, dest),
                        "摘要只用 summary_eligible 的 main_narrative claim", protected_claim_ids=[cid]))
        if dest == "appendix" and "body" in regs:
            V.append(_v("medium", "appendix-claim-in-body", "§body",
                        "appendix claim {} 出现在正文".format(cid),
                        "把附录细节移回附录，正文不重证", protected_claim_ids=[cid]))
        if dest == "comparison_table" and body_count.get(cid, 0) >= 2:
            V.append(_v("medium", "comparison-prose-duplication", "§body",
                        "comparison_table claim {} 在正文被多次重述（{} 次）".format(cid, body_count.get(cid, 0)),
                        "正文至多一句结论性引用，完整比较留表格", protected_claim_ids=[cid]))
    if mm and sm:
        for t in (mm.get("top_takeaways") or []):
            cids = t.get("claim_ids") or []
            if cids and not any("summary" in regions.get(c, set()) for c in cids):
                V.append(_v("high", "takeaway-not-in-summary", "§summary",
                            "takeaway {} 的 claim {} 未在摘要出现".format(t.get("id", "?"), cids),
                            "把该 takeaway 的结论写进决策摘要（v1 内锁定绑定）"))
    levels = [len(m.group(1)) for m in re.finditer(r"^(#{1,6})\s+", text, re.M)]
    for a, b in zip(levels, levels[1:]):
        if b - a > 1:
            V.append(_v("high", "heading-tree-gap", "§headings",
                        "标题层级从 H{} 跳到 H{}（selection_v1 视为 high）".format(a, b),
                        "补中间层级或降级标题"))
            break
    cs = np_doc.get("comparison_strategy") or {}
    criteria = (dossier.get("comparison") or {}).get("criteria") or []
    if _has_cells(dossier) and len(criteria) > _nsel_max_main(dossier):
        main_crit = cs.get("main_table_criteria") or []
        expected_main = FIXED_TABLE_COLS + len(main_crit)
        for tb in _parse_tables(_body_region(text)):
            if tb["n_cols"] > expected_main:
                V.append(_v("high", "plan-not-realized", "§table{}".format(tb["index"]),
                            "narrative plan 要求拆表（主表判据 {}）但主文表 {} 列 > 预期 {}".format(
                                len(main_crit), tb["n_cols"], expected_main),
                            "主表只保留 main_table_criteria，其余判据进附录 B 详细矩阵"))
                break
    return V


# ---------------------------------------------------------------------------
# Conceptual Architecture v1 (plan doc 20260810 §16): draft-realization checks —
# does the DRAFT realize writing/conceptual-architecture.json? Deterministic part
# only (§16.2): reader-map present, enumeration bold lead-ins signaled, comparison
# caveat precedes the ranking table, planned subheading/table realized. The semantic
# judgments (§16.1: taxonomy drift, axis switch, level conflation) stay the semantic
# sub-agent's job (merged via --subagent). Runs only when --conceptual-architecture
# is supplied (required when dossier.writing_pipeline.conceptual_architecture=conceptual_v1).
# ---------------------------------------------------------------------------

_CAVEAT_CUE = re.compile(r"数量级|不可比|不构成统一|口径不同|不能直接比较|仅作参照|只能作[^。]*参照|并不相同")
_BOLD_LEADIN = re.compile(r"^\s*(?:[-*]\s+)?\*\*[^*\n]+\*\*", re.M)
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$", re.M)


def _norm(s):
    return re.sub(r"\s+", "", s or "")


def _section_region(text, title):
    """(start,end) of the heading whose text matches `title` (either contains the
    other), else None. Lets us scope a check to one section's prose."""
    if not title:
        return None
    heads = _heading_iter(text)
    for i, (pos, _lv, txt) in enumerate(heads):
        if title in txt or txt in title:
            nxt = heads[i + 1][0] if i + 1 < len(heads) else len(text)
            return (pos, nxt)
    return None


def scan_conceptual_realization(text, arch, dossier, text_plan):
    """Audit that the draft realized the approved conceptual architecture (§16.2)."""
    V = []
    tp_title = {s.get("section_id"): s.get("title") for s in (text_plan or {}).get("sections", [])}
    body = _body_region(text)
    for sec in (arch.get("sections") or []):
        sid = sec.get("section_id")
        span = _section_region(text, tp_title.get(sid)) or _section_region(text, sid)
        region = text[span[0]:span[1]] if span else body
        rms = _norm(sec.get("reader_map_sentence"))
        if rms and rms[:16] not in _norm(region):
            V.append(_v("medium", "missing-reader-map", "§{}".format(sid),
                        "节 {} 缺少 reader map 句（进入分类前先说分几轴、每轴几类）".format(sid),
                        "在节首写 reader_map_sentence，先给两轴地图再展开"))
        n_bold = len(_BOLD_LEADIN.findall(region))
        for dc in (sec.get("discourse_commitments") or []):
            typ = dc.get("type")
            if typ == "enumeration":
                cnt = dc.get("count") or len(dc.get("member_ids") or [])
                if isinstance(cnt, int) and cnt >= 3 and n_bold < cnt:
                    V.append(_v("medium", "enumeration-under-signaled", "§{}".format(sid),
                                "enumeration {} 承诺 {} 个一级类，正文只有 {} 个加粗 lead-in（类别藏在长段里）".format(
                                    dc.get("id"), cnt, n_bold),
                                "每个一级类用 **类名** 段首 lead-in 显性化，勿把并列类别塞进一段散文"))
            elif typ == "comparison" and dc.get("pre_caveat_required"):
                tbl = _TABLE_ROW.search(region)
                cue = _CAVEAT_CUE.search(region)
                tbl_off = tbl.start() if tbl else None
                cue_off = cue.start() if cue else None
                if tbl_off is not None and (cue_off is None or cue_off > tbl_off):
                    V.append(_v("high", "comparison-caveat-too-late", "§{}".format(sid),
                                "比较 {} 要求先给不可比 caveat，但排名表出现在 caveat 之前/全无 caveat".format(dc.get("id")),
                                "把可比性 caveat（各路线口径/任务/误差定义不同，数字仅数量级参照）写在排名表之前"))
        for sg in (sec.get("signal_plan") or []):
            kind = sg.get("signal")
            if kind == "subheading" and not _heading_iter(region):
                V.append(_v("medium", "signal-not-realized", "§{}".format(sid),
                            "signal {} 计划用小标题但该节正文无子标题".format(sg.get("id")),
                            "为该目标补一个子标题"))
            elif kind == "comparison_table" and not _TABLE_ROW.search(region):
                V.append(_v("medium", "signal-not-realized", "§{}".format(sid),
                            "signal {} 计划用比较表但该节正文无表格".format(sg.get("id")),
                            "用一张 ≤6 列比较表承载多路线×多属性比较"))
    return V


def _run_scan(args):
    text = _read_text(args.draft)
    dossier = _load_json(args.dossier, "review-dossier.json")
    text_plan = _load_json(args.text_plan, "text-plan.json")
    dv, metrics = scan_density(text)
    sv = scan_structural(text, text_plan, dossier)
    tv = scan_table_width(text, dossier)
    pv = scan_protection(text, _read_text(args.baseline, "baseline")) if (args.baseline and os.path.exists(args.baseline)) else []
    nv = []
    mode = (dossier.get("writing_pipeline") or {}).get("narrative_planning") or "legacy"
    np_path = getattr(args, "narrative_plan", None)
    mm_path = getattr(args, "message_map", None)
    if np_path and os.path.exists(np_path):
        np_doc = _load_json(np_path, "narrative-plan.json")
        mm = _load_json(mm_path, "message-map.json") if (mm_path and os.path.exists(mm_path)) else None
        nv = scan_narrative_realization(text, np_doc, dossier, mm)
    elif mode == "selection_v1":
        # fail-closed: selection_v1 must be audited against its narrative plan
        nv = [_v("high", "narrative-plan-missing", "§plan",
                 "dossier 声明 selection_v1 但未传 --narrative-plan——无法审计信息去向",
                 "传入 <wd>/writing/narrative-plan.json 后重跑 readability gate")]
    cv = []
    ca_mode = (dossier.get("writing_pipeline") or {}).get("conceptual_architecture") or "off"
    ca_path = getattr(args, "conceptual_architecture", None)
    if ca_path and os.path.exists(ca_path):
        arch = _load_json(ca_path, "conceptual-architecture.json")
        cv = scan_conceptual_realization(text, arch, dossier, text_plan)
    elif ca_mode == "conceptual_v1":
        # fail-closed: conceptual_v1 must be audited against its architecture
        cv = [_v("high", "conceptual-architecture-missing", "§plan",
                 "dossier 声明 conceptual_v1 但未传 --conceptual-architecture——无法审计概念结构是否兑现",
                 "传入 <wd>/writing/conceptual-architecture.json 后重跑 readability gate")]
    return dv + sv + tv + pv + nv + cv, metrics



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
        s.add_argument("--narrative-plan", help="<wd>/writing/narrative-plan.json — enables selection_v1 draft-realization checks (required when dossier.writing_pipeline.narrative_planning=selection_v1)")
        s.add_argument("--message-map", help="<wd>/writing/message-map.json — enables the takeaway-in-summary check")
        s.add_argument("--conceptual-architecture", help="<wd>/writing/conceptual-architecture.json — enables conceptual_v1 draft-realization checks (required when dossier.writing_pipeline.conceptual_architecture=conceptual_v1)")
        if name == "gate":
            s.add_argument("--subagent", help="audit/readability-semantic-audit.json from the readability sub-agent")
            s.add_argument("--out", help="merged report (default: <audit dir>/readability-audit.json)")
        s.set_defaults(func=fn)
    s = sub.add_parser("surface", help="publication-surface check on the post-strip review.md (Fast Track §4.1)")
    s.add_argument("--review", required=True, help="<wd>/review.md — the STRIPPED final report")
    s.add_argument("--dossier", required=True, help="<wd>/synthesis/review-dossier.json (header.review_type + comparison.criteria)")
    s.add_argument("--out", help="default: <audit dir>/surface-check.json")
    s.add_argument("--out-dir", help="audit output dir (default: <wd>/audit)")
    s.set_defaults(func=cmd_surface)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
