"""Write the public dataset: every record of the release without saved announcement text.

Run after build.py. Only the public reason can differ from the database.
"""
import re
import shutil
from collections import defaultdict
from pathlib import Path
import duckdb

HERE = Path(__file__).resolve().parent
RELEASE_DATE = '2026-12-01'
WITHHELD_REASON = 'Reason withheld'
COLLECTION_CUTOFF = '2026-10-28'
FIELDS = ['announcement_date', 'title', 'service', 'release_type', 'enhancement_facets',
          'product_change_level', 'product_change_reason', 'product_change_basis', 'source_url']
NAME = f'aws-announcements-{RELEASE_DATE}.parquet'
PATH = HERE / 'public' / NAME
# The release bundle includes hosted/site/ but omits the rest of hosted/.
HOSTED_DATA = HERE.parent / 'hosted' / 'site' / 'data'


def five_word_windows(text):
    words = re.findall(r'\w+', (text or '').casefold())
    return zip(words, words[1:], words[2:], words[3:], words[4:])


def reasons_to_withhold(db):
    """Find public reasons with a body match outside their own title."""
    candidates = defaultdict(set)
    rows = db.execute("""SELECT source_url, title, product_change_reason FROM announcements
                         WHERE product_change_level IS NOT NULL""").fetchall()
    for url, title, reason in rows:
        for window in set(five_word_windows(reason)).difference(five_word_windows(title)):
            candidates[window].add(url)

    withheld = set()
    bodies = db.execute('SELECT announcement_text FROM announcements')
    while candidates and (batch := bodies.fetchmany(512)):
        for (body,) in batch:
            for window in five_word_windows(body):
                withheld.update(candidates.pop(window, ()))
    return withheld


def public_rows_sql(db):
    """Return the public projection using a temporary table of withheld keys."""
    withheld = reasons_to_withhold(db)
    db.execute('CREATE OR REPLACE TEMP TABLE withheld_reasons (source_url VARCHAR PRIMARY KEY)')
    if withheld:
        db.executemany('INSERT INTO withheld_reasons VALUES (?)', [(url,) for url in sorted(withheld)])
    projection = ', '.join(
        f"CASE WHEN w.source_url IS NOT NULL THEN '{WITHHELD_REASON}' ELSE a.{field} END AS {field}"
        if field == 'product_change_reason' else f'a.{field}'
        for field in FIELDS
    )
    return f"""SELECT {projection} FROM announcements a
               LEFT JOIN withheld_reasons w ON a.source_url = w.source_url
               WHERE a.product_change_level IS NOT NULL"""


def build():
    PATH.parent.mkdir(exist_ok=True)
    with duckdb.connect(str(HERE.parent / 'announcements.duckdb'), read_only=True) as db:
        # Snappy is one of the two codecs the hosted explorer's reader (hyparquet) decodes without extra code.
        rows = public_rows_sql(db)
        db.execute(f"""COPY ({rows} ORDER BY a.announcement_date, a.source_url)
            TO ? (FORMAT parquet, COMPRESSION snappy,
            KV_METADATA {{release_date: '{RELEASE_DATE}', collection_cutoff: '{COLLECTION_CUTOFF}'}})""", [str(PATH)])
        records, withheld = db.execute("""SELECT count(*),
            count(*) FILTER (WHERE product_change_reason = ?) FROM read_parquet(?)""",
            [WITHHELD_REASON, str(PATH)]).fetchone()
    assert records == 22588
    if HOSTED_DATA.parent.is_dir():
        HOSTED_DATA.mkdir(exist_ok=True)
        shutil.copyfile(PATH, HOSTED_DATA / NAME)
    print(f'Wrote {records:,} records to {PATH.relative_to(HERE.parent)} ({withheld:,} reasons withheld)')


if __name__ == '__main__':
    build()
