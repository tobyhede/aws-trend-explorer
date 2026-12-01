"""Load separately frozen refresh inputs without modifying older label cohorts."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / 'refresh_evidence'
BASELINE_COUNT = 22_588
BASELINE_CUTOFF = '2026-10-28'


def inputs():
    return json.loads((EVIDENCE / 'records.json').read_text())


def release():
    return json.loads((EVIDENCE / 'release.json').read_text())


def load():
    from early_label import LEVELS, shingles
    rows = inputs()
    ratings = json.loads((EVIDENCE / 'decisions.json').read_text())
    urls = {row['source_url'] for row in rows}
    assert len(urls) == len(rows) and urls == set(ratings), 'refresh decision coverage mismatch'
    cutoff = release()['cutoff']
    assert all(BASELINE_CUTOFF < row['announcement_date'] <= cutoff for row in rows), 'refresh date outside window'
    decisions = {}
    for row in rows:
        url = row['source_url']
        rating = ratings[url]
        assert rating['level'] in LEVELS and rating['reason'].strip(), url
        assert not (shingles(row['announcement_text']) & shingles(rating['reason'])), f'copied source text: {url}'
        decisions[url] = (rating['level'], rating['reason'], rating['basis'].replace('early_review:', 'refresh evidence:', 1))
    return rows, decisions
