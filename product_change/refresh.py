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


def check_readings():
    """Match frozen source inputs and final decisions to the saved model requests and replies."""
    from early_label import replay_saved_batch
    from refresh_collect import deduplicate_publications

    rows = {row['source_url']: row for row in inputs()}
    frozen = json.loads((EVIDENCE / 'decisions.json').read_text())
    replayed = {}
    aliases = json.loads((EVIDENCE / 'aliases.json').read_text())
    observed = {**rows, **{row['source_url']: row for row in aliases}}
    assert {row['source_url'] for row in deduplicate_publications(observed.values())} == rows.keys(), 'alias selection does not match the frozen intake'
    for batch in sorted((EVIDENCE / 'readings').iterdir()):
        requests, decisions = replay_saved_batch(batch)
        assert not (replayed.keys() & decisions.keys()), f'{batch}: duplicated reading'
        for request in requests:
            row = observed[request['url']]
            assert (request['date'], request['title'], request['text']) == (
                row['announcement_date'], row['title'], row['announcement_text']), f'{batch}: request does not match saved source'
        replayed.update(decisions)
    assert replayed.keys() == observed.keys(), 'reading batches do not cover the frozen observations'
    assert {url: replayed[url] for url in rows} == frozen, 'refresh decisions do not replay'
    print(f'{len(frozen)} refresh decisions replayed from saved requests and replies ({len(aliases)} source aliases excluded)')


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
