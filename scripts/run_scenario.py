#!/usr/bin/env python3
"""Run a named regtest exercise, or render its saved report without node access."""

import argparse
import json
import sys
from datetime import UTC, datetime

from check_baseline import PAYMENT_SAT
from common import cli_main, write_evidence
from lab_runtime import LAB, run_lab
from outbound_liquidity import LESSON, SCENARIO_ID, run_exercise
from peer_and_expiry import EXPIRY_LESSON, PEER_LESSON, run_disconnected, run_expired
from topology import NODES

SCENARIOS = {
    SCENARIO_ID: (LESSON, run_exercise),
    'disconnected-peer': (PEER_LESSON, run_disconnected),
    'expired-invoice': (EXPIRY_LESSON, run_expired),
}


def verify_scenario(scenario_id=SCENARIO_ID):
    if scenario_id not in SCENARIOS:
        raise ValueError('Unsupported scenario')
    exercise = SCENARIOS[scenario_id][1]
    report = {
        'schema_version': 1,
        'scenario_id': scenario_id,
        'checked_at_utc': datetime.now(UTC).isoformat(),
        'outcome': 'failed',
        'runs': [],
    }
    try:
        for index in range(2):
            print(
                f'{scenario_id}: exercise {index + 1}/2, fresh regtest environment',
                file=sys.stderr,
                flush=True,
            )
            run = run_lab(aliases=NODES, exercise=exercise, scenario_id=scenario_id)
            report['runs'].append(run)
        validate_report(report, require_passed=False)
        report['outcome'] = 'passed'
        return report
    finally:
        if LAB.is_dir() and not LAB.is_symlink():
            write_evidence(LAB / f'last-{scenario_id}.json', report)


def validate_report(report, *, require_passed=True, expected_scenario=None):
    scenario_id = report.get('scenario_id')
    if (
        report.get('schema_version') != 1
        or scenario_id not in SCENARIOS
        or (expected_scenario is not None and scenario_id != expected_scenario)
        or (require_passed and report.get('outcome') != 'passed')
        or len(report.get('runs', [])) != 2
    ):
        raise ValueError('Report is not a completed supported exercise')
    for run in report['runs']:
        if (
            run.get('outcome') != 'passed'
            or not all(run['checks'].values())
            or not all(
                run['checks'].get(key)
                for key in [
                    'local_listeners',
                    'owned_processes_stopped',
                    'clean_exit_codes',
                    'listeners_released',
                    'run_data_removed',
                ]
            )
            or run.get('scenario_id') != scenario_id
            or run['scenario'].get('scenario_id') != scenario_id
            or run['scenario'].get('network') != 'regtest'
            or run['scenario'].get('outcome') != 'passed'
        ):
            raise ValueError('Report has incomplete exercise or lifecycle evidence')
    first, second = report['runs']
    if (
        first['run_id'] == second['run_id']
        or first['scenario']['baseline']['node_identity_commitment']
        == second['scenario']['baseline']['node_identity_commitment']
    ):
        raise ValueError('Reset did not produce fresh identities and environment')


