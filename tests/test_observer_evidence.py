"""Evidence boundaries: sender-only reads, redaction, unknowns, and time scope."""

import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import observer_evidence as observer


class SenderCapture(unittest.TestCase):
    def setUp(self):
        self.node = SimpleNamespace(
            command=[
                'lncli',
                '--network=regtest',
                '--macaroonpath=/owned/alice/data/chain/bitcoin/regtest/admin.macaroon',
            ]
        )
        self.session = SimpleNamespace(nodes={'alice': self.node})
        self.info = {
            'chains': [{'chain': 'bitcoin', 'network': 'regtest'}],
            'identity_pubkey': 'private-alice-key',
            'version': '0.21.4-beta commit=private',
            'synced_to_chain': True,
            'uris': ['private-address'],
        }
        self.payment = {
            'payment_hash': 'private-hash',
            'payment_preimage': 'private-preimage',
            'status': 'FAILED',
            'value_msat': '10000000',
            'fee_msat': '0',
            'failure_reason': 'FAILURE_REASON_INSUFFICIENT_BALANCE',
            'creation_time_ns': '1792457966000000000',
            'htlcs': [],
            'payment_request': 'private-invoice',
        }
        self.channel = {
            'remote_pubkey': 'private-router-key',
            'active': True,
            'chan_id': 'private-chan',
            'capacity': '1000000',
            'local_balance': '16528',
            'local_constraints': {'chan_reserve_sat': '10000'},
            'unsettled_balance': '0',
            'pending_htlcs': [],
        }

    def rpc(self, command, **kwargs):
        method = command[3]
        responses = {
            'getinfo': self.info,
            'listpeers': {'peers': [{'pub_key': 'private-router-key'}]},
            'listchannels': {'channels': [self.channel]},
            'listpayments': {'payments': [self.payment]},
            'decodepayreq': {
                'num_msat': '10000000',
                'timestamp': '1792457966',
                'expiry': '600',
                'destination': 'private-bob-key',
                'payment_hash': 'private-hash',
            },
        }
        return subprocess.CompletedProcess(command, 0, json.dumps(responses[method]), '')

    def capture(self):
        return observer.capture_sender(self.session, payment_hash='private-hash')

    def test_capture_reads_only_alice_with_readonly_credential_and_exports_no_raw_identifiers(self):
        with patch.object(observer, 'run_command', side_effect=self.rpc) as execute:
            value = self.capture()
        observer.validate_input(value)
        serialized = json.dumps(value)
        self.assertNotIn('private-', serialized)
        self.assertEqual(value['evidence']['channels']['value'][0]['local_balance_sat'], 16528)
        self.assertEqual(value['evidence']['request']['state'], 'not_collected')
        for call in execute.call_args_list:
            self.assertIn('readonly.macaroon', call.args[0][2])
            self.assertEqual(call.kwargs['timeout'], 5)
        self.assertEqual(len(execute.call_args_list), 5)

    def test_readonly_swap_refuses_commands_without_exactly_one_macaroon_path(self):
        for command in (
            ['lncli', '--rpcserver=127.0.0.1:1'],
            ['lncli', '--macaroonpath=/a/admin.macaroon', '--macaroonpath=/b/admin.macaroon'],
        ):
            with self.subTest(command=command), self.assertRaises(ValueError):
                observer.readonly_command(SimpleNamespace(command=command))
        swapped = observer.readonly_command(
            SimpleNamespace(command=['lncli', '--macaroonpath=/n/admin.macaroon'])
        )
        self.assertEqual(swapped, ['lncli', '--macaroonpath=/n/readonly.macaroon'])

    def test_network_rejected_before_other_rpc_reads(self):
        self.info['chains'][0]['network'] = 'mainnet'
        with (
            patch.object(observer, 'run_command', side_effect=self.rpc) as execute,
            self.assertRaisesRegex(ValueError, 'regtest identity'),
        ):
            self.capture()
        execute.assert_called_once()

    def test_successful_attempt_with_null_failure_is_preserved(self):
        self.payment.update(
            status='SUCCEEDED',
            failure_reason='FAILURE_REASON_NONE',
            htlcs=[
                {
                    'status': 'SUCCEEDED',
                    'failure': None,
                    'route': {
                        'hops': [{'pub_key': 'private-router-key'}, {'pub_key': 'private-bob-key'}]
                    },
                }
            ],
        )
        with patch.object(observer, 'run_command', side_effect=self.rpc):
            value = self.capture()
        attempt = value['evidence']['payment']['value']['attempts'][0]
        self.assertIsNone(attempt['failure_code'])
        self.assertIsNone(attempt['failure_source_index'])
        self.assertEqual(attempt['hops'], ['node_1', 'node_2'])

    def test_permission_and_deadline_failures_stay_unknown_without_stderr(self):
        def partial(command, **kwargs):
            if command[3] == 'getinfo':
                return self.rpc(command)
            if command[3] == 'listchannels':
                raise RuntimeError('private-timeout-details')
            return subprocess.CompletedProcess(
                command,
                1,
                '',
                'rpc error: code = PermissionDenied desc = private-credential-details',
            )

        with patch.object(observer, 'run_command', side_effect=partial):
            value = self.capture()
        self.assertEqual(value['evidence']['payment']['state'], 'permission_denied')
        self.assertEqual(value['evidence']['channels']['state'], 'unavailable')
        self.assertIsNone(value['evidence']['channels']['value'])
        self.assertNotIn('private-', json.dumps(value))

    def test_duplicate_selection_is_not_silently_chosen(self):
        original = self.rpc

        def duplicate(command, **kwargs):
            if command[3] == 'listpayments':
                return subprocess.CompletedProcess(
                    command, 0, json.dumps({'payments': [self.payment] * 2}), ''
                )
            return original(command)

        with (
            patch.object(observer, 'run_command', side_effect=duplicate),
            self.assertRaises(ValueError),
        ):
            self.capture()

    def test_pinned_unknown_permission_description_is_not_transport_unavailability(self):
        def partial(command, **kwargs):
            if command[3] == 'getinfo':
                return self.rpc(command)
            return subprocess.CompletedProcess(
                command, 1, '', 'rpc error: code = Unknown desc = permission denied'
            )

        with patch.object(observer, 'run_command', side_effect=partial):
            value = self.capture()
        self.assertEqual(value['evidence']['channels']['state'], 'permission_denied')

    def test_mismatched_invoice_cannot_be_attached_to_selected_payment(self):
        original = self.rpc

        def mismatch(command, **kwargs):
            result = original(command)
            if command[3] == 'decodepayreq':
                decoded = json.loads(result.stdout)
                decoded['payment_hash'] = 'other-hash'
                result.stdout = json.dumps(decoded)
            return result

        with (
            patch.object(observer, 'run_command', side_effect=mismatch),
            self.assertRaises(ValueError),
        ):
            self.capture()

    def test_no_match_reports_only_absence_within_bounded_history(self):
        self.payment['payment_hash'] = 'other-hash'
        with patch.object(observer, 'run_command', side_effect=self.rpc) as execute:
            value = self.capture()
        self.assertEqual(value['evidence']['payment']['state'], 'absent_in_window')
        self.assertIsNone(value['evidence']['payment']['value'])
        self.assertTrue(any('--max_payments=20' in call.args[0] for call in execute.call_args_list))

    def test_nested_secrets_labels_bad_units_and_naive_times_are_rejected(self):
        with patch.object(observer, 'run_command', side_effect=self.rpc):
            value = self.capture()
        mutations = [
            lambda data: data.update(ground_truth='reserve'),
            lambda data: data['evidence']['payment']['value'].update(payment_preimage='secret'),
            lambda data: data['evidence']['channels']['value'][0].update(local_balance_sat=-1),
            lambda data: data['evidence']['channels']['value'][0].update(active=1),
            lambda data: data.update(captured_at_utc='2026-10-20T00:00:00'),
            lambda data: data['evidence']['request'].update(value={'fee_limit_msat': 0}),
        ]
        for mutate in mutations:
            invalid = copy.deepcopy(value)
            mutate(invalid)
            with self.assertRaises(ValueError):
                observer.validate_input(invalid)


if __name__ == '__main__':
    unittest.main()
