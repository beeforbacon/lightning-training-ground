"""Command visibility must follow actual invocations without exposing connection profiles."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_baseline import lightning
from command_trace import CommandJournal, previews, public_log, validate_log
from foundations import build_recording


class CommandEvidence(unittest.TestCase):
    def session(self, journal):
        return SimpleNamespace(
            lncli_observer=journal,
            nodes={
                'alice': SimpleNamespace(
                    command=[
                        'lncli',
                        '--network=regtest',
                        '--rpcserver=127.0.0.1:19999',
                        '--macaroonpath=/private/lab/admin.macaroon',
                    ]
                )
            },
        )

    def test_trace_matches_invocation_and_projects_returned_fields_without_credentials(self):
        published = []
        journal = CommandJournal(published.append)
        journal.begin('inspect', '110')
        response = {
            'peers': [
                {
                    'pub_key': '03' + 'ab' * 32,
                    'bytes_sent': '42',
                    'unrelated_private_field': 'not-for-the-lesson',
                }
            ]
        }
        session = self.session(journal)
        with patch('check_baseline.run_json', return_value=response) as run:
            self.assertEqual(lightning(session, 'alice', 'listpeers'), response)
        self.assertEqual(run.call_args.args[0], session.nodes['alice'].command + ['listpeers'])
        journal.finish('110')
        entry = published[-1]['entries'][0]
        self.assertEqual(entry['command'], 'lncli --network=regtest listpeers')
        self.assertEqual(entry['output'], {'peers': [{'pub_key': response['peers'][0]['pub_key']}]})
        self.assertEqual(entry['output_scope'], 'selected_json_fields')
        self.assertNotIn('macaroonpath', json.dumps(published))
        self.assertNotIn('not-for-the-lesson', json.dumps(published))

    def test_failed_call_is_not_success_and_private_exception_text_is_not_included(self):
        published = []
        journal = CommandJournal(published.append)
        journal.begin('disconnect', '110', 'alice-router')
        with (
            patch('check_baseline.run_json', side_effect=RuntimeError('private-token=secret')),
            self.assertRaises(RuntimeError),
        ):
            lightning(self.session(journal), 'alice', 'disconnect', 'peer-key')
        journal.finish(None, failed=True)
        entry = published[-1]['entries'][0]
        self.assertEqual(entry['outcome'], 'failed_or_unknown')
        self.assertIsNone(entry['output'])
        self.assertNotIn('secret', json.dumps(published))
        self.assertEqual(published[-1]['state'], 'failed')

    def test_bounded_trace_declares_omissions_and_recording_validation_rejects_it(self):
        published = []
        journal = CommandJournal(published.append, limit=1)
        journal.begin('inspect', '110')
        journal('alice', ['listpeers'], {'peers': []}, True)
        journal('router', ['listpeers'], {'peers': []}, True)
        journal.finish('110')
        self.assertEqual(published[-1]['omitted_count'], 1)
        with self.assertRaises(ValueError):
            validate_log(published[-1], 'inspect', '110', '110')

    def test_recorded_commands_and_output_replace_ephemeral_node_targets(self):
        key = '02' + 'cd' * 32
        targets = {'bob': {'pubkey': key, 'peer_address': '127.0.0.1:12345'}}
        log = {
            'entries': [
                {
                    'command': 'lncli --network=regtest connect ' + key + '@127.0.0.1:12345',
                    'output': {'status': 'connection to ' + key + '@127.0.0.1:12345 initiated'},
                }
            ]
        }
        result = public_log(log, targets)
        self.assertNotIn(key, json.dumps(result))
        self.assertNotIn('127.0.0.1:12345', json.dumps(result))
        self.assertIn('$BOB_PUBKEY', json.dumps(result))
        self.assertEqual(
            result['entries'][0]['command'],
            'lncli --network=regtest connect $BOB_PUBKEY@127.0.0.1:$BOB_PEER_PORT',
        )
        self.assertEqual(
            result['entries'][0]['output']['status'],
            'connection to $BOB_PUBKEY@127.0.0.1:$BOB_PEER_PORT initiated',
        )

    def test_port_that_prefixes_another_port_is_not_partially_replaced(self):
        targets = {
            'alice': {'pubkey': '02' + 'aa' * 32, 'peer_address': '127.0.0.1:4000'},
            'bob': {'pubkey': '02' + 'bb' * 32, 'peer_address': '127.0.0.1:40001'},
        }
        self.assertEqual(
            public_log('127.0.0.1:40001 127.0.0.1:4000', targets),
            '127.0.0.1:$BOB_PEER_PORT 127.0.0.1:$ALICE_PEER_PORT',
        )

    def test_templates_have_the_same_form_as_sanitized_real_commands(self):
        real = {
            alias: {'pubkey': '02' + str(index) * 64, 'peer_address': f'127.0.0.1:{12000 + index}'}
            for index, alias in enumerate(('alice', 'router', 'bob'))
        }
        self.assertEqual(public_log(previews(real), real), previews())
        for pair in previews().values():
            for preview in pair.values():
                # Placeholders stay unquoted so they expand after `export BOB_PUBKEY=...`.
                self.assertNotIn("'", preview['command'])
                self.assertNotIn('<', preview['command'])

    def test_every_recorded_branch_has_observed_mutation_and_state_appropriate_checks(self):
        recording = build_recording(ROOT)
        self.assertEqual(len(recording['transitions']), 24)
        for edge, log in recording['transitions'].items():
            before, after = edge.split('>')
            mutation = [entry for entry in log['entries'] if entry['step'] == 'change']
            self.assertEqual(len(mutation), 1)
            method = 'connect' if after.count('1') > before.count('1') else 'disconnect'
            self.assertIn(' ' + method + ' ', mutation[0]['command'])
            pair = ('alice-router', 'router-bob', 'alice-bob')[
                [a != b for a, b in zip(before, after, strict=True)].index(True)
            ]
            preview = recording['command_previews'][pair][method]
            self.assertEqual(
                (mutation[0]['node'], mutation[0]['command']), (preview['node'], preview['command'])
            )
            self.assertEqual(log['result_snapshot']['key'], after)
            self.assertTrue(log['passes'][-1]['converged'])
            self.assertTrue(any('listpeers' in entry['command'] for entry in log['entries']))
            self.assertTrue(any('listchannels' in entry['command'] for entry in log['entries']))
        reset = recording['reset_examples']['110']
        self.assertFalse(any(entry['step'] == 'change' for entry in reset['entries']))
        self.assertEqual(set(recording['inspect_examples']), set(recording['snapshots']))


if __name__ == '__main__':
    unittest.main()