def render(report, mode, *, hint=0, answer=None):
    validate_report(report)
    if mode not in ('guided', 'exercise') or hint not in (0, 1, 2, 3):
        raise ValueError('Unsupported learning view')
    lesson = SCENARIOS[report['scenario_id']][0]
    if answer is not None and answer not in lesson['diagnoses']:
        raise ValueError('Diagnosis choice does not belong to this scenario')
    run = report['runs'][-1]
    scenario = run['scenario']
    lesson, failure = scenario['lesson'], scenario['failure']
    outbound = report['scenario_id'] == SCENARIO_ID
    title = 'Outbound Liquidity Exercise' if outbound else lesson['title']
    lines = [
        f'# {title}',
        '',
        '**Recorded regtest report — completed automated runs, not a live control panel.**',
        '',
        f'Learning mode: {mode}.',
        '',
        f'Versions: {run["versions"]["bitcoin"]}; LND {run["versions"]["alice"]}.',
        '',
        lesson['story'],
        '',
    ]
    if outbound:
        finding = scenario['diagnosis']
        lines += [
            'The healthy baseline paid Alice -> Router -> Bob. After moving test balance',
            'from Alice to Router, a new invoice could not be paid.',
            '',
        ]
    lines += ['| Evidence | Observation |', '| --- | --- |']
    if outbound:
        lines += [
            f'| Bob invoice amount | {finding["requested_payment_sat"]:,} sat |',
            f'| Alice local balance | {finding["sender_local_balance_sat"]:,} sat |',
            f'| Alice required reserve | {finding["sender_reserve_sat"]:,} sat |',
            '| Channel activity / pending HTLCs | All expected channels active; no pending HTLCs |',
            f'| Sender / receiver | {failure["sender_status"]} / {failure["receiver_state"]}, unpaid |',
            '| Invoice timing check | Fresh at the failed-payment check |',
            '',
            '**LND evidence:**',
            '',
            '```json',
            json.dumps(
                {
                    'source_rpc': failure['source_rpc'],
                    'payment_status': failure['sender_status'],
                    'failure_reason': failure['failure_reason'],
                },
                indent=2,
            ),
            '```',
            '',
            'This is a payment outcome reported by LND, not a connection/authentication RPC error.',
            '',
            'What limits this payment? What extra evidence would be needed outside this lab?',
            'Choose a repair that restores outbound balance, then describe how to verify it.',
            '',
        ]
    else:
        lines += [
            f'| Invoice amount | {PAYMENT_SAT:,} sat |',
            f'| Alice local balance before attempt | {scenario["preconditions"]["alice"][0]["local_balance_sat"]:,} sat |',
        ]
        if report['scenario_id'] == 'disconnected-peer':
            lines += [
                '| Alice peers | None before and after failed payment |',
                '| Alice -> Router channel | Stored, inactive; no pending HTLCs |',
                '| Router -> Bob channel | Active lab control |',
                '| Invoice | Fresh, OPEN, unpaid |',
                f'| Sender history | {failure["sender_status"]} / {failure["failure_reason"]} |',
                '',
                'The enum is a payment outcome from Lightning.ListPayments; it is not a complete diagnosis.',
                '',
            ]
        else:
            expiry_time = datetime.fromtimestamp(failure['invoice_expires_unix'], UTC).isoformat()
            attempt_time = datetime.fromtimestamp(failure['attempt_started_unix'], UTC).isoformat()
            lines += [
                '| Channels before/after submission | Expected topology active; no pending HTLCs |',
                f'| Invoice valid until (UTC) | {expiry_time} |',
                f'| Attempt started (UTC) | {attempt_time} |',
                f'| Receiver | {failure["receiver_state"]}, unpaid |',
                '| Sender payment record | Absent before and after submission |',
                f'| Submission RPC | {failure["source_rpc"]}, gRPC {failure["grpc_code"]} |',
                '',
                f'Sanitized application rejection: `{failure["sanitized_description"]}`.',
                '',
                'There is no stored PaymentFailureReason for this rejection. Missing history alone would not establish why it happened.',
                '',
            ]
        lines += [
            'Which explanation fits? Which evidence would be unavailable on an ordinary operator’s node?',
            '',
        ]
    lines += [f'- `{key}`: {choice["label"]}' for key, choice in lesson['diagnoses'].items()]
    lines += ['']
    if hint:
        lines += [f'**Hint {hint}:** {lesson["hints"][hint - 1]}', '']
    if answer:
        lines += [f'**Feedback:** {lesson["diagnoses"][answer]["feedback"]}', '']
    if mode == 'guided':
        lines += ['## Explanation and verified repair', '']
        if outbound:
            lines += [
                f'The reserve-only upper bound was **{finding["reserve_only_outbound_upper_bound_sat"]:,} sat**,',
                'below the invoice principal even before fees. This is an upper bound, not an exact spendable balance.',
                '',
                'In plain language: Alice has coins on her side of the channel, but she cannot send all of them. Some must remain as the channel reserve.',
                '',
                f'Router paid Alice **{scenario["repair"]["amount_sat"]:,} sat** on their existing test channel.',
                f'A fresh **{scenario["verification"]["amount_sat"]:,} sat** invoice then settled at Bob through Router.',
                'The original failed invoice remained open and unpaid; it was not resubmitted.',
                '',
                'Each complete run passed shutdown and owned-data removal; the exercise was rebuilt with fresh wallets.',
                '',
            ]
        elif report['scenario_id'] == 'disconnected-peer':
            lines += [
                'Alice’s only first hop was disconnected. Her stored balance did not disappear, but the inactive channel could not carry this payment.',
                '',
                'The controlled reconnect restored the same channel and unchanged balances. A new 10,000 sat invoice then settled Alice -> Router -> Bob.',
                '',
                'The original failed invoice remained OPEN and unpaid. A one-hour persistent-reconnect backoff kept the short experiment from silently repairing itself; the peer was checked before and after failure.',
                '',
            ]
        else:
            lines += [
                'The invoice validity window ended before submission. The pinned Router.SendPaymentV2 rejected it before persisting a payment, so there is no terminal payment enum to display.',
                '',
                'A new 10,000 sat invoice then settled Alice -> Router -> Bob without a balance repair or reconnect. The original invoice remained unpaid.',
                '',
            ]
        lines += [
            lesson['takeaway'],
            '',
            '**Try another question:** ' + lesson['transfer_question'],
            '',
        ]
        if not outbound:
            lines += [
                'Both fresh complete runs passed shutdown, listener release, and owned-data removal.',
                '',
            ]
        lines += ['## Limits', '', *[f'- {item}' for item in scenario['limitations']], '']
    elif outbound:
        lines += [
            'Answers are withheld in this view. Use `--replay --mode guided` to reveal the saved explanation without running nodes again.',
            '',
        ]
    else:
        lines += [
            'Use `--replay --mode guided` to reveal the saved explanation and repair without starting nodes again.',
            '',
        ]
    return '\n'.join(lines).rstrip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario', choices=list(SCENARIOS))
    parser.add_argument('--mode', choices=['guided', 'exercise'], default='guided')
    parser.add_argument(
        '--replay',
        action='store_true',
        help='Render the last saved report if complete; execute no RPCs',
    )
    parser.add_argument(
        '--hint',
        type=int,
        choices=[1, 2, 3],
        default=0,
        help='Reveal one optional hint from the recorded lesson',
    )
    parser.add_argument(
        '--answer',
        choices=sorted({key for lesson, _ in SCENARIOS.values() for key in lesson['diagnoses']}),
        help='Get feedback on a diagnosis; use with --replay to avoid rerunning the lab',
    )
    args = parser.parse_args()
    if args.answer and args.answer not in SCENARIOS[args.scenario][0]['diagnoses']:
        parser.error('--answer must belong to the selected scenario')
    if args.replay:
        report = json.loads((LAB / f'last-{args.scenario}.json').read_text())
    else:
        report = verify_scenario(args.scenario)
    validate_report(report, expected_scenario=args.scenario)
    output = render(report, args.mode, hint=args.hint, answer=args.answer)
    rendered = LAB / f'last-{args.scenario}-{args.mode}.md'
    if LAB.is_dir() and not LAB.is_symlink() and not rendered.is_symlink():
        rendered.write_text(output + '\n')
    print(output)


if __name__ == '__main__':
    cli_main(main, 'Exercise')
