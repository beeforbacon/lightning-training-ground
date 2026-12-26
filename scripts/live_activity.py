"""Shared plumbing for a live activity: one worker thread driving owned regtest nodes.

A subclass owns its state machine (initial state, ``transition``, ``run``); this base
owns the request envelope, retry replay, stale-state rejection, state updates, the
cleanup receipt and shutdown. The server maps ValueError to 400 and Conflict to 409.
"""

import copy
import json
import secrets
import threading
from datetime import UTC, datetime

from check_baseline import lightning
from lab_runtime import ROOT, run_json

REQUEST_LEDGER_SIZE = 256
STOP_CHECKS = ('owned_processes_stopped', 'listeners_released')


class Conflict(ValueError):
    """The action is valid but conflicts with the current state (HTTP 409)."""


def read_versions(session):
    """Daemon versions shown to the learner (Alice speaks for the pinned LND build)."""
    return {
        'bitcoin': run_json(session.bitcoin_command + ['getnetworkinfo'])['subversion'],
        'lnd': lightning(session, 'alice', 'getinfo')['version'],
    }


def cleanup_receipt(scenario_id, started):
    """Lifecycle checks from this run's private receipt, and whether nodes are confirmed stopped.

    run_lab writes .lab/last-<scenario>-run.json even when a run fails; a receipt older
    than ``started`` belongs to a previous run and confirms nothing.
    """
    checks = None
    try:
        receipt = json.loads((ROOT / '.lab' / f'last-{scenario_id}-run.json').read_text())
        if datetime.fromisoformat(receipt['checked_at_utc']) >= started:
            checks = receipt.get('checks') or None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    stopped = bool(checks) and all(checks.get(key) is True for key in STOP_CHECKS)
    return checks, stopped


class LiveActivity:
    ACTIONS = ()  # every action name a request may carry
    OPTIONAL_FIELDS = ()  # extra envelope fields beyond action/operation_id/revision/request_id
    STOP_ACTION = None  # needs only the current operation id, so Stop works mid-step
    INVALID_MESSAGE = 'Invalid action envelope'
    REUSED_MESSAGE = 'Request ID was already used for a different action'
    STALE_MESSAGE = 'State changed; refresh before choosing an action'
    WORKER_NAME = 'live-activity'

    def __init__(self, state, *, runner, pause_timeout):
        self.condition = threading.Condition()
        self.runner = runner
        self.pause_timeout = pause_timeout
        self.worker = None
        self.stop_requested = False
        self.requests = {}
        self.state = {'operation_id': None, 'revision': 0, **state}

    def snapshot(self):
        with self.condition:
            return copy.deepcopy(self.state)

    def update(self, **values):
        """Caller holds the condition. Every change bumps the revision clients must echo."""
        self.state.update(values)
        self.state['revision'] += 1
        self.state['updated_at_utc'] = datetime.now(UTC).isoformat()

    def worker_alive(self):
        return self.worker is not None and self.worker.is_alive()

    def validate(self, body):
        """Shape checks that need no state; subclasses extend this and raise ValueError."""
        base = {'action', 'operation_id', 'revision', 'request_id'}
        allowed = [base | set(fields) for fields in ((), *[(f,) for f in self.OPTIONAL_FIELDS])]
        if (
            set(body) not in allowed
            or type(body.get('revision')) is not int
            or not isinstance(body.get('request_id'), str)
            or not 8 <= len(body['request_id']) <= 100
            or body.get('action') not in self.ACTIONS
        ):
            raise ValueError(self.INVALID_MESSAGE)

    def action(self, body):
        self.validate(body)
        with self.condition:
            key = body['request_id']
            if key in self.requests:
                if self.requests[key] != body:
                    raise Conflict(self.REUSED_MESSAGE)
                return self.snapshot()
            if body['operation_id'] != self.state['operation_id'] or (
                body['action'] != self.STOP_ACTION and body['revision'] != self.state['revision']
            ):
                raise Conflict(self.STALE_MESSAGE)
            self.transition(body)
            # Bounded ledger: retries of the same request replay instead of acting twice.
            if len(self.requests) >= REQUEST_LEDGER_SIZE:
                self.requests.pop(next(iter(self.requests)))
            self.requests[key] = copy.deepcopy(body)
            return self.snapshot()

    def transition(self, body):
        """Apply one validated, current action. Caller holds the condition."""
        raise NotImplementedError

    def start_worker(self, **state):
        """Begin a new operation and its worker thread. Caller holds the condition."""
        self.stop_requested = False
        self.update(operation_id=secrets.token_hex(16), **state)
        self.worker = threading.Thread(target=self.run, name=self.WORKER_NAME)
        self.worker.start()

    def run(self):
        raise NotImplementedError

    def lab_in_use(self):
        """True while nodes may exist: a session runs, or a failure left cleanup unconfirmed."""
        with self.condition:
            return self.worker_alive() or self.cleanup_unconfirmed()

    def cleanup_unconfirmed(self):
        raise NotImplementedError

    def close(self):
        with self.condition:
            self.stop_requested = True
            self.condition.notify_all()
        if self.worker:
            self.worker.join(timeout=180)
