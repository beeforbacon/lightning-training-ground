"""Web actions must be scoped, serial, recoverable, and tied to verified evidence."""

import copy
import hashlib
import http.client
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import CATALOG
from serve_dashboard import Conflict, Controller, make_server
from web_model import build_recording, payment_path, presentation


class PresentationTests(unittest.TestCase):
    def test_path_counts_channels_once_and_uses_both_balances_from_each_source(self):
        recording = build_recording(ROOT)
        for stage in recording['stages'].values():
            path = stage['payment_path']
            self.assertEqual(path['total_capacity_sat'], 2_000_000)
            self.assertEqual(path['channel_count'], 2)
            self.assertEqual(path['forwarding_node_count'], 1)
            for link in path['links']:
                source = next(
                    c for c in stage['channels'][link['left']] if c['peer'] == link['right']
                )
                self.assertEqual(link['left_balance_sat'], source['local_balance_sat'])
                self.assertEqual(link['right_balance_sat'], source['remote_balance_sat'])
                self.assertEqual(
                    link['left_balance_sat']
                    + link['right_balance_sat']
                    + link['other_allocation_sat'],
                    link['capacity_sat'],
                )
        failure = recording['stages']['failure']['payment_path']['links'][0]
        repaired = recording['stages']['repaired']['payment_path']['links'][0]
        self.assertEqual(repaired['left_balance_sat'] - failure['left_balance_sat'], 100_000)
        self.assertEqual(failure['right_balance_sat'] - repaired['right_balance_sat'], 100_000)

    def test_missing_or_inconsistent_side_balances_cannot_be_inferred_from_capacity(self):
        source = json.loads(
            (ROOT / 'docs/verification/step-4-outbound-liquidity.json').read_text()
        )['runs'][-1]['scenario']['preconditions']
        missing = copy.deepcopy(source)
        del missing['alice'][0]['remote_balance_sat']
        with self.assertRaises(ValueError):
            payment_path(missing)
        inflated = copy.deepcopy(source)
        inflated['alice'][0]['remote_balance_sat'] = inflated['alice'][0]['capacity_sat']
        with self.assertRaises(ValueError):
            payment_path(inflated)

    def test_all_scenarios_preserve_result_layers_and_repair_observation_limits(self):
        for scenario in CATALOG:
            with self.subTest(scenario=scenario):
                recording = build_recording(ROOT, scenario)
                self.assertEqual(
                    set(recording['stages']), {'baseline', 'failure', 'repaired', 'verified'}
                )
                self.assertTrue(
                    all(s['scenario_id'] == scenario for s in recording['stages'].values())
                )
                failure = recording['stages']['failure']
                if scenario == 'expired-invoice':
                    self.assertIsNone(failure['payment']['failure_reason'])
                    self.assertNotIn('sender_status', failure['payment'])
                    self.assertEqual(failure['payment']['sender_payment_record'], 'absent')
                    self.assertGreater(
                        failure['payment']['attempt_started_unix'],
                        failure['payment']['invoice_expires_unix'],
                    )
                    self.assertTrue(recording['stages']['repaired']['snapshot_reused'])
                    self.assertIsNone(recording['stages']['repaired']['observed_at_utc'])
                if scenario == 'disconnected-peer':
                    self.assertFalse(failure['payment_path']['links'][0]['active'])
                    self.assertTrue(
                        recording['stages']['repaired']['payment_path']['links'][0]['active']
                    )
                    self.assertNotIn('sender_status', recording['stages']['repaired']['payment'])
                payload = json.dumps(recording)
                for key in (
                    'payment_hash',
                    'payment_request',
                    'identity_pubkey',
                    'preimage',
                    'macaroon',
                ):
                    self.assertNotIn('"' + key + '"', payload)

    def test_expiry_repair_shows_the_post_rejection_snapshot_as_reused(self):
        report = json.loads((ROOT / 'docs/verification/step-5-expired-invoice.json').read_text())[
            'runs'
        ][-1]['scenario']
        # The live 'repaired' checkpoint payload: an invoice was created, no channels observed.
        shown = presentation(
            'repaired',
            {
                'repair': report['repair'],
                'channels_after_failure': report['channels_after_failure'],
                'observation_times_utc': {'channels_after_rejection': '2026-01-01T00:00:00+00:00'},
            },
            scenario_id='expired-invoice',
        )
        self.assertTrue(shown['snapshot_reused'])
        self.assertIsNone(shown['observed_at_utc'])

    def test_tracked_recordings_equal_a_rebuild_from_verified_evidence(self):
        for scenario in CATALOG:
            with self.subTest(scenario=scenario):
                tracked = (ROOT / 'web/recordings' / f'{scenario}.json').read_text()
                rebuilt = json.dumps(build_recording(ROOT, scenario), indent=2) + '\n'
                self.assertEqual(tracked, rebuilt)

    def test_bundled_values_match_verified_source_and_exclude_raw_identifiers(self):
        recording = build_recording(ROOT)
        raw = (ROOT / recording['provenance']['source']).read_bytes()
        source = json.loads(raw)['runs'][-1]['scenario']
        self.assertEqual(recording['provenance']['source_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(
            recording['stages']['failure']['channels']['alice'][0]['local_balance_sat'],
            source['channels_after_failure']['alice'][0]['local_balance_sat'],
        )
        self.assertEqual(
            recording['stages']['verified']['payment'],
            presentation('verified', source, scenario_id='outbound-liquidity')['payment'],
        )
        serialized = json.dumps(recording)
        for forbidden in (
            'payment_request',
            'payment_hash',
            'channel_id',
            'macaroon',
            'identity_pubkey',
            'preimage',
        ):
            self.assertNotIn('"' + forbidden + '"', serialized)


class ControllerTests(unittest.TestCase):
    def action(self, controller, action, request='test-request-001'):
        state = controller.snapshot()
        return controller.action(
            {
                'action': action,
                'operation_id': state['operation_id'],
                'revision': state['revision'],
                'request_id': request,
            }
        )

    def wait(self, predicate, timeout=2):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.005)
        self.fail('State transition deadline exceeded')

    def test_retried_start_and_stale_action_do_not_repeat_mutations(self):
        gate = threading.Event()
        calls = []

        def runner(**_):
            calls.append(1)
            gate.wait(2)
            return {'outcome': 'passed', 'checks': {'owned_processes_stopped': True}}

        c = Controller(runner=runner)
        try:
            body = {
                'action': 'start',
                'operation_id': None,
                'revision': 0,
                'request_id': 'same-request-id',
            }
            c.action(body)
            c.action(body)
            self.wait(lambda: len(calls) == 1)
            with self.assertRaises(Conflict):
                c.action({**body, 'request_id': 'another-request-id'})
            with self.assertRaises(Conflict):
                c.action({**body, 'action': 'repair'})
            self.assertEqual(len(calls), 1)
        finally:
            gate.set()
            c.close()

    def test_phase_controls_wait_until_requested_and_reset_after_verified(self):
        source = json.loads(
            (ROOT / 'docs/verification/step-4-outbound-liquidity.json').read_text()
        )['runs'][-1]['scenario']
        c = None

        def runner(**_):
            for phase in ('baseline', 'failure', 'repaired', 'verified'):
                c.checkpoint(phase, source)
            return {
                'outcome': 'passed',
                'checks': {
                    'owned_processes_stopped': True,
                    'listeners_released': True,
                    'run_data_removed': True,
                },
            }

        c = Controller(runner=runner, pause_timeout=2)
        try:
            self.action(c, 'start')
            for index, (phase, action) in enumerate(
                [
                    ('baseline', 'induce'),
                    ('failure', 'repair'),
                    ('repaired', 'verify'),
                    ('verified', 'reset'),
                ]
            ):
                self.wait(
                    lambda phase=phase: c.snapshot()['phase'] == phase and not c.snapshot()['busy']
                )
                state = c.snapshot()
                self.assertEqual(state['allowed_action'], action)
                with self.assertRaises(Conflict):
                    self.action(c, 'start', f'conflict-request-{index}')
                self.action(c, action, f'phase-request-{index}')
            self.wait(lambda: c.snapshot()['phase'] == 'complete')
            self.assertTrue(c.snapshot()['cleanup']['run_data_removed'])
        finally:
            c.close()

    def test_selection_is_enumerated_and_blocked_until_current_run_is_reset(self):
        c = Controller()
        try:
            state = c.snapshot()
            c.action(
                {
                    'action': 'select',
                    'scenario_id': 'expired-invoice',
                    'operation_id': state['operation_id'],
                    'revision': state['revision'],
                    'request_id': 'select-expiry-001',
                }
            )
            self.assertEqual(c.snapshot()['scenario_id'], 'expired-invoice')
            state = c.snapshot()
            with self.assertRaises(ValueError):
                c.action(
                    {
                        'action': 'select',
                        'scenario_id': 'mainnet',
                        'operation_id': state['operation_id'],
                        'revision': state['revision'],
                        'request_id': 'select-other-001',
                    }
                )
            with c.condition:
                c.update(phase='baseline', allowed_action='induce')
            state = c.snapshot()
            with self.assertRaises(Conflict):
                c.action(
                    {
                        'action': 'select',
                        'scenario_id': 'disconnected-peer',
                        'operation_id': state['operation_id'],
                        'revision': state['revision'],
                        'request_id': 'select-active-001',
                    }
                )
        finally:
            c.close()

    def test_idle_timeout_unwinds_session_and_does_not_claim_old_cleanup(self):
        source = json.loads(
            (ROOT / 'docs/verification/step-4-outbound-liquidity.json').read_text()
        )['runs'][-1]['scenario']
        unwound = threading.Event()
        c = None

        def runner(**_):
            try:
                c.checkpoint('baseline', source)
            finally:
                unwound.set()

        c = Controller(runner=runner, pause_timeout=0.03)
        try:
            self.action(c, 'start')
            self.wait(lambda: c.snapshot()['phase'] == 'stopped')
            self.assertTrue(unwound.is_set())
            self.assertIsNone(c.snapshot()['cleanup'])
            self.assertIsNone(c.snapshot()['allowed_action'])
        finally:
            c.close()


