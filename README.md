# NichePilot — zero-cost opportunity discovery starter

NichePilot is a small scheduled research system. It reads public RSS feeds, identifies repeated phrases in item titles, and publishes a transparent research report. It does not claim that a phrase has search volume, customer demand, or profit potential.

## Architecture
- GitHub repository: stores code and runs scheduled Python jobs.
- GitHub Actions: runs the research workflow weekly and on demand.
- Cloudflare Pages: hosts the static report website.
- Python standard library: no Python package installation required.

## Account and age requirements
Create and use accounts only if you meet each provider's age requirements and local rules. Do not enter a false birth date or bypass verification. If a provider requires an adult account holder, an eligible parent or guardian must own and supervise that account and its obligations.

## Setup
1. Create a GitHub repository named `nichepilot`. A public repository is simplest for this starter.
2. Download and extract this ZIP.
3. Upload the contents of the extracted `nichepilot-starter` folder to the repository root, preserving `.github/workflows/`.
4. Commit the files to the `main` branch.
5. In GitHub, open **Actions** and select **NichePilot weekly research**.
6. Click **Run workflow**. Wait for the run to complete.
7. In the repository, open `docs/research.md` to see the report.
8. For public website hosting, connect the repository to Cloudflare Pages using an account whose holder is eligible under Cloudflare's current terms:
   - Cloudflare dashboard → Workers & Pages → Create → Pages → Connect to Git.
   - Choose the `nichepilot` repository.
   - Framework preset: **None**.
   - Build command: leave blank.
   - Build output directory: `docs`.
   - Deploy.
9. Cloudflare Pages will deploy the static files and redeploy when the connected branch receives updates.

Do not configure GitHub Pages for the commercial website. GitHub Pages is not intended for sites primarily directed at facilitating commercial transactions or commercial SaaS.

## Schedule
The workflow runs every Monday at 02:00 UTC (07:30 India time). Scheduled GitHub Actions runs can be delayed. You can run it manually from Actions.

## Cost controls
- This starter uses Python's standard library and does not call an AI API.
- It contains no paid API, paid fallback, payment integration, or billing setup.
- GitHub Actions has service limits and terms; keep the workflow short.
- Cloudflare Pages free-plan limits and terms apply.
- No custom domain is included.

## What the score means
The score is a transparent heuristic based on repeated phrases and how many feeds mention them. It is not keyword-volume data, proof of customer demand, low-competition evidence, or a prediction of income.

## Safety and quality
- Treat RSS items as untrusted public input.
- Do not scrape sites aggressively or republish other people's writing.
- Use source links for research, and write original explanations.
- Do not automatically send emails, sign agreements, apply to affiliate programs, spend money, or collect sensitive visitor information.
- Do not publish a page until its claims, sources, links, and usefulness have been reviewed.

## Next milestone
Validate one problem with evidence from multiple sources and build one useful original resource around it. Only then consider adding an AI API, after checking the current account eligibility, pricing, quotas, data-use terms, and privacy implications.
