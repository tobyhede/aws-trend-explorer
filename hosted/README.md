# Hosted explorer

The public viewer for one frozen release. It runs entirely in the visitor's browser and reads the public dataset, which holds no saved announcement text. See `GLOSSARY.md`, `docs/adr/0001` and `docs/adr/0002` for the terms and decisions.

This directory is not part of the release bundle. Only `site/` is ever uploaded.

## Layout

| Path | Purpose |
| --- | --- |
| `site/` | Exactly the files that are published. |
| `site/release.js` | Dataset version, date bounds, and rating coverage for the hosted page. |
| `site/counting.js` | All filtering and counting. Touches no page elements. |
| `site/app.js`, `site/index.html`, `site/site.css` | The page. |
| `site/data/` | One dated public dataset per release. Earlier files stay here so their addresses keep working. |
| `site/vendor/hyparquet/` | Pinned copy of hyparquet 1.33.2 (MIT), the Parquet reader. `node.js` is left out because the browser does not need it. |
| `site/_headers` | Cloudflare response headers, read by both Workers and Pages: content security policy, no referrer, long cache for dated data. |
| `pages/` | The public data guide and release notes, limited to the nine public fields. |
| `pages.py` | Writes the five supporting pages into `site/`. |
| `check.mjs`, `local_summaries.py` | Check the counting module against the released aggregates and the local explorer. |
| `check_site.py` | Checks the upload set before publishing. |
| `gate.sh` | The deploy gate: refuses a preview release in production mode, then runs the three checks below. |
| `check_gate.sh` | Checks the deploy gate's behaviour. |
| `smoke.mjs` | Checks a served copy of the site, deployed or local. |
| `check_smoke.mjs` | Checks the smoke check's behaviour against an in-process host with injected faults. |
| `publish.sh` | The manual fallback: direct upload to the Cloudflare Pages project. |

## View it

```sh
python3 -m http.server -d hosted/site 8766
```

Open http://127.0.0.1:8766. Any static file server works. Opening `index.html` as a file does not, because browsers do not load JavaScript modules from `file:` addresses.

## Check it

Run from the repository root. Node 22 or later is needed for these checks and for every deploy, which runs them through the gate.

```sh
.venv/bin/python product_change/verify.py   # the public dataset: nine fields, every record, no announcement text
node hosted/check.mjs                       # JavaScript counts equal matched.csv, monthly.csv, service_matched.csv and serve.py summaries
.venv/bin/python hosted/check_site.py       # the upload set: no announcement text, no third-party requests, pages current, links resolve
```

`sh hosted/gate.sh production` runs all three, and first refuses a release marked as a preview; `sh hosted/gate.sh preview` allows one. A `release.json` with no `preview` key is refused in production mode and treated as a preview in preview mode. The gate uses `$PYTHON` if set, else `.venv/bin/python`. It creates `.venv` from `requirements.txt` when neither exists, and installs `requirements.txt` into a `.venv` that has no duckdb. If a new `.venv` cannot be installed, the gate removes it and fails. `sh hosted/check_gate.sh` checks the gate itself on a temporary copy of the tree, in about a minute.

Check a served copy of the site, deployed or local, with `node hosted/smoke.mjs <base-url>`. It checks that the page and `release.js` report the current release date and cutoff, that every dated Parquet file in `site/data/` downloads in full, that the page and `/data/*` carry the headers `_headers` declares, and that `_headers` and repository files return 404. To run it locally, serve the site as the static-assets Worker that `wrangler.jsonc` at the repository root describes:

```sh
npx --yes wrangler@4.169.1 dev --ip 127.0.0.1 --port 8787   # needs network on first run; does not deploy
node hosted/smoke.mjs http://127.0.0.1:8787
```

A plain static server such as `python3 -m http.server` fails the smoke check, because it ignores `_headers`.

`node hosted/check_smoke.mjs` tests the smoke check itself without network or Wrangler: it serves `site/` from a small in-process host and confirms the smoke check passes a correct host and fails, naming the fault, when a header is missing, an earlier dated Parquet file is absent, the release cutoff is stale or `_headers` is served. The host writes the `_headers` values out as literals, so change them there when `_headers` changes.

Chart rendering and keyboard operation are not automated, and the smoke check covers only part of the deployed site. Before each merge to `main`, check by hand in a browser on the branch preview, and again on the deployed site:

- the annual table and monthly chart draw, and the share view sums to 100%;
- each filter and the search recalculate everything, and Clear filters restores 23,155;
- selecting a table count or a chart segment lists exactly that many records, by mouse and by keyboard (Tab into the chart, arrow keys, Enter);
- record titles open the AWS announcement; paging and CSV export work;
- the Parquet download and every supporting page open;
- on the deployed site, the browser's network panel shows requests to the site's own host only, and no cookies are set.

## Publish

The site's address is https://aws-whats-new.tobyhede.com. Once the setup steps below are done, a merge to `main` publishes it: Cloudflare Workers Builds runs the deploy gate and then deploys `hosted/site/` as the Worker `aws-whats-new` that `wrangler.jsonc` describes. Other branches build a preview and never change the public site. Until the setup is done, the address is served by the Cloudflare Pages project `aws-whats-new`, and `hosted/publish.sh` is the way to publish.

