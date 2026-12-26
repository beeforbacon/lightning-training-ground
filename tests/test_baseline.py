"""Reject false success claims when sender, receiver, or route disagree."""

import copy
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_baseline as baseline
import lab_runtime


class PaymentEvidence(unittest.TestCase):
    def setUp(self):
        self.payment = {
            'status': 'SUCCEEDED',
            'payment_hash': 'expected-hash',
            'value_msat': '10000000',
            'fee_msat': '1010',
            'htlcs': [
                {
                    'status': 'SUCCEEDED',
                    'route': {'hops': [{'pub_key': 'router'}, {'pub_key': 'bob'}]},
                }
            ],
        }
        self.invoice = {'state': 'SETTLED', 'value_msat': '10000000', 'amt_paid_msat': '10000000'}

    def validate(self):
        return baseline.validate_payment(
            self.payment, self.invoice, 'expected-hash', ['router', 'bob']
        )

    def test_two_sided_settlement_and_routed_hops_are_accepted(self):
        self.assertEqual(len(self.validate()['hops']), 2)

    def test_sender_status_hash_amount_and_fee_must_match(self):
        original = copy.deepcopy(self.payment)
        for field, wrong in [
            ('status', 'IN_FLIGHT'),
            ('payment_hash', 'other'),
            ('value_msat', '9999000'),
            ('fee_msat', '100001'),
        ]:
            with self.subTest(field=field):
                self.payment = copy.deepcopy(original)
                self.payment[field] = wrong
                with self.assertRaises(ValueError):
                    self.validate()

    def test_sender_success_cannot_substitute_for_receiver_settlement(self):
        for field, wrong in [
            ('state', 'ACCEPTED'),
            ('value_msat', '9999000'),
            ('amt_paid_msat', '9999000'),
        ]:
            with self.subTest(field=field):
                invoice = dict(self.invoice, **{field: wrong})
                with self.assertRaises(ValueError):
                    baseline.validate_payment(
                        self.payment, invoice, 'expected-hash', ['router', 'bob']
                    )

    def test_direct_route_or_wrong_intermediary_is_rejected(self):
        for hops in [[{'pub_key': 'bob'}], [{'pub_key': 'other'}, {'pub_key': 'bob'}]]:
            with self.subTest(hops=hops):
                self.payment['htlcs'][0]['route']['hops'] = hops
                with self.assertRaises(ValueError):
                    self.validate()

    def test_split_or_unsettled_attempt_is_not_a_complete_baseline(self):
        successful = copy.deepcopy(self.payment['htlcs'][0])
        for attempts in [[dict(successful, status='IN_FLIGHT')], [successful, successful]]:
            with self.subTest(attempts=attempts):
                self.payment['htlcs'] = attempts
                with self.assertRaises(ValueError):
                    self.validate()

    def test_settled_invoice_waits_through_accepted_but_not_open(self):
        class FakeNode:
            process = type('Proc', (), {'poll': staticmethod(lambda: None)})()

        session = type('Session', (), {'nodes': {'bob': FakeNode()}})()
        with patch.object(
            baseline,
            'lightning',
            side_effect=[{'state': 'ACCEPTED'}, {'state': 'SETTLED'}],
        ) as rpc:
            result = baseline.settled_invoice(session, 'bob', 'expected-hash')
            self.assertEqual(result['state'], 'SETTLED')
            self.assertEqual(rpc.call_count, 2)
        with patch.object(baseline, 'lightning', return_value={'state': 'OPEN'}) as rpc:
            result = baseline.settled_invoice(session, 'bob', 'expected-hash')
            self.assertEqual(result['state'], 'OPEN')
            rpc.assert_called_once()


class MutationDeadline(unittest.TestCase):
    def test_timed_out_payment_is_never_retried_or_exposed_in_error(self):
        command = ['lncli', 'payinvoice', 'private-test-invoice']
        with patch.object(
            lab_runtime.subprocess, 'run', side_effect=subprocess.TimeoutExpired(command, 1)
        ) as execute:
            with self.assertRaises(RuntimeError) as caught:
                lab_runtime.run_json(command, timeout=1)
            self.assertNotIn('private-test-invoice', str(caught.exception))
            execute.assert_called_once()


if __name__ == '__main__':
    unittest.main()