class ControllerFixTests(unittest.TestCase):
    action = ControllerTests.action
    wait = ControllerTests.wait

    def test_cancel_is_accepted_after_progress_changes_the_revision(self):
        gate = threading.Event()

        def runner(**_):
            gate.wait(2)
            raise RuntimeError('stopped')

        c = Controller(runner=runner)
        try:
            self.action(c, 'start', 'start-request-1')
            state = c.snapshot()
            with c.condition:
                c.update(versions={'lnd': 'test'})  # progress during startup
            c.action(
                {
                    'action': 'cancel',
                    'operation_id': state['operation_id'],
                    'revision': state['revision'],
                    'request_id': 'cancel-request-1',
                }
            )
            self.assertTrue(c.stop_requested)
        finally:
            gate.set()
            c.close()

    def test_unknown_action_is_invalid_not_a_phase_conflict(self):
        c = Controller()
        with self.assertRaises(ValueError) as raised:
            self.action(c, 'launch-mainnet')
        self.assertNotIsInstance(raised.exception, Conflict)  # 400, not a 409 phase conflict

    def test_lab_not_started_leaves_start_available(self):
        from lab_runtime import LabNotStarted

        c = Controller(runner=Mock(side_effect=LabNotStarted('busy')))
        try:
            self.action(c, 'start')
            self.wait(lambda: c.snapshot()['phase'] == 'failed')
            self.assertEqual(c.snapshot()['allowed_action'], 'start')
            self.assertFalse(c.lab_in_use())
        finally:
            c.close()

    def test_idle_message_states_the_configured_limit(self):
        from serve_dashboard import duration_text

        self.assertEqual(duration_text(180), '3 minutes')
        self.assertEqual(duration_text(60), '1 minute')
        self.assertEqual(duration_text(0.2), '0.2 seconds')