### How a merge to `main` publishes

Workers Builds clones the repository at the merged commit and runs this deploy command:

```sh
sh hosted/gate.sh production && npx --yes wrangler@4.169.1 deploy
```

The gate first refuses a release whose `product_change/refresh_evidence/release.json` marks it as a preview, then runs the three checks above. If the gate fails, `wrangler deploy` does not run, so no new version is deployed and the version already live stays live. The build log in the Cloudflare dashboard shows which check failed. Fix the cause on a branch and merge again, or use Retry build once the cause is outside the repository.

Workers Builds has no setting that marks a build as production, so the gate's mode is written into each command rather than worked out from the branch name. The production branch setting in the dashboard is the only place that decides which branch publishes. Wrangler is pinned in the command because the repository has no `package.json` to pin it.

The gate checks the files, not the served site. After each production deploy, run the smoke check against the public address, then check by hand as listed above:

```sh
node hosted/smoke.mjs https://aws-whats-new.tobyhede.com
```

### Branch previews

A push to any branch other than `main` runs this command instead:

```sh
sh hosted/gate.sh preview && npx --yes wrangler@4.169.1 versions upload
```

Preview mode allows a release marked as a preview, so a release still being prepared can be viewed. The checks still run. `versions upload` uploads a new Worker version without deploying it, so the public site does not change. The build log gives the version's preview URL, of the form `<version-prefix>-aws-whats-new.<subdomain>.workers.dev`. That URL is not named after the branch, and it changes with each push. Run the smoke check against it the same way.

Cloudflare now recommends `npx wrangler preview` for branch testing instead. It gives each branch a URL that stays the same and comments the URL on the pull request, but it needs a `previews` block in `wrangler.jsonc` and a preview host enabled for the Worker. The maintainer may choose it; for an assets-only Worker such as this one, either works.

### Roll back

- **An earlier Worker version.** In the Cloudflare dashboard, open Workers & Pages, then `aws-whats-new`, then Deployments, and roll back to an earlier version. From a terminal with a Cloudflare login, `npx --yes wrangler@4.169.1 rollback` does the same; give a version ID to choose one. A rollback changes only what is served. Revert the change on `main` as well, or the next merge deploys it again.
- **During the move from Pages, the Pages project.** The Pages project `aws-whats-new` and its last upload stay in place until the move is confirmed. If the Worker misbehaves, move the custom domain `aws-whats-new.tobyhede.com` back to the Pages project (step 3 below, in reverse). Do not delete the Pages project until the Worker has served the address without problems.

### Set up automatic deploys

These are steps for the maintainer in the Cloudflare dashboard. They are not done by anything in this repository.

1. Open Workers & Pages, create a Worker named `aws-whats-new` (the name in `wrangler.jsonc`), and connect it to the GitHub repository `tobyhede/aws-trend-explorer`.
2. Under Settings, then Build: set the production branch to `main`, leave the build command empty, set the deploy command to the production command above, enable builds for non-production branches, and set their command to the preview command above.
3. Push a branch and check its preview with the smoke check. Then merge to `main`, and check the Worker's `workers.dev` address with the smoke check.
4. Move the domain: remove `aws-whats-new.tobyhede.com` from the Pages project's Custom domains, then add it to the Worker under Settings, then Domains & Routes. Cloudflare adds the DNS record and the certificate. Run the smoke check against the public address.

Do not enable Cloudflare Web Analytics on the Worker or the Pages project: it injects a third-party script.

Every deploy replaces the whole site, so a dated dataset stays at its address only while its file stays in `site/data/`. Never delete an earlier release's file.

### Manual publish (fallback)

`hosted/publish.sh` uploads `hosted/site/` to the Pages project by direct upload, after running the gate in production mode. Use it only while the Pages project still serves the address, or when the maintainer decides automatic deploys must be bypassed. It needs a Cloudflare login (`npx wrangler login`).

```sh
PAGES_PROJECT=aws-whats-new hosted/publish.sh
```

## Make a new release

1. Finish and verify the release in `product_change/` first.
2. Set the dataset version and cutoff in `product_change/refresh_evidence/release.json` and in `site/release.js`. Update the download link in `site/index.html`. Set `preview` to `false` only when the release is built from the final source snapshot; until then the production gate refuses it.
3. Run `product_change/public_dataset.py`. It writes the new dated file and copies it into `site/data/` beside the earlier ones.
4. Update `pages/release-notes.html` and, if fields or rules changed, `pages/data-guide.html`. Run `hosted/pages.py`.
5. Run `sh hosted/gate.sh production` and check by hand on the branch preview.
6. Merge to `main`. Workers Builds runs the gate again and deploys. Then run the smoke check against the public address and repeat the checks by hand on the deployed site.

`pages.py` copies the method page and the two audit reports from the release. It stops if a source report has changed in a way its link replacements do not expect; review the new report for announcement text before adjusting them.
