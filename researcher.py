#!/usr/bin/env python3
"""NichePilot v2: evidence-led problem discovery using free public APIs.

No API keys, paid services, or third-party Python packages are required.
This is a research aid, not an AI model or proof of customer demand.
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
USER_AGENT = "NichePilotResearch/2.0 (public research; contact: repository owner)"
DAYS_BACK = 30
MAX_HN_PER_QUERY = 30
MAX_SE_PER_QUERY = 20

# Queries deliberately target descriptions of friction, not broad trend words.
HN_QUERIES = [
    "wish there was",
    "looking for a tool",
    "how do you manage",
    "alternative to",
    "takes hours",
    "manual process",
    "frustrating",
    "spreadsheet workflow",
]
SE_QUERIES = [
    "manual process",
    "takes too long",
    "alternative tool",
    "automate workflow",
]

STOPWORDS = set("""
a an the and or but if then than so to of in on for from with by at as is are was were
be been being do does did can could should would may might will just not no yes it its
this that these those i me my mine we our you your they them their he she his her
what which who when where why how about into over under after before up down out off
more most less many much very really also only own same other another some any all
there here have has had having get gets got use used using make makes made build builds
built need needs needed want wants wanted looking find found think thought know knows
work works worked working thing things tool tools app apps software service services
""".split())

PAIN_PATTERNS = {
    "repetitive work": r"\b(manual|repetitive|copy.?paste|duplicate|tedious|busywork)\b",
    "time waste": r"\b(takes? (?:hours?|days?|forever)|too long|time.?consuming|waste(?:s|d)? time)\b",
    "missing solution": r"\b(wish there (?:was|were)|does(?:n't| not) exist|no (?:good )?(?:tool|app|way)|looking for (?:a )?(?:tool|app|way))\b",
    "workflow friction": r"\b(frustrat(?:ing|ed)|painful|annoying|clunky|difficult to|struggle|pain point)\b",
    "cost friction": r"\b(expensive|overpriced|costs? too much|too expensive|pricing)\b",
    "reliability": r"\b(broken|unreliable|keeps failing|fails? to|buggy|error)\b",
}
WORKAROUND_RE = re.compile(r"\b(spreadsheet|excel|google sheets|workaround|script|manually|copy.?paste|hack together|zapier)\b", re.I)
PAYMENT_RE = re.compile(r"\b(willing to pay|pay for|paid tool|budget|pricing|subscription|costs? \$|per month)\b", re.I)
URGENCY_RE = re.compile(r"\b(urgent|deadline|blocked|can't ship|cannot ship|business critical|losing customers)\b", re.I)

CATEGORIES = {
    "Developer workflows": r"\b(api|developer|deploy|debug|code|github|database|software|terminal|ci/cd)\b",
    "Small-business operations": r"\b(invoice|customer|client|booking|inventory|shop|small business|freelanc|crm|appointment)\b",
    "Research and information": r"\b(research|source|citation|document|pdf|search|knowledge|notes|information)\b",
    "Education and learning": r"\b(student|teacher|course|learn|learning|homework|classroom|study|education)\b",
    "Data and spreadsheets": r"\b(csv|spreadsheet|excel|google sheets|data cleaning|dashboard|reporting)\b",
    "Personal productivity": r"\b(task|calendar|schedule|habit|focus|attention|productivity|reminder)\b",
    "Other / needs review": r".*",
}

def fetch_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))

def clean_text(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()

def get_hn_items(errors):
    items = {}
    cutoff = int((datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)).timestamp())
    for query in HN_QUERIES:
        params = urllib.parse.urlencode({
            "query": query,
            "tags": "comment",
            "numericFilters": f"created_at_i>{cutoff}",
            "hitsPerPage": MAX_HN_PER_QUERY,
        })
        url = "https://hn.algolia.com/api/v1/search_by_date?" + params
        try:
            payload = fetch_json(url)
            for hit in payload.get("hits", []):
                text = clean_text(hit.get("comment_text") or "")
                title = clean_text(hit.get("story_title") or "")
                if not text or len(text) < 35:
                    continue
                object_id = str(hit.get("objectID", ""))
                if not object_id:
                    continue
                items["hn:" + object_id] = {
                    "source": "Hacker News comments",
                    "title": title or "Hacker News discussion",
                    "text": text[:1800],
                    "url": "https://news.ycombinator.com/item?id=" + object_id,
                    "created": hit.get("created_at", ""),
                    "engagement": int(hit.get("points") or 0),
                }
            time.sleep(0.25)
        except Exception as exc:
            errors.append(f"Hacker News query '{query}': {type(exc).__name__}: {exc}")
    return list(items.values())

def get_stackexchange_items(errors):
    items = {}
    for query in SE_QUERIES:
        params = urllib.parse.urlencode({
            "order": "desc",
            "sort": "creation",
            "q": query,
            "site": "stackoverflow",
            "pagesize": MAX_SE_PER_QUERY,
            "filter": "withbody",
        })
        url = "https://api.stackexchange.com/2.3/search/advanced?" + params
        try:
            payload = fetch_json(url)
            for q in payload.get("items", []):
                qid = str(q.get("question_id", ""))
                if not qid:
                    continue
                body = clean_text(q.get("body", ""))
                items["se:" + qid] = {
                    "source": "Stack Overflow",
                    "title": clean_text(q.get("title", "")),
                    "text": body[:1800],
                    "url": q.get("link", ""),
                    "created": datetime.fromtimestamp(q.get("creation_date", 0), timezone.utc).isoformat(),
                    "engagement": int(q.get("score") or 0),
                    "answers": int(q.get("answer_count") or 0),
                    "tags": q.get("tags", [])[:8],
                }
            time.sleep(0.25)
        except Exception as exc:
            errors.append(f"Stack Exchange query '{query}': {type(exc).__name__}: {exc}")
    return list(items.values())

def classify(text: str) -> str:
    for name, pattern in CATEGORIES.items():
        if re.search(pattern, text, re.I):
            return name
    return "Other / needs review"

def analyse_item(item):
    combined = (item["title"] + " " + item["text"]).lower()
    pain = [name for name, pattern in PAIN_PATTERNS.items() if re.search(pattern, combined, re.I)]
    workaround = bool(WORKAROUND_RE.search(combined))
    payment = bool(PAYMENT_RE.search(combined))
    urgency = bool(URGENCY_RE.search(combined))
    item.update({
        "pain_signals": pain,
        "workaround": workaround,
        "payment_signal": payment,
        "urgency_signal": urgency,
        "category": classify(combined),
    })
    # Transparent heuristic only: not a willingness-to-pay or market-size estimate.
    item["evidence_score"] = min(10, len(pain) * 2 + int(workaround) * 2 + int(payment) + int(urgency))
    return item

def make_clusters(items):
    groups = defaultdict(list)
    for item in items:
        groups[item["category"]].append(item)
    results = []
    for category, group in groups.items():
        group.sort(key=lambda x: (x["evidence_score"], x.get("engagement", 0)), reverse=True)
        pain_items = [x for x in group if x["pain_signals"]]
        sources = sorted({x["source"] for x in pain_items})
        score = min(100, len(pain_items) * 8 + len(sources) * 12 +
                    sum(x["evidence_score"] for x in pain_items[:5]) * 2)
        results.append({
            "category": category,
            "items": group,
            "pain_items": pain_items,
            "source_count": len(sources),
            "score": score,
            "confidence": "Low" if len(pain_items) < 4 or len(sources) < 2 else "Moderate",
        })
    results.sort(key=lambda x: (x["score"], len(x["pain_items"])), reverse=True)
    return results

def esc(value):
    return html.escape(str(value or ""), quote=True)

def build():
    DOCS.mkdir(exist_ok=True)
    errors = []
    collected = get_hn_items(errors) + get_stackexchange_items(errors)
    items = [analyse_item(x) for x in collected]
    # Keep actionable records first; still preserve weak examples in the report.
    items.sort(key=lambda x: (x["evidence_score"], x.get("engagement", 0)), reverse=True)
    clusters = make_clusters(items)
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        "# NichePilot — Problem Discovery Report",
        f"Generated: {generated}",
        f"Collection window: last {DAYS_BACK} days",
        f"Unique discussion items collected: {len(items)}",
        "",
        "> Important: this is a free, rule-based research prototype. It detects language patterns in public discussions; it does not prove customer demand, market size, willingness to pay, or likely income. Scores are prioritization hints, not predictions.",
        "",
        "## Opportunity areas",
        "",
        "| Area | Signal score | Problem-bearing items | Independent sources | Confidence |",
        "|---|---:|---:|---:|---|",
    ]
    for c in clusters:
        lines.append(f"| {c['category']} | {c['score']} | {len(c['pain_items'])} | {c['source_count']} | {c['confidence']} |")
    lines += ["", "## Evidence to inspect", ""]
    for c in clusters:
        if not c["pain_items"]:
            continue
        lines += [f"### {c['category']} — {c['confidence']} confidence", ""]
        for item in c["pain_items"][:8]:
            flags = ", ".join(item["pain_signals"]) or "no explicit pain phrase"
            extra = []
            if item["workaround"]: extra.append("workaround mentioned")
            if item["payment_signal"]: extra.append("payment/pricing language")
            if item["urgency_signal"]: extra.append("urgency language")
            suffix = "; ".join(extra)
            lines.append(f"- **[{item['title'] or 'Untitled discussion'}]({item['url']})** — {item['source']}; evidence score {item['evidence_score']}/10; {flags}" + (f"; {suffix}" if suffix else ""))
            excerpt = item["text"][:380].replace("\n", " ")
            lines.append(f"  - Excerpt: {excerpt}")
        lines.append("")
    lines += ["## Collection status", ""]
    lines.append(f"- Hacker News: {'collected items' if any(x['source'].startswith('Hacker') for x in items) else 'no items returned'}")
    lines.append(f"- Stack Overflow: {'collected items' if any(x['source'] == 'Stack Overflow' for x in items) else 'no items returned'}")
    if errors:
        lines += ["", "### Fetch warnings", ""]
        lines.extend(f"- {e}" for e in errors[:20])
    lines += [
        "",
        "## Human validation checklist",
        "",
        "1. Open at least five linked discussions in the strongest area.",
        "2. Record the exact job/problem, who experiences it, and how often.",
        "3. Identify current workaround and what it costs in time or money.",
        "4. Search for existing products and note why they fail these users.",
        "5. Ask real target users whether they would try a small solution; do not assume.",
        "6. Build only after several independent people confirm the same problem.",
        "",
        "## Method and limitations",
        "",
        "- Sources: Hacker News public Algolia API and Stack Exchange public API (Stack Overflow site).",
        "- Query phrases seek problem descriptions; API results are not a representative sample.",
        "- A single person can write multiple posts; source diversity is not the same as independent customer validation.",
        "- Evidence scores count explicit phrase patterns, workaround language, pricing language, and urgency language.",
        "- The system does not currently use an LLM, keyword-volume provider, paid database, or competitor crawler.",
        "- API availability and quotas can change. Check the warnings above.",
    ]
    report = "\n".join(lines) + "\n"
    (DOCS / "research.md").write_text(report, encoding="utf-8")

    # Publish a readable, responsive summary page.
    rows = []
    for c in clusters:
        rows.append(
            "<tr><td>" + esc(c["category"]) + "</td><td>" + str(c["score"]) +
            "</td><td>" + str(len(c["pain_items"])) + "</td><td>" +
            str(c["source_count"]) + "</td><td>" + esc(c["confidence"]) + "</td></tr>"
        )
    cards = []
    for c in clusters:
        for item in c["pain_items"][:4]:
            cards.append(
                '<article class="item"><div class="meta">' + esc(item["source"]) +
                " · " + esc(c["category"]) + " · evidence " + str(item["evidence_score"]) +
                "/10</div><h3><a href=\"" + esc(item["url"]) + "\" target=\"_blank\" rel=\"noopener\">" +
                esc(item["title"] or "Discussion") + "</a></h3><p>" + esc(item["text"][:430]) +
                "</p><div class=\"tags\">" + esc(", ".join(item["pain_signals"])) +
                (" · workaround" if item["workaround"] else "") +
                (" · pricing language" if item["payment_signal"] else "") +
                "</div></article>"
            )
    if not cards:
        cards_html = '<p class="muted">No explicit problem statements were detected in this run. Check the full report and fetch warnings.</p>'
    else:
        cards_html = "\n".join(cards[:24])
    warning_html = ""
    if errors:
        warning_html = '<div class="warning"><b>Some sources could not be reached.</b> See the full report for details.</div>'
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NichePilot — Problem Discovery</title>
<style>
:root{{color-scheme:light;--ink:#172033;--muted:#657187;--line:#e4e9f0;--blue:#315ee8;--bg:#f6f8fc}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1040px;margin:48px auto;padding:0 22px}}header{{margin-bottom:26px}}h1{{font-size:clamp(32px,5vw,48px);letter-spacing:-1.5px;margin:0}}.sub{{color:var(--muted);margin-top:8px}}
.notice,.warning{{padding:16px 18px;border-radius:14px;background:#fff4d8;border:1px solid #f1dfac;margin:20px 0}}
.panel{{background:white;border:1px solid var(--line);border-radius:18px;padding:22px;margin:20px 0;box-shadow:0 5px 22px #1c2c4a08}}
h2{{margin:0 0 14px;font-size:23px}}table{{width:100%;border-collapse:collapse;text-align:left}}th,td{{padding:12px;border-bottom:1px solid var(--line)}}th{{color:var(--muted);font-size:13px;text-transform:uppercase;letter-spacing:.05em}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:14px}}.item{{background:white;border:1px solid var(--line);border-radius:15px;padding:18px;min-width:0}}.item h3{{font-size:17px;line-height:1.35;margin:8px 0}}a{{color:var(--blue);text-decoration:none}}a:hover{{text-decoration:underline}}.meta,.tags,.muted{{color:var(--muted);font-size:13px}}.tags{{margin-top:12px}}.actions{{display:flex;gap:12px;flex-wrap:wrap;margin:18px 0}}.btn{{display:inline-block;padding:10px 15px;border-radius:10px;background:var(--blue);color:white;font-weight:600}}.btn.secondary{{background:white;color:var(--blue);border:1px solid var(--line)}}footer{{color:var(--muted);font-size:13px;margin:28px 0}}
</style></head><body><main>
<header><h1>NichePilot</h1><div class="sub">Problem discovery from public technical and founder discussions · {esc(generated)}</div></header>
<div class="notice"><b>Read this before acting:</b> these are automated research signals, not proof of demand, market size, or income. Validate with real people before building.</div>
{warning_html}
<section class="panel"><h2>Opportunity areas</h2>
<table><thead><tr><th>Area</th><th>Signal score</th><th>Problem items</th><th>Sources</th><th>Confidence</th></tr></thead><tbody>{''.join(rows) if rows else '<tr><td colspan="5">No data collected in this run.</td></tr>'}</tbody></table>
<p class="muted">Scores are transparent heuristics. Confidence is low unless multiple problem-bearing posts and source types are present.</p></section>
<section><h2>Problem evidence</h2><div class="grid">{cards_html}</div></section>
<div class="actions"><a class="btn" href="research.md">Read full research report</a><a class="btn secondary" href="https://github.com/" target="_blank" rel="noopener">Source platform</a></div>
<footer>Free prototype · No API keys · No paid data · Updated weekly by GitHub Actions when the workflow runs successfully.</footer>
</main></body></html>"""
    (DOCS / "index.html").write_text(page, encoding="utf-8")
    print(f"Collected {len(items)} unique discussion items; wrote docs/research.md and docs/index.html")
    if errors:
        print(f"Warnings: {len(errors)} source/query requests failed. See report.")

if __name__ == "__main__":
    build()
