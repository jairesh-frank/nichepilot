#!/usr/bin/env python3
"""NichePilot v3.2: turn public discussion data into inspectable, specific problem-family evidence.

Uses only Python's standard library and public Hacker News / Stack Exchange APIs.
This is a heuristic research aid, not proof of demand, willingness to pay, or revenue.
"""
from __future__ import annotations

import html
import json
import email.utils
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
USER_AGENT = "NichePilotResearch/3.2 (public API research; see github.com/jairesh-frank/nichepilot)"
DAYS_BACK = 30
MAX_HN_PER_QUERY = 40
MAX_SE_PER_QUERY = 30

HN_QUERIES = (
    "wish there was",
    "looking for a tool",
    "manual process",
    "takes hours",
    "tedious workflow",
    "how do you manage",
    "copy paste manually",
    "alternative to",
)
SE_QUERIES = (
    "manual process",
    "takes too long",
    "automate workflow",
    "looking for tool",
)

STOPWORDS = set("""
a an the and or but if then than so to of in on for from with by at as is are was were
be been being do does did can could should would may might will just not no yes it its
this that these those i me my mine we our you your they them their he she his her
what which who when where why how about into over under after before up down out off
more most less many much very really also only own same other another some any all
there here have has had having get gets got use used using make makes made build builds
built need needs needed want wants wanted looking find found think thought know knows
work works worked working thing things tool tools app apps software service services
using via per etc example examples question answer help issue problem questions
""".split())

PAIN_PATTERNS = {
    "repetitive work": r"\b(manual(?:ly)?|repetitive|copy[ -]?paste|duplicate|tedious|busywork)\b",
    "time waste": r"\b(takes? (?:too )?(?:many )?(?:hours?|days?)|too long|time[ -]?consuming|waste(?:s|d)? time|spend\w* hours?)\b",
    "workflow friction": r"\b(frustrat\w*|painful|annoying|clunky|struggl\w*|pain point|hard to manage)\b",
    "reliability": r"\b(broken|unreliable|keeps? failing|fails? to|buggy|error|does(?:n't| not) work|unable to)\b",
    "missing solution": r"\b(wish there (?:was|were)|no (?:good )?(?:tool|app|way)|looking for (?:a |an )?(?:tool|app|way)|does(?:n't| not) exist)\b",
    "cost friction": r"\b(expensive|overpriced|costs? too much|too expensive)\b",
}

# A workaround is recorded only when the post names a concrete method or substitute.
WORKAROUND_PATTERNS = {
    "spreadsheet": r"\b(spreadsheet|excel|google sheets)\b",
    "manual steps": r"\b(manually|by hand|copy[ -]?paste|retype|re-?enter)\b",
    "custom script": r"\b(script|custom code|in-house tool|home ?grown)\b",
    "automation glue": r"\b(zapier|make\.com|ifttt|power automate)\b",
    "email / messaging": r"\b(email chain|email thread|whatsapp|slack message)\b",
    "multiple tools": r"\b(multiple tools|several apps|switch between|different systems)\b",
    "workaround stated": r"\b(workaround|hack together|work around)\b",
}

# Deliberately strict: "pricing" or "expensive" alone is NOT a buying signal.
BUYING_PATTERNS = (
    r"\b(willing to pay|would pay|ready to pay)\b",
    r"\b(budget(?:ed)? (?:for|of)\s*(?:\$|₹|£|€)?\s*\d+)\b",
    r"\b(?:pay|paying)\s*(?:\$|₹|£|€)\s*\d+(?:[.,]\d+)?\s*(?:per month|/month|monthly)?\b",
    r"\b(?:looking for|need|want) a paid (?:tool|service|solution|app)\b",
    r"\bwe currently pay\b",
)
URGENCY_RE = re.compile(
    r"\b(urgent|deadline|blocked|can't ship|cannot ship|business critical|losing customers|miss(?:ed|ing) deadline)\b",
    re.I,
)

# Generic mentions like "customers", "pricing", or "software" are not sufficient.
CATEGORY_PATTERNS = (
    ("Small-business operations", r"\b(invoice|invoicing|bookkeep\w*|inventory|stock control|appointment|booking|crm|purchase order|quotation|freelanc\w*|small business)\b"),
    ("Data and spreadsheets", r"\b(csv|spreadsheet|excel|google sheets|data cleaning|pivot table)\b"),
    ("Education and learning", r"\b(student|teacher|lecturer|coursework|homework|classroom|curriculum|exam preparation|learning platform)\b"),
    ("Research and information", r"\b(citation|bibliography|academic paper|research paper|source tracking|pdf annotation|document search|knowledge base)\b"),
    ("Personal productivity", r"\b(calendar|scheduling|reminder|task management|meeting notes|personal workflow|time tracking)\b"),
    ("Developer workflows", r"\b(api|developer|deploy\w*|debug\w*|code|github|database|software|terminal|ci/cd|compiler|build process|git)\b"),
)

