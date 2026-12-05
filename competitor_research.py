#!/usr/bin/env python3
"""Add a small, rate-limited scan of public GitHub open-source alternatives.

Repository matches are leads to inspect, not proof of demand or commercial traction.
"""
from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
from pathlib import Path
from typing import Callable

from researcher import clean_text, fetch_json

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "docs" / "research.md"
PAGE = ROOT / "docs" / "index.html"
START = "<!-- NICHEPILOT_OPEN_SOURCE_ALTERNATIVES_START -->"
END = "<!-- NICHEPILOT_OPEN_SOURCE_ALTERNATIVES_END -->"
MAX_FAMILIES = 3
MAX_REPOSITORIES = 6
PAUSE_SECONDS = 7.0

# Each family has a targeted repository-search phrase and a local relevance filter.
SEARCHES = {
    "Invoice creation and payment follow-up": ("invoice", r"\b(invoice|invoic\w*|billing|payment reminder|accounts receivable)\b"),
    "Inventory and stock tracking": ("inventory", r"\b(inventory|stock management|stock control|warehouse)\b"),
    "Spreadsheet and CSV data cleanup": ("csv", r"\b(csv|data cleaning|spreadsheet|data wrangling)\b"),
    "Manual data transfer between tools": ("data sync", r"\b(sync|synchroni[sz]\w*|integration|data transfer|etl)\b"),
    "Scheduling and appointment coordination": ("appointment scheduling", r"\b(appointment|scheduling|calendar|booking)\b"),
    "Developer build and dependency failures": ("dependency management", r"\b(build|dependency|package manager|compiler|gradle|maven)\b"),
    "API integration and data synchronisation": ("api integration", r"\b(api|integration|sync|webhook)\b"),
    "Debugging and error diagnosis": ("error monitoring", r"\b(error|debug|monitoring|exception|observability)\b"),
    "Research citations and source management": ("reference manager", r"\b(citation|reference manager|bibliography|zotero|bibtex)\b"),
    "PDF and document search": ("pdf search", r"\b(pdf|document search|text extraction|ocr)\b"),
    "Email and message coordination": ("shared inbox", r"\b(shared inbox|email|mailbox|messaging)\b"),
    "Task and time tracking": ("time tracking", r"\b(time tracking|timesheet|task management|work log)\b"),
}


def extract_top_families(report: str, limit: int = MAX_FAMILIES) -> list[str]:
    """Read only specific, supported family labels from the priority table."""
    lines = report.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip().lower() == "## research priority ranking")
    except StopIteration:
        return []
    result: list[str] = []
    for line in lines[start + 1:]:
        row = line.strip()
        if not row:
            if result:
                break
            continue
        if not row.startswith("|"):
            continue
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        if len(cells) < 2 or cells[0].lower() == "specific problem family":
            continue
        family = cells[0]
        if family in SEARCHES and family not in result:
            result.append(family)
            if len(result) >= limit:
                break
    return result


def normalize_repository(repo: dict, family: str) -> dict | None:
    """Reject archived/forked, duplicate-looking, or malformed GitHub results."""
    if repo.get("archived") or repo.get("fork"):
        return None
    name = clean_text(str(repo.get("full_name") or ""))
    url = str(repo.get("html_url") or "")
    if not repo.get("id") or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name):
        return None
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "github.com" or parsed.path.rstrip("/") != "/" + name:
        return None
    description = clean_text(str(repo.get("description") or "No description supplied"))
    if not re.search(SEARCHES[family][1], name + " " + description, re.I):
        return None
    license_data = repo.get("license") or {}
    return {
        "id": str(repo["id"]), "family": family, "name": name, "url": url,
        "description": description[:360], "stars": max(0, int(repo.get("stargazers_count") or 0)),
        "language": clean_text(str(repo.get("language") or "Not specified")),
        "license": clean_text(str(license_data.get("spdx_id") or "Not specified")),
        "pushed": str(repo.get("pushed_at") or "Not available")[:10],
    }


def collect_alternatives(families: list[str], fetcher: Callable[[str], dict] = fetch_json,
                         sleeper: Callable[[float], None] = time.sleep) -> tuple[list[dict], list[str], int]:
    """Run at most three public GitHub searches; stop on rate limiting."""
    found: list[dict] = []
    errors: list[str] = []
    seen: set[str] = set()
    successful = 0
    chosen = [f for f in families if f in SEARCHES][:MAX_FAMILIES]
    for index, family in enumerate(chosen):
        phrase, _ = SEARCHES[family]
        params = urllib.parse.urlencode({"q": f"{phrase} in:name,description,readme", "sort": "stars", "order": "desc", "per_page": MAX_REPOSITORIES})
        url = "https://api.github.com/search/repositories?" + params
        try:
            payload = fetcher(url)
            if not isinstance(payload, dict) or (payload.get("message") and "items" not in payload):
                raise RuntimeError(str(payload.get("message", "Invalid API response")) if isinstance(payload, dict) else "Invalid API response")
            successful += 1
            for item in payload.get("items", []):
                if not isinstance(item, dict):
                    continue
                record = normalize_repository(item, family)
                if record and record["id"] not in seen:
                    seen.add(record["id"])
                    found.append(record)
        except Exception as exc:  # preserve the underlying problem report on lookup failure
            errors.append(f"{family}: {type(exc).__name__}: {exc}")
            if isinstance(exc, urllib.error.HTTPError) and exc.code in {403, 429}:
                break
        if index < len(chosen) - 1:
            sleeper(PAUSE_SECONDS)
    found.sort(key=lambda r: (r["family"], -r["stars"], r["name"].lower()))
    return found, errors, successful


