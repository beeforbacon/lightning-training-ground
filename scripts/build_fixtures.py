#!/usr/bin/env python3
"""Build or verify offline observer inputs, with separate provenance and labels."""

import argparse
import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta

from lab_runtime import LAB, ROOT
from observer_evidence import stamp, validate_input
from run_scenario import validate_report

FIXTURES = ROOT / 'fixtures'


def encoded(data):
    return (json.dumps(data, indent=2) + '\n').encode()


def sha(data):
    return hashlib.sha256(encoded(data)).hexdigest()


def make_bundle(sources, provenance=None):
    """Pure construction: no RPCs, node access, hidden truth, or diagnostic rules."""
    inputs, catalog, expected = {}, [], {}

    def add(data, origin, source, conditions, unknowns, scope):
        data = copy.deepcopy(data)
        validate_input(data)
        case = f'case-{len(inputs) + 1:03d}'
        inputs[case] = data
        catalog.append({'id': case, 'origin': origin, 'source': source, 'input_sha256': sha(data)})
        expected[case] = {
            'conditions': conditions,
            'unknowns': unknowns,
            'scope': scope,
            'probability': None,
            'probability_reason': 'No calibrated causal model or representative evaluation dataset.',
        }
        return data

    healthy = add(
        sources['healthy'],
        'recorded_regtest',
        'reliability/healthy',
        ['stored_payment_succeeded'],
        ['original_request_settings', 'remote_balances'],
        'Recorded outcome; current channels do not guarantee the next payment.',
    )
    reserve = add(
        sources['outbound-liquidity'],
        'recorded_regtest',
        'outbound-liquidity',
        ['principal_exceeds_local_reserve_only_bound'],
        ['remote_balances', 'complete_historical_cause'],
        'Active settled first-hop snapshot after the failed attempt; reserve-only bound is not exact spendable balance.',
    )
    add(
        sources['disconnected-peer'],
        'recorded_regtest',
        'disconnected-peer',
        ['no_active_local_first_hop'],
        ['remote_balances', 'complete_historical_cause'],
        'At collection Alice has one stored inactive channel and no peers; this does not describe every public route.',
    )
    add(
        sources['expired-invoice'],
        'recorded_regtest',
        'expired-invoice',
        ['invoice_expired_at_submission', 'rpc_expiry_rejection', 'no_payment_in_bounded_history'],
        ['remote_balances'],
        'Captured request timing plus decoded invoice and allowlisted rejection; missing history alone is insufficient.',
    )

    def failed(data):
        value = copy.deepcopy(data)
        payment = value['evidence']['payment']['value']
        payment.update(
            status='FAILED', failure_reason='FAILURE_REASON_NO_ROUTE', fee_msat=0, attempts=[]
        )
        return value

    low_fee = failed(healthy)
    created = low_fee['evidence']['payment']['value']['created_unix']
    start = datetime.fromtimestamp(created, UTC)
    request = {
        'fee_limit_msat': 1000,
        'max_parts': 1,
        'timeout_seconds': 10,
        'started_at_utc': start.isoformat(),
        'finished_at_utc': start.isoformat(),
    }
    low_fee['evidence']['request'] = {
        'state': 'present',
        'at_utc': low_fee['captured_at_utc'],
        'value': request,
    }
    low_fee['evidence']['candidate_route'] = {
        'state': 'present',
        'at_utc': low_fee['captured_at_utc'],
        'value': {'amount_msat': 10_000_000, 'fee_msat': 2000},
    }
    add(
        low_fee,
        'synthetic',
        'reliability/healthy; replace outcome and supply hypothetical request/route',
        ['candidate_fee_exceeds_payer_budget'],
        ['other_routes', 'complete_historical_cause'],
        'One fixed candidate route is excluded; this is not proof every route is excluded.',
    )
    high_fee = copy.deepcopy(low_fee)
    high_fee['evidence']['request']['value']['fee_limit_msat'] = 3000
    add(
        high_fee,
        'synthetic',
        'case-005; raise hypothetical fee ceiling only',
        ['candidate_fee_within_payer_budget'],
        ['why_payment_failed', 'other_routes'],
        'For this fixed route a higher ceiling removes this exclusion; it does not guarantee payment success.',
    )
    unknown_fee = copy.deepcopy(low_fee)
    unknown_fee['evidence']['request'] = {'state': 'not_collected', 'at_utc': None, 'value': None}
    add(
        unknown_fee,
        'synthetic',
        'case-005; remove original request context',
        [],
        ['original_request_settings', 'fee_budget_exclusion'],
        'Unknown fee ceiling is not a zero ceiling.',
    )
    combined = copy.deepcopy(reserve)
    combined['evidence']['request']['value']['fee_limit_msat'] = 1000
    combined['evidence']['candidate_route'] = copy.deepcopy(low_fee['evidence']['candidate_route'])
    combined['evidence']['candidate_route']['at_utc'] = combined['captured_at_utc']
    add(
        combined,
        'synthetic',
        'outbound-liquidity; supply hypothetical budget and candidate quote',
        ['principal_exceeds_local_reserve_only_bound', 'candidate_fee_exceeds_payer_budget'],
        ['other_routes', 'complete_historical_cause'],
        'Overlapping constraints; conditions do not form mutually exclusive probabilities.',
    )
    ambiguous = failed(healthy)
    ambiguous['evidence']['payment']['value']['attempts'] = [
        {
            'status': 'FAILED',
            'failure_code': 'TEMPORARY_CHANNEL_FAILURE',
            'failure_source_index': 1,
            'hops': ['node_1', 'node_2'],
        }
    ]
    add(
        ambiguous,
        'synthetic',
        'reliability/healthy; replace outcome with hypothetical remote failure',
        ['temporary_channel_failure_reported'],
        ['remote_liquidity', 'remote_htlc_constraints', 'unique_remote_cause'],
        'A remote transient error does not uniquely identify liquidity; do not infer remote balances.',
    )
    stale = copy.deepcopy(reserve)
    stale['captured_at_utc'] = (
        datetime.fromisoformat(stale['captured_at_utc']) + timedelta(days=1)
    ).isoformat()
    add(
        stale,
        'synthetic',
        'outbound-liquidity; simulate delayed receipt by one day',
        ['old_observations'],
        ['current_channel_state'],
        'captured_at_utc is receipt/completion time; per-source times remain old. Do not present old state as current.',
    )
    add(
        sources['restricted'],
        'recorded_regtest',
        'reliability/restricted',
        ['collector_permission_denied'],
        ['channel_state', 'payment_outcome', 'invoice_context'],
        'GetInfo succeeds; unavailable reads do not establish unhealthy channels or payment failures.',
    )
    unavailable = copy.deepcopy(healthy)
    for key in ['peers', 'channels', 'payment', 'invoice']:
        unavailable['evidence'][key] = {
            'state': 'unavailable',
            'at_utc': unavailable['captured_at_utc'],
            'value': None,
        }
    add(
        unavailable,
        'synthetic',
        'reliability/healthy; simulate read failure after identity check',
        ['collector_reads_unavailable'],
        ['channel_state', 'payment_outcome'],
        'Collector failure is not evidence that a payment or channel failed.',
    )
    unsynced = copy.deepcopy(healthy)
    unsynced['evidence']['node']['value']['synced_to_chain'] = False
    add(
        unsynced,
        'synthetic',
        'reliability/healthy; change current chain-sync observation',
        ['node_not_synced_at_collection'],
        ['historical_sync_state', 'historical_payment_cause'],
        'Current unsynced state does not explain an earlier successful or failed attempt by itself.',
    )
    missing = failed(healthy)
    missing['evidence']['invoice'] = {'state': 'not_collected', 'at_utc': None, 'value': None}
    add(
        missing,
        'synthetic',
        'reliability/healthy; replace outcome and remove invoice/request',
        [],
        ['invoice_validity_at_attempt', 'original_request_settings', 'why_payment_failed'],
        'A generic failed payment with no invoice/request context cannot establish expiry or fee exclusion.',
    )
    return (
        inputs,
        {
            'schema_version': 1,
            'created_at_utc': stamp(),
            'source_runs': provenance or {},
            'cases': catalog,
        },
        expected,
    )


