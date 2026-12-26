"""Offline contracts for the diagnostic handoff; these are not accuracy tests."""

import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_fixtures as bundle
from observer_evidence import validate_input


class FixtureContracts(unittest.TestCase):
    def read(self, number):
        return json.loads((bundle.FIXTURES / 'observer' / f'case-{number:03d}.json').read_text())

    def test_bundle_is_offline_and_labels_never_enter_observer_inputs(self):
        with (
            patch.object(
                bundle, 'load_sources', side_effect=AssertionError('No source or RPC access')
            ),
            patch.object(sys, 'argv', ['build_fixtures.py', '--check']),
        ):
            bundle.main()
        self.assertEqual(bundle.check_bundle(), 14)
        catalog = json.loads((bundle.FIXTURES / 'catalog.json').read_text())
        self.assertEqual(sum(item['origin'] == 'recorded_regtest' for item in catalog['cases']), 5)
        for number in range(1, 15):
            validate_input(self.read(number))  # Exact schema excludes truth/lesson labels.

    def test_low_high_and_missing_budget_have_distinct_meanings(self):
        low, high, unknown = [self.read(number)['evidence'] for number in [5, 6, 7]]
        quoted_fee = low['candidate_route']['value']['fee_msat']
        self.assertGreater(quoted_fee, low['request']['value']['fee_limit_msat'])
        self.assertLessEqual(quoted_fee, high['request']['value']['fee_limit_msat'])
        self.assertEqual(low['candidate_route'], high['candidate_route'])
        self.assertEqual(unknown['request']['state'], 'not_collected')
        self.assertIsNone(unknown['request']['value'])

    def test_combined_and_remote_cases_do_not_claim_unique_causes_or_percentages(self):
        expected = json.loads((bundle.FIXTURES / 'expected.json').read_text())
        self.assertEqual(len(expected['case-008']['conditions']), 2)
        self.assertIn('unique_remote_cause', expected['case-009']['unknowns'])
        for case in expected.values():
            self.assertIsNone(case['probability'])
        remote = self.read(9)['evidence']['payment']['value']['attempts'][0]
        self.assertEqual(remote['failure_code'], 'TEMPORARY_CHANNEL_FAILURE')

    def test_stale_and_partial_evidence_cannot_become_current_zero_balances(self):
        stale = self.read(10)
        received = datetime.fromisoformat(stale['captured_at_utc'])
        observed = datetime.fromisoformat(stale['evidence']['channels']['at_utc'])
        self.assertGreaterEqual((received - observed).total_seconds(), 86400)
        partial = self.read(11)['evidence']
        self.assertEqual(partial['node']['state'], 'present')
        self.assertEqual(partial['channels']['state'], 'permission_denied')
        self.assertIsNone(partial['channels']['value'])

    def test_changed_fixture_and_numeric_probability_are_rejected(self):
        import shutil

        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'fixtures'
            shutil.copytree(bundle.FIXTURES, destination)
            changed = self.read(2)
            changed['evidence']['channels']['value'][0]['local_balance_sat'] += 1
            target = destination / 'observer/case-002.json'
            target.write_bytes(bundle.encoded(changed))
            with self.assertRaisesRegex(ValueError, 'content changed'):
                bundle.check_bundle(destination)
            target.write_bytes(bundle.encoded(self.read(2)))
            labels = json.loads((destination / 'expected.json').read_text())
            labels['case-002']['probability'] = 0.99
            (destination / 'expected.json').write_bytes(bundle.encoded(labels))
            with self.assertRaisesRegex(ValueError, 'probabilities'):
                bundle.check_bundle(destination)

    def test_rebuilding_from_recorded_sources_keeps_truth_out_of_inputs(self):
        sources = {
            key: self.read(number)
            for key, number in [
                ('healthy', 1),
                ('outbound-liquidity', 2),
                ('disconnected-peer', 3),
                ('expired-invoice', 4),
                ('restricted', 11),
            ]
        }
        original = copy.deepcopy(sources)
        inputs, _, labels = bundle.make_bundle(sources)
        self.assertEqual(sources, original)
        self.assertEqual(set(inputs), set(labels))
        for data in inputs.values():
            validate_input(data)


if __name__ == '__main__':
    unittest.main()
