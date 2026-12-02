# Free progressive report URL with automatic GitHub runs

GitHub Actions continues to collect TH, BL, FL and SS measurements at the existing
9 AM and 6 PM IST scheduled times. The same workflow can publish the completed
report bundle to a separate Cloudflare address. Your Mac can be off.

The new address opens the progressive HTML report directly. Cumulative Excel,
individual reports and the dated-run dashboard are hosted alongside it.

## One-time account setup

1. Sign in or create a free account at <https://dash.cloudflare.com/>. Use the
   Workers Free plan and configure your account's `workers.dev` subdomain in
   Workers & Pages. A purchased domain is not needed.
2. Find your Cloudflare Account ID. Create an API token using **Edit Cloudflare
   Workers**, scoped to this account. Follow the official
   [GitHub Actions authentication instructions](https://developers.cloudflare.com/workers/ci-cd/external-cicd/github-actions/).
3. In the PageSpeedTool repository, open **Settings > Secrets and variables >
   Actions > Secrets**. Add these repository secrets:

   | Name | Value |
   | --- | --- |
   | `CLOUDFLARE_ACCOUNT_ID` | Your Cloudflare Account ID |
   | `CLOUDFLARE_API_TOKEN` | The scoped Cloudflare API token |

   Enter the token directly into GitHub's secret field. Do not put it in chat or
   source files. This is a Cloudflare token, separate from your GitHub Git token.
4. On the **Variables** tab, add `PAGESPEED_CLOUDFLARE_ENABLED` with value `true`.
5. Push the prepared source update to `main`. In **Actions > Daily PageSpeed
   reports > Run workflow**, choose `main` and uncheck **Collect new measurements**
   for the first publication of your existing history. Start a new workflow run.
6. When **Publish the separate progressive report** succeeds, open its Summary.
   The **Separate progressive report URL** section contains the real report and
   Excel links. Cloudflare determines the final account-specific hostname.

The URL will have this form (example only):

```text
https://pagespeed-reports.YOUR-SUBDOMAIN.workers.dev/
```

The root redirects to `/progressive/report.html`. The dashboard remains at
`/index.html`. Both addresses update after each scheduled or manual publication.
The Worker name is configured in `wrangler.jsonc`; keep it stable to retain the
same address. GitHub Pages also receives the same report bundle.

## Free-plan limits

This is an assets-only deployment: it serves the generated HTML, Excel and JSON
files. It does not run Python or Chrome on Cloudflare, and does not configure a
paid Worker, database, browser service or purchased domain. Keep your Cloudflare
account on the Free plan.

Cloudflare documents [free, unlimited static-asset requests and no additional
asset-storage cost](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/).
The Free plan permits [20,000 files per deployment and 25 MiB per individual
file](https://developers.cloudflare.com/workers/platform/limits/#static-assets).
`cloudflare_publish.py` checks these limits before deployment and stops with an
error if a report grows too large. It never upgrades the account or deletes
historical measurements. Larger histories can be split into smaller report
files in a future update.

GitHub continues using standard runners in a public repository. The existing
artifact is reused for both hosts and removed after both publication jobs succeed
(or Cloudflare is disabled). After a publication failure it remains available
for a retry until its one-day retention expires.
Canonical history remains on `report-history`, independent of Cloudflare's
deployment retention. Platform free-plan terms and limits still apply.

## Local checks

If you prefer entering your token in a local file, use
`~/Desktop/PageSpeed Cloudflare Settings.txt` and then double-click
`Publish Cloudflare Report.command` on the Desktop. The file is outside the
project repository and its permissions are restricted to your macOS user.
The launcher fetches current canonical cloud history, builds reports in a
temporary folder, and deploys without collecting measurements or printing the
token. It requires internet access from normal macOS Terminal. This initial
publication still needs the repository secrets above for subsequent automatic
GitHub publications.

```bash
.venv/bin/python publish_static.py _site --repository suryanarayanand/PageSpeedTool
.venv/bin/python cloudflare_publish.py prepare _site
```

These commands rebuild saved results and prepare the routing files. They do not
collect new measurements or contact Cloudflare. A live deployment needs the
Cloudflare account setup and repository secrets above.
