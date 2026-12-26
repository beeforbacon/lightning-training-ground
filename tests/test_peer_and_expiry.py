"""Reject confounding evidence and preserve the actual result layer."""

import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import peer_and_expiry as exercise
import run_scenario


def channel(peer, *, active=True, balance=900000, channel_id='fixture'):
    return {
        'peer': peer,
        'channel_id': channel_id,
        'active': active,
        'capacity_sat': 1000000,
        'local_balance_sat': balance,
        'remote_balance_sat': 1000000 - balance,
        'local_reserve_sat': 10000,
        'pending_htlc_count': 0,
        'unsettled_balance_sat': 0,
    }


def healthy():
    return {
        'alice': [channel('router')],
        'router': [channel('alice'), channel('bob')],
        'bob': [channel('router')],
    }


def disconnected():
    snapshot = healthy()
    snapshot['alice'][0]['active'] = False
    snapshot['router'][0]['active'] = False
    return snapshot


def invoice():
    return {
        'state': 'OPEN',
        'value_msat': '10000000',
        'amt_paid_msat': '0',
        'creation_date': '1000',
        'expiry': '3',
    }


class ExperimentalControls(unittest.TestCase):
    def test_missing_or_insufficient_first_hop_prevents_a_healthy_control(self):
        exercise.validate_healthy(healthy())
        for case in ('low_balance', 'inactive', 'missing'):
            snapshot = healthy()
            if case == 'low_balance':
                snapshot['alice'][0]['local_balance_sat'] = 15000
            elif case == 'inactive':
                snapshot['alice'][0]['active'] = False
            else:
                snapshot['router'].pop()
            with self.subTest(case=case), self.assertRaises(ValueError):
                exercise.validate_healthy(snapshot)

    def test_reconnection_or_unsettled_htlc_invalidates_the_disconnect(self):
        peer_map = {'alice': [], 'router': ['bob'], 'bob': ['router']}
        exercise.validate_disconnected(disconnected(), peer_map)
        with self.assertRaises(ValueError):
            exercise.validate_disconnected(healthy(), peer_map)
        for case in ('peer_reconnected', 'pending', 'onward_down'):
            snapshot, observed = disconnected(), copy.deepcopy(peer_map)
            if case == 'peer_reconnected':
                observed['alice'] = ['router']
            elif case == 'pending':
                snapshot['router'][0]['pending_htlc_count'] = 1
            else:
                snapshot['router'][1]['active'] = False
            with self.subTest(case=case), self.assertRaises(ValueError):
                exercise.validate_disconnected(snapshot, observed)

    def test_balance_or_channel_replacement_is_not_a_connectivity_only_intervention(self):
        before = healthy()
        exercise.assert_same_balances(before, disconnected())
        for field, value in [
            ('local_balance_sat', 900001),
            ('channel_id', 'replacement'),
            ('capacity_sat', 2000000),
            ('local_reserve_sat', 0),
        ]:
            after = disconnected()
            after['alice'][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                exercise.assert_same_balances(before, after)

    def test_timeout_wrong_hash_and_successful_attempt_are_not_disconnect_failure(self):
        payment = {
            'payment_hash': 'intended',
            'status': 'FAILED',
            'value_msat': '10000000',
            'failure_reason': 'FAILURE_REASON_INSUFFICIENT_BALANCE',
            'htlcs': [],
        }
        exercise.failed_peer_payment(payment, invoice(), 'intended', at_time=1001)
        for field, value in [
            ('payment_hash', 'other'),
            ('status', 'IN_FLIGHT'),
            ('failure_reason', 'FAILURE_REASON_TIMEOUT'),
            ('htlcs', [{'status': 'SUCCEEDED'}]),
        ]:
            other = copy.deepcopy(payment)
            other[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                exercise.failed_peer_payment(other, invoice(), 'intended', at_time=1001)


class ExpiryEvidence(unittest.TestCase):
    def test_unpaid_state_alone_does_not_establish_expiry(self):
        exercise.validate_unpaid(invoice(), fresh=True, at_time=1001)
        exercise.validate_unpaid(invoice(), fresh=False, at_time=1004)
        with self.assertRaises(ValueError):
            exercise.validate_unpaid(invoice(), fresh=False, at_time=1001)
        with self.assertRaises(ValueError):
            exercise.validate_unpaid(invoice(), fresh=True, at_time=1004)

    def test_canceled_can_be_expired_but_not_a_fresh_invoice_control(self):
        observed = invoice()
        observed['state'] = 'CANCELED'
        exercise.validate_unpaid(observed, fresh=False, at_time=1004)
        with self.assertRaises(ValueError):
            exercise.validate_unpaid(observed, fresh=True, at_time=1001)
        observed['state'] = 'SETTLED'
        with self.assertRaises(ValueError):
            exercise.validate_unpaid(observed, fresh=False, at_time=1004)

    def test_unrelated_rpc_error_and_zero_exit_cannot_be_counted_as_expiry(self):
        for stderr, code in [
            ('rpc error: code = Unauthenticated desc = invoice expired.', 1),
            ('rpc error: code = Unknown desc = permission denied secret', 1),
            ('invoice expired.', 1),
            ('rpc error: code = Unknown desc = invoice expired.', 0),
        ]:
            result = subprocess.CompletedProcess([], code, '', stderr)
            with self.subTest(stderr=stderr, code=code), self.assertRaises(ValueError):
                exercise.expiry_rpc_rejection(result)

    def test_pinned_error_adapter_exports_only_a_narrow_sanitized_description(self):
        result = subprocess.CompletedProcess(
            [],
            1,
            'private output',
            '[lncli] rpc error: code = Unknown desc = invoice expired. Valid until private-path credential',
        )
        evidence = exercise.expiry_rpc_rejection(result)
        self.assertEqual(evidence['grpc_code'], 'Unknown')
        self.assertIsNone(evidence['failure_reason'])
        self.assertEqual(evidence['sender_payment_record'], 'absent')
        self.assertNotIn('private', json.dumps(evidence))
        self.assertNotIn('credential', json.dumps(evidence))

    def test_any_persisted_record_for_expired_hash_invalidates_pre_persistence_claim(self):
        for status in ('SUCCEEDED', 'FAILED', 'IN_FLIGHT', 'INITIATED'):
            with (
                patch.object(
                    exercise,
                    'lightning',
                    return_value={'payments': [{'payment_hash': 'intended', 'status': status}]},
                ),
                self.subTest(status=status),
                self.assertRaises(ValueError),
            ):
                exercise.no_payment_record(None, 'intended')


class ScenarioSelection(unittest.TestCase):
    def report(self, scenario_id):
        lesson = run_scenario.SCENARIOS[scenario_id][0]
        failure = {
            'sender_status': 'FAILED',
            'failure_reason': 'FAILURE_REASON_INSUFFICIENT_BALANCE',
            'receiver_state': 'OPEN',
            'invoice_expires_unix': 1003,
            'attempt_started_unix': 1004,
            'source_rpc': 'Router.SendPaymentV2',
            'grpc_code': 'Unknown',
            'sanitized_description': 'invoice expired.',
        }
        run = {
            'outcome': 'passed',
            'scenario_id': scenario_id,
            'run_id': 'first',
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
            'versions': {'bitcoin': 'fixture-core', 'alice': 'fixture-lnd'},
            'scenario': {
                'outcome': 'passed',
                'scenario_id': scenario_id,
                'network': 'regtest',
                'lesson': lesson,
                'failure': failure,
                'preconditions': healthy(),
                'baseline': {'node_identity_commitment': 'first'},
                'limitations': ['Fixture only.'],
            },
        }
        second = copy.deepcopy(run)
        second['run_id'] = 'second'
        second['scenario']['baseline']['node_identity_commitment'] = 'second'
        return {
            'schema_version': 1,
            'scenario_id': scenario_id,
            'outcome': 'passed',
            'runs': [run, second],
        }

    def test_crossed_scenario_or_network_cannot_be_replayed_as_requested(self):
        report = self.report('disconnected-peer')
        with self.assertRaises(ValueError):
            run_scenario.validate_report(report, expected_scenario='expired-invoice')
        for location in ('run', 'scenario'):
            other = copy.deepcopy(report)
            target = other['runs'][0] if location == 'run' else other['runs'][0]['scenario']
            target['scenario_id'] = 'expired-invoice'
            with self.subTest(location=location), self.assertRaises(ValueError):
                run_scenario.validate_report(other)
        report['runs'][0]['scenario']['network'] = 'mainnet'
        with self.assertRaises(ValueError):
            run_scenario.validate_report(report)

    def test_wrong_answer_choice_is_rejected_before_any_run(self):
        with (
            patch.object(
                run_scenario.sys,
                'argv',
                ['run_scenario.py', 'expired-invoice', '--answer', 'reserve'],
            ),
            patch.object(run_scenario, 'verify_scenario') as execute,
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            run_scenario.main()
        execute.assert_not_called()

    def test_both_lessons_replay_without_nodes_and_withhold_repair_sections(self):
        for scenario_id in ('disconnected-peer', 'expired-invoice'):
            with self.subTest(scenario=scenario_id), tempfile.TemporaryDirectory() as temporary:
                lab = Path(temporary)
                (lab / f'last-{scenario_id}.json').write_text(json.dumps(self.report(scenario_id)))
                with (
                    patch.object(run_scenario, 'LAB', lab),
                    patch.object(
                        run_scenario.sys,
                        'argv',
                        ['run_scenario.py', scenario_id, '--replay', '--mode', 'exercise'],
                    ),
                    patch.object(run_scenario, 'verify_scenario') as execute,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    run_scenario.main()
                execute.assert_not_called()
                text = (lab / f'last-{scenario_id}-exercise.md').read_text()
                self.assertNotIn('## Explanation and verified repair', text)
                guided = run_scenario.render(self.report(scenario_id), 'guided')
                self.assertIn('## Explanation and verified repair', guided)


if __name__ == '__main__':
    unittest.main()
