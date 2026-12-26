"""Observed lncli calls for the foundations lesson, with explicit output projections."""

import copy
import json
import secrets
import shlex
from datetime import UTC, datetime

from topology import NODES, PAIRS

METHODS = ('listpeers', 'listchannels', 'connect', 'disconnect', 'getinfo')
# Where an entry sits in an operation: confirm current peers before a change, make
# the change, check convergence in numbered passes, read other information, or
# re-check the nodes after a change that could not be verified.
STEPS = ('precheck', 'change', 'check', 'info', 'recheck')
# Fixed, non-private convergence notes. Any other exception text is not published.
PASS_NOTES = (
    'Peer observations have not converged',
    'Channel activity has not converged with connectivity',
    'Waiting for the requested connection state',
    'LND summary counts have not converged',
    'RPC not ready or request rejected',
)


def placeholder(alias, kind):
    """Shell-safe stand-in, e.g. `$BOB_PUBKEY`; a learner can export it and paste the command."""
    return f'${alias.upper()}_{kind}'


def targets_for(session):
    return {
        alias: {
            'pubkey': session.nodes[alias].pubkey,
            'peer_address': f'127.0.0.1:{session.nodes[alias].peer_port}',
        }
        for alias in NODES
    }


def previews(targets=None):
    if targets is None:
        # Quote-free sentinels plus the same substitution used for recorded traces,
        # so a template and a recorded command always have one identical form.
        sentinels = {
            alias: {
                'pubkey': f'SENTINEL{alias.upper()}PUBKEY',
                'peer_address': f'127.0.0.1:SENTINEL{alias.upper()}PORT',
            }
            for alias in NODES
        }
        return public_log(previews(sentinels), sentinels)
    result = {}
    for pair, (left, right) in PAIRS.items():
        target = targets[right]
        result[pair] = {
            'connect': {
                'node': left,
                'command': display(['connect', target['pubkey'] + '@' + target['peer_address']]),
            },
            'disconnect': {'node': left, 'command': display(['disconnect', target['pubkey']])},
        }
    return result


def display(args):
    return shlex.join(['lncli', '--network=regtest', *args])


def selected_output(method, result):
    if method == 'listpeers':
        return {
            'peers': [
                {key: peer[key] for key in ('pub_key',) if key in peer} for peer in result['peers']
            ]
        }
    if method == 'listchannels':
        # commit_fee and commitment_type let learners account for capacity that is
        # in neither side's balance (commitment fee and, for anchor channels, anchors).
        fields = (
            'remote_pubkey',
            'active',
            'capacity',
            'local_balance',
            'remote_balance',
            'commit_fee',
            'commitment_type',
        )
        return {
            'channels': [
                {key: channel[key] for key in fields if key in channel}
                for channel in result['channels']
            ]
        }
    if method == 'getinfo':
        fields = (
            'alias',
            'version',
            'num_peers',
            'num_active_channels',
            'num_inactive_channels',
            'chains',
        )
        return {key: result[key] for key in fields if key in result}
    # connect uses lncli's text mode; preserve its returned response, including an empty response.
    if isinstance(result, str):
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return result
    return result


def public_log(log, targets):
    """Only disposable identities/peer ports change; field names and observed values remain."""
    replacements = []
    for alias, target in targets.items():
        replacements += [
            (target['pubkey'], placeholder(alias, 'PUBKEY')),
            (target['peer_address'], '127.0.0.1:' + placeholder(alias, 'PEER_PORT')),
        ]
    # Longest first, so 127.0.0.1:4000 cannot rewrite part of 127.0.0.1:40001.
    replacements.sort(key=lambda item: len(item[0]), reverse=True)

    def clean(value):
        if isinstance(value, str):
            for source, replacement in replacements:
                value = value.replace(source, replacement)
            return value
        if isinstance(value, list):
            return [clean(item) for item in value]
        if isinstance(value, dict):
            return {key: clean(item) for key, item in value.items()}
        return value

    return clean(log)


