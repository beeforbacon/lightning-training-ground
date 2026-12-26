"""Bounded peer exploration on owned regtest nodes; no arbitrary RPC interface."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from check_baseline import build_and_pay, channel_snapshot, lightning
from command_trace import CommandJournal, previews, targets_for, validate_log
from lab_runtime import LabNotStarted, run_lab, wait_for
from live_activity import Conflict, LiveActivity, cleanup_receipt, read_versions
from peer_and_expiry import assert_same_balances, peers
from topology import NODES, PAIRS

ROOT = Path(__file__).resolve().parents[1]
INITIAL = '110'
COMMAND_SCHEMA_VERSION = 2
SUMMARY_FIELDS = ('num_peers', 'num_active_channels', 'num_inactive_channels')
# Errors a single learner action may hit while nodes converge or an RPC is rejected.
# Invariant violations (ValueError: balances or topology changed) still end the session.
RECOVERABLE = (RuntimeError, TimeoutError, json.JSONDecodeError)
READY_MESSAGE = 'Ready. Choose any pair and try a different connection state.'
UNVERIFIED_MESSAGE = (
    'The nodes did not confirm the requested change. The diagram shows what they '
    'report now. Try again, check the nodes, or reset.'
)


NOT_STARTED_MESSAGE = (
    'The lab could not start: another lab run or tool installation may be using it, or the '
    'installed tools failed their integrity check. Nothing was started; you can try again.'
)


def journal_of(session):
    return getattr(session, 'lncli_observer', None)


def observe(session, baseline):
    channel_map, peer_map = channel_snapshot(session), peers(session)
    assert_same_balances(baseline, channel_map)
    links = []
    for key, (left, right) in PAIRS.items():
        connected = right in peer_map[left]
        if connected != (left in peer_map[right]):
            raise RuntimeError('Peer observations have not converged')
        channels = [c for c in channel_map[left] if c['peer'] == right]
        reverse = [c for c in channel_map[right] if c['peer'] == left]
        if len(channels) != len(reverse) or len(channels) > 1:
            raise ValueError('Unexpected teaching topology')
        if any(c['active'] != connected for c in channels + reverse):
            raise RuntimeError('Channel activity has not converged with connectivity')
        links.append(
            {
                'id': key,
                'left': left,
                'right': right,
                'connected': connected,
                'channel_count': len(channels),
                'active': bool(channels) and all(c['active'] for c in channels),
                'capacity_sat': sum(c['capacity_sat'] for c in channels),
            }
        )
    # LND's own per-node summary, as an operator would read it with `lncli getinfo`.
    # Zero values may be omitted from JSON, so absence means zero.
    node_info = {}
    for alias in NODES:
        info = lightning(session, alias, 'getinfo')
        node_info[alias] = {field: int(info.get(field, 0)) for field in SUMMARY_FIELDS}
        active = sum(1 for channel in channel_map[alias] if channel['active'])
        if node_info[alias] != {
            'num_peers': len(peer_map[alias]),
            'num_active_channels': active,
            'num_inactive_channels': len(channel_map[alias]) - active,
        }:
            raise RuntimeError('LND summary counts have not converged')
    return {
        'schema_version': 1,
        'network': 'regtest',
        'observed_at_utc': datetime.now(UTC).isoformat(),
        'key': ''.join('1' if link['connected'] else '0' for link in links),
        'peers': peer_map,
        'links': links,
        'node_info': node_info,
        'source': 'Sequential ListChannels, ListPeers and GetInfo on all three owned LND nodes',
        'unchanged_channels_and_balances': True,
    }


def checked_observe(session, baseline, require=None):
    """One numbered check pass in the command trace, marked converged or not."""
    journal = journal_of(session)
    if journal:
        journal.start_pass()
    try:
        state = observe(session, baseline)
        if require:
            require(state)
    except Exception as exc:
        if journal:
            journal.end_pass(False, str(exc))
        raise
    if journal:
        journal.end_pass(True)
    return state


def set_connection(session, baseline, pair, connected, timeout=15):
    left, right = PAIRS[pair]
    journal = journal_of(session)
    if journal:
        journal.mark('precheck', pair)
    current = peers(session)
    if (right in current[left]) != connected:
        target = session.nodes[right]
        if journal:
            journal.mark('change')
        if connected:
            lightning(
                session, left, 'connect', f'{target.pubkey}@127.0.0.1:{target.peer_port}', text=True
            )
        else:
            lightning(session, left, 'disconnect', target.pubkey)

    def require(state):
        link = next(item for item in state['links'] if item['id'] == pair)
        if link['connected'] != connected:
            raise RuntimeError('Waiting for the requested connection state')

    return wait_for(
        lambda: checked_observe(session, baseline, require),
        session.nodes[left].process,
        'peer exploration',
        timeout=timeout,
    )


def check_nodes(session, baseline, timeout=15):
    return wait_for(
        lambda: checked_observe(session, baseline),
        session.nodes['alice'].process,
        'node check',
        timeout=timeout,
    )


def processes_alive(session):
    owned = [getattr(session, 'core', None)] + [
        getattr(node, 'process', None) for node in session.nodes.values()
    ]
    return all(process is None or process.poll() is None for process in owned)


def validate_snapshot(state, key, require_node_info=False):
    if (
        state.get('network') != 'regtest'
        or state.get('key') != key
        or state.get('unchanged_channels_and_balances') is not True
        or not state.get('observed_at_utc')
        or len(state.get('links', [])) != 3
    ):
        raise ValueError('Incomplete foundations observation')
    for index, (pair, (left, right)) in enumerate(PAIRS.items()):
        item = state['links'][index]
        connected, funded = key[index] == '1', index < 2
        if (
            item
            != {
                'id': pair,
                'left': left,
                'right': right,
                'connected': connected,
                'channel_count': int(funded),
                'active': connected and funded,
                'capacity_sat': 1_000_000 if funded else 0,
            }
            or (right in state['peers'][left]) != connected
            or (left in state['peers'][right]) != connected
        ):
            raise ValueError('Peer and channel evidence disagree')
    info = state.get('node_info')
    if info is None:
        if require_node_info:
            raise ValueError('Observation lacks LND getinfo summaries')
        return
    for alias in NODES:
        involved = [link for link in state['links'] if alias in (link['left'], link['right'])]
        expected = {
            'num_peers': sum(link['connected'] for link in involved),
            'num_active_channels': sum(link['active'] for link in involved),
            'num_inactive_channels': sum(
                link['channel_count'] and not link['active'] for link in involved
            ),
        }
        if info.get(alias) != expected:
            raise ValueError('GetInfo summary disagrees with peer and channel evidence')


def build_recording(root=ROOT):
    source = root / 'docs/verification/foundations-commands-api.json'
    raw = source.read_bytes()
    report = json.loads(raw)
    if (
        report['outcome'] != 'passed'
        or len(report['snapshots']) != 8
        or not report['checks']
        or not all(v is True for v in report['checks'].values())
    ):
        raise ValueError('Foundations recording lacks successful lifecycle evidence')
    for number in range(8):
        key = f'{number:03b}'
        validate_snapshot(report['snapshots'][key], key, require_node_info=True)
    if report.get('command_schema_version') != COMMAND_SCHEMA_VERSION:
        raise ValueError('Regenerate foundations with observed command traces')

    def checked(log, action, before, after):
        validate_log(log, action, before, after)
        # Each trace carries the observation it produced, not a later visit to that state.
        validate_snapshot(log.get('result_snapshot') or {}, after, require_node_info=True)

    for before in (f'{n:03b}' for n in range(8)):
        for index in range(3):
            after = before[:index] + ('0' if before[index] == '1' else '1') + before[index + 1 :]
            action = 'connect' if after[index] == '1' else 'disconnect'
            log = report['transitions'][before + '>' + after]
            checked(log, action, before, after)
            mutations = [entry for entry in log['entries'] if entry['step'] == 'change']
            preview = report['command_previews'][list(PAIRS)[index]][action]
            if len(mutations) != 1 or (mutations[0]['node'], mutations[0]['command']) != (
                preview['node'],
                preview['command'],
            ):
                raise ValueError('Recorded preview differs from the recorded invocation')
        checked(report['reset_examples'][before], 'reset', before, INITIAL)
        checked(report['inspect_examples'][before], 'inspect', before, before)
    checked(report['initial_checks'], 'initial_checks', None, INITIAL)
    if report['command_previews'] != previews():
        raise ValueError('Recorded previews must use the standard placeholders')
    return {
        'schema_version': 1,
        'command_schema_version': COMMAND_SCHEMA_VERSION,
        'lesson_id': 'network-foundations',
        'initial_key': INITIAL,
        'snapshots': report['snapshots'],
        'command_previews': report['command_previews'],
        'transitions': report['transitions'],
        'reset_examples': report['reset_examples'],
        'inspect_examples': report['inspect_examples'],
        'initial_checks': report['initial_checks'],
        'provenance': {
            'kind': 'recorded_regtest_states',
            'source': str(source.relative_to(root)),
            'source_sha256': hashlib.sha256(raw).hexdigest(),
            'run_id': report['run_id'],
            'versions': report['versions'],
            'checked_at_utc': report['checked_at_utc'],
            'lifecycle_checks': report['checks'],
        },
    }


class FoundationController(LiveActivity):
    """F1 foundations: connect and disconnect peers and observe what LND reports."""

    ACTIONS = ('start', 'connect', 'disconnect', 'inspect', 'reset', 'stop')
    OPTIONAL_FIELDS = ('pair',)
    # Stop needs only the current operation: live traces change the revision
    # several times a second, and Stop must work while an action runs.
    STOP_ACTION = 'stop'
    INVALID_MESSAGE = 'Invalid foundations action'
    REUSED_MESSAGE = 'Request ID already used'
    STALE_MESSAGE = 'State changed; check the latest observation'
    WORKER_NAME = 'foundations-session'

    def __init__(self, *, runner=run_lab, pause_timeout=300):
        super().__init__(
            {
                'phase': 'idle',
                'busy': False,
                'snapshot': None,
                'cleanup': None,
                'versions': None,
                'command_log': None,
                'command_previews': None,
                'node_targets': None,
                'last_action': None,
                'restart_allowed': False,
                'message': 'Ready to prepare three disposable nodes and two channels.',
            },
            runner=runner,
            pause_timeout=pause_timeout,
        )
        self.pending = None
        self.idle_expired = False

    def validate(self, body):
        super().validate(body)
        if (body['action'] in ('connect', 'disconnect')) != ('pair' in body):
            raise ValueError('Pair is required only for a connection action')
        if 'pair' in body and body['pair'] not in PAIRS:
            raise ValueError('Unsupported pair')

    def transition(self, body):
        action = body['action']
        if action == 'start':
            restartable = self.state['phase'] in ('idle', 'complete') or (
                self.state['phase'] == 'failed' and self.state['restart_allowed']
            )
            if not restartable or self.worker_alive():
                raise Conflict(
                    'Stop the current session first'
                    if self.state['phase'] != 'failed'
                    else 'Cleanup is unconfirmed; restart the server after checking .lab'
                )
            self.pending, self.idle_expired = None, False
            self.start_worker(
                phase='starting',
                busy=True,
                snapshot=None,
                cleanup=None,
                versions=None,
                command_log=None,
                command_previews=None,
                node_targets=None,
                last_action=None,
                restart_allowed=False,
                message='Preparing owned regtest nodes, two channels and a verified baseline payment…',
            )
        elif action == 'stop':
            if not self.worker_alive() or self.stop_requested:
                raise Conflict('No active session to stop')
            self.stop_requested = True
            self.update(busy=True, message='Stopping owned nodes and checking cleanup…')
            self.condition.notify_all()
        else:
            if self.state['phase'] != 'ready' or self.state['busy']:
                raise Conflict('Wait for the current observation')
            if 'pair' in body:
                link = next(
                    item for item in self.state['snapshot']['links'] if item['id'] == body['pair']
                )
                if link['connected'] == (action == 'connect'):
                    raise Conflict('That connection already has the requested state')
            self.pending = (action, body.get('pair'))
            self.update(busy=True, message='Checking actual peer and channel observations…')
            self.condition.notify_all()

    def perform(self, session, baseline, action, pair):
        if action in ('connect', 'disconnect'):
            return set_connection(session, baseline, pair, action == 'connect')
        if action == 'reset':
            snapshot = None
            for index, each in enumerate(PAIRS):
                snapshot = set_connection(session, baseline, each, INITIAL[index] == '1')
            if snapshot['key'] != INITIAL:
                # An earlier pair changed while later pairs were restored.
                raise RuntimeError('Waiting for the requested connection state')
            return snapshot
        return check_nodes(session, baseline)

    def run(self):
        started = datetime.now(UTC)
        journal = CommandJournal(self.publish_commands)

        def exercise(session):
            baseline = build_and_pay(session)['channels_after']
            with self.condition:
                self.update(
                    node_targets=targets_for(session),
                    command_previews=previews(targets_for(session)),
                )
            session.lncli_observer = journal
            journal.begin('initial_checks', None)
            initial = check_nodes(session, baseline)
            validate_snapshot(initial, INITIAL, require_node_info=True)
            # RPCs run before taking the lock, so state reads never wait on a node.
            versions = read_versions(session)
            with self.condition:
                self.update(versions=versions)
            journal.finish(INITIAL)
            snapshot, message = initial, READY_MESSAGE
            while True:
                with self.condition:
                    self.update(phase='ready', busy=False, snapshot=snapshot, message=message)
                    arrived = self.condition.wait_for(
                        lambda: self.pending is not None or self.stop_requested, self.pause_timeout
                    )
                    if not arrived or self.stop_requested:
                        self.idle_expired = not arrived
                        self.update(
                            phase='stopping',
                            busy=True,
                            message='Session idle limit reached; cleaning up.'
                            if not arrived
                            else 'Cleaning up owned nodes…',
                        )
                        break
                    action, pair = self.pending
                    self.pending = None
                journal.begin(action, snapshot['key'], pair)
                try:
                    snapshot = self.perform(session, baseline, action, pair)
                    validate_snapshot(snapshot, snapshot['key'], require_node_info=True)
                    journal.finish(snapshot['key'])
                    verified, message = True, READY_MESSAGE
                except RECOVERABLE:
                    # One unverified change should not end the session. Report what the
                    # nodes show now; never claim the requested change happened.
                    if not processes_alive(session):
                        raise
                    journal.mark('recheck', None)
                    snapshot = check_nodes(session, baseline)
                    validate_snapshot(snapshot, snapshot['key'], require_node_info=True)
                    journal.finish(snapshot['key'], failed=True)
                    verified, message = False, UNVERIFIED_MESSAGE
                with self.condition:
                    self.update(last_action={'action': action, 'pair': pair, 'verified': verified})
            return {
                'outcome': 'passed',
                'baseline_verified': True,
                'channels_and_balances_unchanged': True,
            }

        try:
            report = self.runner(
                aliases=NODES, scenario_id='network-foundations', exercise=exercise
            )
            if report['outcome'] != 'passed' or not all(report['checks'].values()):
                raise RuntimeError('Lifecycle not verified')
            with self.condition:
                self.update(
                    phase='complete',
                    busy=False,
                    cleanup=report['checks'],
                    message=(
                        'Session stopped after the idle limit. '
                        if self.idle_expired
                        else 'Session stopped. '
                    )
                    + 'Owned nodes, listeners and run data cleaned up.',
                )
        except LabNotStarted:
            journal.finish(None, failed=True)
            with self.condition:
                self.update(
                    phase='failed',
                    busy=False,
                    cleanup=None,
                    restart_allowed=True,
                    message=NOT_STARTED_MESSAGE,
                )
        except Exception:
            journal.finish(None, failed=True)
            checks, stopped = cleanup_receipt('network-foundations', started)
            with self.condition:
                self.update(
                    phase='failed',
                    busy=False,
                    cleanup=checks,
                    restart_allowed=stopped,
                    message=(
                        'Live activity failed. Owned nodes stopped and their listeners were released; '
                        'private run data is kept under .lab for diagnosis. You can start a new session.'
                        if stopped
                        else 'Live activity failed and cleanup is unconfirmed. Inspect private .lab records '
                        'and restart the server before starting again.'
                    ),
                )

    def cleanup_unconfirmed(self):
        return self.state['phase'] == 'failed' and not self.state['restart_allowed']

    def publish_commands(self, log):
        with self.condition:
            self.update(command_log=log)
