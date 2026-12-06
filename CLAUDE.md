# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A data bundle and viewer for AWS "What's New" announcements with AI-assigned product-change ratings. The 1 December 2026 dataset covers 23,155 records through 30 November 2026. Start with `README.txt` for distribution and `REPRODUCING.md` for rebuilding the outputs.

There is one explorer page, `hosted/site/`. Published, it is the hosted explorer: a public static site that presents the release from the public dataset, which is the records without saved announcement text. Run through `serve.py`, the same page is the local explorer, and it also shows each record's saved announcement text (ADR 0003). `GLOSSARY.md` fixes the terms release bundle, public dataset, substantive output, the pre-COVID, COVID and post-COVID periods, bridge sample, hidden sample, the labelling passes and audits named by their years, local explorer and hosted explorer; `docs/adr/` records why the public dataset omits text, why the explorer counts in JavaScript, why there is one page, why the repository is public, and why the 2010–2020 labels are measured against the 2021–2026 labels with a bridge sample instead of relabelling everything.

There is no test suite, linter, or build system. `product_change/verify.py` is the correctness check for the release, and `hosted/check.mjs` is the check for the hosted explorer's counting. `hosted/gate.sh` runs both, with `hosted/check_site.py`, before every publish; `hosted/check_gate.sh` checks the gate itself and `hosted/smoke.mjs` checks a served site.

## Commands

All commands run from the repository root. Scripts under `product_change/` import each other as siblings (`from review import ...`), so invoke them by path as shown rather than as modules.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt   # only dependency: duckdb==1.5.6
.venv/bin/python serve.py                             # http://127.0.0.1:8765; --port N, --database PATH
```

Rebuild pipeline, in this order. Stop `serve.py` first: the build opens `announcements.duckdb` read-write.

```sh
.venv/bin/python product_change/historical_audit.py score   # score frozen 2021–2024 predictions against saved references
.venv/bin/python product_change/early_score.py              # score 2010–2020 labels against the audit reference, and the bridge sample
.venv/bin/python product_change/build.py                    # replay decisions into DuckDB, write announcements.csv/json and matched.csv
.venv/bin/python product_change/public_dataset.py           # write the public dataset (Parquet, nine fields, no announcement text)
.venv/bin/python product_change/charts.py                   # SVG charts and aggregate CSVs
.venv/bin/python product_change/verify.py                   # integrated check
.venv/bin/python substantive_trends/periods.py             # rewrite periods.json and periods.txt; fails if PERIODS_REPORT.md quotes a number not in them
.venv/bin/python product_change/package.py                  # writes ../aws_trend_explorer.zip, replacing any existing one
```

`verify.py` reports the checked record count. Read the expected output in `REPRODUCING.md` when verifying a release.

`early_score.py` rewrites `audit_metrics.json`, `bridge_metrics.json` and `scores.txt` in `product_change/early_review/` with identical bytes; a diff there means the evidence or the scoring changed.

After a rebuild you do not mean to commit, run `git checkout -- announcements.duckdb`: DuckDB rewrites the file's bytes even when its contents are unchanged. The file is about 100.7 MB, near GitHub's 100 MiB limit, so before committing a rebuilt database, compact it by copying it into a fresh database. Push with `git -c http.postBuffer=1048576000 push`. After editing a Python module, remove `product_change/__pycache__` and `substantive_trends/__pycache__`.

Offline checks of the 2010–2020 evidence. None needs network access or a model, and none changes a file:

```sh
.venv/bin/python product_change/early_checks.py            # 26 checks with canned replies
.venv/bin/python product_change/early_collect.py check     # saved API responses parse to 8,421 records
.venv/bin/python product_change/early_coverage.py report   # coverage against archived yearly index pages
.venv/bin/python product_change/early_samples.py check     # hidden and bridge samples match their recorded hashes
.venv/bin/python product_change/early_label.py check TARGET  # TARGET: a year 2010–2020, bridge or reference; replays saved readings
.venv/bin/python product_change/early_human.py report      # counts the maintainer's 40 readings; refuses until all are marked
```

November refresh checks. Both replay saved evidence offline:

```sh
.venv/bin/python product_change/refresh_collect.py check
.venv/bin/python product_change/early_label.py check refresh
```

Rebuild the archived October trend study with Matplotlib:

```sh
.venv/bin/python -m pip install -r substantive_trends/requirements.txt
.venv/bin/python substantive_trends/recalculate.py
```

Hosted explorer (needs Node 22 or later). The gate installs `requirements.txt` into `.venv` when `PYTHON` is unset and `.venv` is missing or has no duckdb; the `npx` lines download the pinned wrangler:

```sh
.venv/bin/python hosted/pages.py                          # regenerate the supporting pages in hosted/site/
node hosted/check.mjs                                     # counting module against matched.csv, monthly.csv, service_matched.csv and serve.py summaries
.venv/bin/python hosted/check_site.py                     # upload set: no announcement text, no third-party requests, pages current
sh hosted/gate.sh production                              # deploy gate: refuses a preview release (or one with no `preview` key), then verify.py, check.mjs, check_site.py; `preview` allows one
sh hosted/check_gate.sh                                   # checks the gate itself on a temporary copy of the tree
python3 -m http.server -d hosted/site 8766                # view it; any static server works
npx --yes wrangler@4.169.1 dev --ip 127.0.0.1 --port 8787 # serve hosted/site/ as the static-assets Worker in wrangler.jsonc; never `wrangler deploy`
node hosted/smoke.mjs http://127.0.0.1:8787               # served site: release, every dated Parquet file, _headers headers, 404 outside hosted/site/
node hosted/check_smoke.mjs                               # smoke check self-test: passes a correct host, names each injected fault
PAGES_PROJECT=<name> hosted/publish.sh                    # fallback: direct upload to the Cloudflare Pages project; run only when the maintainer asks
```

Publishing is automatic once the maintainer has set up Cloudflare Workers Builds (`hosted/README.md`, Publish): a merge to `main` runs `sh hosted/gate.sh production && npx --yes wrangler@4.169.1 deploy`, and other branches run the gate in preview mode and upload a Worker version without deploying it. A failed gate deploys nothing. After a production deploy, run `node hosted/smoke.mjs https://aws-whats-new.tobyhede.com`. Rollback is an earlier Worker version and, during the move from Pages, the Pages project `aws-whats-new`. Agents never deploy, roll back, run `publish.sh`, or change Cloudflare settings unless the maintainer asks; merging to `main` publishes, so merge only when the maintainer asks.

