# NichePilot v3.5

NichePilot is a free, scheduled research aid that screens recent public discussions for concrete problem descriptions, named workarounds, and explicit buying-language signals.

## What it does

- Uses the public Hacker News Algolia API and Stack Exchange API (Stack Overflow site).
- Restricts both sources to a rolling 30-day window; Stack Overflow dates are checked locally as well as in the API request.
- Deduplicates Hacker News comments by story thread so multiple replies do not count as multiple independent customer discussions.
- Filters generic negative or commercial mentions unless a post also contains a concrete problem/request frame.
- Separates generic pricing language from direct buying-language patterns such as “would pay”.
- Assigns narrow, transparent problem-family labels (for example, invoice follow-up, spreadsheet cleanup, build failures, or API synchronisation) instead of merging every candidate into a broad area.
- Keeps unclassified candidates separate rather than inventing a recurring pattern.
- Extracts the strongest problem sentence directly from the source text; it does not generate or rewrite the user's statement.
- Reports possible user context, workaround type, evidence strength, and source links for human review.
- Generates `docs/research.md` and `docs/index.html`.
- Runs a bounded public GitHub repository search for open-source alternatives to up to three top-ranked specific problem families.
- Runs automatically on relevant pushes to `main` (docs-only commits are ignored), weekly on Monday at 02:30 UTC (08:00 India time), and manually.
- Retries transient HTTP throttles/server errors with a small bounded budget, honours `Retry-After`, and surfaces Stack Exchange API-level errors.
- Uses only Python's standard library. No API keys, paid APIs, or third-party Python packages are required.

## Important limitations

NichePilot is not an AI model, market survey, customer interview, competitor crawler, or proof of demand. The problem-family classifier uses explicit keyword rules and can miss or misclassify discussions. An extracted sentence is source text, not verified customer research. Its priority index helps decide what to inspect; it is not a market-demand, revenue, or willingness-to-pay score.

The GitHub lookup covers open-source repository candidates only; it is not a complete commercial competitor search, and stars are not customers or revenue. The current sources are biased toward technical public discussions. Human validation is required: inspect original discussions, research existing alternatives, speak to likely users, and establish whether they already spend time or money solving the issue before building a product.

## Run locally

```bash
python -m unittest discover -s tests -v
python researcher.py
```

The research run writes `docs/research.md` and `docs/index.html`. It may take several minutes and depends on the availability and rate limits of the public APIs.

## First revenue pilot

A browser-local CSV report demo is available at `docs/report-automation.html`. See `FIRST_REVENUE_PILOT.md` for the narrow scope, starting quote, privacy limits, and guardian-supervised commercial requirements. The demo is a proof-of-work sample, not evidence of existing customers or guaranteed income.


## Search-driven distribution

The primary public utility is a free CSV order report checker at docs/report-automation.html. The tool runs in the browser and does not upload CSV contents. docs/sitemap.xml and docs/robots.txt help search engines discover the two public HTML pages. Search indexing and ranking are not guaranteed; the page should remain useful and accurate rather than multiplying thin SEO pages.

The report checker is limited to CSV exports with order ID and amount fields. It flags duplicate IDs, missing or invalid dates and amounts, and calculates totals by status. Results are not accounting or tax advice and the demo assumes one INR currency.
