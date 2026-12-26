#!/usr/bin/env python3
"""Local-only dashboard and enumerated, serialized disposable-regtest controls.

Loopback is the default. `--host <address> --allow-client <ip>` serves the same page on a LAN
address to the listed client IPs only; every other client is refused.
"""

import argparse
import contextlib
import ipaddress
import json
import secrets
import signal
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from catalog import CATALOG
from foundations import NOT_STARTED_MESSAGE, FoundationController
from lab_runtime import LabNotStarted, run_lab
from live_activity import Conflict, LiveActivity, cleanup_receipt, read_versions
from run_scenario import SCENARIOS
from site_assets import mime_type, served_files
from topology import NODES
from web_model import presentation

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'
NEXT = {'baseline': 'induce', 'failure': 'repair', 'repaired': 'verify', 'verified': 'reset'}
ACTIONS = ('select', 'cancel', 'start', 'induce', 'repair', 'verify', 'reset')
SECURITY_HEADERS = {
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
    'Content-Security-Policy': (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
        "form-action 'self'"
    ),
}


def duration_text(seconds):
    if seconds >= 60 and seconds % 60 == 0:
        minutes = int(seconds // 60)
        return f'{minutes} minute' + ('s' if minutes != 1 else '')
    return f'{seconds:g} seconds'


class Cancelled(RuntimeError):
    """Raised inside the worker when the learner stops or the idle deadline passes."""


class Controller(LiveActivity):
    """Failure Lab: induce, diagnose, repair and verify one catalogued failure."""

    ACTIONS = ACTIONS
    OPTIONAL_FIELDS = ('scenario_id',)
    STOP_ACTION = 'cancel'
    WORKER_NAME = 'lightning-training-ground-session'

    def __init__(self, *, pause_timeout=180, runner=run_lab):
        super().__init__(
            {
                'phase': 'idle',
                'busy': False,
                'allowed_action': 'start',
                'stages': {},
                'message': 'Ready to create disposable regtest nodes.',
                'cleanup': None,
                'versions': None,
                'scenario_id': 'outbound-liquidity',
            },
            runner=runner,
            pause_timeout=pause_timeout,
        )
        self.advance = False

    def transition(self, body):
        action = body['action']
        if action == 'select':
            selected = body.get('scenario_id')
            if selected not in CATALOG:
                raise ValueError('Unsupported scenario')
            if self.state['allowed_action'] != 'start' or self.worker_alive():
                raise Conflict('Reset or stop the current session before changing scenarios')
            self.update(
                scenario_id=selected,
                phase='idle',
                busy=False,
                allowed_action='start',
                stages={},
                cleanup=None,
                versions=None,
                message='Ready for the selected scenario.',
            )
        elif 'scenario_id' in body and body['scenario_id'] != self.state['scenario_id']:
            raise Conflict('Scenario changed; refresh before choosing an action')
        elif action == 'cancel':
            if not self.worker_alive() or self.stop_requested:
                raise Conflict('No running session to stop')
            self.stop_requested = True
            self.update(
                busy=True,
                allowed_action=None,
                message='Stopping owned nodes; waiting for cleanup.',
            )
            self.condition.notify_all()
        elif action != self.state['allowed_action'] or self.state['busy']:
            raise Conflict('Action is not available in this phase')
        elif action == 'start':
            if self.worker_alive():
                raise Conflict('Previous worker is still stopping')
            self.advance = False
            self.start_worker(
                phase='starting',
                busy=True,
                allowed_action=None,
                stages={},
                cleanup=None,
                versions=None,
                message='Starting isolated nodes and verifying the baseline payment…',
            )
        else:
            self.advance = True
            self.update(
                busy=True,
                allowed_action=None,
                message={
                    'induce': 'Applying the selected controlled condition and checking the outcome…',
                    'repair': CATALOG[self.state['scenario_id']]['repair_action'] + '…',
                    'verify': 'Paying a fresh invoice and checking receiver settlement…',
                    'reset': 'Stopping owned nodes and removing successful run data…',
                }[action],
            )
            self.condition.notify_all()

    def checkpoint(self, phase, evidence):
        shown = presentation(phase, evidence, scenario_id=self.state['scenario_id'])
        with self.condition:
            if self.stop_requested:
                raise Cancelled('Session stopped')
            self.state['stages'][phase] = shown
            self.advance = False
            self.update(
                phase=phase,
                busy=False,
                allowed_action=NEXT[phase],
                message={
                    'baseline': 'Baseline payment settled. Ready to induce the failure.',
                    'failure': 'Expected failure verified. Inspect the evidence before choosing a repair.',
                    'repaired': 'Selected repair applied. A fresh payment still needs verification.',
                    'verified': 'Fresh payment settled at Bob. Reset to shut down and remove this environment.',
                }[phase],
            )
            if not self.condition.wait_for(
                lambda: self.advance or self.stop_requested, self.pause_timeout
            ):
                self.stop_requested = True
                self.update(
                    busy=True,
                    allowed_action=None,
                    message=(
                        f'Session expired after {duration_text(self.pause_timeout)} '
                        'without an action; cleaning up.'
                    ),
                )
            if self.stop_requested:
                raise Cancelled('Session stopped or idle deadline exceeded')

    def run(self):
        started_at = datetime.now(UTC)
        scenario_id = self.state['scenario_id']

        def exercise(session):
            versions = read_versions(session)
            with self.condition:
                self.update(versions=versions)
            return SCENARIOS[scenario_id][1](session, checkpoint=self.checkpoint)

        try:
            report = self.runner(aliases=NODES, scenario_id=scenario_id, exercise=exercise)
            if report['outcome'] != 'passed' or not all(report['checks'].values()):
                raise RuntimeError('Lifecycle checks failed')
            with self.condition:
                self.update(
                    phase='complete',
                    busy=False,
                    allowed_action='start',
                    cleanup=report['checks'],
                    message='Reset verified: owned nodes stopped, listeners released, run data removed.',
                )
        except LabNotStarted:
            with self.condition:
                self.update(
                    phase='failed',
                    busy=False,
                    allowed_action='start',
                    cleanup=None,
                    message=NOT_STARTED_MESSAGE,
                )
        except Exception:
            # Exception text and daemon logs may include private data; expose a fixed message.
            checks, stopped = cleanup_receipt(scenario_id, started_at)
            with self.condition:
                self.update(
                    phase='stopped' if self.stop_requested else 'failed',
                    busy=False,
                    allowed_action='start' if stopped else None,
                    cleanup=checks,
                    message=(
                        'Owned processes stopped. Private failed/cancelled run data is retained for diagnosis.'
                        if stopped
                        else 'Run failed. Cleanup is unconfirmed; inspect private .lab records before restarting.'
                    ),
                )

    def cleanup_unconfirmed(self):
        return self.state['phase'] in ('failed', 'stopped') and self.state['allowed_action'] is None


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    server_version = 'LightningTrainingGround/1'

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *_):
        pass

    def reply(self, status, payload, content_type=None):
        """Send a JSON object, or raw bytes when `content_type` is given."""
        data = payload if content_type else json.dumps(payload).encode()
        self.send_response(status)
        headers = {'Content-Type': content_type or 'application/json', **SECURITY_HEADERS}
        headers['Content-Length'] = str(len(data))
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        if self.command == 'HEAD':
            return
        with contextlib.suppress(OSError):
            self.wfile.write(data)

    def unsupported_method(self):
        self.reply(405, {'error': 'Method not allowed'})

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = unsupported_method
    do_HEAD = unsupported_method

    def valid_host(self):
        return self.headers.get('Host') == self.server.authority

    def valid_client(self):
        allowed = self.server.allowed_clients
        return not allowed or self.client_address[0] in allowed

    def do_GET(self):
        if not self.valid_client():
            return self.reply(403, {'error': 'Client not allowed'})
        if not self.valid_host():
            return self.reply(403, {'error': 'Unexpected Host'})
        path = urlsplit(self.path).path
        if path == '/api/state':
            return self.reply(200, self.server.controller.snapshot())
        if path == '/api/foundations/state':
            return self.reply(200, self.server.foundations.snapshot())
        if path == '/api/config':
            return self.reply(
                200,
                {'csrf_token': self.server.token, 'network': 'regtest', 'scenarios': list(CATALOG)},
            )
        files = served_files()
        if path not in files:
            return self.reply(404, {'error': 'Not found'})
        name = files[path]
        mime = mime_type(name)
        try:
            data = (WEB / name).read_bytes()
        except OSError:
            return self.reply(
                503, {'error': 'Dashboard asset unavailable; regenerate the recording'}
            )
        # Assets, including recordings, are served byte-for-byte as built.
        return self.reply(200, data, mime)

    def do_POST(self):
        if not self.valid_client():
            return self.reply(403, {'error': 'Client not allowed'})
        if (
            not self.valid_host()
            or self.headers.get('Origin') != self.server.origin
            or not secrets.compare_digest(
                self.headers.get('X-Lightning-Training-Ground-Token', '').encode(),
                self.server.token.encode(),
            )
            or self.headers.get('Content-Type') != 'application/json'
        ):
            return self.reply(403, {'error': 'Same-origin action token required'})
        if self.path not in ('/api/action', '/api/foundations/action'):
            return self.reply(404, {'error': 'Not found'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 4096:
                raise ValueError('Invalid request size')
            try:
                raw = self.rfile.read(size)
            except OSError:
                return self.reply(408, {'error': 'Request body not received in time'})
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError('Expected an action object')
            with self.server.action_lock:
                controller = (
                    self.server.foundations
                    if self.path == '/api/foundations/action'
                    else self.server.controller
                )
                other = (
                    self.server.controller
                    if controller is self.server.foundations
                    else self.server.foundations
                )
                if body.get('action') == 'start' and other.lab_in_use():
                    raise Conflict(
                        'The other live activity is running or its cleanup is unconfirmed; '
                        'stop it, or restart the server after checking .lab'
                    )
                result = controller.action(body)
        except Conflict as exc:
            return self.reply(409, {'error': str(exc)})
        except (ValueError, KeyError, TypeError):
            return self.reply(
                400, {'error': 'Invalid action; only named lab controls are accepted'}
            )
        # Reply after releasing the lock, so a slow client cannot stall other actions.
        return self.reply(202, result)


def make_server(port=8765, controller=None, host='127.0.0.1', allowed_clients=()):
    """Serve on loopback, or on one specific LAN address for an explicit client allowlist."""
    address = ipaddress.ip_address(host)
    allowed = frozenset(str(ipaddress.ip_address(client)) for client in allowed_clients)
    if not address.is_loopback and (address.is_unspecified or not allowed):
        raise ValueError('A network address needs a specific host and at least one --allow-client')
    server = Server((host, port), Handler)
    server.allowed_clients = allowed
    server.authority = f'{host}:{server.server_port}'
    server.origin = f'http://{server.authority}'
    server.token = secrets.token_urlsafe(32)
    server.controller = controller or Controller()
    server.foundations = FoundationController()
    server.action_lock = threading.Lock()
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--host', default='127.0.0.1', help='address to listen on')
    parser.add_argument(
        '--allow-client',
        action='append',
        default=[],
        metavar='IP',
        help='client IP allowed when --host is not loopback (repeatable)',
    )
    args = parser.parse_args()
    try:
        server = make_server(args.port, host=args.host, allowed_clients=args.allow_client)
    except ValueError as exc:
        parser.error(str(exc))

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    print(f'Lightning Training Ground: {server.origin}', flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.controller.close()
        server.foundations.close()
        server.server_close()


if __name__ == '__main__':
    main()
