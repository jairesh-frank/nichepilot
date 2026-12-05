# NichePilot v2

A free, scheduled problem-discovery prototype. It searches public Hacker News comments and Stack Overflow questions for explicit descriptions of friction, workarounds, urgency, and pricing language.

## What it does

- Uses free public APIs; no API keys or Python packages required.
- Searches a rolling 30-day window.
- Deduplicates discussion items.
- Scores explicit pain/workaround/pricing/urgency language with a visible heuristic.
- Groups evidence into broad problem areas.
- Generates `docs/index.html` and `docs/research.md`.
- GitHub Actions refreshes the site every Monday at 02:30 UTC (08:00 India time) and can be run manually.

## Important limitations

This is **not an AI model**, not a representative market survey, and not proof of customer demand or willingness to pay. It does not estimate search volume, market size, or revenue. A score is only a way to prioritize which links to inspect. The sources are currently technical/founder-oriented, so the results may overrepresent software problems.

## Run locally

Requires Python 3.10+:

```bash
python researcher.py
```

Then open `docs/index.html` in a browser.

## Update the existing GitHub repository

1. Download and extract the v2 ZIP.
2. Open GitHub Desktop and select the existing `nichepilot` repository.
3. In GitHub Desktop choose **Repository → Show in Explorer**.
4. Copy the new `researcher.py`, `.github` folder, and `README.md` into that repository folder, replacing existing files when Windows asks.
5. Do not delete the repository's `.git` folder.
6. Back in GitHub Desktop, review the changed files.
7. Enter summary `Upgrade NichePilot research engine` and click **Commit to main**.
8. Click **Push origin**.
9. On GitHub, open the repository → **Actions** → **NichePilot weekly research** → **Run workflow** → **Run workflow**.
10. Wait for the run to finish with a green check. Cloudflare Pages should automatically redeploy after the workflow commits the updated `docs` files.

## Deployment

Cloudflare Pages should remain connected to the same GitHub repository and production branch `main`, with:
- Framework preset: None
- Build command: blank
- Build output directory: `docs`
- Root directory: `/`

No Cloudflare API token or environment variables are needed for this static site.

## Responsible use

Only use public pages within their published access rules. Do not bypass rate limits, logins, or access controls. Do not mass-message people from the research results. Validate problems respectfully with real users before building.
