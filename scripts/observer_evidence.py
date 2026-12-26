"""Capture allowlisted sender evidence from disposable regtest read-only RPCs.

This is a lab fixture exporter, not the operational Support Inspector. No
receiver RPC, mutation, probe, raw invoice, key, hash, address, or stderr is
exported. Sequential observations are not an atomic incident snapshot.
"""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from lab_runtime import run_command


def stamp():
    return datetime.now(UTC).isoformat()


def readonly_command(node, *, restricted=False):
    name = 'inspector-info-only.macaroon' if restricted else 'readonly.macaroon'
    if sum(arg.startswith('--macaroonpath=') for arg in node.command) != 1:
        # Without exactly one path to swap, lncli would fall back to the admin macaroon.
        raise ValueError('Node command must name exactly one macaroon path')
    return [
        f'--macaroonpath={Path(arg.split("=", 1)[1]).with_name(name)}'
        if arg.startswith('--macaroonpath=')
        else arg
        for arg in node.command
    ]


def capture_sender(
    session, *, payment_hash=None, invoice=None, request=None, submission=None, restricted=False
):
    command = readonly_command(session.nodes['alice'], restricted=restricted)
    evidence = {}

    def read(key, args):
        try:
            result = run_command(command + args, timeout=5)
        except RuntimeError:
            evidence[key] = {'state': 'unavailable', 'at_utc': stamp(), 'value': None}
            return None
        if result.returncode:
            # The pinned macaroon interceptor can wrap a permission rejection
            # in gRPC Unknown. Accept only the narrow permission description,
            # never a generic nonzero exit or an unavailable transport.
            denied = re.search(
                r'code = PermissionDenied\b|desc = permission denied\b', result.stderr
            )
            evidence[key] = {
                'state': 'permission_denied' if denied else 'unavailable',
                'at_utc': stamp(),
                'value': None,
            }
            return None
        value = json.loads(result.stdout)
        evidence[key] = {'state': 'present', 'at_utc': stamp(), 'value': None}
        return value

    # Verify the network before any further read. Capture cannot redirect the
    # harness to a production endpoint; its command comes from this run's Node.
    info = read('node', ['getinfo'])
    if info is None or info.get('chains') != [{'chain': 'bitcoin', 'network': 'regtest'}]:
        raise ValueError('Sender fixture capture requires verified regtest identity')
    identities = {info['identity_pubkey']: 'node_0'}

    def node_id(key):
        if key not in identities:
            identities[key] = f'node_{len(identities)}'
        return identities[key]

    evidence['node']['value'] = {
        'id': 'node_0',
        'version': info['version'].split()[0],
        'synced_to_chain': info['synced_to_chain'],
    }
    peer_data = read('peers', ['listpeers'])
    if peer_data is not None:
        evidence['peers']['value'] = [node_id(item['pub_key']) for item in peer_data['peers']]
    channel_data = read('channels', ['listchannels'])
    if channel_data is not None:
        evidence['channels']['value'] = [
            {
                'id': f'channel_{index}',
                'peer_id': node_id(item['remote_pubkey']),
                'active': item['active'],
                'capacity_sat': int(item['capacity']),
                'local_balance_sat': int(item['local_balance']),
                'local_reserve_sat': int(item['local_constraints']['chan_reserve_sat']),
                'pending_htlc_count': len(item['pending_htlcs']),
                'unsettled_balance_sat': int(item['unsettled_balance']),
            }
            for index, item in enumerate(channel_data['channels'])
        ]
    payments = read('payment', ['listpayments', '--include_incomplete', '--max_payments=20'])
    if payments is not None:
        items = payments['payments']
        matches = (
            [item for item in items if item['payment_hash'] == payment_hash]
            if payment_hash is not None
            else items
        )
        if len(matches) > 1:
            raise ValueError('Sender fixture needs one unambiguous selected payment')
        if not matches:
            evidence['payment']['state'] = 'absent_in_window'
        else:
            item = matches[0]
            payment_hash = item['payment_hash']
            evidence['payment']['value'] = {
                'status': item['status'],
                'amount_msat': int(item['value_msat']),
                'fee_msat': int(item['fee_msat']),
                'failure_reason': item['failure_reason'],
                'created_unix': int(item['creation_time_ns']) // 1_000_000_000,
                'attempts': [
                    {
                        'status': attempt['status'],
                        'failure_code': (attempt.get('failure') or {}).get('code'),
                        'failure_source_index': (attempt.get('failure') or {}).get(
                            'failure_source_index'
                        ),
                        'hops': [
                            node_id(hop['pub_key'])
                            for hop in attempt.get('route', {}).get('hops', [])
                        ],
                    }
                    for attempt in item['htlcs']
                ],
            }
            if invoice is None:
                invoice = item.get('payment_request') or None
    if invoice is not None:
        decoded = read('invoice', ['decodepayreq', invoice])
        if decoded is not None:
            if payment_hash is not None and decoded['payment_hash'] != payment_hash:
                raise ValueError('Decoded invoice does not match the selected payment')
            evidence['invoice']['value'] = {
                'amount_msat': int(decoded['num_msat']),
                'created_unix': int(decoded['timestamp']),
                'expiry_seconds': int(decoded['expiry']),
                'destination_id': node_id(decoded['destination']),
            }
    for key, value in [('request', request), ('submission', submission), ('candidate_route', None)]:
        evidence[key] = {
            'state': 'present' if value is not None else 'not_collected',
            'at_utc': stamp() if value is not None else None,
            'value': value,
        }
    evidence.setdefault('invoice', {'state': 'not_collected', 'at_utc': None, 'value': None})
    result = {
        'schema_version': 1,
        'network': 'regtest',
        'observer_id': 'node_0',
        'captured_at_utc': stamp(),
        'payment_history_limit': 20,
        'evidence': evidence,
    }
    validate_input(result)
    return result


