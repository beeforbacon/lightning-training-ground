"""Controlled disconnect and invoice-expiry lessons on disposable LND nodes."""

import re
import sys
import time

from check_baseline import (
    FEE_LIMIT_SAT,
    PAYMENT_SAT,
    build_and_pay,
    channel_snapshot,
    lightning,
    settled_invoice,
    validate_payment,
)
from lab_runtime import LESSON_BACKOFF_SECONDS, wait_for
from observer_evidence import capture_sender
from outbound_liquidity import (
    history,
    new_invoice,
    reserve_upper_bound,
    send_once,
    settled_channels,
    stamp,
    submit_invoice,
    transfer,
)
from topology import NODES

PEER_LESSON = {
    'title': 'Disconnected Peer Exercise',
    'objective': 'Distinguish an unavailable first hop from insufficient raw balance, verify the topology, and reconnect before checking a fresh payment.',
    'story': 'The baseline worked. A new payment now fails, even though Alice still has ample local balance. Which connection and channel observations matter?',
    'hints': [
        'Compare Alice’s peer list with her channel activity; a stored channel can exist without an active connection.',
        'Check whether Alice has another usable first hop in this particular topology.',
        'A generic payment failure does not identify the cause by itself. Compare connectivity, balance, invoice timing, and the reconnect intervention.',
    ],
    'diagnoses': {
        'connectivity': {
            'label': 'Alice’s only first hop is unavailable.',
            'correct': True,
            'feedback': 'Supported in this lab: Router is absent from Alice’s peer list and their channel is inactive. The balance and fresh invoice are controls; reconnecting restores payment.',
        },
        'balance': {
            'label': 'Alice’s raw balance is below the invoice amount.',
            'correct': False,
            'feedback': 'The captured raw balance and reserve-only bound exceed the principal and fee budget. That is a control here, not a general routing guarantee.',
        },
        'capacity': {
            'label': 'Disconnecting permanently deletes the channel capacity.',
            'correct': False,
            'feedback': 'The channel remains stored with the same capacity. After reconnection it becomes active and a fresh payment settles.',
        },
    },
    'takeaway': 'A stored channel, a connected peer, and a usable payment path are different observations. An inactive first hop can block this topology without proving that every public-network payment would fail.',
    'transfer_question': 'If Alice had another active channel, would losing Router necessarily block every payment? What extra evidence would you inspect?',
}

EXPIRY_LESSON = {
    'title': 'Expired Invoice Exercise',
    'objective': 'Establish expiry from invoice timestamps at submission time, distinguish an RPC rejection from a persisted payment failure, and verify a new invoice.',
    'story': 'A healthy route paid Bob successfully. Alice later submits another invoice, but no new payment appears in her history. Which evidence explains the rejection?',
    'hints': [
        'An absent payment record does not mean that no request was made. Check the submission result layer.',
        'Compare invoice creation time plus expiry with the observed submission time.',
        'An unpaid invoice may be OPEN or CANCELED. Neither state by itself establishes whether it was valid when submitted.',
    ],
    'diagnoses': {
        'expiry': {
            'label': 'The invoice had expired before submission.',
            'correct': True,
            'feedback': 'Supported: decoded creation time plus expiry precedes the attempt, and the pinned RPC rejects it as expired before recording a payment. A new invoice later settles.',
        },
        'connectivity': {
            'label': 'Alice had no active first hop.',
            'correct': False,
            'feedback': 'Peer/channel observations show the expected active topology before and after submission. A new invoice then settles without reconnecting.',
        },
        'unpaid': {
            'label': 'Every unpaid invoice is expired.',
            'correct': False,
            'feedback': 'Unpaid is a settlement observation. Establish expiry separately from creation time, validity duration, and the relevant attempt time.',
        },
    },
    'takeaway': 'Check invoice validity at the attempt time. An application rejection can occur before a payment/HTLC record exists; do not invent a payment failure enum for that case.',
    'transfer_question': 'Would an invoice that is expired now prove that it was already expired when a payment was attempted yesterday?',
}


# One wording for the live dashboard and the recorded report.
PEER_REPAIR_ACTION = 'Explicit Alice -> Router peer reconnect'


def peers(session):
    names = {node.pubkey: alias for alias, node in session.nodes.items()}
    return {
        alias: sorted(
            names[peer['pub_key']] for peer in lightning(session, alias, 'listpeers')['peers']
        )
        for alias in NODES
    }


