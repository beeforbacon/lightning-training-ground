"""Safety and evidence boundaries for the exploratory foundations activity."""

import copy
import http.client
import json
import sys
import tempfile
import threading
import time
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from command_trace import CommandJournal
from foundations import (
    INITIAL,
    PAIRS,
    FoundationController,
    build_recording,
    checked_observe,
    validate_snapshot,
)
from live_activity import Conflict
from serve_dashboard import make_server


def synthetic_observation(key):
    """A valid teaching observation for controller tests; never used as evidence."""
    links, peers = [], {'alice': [], 'router': [], 'bob': []}
    for index, (pair, (left, right)) in enumerate(PAIRS.items()):
        connected, funded = key[index] == '1', index < 2
        links.append(
            {
                'id': pair,
                'left': left,
                'right': right,
                'connected': connected,
                'channel_count': int(funded),
                'active': connected and funded,
                'capacity_sat': 1_000_000 if funded else 0,
            }
        )
        if connected:
            peers[left].append(right)
            peers[right].append(left)
    info = {
        alias: {
            'num_peers': len(peers[alias]),
            'num_active_channels': sum(
                link['active'] for link in links if alias in (link['left'], link['right'])
            ),
            'num_inactive_channels': sum(
                bool(link['channel_count']) and not link['active']
                for link in links
                if alias in (link['left'], link['right'])
            ),
        }
        for alias in peers
    }
    return {
        'schema_version': 1,
        'network': 'regtest',
        'observed_at_utc': '2026-10-22T00:00:00+00:00',
        'key': key,
        'peers': {alias: sorted(items) for alias, items in peers.items()},
        'links': links,
        'node_info': info,
        'source': 'synthetic test observation',
        'unchanged_channels_and_balances': True,
    }


def fake_session():
    running = SimpleNamespace(poll=lambda: None)
    return SimpleNamespace(
        bitcoin_command=[],
        core=running,
        nodes={
            alias: SimpleNamespace(
                pubkey='02' + str(index) * 64, peer_port=12000 + index, process=running
            )
            for index, alias in enumerate(('alice', 'router', 'bob'))
        },
    )


class FoundationsEvidence(unittest.TestCase):
    def test_recordings_cover_all_states_and_reject_channel_creation_or_balance_changes(self):
        data = build_recording(ROOT)
        self.assertEqual(len(data['snapshots']), 8)
        for key, state in data['snapshots'].items():
            validate_snapshot(state, key, require_node_info=True)
            broken = copy.deepcopy(state)
            broken['node_info']['alice']['num_peers'] += 1
            with self.assertRaises(ValueError):
                validate_snapshot(broken, key)
            broken = copy.deepcopy(state)
            broken['links'][2]['channel_count'] = 1
            with self.assertRaises(ValueError):
                validate_snapshot(broken, key)
            broken = copy.deepcopy(state)
            broken['unchanged_channels_and_balances'] = False
            with self.assertRaises(ValueError):
                validate_snapshot(broken, key)
        payload = json.dumps(data)
        for field in (
            'identity_pubkey',
            'channel_id',
            'payment_hash',
            'payment_request',
            'macaroon',
            'preimage',
        ):
            self.assertNotIn('"' + field + '"', payload)


