#!/usr/bin/env python3
"""Fresh real HTTP-controlled lifecycle for every supported dashboard scenario."""

import json
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError

from catalog import CATALOG
from common import RequirementFailed, cli_main, require, write_json_atomic
from live_api import LiveApi, serving

ROOT = Path(__file__).resolve().parents[1]


def check():
    resources = ExitStack()
    server = resources.enter_context(serving())
    api = LiveApi(server, '/api')
    report = {
        'schema_version': 1,
        'checked_at_utc': datetime.now(UTC).isoformat(),
        'scope': 'Actual loopback HTTP controls; three fresh disposable regtest lifecycles',
        'outcome': 'failed',
        'runs': [],
    }

    get = api.get

    def post(action, scenario, state=None):
        return api.post(api.envelope(action, state, scenario_id=scenario))

    def wait(phase):
        return api.wait(
            phase,
            stop_phases=('failed', 'stopped'),
            poll=0.1,
            timeout_message='Dashboard phase deadline exceeded',
        )

    try:
        for scenario in CATALOG:
            print('Checking live API: ' + scenario, flush=True)
            post('select', scenario)
            start = post('start', scenario)
            baseline = wait('baseline')
            require(
                get()['operation_id'] == start['operation_id'],
                "get()['operation_id'] == start['operation_id']",
            )
            try:
                post('select', next(key for key in CATALOG if key != scenario))
            except HTTPError as exc:
                require(exc.code == 409, 'exc.code == 409')
            else:
                raise RequirementFailed('Scenario changed during live operation')
            post('induce', scenario)
            failure = wait('failure')
            observed = failure['stages']['failure']
            require(observed['scenario_id'] == scenario, "observed['scenario_id'] == scenario")
            if scenario == 'expired-invoice':
                require(
                    observed['payment']['sender_payment_record'] == 'absent',
                    "observed['payment']['sender_payment_record'] == 'absent'",
                )
                require(
                    observed['payment']['failure_reason'] is None,
                    "observed['payment']['failure_reason'] is None",
                )
                require(
                    (
                        observed['payment']['attempt_started_unix']
                        > observed['payment']['invoice_expires_unix']
                    ),
                    "observed['payment']['attempt_started_unix'] > observed['payment']['invoice_expires_unix']",
                )
            elif scenario == 'disconnected-peer':
                require(
                    not observed['channels']['alice'][0]['active'],
                    "not observed['channels']['alice'][0]['active']",
                )
                require(
                    (
                        observed['channels']['alice'][0]['local_balance_sat']
                        == baseline['stages']['baseline']['channels']['alice'][0][
                            'local_balance_sat'
                        ]
                    ),
                    "observed['channels']['alice'][0]['local_balance_sat'] == baseline['stages']['baseline']['channels']['alice'][0]['local_balance_sat']",
                )
            else:
                alice = observed['channels']['alice'][0]
                require(
                    alice['local_balance_sat'] - alice['local_reserve_sat'] < 10_000,
                    "alice['local_balance_sat'] - alice['local_reserve_sat'] < 10_000",
                )
            post('repair', scenario)
            repaired = wait('repaired')
            if scenario == 'expired-invoice':
                require(
                    repaired['stages']['repaired']['repair']['invoice_created'] is True,
                    "repaired['stages']['repaired']['repair']['invoice_created'] is True",
                )
                require(
                    not repaired['stages']['repaired']['payment'].get('sender_status'),
                    "not repaired['stages']['repaired']['payment'].get('sender_status')",
                )
            post('verify', scenario)
            verified = wait('verified')
            require(
                verified['stages']['verified']['payment']['sender_status'] == 'SUCCEEDED',
                "verified['stages']['verified']['payment']['sender_status'] == 'SUCCEEDED'",
            )
            require(
                verified['stages']['verified']['payment']['receiver_state'] == 'SETTLED',
                "verified['stages']['verified']['payment']['receiver_state'] == 'SETTLED'",
            )
            post('reset', scenario)
            complete = wait('complete')
            require(all(complete['cleanup'].values()), "all(complete['cleanup'].values())")
            raw = json.loads((ROOT / '.lab' / f'last-{scenario}-run.json').read_text())
            report['runs'].append(
                {
                    'scenario_id': scenario,
                    'run_id': raw['run_id'],
                    'versions': raw['versions'],
                    'checks': raw['checks'],
                    'timings_seconds': raw['timings_seconds'],
                    'assertions': {
                        'scenario_switch_blocked_while_active': True,
                        'read_only_state_recovery': True,
                        'failure_semantics': True,
                        'repair_phase': True,
                        'fresh_settlement': True,
                        'reset_cleanup': True,
                    },
                }
            )
        require(
            len({r['run_id'] for r in report['runs']}) == len(CATALOG),
            "len({r['run_id'] for r in report['runs']}) == len(CATALOG)",
        )
        report['outcome'] = 'passed'
        return report
    finally:
        resources.close()
        # A failed capture must not overwrite the last good published evidence.
        target = (
            ROOT / 'docs/verification/step-8-api.json'
            if report['outcome'] == 'passed'
            else ROOT / '.lab/last-dashboard-api.failed.json'
        )
        if target.parent.is_dir():
            write_json_atomic(target, report)


def main():
    print('Dashboard API checks: ' + check()['outcome'], flush=True)


if __name__ == '__main__':
    cli_main(main, 'Dashboard API check')