def validate_healthy(snapshot):
    expected = {'alice': ['router'], 'router': ['alice', 'bob'], 'bob': ['router']}
    for alias, neighbors in expected.items():
        if sorted(channel['peer'] for channel in snapshot[alias]) != neighbors:
            raise ValueError('Unexpected channel topology')
        for channel in snapshot[alias]:
            reserve_upper_bound(channel)  # requires active, settled channels
    alice = snapshot['alice'][0]
    onward = next(channel for channel in snapshot['router'] if channel['peer'] == 'bob')
    if any(
        reserve_upper_bound(channel) <= PAYMENT_SAT + FEE_LIMIT_SAT for channel in (alice, onward)
    ):
        raise ValueError('Liquidity is not a useful experimental control')


def validate_disconnected(snapshot, peer_map):
    if peer_map != {'alice': [], 'router': ['bob'], 'bob': ['router']}:
        raise ValueError('The intended disconnected-peer state is not present')
    expected = {
        'alice': {'router': False},
        'router': {'alice': False, 'bob': True},
        'bob': {'router': True},
    }
    for alias, states in expected.items():
        if {channel['peer']: channel['active'] for channel in snapshot[alias]} != states:
            raise ValueError('Channel activity does not isolate the first-hop disconnect')
        if len(snapshot[alias]) != len(states):
            raise ValueError('Unexpected duplicate channel')
        if any(
            channel['pending_htlc_count'] or channel['unsettled_balance_sat']
            for channel in snapshot[alias]
        ):
            raise ValueError('Unsettled HTLCs confound the disconnect experiment')


def assert_same_balances(before, after):
    def monetary(snapshot):
        return sorted(
            (
                alias,
                channel['peer'],
                channel['channel_id'],
                channel['capacity_sat'],
                channel['local_balance_sat'],
                channel['remote_balance_sat'],
                channel['local_reserve_sat'],
            )
            for alias, items in snapshot.items()
            for channel in items
        )

    if monetary(before) != monetary(after):
        raise ValueError('Balance or channel identity changed during the isolated failure')


def validate_unpaid(invoice, *, fresh, at_time):
    if (
        invoice['state'] not in ('OPEN', 'CANCELED')
        or int(invoice['value_msat']) != PAYMENT_SAT * 1000
        or int(invoice['amt_paid_msat']) != 0
    ):
        raise ValueError('Invoice is not the intended unpaid amount')
    expires = int(invoice['creation_date']) + int(invoice['expiry'])
    if (fresh and (invoice['state'] != 'OPEN' or expires <= at_time)) or (
        not fresh and expires >= at_time
    ):
        raise ValueError('Invoice timing does not match the experimental condition')


def failed_peer_payment(payment, invoice, expected_hash, *, at_time):
    if (
        payment['payment_hash'] != expected_hash
        or payment['status'] != 'FAILED'
        or int(payment['value_msat']) != PAYMENT_SAT * 1000
    ):
        raise ValueError('Intended disconnected first-hop failure was not recorded')
    if payment['failure_reason'] != 'FAILURE_REASON_INSUFFICIENT_BALANCE':
        raise ValueError(f'Unexpected disconnected-payment reason: {payment["failure_reason"]}')
    if any(attempt['status'] in ('IN_FLIGHT', 'SUCCEEDED') for attempt in payment['htlcs']):
        raise ValueError('Disconnected payment has an unsettled or successful attempt')
    validate_unpaid(invoice, fresh=True, at_time=at_time)