def render_markdown(families: list[str], repos: list[dict], errors: list[str], successful: int) -> str:
    lines = [START, "## Open-source alternatives to inspect", "",
             "Limited public GitHub matches for specific problem families. This is not a complete competitor search. Stars are not users, customers, product quality, or revenue.", "",
             f"Families searched: {len(families)} · Successful searches: {successful} · Matches: {len(repos)}", ""]
    if not families:
        lines.append("No supported specific family was available; no competitor query was run. This does not mean competitors do not exist.")
    for family in families:
        matches = [r for r in repos if r["family"] == family]
        lines.extend([f"### {family}", ""])
        if not matches:
            lines.extend(["No relevant repository returned by this limited search.", ""])
        for r in matches:
            lines.append(f"- **[{html.escape(r['name'])}]({r['url']})** — {html.escape(r['description'])}")
            lines.append(f"  - {r['stars']} stars · {html.escape(r['language'])} · license: {html.escape(r['license'])} · last push: {html.escape(r['pushed'])}")
        lines.append("")
    if errors:
        lines.extend(["### Search warnings", ""] + [f"- {html.escape(e)}" for e in errors] + [""])
    lines.append(END)
    return "\n".join(lines)


def render_html(families: list[str], repos: list[dict], errors: list[str], successful: int) -> str:
    esc = html.escape
    cards = []
    for family in families:
        matches = [r for r in repos if r["family"] == family]
        if not matches:
            cards.append(f'<article class="item"><div class="meta">{esc(family)}</div><p class="muted">No relevant repository returned by this limited search.</p></article>')
        for r in matches:
            cards.append('<article class="item"><div class="meta">' + esc(family) +
                         ' · open-source repository</div><h3><a href="' + esc(r["url"]) +
                         '" target="_blank" rel="noopener noreferrer">' + esc(r["name"]) +
                         '</a></h3><p>' + esc(r["description"]) + '</p><p class="detail"><b>Stars:</b> ' +
                         str(r["stars"]) + ' · <b>Language:</b> ' + esc(r["language"]) +
                         ' · <b>License:</b> ' + esc(r["license"]) + ' · <b>Last push:</b> ' + esc(r["pushed"]) +
                         '</p></article>')
    if not cards:
        cards.append('<p class="muted">No specific problem families are available for this limited lookup.</p>')
    warnings = '<ul>' + ''.join('<li>' + esc(e) + '</li>' for e in errors) + '</ul>' if errors else ''
    return (START + '<section class="panel" id="open-source-alternatives"><h2>Open-source alternatives to inspect</h2>'
            '<p class="muted">Limited public GitHub repository matches, not a complete competitor analysis. Stars are not customers, revenue, or product quality.</p>'
            f'<p class="muted">Families searched: {len(families)} · Successful searches: {successful} · Matches: {len(repos)}</p>'
            f'<div class="grid">{"".join(cards)}</div>{warnings}</section>' + END)


def replace_block(document: str, block: str, html_page: bool) -> str:
    start = document.find(START)
    end = document.find(END, start + len(START)) if start >= 0 else -1
    if start >= 0 and end >= 0:
        return document[:start] + block + document[end + len(END):]
    if html_page:
        anchor = '<section class="panel"><h2>Commercial evidence</h2>'
        if anchor not in document:
            anchor = '</main>'
        return document.replace(anchor, block + anchor, 1) if anchor in document else document + block
    return document.rstrip() + "\n\n" + block + "\n"


def main() -> None:
    if not REPORT.exists() or not PAGE.exists():
        raise FileNotFoundError("Run researcher.py before competitor_research.py")
    report = REPORT.read_text(encoding="utf-8")
    page = PAGE.read_text(encoding="utf-8")
    families = extract_top_families(report)
    repos, errors, successful = collect_alternatives(families)
    REPORT.write_text(replace_block(report, render_markdown(families, repos, errors, successful), False), encoding="utf-8")
    PAGE.write_text(replace_block(page, render_html(families, repos, errors, successful), True), encoding="utf-8")
    print(f"Open-source alternatives: {len(families)} families, {successful} successful searches, {len(repos)} matches, {len(errors)} warnings")


if __name__ == "__main__":
    main()
