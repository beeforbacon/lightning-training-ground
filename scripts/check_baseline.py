#!/usr/bin/env python3
"""Build, pay through, and completely rebuild an isolated three-node regtest lab."""

import argparse
import hashlib
import json
import sys
import time
from datetime import UTC, datetime

from common import cli_main, write_evidence
from lab_runtime import LAB, run_json, run_lab, wait_for
from topology import NODES

FUNDING_SAT = 2_000_000
CAPACITY_SAT = 1_000_000
PAYMENT_SAT = 10_000
FEE_LIMIT_SAT = 100


def bitcoin(session, method, *args, wallet=False, text=False, timeout=10):
    command = [arg for arg in session.bitcoin_command if not arg.startswith('-rpcclienttimeout=')]
    command += [f'-rpcclienttimeout={timeout}']
    if wallet:
        command += ['-rpcwallet=failure-lab-faucet']
    return run_json(command + [method, *args], timeout=timeout + 1, text_result=text)


def lightning(session, alias, *args, timeout=5, text=False):
    observer = getattr(session, 'lncli_observer', None)
    try:
        result = run_json(
            session.nodes[alias].command + list(args), timeout=timeout, text_result=text
        )
    except Exception:
        if observer:
            observer(alias, list(args), None, False)
        raise
    if observer:
        observer(alias, list(args), result, True)
    return result


def wait_value(read, predicate, process, label):
    def check():
        value = read()
        if not predicate(value):
            raise RuntimeError(f'{label} not ready')
        return value

    return wait_for(check, process, label)


def sync_nodes(session):
    height = bitcoin(session, 'getblockcount')
    for alias in NODES:
        wait_value(
            lambda alias=alias: lightning(session, alias, 'getinfo'),
            lambda info: info['block_height'] == height and info['synced_to_chain'],
            session.nodes[alias].process,
            f'{alias} chain sync',
        )


def channels(session, alias):
    return lightning(session, alias, 'listchannels')['channels']


def channel_snapshot(session):
    names = {node.pubkey: alias for alias, node in session.nodes.items()}
    snapshot = {}
    for alias in NODES:
        snapshot[alias] = [
            {
                'peer': names[channel['remote_pubkey']],
                'channel_id': channel['chan_id'],
                'active': channel['active'],
                'capacity_sat': int(channel['capacity']),
                'local_balance_sat': int(channel['local_balance']),
                'remote_balance_sat': int(channel['remote_balance']),
                'local_reserve_sat': int(channel['local_constraints']['chan_reserve_sat']),
                'unsettled_balance_sat': int(channel['unsettled_balance']),
                'pending_htlc_count': len(channel['pending_htlcs']),
            }
            for channel in channels(session, alias)
        ]
    return snapshot


def settled_invoice(session, receiver, payment_hash):
    """Wait for the receiver invoice to leave transient ACCEPTED/PENDING_SETTLE (LND 0.22+)."""
    return wait_value(
        lambda: lightning(session, receiver, 'lookupinvoice', payment_hash),
        lambda item: item.get('state') not in ('ACCEPTED', 'PENDING_SETTLE'),
        session.nodes[receiver].process,
        f'{receiver} invoice settlement',
    )


def validate_payment(
    payment,
    invoice,
    expected_hash,
    expected_hops,
    *,
    amount_sat=PAYMENT_SAT,
    fee_limit_sat=FEE_LIMIT_SAT,
):
    """Require sender success, receiver settlement, amount, and actual route."""
    if payment.get('status') != 'SUCCEEDED' or payment.get('payment_hash') != expected_hash:
        raise ValueError('Sender has not confirmed the intended successful payment')
    if int(payment['value_msat']) != amount_sat * 1000:
        raise ValueError('Sender payment amount differs from the baseline amount')
    if not 0 <= int(payment['fee_msat']) <= fee_limit_sat * 1000:
        raise ValueError('Payment fee exceeds the baseline limit')
    successful = [attempt for attempt in payment['htlcs'] if attempt['status'] == 'SUCCEEDED']
    if len(successful) != 1:
        raise ValueError('Expected one successful non-split HTLC')
    route = successful[0]['route']
    if [hop['pub_key'] for hop in route['hops']] != expected_hops:
        raise ValueError('Payment did not use the expected hops')
    if (
        invoice.get('state') != 'SETTLED'
        or int(invoice['value_msat']) != amount_sat * 1000
        or int(invoice['amt_paid_msat']) != amount_sat * 1000
    ):
        raise ValueError('Receiver has not settled the expected amount')
    return route