def run_disconnected(session, *, observe=None, checkpoint=None):
    """Optionally expose sender incident context at the validated failure boundary."""
    baseline = build_and_pay(session)
    before = settled_channels(session)
    validate_healthy(before)
    observed = {'preconditions': stamp()}
    if checkpoint is not None:
        checkpoint('baseline', {'baseline': baseline, 'observation_times_utc': dict(observed)})
    print('  Disconnecting Alice from her only first-hop peer', file=sys.stderr, flush=True)
    lightning(session, 'alice', 'disconnect', session.nodes['router'].pubkey)

    def disconnected():
        snapshot, peer_map = channel_snapshot(session), peers(session)
        try:
            validate_disconnected(snapshot, peer_map)
        except ValueError as exc:
            raise RuntimeError('Waiting for the controlled disconnect') from exc
        return snapshot, peer_map

    constrained, peer_map = wait_for(
        disconnected, session.nodes['alice'].process, 'disconnected first hop', timeout=15
    )
    assert_same_balances(before, constrained)
    observed['disconnected_channels'] = stamp()
    request, failed_hash = new_invoice(session, 'alice', 'bob', PAYMENT_SAT)
    payment, exit_code, request_context = send_once(session, 'alice', request, failed_hash)
    invoice = lightning(session, 'bob', 'lookupinvoice', failed_hash)
    failure_checked_at = time.time()
    failed_peer_payment(payment, invoice, failed_hash, at_time=failure_checked_at)
    after, peers_after = channel_snapshot(session), peers(session)
    validate_disconnected(after, peers_after)
    assert_same_balances(before, after)
    observed['channels_after_failure'] = stamp()
    failure = {
        'source': 'Alice ListPayments and Bob LookupInvoice',
        'source_rpc': 'Lightning.ListPayments',
        'observed_at_utc': stamp(),
        'result_layer': 'LND payment outcome',
        'sender_status': payment['status'],
        'failure_reason': payment['failure_reason'],
        'cli_exit_code': exit_code,
        'receiver_state': invoice['state'],
        'receiver_paid_msat': 0,
        'invoice_creation_unix': int(invoice['creation_date']),
        'invoice_expiry_seconds': int(invoice['expiry']),
        'invoice_fresh_at_check': True,
    }
    observer_input = capture_sender(
        session, payment_hash=failed_hash, invoice=request, request=request_context
    )
    if checkpoint is not None:
        checkpoint(
            'failure',
            {
                'failure': failure,
                'channels_after_failure': after,
                'peers_at_failure': peers_after,
                'observation_times_utc': dict(observed),
            },
        )
    if observe is not None:
        observe(
            session,
            {'payment_hash': failed_hash, 'payment_request': request, 'request': request_context},
        )
    print(
        '  Reconnecting the test peer and verifying a fresh routed payment',
        file=sys.stderr,
        flush=True,
    )
    router = session.nodes['router']
    lightning(
        session, 'alice', 'connect', f'{router.pubkey}@127.0.0.1:{router.peer_port}', text=True
    )
    repaired = settled_channels(session)
    validate_healthy(repaired)
    assert_same_balances(before, repaired)
    observed['repaired_channels'] = stamp()
    if checkpoint is not None:
        checkpoint(
            'repaired',
            {
                'repair': {'action': PEER_REPAIR_ACTION},
                'repaired_channels': repaired,
                'observation_times_utc': dict(observed),
            },
        )
    verification = transfer(session, 'alice', 'bob', PAYMENT_SAT, ['router', 'bob'])
    failed_peer_payment(
        history(session, 'alice', failed_hash),
        lightning(session, 'bob', 'lookupinvoice', failed_hash),
        failed_hash,
        # Freshness mattered at the attempt; a long run must not fail a good recheck.
        at_time=failure_checked_at,
    )
    final = settled_channels(session)
    observed['final_channels'] = stamp()
    if checkpoint is not None:
        checkpoint(
            'verified',
            {
                'verification': verification,
                'final_channels': final,
                'observation_times_utc': dict(observed),
            },
        )
    return {
        'scenario_id': 'disconnected-peer',
        'outcome': 'passed',
        'network': 'regtest',
        'lesson': PEER_LESSON,
        'observer_input': observer_input,
        'baseline': baseline,
        'preconditions': before,
        'constrained_channels': constrained,
        'peers_at_failure': peer_map,
        'peers_after_failure': peers_after,
        'channels_after_failure': after,
        'failure': failure,
        'repair': {'action': PEER_REPAIR_ACTION},
        'repaired_channels': repaired,
        'verification': verification,
        'final_channels': final,
        'observation_times_utc': observed,
        'channel_evidence_source': 'Sequential ListChannels and ListPeers on all disposable nodes; remote views are lab ground truth.',
        'controls': {
            'balance_unchanged_through_reconnect': True,
            'persistent_reconnect_min_backoff_seconds': LESSON_BACKOFF_SECONDS,
            'persistent_reconnect_max_backoff_seconds': LESSON_BACKOFF_SECONDS,
            'peer_absent_before_and_after_failed_payment': True,
        },
        'limitations': [
            'Only one eligible first hop in this topology; alternate public paths are not modeled.',
            'Backoff is a fixture setting, not a recommended production configuration.',
            'The pinned release reports INSUFFICIENT_BALANCE when the only local link is inactive; the enum alone does not establish connectivity or a low stored balance.',
            'Complete teardown/rebuild is the reset; persistent recovery is not tested.',
        ],
    }


