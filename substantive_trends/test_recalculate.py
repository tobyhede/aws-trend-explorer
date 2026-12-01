"""Check that refreshing the explorer does not change the archived October study."""
import csv
import unittest
from pathlib import Path
from unittest.mock import patch

import recalculate


class ReachedOutputs(Exception):
    pass


class OctoberStudyTest(unittest.TestCase):
    def test_current_bundle_rebuilds_october_annual_totals(self):
        evidence = Path(__file__).with_name('annual_matched.csv')
        with evidence.open(newline='') as stream:
            expected = [(int(row['year']), int(row['all']), int(row['strict']), int(row['broad']))
                        for row in csv.DictReader(stream)]

        def verify_first_output(name, rows):
            self.assertEqual(name, 'annual_matched.csv')
            self.assertEqual([(row['year'], row['all'], row['strict'], row['broad'])
                              for row in rows], expected)
            raise ReachedOutputs

        # Check the computation without rewriting the report or importing Matplotlib.
        with patch.object(recalculate, 'write_csv', verify_first_output):
            with self.assertRaises(ReachedOutputs):
                recalculate.main()


if __name__ == '__main__':
    unittest.main()