class LiveApiTests(unittest.TestCase):
    def test_capture_client_reads_both_activities_and_posts_like_the_browser(self):
        from live_api import LiveApi, serving

        with serving() as server:
            failure_lab = LiveApi(server, '/api')
            foundations = LiveApi(server, '/api/foundations')
            self.assertEqual(foundations.get()['phase'], 'idle')
            state = failure_lab.post(
                failure_lab.envelope('select', scenario_id='disconnected-peer')
            )
            self.assertEqual(state['scenario_id'], 'disconnected-peer')
            self.assertEqual(
                failure_lab.wait('idle', stop_phases=(), poll=0.01, timeout_message='x')[
                    'revision'
                ],
                state['revision'],
            )
        self.assertFalse(server.controller.worker_alive())


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = make_server(0)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.controller.close()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=2)
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        status = response.status
        data = response.read()
        response_headers = dict(response.getheaders())
        connection.close()
        return status, data, response_headers

    def test_host_origin_and_csrf_are_required_and_arbitrary_targets_are_rejected(self):
        status, _, _ = self.request('GET', '/api/state', headers={'Host': 'evil.example'})
        self.assertEqual(status, 403)
        self.assertEqual(self.request('POST', '/api/action', '{}')[0], 403)
        headers = {
            'Origin': self.server.origin,
            'Content-Type': 'application/json',
            'X-Lightning-Training-Ground-Token': self.server.token,
        }
        self.assertEqual(
            self.request('POST', '/api/action', '{"target":"mainnet"}', headers)[0], 400
        )
        headers['Origin'] = 'http://evil.example'
        self.assertEqual(self.request('POST', '/api/action', '{}', headers)[0], 403)
        self.assertEqual(self.server.controller.snapshot()['phase'], 'idle')

    def test_refresh_is_read_only_and_files_outside_allowlist_are_unreachable(self):
        for _ in range(2):
            status, raw, _ = self.request('GET', '/api/state')
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)['phase'], 'idle')
        for path in (
            '/../versions.json',
            '/.lab/last-outbound-liquidity-run.json',
            '/scripts/lab_runtime.py',
        ):
            self.assertEqual(self.request('GET', path)[0], 404)
        for scenario in CATALOG:
            self.assertEqual(self.request('GET', '/recordings/' + scenario + '.json')[0], 200)
        for page in ('/welcome.html', '/help.html'):
            self.assertEqual(self.request('GET', page)[0], 200)
        status, _, headers = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])