def validate_log(log, action, before, after):
    if (
        log.get('action') != action
        or log.get('from_key') != before
        or log.get('to_key') != after
        or log.get('state') != 'complete'
        or log.get('omitted_count') != 0
        or not log.get('entries')
    ):
        raise ValueError('Missing or incomplete recorded command sequence')
    passes = log.get('passes')
    if (
        not isinstance(passes, list)
        or not passes
        or [item.get('number') for item in passes] != list(range(1, len(passes) + 1))
        or any(type(item.get('converged')) is not bool for item in passes)
        or not passes[-1]['converged']
    ):
        raise ValueError('Recorded checks must end with a converged pass')
    numbers = {item['number'] for item in passes}
    for entry in log['entries']:
        args = shlex.split(entry['command'])
        if (
            entry['node'] not in NODES
            or args[:2] != ['lncli', '--network=regtest']
            or len(args) < 3
            or args[2] not in METHODS
            or entry['outcome'] != 'returned'
            or not entry.get('observed_at_utc')
            or entry.get('output_scope') not in ('selected_json_fields', 'cli_response')
            or entry.get('step') not in STEPS
            or entry['step'] == 'recheck'
            or (entry['step'] == 'check') != (entry.get('pass') in numbers)
        ):
            raise ValueError('Unsupported command evidence')


class CommandJournal:
    def __init__(self, publish, limit=128):
        self.publish, self.limit, self.log = publish, limit, None
        self.step, self.section, self.pass_number = 'info', None, None

    def begin(self, action, before, pair=None):
        self.log = {
            'id': secrets.token_hex(8),
            'action': action,
            'pair': pair,
            'from_key': before,
            'to_key': None,
            'state': 'running',
            'entries': [],
            'passes': [],
            'omitted_count': 0,
        }
        self.step, self.section, self.pass_number = 'info', None, None
        self.publish(copy.deepcopy(self.log))

    def mark(self, step, section=...):
        """Label following calls outside passes; a section names the pair being changed."""
        if step not in STEPS:
            raise ValueError('Unsupported trace step')
        self.step = step
        if section is not ...:
            self.section = section

    def start_pass(self):
        if self.log is None:
            return
        if self.pass_number is not None:
            self.end_pass(False)
        self.pass_number = len(self.log['passes']) + 1

    def end_pass(self, converged, note=None):
        if self.log is None or self.pass_number is None:
            return
        self.log['passes'].append(
            {
                'number': self.pass_number,
                'section': self.section,
                'converged': bool(converged),
                'note': None
                if converged
                else (note if note in PASS_NOTES else 'Not yet converged'),
            }
        )
        self.pass_number = None
        self.publish(copy.deepcopy(self.log))

    def __call__(self, node, args, result, returned):
        if self.log is None:
            return
        if node not in NODES or not args or args[0] not in METHODS:
            raise ValueError('Unsupported command in foundations journal')
        if len(self.log['entries']) < self.limit:
            if self.pass_number is not None:
                step = 'recheck' if self.step == 'recheck' else 'check'
            else:
                step = 'info' if self.step in ('check', 'recheck') else self.step
            self.log['entries'].append(
                {
                    'node': node,
                    'command': display(args),
                    'outcome': 'returned' if returned else 'failed_or_unknown',
                    'output': selected_output(args[0], result) if returned else None,
                    'output_scope': 'selected_json_fields'
                    if args[0] in ('listpeers', 'listchannels', 'getinfo')
                    else 'cli_response',
                    'step': step,
                    'section': self.section,
                    'pass': self.pass_number,
                    'observed_at_utc': datetime.now(UTC).isoformat(),
                }
            )
        else:
            self.log['omitted_count'] += 1
        self.publish(copy.deepcopy(self.log))

    def finish(self, after, failed=False):
        """Close the running trace once; a finished trace is never rewritten."""
        if self.log is not None and self.log['state'] == 'running':
            if self.pass_number is not None:
                self.end_pass(False)
            self.log.update(to_key=after, state='failed' if failed else 'complete')
            self.publish(copy.deepcopy(self.log))