def build_and_pay(session):
    started = time.monotonic()
    print('  Funding three test wallets', file=sys.stderr, flush=True)
    bitcoin(session, 'createwallet', 'failure-lab-faucet')
    mining_address = bitcoin(session, 'getnewaddress', wallet=True, text=True)
    bitcoin(session, 'generatetoaddress', '101', mining_address, timeout=30)
    sync_nodes(session)
    addresses = {
        alias: lightning(session, alias, 'newaddress', 'p2wkh')['address'] for alias in NODES
    }
    if any(not address.startswith('bcrt1') for address in addresses.values()):
        raise ValueError('Wallet did not produce a regtest address')
    amounts = {
        address: f'{FUNDING_SAT // 100_000_000}.{FUNDING_SAT % 100_000_000:08d}'
        for address in addresses.values()
    }
    bitcoin(session, 'sendmany', '', json.dumps(amounts), wallet=True, text=True)
    bitcoin(session, 'generatetoaddress', '6', mining_address)
    sync_nodes(session)
    balances = {}
    for alias in NODES:
        balance = wait_value(
            lambda alias=alias: lightning(session, alias, 'walletbalance'),
            lambda value: int(value['confirmed_balance']) == FUNDING_SAT,
            session.nodes[alias].process,
            f'{alias} confirmed funding',
        )
        balances[alias] = int(balance['confirmed_balance'])

    print(
        '  Connecting Alice -> Router -> Bob and opening two channels', file=sys.stderr, flush=True
    )
    for source, destination in [('alice', 'router'), ('router', 'bob')]:
        peer = session.nodes[destination]
        lightning(
            session, source, 'connect', f'{peer.pubkey}@127.0.0.1:{peer.peer_port}', text=True
        )
        lightning(
            session,
            source,
            'openchannel',
            f'--node_key={peer.pubkey}',
            f'--local_amt={CAPACITY_SAT}',
            '--sat_per_vbyte=2',
            timeout=20,
        )
    wait_value(
        lambda: bitcoin(session, 'getrawmempool'),
        lambda txids: len(txids) == 2,
        session.core,
        'two channel funding transactions',
    )
    bitcoin(session, 'generatetoaddress', '6', mining_address)
    sync_nodes(session)
    for alias, count in [('alice', 1), ('router', 2), ('bob', 1)]:
        wait_value(
            lambda alias=alias: channels(session, alias),
            lambda items, count=count: (
                len(items) == count and all(item['active'] for item in items)
            ),
            session.nodes[alias].process,
            f'{alias} active channels',
        )
    names = {node.pubkey: alias for alias, node in session.nodes.items()}
    peers = {
        alias: sorted(
            names[peer['pub_key']] for peer in lightning(session, alias, 'listpeers')['peers']
        )
        for alias in NODES
    }
    if peers != {'alice': ['router'], 'router': ['alice', 'bob'], 'bob': ['router']}:
        raise ValueError('Peer connections do not match the intended topology')
    before = channel_snapshot(session)
    if any(
        channel['capacity_sat'] != CAPACITY_SAT for items in before.values() for channel in items
    ):
        raise ValueError('Unexpected channel capacity')

    print(
        '  Waiting for route discovery and paying a fresh 10,000 sat invoice',
        file=sys.stderr,
        flush=True,
    )
    wait_value(
        lambda: lightning(
            session, 'alice', 'queryroutes', session.nodes['bob'].pubkey, str(PAYMENT_SAT)
        ),
        lambda result: any(
            [hop['pub_key'] for hop in route['hops']]
            == [session.nodes['router'].pubkey, session.nodes['bob'].pubkey]
            for route in result['routes']
        ),
        session.nodes['alice'].process,
        'Alice two-hop route',
    )
    created = lightning(
        session,
        'bob',
        'addinvoice',
        f'--amt={PAYMENT_SAT}',
        '--memo=Failure Lab baseline',
        '--expiry=600',
    )
    decoded = lightning(session, 'alice', 'decodepayreq', created['payment_request'])
    payment_hash = decoded['payment_hash']
    # Send once. A timeout is an ambiguous outcome, never a reason to pay again.
    payment = lightning(
        session,
        'alice',
        'payinvoice',
        '--force',
        '--json',
        '--max_parts=1',
        '--timeout=20s',
        f'--fee_limit={FEE_LIMIT_SAT}',
        created['payment_request'],
        timeout=25,
    )
    invoice = settled_invoice(session, 'bob', payment_hash)
    route = validate_payment(
        payment,
        invoice,
        payment_hash,
        [session.nodes['router'].pubkey, session.nodes['bob'].pubkey],
    )
    persisted = lightning(session, 'alice', 'listpayments')['payments']
    if not any(
        item['payment_hash'] == payment_hash and item['status'] == 'SUCCEEDED' for item in persisted
    ):
        raise ValueError('Successful payment is missing from the sender payment history')
    for alias in NODES:
        wait_value(
            lambda alias=alias: channels(session, alias),
            lambda items: all(
                not item['pending_htlcs'] and int(item['unsettled_balance']) == 0 for item in items
            ),
            session.nodes[alias].process,
            f'{alias} HTLC settlement',
        )
    after = channel_snapshot(session)
    if any(
        channel['pending_htlc_count'] or channel['unsettled_balance_sat']
        for items in after.values()
        for channel in items
    ):
        raise ValueError('Baseline has unsettled HTLCs after the payment')
    return {
        'outcome': 'passed',
        'elapsed_seconds': round(time.monotonic() - started, 3),
        'confirmed_wallet_funding_sat': balances,
        'topology': peers,
        'node_identity_commitment': hashlib.sha256(
            ''.join(session.nodes[a].pubkey for a in NODES).encode()
        ).hexdigest(),
        'visibility': 'Known lab ground truth from scoped access to each disposable node; remote balances are not generally public.',
        'channels_before': before,
        'channels_after': after,
        'payment': {
            'sender_status': payment['status'],
            'receiver_state': invoice['state'],
            'amount_sat': PAYMENT_SAT,
            'fee_msat': int(payment['fee_msat']),
            'receiver_paid_msat': int(invoice['amt_paid_msat']),
            'route': ['alice', 'router', 'bob'],
            'route_channel_ids': [hop['chan_id'] for hop in route['hops']],
            'sender_history_verified': True,
        },
    }


def verify_rebuild():
    report = {
        'schema_version': 1,
        'checked_at_utc': datetime.now(UTC).isoformat(),
        'outcome': 'failed',
        'scope': 'Step 3 fresh baseline and complete reset/rebuild',
        'runs': [],
    }
    try:
        for index in range(2):
            print(
                f'Baseline run {index + 1}/2: starting fresh disposable nodes',
                file=sys.stderr,
                flush=True,
            )
            run = run_lab(aliases=NODES, exercise=build_and_pay)
            report['runs'].append(run)
        first, second = report['runs']
        if (
            first['run_id'] == second['run_id']
            or first['baseline']['node_identity_commitment']
            == second['baseline']['node_identity_commitment']
        ):
            raise ValueError('Reset/rebuild did not produce a fresh environment')
        report['outcome'] = 'passed'
        return report
    finally:
        if LAB.is_dir() and not LAB.is_symlink():
            write_evidence(LAB / 'last-baseline.json', report)


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(verify_rebuild(), indent=2))


if __name__ == '__main__':
    cli_main(main, 'Baseline verification')