`REPRODUCING.md` explains which release bundle matches `release/reproduction.json`. The current record covers 27 November, not the December dataset.

## Rules that are easy to break

- The build replays recorded judgments. It never calls a model and never infers a level from other labels. `build.py:classify` is a plain dictionary lookup, and a record with no decision is an error, not a fallback.
- Some steps created evidence and ran once. Never run them again: they replace saved inputs, draw new samples or ask a model again, which destroys the audits' independence. Only the scoring and `check`/`report` commands are part of reproduction.
  - `historical_audit.py prepare` and `freeze`
  - `early_collect.py collect` and `early_coverage.py fetch`
  - `early_samples.py draw` and `early_human.py draw` (both refuse while their saved draw exists)
  - `early_label.py label` on a target that is already labelled
  - `refresh_collect.py` collection mode for a snapshot already saved. Use its `check` mode instead.
- Labelling (`early_label.py label`) is the only step that calls a model, and it is not part of the build. It runs through `ClaudeCodeClient` (headless `claude -p`) on the maintainer's Claude subscription. Never switch it to `--client api` or ask for an API key; the maintainer rejected API billing.
- Never invent the maintainer's readings in `early_review/human_check/readings.tsv` or a go/no-go decision on issue #7. Ask the maintainer.
- Do not run anything under `magnitude/` to produce current results. That measure (customer consequences, architecture change) is retired; see `magnitude/SUPERSEDED.txt`. `scope/` is likewise earlier-stage evidence.
- The 4,920 ratings, reasons, and provenance of the 2025–2026 pass must stay unchanged. `historical.py:verify_recent_baseline` and `verify.py` enforce this. The 9,247 2021–2024 decisions also stay as recorded: the bridge sample re-reads some of them but never changes a recorded label.
- Corrections go into the recorded evidence (`product_change/audit_corrections.json` as `path: [level, reason]`, or the `REVIEWED` map in `build.py`), keeping the original prediction and audit reference. For a 2010–2020 record the build names the original level in the basis. Then rerun build, public dataset, charts, and verify, then `hosted/pages.py` and the hosted checks. A new release also needs the release date, audit evidence, and `release/reproduction.json` hashes updated.
- This repository is public on GitHub (`tobyhede/aws-trend-explorer`). It contains saved announcement text; the maintainer's judgment is that keeping that public material here as review evidence is fair use (ADR 0004). The public dataset and the hosted explorer still omit the text (ADR 0001): only `hosted/site/` is published as the site, and only after the deploy gate (`hosted/gate.sh`) passes, whether through Workers Builds or `hosted/publish.sh`. Never add `announcement_text`, an excerpt of it, or an index built from it to `hosted/site/` or to the public dataset. The checks are a backstop, not a licence: `verify.py` fails on a text field or a whole saved text in any public field, and `hosted/check_site.py` fails on a run of eight copied words in a page or script, but neither detects a short excerpt written into a reason.
- There is one explorer page. Change `hosted/site/` and both the published site and the local explorer change; never build a second page. Anything that needs saved announcement text must be read from `serve.py` at run time and shown only when the page carries `data-local`, which `serve.py` adds and the published files never have. The root `index.html`, `scope.js`, `magnitude.js` and `product_trends.js` are the earlier local page: `serve.py` no longer serves `index.html`, and they are kept only until the maintainer confirms their removal.
- Do not edit `release/reproduction.json` or `release/documentation_checks.json` between releases. Their `date` field names the release they record. Refresh them only as the release step, after the documentation is final, from a clean-copy rebuild of the release bundle, and only when the maintainer confirms it is a release.
- Before updating the corpus, read `REPRODUCING.md` and the release steps in `hosted/README.md`. Use `product_change/refresh_evidence/release.json` for the Python build date and cutoff, and mirror the values in `hosted/site/release.js`. The hosted checks compare the two builds and the public dataset metadata. Update the current download link and the recipient docs. Keep earlier dated downloads and evidence unchanged.
- The 27 November dataset and the substantive trend reports use the original 28 October cutoff. When updating the explorer, keep those reports on their archived inputs. Do not update their dates or figures to match the live charts.