class NetworkBindingTests(unittest.TestCase):
    def test_network_address_requires_a_specific_host_and_an_allowlist(self):
        for host, clients in (('192.0.2.10', ()), ('0.0.0.0', ('192.0.2.20',))):
            with self.assertRaises(ValueError):
                make_server(0, host=host, allowed_clients=clients)

    def test_only_allowed_clients_are_served_on_a_non_default_address(self):
        server = make_server(0, host='127.0.0.2', allowed_clients=('127.0.0.1',))
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.controller.close)
        self.addCleanup(server.foundations.close)
        self.addCleanup(server.shutdown)
        self.assertEqual(server.authority, f'127.0.0.2:{server.server_port}')

        def get(source, host=None):
            connection = http.client.HTTPConnection(
                '127.0.0.2', server.server_port, timeout=2, source_address=(source, 0)
            )
            connection.request('GET', '/api/state', headers={'Host': host or server.authority})
            response = connection.getresponse()
            response.read()
            connection.close()
            return response.status

        self.assertEqual(get('127.0.0.1'), 200)
        self.assertEqual(get('127.0.0.3'), 403)
        self.assertEqual(get('127.0.0.1', host='127.0.0.1:1'), 403)


class HTTPEdgeTests(unittest.TestCase):
    setUp = HTTPTests.setUp
    tearDown = HTTPTests.tearDown
    request = HTTPTests.request

    def headers(self, **extra):
        return {
            'Origin': self.server.origin,
            'Content-Type': 'application/json',
            'X-Lightning-Training-Ground-Token': self.server.token,
            **extra,
        }

    def test_non_ascii_token_is_rejected_with_a_json_response(self):
        status, data, _ = self.request(
            'POST', '/api/action', '{}', self.headers(**{'X-Lightning-Training-Ground-Token': 'é'})
        )
        self.assertEqual(status, 403)
        self.assertIn('error', json.loads(data))

    def test_other_methods_get_json_405_with_security_headers(self):
        for method in ('PUT', 'DELETE', 'OPTIONS'):
            status, data, headers = self.request(method, '/api/action', '{}', self.headers())
            self.assertEqual(status, 405, method)
            self.assertEqual(json.loads(data), {'error': 'Method not allowed'})
            self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
            self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])

    def test_recordings_are_served_byte_for_byte(self):
        status, data, headers = self.request('GET', '/recordings/outbound-liquidity.json')
        self.assertEqual(status, 200)
        self.assertEqual(headers['Content-Type'], 'application/json')
        self.assertEqual(data, (ROOT / 'web/recordings/outbound-liquidity.json').read_bytes())


if __name__ == '__main__':
    unittest.main()
