"""Reconcile one AWS directory snapshot and one RSS snapshot against the frozen release."""
import argparse
import csv
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

from early_collect import COLUMNS, plain, check


def clean_url(url):
    url = url.replace('https://aws.amazon.comhttps://aws.amazon.com', 'https://aws.amazon.com', 1)
    return re.sub(r'^https://aws\.amazon\.com(?=[a-z])', 'https://aws.amazon.com/', url)


def key(url):
    parsed = urlsplit(clean_url(url))
    if parsed.hostname != 'aws.amazon.com':
        raise ValueError(f'Not an AWS source URL: {url}')
    return re.sub(r'^/about-aws/whats-new/', '/new/', parsed.path).rstrip('/')


def reconcile(directory, rss, baseline, since, through):
    with baseline.open() as stream:
        known = {key(row['source_url']) for row in csv.DictReader(stream)}
    rows = {}
    for batch in directory:
        for record in batch:
            ident = key(record['source_url'])
            if since < record['announcement_date'] <= through and ident not in known:
                url = clean_url(record['source_url'])
                rows.setdefault(ident, dict(record, source_url=url, text_source_url=url,
                                            classification_cohort='December 2026 refresh'))
    directory_count = len(rows)
    for feed in rss:
        for item in ET.parse(feed).findall('.//item'):
            day = parsedate_to_datetime(item.findtext('pubDate')).astimezone(timezone.utc).date().isoformat()
            if not since < day <= through:
                continue
            url = item.findtext('link')
            ident = key(url)
            if ident in known or ident in rows:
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
    parser.add_argument('--since', default='2026-10-28')
    parser.add_argument('--through', default='2026-12-01')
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


if __name__ == '__main__':
    main()