class FoundationLifecycle(unittest.TestCase):
    def body(self, controller, action, **extra):
        state = controller.snapshot()
        return {
            'action': action,
            'operation_id': state['operation_id'],
            'revision': state['revision'],
            'request_id': 'request-' + str(time.monotonic_ns()),
            **extra,
        }

    def wait(self, controller, phase):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if controller.snapshot()['phase'] == phase:
                return
            time.sleep(0.005)
        self.fail(str(controller.snapshot()))

    def test_idle_session_and_stop_during_start_unwind_and_verify_cleanup(self):
        observation = synthetic_observation('110')
        for early_stop in (False, True):
            with self.subTest(early_stop=early_stop):
                gate = threading.Event()

                def runner(gate=gate, **kwargs):
                    gate.wait(1)
                    kwargs['exercise'](fake_session())
                    return {
                        'outcome': 'passed',
                        'checks': {
                            'owned_processes_stopped': True,
                            'listeners_released': True,
                            'run_data_removed': True,
                        },
                    }

                controller = FoundationController(runner=runner, pause_timeout=0.03)
                with (
                    patch('foundations.build_and_pay', return_value={'channels_after': {}}),
                    patch('foundations.observe', return_value=observation),
                    patch('live_activity.lightning', return_value={'version': 'test'}),
                    patch('live_activity.run_json', return_value={'subversion': 'test'}),
                ):
                    try:
                        start = self.body(controller, 'start')
                        first = controller.action(start)
                        self.assertEqual(
                            controller.action(start)['operation_id'], first['operation_id']
                        )
                        if early_stop:
                            controller.action(self.body(controller, 'stop'))
                        gate.set()
                        self.wait(controller, 'complete')
                        self.assertTrue(controller.snapshot()['cleanup']['run_data_removed'])
                    finally:
                        gate.set()
                        controller.close()

    def test_stale_receipt_never_claims_cleanup_after_start_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.lab').mkdir()
            (root / '.lab/last-network-foundations-run.json').write_text(
                json.dumps(
                    {
                        'checked_at_utc': (datetime.now(UTC) - timedelta(days=1)).isoformat(),
                        'checks': {'owned_processes_stopped': True, 'run_data_removed': True},
                    }
                )
            )
            controller = FoundationController(
                runner=Mock(side_effect=RuntimeError('failed startup'))
            )
            try:
                with patch('live_activity.ROOT', root):
                    controller.action(self.body(controller, 'start'))
                    self.wait(controller, 'failed')
                self.assertIsNone(controller.snapshot()['cleanup'])
                self.assertFalse(controller.snapshot()['restart_allowed'])
                with self.assertRaises(Conflict):
                    controller.action(self.body(controller, 'start'))
            finally:
                controller.close()

    def test_failed_session_with_fresh_verified_cleanup_can_start_again(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.lab').mkdir()

            def runner(**kwargs):
                (root / '.lab/last-network-foundations-run.json').write_text(
                    json.dumps(
                        {
                            'checked_at_utc': datetime.now(UTC).isoformat(),
                            'checks': {
                                'owned_processes_stopped': True,
                                'listeners_released': True,
                                'run_data_removed': False,
                            },
                        }
                    )
                )
                raise RuntimeError('failed startup')

            controller = FoundationController(runner=runner)
            try:
                with patch('live_activity.ROOT', root):
                    controller.action(self.body(controller, 'start'))
                    self.wait(controller, 'failed')
                    state = controller.snapshot()
                    self.assertTrue(state['restart_allowed'])
                    self.assertFalse(state['cleanup']['run_data_removed'])
                    controller.worker.join(1)
                    controller.action(self.body(controller, 'start'))
                    self.wait(controller, 'failed')
            finally:
                controller.close()

    def test_unverified_change_returns_to_ready_with_failed_trace_and_current_state(self):
        observation = synthetic_observation(INITIAL)

        def runner(**kwargs):
            kwargs['exercise'](fake_session())
            return {
                'outcome': 'passed',
                'checks': {
                    'owned_processes_stopped': True,
                    'listeners_released': True,
                    'run_data_removed': True,
                },
            }

        controller = FoundationController(runner=runner, pause_timeout=5)
        with (
            patch('foundations.build_and_pay', return_value={'channels_after': {}}),
            patch('foundations.observe', return_value=observation),
            patch(
                'foundations.set_connection',
                side_effect=RuntimeError('RPC not ready or request rejected'),
            ),
            patch('live_activity.lightning', return_value={'version': 'test'}),
            patch('live_activity.run_json', return_value={'subversion': 'test'}),
        ):
            try:
                controller.action(self.body(controller, 'start'))
                self.wait(controller, 'ready')
                controller.action(self.body(controller, 'connect', pair='alice-bob'))
                deadline = time.monotonic() + 3
                while controller.snapshot()['last_action'] is None and time.monotonic() < deadline:
                    time.sleep(0.005)
                state = controller.snapshot()
                self.assertEqual(state['phase'], 'ready')
                self.assertEqual(
                    state['last_action'],
                    {'action': 'connect', 'pair': 'alice-bob', 'verified': False},
                )
                self.assertEqual(state['command_log']['state'], 'failed')
                self.assertEqual(state['command_log']['to_key'], INITIAL)
                self.assertIn('did not confirm', state['message'])
                controller.action(self.body(controller, 'stop'))
                self.wait(controller, 'complete')
            finally:
                controller.close()


class LiveControlFixes(unittest.TestCase):
    body = FoundationLifecycle.body
    wait = FoundationLifecycle.wait

    def test_stop_is_accepted_while_command_traces_change_the_revision(self):
        gate = threading.Event()

        def runner(**_):
            gate.wait(2)
            raise RuntimeError('stopped')

        controller = FoundationController(runner=runner)
        try:
            controller.action(self.body(controller, 'start'))
            stale = self.body(controller, 'stop')
            controller.publish_commands({'id': 'trace'})  # a live trace bumps the revision
            controller.action(stale)
            self.assertTrue(controller.stop_requested)
            with self.assertRaises(Conflict):
                controller.action({**stale, 'action': 'inspect', 'request_id': 'other-request'})
        finally:
            gate.set()
            controller.close()

    def test_version_rpcs_do_not_hold_the_state_lock(self):
        held = []

        def slow_version(*_args, **_kwargs):
            reader = threading.Thread(target=controller.snapshot)
            reader.start()
            reader.join(0.5)
            held.append(reader.is_alive())  # still blocked means the lock was held
            return {'version': 'test'}

        def runner(**kwargs):
            kwargs['exercise'](fake_session())
            return {'outcome': 'passed', 'checks': {'owned_processes_stopped': True}}

        controller = FoundationController(runner=runner, pause_timeout=0.03)
        with (
            patch('foundations.build_and_pay', return_value={'channels_after': {}}),
            patch('foundations.observe', return_value=synthetic_observation('110')),
            patch('live_activity.lightning', side_effect=slow_version),
            patch('live_activity.run_json', return_value={'subversion': 'test'}),
        ):
            try:
                controller.action(self.body(controller, 'start'))
                self.wait(controller, 'complete')
            finally:
                controller.close()
        self.assertEqual(held, [False])

    def test_lab_not_started_leaves_the_activity_restartable(self):
        from lab_runtime import LabNotStarted

        controller = FoundationController(runner=Mock(side_effect=LabNotStarted('busy')))
        try:
            controller.action(self.body(controller, 'start'))
            self.wait(controller, 'failed')
            state = controller.snapshot()
            self.assertTrue(state['restart_allowed'])
            self.assertIn('Nothing was started', state['message'])
            self.assertFalse(controller.lab_in_use())
            controller.worker.join(1)
            controller.action(self.body(controller, 'start'))
        finally:
            controller.close()

    def test_a_finished_trace_is_never_rewritten_as_failed(self):
        published = []
        journal = CommandJournal(published.append)
        journal.begin('connect', '110', 'alice-router')
        journal.finish('111')
        journal.finish(None, failed=True)
        self.assertEqual((published[-1]['state'], published[-1]['to_key']), ('complete', '111'))


class CheckPasses(unittest.TestCase):
    def test_passes_are_numbered_and_unconverged_reasons_are_fixed_text(self):
        published = []
        journal = CommandJournal(published.append)
        journal.begin('inspect', '110')
        session = SimpleNamespace(lncli_observer=journal)
        attempts = iter(
            [
                RuntimeError('Peer observations have not converged'),
                RuntimeError('private detail /home/user/.lnd'),
                synthetic_observation('110'),
            ]
        )

        def fake_observe(*_):
            journal('alice', ['listpeers'], {'peers': []}, True)
            value = next(attempts)
            if isinstance(value, Exception):
                raise value
            return value

        with patch('foundations.observe', side_effect=fake_observe):
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    checked_observe(session, {})
            checked_observe(session, {})
        journal.finish('110')
        log = published[-1]
        self.assertEqual(
            [(p['number'], p['converged'], p['note']) for p in log['passes']],
            [
                (1, False, 'Peer observations have not converged'),
                (2, False, 'Not yet converged'),
                (3, True, None),
            ],
        )
        self.assertEqual([entry['pass'] for entry in log['entries']], [1, 2, 3])
        self.assertNotIn('/home/user', json.dumps(log))


class FoundationHTTP(unittest.TestCase):
    def setUp(self):
        self.server = make_server(0)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.controller.close()
        self.server.foundations.close()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, payload=None, authorized=True):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
        headers = {'Origin': self.server.origin, 'Content-Type': 'application/json'}
        if authorized:
            headers['X-Lightning-Training-Ground-Token'] = self.server.token
        connection.request(
            method, path, json.dumps(payload) if payload is not None else None, headers
        )
        result = connection.getresponse()
        status, raw = result.status, result.read()
        connection.close()
        return status, json.loads(raw)

    def test_named_controls_only_and_refresh_does_not_start_nodes(self):
        for _ in range(2):
            status, state = self.request('GET', '/api/foundations/state')
            self.assertEqual(status, 200)
            self.assertEqual(state['phase'], 'idle')
        body = {
            'action': 'connect',
            'operation_id': None,
            'revision': 0,
            'request_id': 'no-arbitrary-targets',
            'pair': 'alice-mainnet',
        }
        self.assertEqual(self.request('POST', '/api/foundations/action', body)[0], 400)
        self.assertEqual(
            self.request('POST', '/api/foundations/action', body, authorized=False)[0], 403
        )
        self.assertEqual(
            self.request(
                'POST', '/api/foundations/action', {**body, 'pair': 'alice-bob', 'host': 'remote'}
            )[0],
            400,
        )
        self.assertIsNone(self.server.foundations.worker)

    def test_unconfirmed_cleanup_in_either_activity_blocks_the_other_start(self):
        start = {'action': 'start', 'operation_id': None, 'revision': 0}
        self.server.controller.state.update(phase='failed', allowed_action=None)
        status, _ = self.request(
            'POST', '/api/foundations/action', {**start, 'request_id': 'blocked-request-1'}
        )
        self.assertEqual(status, 409)
        self.server.controller.state.update(phase='idle', allowed_action='start')
        self.server.foundations.state.update(phase='failed', restart_allowed=False)
        status, _ = self.request(
            'POST',
            '/api/action',
            {
                **start,
                'revision': self.server.controller.state['revision'],
                'request_id': 'blocked-request-2',
            },
        )
        self.assertEqual(status, 409)
        self.assertIsNone(self.server.controller.worker)
        self.assertIsNone(self.server.foundations.worker)

    def test_existing_live_activity_blocks_foundations_start(self):
        self.server.controller.worker = Mock()
        self.server.controller.worker.is_alive.return_value = True
        body = {
            'action': 'start',
            'operation_id': None,
            'revision': 0,
            'request_id': 'no-overlap-request',
        }
        self.assertEqual(self.request('POST', '/api/foundations/action', body)[0], 409)
        self.assertIsNone(self.server.foundations.worker)


if __name__ == '__main__':
    unittest.main()
