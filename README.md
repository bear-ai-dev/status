# Specific Labs status

The public status page for Specific Labs services, published at
https://status.withspecific.com (hosted on Vercel; a copy is also served by GitHub Pages at
https://bear-ai-dev.github.io/status/).

## What it monitors

| Service | URL checked |
| --- | --- |
| Specific Marketplace | https://usespecific.com/ |
| Lemon Code website | https://lemoncode.ai/ |
| Lemon Code docs | https://lemoncode.ai/docs |
| Specific Labs website | https://withspecific.com/ |

Every 15 minutes the `check` workflow (`.github/workflows/check.yml`) runs `scripts/check.py` on a
GitHub-hosted runner. The script sends one GET request to each URL with `curl`, waits at most
20 seconds, and does not follow redirects. A service is **Up** when it answers with an HTTP 2xx
status. Anything else is **Down**: an error status, a redirect, a timeout or no connection.

Each result (time, URL, HTTP status and response time in milliseconds) is added to
`data/history.json`, which keeps the last 30 days. The script then rebuilds `index.html` with one
row per service: current status, time of the last check (UTC), and uptime over the last 24 hours
and 7 days. Uptime is the share of checks in that period that were Up.

If anything changed, the workflow commits both files as `github-actions[bot]` with the workflow's
own `GITHUB_TOKEN`. There is no personal token and no other secret. GitHub Pages serves the root
of the `main` branch.

The script calls nothing except the four URLs above, and the page loads nothing from other sites.

## Posting an incident

Incidents are posted by editing `incidents.md`. The page shows its contents under "Incidents".

1. Edit `incidents.md` on `main` (the pencil icon on GitHub is enough). Add the newest incident
   first, below the comment block, in this format:

   ```markdown
   ## 2026-12-01 14:20 UTC: Lemon Code docs unavailable
   - 15:05 UTC Resolved: the docs are back. Cause: a failed deployment, rolled back.
   - 14:20 UTC Investigating: the docs pages return errors. Data is not affected.
   ```

   A line starting with `## ` starts an incident, a line starting with `- ` is an update, and any
   other line is shown as a paragraph. Text is shown exactly as typed: HTML is not run.
2. Publish it at once from Actions > check > Run workflow, or with
   `gh workflow run check.yml -R bear-ai-dev/status`. Otherwise it appears with the next
   scheduled check, within about 15 minutes.

Keep resolved incidents in the file. The list is the public incident history.

Do not edit `index.html` or `data/history.json` by hand. The workflow rewrites them on every run.

## Changing what is monitored

Edit `SERVICES` in `scripts/check.py`, update the table above, and run the tests.

## Running it locally

From the repository root, `python3 scripts/check.py` checks the four URLs and rewrites
`data/history.json` and `index.html`.

The tests use pytest, with `unittest.mock` standing in for `curl`, so they make no network calls.
They need Python 3.11 or later and the dev tools pinned in `pyproject.toml`:

```sh
python3 -m pip install --group dev
python3 -m coverage run -m pytest && python3 -m coverage report
ruff check . && ruff format --check . && mypy
```

Coverage must stay at 100%.

## Notes

- GitHub can start scheduled runs late when it is busy. If no check has run for 2 hours, the page
  shows a warning that it may be out of date.
- Keep the schedule at every 15 minutes or slower. Each commit rebuilds the Pages site, and GitHub
  Pages has a soft limit of 10 builds per hour for sites published from a branch.
- GitHub turns off scheduled workflows in public repositories after 60 days without activity. If
  the checks stop, turn the workflow back on under Actions > check.
- `actions/checkout` is pinned to the commit of release v7.0.1.