## Architecture

**Data flow.** `announcements.duckdb` is both input and output. `build.py` reads the `announcements` table, loads the 2025–2026 decisions through `review.py` (from `product_change/source_review/`), the 2021–2024 decisions through `historical.py` (from `product_change/historical_review/`), and 2010–2020 decisions through `early_label.py` (from `product_change/early_review/labels/<year>/final.json`, with `audit_corrections.json` applied), writes them to a `product_change_decisions` table, copies them onto three `product_change_*` columns of `announcements`, and exports CSV and JSON.

`refresh.py` checks the frozen November source records, replays the saved ratings, and supplies those rows to the same build. `charts.py` and `history_charts.py` derive the aggregate CSVs and SVGs. `source_url` is the record key throughout.

**Evidence directories.** `source_review/` (2025–2026 pass), `historical_review/` (2021–2024 pass and 2021–2024 audit), and `fresh_accuracy/` (2025–2026 fresh-sample audit) hold batches, per-reader ratings (`ratings*.tsv`), frozen references, adjudications, and metrics. These are inputs to the build and the audit record. Treat them as append-only evidence, not generated output. `fresh_accuracy/` scores its own earlier frozen snapshot, not the combined export. For 2010–2020, `early_snapshot/` holds the raw AWS directory API responses (the source of the 8,421 records), their manifest and the Internet Archive coverage captures; `early_review/` holds the samples, every reader request and reply with its model, the final labels per year, the bridge and reference readings, the scores and `human_check/`. Never edit anything under `early_snapshot/` or `early_review/` by hand. `early_review/README.txt` and `early_snapshot/README.txt` describe them. The November refresh keeps its source captures, reader requests, replies, and final decisions in `product_change/refresh_evidence/`. Use the two refresh check commands above to verify source coverage and replay.

**Current versus legacy columns.** `product_change_level`, `product_change_reason`, and `product_change_basis` are the current measure. `magnitude`, `affected_workload`, `magnitude_reason`, `magnitude_review`, and `legacy_category` are retired but kept for history. `primary_scope` and `title_stage` are null before 2025 and after 28 October 2026. `release_type` and `enhancement_facets` are null before 2021 and after 28 October 2026. Every 2010–2020 record has two readings; its `product_change_basis` starts with `early_review:`. Multi-valued fields use different separators: `service` uses `'; '` and `enhancement_facets` uses `'|'`.

