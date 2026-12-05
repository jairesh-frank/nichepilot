#!/usr/bin/env python3
"""Niche Scout: extract recurring topic phrases from public RSS titles.

Standard-library only. Treat results as idea signals, not demand or profit proof.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape
from pathlib import Path
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

FEEDS = [
    ("Hacker News", "https://hnrss.org/frontpage"),
    ("Reddit / Entrepreneur", "https://www.reddit.com/r/Entrepreneur/.rss"),
    ("Reddit / SideProject", "https://www.reddit.com/r/SideProject/.rss"),
]
OUT = Path("docs")
STOP = {
    "about","after","again","also","among","because","been","before","being",
    "between","both","could","does","doing","from","have","having","here",
    "into","just","more","most","much","must","only","other","over","same",
    "some","such","than","that","their","them","then","there","these","they",
    "this","those","through","under","until","very","what","when","where",
    "which","while","with","would","your","you","will","should","could",
    "https","http","www","com","reddit","hacker","news","today","2026",
    "2025","2024","new","how","why","what","who","for","and","the","are",
    "was","were","has","had","its","it's","can","not","but","out","get",
    "use","using","used","make","made","one","two","our","all","any"
}

def fetch_feed(name, url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "NicheScout/0.1 (RSS research; contact: repo owner)"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            raw = response.read(1_500_000)
        root = ET.fromstring(raw)
        items = []
        # RSS 2.0
        for item in root.findall(".//item"):
            title = item.findtext("title", default="").strip()
            link = item.findtext("link", default="").strip()
            if title:
                items.append((title, link, name))
        # Atom
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//a:entry", ns):
            title = entry.findtext("a:title", default="", namespaces=ns).strip()
            link_el = entry.find("a:link", ns)
            link = link_el.attrib.get("href", "") if link_el is not None else ""
            if title:
                items.append((title, link, name))
        return items[:80], None
    except Exception as exc:
        return [], f"{name}: {type(exc).__name__}: {exc}"

def tokens(title):
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{2,}", title.lower())
    return [w.strip("-.") for w in words if w not in STOP and len(w.strip("-.")) > 2]

def analyze(items):
    counts = Counter()
    sources = defaultdict(set)
    examples = defaultdict(list)
    for title, link, source in items:
        ws = tokens(title)
        phrases = set(ws)
        phrases.update(" ".join(pair) for pair in zip(ws, ws[1:]))
        for phrase in phrases:
            if len(phrase) < 4:
                continue
            counts[phrase] += 1
            sources[phrase].add(source)
            if len(examples[phrase]) < 2:
                examples[phrase].append((title, link))
    ranked = []
    for phrase, count in counts.items():
        if count < 2:
            continue
        # Transparent heuristic: repeat mentions + cross-source presence.
        score = count + 2 * len(sources[phrase])
        ranked.append((score, count, len(sources[phrase]), phrase, examples[phrase]))
    return sorted(ranked, reverse=True)[:20]

def write_outputs(items, ranked, errors):
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# NichePilot opportunity research report",
        "",
        f"Generated: **{stamp}**",
        "",
        f"Items collected: **{len(items)}**",
        "",
        "> These are recurring phrases in sampled public feed titles. They are not keyword-volume data, proof of customer demand, or a prediction of income. Review sources and validate ideas before acting.",
        "",
        "## Recurring topic signals",
        "",
        "| Phrase | Signal score | Mentions | Sources |",
        "|---|---:|---:|---:|",
    ]
    for score, count, source_count, phrase, examples in ranked:
        lines.append(f"| {phrase} | {score} | {count} | {source_count} |")
    if not ranked:
        lines.append("| No repeated phrases yet | — | — | — |")
    lines += ["", "## Example source items", ""]
    for score, count, source_count, phrase, examples in ranked[:10]:
        lines.append(f"### {phrase}")
        for title, link in examples:
            safe_title = title.replace("[", "\\[").replace("]", "\\]")
            lines.append(f"- [{safe_title}]({link})" if link else f"- {safe_title}")
        lines.append("")
    lines += ["## Feed status", ""]
    for name, url in FEEDS:
        lines.append(f"- [{name}]({url})")
    if errors:
        lines += ["", "## Feeds that could not be read", ""]
        lines += [f"- {e}" for e in errors]
    lines += ["", "## Next validation steps", "",
              "1. Read the linked discussions; do not rely on phrase counts alone.",
              "2. Write down the specific problem people describe.",
              "3. Check whether existing products already solve it well.",
              "4. Look for evidence that people would use a better solution.",
              "5. Only then decide whether a directory or tool would help.",
              ""]
    report = "\n".join(lines)
    (OUT / "research.md").write_text(report, encoding="utf-8")

    rows = []
    for score, count, source_count, phrase, _ in ranked:
        rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                escape(phrase), score, count, source_count
            )
        )
    table = "\n".join(rows) or "<tr><td colspan='4'>No repeated phrases yet.</td></tr>"
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NichePilot — Opportunity Signals</title>
<style>
body{{font:16px/1.55 system-ui,sans-serif;max-width:900px;margin:40px auto;padding:0 18px;color:#20242a}}
h1{{line-height:1.15}}.note{{background:#f2f5f8;padding:14px;border-radius:10px}}
table{{border-collapse:collapse;width:100%;margin:22px 0}}th,td{{padding:10px;border-bottom:1px solid #ddd;text-align:left}}
th{{background:#f6f7f8}}small{{color:#555}}
</style></head><body>
<h1>NichePilot</h1><p><small>Generated {escape(stamp)} · {len(items)} feed items sampled</small></p>
<p class="note"><strong>Important:</strong> These are recurring phrases in public feed titles, not search-volume data, proof of demand, or a promise of income.</p>
<h2>Recurring topic signals</h2>
<table><thead><tr><th>Phrase</th><th>Score</th><th>Mentions</th><th>Sources</th></tr></thead><tbody>{table}</tbody></table>
<p><a href="research.md">Read full report and source links</a></p>
<p><small>Research sources: Hacker News RSS and public Reddit community feeds. Feed availability may vary.</small></p>
</body></html>"""
    (OUT / "index.html").write_text(html, encoding="utf-8")

def main():
    all_items, errors = [], []
    for name, url in FEEDS:
        items, error = fetch_feed(name, url)
        all_items.extend(items)
        if error:
            errors.append(error)
        time.sleep(1)
    ranked = analyze(all_items)
    write_outputs(all_items, ranked, errors)
    print(f"Collected {len(all_items)} items; wrote docs/research.md and docs/index.html")
    print(f"Repeated phrases: {len(ranked)}")
    if errors:
        print("Feed warnings:", " | ".join(errors))

if __name__ == "__main__":
    main()
