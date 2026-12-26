#!/usr/bin/env python3
"""Capture each selectable connection transition and its real lncli trace."""

import json
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError

from command_trace import public_log, validate_log
from common import RequirementFailed, cli_main, require, write_json_atomic
from foundations import COMMAND_SCHEMA_VERSION, PAIRS, build_recording, validate_snapshot
from live_api import LiveApi, serving

ROOT = Path(__file__).resolve().parents[1]


def check():
    resources = ExitStack()
    server = resources.enter_context(serving())
    api = LiveApi(server, '/api/foundations')
    failure_lab = LiveApi(server, '/api')
    report = {
        'schema_version': 1,
        'command_schema_version': COMMAND_SCHEMA_VERSION,
        'checked_at_utc': datetime.now(UTC).isoformat(),
        'scope': '24 directed connection transitions and reset/inspect in all eight states; actual HTTP-controlled lncli traces with check passes and GetInfo summaries',
        'outcome': 'failed',
        'snapshots': {},
        'transitions': {},
        'reset_examples': {},
        'inspect_examples': {},
        'assertions': {},
    }

    get, post = api.get, api.post

    def envelope(action, pair=None):
        return api.envelope(action, **({'pair': pair} if pair else {}))

    def wait(phase='ready'):
        state = api.wait(
            phase,
            stop_phases=('failed',),
            poll=0.05,
            timeout_message='Command verification deadline exceeded',
        )
        # Evidence must come from verified actions; an unverified change is not recorded.
        require(
            phase != 'ready' or state['last_action'] is None or state['last_action']['verified'],
            'Recorded a ready state whose last action was not verified',
        )
        return state

    def exported(state):
        # The trace carries the observation it produced, so replay never pairs a
        # trace with a snapshot from a different visit to the same state.
        trace = public_log(
            {**state['command_log'], 'result_snapshot': state['snapshot']}, state['node_targets']
        )
        serialized = json.dumps(trace)
        for target in state['node_targets'].values():
            require(
                target['pubkey'] not in serialized and target['peer_address'] not in serialized,
                "target['pubkey'] not in serialized and target['peer_address'] not in serialized",
            )
        require(
            '--macaroonpath' not in serialized and '--lnddir' not in serialized,
            "'--macaroonpath' not in serialized and '--lnddir' not in serialized",
        )
        return trace

    def transition(after):
        before = get()['snapshot']['key']
        changed = [i for i in range(3) if before[i] != after[i]]
        require(len(changed) == 1, 'len(changed) == 1')
        index = changed[0]
        action, pair = ('connect' if after[index] == '1' else 'disconnect'), list(PAIRS)[index]
        body = envelope(action, pair)
        post(body)
        state = wait()
        validate_snapshot(state['snapshot'], after, require_node_info=True)
        trace = exported(state)
        validate_log(trace, action, before, after)
        mutations = [
            entry for entry in state['command_log']['entries'] if entry['step'] == 'change'
        ]
        require(len(mutations) == 1, 'len(mutations) == 1')
        preview = state['command_previews'][pair][action]
        require(
            (
                mutations[0]['command'] == preview['command']
                and mutations[0]['node'] == preview['node']
            ),
            "mutations[0]['command'] == preview['command'] and mutations[0]['node'] == preview['node']",
        )
        require(
            post(body)['command_log']['id'] == state['command_log']['id'],
            "post(body)['command_log']['id'] == state['command_log']['id']",
        )
        require(
            post(body)['revision'] == state['revision'],
            "post(body)['revision'] == state['revision']",
        )
        report['snapshots'][after] = state['snapshot']
        report['transitions'][before + '>' + after] = trace
        return state

    def drive_to(key):
        for index in range(3):
            before = get()['snapshot']['key']
            if before[index] != key[index]:
                transition(before[:index] + key[index] + before[index + 1 :])

    try:
        start = envelope('start')
        first = post(start)
        require(
            post(start)['operation_id'] == first['operation_id'],
            "post(start)['operation_id'] == first['operation_id']",
        )
        current = wait()
        report['versions'] = current['versions']
        validate_snapshot(current['snapshot'], '110', require_node_info=True)
        report['snapshots']['110'] = current['snapshot']
        report['initial_checks'] = exported(current)
        report['command_previews'] = public_log(
            current['command_previews'], current['node_targets']
        )
        require(
            get()['command_log']['id'] == current['command_log']['id'],
            "get()['command_log']['id'] == current['command_log']['id']",
        )
        try:
            failure_lab.post(failure_lab.envelope('start'))
        except HTTPError as exc:
            require(exc.code == 409, 'exc.code == 409')
        else:
            raise RequirementFailed('Overlapping live lab accepted')
        # Euler circuit visits each directed edge of the 3-bit cube once.
        adjacency = {f'{n:03b}': [f'{n ^ (1 << bit):03b}' for bit in range(3)] for n in range(8)}
        stack, circuit = ['110'], []
        while stack:
            if adjacency[stack[-1]]:
                stack.append(adjacency[stack[-1]].pop())
            else:
                circuit.append(stack.pop())
        for key in list(reversed(circuit))[1:]:
            transition(key)
            print('Observed directed connection transition to ' + key, flush=True)
        require(len(report['transitions']) == 24, "len(report['transitions']) == 24")
        for number in range(8):
            key = f'{number:03b}'
            drive_to(key)
            post(envelope('inspect'))
            state = wait()
            validate_snapshot(state['snapshot'], key, require_node_info=True)
            report['inspect_examples'][key] = exported(state)
            validate_log(report['inspect_examples'][key], 'inspect', key, key)
            post(envelope('reset'))
            state = wait()
            validate_snapshot(state['snapshot'], '110', require_node_info=True)
            report['reset_examples'][key] = exported(state)
            validate_log(report['reset_examples'][key], 'reset', key, '110')
            print('Observed reset and inspection from ' + key, flush=True)
        post(envelope('stop'))
        complete = wait('complete')
        require(
            complete['cleanup'] and all(complete['cleanup'].values()),
            "complete['cleanup'] and all(complete['cleanup'].values())",
        )
        receipt = json.loads((ROOT / '.lab/last-network-foundations-run.json').read_text())
        report.update(
            run_id=receipt['run_id'],
            checks=receipt['checks'],
            timings_seconds=receipt['timings_seconds'],
        )
        report['assertions'] = {
            name: True
            for name in (
                'all_24_actual_directed_transitions',
                'reset_and_inspect_from_all_eight_states',
                'preview_equals_executed_subcommand_and_arguments',
                'mutation_retries_do_not_repeat',
                'read_only_trace_recovery',
                'recordings_replace_all_owned_node_identities_and_peer_ports',
                'connection_profiles_excluded',
                'cross_activity_start_blocked',
                'owned_lifecycle_cleanup',
                'every_check_pass_labeled_and_last_pass_converged',
                'getinfo_summaries_agree_with_peers_and_channels',
                'each_trace_carries_its_own_result_snapshot',
                'recorded_previews_equal_recorded_invocations',
            )
        }
        report['outcome'] = 'passed'
    finally:
        resources.close()
        # A failed capture must not overwrite the last good published evidence.
        target = (
            ROOT / 'docs/verification/foundations-commands-api.json'
            if report['outcome'] == 'passed'
            else ROOT / '.lab/last-foundations-commands.failed.json'
        )
        if target.parent.is_dir():
            write_json_atomic(target, report)
    write_json_atomic(ROOT / 'web/recordings/network-foundations.json', build_recording(ROOT))
    return report


def main():
    print('Foundations command verification: ' + check()['outcome'])


if __name__ == '__main__':
    cli_main(main, 'Foundations command capture')