**Viewer.** `serve.py` is a single-file, read-only `http.server` bound to 127.0.0.1. It serves the explorer page from `hosted/site/` (any file under that folder, with `data-local` added to the page), `/api/text` for one record's saved announcement text, and a fixed whitelist of audit and data paths (the `pages` dictionary; a new one needs an entry there), plus `/api/options`, `/api/summary` (LRU-cached per filter set), `/api/rows` (25 per page), and `/export.csv`. Retired architecture and magnitude audit routes deliberately return 410 with `product_change/retired.html`. The summary and row routes are no longer used by the page; `hosted/check.mjs` still compares the page's counting with them. The earlier local page (`index.html` with `scope.js`, `magnitude.js` and `product_trends.js`) is unserved. `architecture.js` is not loaded by `index.html`.

**Public dataset.** `product_change/public_dataset.py` selects nine fields from `announcements` into `product_change/public/aws-announcements-<release date>.parquet` (Snappy, which the vendored reader decodes without extra code) and copies the file to `hosted/site/data/` when `hosted/` exists. The copy in `product_change/public/` goes into the release bundle; `package.py` includes `hosted/site/` (the explorer page) and leaves the rest of `hosted/` out. Dated files from earlier releases stay in `hosted/site/data/` so their addresses keep working.

**Hosted explorer.** `hosted/site/` is exactly what is uploaded: plain HTML, CSS and JavaScript modules, no bundler, no package install, no CDN. `counting.js` holds all filtering and counting, including the share denominator, and touches no page elements; `app.js` only draws; `release.js` is the one place for the release date and cutoff; `vendor/hyparquet/` is a pinned copy of hyparquet 1.33.2. The page fetches the Parquet file once and counts in memory. Search covers title and reason only, so it can return fewer records than the local explorer. `method.html`, `historical-audit.html` (the 2021–2024 audit), `fresh-audit.html` (the 2025–2026 fresh-sample audit), `early-audit.html` (the 2010–2020 audit), `data-guide.html` and `release-notes.html` in `hosted/site/` are generated by `hosted/pages.py` from the release's reports and from `hosted/pages/`; numbers in `hosted/pages/` are written by hand except the `{placeholders}`; edit the sources, not the outputs. The 120-record review (`review.html`) and raw review evidence are not published.

**Legacy scope summaries.** A scope filter in `serve.py:overview` starts the series in 2025. The legacy scope summaries skip all rows without `primary_scope`, including every November refresh row. The current magnitude summaries include those rows.

## Semantics to preserve in code and prose

`DATA_GUIDE.md` is the authority for field meanings and the rubric. Points that affect calculations:

- Levels `1`–`5`, `U` (needs review), and `NA` (outside scale) are text, and are ordered categories, not weights. Never multiply counts by level.
- `U` and `NA` are explicit decisions, not missing values. In-scale totals include `U` and exclude `NA`. The monthly share view divides by all filtered announcements, including both.
- The explorer counts its same-date period in every year using the collection cutoff. The December release uses 1 January to 30 November, so 2026 is partial. Archived October reports retain their original period.
- Service tags overlap; a multi-service announcement counts once per service, so service totals must not be summed. `unknown` marks a missing tag; 77–98% of each year's records in 2010–2014 are `unknown`, so per-service counts before 2015 measure tagging.
- The 2010–2020 pass and the November refresh used the two-reader method. On the bridge sample, level 3 was 14.0% of the recorded ratings and 20.8% of the two-reader ratings. Read ADR 0005 and the November refresh decision before comparing ratings across methods. A difference can reflect the method rather than AWS output.
- In `substantive_trends/`, "broad" means levels 2–5 and "strict" means levels 3–5. These are analysis thresholds, not part of the rubric.

Documentation in this bundle states its limits carefully: labels are AI judgments, corpus coverage is not proven exhaustive (2012 is known to be incomplete and 2017 is unchecked), level 4 and 5 trends are provisional, and the 2010–2020 protocol rates higher. Keep that hedging when editing docs or adding analysis; a successful rebuild shows reproducibility, not accuracy.

`historical-methods.md` and `subtype-methods.md` describe earlier pipelines whose scripts (`historical/`, `subtype_validation/`) are not in this bundle. Their rebuild commands will not run here.

## Agent skills

### Issue tracker

Issues live in this repository's GitHub Issues, through the `gh` CLI. The earlier hosted explorer spec and issues stay as files under `.scratch/hosted-explorer/`. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repository root. See `docs/agents/domain.md`.