# Specific families are intentionally narrower than the broad display categories.
# A family is assigned only when a concrete task/workflow term is present. Otherwise
# the candidate remains an individually reviewable, unclassified item.
PROBLEM_FAMILY_PATTERNS = (
    ("Invoice creation and payment follow-up", r"\b(invoice|invoicing|billing|accounts receivable|payment reminder|overdue payment)\b"),
    ("Inventory and stock tracking", r"\b(inventory|stock control|stock level|reorder point|warehouse stock)\b"),
    ("Spreadsheet and CSV data cleanup", r"\b(csv|spreadsheet|excel|google sheets|pivot table|data cleaning|column mapping)\b"),
    ("Manual data transfer between tools", r"\b(copy[ -]?paste|retype|re-?enter|export(?:ing)? and import(?:ing)?|move data between|transfer data between)\b"),
    ("Scheduling and appointment coordination", r"\b(appointment|booking|calendar sync|scheduling|reschedul\w*|availability coordination)\b"),
    ("Developer build and dependency failures", r"\b(gradle|build fail\w*|dependency resolution|package install|compiler error|compilation error|lockfile)\b"),
    ("API integration and data synchronisation", r"\b(api integration|api.*sync|sync.*api|webhook|data sync|data in sync|synchroni[sz]\w*|integration between|api request)\b"),
    ("Debugging and error diagnosis", r"\b(stack trace|debug\w*|error message|runtime error|exception|reproduc\w* bug)\b"),
    ("Research citations and source management", r"\b(citation|bibliography|reference manager|source tracking|academic reference)\b"),
    ("PDF and document search", r"\b(pdf annotation|search(?:ing)? (?:inside )?pdf|document search|extract(?:ing)? text from pdf|pdf viewer)\b"),
    ("Email and message coordination", r"\b(email thread|email chain|shared inbox|message coordination|whatsapp group|slack thread)\b"),
    ("Task and time tracking", r"\b(time tracking|timesheet|task management|task tracking|work log|billable hours)\b"),
)

ROLE_PATTERNS = (
    ("software developer / engineer", r"\b(developer|software engineer|programmer|devops|backend|frontend)\b"),
    ("small-business operator", r"\b(small business|shop owner|business owner|our store|my store|my company)\b"),
    ("freelancer / consultant", r"\b(freelanc\w*|consultant|client work)\b"),
    ("student / educator", r"\b(student|teacher|lecturer|professor|classroom)\b"),
    ("researcher / analyst", r"\b(researcher|research analyst|data analyst|analyst)\b"),
    ("IT / systems administrator", r"\b(sysadmin|system administrator|it administrator|network administrator)\b"),
)

