"""Evidence must isolate the intended failure and withhold unrequested answers."""

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import outbound_liquidity as exercise
import run_scenario


def channel(peer, balance):
    return {
        'peer': peer,
        'active': True,
        'local_balance_sat': balance,
        'local_reserve_sat': 10000,
        'pending_htlc_count': 0,
        'unsettled_balance_sat': 0,
    }


class ReserveEvidence(unittest.TestCase):
    def setUp(self):
        self.snapshot = {'alice': [channel('router', 16528)], 'router': [channel('bob', 986530)]}

    def test_raw_balance_can_exceed_invoice_while_upper_bound_is_insufficient(self):
        finding = exercise.diagnose(self.snapshot)
        self.assertEqual(finding['reserve_only_outbound_upper_bound_sat'], 6528)
        self.assertGreater(finding['sender_local_balance_sat'], exercise.PAYMENT_SAT)

    def test_pending_htlcs_or_inactive_channel_prevent_the_simple_diagnosis(self):
        for field, value in [
            ('pending_htlc_count', 1),
            ('active', False),
            ('unsettled_balance_sat', 1000),
        ]:
            with self.subTest(field=field):
                snapshot = copy.deepcopy(self.snapshot)
                snapshot['alice'][0][field] = value
                with self.assertRaises(ValueError):
                    exercise.diagnose(snapshot)

    def test_sufficient_balance_or_an_intermediate_bottleneck_is_not_this_fixture(self):
        for who, balance in [('alice', 100000), ('router', 12000)]:
            with self.subTest(who=who):
                snapshot = copy.deepcopy(self.snapshot)
                snapshot[who][0]['local_balance_sat'] = balance
                with self.assertRaises(ValueError):
                    exercise.diagnose(snapshot)


class FailureEvidence(unittest.TestCase):
    def setUp(self):
        self.payment = {
            'payment_hash': 'intended',
            'status': 'FAILED',
            'value_msat': '10000000',
            'htlcs': [],
            'failure_reason': 'FAILURE_REASON_INSUFFICIENT_BALANCE',
        }
        self.invoice = {
            'state': 'OPEN',
            'value_msat': '10000000',
            'amt_paid_msat': '0',
            'creation_date': '1000',
            'expiry': '600',
        }

    def validate(self):
        # Checked at the attempt time (1200), inside the invoice window 1000-1600.
        exercise.validate_failure(self.payment, self.invoice, 'intended', at_time=1200)

    def test_terminal_failed_sender_and_fresh_unpaid_receiver_are_required(self):
        self.validate()

    def test_timeout_or_wrong_payment_cannot_be_called_the_expected_failure(self):
        for field, value in [
            ('status', 'IN_FLIGHT'),
            ('payment_hash', 'other'),
            ('failure_reason', 'FAILURE_REASON_TIMEOUT'),
            ('value_msat', '9999000'),
        ]:
            with self.subTest(field=field):
                original = copy.deepcopy(self.payment)
                self.payment[field] = value
                with self.assertRaises(ValueError):
                    self.validate()
                self.payment = original

    def test_settlement_or_expiration_confounds_are_rejected(self):
        for field, value in [
            ('state', 'SETTLED'),
            ('amt_paid_msat', '10000000'),
            ('expiry', '100'),
        ]:
            with self.subTest(field=field):
                original = dict(self.invoice)
                self.invoice[field] = value
                with self.assertRaises(ValueError):
                    self.validate()
                self.invoice = original

    def test_inflight_or_successful_htlc_cannot_be_reported_as_unpaid_failure(self):
        for status in ['IN_FLIGHT', 'SUCCEEDED']:
            with self.subTest(status=status):
                self.payment['htlcs'] = [{'status': status}]
                with self.assertRaises(ValueError):
                    self.validate()


class LearningViews(unittest.TestCase):
    def report(self):
        run = {
            'outcome': 'passed',
            'checks': {
                key: True
                for key in [
                    'local_listeners',
                    'owned_processes_stopped',
                    'clean_exit_codes',
                    'listeners_released',
                    'run_data_removed',
                ]
            },
            'versions': {'bitcoin': 'test-core', 'alice': 'test-lnd'},
            'run_id': 'first',
            'scenario_id': exercise.SCENARIO_ID,
            'scenario': {
                'outcome': 'passed',
                'scenario_id': exercise.SCENARIO_ID,
                'network': 'regtest',
                'lesson': exercise.LESSON,
                'baseline': {'node_identity_commitment': 'first'},
                'diagnosis': exercise.diagnose(
                    {'alice': [channel('router', 16528)], 'router': [channel('bob', 986530)]}
                ),
                'failure': {
                    'source_rpc': 'Lightning.ListPayments',
                    'sender_status': 'FAILED',
                    'failure_reason': 'FAILURE_REASON_INSUFFICIENT_BALANCE',
                    'receiver_state': 'OPEN',
                },
                'repair': {'amount_sat': 100000},
                'verification': {'amount_sat': 10000},
                'limitations': ['Controlled lab only.'],
            },
        }
        second = copy.deepcopy(run)
        second['run_id'] = 'second'
        second['scenario']['baseline']['node_identity_commitment'] = 'second'
        return {
            'schema_version': 1,
            'scenario_id': exercise.SCENARIO_ID,
            'outcome': 'passed',
            'runs': [run, second],
        }

    def test_exercise_view_keeps_technical_evidence_but_withholds_repair_and_explanation(self):
        text = run_scenario.render(self.report(), 'exercise')
        self.assertIn('FAILURE_REASON_INSUFFICIENT_BALANCE', text)
        self.assertNotIn('100,000', text)
        self.assertNotIn('**6,528 sat**', text)
        self.assertNotIn('## Explanation', text)

    def test_hints_and_wrong_answer_feedback_do_not_automatically_reveal_repair(self):
        text = run_scenario.render(self.report(), 'exercise', hint=1, answer='expiry')
        self.assertIn('Hint 1', text)
        self.assertIn('creation time and expiry', text)
        self.assertNotIn('100,000', text)

    def test_guided_view_explains_the_actual_bound_and_verified_repair(self):
        text = run_scenario.render(self.report(), 'guided')
        self.assertIn('6,528', text)
        self.assertIn('100,000', text)
        self.assertIn('In plain language', text)

    def test_incomplete_cleanup_or_reused_wallets_cannot_be_a_completed_lesson(self):
        report = self.report()
        report['runs'][0]['checks'] = {}
        with self.assertRaises(ValueError):
            run_scenario.validate_report(report)
        report = self.report()
        report['runs'][1]['scenario']['baseline']['node_identity_commitment'] = 'first'
        with self.assertRaises(ValueError):
            run_scenario.validate_report(report)

    def test_replay_renders_existing_evidence_without_running_a_scenario(self):
        with tempfile.TemporaryDirectory() as temporary:
            lab = Path(temporary)
            (lab / 'last-outbound-liquidity.json').write_text(json.dumps(self.report()))
            with (
                patch.object(run_scenario, 'LAB', lab),
                patch.object(
                    run_scenario.sys,
                    'argv',
                    ['run_scenario.py', 'outbound-liquidity', '--replay', '--mode', 'exercise'],
                ),
                patch.object(run_scenario, 'verify_scenario') as execute,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                run_scenario.main()
            execute.assert_not_called()
            self.assertIn(
                'Learning mode: exercise', (lab / 'last-outbound-liquidity-exercise.md').read_text()
            )


if __name__ == '__main__':
    unittest.main()
