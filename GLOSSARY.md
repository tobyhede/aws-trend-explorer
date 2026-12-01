# AWS announcement explorer

A classified corpus of AWS announcements, the review evidence behind the classifications, and the viewers that present them.

## Language

### Data

**Release bundle**:
The complete archive for one release: every record with saved announcement text, the review evidence, the analysis scripts and the local explorer.
_Avoid_: Archive, zip, package

**Public dataset**:
The records of one release without saved announcement text, published as a single dated file.
_Avoid_: Export, public export, download file

### Analysis

**Substantive output**:
The number of announcements at levels 3–5 (strict) or 2–5 (broad). The count excludes needs-review and outside-scale records. The archived period report counts 1 January to 28 October in each year.

Read the counts with the shares at each level. This measures reported product change, not organisational performance.
_Avoid_: Org performance, productivity, velocity

**Pre-COVID period**:
The calendar years 2010 to 2019.
_Avoid_: Before COVID, pre-pandemic

**COVID period**:
The calendar years 2020 and 2021, reported on their own and counted in neither of the other two periods.
_Avoid_: Pandemic years, transition

**Post-COVID period**:
The calendar years 2022 to 2026, the last of them partial.
_Avoid_: After COVID, post-pandemic

**Bridge sample**:
A random set of already-labelled records that a later group of readers labels again without seeing the recorded labels, to measure how far the two groups' judgments differ. It never changes a recorded label.
_Avoid_: Calibration set, relabel, overlap sample

**Hidden sample**:
A random set of records drawn before any reading, which a different model reads blind as the audit reference. The readers who label those records are not told which records it holds.
_Avoid_: Holdout, test set, gold set

### Labelling passes and audits

Each pass and audit is named by the years it covers. Folder, script and page names keep older words so that paths and links keep working: `historical_review/`, `historical_audit.py` and `historical-audit.html` belong to the 2021–2024 pass and audit, `early_review/` holds the 2010–2020 evidence, and `fresh_accuracy/` and `fresh-audit.html` hold the 2025–2026 fresh-sample audit.

**2010–2020 pass**:
The labelling of the 8,421 records from 2010–2020: two AI readers on every record and a third reading for each disagreement. Its evidence is in `product_change/early_review/`.
_Avoid_: Early pass, new pass

**2021–2024 pass**:
The labelling of the 9,247 records from 2021–2024: one AI reader per record, with targeted review. Its evidence is in `product_change/historical_review/`.
_Avoid_: Historical pass, earlier pass

**2025–2026 pass**:
The labelling of the 4,920 records from 2025 through 28 October 2026. One AI reader rated each record. Its evidence is in `product_change/source_review/`.
_Avoid_: Recent pass, recent ratings, earlier pass

**November refresh**:
The 567 additional announcements dated 29 October to 30 November 2026. Two AI readers rated each record. A third reading settled disagreements. The saved evidence is in `product_change/refresh_evidence/`.

**2010–2020 audit**:
The 2010–2020 pass's labels scored against one blind reading of the hidden sample by a different model. Its evidence is in `product_change/early_review/`, beside the bridge sample and the maintainer's check.
_Avoid_: Early audit

**2021–2024 audit**:
The 2021–2024 pass's initial labels scored against an adjudicated AI reference on a fresh sample of 200 records from 2021–2024, selected before classification. Its evidence is in `product_change/historical_review/`.
_Avoid_: Historical audit

**2025–2026 fresh-sample audit**:
The 2025–2026 pass's labels scored against a blind, adjudicated AI reference on a separate sample of 200 records from 2025–2026. Its evidence is in `product_change/fresh_accuracy/`. "2025–2026 audit" is the short form. It is not the 120-record review sample of the same pass.
_Avoid_: Fresh audit, fresh accuracy

### Viewers

**Local explorer**:
The explorer page run on a recipient's own computer through `serve.py` from the release bundle. It is the same page as the hosted explorer, and it also shows each record's saved announcement text.
_Avoid_: Explorer (unqualified), server, Python explorer

**Hosted explorer**:
The explorer page as published: it runs entirely in a visitor's browser and presents a frozen release without saved announcement text. There is one explorer page; the local and hosted explorers are two ways of running it.
_Avoid_: Explorer (unqualified), WASM version, interactive version, web app
