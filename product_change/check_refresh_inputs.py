"""Regression checks for the refresh source intake and saved readings."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import early_collect
import early_label
import refresh
import refresh_collect


class RefreshInputs(unittest.TestCase):
    def test_same_aws_publication_under_two_slugs_is_counted_once(self):
        with tempfile.TemporaryDirectory() as directory:
            baseline = Path(directory) / 'baseline.csv'
            baseline.write_text('source_url\n')
            announcement = {
                'announcement_date': '2026-11-17',
                'title': 'Amazon API Gateway REST APIs now support JWT authorizers',
                'source_id': 'whats-new-v2#68a01006-9c7a-4938-8dc9-34339a140837-1',
                'source_url': 'https://aws.amazon.com/new/2026/11/amazon-api-gateway-rest-authorizers-jwt/',
                'announcement_text': 'The same JWT authorizer announcement under two AWS URLs.',
            }
            alias = announcement | {
                'source_id': 'whats-new-v2#68a01006-9c7a-4938-8dc9-34339a140837',
                'source_url': 'https://aws.amazon.com/new/2026/11/amazon-api-gateway-rest-jwt-authorizers/',
            }
            unrelated = announcement | {
                'source_id': 'whats-new-v2#distinct-publication',
                'source_url': 'https://aws.amazon.com/new/2026/11/distinct-publication/',
            }
            rows, _ = refresh_collect.reconcile(
                [[announcement, alias, unrelated]], [], baseline, '2026-10-28', '2026-11-30')
            self.assertEqual({row['source_url'] for row in rows},
                             {alias['source_url'], unrelated['source_url']})

    def test_collector_default_uses_frozen_release_cutoff(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            baseline, output = folder / 'baseline.csv', folder / 'output.json'
            baseline.write_text('source_url\n')
            args = ['refresh_collect.py', '--directory', str(folder), '--rss', str(folder / 'rss.xml'),
                    '--baseline', str(baseline), '--output', str(output)]
            with patch.object(early_collect, 'parse', return_value=[]), patch.object(refresh_collect, 'check'):
                with patch.object(sys, 'argv', args), patch.object(refresh_collect, 'reconcile', return_value=([], 0)) as reconcile:
                    refresh_collect.main()
            self.assertEqual(reconcile.call_args.args[-1], refresh.release()['cutoff'])

    def test_saved_model_requests_are_available_for_every_final_decision(self):
        frozen = json.loads((refresh.EVIDENCE / 'decisions.json').read_text())
        batches = list((refresh.EVIDENCE / 'readings').glob('*/inputs.json'))
        self.assertTrue(batches, 'the model inputs, prompts and replies are not versioned')
        replayable = set()
        for inputs in batches:
            batch = inputs.parent
            self.assertTrue((batch / 'prompts.json').is_file(), batch)
            self.assertTrue(any((batch / 'reader_a').glob('chunk*.json')), batch)
            self.assertTrue(any((batch / 'reader_b').glob('chunk*.json')), batch)
            replayable.update(row['url'] for row in json.loads(inputs.read_text()))
        self.assertLessEqual(set(frozen), replayable)

    def test_replay_detects_a_modified_model_reply(self):
        source = min((refresh.EVIDENCE / 'readings').iterdir(),
                     key=lambda batch: (batch / 'inputs.json').stat().st_size)
        with tempfile.TemporaryDirectory() as directory:
            batch = shutil.copytree(source, Path(directory) / 'batch')
            path = batch / 'reader_a' / 'chunk000.json'
            chunk = json.loads(path.read_text())
            reply = json.loads(chunk['attempts'][-1]['reply'])
            reply['ratings'][0]['reason'] = 'A changed explanation.'
            chunk['attempts'][-1]['reply'] = json.dumps(reply)
            path.write_text(json.dumps(chunk))
            with self.assertRaisesRegex(AssertionError, 'ratings do not match reply'):
                early_label.replay_saved_batch(batch)

    def test_saved_source_snapshots_are_available_for_offline_verification(self):
        manifest = refresh.EVIDENCE / 'sources' / 'manifest.json'
        self.assertTrue(manifest.is_file(), 'the raw AWS source snapshots are not versioned')
        for item in json.loads(manifest.read_text())['files']:
            self.assertTrue((manifest.parent / item['file']).is_file(), item)


if __name__ == '__main__':
    unittest.main()
