# NichePilot v3.1

NichePilot is a free, scheduled research aid that screens recent public discussions for concrete problem descriptions, named workarounds, and explicit buying-language signals.

## What it does

- Uses the public Hacker News Algolia API and Stack Exchange API (Stack Overflow site).
- Restricts both sources to a rolling 30-day window; Stack Overflow dates are checked locally as well as in the API request.
- Deduplicates Hacker News comments by story thread so multiple replies do not count as multiple independent customer discussions.
- Filters generic negative or commercial mentions unless a post also contains a concrete problem/request frame.
- Separates generic pricing language from direct buying-language patterns such as “would pay”.
- Estimates the possible user context, problem category, workaround type, and evidence strength for human review.
- Generates `docs/research.md` and `docs/index.html`.
- Runs weekly on Monday at 02:30 UTC (08:00 India time) and can be triggered manually.
- Retries transient HTTP throttles/server errors with a small bounded budget, honours `Retry-After`, and stops rather than retrying early when the requested wait is too long. Stack Exchange API-level errors are surfaced in the report.
- Uses only Python's standard library. No API keys, paid APIs, or third-party Python packages are required.

## Important limitations

NichePilot is not an AI model, market survey, customer interview, competitor crawler, or proof of demand. Its priority index is a transparent way to rank which public discussions deserve inspection; it is not a prediction of demand or revenue. Public technical discussions overrepresent software and developer topics. Platform accounts are not verified independent people, and a statement such as “would pay” is not a purchase commitment.

## Run locally

Requires Python 3.10 or newer:

```bash
python -m unittest discover -s tests -v
python researcher.py
```

Then open `docs/index.html` in a browser. No packages need to be installed.

## Automation and deployment

GitHub Actions runs the research workflow weekly and can also be started from the Actions tab. The workflow writes only:

- `docs/research.md`
- `docs/index.html`

Cloudflare Pages should remain connected to the existing repository and production branch `main`, with the output directory set to `docs` and no build command.

## Responsible use

Only use public APIs within their published limits and access rules. Do not bypass logins, rate limits, or access controls. Do not mass-message people found in discussions. Validate possible problems respectfully with real users before building anything.
