"""Reconcile one AWS directory snapshot and one RSS snapshot against the frozen release."""
import argparse
import csv
import gzip
import hashlib
import json
import re
import tempfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

from early_collect import COLUMNS, plain, check, to_record
from refresh import BASELINE_CUTOFF, EVIDENCE, inputs, release


def clean_url(url):
    url = url.replace('https://aws.amazon.comhttps://aws.amazon.com', 'https://aws.amazon.com', 1)
    return re.sub(r'^https://aws\.amazon\.com(?=[a-z])', 'https://aws.amazon.com/', url)


def key(url):
    parsed = urlsplit(clean_url(url))
    if parsed.hostname != 'aws.amazon.com':
        raise ValueError(f'Not an AWS source URL: {url}')
    return re.sub(r'^/about-aws/whats-new/', '/new/', parsed.path).rstrip('/')


def publication_alias(record):
    """Match directory aliases only when the ID stem, date, and title all agree."""
    source_id = record.get('source_id') or ''
    if not source_id.startswith('whats-new-v2#'):
        return None
    local_id = source_id.split('#', 1)[1]
    stem = re.sub(r'^([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})-\d+$',
                  r'\1', local_id.removeprefix('launch-'))
    return record['announcement_date'], record['title'].casefold(), stem


def deduplicate_publications(records):
    groups, other = {}, []
    for record in records:
        alias = publication_alias(record)
        if alias is None:
            other.append(record)
            continue
        # The directory ID without the alias prefix or version suffix wins.
        rank = (not record['source_id'].endswith('#' + alias[-1]), record['source_url'])
        if alias not in groups or rank < groups[alias][0]:
            groups[alias] = (rank, record)
    return sorted([*other, *(record for _, record in groups.values())],
                  key=lambda record: (record['announcement_date'], record['source_url']))


def reconcile(directory, rss, baseline, since, through):
    with baseline.open() as stream:
        known = {key(row['source_url']) for row in csv.DictReader(stream)
                 if not row.get('announcement_date') or row['announcement_date'] <= since}
    rows = {}
    for batch in directory:
        for record in batch:
            ident = key(record['source_url'])
            if since < record['announcement_date'] <= through and ident not in known:
                url = clean_url(record['source_url'])
                rows.setdefault(ident, dict(record, source_url=url, text_source_url=url,
                                            classification_cohort='December 2026 refresh'))
    seen_directory_urls = set(rows)
    rows = {key(row['source_url']): row for row in deduplicate_publications(rows.values())}
    directory_count = len(rows)
    for feed in rss:
        for item in ET.parse(feed).findall('.//item'):
            day = parsedate_to_datetime(item.findtext('pubDate')).astimezone(timezone.utc).date().isoformat()
            if not since < day <= through:
                continue
            url = item.findtext('link')
            ident = key(url)
            if ident in known or ident in seen_directory_urls or ident in rows:
                continue
            services = {s.removeprefix('general:products/') for s in (item.findtext('category') or '').split(',')
                        if s.startswith('general:products/')}
            record = dict.fromkeys(COLUMNS)
            record.update(announcement_date=day, title=' '.join(item.findtext('title').split()),
                          service='; '.join(sorted(services)) or 'unknown', source_url=url,
                          source_id=item.findtext('guid'), announcement_text=plain(item.findtext('description')),
                          source_snapshot=feed.name, record_origin='AWS What’s New RSS',
                          text_basis='AWS RSS announcement description', text_source_url=url,
                          classification_cohort='December 2026 refresh')
            rows[ident] = record
    if any(not row['announcement_text'] for row in rows.values()):
        raise ValueError('At least one new announcement has no source text')
    return sorted(rows.values(), key=lambda r: (r['announcement_date'], r['source_url'])), directory_count


def main():
    from early_collect import parse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, action='append', required=True)
    parser.add_argument('--rss', type=Path, action='append', required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--since', default=BASELINE_CUTOFF)
    parser.add_argument('--through', default=release()['cutoff'])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if date.fromisoformat(args.since) >= date.fromisoformat(args.through):
        raise ValueError('Expected a cutoff later than the baseline')
    for snapshot in args.directory:
        check(snapshot)
    rows, directory_count = reconcile([parse(root) for root in args.directory], args.rss,
                                      args.baseline, args.since, args.through)
    args.output.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + '\n')
    print(f'Staged {len(rows)} records ({len(rows)-directory_count} RSS-only); checked {datetime.now(timezone.utc).isoformat()}')


def check_sources():
    """Replay the URL coverage and check the published source fields against the captured AWS responses."""
    root = EVIDENCE / 'sources'
    manifest = json.loads((root / 'manifest.json').read_text())
    frozen = inputs()
    published_fields = ('announcement_date', 'title', 'service', 'source_url',
                        'announcement_text', 'source_id', 'source_snapshot')
    candidates = {}
    directory, feeds = [], []
    with tempfile.TemporaryDirectory() as scratch:
        for index, file in enumerate(manifest['files']):
            data = gzip.decompress((root / file['file']).read_bytes())
            assert hashlib.sha256(data).hexdigest() == file['sha256'], file['file']
            if file['format'] == 'directory':
                batch = [to_record(entry, file['snapshot']) for entry in json.loads(data)['items']]
                directory.append(batch)
                for row in batch:
                    url = clean_url(row['source_url'])
                    candidates.setdefault(key(url), []).append(dict(row, source_url=url))
            else:
                feed = Path(scratch) / str(index) / Path(file['snapshot']).name
                feed.parent.mkdir(parents=True, exist_ok=True)
                feed.write_bytes(data)
                feeds.append(feed)
        # Preserve the RSS records used in intake when the same URL also appears in a later directory response.
        baseline = EVIDENCE.parent / 'announcements.csv'
        original = Path(scratch) / 'empty.csv'
        original.write_text('source_url\n')
        rss_rows, _ = reconcile([], feeds, original, BASELINE_CUTOFF, release()['cutoff'])
        for row in rss_rows:
            candidates.setdefault(key(row['source_url']), []).append(row)
        reconciled, _ = reconcile(directory, feeds, baseline, BASELINE_CUTOFF, release()['cutoff'])
    assert {key(row['source_url']) for row in reconciled} == {key(row['source_url']) for row in frozen}, 'source coverage does not match the frozen intake'
    aliases = json.loads((EVIDENCE / 'aliases.json').read_text())
    for row in [*frozen, *aliases]:
        assert any(all(row[field] == candidate[field] for field in published_fields)
                   for candidate in candidates[key(row['source_url'])]), f"no saved source matches {row['source_url']}"
    print(f'{len(frozen)} refresh records verified against {len(manifest["files"])} saved AWS responses')


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['check']:
        check_sources()
    else:
        main()