PERSONAL_PROBLEM_RE = re.compile(
    r"\b(?:i|we|my team|our team|my company|our company|in my experience|in our experience)\b"
    r".{0,120}\b(?:need|want|have to|can't|cannot|couldn't|struggl\w*|try(?:ing)?|spend\w*|waste\w*|"
    r"manually|looking for|wish|keep|keeps|fail\w*|broken|too much|too long|annoy\w*|frustrat\w*|tedious|"
    r"retype|copy[ -]?paste|workaround)\b",
    re.I,
)
DIRECT_PROBLEM_RE = re.compile(
    r"\b(?:wish there (?:was|were)|looking for (?:a |an |some )?(?:tool|app|way|solution)|"
    r"is there (?:a |any )?way to|how can i|how do i|how to automate|unable to|does(?:n't| not) work|"
    r"error when|fails? when|can't (?:find|manage|track|automate|sync|export|import))\b",
    re.I,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_utc(value) -> datetime | None:
    """Parse Stack Exchange epoch seconds or ISO timestamps into aware UTC."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            return datetime.fromtimestamp(float(value), timezone.utc)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def is_recent(value, cutoff: datetime, now: datetime | None = None) -> bool:
    parsed = to_utc(value)
    upper = now or utc_now()
    return parsed is not None and cutoff <= parsed <= upper


def _retry_delay(retry_after: str | None, attempt: int) -> float:
    """Return a bounded retry delay, preferring the server's Retry-After value."""
    if retry_after:
        try:
            return max(0.0, float(retry_after))
        except (TypeError, ValueError):
            try:
                retry_at = email.utils.parsedate_to_datetime(retry_after)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                return max(0.0, (retry_at.astimezone(timezone.utc) - utc_now()).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
    return min(2 ** (attempt + 1), 8.0)


def fetch_json(url: str, timeout: int = 25, retries: int = 2):
    """Fetch JSON with a small retry budget for throttling and transient failures.

    HTTP 429/5xx responses honour Retry-After. If a server requests a wait longer
    than two minutes, stop and report the response rather than retrying early.
    """
    retryable_statuses = {429, 500, 502, 503, 504}
    for attempt in range(retries + 1):
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            if exc.code not in retryable_statuses or attempt >= retries:
                raise
            retry_after = exc.headers.get("Retry-After")
            if exc.code == 429 and not retry_after:
                # A throttle response without a delay still deserves a slower pause.
                delay = min(15.0 * (2 ** attempt), 60.0)
            else:
                delay = _retry_delay(retry_after, attempt)
            if delay > 120:
                raise
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt >= retries:
                raise
            time.sleep(min(2 ** attempt, 4.0))
    raise RuntimeError("JSON request exhausted its retry budget")


def clean_text(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def collect_hacker_news(errors: list[str], metrics: dict, cutoff: datetime, now: datetime):
    items: dict[str, dict] = {}
    cutoff_epoch = int(cutoff.timestamp())
    metrics["Hacker News"] = {"queries": 0, "items": 0, "threads": 0}

    for query in HN_QUERIES:
        params = urllib.parse.urlencode({
            "query": query,
            "tags": "comment",
            "numericFilters": f"created_at_i>{cutoff_epoch}",
            "hitsPerPage": MAX_HN_PER_QUERY,
        })
        url = "https://hn.algolia.com/api/v1/search_by_date?" + params
        try:
            payload = fetch_json(url)
            if payload.get("error"):
                raise RuntimeError(f"Hacker News API error: {payload.get('error')}")
            metrics["Hacker News"]["queries"] += 1
            for hit in payload.get("hits", []):
                text = clean_text(hit.get("comment_text") or "")
                if len(text) < 45 or not is_recent(hit.get("created_at_i"), cutoff, now):
                    continue
                object_id = str(hit.get("objectID") or "")
                if not object_id:
                    continue
                story_id = str(hit.get("story_id") or object_id)
                items["hn:" + object_id] = {
                    "source": "Hacker News",
                    "source_label": "Hacker News comment",
                    "title": clean_text(hit.get("story_title") or "Hacker News discussion"),
                    "text": text[:2400],
                    "url": "https://news.ycombinator.com/item?id=" + object_id,
                    "created": hit.get("created_at_i"),
                    "engagement": int(hit.get("points") or 0),
                    "thread_id": "hn-story:" + story_id,
                    "author_id": str(hit.get("author") or ""),
                    "tags": [],
                }
            time.sleep(0.3)
        except Exception as exc:  # API/network failures are reported, never hidden.
            errors.append(f"Hacker News query '{query}': {type(exc).__name__}: {exc}")

    metrics["Hacker News"]["items"] = len(items)
    metrics["Hacker News"]["threads"] = len({x["thread_id"] for x in items.values()})
    return list(items.values())


def collect_stackexchange(errors: list[str], metrics: dict, cutoff: datetime, now: datetime):
    items: dict[str, dict] = {}
    metrics["Stack Overflow"] = {"queries": 0, "items": 0, "threads": 0, "quota_remaining": None}
    from_epoch = int(cutoff.timestamp())
    to_epoch = int(now.timestamp())

    for query in SE_QUERIES:
        params = urllib.parse.urlencode({
            "order": "desc",
            "sort": "creation",
            "q": query,
            "site": "stackoverflow",
            "pagesize": MAX_SE_PER_QUERY,
            "fromdate": from_epoch,
            "todate": to_epoch,
            "filter": "withbody",
        })
        url = "https://api.stackexchange.com/2.3/search/advanced?" + params
        try:
            payload = fetch_json(url)
            if payload.get("error_id"):
                raise RuntimeError(
                    f"Stack Exchange API error {payload.get('error_id')}: "
                    f"{payload.get('error_name', 'unknown')} — {payload.get('error_message', 'no details')}"
                )
            metrics["Stack Overflow"]["queries"] += 1
            if "quota_remaining" in payload:
                metrics["Stack Overflow"]["quota_remaining"] = payload.get("quota_remaining")
            for question in payload.get("items", []):
                question_id = str(question.get("question_id") or "")
                created = question.get("creation_date")
                # Enforce the window locally as well as in API parameters.
                if not question_id or not is_recent(created, cutoff, now):
                    continue
                body = clean_text(question.get("body", ""))
                title = clean_text(question.get("title", ""))
                items["se:" + question_id] = {
                    "source": "Stack Overflow",
                    "source_label": "Stack Overflow question",
                    "title": title,
                    "text": body[:2400],
                    "url": question.get("link", ""),
                    "created": created,
                    "engagement": int(question.get("score") or 0),
                    "answers": int(question.get("answer_count") or 0),
                    "thread_id": "se-question:" + question_id,
                    "author_id": str((question.get("owner") or {}).get("user_id") or ""),
                    "tags": question.get("tags", [])[:10],
                }
            backoff = int(payload.get("backoff") or 0)
            if backoff > 0:
                time.sleep(backoff)
            else:
                time.sleep(0.35)
        except Exception as exc:
            errors.append(f"Stack Overflow query '{query}': {type(exc).__name__}: {exc}")

    metrics["Stack Overflow"]["items"] = len(items)
    metrics["Stack Overflow"]["threads"] = len({x["thread_id"] for x in items.values()})
    return list(items.values())


def classify(item: dict, combined: str) -> str:
    # Tags are more precise for Stack Overflow than incidental words in long bodies.
    tags = " ".join(item.get("tags", []))
    # Prefer title and API tags over incidental terms deep in a long discussion.
    focused_text = (item.get("title", "") + " " + tags).lower()
    for name, pattern in CATEGORY_PATTERNS:
        if re.search(pattern, focused_text, re.I):
            return name
    for name, pattern in CATEGORY_PATTERNS:
        if re.search(pattern, combined[:1000], re.I):
            return name
    return "Developer workflows" if item.get("source") == "Stack Overflow" else "Other / needs review"


def infer_user_context(combined: str) -> str:
    for label, pattern in ROLE_PATTERNS:
        if re.search(pattern, combined, re.I):
            return label
    return "Not clear from the discussion"


def matched_workarounds(combined: str) -> list[str]:
    return [label for label, pattern in WORKAROUND_PATTERNS.items() if re.search(pattern, combined, re.I)]


def infer_problem_family(item: dict, combined: str) -> str | None:
    """Assign a narrow, rule-based problem family, preferring title and tags over body mentions."""
    focused = " ".join((item.get("title", ""), " ".join(item.get("tags", []))))
    body = combined[:900]
    for text in (focused, body):
        for family, pattern in PROBLEM_FAMILY_PATTERNS:
            if re.search(pattern, text, re.I):
                return family
    return None


def extract_problem_statement(item: dict) -> str:
    """Return the strongest source sentence describing the problem, not generated copy."""
    text = clean_text(item.get("text", ""))
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
    if not sentences:
        return clean_text(item.get("title", ""))[:280] or "Not extracted from source text"

    ranked = []
    for sentence in sentences:
        lower = sentence.lower()
        has_pain = any(re.search(pattern, lower, re.I) for pattern in PAIN_PATTERNS.values())
        has_personal = bool(re.search(r"\b(i|we|my|our|my team|our team)\b", lower, re.I))
        has_workaround = bool(matched_workarounds(lower))
        has_request = bool(DIRECT_PROBLEM_RE.search(lower))
        score = (2 if has_personal else 0) + (2 if has_pain else 0) + (1 if has_workaround else 0) + (1 if has_request else 0)
        ranked.append((score, min(len(sentence), 260), sentence))

    ranked.sort(key=lambda entry: (entry[0], -abs(entry[1] - 150)), reverse=True)
    if ranked[0][0] == 0:
        return clean_text(item.get("title", ""))[:280] or "No problem sentence confidently extracted"
    best = ranked[0][2]
    return best[:280] + ("…" if len(best) > 280 else "")


def analyse_item(item: dict) -> dict:
    combined = (item.get("title", "") + " " + item.get("text", "")).lower()
    pain = [name for name, pattern in PAIN_PATTERNS.items() if re.search(pattern, combined, re.I)]
    workarounds = matched_workarounds(combined)
    buying_signals = [pattern for pattern in BUYING_PATTERNS if re.search(pattern, combined, re.I)]
    personal_frame = bool(PERSONAL_PROBLEM_RE.search(combined))
    direct_frame = bool(DIRECT_PROBLEM_RE.search(combined))
    # Require a concrete problem frame, not just a negative adjective in a news discussion.
    problem_frame = (personal_frame or direct_frame) and bool(pain or workarounds)
    if item.get("source") == "Hacker News":
        # Comments need an identifiable first-person or direct request context.
        problem_frame = problem_frame and (personal_frame or bool(re.search(r"\b(?:looking for|wish there|is there a way|how do i)\b", combined, re.I)))

    urgency = bool(URGENCY_RE.search(combined))
    score = min(
        10,
        (2 if problem_frame else 0)
        + min(3, len(pain))
        + (2 if workarounds else 0)
        + (2 if buying_signals else 0)
        + (1 if urgency else 0),
    )
    item.update({
        "pain_signals": pain,
        "workarounds": workarounds,
        "payment_signal": bool(buying_signals),
        "payment_evidence": "explicit buying language" if buying_signals else "none detected",
        "urgency_signal": urgency,
        "personal_frame": personal_frame,
        "problem_frame": problem_frame,
        "category": classify(item, combined),
        "problem_family": infer_problem_family(item, combined),
        "problem_statement": extract_problem_statement(item),
        "possible_user": infer_user_context(combined),
        "evidence_score": score,
        "actionable": problem_frame and score >= 3,
    })
    return item


def deduplicate_threads(items: list[dict]) -> list[dict]:
    """Keep one strongest report per discussion thread to avoid counting replies as customers."""
    selected: dict[str, dict] = {}
    for item in items:
        key = item.get("thread_id") or item.get("url") or item.get("title")
        existing = selected.get(key)
        rank = (item.get("evidence_score", 0), len(item.get("workarounds", [])), item.get("engagement", 0))
        old_rank = (
            existing.get("evidence_score", 0),
            len(existing.get("workarounds", [])),
            existing.get("engagement", 0),
        ) if existing else None
        if existing is None or rank > old_rank:
            selected[key] = item
    return list(selected.values())


def recurring_terms(items: list[dict], limit: int = 4) -> list[str]:
    """Show repeated title phrases as navigation hints, not machine-generated problem claims."""
    counts: Counter[str] = Counter()
    for item in items:
        words = [w for w in re.findall(r"[a-z][a-z0-9+#.-]{2,}", item.get("title", "").lower()) if w not in STOPWORDS]
        counts.update(set(words))
    return [term for term, count in counts.most_common(limit) if count >= 2]


def priority_index(items: list[dict]) -> int:
    """Transparent 0-100 research-priority index; it is not a market-demand score."""
    if not items:
        return 0
    thread_component = min(35, round(7 * math.log2(len(items) + 1)))
    quality_component = round(3 * (sum(x["evidence_score"] for x in items) / len(items)))
    workaround_component = round(15 * sum(bool(x["workarounds"]) for x in items) / len(items))
    buying_component = round(12 * sum(x["payment_signal"] for x in items) / len(items))
    urgency_component = round(8 * sum(x["urgency_signal"] for x in items) / len(items))
    return min(100, thread_component + quality_component + workaround_component + buying_component + urgency_component)


def make_clusters(items: list[dict]) -> list[dict]:
    """Group by narrow problem family; do not merge unknown problems by broad area."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for index, item in enumerate(items):
        if not item.get("actionable"):
            continue
        family = item.get("problem_family")
        # Unknown items are deliberately kept separate rather than implying a shared niche.
        key = "family:" + family if family else "unclassified:" + str(item.get("thread_id") or item.get("url") or index)
        groups[key].append(item)

    results = []
    for key, group in groups.items():
        group.sort(key=lambda x: (x.get("evidence_score", 0), bool(x.get("workarounds")), x.get("engagement", 0)), reverse=True)
        authors = {x.get("source", "") + ":" + x.get("author_id", "") for x in group if x.get("author_id")}
        sources = sorted({x.get("source", "") for x in group if x.get("source")})
        family = group[0].get("problem_family")
        categories = Counter(x.get("category", "Other / needs review") for x in group)
        category = categories.most_common(1)[0][0]
        confidence = "Low"
        if family and len(group) >= 8 and len(authors) >= 6 and len(sources) >= 2:
            confidence = "Moderate coverage"
        results.append({
            "problem_family": family or "Unclassified — review manually",
            "family_specific": bool(family),
            "category": category,
            "items": group,
            "thread_count": len({x.get("thread_id") for x in group}),
            "author_count": len(authors),
            "sources": sources,
            "source_count": len(sources),
            "score": priority_index(group),
            "confidence": confidence,
            "common_terms": recurring_terms(group),
            "workaround_count": sum(bool(x.get("workarounds")) for x in group),
            "buying_count": sum(bool(x.get("payment_signal")) for x in group),
        })
    results.sort(key=lambda x: (x["score"], x["thread_count"]), reverse=True)
    return results


def esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def fmt_date(value) -> str:
    parsed = to_utc(value)
    return parsed.strftime("%Y-%m-%d") if parsed else "Date unavailable"


def markdown_report(items, clusters, metrics, errors, generated, cutoff, raw_count, excluded_count):
    lines = [
        "# NichePilot — Problem Evidence Report",
        f"Generated: {generated.strftime('%Y-%m-%d %H:%M UTC')}",
        f"Collection window: {cutoff.strftime('%Y-%m-%d')} through {generated.strftime('%Y-%m-%d')} UTC ({DAYS_BACK} days)",
        f"Recent unique discussion threads collected: {raw_count}",
        f"Candidate problem threads after filtering: {len(items)}",
        f"Filtered out as weak / generic mentions: {excluded_count}",
        "",
        "> This is a free, rule-based screening tool. It does not prove demand, willingness to pay, market size, or income. A research-priority index only helps decide which discussions deserve human inspection.",
        "",
        "## Research priority ranking",
        "",
        "| Specific problem family | Broad area | Priority index | Candidate threads | Source accounts | Source platforms | Evidence coverage |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for cluster in clusters:
        lines.append(
            f"| {cluster['problem_family']} | {cluster['category']} | {cluster['score']}/100 | {cluster['thread_count']} | "
            f"{cluster['author_count']} | {cluster['source_count']} | {cluster['confidence']} |"
        )
    if not clusters:
        lines.append("| No candidate problem families this run | — | 0 | 0 | 0 | 0 | Low |")

    lines += ["", "## Candidate problems to inspect", ""]
    for cluster in clusters:
        lines += [f"### {cluster['problem_family']} — {cluster['category']} — {cluster['confidence']} evidence coverage", ""]
        if not cluster["family_specific"]:
            lines.append("- Family classification: not identified; this item is kept separate to avoid inventing a recurring pattern.")
        if cluster["common_terms"]:
            lines.append("- Repeated title terms: " + ", ".join(cluster["common_terms"]))
        lines.append(f"- Distinct discussion threads: {cluster['thread_count']}; named workarounds: {cluster['workaround_count']}; explicit buying signals: {cluster['buying_count']}")
        lines.append("")
        for item in cluster["items"][:8]:
            lines.append(f"- **[{item['title'] or 'Untitled discussion'}]({item['url']})** — {item['source_label']}; {fmt_date(item.get('created'))}; evidence {item['evidence_score']}/10")
            lines.append(f"  - Possible user context: {item['possible_user']}")
            lines.append(f"  - Source problem statement: {item['problem_statement']}")
            lines.append(f"  - Problem signals: {', '.join(item['pain_signals']) or 'not clear'}")
            lines.append(f"  - Workaround: {', '.join(item['workarounds']) or 'not identified'}")
            lines.append(f"  - Buying evidence: {item['payment_evidence']}")
            excerpt = item["text"][:320].replace("\n", " ")
            lines.append(f"  - Excerpt: {excerpt}")
        lines.append("")

    buying_items = [x for x in items if x["payment_signal"]]
    lines += ["## Explicit buying-language evidence", ""]
    if buying_items:
        lines.append("These discussions contain direct buying-language patterns. They are still not verified purchase commitments.")
        for item in buying_items[:12]:
            lines.append(f"- [{item['title']}]({item['url']}) — {item['source_label']}; {fmt_date(item.get('created'))}")
    else:
        lines.append("No direct buying-language patterns were detected in the selected candidate threads. Mentions of pricing, expense, subscriptions, or budgets without clear intent to purchase are not counted as willingness-to-pay evidence.")

    lines += ["", "## Collection status", ""]
    for source, data in metrics.items():
        quota = f"; API quota remaining: {data['quota_remaining']}" if data.get("quota_remaining") is not None else ""
        lines.append(f"- {source}: {data['items']} recent records across {data['threads']} threads; {data['queries']} successful queries{quota}")
    if errors:
        lines += ["", "### Fetch warnings", ""]
        lines.extend(f"- {error}" for error in errors[:20])
    else:
        lines += ["", "No source-fetch errors were recorded."]

    lines += [
        "", "## Human validation checklist", "",
        "1. Open several different discussion threads; do not count multiple replies in one HN story as separate customers.",
        "2. Write down the exact user, task, frequency, and consequence in your own words.",
        "3. Identify the current workaround and its real time or money cost.",
        "4. Search for existing products and alternatives; record their pricing and the specific unmet need rather than assuming a gap.",
        "5. Ask target users whether they already spend money or time solving this problem. Do not lead them toward a yes.",
        "6. Treat a statement such as 'would pay' as a research signal, not a sale. Validate with real users before building.",
        "", "## Method and limitations", "",
        "- Sources: Hacker News public Algolia API and Stack Exchange public API (Stack Overflow site).",
        "- Both sources are restricted to the last 30 days; Stack Overflow dates are checked against the cutoff locally as well as sent to the API.",
        "- Hacker News comments are deduplicated by story thread for candidate counts, so many replies to one story do not inflate the number of independent discussions.",
        "- Candidate selection requires a problem/request frame plus a concrete pain or workaround signal; generic negative or commercial language alone is not enough.",
        "- Source accounts are counted for coverage but are not displayed. Different handles do not establish independent customers or buyers.",
        "- Explicit buying evidence is intentionally strict. Generic words such as 'pricing', 'expensive', or 'subscription' are not treated as intent to purchase.",
        "- Priority formula: logarithmic thread-volume component (max 35) + mean evidence quality (max 30) + workaround share (max 15) + explicit buying-language share (max 12) + urgency share (max 8).",
        "- Specific problem families are assigned with transparent keyword rules; unmatched problems are kept separate rather than grouped into invented patterns.",
        "- The problem statement is selected from an original source sentence; it is not an AI-generated interpretation.",
        "- No LLM, paid API, market-size provider, or automated competitor crawler is used.",
        "- API search results are not representative of the global market and skew toward technical discussions.",
    ]
    return "\n".join(lines) + "\n"


def html_page(items, clusters, metrics, errors, generated, cutoff, raw_count, excluded_count):
    rows = []
    for cluster in clusters:
        rows.append(
            "<tr><td>" + esc(cluster["problem_family"]) + "</td><td>" + esc(cluster["category"]) + "</td><td><strong>" + str(cluster["score"]) +
            "/100</strong></td><td>" + str(cluster["thread_count"]) + "</td><td>" +
            str(cluster["author_count"]) + "</td><td>" + str(cluster["source_count"]) +
            "</td><td>" + esc(cluster["confidence"]) + "</td></tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="7">No candidate problem families passed the stricter filters in this run.</td></tr>')

    cards = []
    for cluster in clusters:
        for item in cluster["items"][:6]:
            tags = "".join('<span class="tag">' + esc(tag) + "</span>" for tag in item["pain_signals"])
            workaround = ", ".join(item["workarounds"]) if item["workarounds"] else "Not identified"
            buying = "Direct buying language detected" if item["payment_signal"] else "No direct buying language"
            excerpt = item["text"][:360]
            cards.append(
                '<article class="item"><div class="meta">' + esc(item["source_label"]) + " · " +
                esc(cluster["problem_family"]) + " · " + esc(cluster["category"]) + " · " + fmt_date(item.get("created")) +
                ' · evidence ' + str(item["evidence_score"]) + '/10</div><h3><a href="' + esc(item["url"]) +
                '" target="_blank" rel="noopener noreferrer">' + esc(item["title"] or "Discussion") +
                '</a></h3><p class="context"><b>Possible user:</b> ' + esc(item["possible_user"]) +
                '</p><p class="context"><b>Source problem statement:</b> ' + esc(item["problem_statement"]) +
                '</p><p>' + esc(excerpt) + '</p><div class="tags">' + tags +
                '</div><p class="detail"><b>Workaround:</b> ' + esc(workaround) +
                '</p><p class="detail"><b>Commercial signal:</b> ' + esc(buying) + '</p></article>'
            )
    if not cards:
        cards_html = '<p class="muted">No candidate problem descriptions passed this run\'s filters. Check source status and fetch warnings below.</p>'
    else:
        cards_html = "\n".join(cards[:24])

    source_lines = []
    for source, data in metrics.items():
        source_lines.append("<li><b>" + esc(source) + ":</b> " + str(data["items"]) + " recent records / " + str(data["threads"]) + " threads across " + str(data["queries"]) + " successful queries</li>")
    warnings = "".join("<li>" + esc(error) + "</li>" for error in errors[:15])
    warning_panel = '<section class="panel warning"><h2>Source warnings</h2><ul>' + warnings + '</ul></section>' if errors else ""
    buying_count = sum(x["payment_signal"] for x in items)
    buying_note = (
        f"{buying_count} candidate discussion(s) contain direct buying-language patterns. This is not proof of a purchase."
        if buying_count else
        "No direct buying-language pattern was found. Generic mentions of pricing or expense are deliberately not counted."
    )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="Free private CSV order report checker. Summarise amounts by status and flag duplicate order IDs, missing dates and invalid values in your browser.">
<meta name="robots" content="index,follow">
<link rel="canonical" href="https://nichepilot-err.pages.dev/">
<meta property="og:type" content="website">
<meta property="og:title" content="Free CSV Order Report Checker | NichePilot">
<meta property="og:description" content="Check a CSV order export, summarise amounts by status and flag basic data issues. Browser-local and free.">
<meta property="og:url" content="https://nichepilot-err.pages.dev/">
<title>Free CSV Order Report Checker | NichePilot</title>
<style>
:root{{--ink:#172033;--muted:#657187;--line:#e4e9f0;--blue:#315ee8;--bg:#f6f8fc;--green:#147d52}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1120px;margin:42px auto;padding:0 22px}}header{{margin-bottom:24px}}h1{{font-size:clamp(32px,5vw,46px);letter-spacing:-1.4px;margin:0}}.sub{{color:var(--muted);margin-top:6px}}
.panel{{background:#fff;border:1px solid var(--line);border-radius:17px;padding:20px;margin:18px 0;box-shadow:0 5px 22px #1c2c4a08}}h2{{font-size:21px;margin:0 0 12px}}.notice{{background:#fff7df;border-color:#f0dfad}}.muted,.meta{{color:var(--muted);font-size:13px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin:18px 0}}.stat{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:15px}}.stat b{{display:block;font-size:25px;letter-spacing:-.5px}}.stat span{{color:var(--muted);font-size:13px}}
table{{width:100%;border-collapse:collapse;text-align:left}}th,td{{padding:11px 9px;border-bottom:1px solid var(--line)}}th{{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:14px}}.item{{background:#fff;border:1px solid var(--line);border-radius:15px;padding:17px;min-width:0}}.item h3{{font-size:17px;line-height:1.35;margin:8px 0}}a{{color:var(--blue);text-decoration:none}}a:hover{{text-decoration:underline}}.context{{font-size:13px;color:#47536a}}.detail{{font-size:13px;margin:7px 0}}.tags{{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}}.tag{{font-size:11px;background:#eef2ff;color:#314a9a;border-radius:999px;padding:3px 8px}}.btn{{display:inline-block;padding:9px 13px;border-radius:9px;background:var(--blue);color:#fff;font-weight:600;margin-right:8px}}.btn.secondary{{background:#fff;color:var(--blue);border:1px solid var(--line)}}footer{{color:var(--muted);font-size:13px;margin:26px 0}}.warning{{background:#fff7e8;border-color:#f0d9a8}}
@media(max-width:600px){{main{{margin:24px auto;padding:0 14px}}.panel{{padding:15px}}table{{font-size:13px}}th,td{{padding:8px 5px}}}}
</style></head><body><main>
<header><h1>NichePilot</h1><div class="sub">Specific problem families from recent public discussions · updated {esc(generated.strftime('%Y-%m-%d %H:%M UTC'))}</div></header>
<section class="panel"><h2>Spreadsheet report automation</h2><p class="muted">A working, browser-local demo for turning one recurring CSV routine into a repeatable report. Files stay in your browser.</p><a class="btn" href="report-automation.html">Try the report automation demo</a></section>
<section class="panel notice"><b>Research signals, not market proof.</b> NichePilot filters public discussion for concrete problem descriptions and workarounds. It does not prove demand, willingness to pay, market size, or income.</section>
<div class="stats"><div class="stat"><b>{raw_count}</b><span>Recent discussion threads collected</span></div><div class="stat"><b>{len(items)}</b><span>Candidate problem threads</span></div><div class="stat"><b>{excluded_count}</b><span>Generic / weak mentions filtered</span></div><div class="stat"><b>{buying_count}</b><span>Direct buying-language signals</span></div></div>
<section class="panel"><h2>Research priority ranking</h2><div style="overflow-x:auto"><table><thead><tr><th>Specific problem family</th><th>Broad area</th><th>Priority</th><th>Threads</th><th>Authors</th><th>Sources</th><th>Coverage</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div><p class="muted">Family labels use explicit keyword rules. Unclassified items stay separate; the priority index is not a demand score.</p></section>
<section><h2>Specific problem families to inspect</h2><div class="grid">{cards_html}</div></section>
<section class="panel"><h2>Commercial evidence</h2><p>{esc(buying_note)}</p><p class="muted">Only direct statements such as “would pay” count. “Pricing” or “expensive” alone does not.</p></section>
<section class="panel"><h2>Collection status</h2><ul>{''.join(source_lines)}</ul><p class="muted">Collection window: {esc(cutoff.strftime('%Y-%m-%d'))} to {esc(generated.strftime('%Y-%m-%d'))} UTC. Stack Overflow dates are checked locally after the API response.</p></section>
{warning_panel}
<div class="actions"><a class="btn" href="research.md">Read full research report</a><a class="btn secondary" href="https://github.com/jairesh-frank/nichepilot">Source code</a></div>
<footer>Free prototype · No paid APIs · No API keys · Built from public APIs · Validate every opportunity with real users before building</footer>
</main></body></html>"""


def build():
    DOCS.mkdir(exist_ok=True)
    now = utc_now()
    cutoff = now - timedelta(days=DAYS_BACK)
    errors: list[str] = []
    metrics: dict = {}

    raw_items = collect_hacker_news(errors, metrics, cutoff, now)
    raw_items.extend(collect_stackexchange(errors, metrics, cutoff, now))
    # API IDs deduplicate overlapping query results before thread-level selection.
    deduped_raw = {x.get("url", str(i)): x for i, x in enumerate(raw_items)}
    analysed = [analyse_item(item) for item in deduped_raw.values()]
    recent_threads = deduplicate_threads(analysed)
    candidates = [x for x in recent_threads if x["actionable"]]
    excluded_count = len(recent_threads) - len(candidates)
    clusters = make_clusters(candidates)
    generated = utc_now()

    report = markdown_report(
        candidates, clusters, metrics, errors, generated, cutoff,
        raw_count=len(recent_threads), excluded_count=excluded_count,
    )
    page = html_page(
        candidates, clusters, metrics, errors, generated, cutoff,
        raw_count=len(recent_threads), excluded_count=excluded_count,
    )
    (DOCS / "research.md").write_text(report, encoding="utf-8")
    (DOCS / "index.html").write_text(page, encoding="utf-8")
    print(f"NichePilot refreshed: {len(recent_threads)} recent threads, {len(candidates)} candidates, {len(clusters)} areas")
    if errors:
        print(f"Source warnings: {len(errors)} (see docs/research.md)")


if __name__ == "__main__":
    build()