def expiry_rpc_rejection(result):
    # The pinned backend returns a generic gRPC Unknown application error,
    # not a typed payment failure reason. Only export this narrow allowlisted
    # description; never put arbitrary stderr (which can contain secrets) in a
    # report. The timestamp checks and absence of payment records are separate
    # required evidence. Revalidate this adapter when upgrading LND.
    match = re.search(r'rpc error: code = (\w+) desc = (invoice expired\.)', result.stderr)
    if result.returncode == 0 or match is None or match.group(1) != 'Unknown':
        raise ValueError('Pinned RPC did not return the expected invoice-expiry rejection')
    return {
        'source_rpc': 'Router.SendPaymentV2',
        'grpc_code': match.group(1),
        'sanitized_description': match.group(2),
        'result_layer': 'RPC application rejection before payment persistence',
        'failure_reason': None,
        'sender_payment_record': 'absent',
        'cli_exit_code': result.returncode,
    }


def no_payment_record(session, expected_hash):
    records = lightning(session, 'alice', 'listpayments', '--include_incomplete')['payments']
    if any(payment['payment_hash'] == expected_hash for payment in records):
        raise ValueError('An expired invoice unexpectedly produced a payment record')


def run_expired(session, *, observe=None, checkpoint=None):
    """Optionally expose sender incident context at the validated rejection boundary."""
    baseline = build_and_pay(session)
    before = settled_channels(session)
    validate_healthy(before)
    observed = {'preconditions': stamp()}
    if checkpoint is not None:
        checkpoint('baseline', {'baseline': baseline, 'observation_times_utc': dict(observed)})
    print(
        '  Creating a short-lived test invoice and checking its timestamp',
        file=sys.stderr,
        flush=True,
    )
    created = lightning(
        session,
        'bob',
        'addinvoice',
        f'--amt={PAYMENT_SAT}',
        '--memo=Failure Lab expiry exercise',
        '--expiry=3',
    )
    request = created['payment_request']
    decoded = lightning(session, 'alice', 'decodepayreq', request)
    if (
        int(decoded['num_satoshis']) != PAYMENT_SAT
        or decoded['destination'] != session.nodes['bob'].pubkey
        or int(decoded['expiry']) != 3
    ):
        raise ValueError('Short-lived invoice differs from the intended fixture')
    failed_hash = decoded['payment_hash']
    invoice = lightning(session, 'bob', 'lookupinvoice', failed_hash)
    validate_unpaid(invoice, fresh=True, at_time=time.time())
    created_at, expires = (
        int(decoded['timestamp']),
        int(decoded['timestamp']) + int(decoded['expiry']),
    )
    if int(invoice['creation_date']) != created_at or int(invoice['expiry']) != int(
        decoded['expiry']
    ):
        raise ValueError('Decoded and receiver invoice timing disagree')
    observed['invoice_fresh'] = stamp()

    def expired():
        now = time.time()
        if now <= expires + 1:
            raise RuntimeError('Waiting beyond the invoice validity window')
        value = lightning(session, 'bob', 'lookupinvoice', failed_hash)
        validate_unpaid(value, fresh=False, at_time=now)
        return value

    wait_for(expired, session.nodes['bob'].process, 'invoice expiry', timeout=15)
    healthy_at_attempt = settled_channels(session)
    validate_healthy(healthy_at_attempt)
    assert_same_balances(before, healthy_at_attempt)
    no_payment_record(session, failed_hash)
    started = time.time()
    if started <= expires:
        raise ValueError('Clock no longer establishes expiry at submission')
    print('  Submitting the expired invoice exactly once', file=sys.stderr, flush=True)
    result, request_context = submit_invoice(session, 'alice', request)
    failure = expiry_rpc_rejection(result)
    no_payment_record(session, failed_hash)
    invoice_after = lightning(session, 'bob', 'lookupinvoice', failed_hash)
    validate_unpaid(invoice_after, fresh=False, at_time=started)
    after = settled_channels(session)
    validate_healthy(after)
    assert_same_balances(before, after)
    observed['channels_after_rejection'] = stamp()
    failure.update(
        {
            'observed_at_utc': stamp(),
            'receiver_state': invoice_after['state'],
            'receiver_paid_msat': 0,
            'invoice_creation_unix': created_at,
            'invoice_expiry_seconds': int(decoded['expiry']),
            'invoice_expires_unix': expires,
            'attempt_started_unix': int(started),
            'invoice_expired_at_attempt': True,
        }
    )
    observer_input = capture_sender(
        session,
        payment_hash=failed_hash,
        invoice=request,
        request=request_context,
        submission={
            key: failure[key] for key in ['source_rpc', 'grpc_code', 'sanitized_description']
        },
    )
    if checkpoint is not None:
        checkpoint(
            'failure',
            {
                'failure': failure,
                'channels_after_failure': after,
                'observation_times_utc': dict(observed),
            },
        )
    if observe is not None:
        observe(
            session,
            {
                'payment_hash': failed_hash,
                'payment_request': request,
                'request': request_context,
                'submission': {
                    key: failure[key]
                    for key in ['source_rpc', 'grpc_code', 'sanitized_description']
                },
            },
        )
    print(
        '  Issuing a fresh invoice and verifying sender/receiver settlement',
        file=sys.stderr,
        flush=True,
    )
    fresh_request, fresh_hash = new_invoice(session, 'alice', 'bob', PAYMENT_SAT)
    if fresh_hash == failed_hash:
        raise ValueError('Fresh invoice reused the expired payment hash')
    fresh_decoded = lightning(session, 'alice', 'decodepayreq', fresh_request)
    repair = {
        'action': 'Issue a new invoice; do not extend or retry the expired invoice',
        'invoice_created': True,
        'invoice_creation_unix': int(fresh_decoded['timestamp']),
        'invoice_expiry_seconds': int(fresh_decoded['expiry']),
    }
    # Creating an invoice observes no channels. Show the post-rejection snapshot as
    # reused (no 'repaired_channels' key, no repair-time stamp) rather than re-label it.
    if checkpoint is not None:
        checkpoint(
            'repaired',
            {
                'repair': repair,
                'channels_after_failure': after,
                'observation_times_utc': dict(observed),
            },
        )
    fresh_payment, fresh_exit, _ = send_once(session, 'alice', fresh_request, fresh_hash)
    fresh_invoice = settled_invoice(session, 'bob', fresh_hash)
    validate_payment(
        fresh_payment,
        fresh_invoice,
        fresh_hash,
        [session.nodes[name].pubkey for name in ['router', 'bob']],
        amount_sat=PAYMENT_SAT,
    )
    verification = {
        'source': 'Sender ListPayments and receiver LookupInvoice',
        'observed_at_utc': stamp(),
        'amount_sat': PAYMENT_SAT,
        'fee_msat': int(fresh_payment['fee_msat']),
        'sender_status': fresh_payment['status'],
        'receiver_state': fresh_invoice['state'],
        'route': ['alice', 'router', 'bob'],
        'cli_exit_code': fresh_exit,
    }
    no_payment_record(session, failed_hash)
    original = lightning(session, 'bob', 'lookupinvoice', failed_hash)
    validate_unpaid(original, fresh=False, at_time=time.time())
    final = settled_channels(session)
    observed['final_channels'] = stamp()
    if checkpoint is not None:
        checkpoint(
            'verified',
            {
                'verification': verification,
                'final_channels': final,
                'observation_times_utc': dict(observed),
            },
        )
    return {
        'scenario_id': 'expired-invoice',
        'outcome': 'passed',
        'network': 'regtest',
        'lesson': EXPIRY_LESSON,
        'observer_input': observer_input,
        'baseline': baseline,
        'preconditions': before,
        'channels_at_attempt': healthy_at_attempt,
        'channels_after_failure': after,
        'failure': failure,
        'repair': repair,
        'verification': verification,
        'final_channels': final,
        'observation_times_utc': observed,
        'channel_evidence_source': 'Sequential ListChannels on all disposable nodes; decoded invoice timing and Bob LookupInvoice are independent timing sources.',
        'controls': {
            'balance_unchanged_through_rejection': True,
            'topology_active_before_and_after_rejection': True,
            'expiry_wait_deadline_seconds': 15,
            'new_payment_hash_verified': True,
        },
        'limitations': [
            'Host clock is shared by the local test processes; remote clock skew is not modeled.',
            'The pinned expiry error adapter uses gRPC code plus a narrow description prefix, separately gated by decoded times, receiver state and absent history.',
            'An absent payment record alone does not establish expiry.',
            'Complete teardown/rebuild is the reset; persistent recovery is not tested.',
        ],
    }