# Exact nested allowlists make newly introduced raw RPC fields fail closed.
# None denotes an explicit unknown; it is never converted to numeric zero.
NODE = re.compile(r'node_[0-9]+')
CHANNEL = re.compile(r'channel_[0-9]+')
ENUM = re.compile(r'[A-Z][A-Z0-9_]*')
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.]+)?')
SCHEMAS = {
    'node': {'id': NODE, 'version': VERSION, 'synced_to_chain': bool},
    'peers': [NODE],
    'channels': [
        {
            'id': CHANNEL,
            'peer_id': NODE,
            'active': bool,
            'capacity_sat': int,
            'local_balance_sat': int,
            'local_reserve_sat': int,
            'pending_htlc_count': int,
            'unsettled_balance_sat': int,
        }
    ],
    'payment': {
        'status': {'SUCCEEDED', 'FAILED', 'IN_FLIGHT', 'INITIATED', 'UNKNOWN'},
        'amount_msat': int,
        'fee_msat': int,
        'failure_reason': ENUM,
        'created_unix': int,
        'attempts': [
            {
                'status': {'SUCCEEDED', 'FAILED', 'IN_FLIGHT'},
                'failure_code': (ENUM,),
                'failure_source_index': (int,),
                'hops': [NODE],
            }
        ],
    },
    'invoice': {
        'amount_msat': int,
        'created_unix': int,
        'expiry_seconds': int,
        'destination_id': NODE,
    },
    'request': {
        'fee_limit_msat': int,
        'max_parts': int,
        'timeout_seconds': int,
        'started_at_utc': 'utc',
        'finished_at_utc': 'utc',
    },
    'submission': {
        'source_rpc': {'Router.SendPaymentV2'},
        'grpc_code': {'Unknown'},
        'sanitized_description': {'invoice expired.'},
    },
    'candidate_route': {'amount_msat': int, 'fee_msat': int},
}


def validate_value(value, schema):
    if isinstance(schema, tuple):
        if value is not None:
            validate_value(value, schema[0])
    elif isinstance(schema, dict):
        if not isinstance(value, dict) or value.keys() != schema.keys():
            raise ValueError('Unexpected evidence fields')
        for key, spec in schema.items():
            validate_value(value[key], spec)
    elif isinstance(schema, list):
        if not isinstance(value, list):
            raise ValueError('Expected evidence list')
        for item in value:
            validate_value(item, schema[0])
    elif isinstance(schema, set):
        if not isinstance(value, str) or value not in schema:
            raise ValueError('Unsupported evidence enum')
    elif isinstance(schema, re.Pattern):
        if not isinstance(value, str) or not schema.fullmatch(value):
            raise ValueError('Unsafe evidence identifier')
    elif schema == 'utc':
        if not isinstance(value, str) or datetime.fromisoformat(value).utcoffset() != UTC.utcoffset(
            None
        ):
            raise ValueError('Expected UTC observation time')
    elif type(value) is not schema or (schema is int and value < 0):
        raise ValueError('Invalid evidence type or amount')


def validate_input(data):
    if (
        set(data)
        != {
            'schema_version',
            'network',
            'observer_id',
            'captured_at_utc',
            'payment_history_limit',
            'evidence',
        }
        or type(data['schema_version']) is not int
        or data['schema_version'] != 1
        or data['network'] != 'regtest'
        or data['observer_id'] != 'node_0'
        or data['payment_history_limit'] != 20
    ):
        raise ValueError('Unsupported sender fixture envelope')
    validate_value(data['captured_at_utc'], 'utc')
    if data['evidence'].keys() != SCHEMAS.keys():
        raise ValueError('Missing or unexpected evidence source')
    for key, entry in data['evidence'].items():
        if set(entry) != {'state', 'at_utc', 'value'}:
            raise ValueError('Unexpected evidence metadata')
        if entry['state'] == 'present':
            validate_value(entry['value'], SCHEMAS[key])
        elif (
            entry['state']
            not in {'not_collected', 'permission_denied', 'unavailable', 'absent_in_window'}
            or entry['value'] is not None
        ):
            raise ValueError('Missing evidence must stay explicitly unknown')
        if entry['state'] == 'absent_in_window' and key != 'payment':
            raise ValueError('Only bounded payment history has an absence state')
        if entry['state'] == 'not_collected':
            if entry['at_utc'] is not None:
                raise ValueError('Uncollected evidence has no observation time')
        else:
            validate_value(entry['at_utc'], 'utc')
