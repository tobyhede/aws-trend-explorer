"""Exercise only the public export with synthetic, disposable data."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import duckdb

import package
import public_dataset


WITHHELD = "Reason withheld"
EXAMPLE = [
    ("same", "Example A", "Refinement: change one setting after each batch.",
     "Before processing, change one setting after each batch. Continue when ready."),
    ("cross", "Example B", "Refinement: send status signals between two test nodes.",
     "The filing workflow changes."),
    ("title", "Lunar Trial Queue Scheduling Update",
     "LUNAR TRIAL QUEUE SCHEDULING UPDATE.",
     "Lunar Trial Queue Scheduling Update is the name of this example."),
    ("short", "Example D", "Change the retry interval.",
     "Change the retry interval when the queue pauses."),
    ("mixed", "Night Trial Gateway Routing Update",
     "Night Trial Gateway Routing Update. Cache four reports before midnight.",
     "Night Trial Gateway Routing Update. Cache four reports before midnight."),
    ("case", "Example F", "Monitor queue processing across test zones.",
     "Monitor QUEUE processing, across test zones."),
]


class PublicExcerptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Keep real datasets, including the dated hosted files, outside the test.
        sandbox = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent.parent)
        cls.addClassCleanup(sandbox.cleanup)
        root = Path(sandbox.name) / "release"
        root.mkdir()
        cls.root = root
        here = root / "product_change"
        here.mkdir()
        database = root / "announcements.duckdb"
        hosted = root / "hosted" / "site" / "data"
        hosted.mkdir(parents=True)
        prior_hosted = hosted / "aws-announcements-2000-01-01.parquet"
        path = here / "public" / public_dataset.NAME
        path.parent.mkdir()
        prior_bundled = path.parent / prior_hosted.name
        columns = ",".join(public_dataset.FIELDS)
        with duckdb.connect(str(database)) as db:
            db.execute("""
                CREATE TABLE announcements AS SELECT DATE '2010-02-01' AS announcement_date,
                    'Synthetic example' AS title, 'Fixture' AS service, 'feature' AS release_type,
                    '' AS enhancement_facets, '2' AS product_change_level,
                    'Original reason.' AS product_change_reason, 'fixture' AS product_change_basis,
                    'fixture-' || i AS source_url, 'Empty fixture.' AS announcement_text
                FROM range(?) AS sample(i)
            """, [22588 - len(EXAMPLE)])
            db.executemany("""
                INSERT INTO announcements VALUES
                    (DATE '2010-02-01', ?, 'Fixture', 'feature', '', '2', ?, 'fixture', ?, ?)
            """, [(title, reason, url, body) for url, title, reason, body in EXAMPLE])
            db.execute("""
                INSERT INTO announcements VALUES (DATE '2010-02-01', 'Excluded fixture',
                    'Fixture', 'feature', '', NULL, NULL, 'fixture', 'excluded',
                    'The lab can send status signals between two test nodes as needed.')
            """)
            db.execute(f"COPY (SELECT {columns} FROM announcements LIMIT 1) "
                       "TO ? (FORMAT parquet)", [str(prior_hosted)])
        cls.prior_bytes = prior_hosted.read_bytes()
        prior_bundled.write_bytes(cls.prior_bytes)

        with patch.multiple(public_dataset, HERE=here, PATH=path, HOSTED_DATA=hosted):
            public_dataset.build()

        with duckdb.connect(str(database), read_only=True) as db:
            def rows(query, params):
                return {row[-1]: row for row in db.execute(query, params).fetchall()}

            cls.local = rows(f"SELECT {columns} FROM announcements "
                             "WHERE product_change_level IS NOT NULL", [])
            cls.public = rows(f"SELECT {columns} FROM read_parquet(?)", [str(path)])
        cls.prior_hosted = prior_hosted.read_bytes()
        cls.prior_bundled = prior_bundled.read_bytes()
        cls.hosted_matches = (hosted / public_dataset.NAME).read_bytes() == path.read_bytes()

    def test_preserve_records_frozen_inputs_and_prior_files(self):
        self.assertEqual(len(self.public), 22588)
        self.assertEqual(self.public.keys(), self.local.keys())
        self.assertTrue(self.hosted_matches)
        self.assertEqual(self.prior_hosted, self.prior_bytes)
        self.assertEqual(self.prior_bundled, self.prior_bytes)
        reason = public_dataset.FIELDS.index("product_change_reason")
        for url, original in self.local.items():
            self.assertEqual(self.public[url][:reason] + self.public[url][reason + 1:],
                             original[:reason] + original[reason + 1:], url)
        for url, _, original, _ in EXAMPLE:
            self.assertEqual(self.local[url][reason], original, url)

    def test_package_includes_only_active_public_copy_and_keeps_hosted_history(self):
        for name in ("historical-methods.md", "subtype-methods.md", "hosted/site/index.html", "hosted/site/app.js"):
            (self.root / name).write_text("Synthetic packaging fixture.\n")
        with patch.object(package, "HERE", self.root / "product_change"):
            package.package()
        archive = self.root.parent / "aws_trend_explorer.zip"
        with ZipFile(archive) as bundle:
            names = bundle.namelist()
            current = f"product_change/public/{public_dataset.NAME}"
            self.assertEqual([n for n in names if n.startswith("product_change/public/")], [current])
            self.assertEqual(bundle.read(f"hosted/site/data/{public_dataset.NAME}"), bundle.read(current))
            self.assertEqual(bundle.read("hosted/site/data/aws-announcements-2000-01-01.parquet"), self.prior_bytes)
        self.assertEqual((self.root / "product_change/public/aws-announcements-2000-01-01.parquet").read_bytes(),
                         self.prior_bytes)

    def test_public_reasons_withhold_body_matches_except_own_title(self):
        reason = public_dataset.FIELDS.index("product_change_reason")
        expected = {"same": WITHHELD, "cross": WITHHELD, "mixed": WITHHELD, "case": WITHHELD}
        for url, _, original, _ in EXAMPLE:
            with self.subTest(case=url):
                self.assertEqual(self.public[url][reason], expected.get(url, original))


if __name__ == "__main__":
    unittest.main()
