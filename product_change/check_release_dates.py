"""Check that the local explorer uses the cutoff in the frozen release metadata."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseDates(unittest.TestCase):
    def test_server_uses_cutoff_from_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / 'product_change'
            evidence = package / 'refresh_evidence'
            evidence.mkdir(parents=True)
            shutil.copyfile(ROOT / 'serve.py', root / 'serve.py')
            shutil.copyfile(ROOT / 'product_change' / 'refresh.py', package / 'refresh.py')
            meta = json.loads((ROOT / 'product_change' / 'refresh_evidence' / 'release.json').read_text())
            meta['cutoff'] = '2026-11-17'
            (evidence / 'release.json').write_text(json.dumps(meta))
            program = """
import duckdb
from serve import LAST, drill
where, args = drill({'magnitude_matched': '1'})
with duckdb.connect() as db:
    dates = db.execute('''
        select announcement_date from (values (date '2025-11-17', '3'),
                                              (date '2025-11-18', '3'))
        t(announcement_date, product_change_level)
        where true ''' + where + ' order by 1', args).fetchall()
print(LAST.isoformat(), ','.join(day.isoformat() for day, in dates))
"""
            result = subprocess.check_output([sys.executable, '-c', program], cwd=root, text=True).strip()
        self.assertEqual(result, '2026-11-17 2025-11-17')


if __name__ == '__main__':
    unittest.main()
