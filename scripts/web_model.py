"""Small allowlisted presentation model shared by recorded and live adapters."""

import copy
import hashlib
import json
from pathlib import Path

from catalog import CATALOG
from run_scenario import validate_report

SCENARIO = 'outbound-liquidity'
SOURCES = {
    'outbound-liquidity': 'step-4-outbound-liquidity.json',
    'disconnected-peer': 'step-5-disconnected-peer.json',
    'expired-invoice': 'step-5-expired-invoice.json',
}
PHASES = ('baseline', 'failure', 'repaired', 'verified')
CHANNEL_FIELDS = (
    'peer',
    'active',
    'capacity_sat',
    'local_balance_sat',
    'remote_balance_sat',
    'local_reserve_sat',
    'unsettled_balance_sat',
    'pending_htlc_count',
)
PAYMENT_FIELDS = (
    'sender_status',
    'receiver_state',
    'amount_sat',
    'fee_msat',
    'receiver_paid_msat',
    'route',
    'source',
    'source_rpc',
    'observed_at_utc',
    'failure_reason',
    'invoice_fresh_at_check',
    'successful_htlc_count',
    'result_layer',
    'grpc_code',
    'sanitized_description',
    'sender_payment_record',
    'invoice_creation_unix',
    'invoice_expiry_seconds',
    'invoice_expires_unix',
    'attempt_started_unix',
    'invoice_expired_at_attempt',
)


def channels(snapshot):
    return {
        alias: [{key: item[key] for key in CHANNEL_FIELDS} for item in snapshot[alias]]
        for alias in ('alice', 'router', 'bob')
    }


def payment_path(snapshot):
    """Count each physical channel once, using both balances from one node view."""
    links = []
    for left, right in [('alice', 'router'), ('router', 'bob')]:
        matches = [channel for channel in snapshot[left] if channel['peer'] == right]
        if len(matches) != 1:
            raise ValueError('Payment path requires one channel per named pair')
        channel = matches[0]
        keys = ('capacity_sat', 'local_balance_sat', 'remote_balance_sat')
        if any(type(channel.get(key)) is not int or channel[key] < 0 for key in keys):
            raise ValueError(
                'Path capacity and both side balances must be known nonnegative integers'
            )
        capacity, local, remote = (channel[key] for key in keys)
        if capacity == 0 or local + remote > capacity:
            raise ValueError('Path balances exceed channel capacity')
        links.append(
            {
                'left': left,
                'right': right,
                'capacity_sat': capacity,
                'left_balance_sat': local,
                'right_balance_sat': remote,
                'other_allocation_sat': capacity - local - remote,
                'source_node': left,
                'active': channel['active'],
            }
        )
    return {
        'channel_count': len(links),
        'forwarding_node_count': 1,
        'total_capacity_sat': sum(link['capacity_sat'] for link in links),
        'links': links,
    }


def presentation(phase, evidence, *, scenario_id):
    """No raw observer payload, invoice, payment hash, credential or node identity."""
    if scenario_id not in CATALOG:
        raise ValueError('Unsupported scenario')
    if phase not in PHASES:
        raise ValueError('Unsupported presentation phase')
    snapshot_key = {
        'baseline': None,
        'failure': 'channels_after_failure',
        'repaired': 'repaired_channels',
        'verified': 'final_channels',
    }[phase]
    snapshot = (
        evidence['baseline']['channels_after']
        if phase == 'baseline'
        else evidence.get(snapshot_key, evidence.get('channels_after_failure'))
    )
    payment = (
        evidence['baseline']['payment']
        if phase == 'baseline'
        else evidence[
            {'failure': 'failure', 'repaired': 'repair', 'verified': 'verification'}[phase]
        ]
    )
    observed = evidence.get('observation_times_utc', {}).get(
        {
            'baseline': 'preconditions',
            'failure': 'channels_after_failure',
            'repaired': 'repaired_channels',
            'verified': 'final_channels',
        }[phase]
    )
    if observed is None and phase == 'failure':
        observed = evidence['failure'].get('observed_at_utc')
    return {
        'schema_version': 1,
        'scenario_id': scenario_id,
        'phase': phase,
        'network': 'regtest',
        'observed_at_utc': observed,
        'channels': channels(snapshot),
        'payment_path': payment_path(snapshot),
        'repair': {
            key: copy.deepcopy(evidence.get('repair', {})[key])
            for key in (
                'action',
                'amount_sat',
                'invoice_created',
                'invoice_creation_unix',
                'invoice_expiry_seconds',
            )
            if key in evidence.get('repair', {})
        }
        if phase == 'repaired'
        else None,
        'snapshot_reused': phase == 'repaired' and snapshot_key not in evidence,
        'payment': {key: copy.deepcopy(payment[key]) for key in PAYMENT_FIELDS if key in payment},
        'visibility': 'Known lab ground truth: sequential observations from each disposable node. Remote balances are not generally public.',
        # Name only the sources this stage actually used.
        'source': 'ListChannels'
        + (
            f'; {payment.get("source") or payment["source_rpc"]}'
            if payment.get('source') or payment.get('source_rpc')
            else ''
        ),
    }


def build_recording(root, scenario_id=SCENARIO):
    source = root / 'docs/verification' / SOURCES[scenario_id]
    raw = source.read_bytes()
    report = json.loads(raw)
    validate_report(report, expected_scenario=scenario_id)
    run = report['runs'][-1]
    return {
        'schema_version': 1,
        'scenario_id': scenario_id,
        'ui': {key: value for key, value in CATALOG[scenario_id].items() if key != 'lesson'},
        'provenance': {
            'kind': 'recorded_regtest',
            'source': str(source.relative_to(root)),
            'source_sha256': hashlib.sha256(raw).hexdigest(),
            'run_id': run['run_id'],
            'captured_at_utc': run['checked_at_utc'],
            'producing_revision': None,
            'revision_note': 'The original report did not record its producing Git revision.',
            'versions': run['versions'],
            'lifecycle_checks': run['checks'],
        },
        'lesson': CATALOG[scenario_id]['lesson'],
        'stages': {
            phase: presentation(phase, run['scenario'], scenario_id=scenario_id) for phase in PHASES
        },
    }


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    for scenario_id in CATALOG:
        target = root / 'web/recordings' / (scenario_id + '.json')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(build_recording(root, scenario_id), indent=2) + '\n')
        print(target)