def load_sources():
    sources, provenance = {}, {}
    for scenario in ['outbound-liquidity', 'disconnected-peer', 'expired-invoice']:
        report = json.loads((LAB / f'last-{scenario}.json').read_text())
        validate_report(report, expected_scenario=scenario)
        sources[scenario] = report['runs'][-1]['scenario']['observer_input']
        provenance[scenario] = {
            'run_id': report['runs'][-1]['run_id'],
            'source_input_sha256': sha(sources[scenario]),
        }
    reliability = json.loads((LAB / 'last-reliability.json').read_text())
    if reliability.get('outcome') != 'passed' or len(reliability['runs']) != 2:
        raise ValueError('Completed reliability evidence is required')
    for run in reliability['runs']:
        if (
            run['outcome'] != 'passed'
            or not all(run['checks'].values())
            or not all(run['baseline']['checks'].values())
        ):
            raise ValueError('Incomplete reliability run')
    sources['healthy'] = reliability['runs'][-1]['baseline']['healthy_input']
    sources['restricted'] = reliability['runs'][-1]['baseline']['restricted_input']
    for key in ['healthy', 'restricted']:
        provenance[key] = {
            'run_id': reliability['runs'][-1]['run_id'],
            'source_input_sha256': sha(sources[key]),
        }
    return sources, provenance


def check_bundle(directory=FIXTURES):
    catalog = json.loads((directory / 'catalog.json').read_text())
    expected = json.loads((directory / 'expected.json').read_text())
    ids = [item['id'] for item in catalog['cases']]
    if (
        catalog['schema_version'] != 1
        or ids != [f'case-{i:03d}' for i in range(1, 15)]
        or set(ids) != set(expected)
        or {p.stem for p in (directory / 'observer').glob('*.json')} != set(ids)
    ):
        raise ValueError('Fixture catalog and expected cases disagree')
    for item in catalog['cases']:
        data = json.loads((directory / 'observer' / f'{item["id"]}.json').read_text())
        validate_input(data)
        if sha(data) != item['input_sha256'] or item['origin'] not in {
            'recorded_regtest',
            'synthetic',
        }:
            raise ValueError('Fixture provenance or content changed')
        if expected[item['id']]['probability'] is not None:
            raise ValueError('Fixture labels cannot claim calibrated probabilities')
    return len(ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--check',
        action='store_true',
        help='Validate committed bundle offline; no RPC or credentials',
    )
    args = parser.parse_args()
    if not args.check:
        # Construct and validate all cases before touching the committed bundle.
        inputs, catalog, expected = make_bundle(*load_sources())
        (FIXTURES / 'observer').mkdir(parents=True, exist_ok=True)
        for case, data in inputs.items():
            (FIXTURES / 'observer' / f'{case}.json').write_bytes(encoded(data))
        (FIXTURES / 'catalog.json').write_bytes(encoded(catalog))
        (FIXTURES / 'expected.json').write_bytes(encoded(expected))
    print(f'{check_bundle()} observer fixtures verified offline')


if __name__ == '__main__':
    main()
