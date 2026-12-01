"""Regression tests for whitespace in AWS Transform service tags."""
import csv
import io
from contextlib import nullcontext, redirect_stdout
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

import duckdb

import charts

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import serve


class AuditServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = duckdb.connect()
        self.addCleanup(self.db.close)
        self.db.execute("""
            CREATE TABLE announcements (
                announcement_date DATE, service VARCHAR, product_change_level VARCHAR,
                release_type VARCHAR, enhancement_facets VARCHAR, primary_scope VARCHAR
            )
        """)
        self.db.executemany(
            "INSERT INTO announcements VALUES ('2025-05-15', ?, '3', NULL, NULL, NULL)",
            [(service,) for service in (
                'aws-transform', 'aws-transform ', 'aws-transform ; aws-transform-vmware',
            )],
        )

    def test_local_service_options(self):
        self.assertEqual(serve.options(self.db)['service'], ['aws-transform', 'aws-transform-vmware'])

    def test_local_summary_service_breakdown(self):
        self.assertEqual(serve.overview(self.db, {})['breakdown']['service'], [
            {'tag': 'aws-transform', 'previous': 3, 'current': 0},
            {'tag': 'aws-transform-vmware', 'previous': 1, 'current': 0},
        ])

    def test_local_service_filter(self):
        self.assertEqual(serve.overview(self.db, {'service': 'aws-transform'})['total'], 3)

    def test_chart_service_counts(self):
        service_csv = io.StringIO()
        output = MagicMock()
        output.__truediv__.side_effect = lambda name: (
            MagicMock(open=MagicMock(return_value=nullcontext(service_csv)))
            if name == 'service_matched.csv' else MagicMock()
        )
        with (
            patch.object(charts, 'HERE', output),
            patch.object(charts.duckdb, 'connect', return_value=nullcontext(self.db)),
            patch('history_charts.charts'),
            redirect_stdout(io.StringIO()),
        ):
            charts.charts()
        service_csv.seek(0)
        self.assertEqual(list(csv.DictReader(service_csv)), [
            {'year': '2025', 'service': 'aws-transform', 'level': '3', 'announcements': '3'},
            {'year': '2025', 'service': 'aws-transform-vmware', 'level': '3', 'announcements': '1'},
        ])


if __name__ == '__main__':
    unittest.main()
