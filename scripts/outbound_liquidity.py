"""One controlled sender-reserve failure and a verified liquidity repair."""

import sys
import time
from datetime import UTC, datetime

from check_baseline import (
    FEE_LIMIT_SAT,
    PAYMENT_SAT,
    build_and_pay,
    channel_snapshot,
    channels,
    lightning,
    settled_invoice,
    validate_payment,
    wait_value,
)
from lab_runtime import run_command
from observer_evidence import capture_sender

SCENARIO_ID = 'outbound-liquidity'
DRAIN_SAT = 970_000
REPAIR_SAT = 100_000

LESSON = {
    'objective': 'Explain why visible balance can exceed an invoice amount while usable outbound liquidity is insufficient; choose and verify a balance-restoring repair.',
    'story': 'A payment worked a moment ago. Now a 10,000 sat invoice fails even though Alice still shows more than 10,000 sat locally. What changed?',
    'hints': [
        'Compare what Alice is allowed to send with the payment amount, rather than looking only at total channel capacity.',
        'Inspect the required local reserve and check whether pending HTLCs tie up funds.',
        'Local balance minus the required reserve is an upper bound. Fees and other constraints can make the actual usable amount smaller.',
    ],
    'diagnoses': {
        'reserve': {
            'label': 'Alice lacks usable outbound liquidity after her reserve.',
            'correct': True,
            'feedback': 'Supported: the principal exceeds Alice’s reserve-only outbound upper bound. The controlled balance repair then restores a successful payment.',
        },
        'capacity': {
            'label': 'The channel’s total capacity is smaller than the invoice.',
            'correct': False,
            'feedback': 'Check capacity versus directional balance: the channel is 1,000,000 sat and its capacity does not change during the successful repair.',
        },
        'expiry': {
            'label': 'Bob’s invoice expired.',
            'correct': False,
            'feedback': 'The expiry check found a fresh, open, unpaid invoice. OPEN alone would not prove freshness; creation time and expiry are checked too.',
        },
    },
    'transfer_question': 'Would adding more coins only to Alice’s on-chain wallet automatically fix this existing channel’s outbound liquidity? Explain why.',
    'takeaway': 'Channel capacity, local balance, and usable outbound liquidity are different quantities. Use evidence and verify the repair with sender and receiver results.',
}


def stamp():
    return datetime.now(UTC).isoformat()


def settled_channels(session):
    for alias, count in [('alice', 1), ('router', 2), ('bob', 1)]:
        wait_value(
            lambda alias=alias: channels(session, alias),
            lambda items, count=count: (
                len(items) == count
                and all(
                    item['active']
                    and not item['pending_htlcs']
                    and int(item['unsettled_balance']) == 0
                    for item in items
                )
            ),
            session.nodes[alias].process,
            f'{alias} settled active channels',
        )
    return channel_snapshot(session)


def reserve_upper_bound(channel):
    if not channel['active'] or channel['pending_htlc_count'] or channel['unsettled_balance_sat']:
        raise ValueError('Balance comparison requires an active, settled channel')
    return max(0, channel['local_balance_sat'] - channel['local_reserve_sat'])


def diagnose(snapshot):
    alice = snapshot['alice']
    onward = [channel for channel in snapshot['router'] if channel['peer'] == 'bob']
    if len(alice) != 1 or alice[0]['peer'] != 'router' or len(onward) != 1:
        raise ValueError('Cannot isolate sender liquidity in this topology')
    upper = reserve_upper_bound(alice[0])
    if not upper < PAYMENT_SAT < alice[0]['local_balance_sat']:
        raise ValueError('The intended reserve-constrained failure was not established')
    if reserve_upper_bound(onward[0]) <= PAYMENT_SAT + FEE_LIMIT_SAT:
        raise ValueError('Router onward liquidity is not a useful control')
    return {
        'source': 'Alice ListChannels and local constraints; Router view is a lab control',
        'observed_at_utc': stamp(),
        'requested_payment_sat': PAYMENT_SAT,
        'sender_local_balance_sat': alice[0]['local_balance_sat'],
        'sender_reserve_sat': alice[0]['local_reserve_sat'],
        'reserve_only_outbound_upper_bound_sat': upper,
        'onward_reserve_only_upper_bound_sat': reserve_upper_bound(onward[0]),
        'finding': 'The payment principal alone exceeds a reserve-only upper bound on Alice outbound; fees and other constraints can only reduce usable capacity further.',
        'limitation': 'This bound is not an exact spendable-balance calculation or a guarantee about a remote public route.',
    }


def new_invoice(session, payer, receiver, amount):
    created = lightning(
        session,
        receiver,
        'addinvoice',
        f'--amt={amount}',
        '--memo=Failure Lab controlled exercise',
        '--expiry=600',
    )
    decoded = lightning(session, payer, 'decodepayreq', created['payment_request'])
    if (
        int(decoded['num_satoshis']) != amount
        or decoded['destination'] != session.nodes[receiver].pubkey
    ):
        raise ValueError('Invoice differs from the intended amount or receiver')
    return created['payment_request'], decoded['payment_hash']


def history(session, payer, payment_hash):
    matches = [
        payment
        for payment in lightning(session, payer, 'listpayments', '--include_incomplete')['payments']
        if payment['payment_hash'] == payment_hash
    ]
    if len(matches) != 1:
        raise RuntimeError('Intended payment is not uniquely present in sender history')
    return matches[0]


def submit_invoice(session, payer, payment_request):
    context = {
        'fee_limit_msat': FEE_LIMIT_SAT * 1000,
        'max_parts': 1,
        'timeout_seconds': 10,
        'started_at_utc': stamp(),
    }
    result = run_command(
        session.nodes[payer].command
        + [
            'payinvoice',
            '--force',
            '--json',
            '--max_parts=1',
            '--timeout=10s',
            f'--fee_limit={FEE_LIMIT_SAT}',
            payment_request,
        ],
        timeout=15,
    )
    context['finished_at_utc'] = stamp()
    return result, context


def send_once(session, payer, payment_request, payment_hash):
    # A nonzero CLI exit can be the expected terminal failure. The authoritative
    # result comes from sender history, not human-readable stderr or exit code.
    result, context = submit_invoice(session, payer, payment_request)
    payment = wait_value(
        lambda: history(session, payer, payment_hash),
        lambda item: item['status'] in ('SUCCEEDED', 'FAILED'),
        session.nodes[payer].process,
        f'{payer} terminal payment history',
    )
    return payment, result.returncode, context


def transfer(session, payer, receiver, amount, hops):
    request, payment_hash = new_invoice(session, payer, receiver, amount)
    payment, exit_code, _ = send_once(session, payer, request, payment_hash)
    invoice = settled_invoice(session, receiver, payment_hash)
    validate_payment(
        payment,
        invoice,
        payment_hash,
        [session.nodes[name].pubkey for name in hops],
        amount_sat=amount,
    )
    settled_channels(session)
    return {
        'source': 'Sender ListPayments and receiver LookupInvoice',
        'observed_at_utc': stamp(),
        'amount_sat': amount,
        'fee_msat': int(payment['fee_msat']),
        'sender_status': payment['status'],
        'receiver_state': invoice['state'],
        'route': [payer, *hops],
        'cli_exit_code': exit_code,
    }


def validate_failure(payment, invoice, expected_hash, *, at_time):
    if (
        payment.get('payment_hash') != expected_hash
        or payment.get('status') != 'FAILED'
        or payment.get('failure_reason') != 'FAILURE_REASON_INSUFFICIENT_BALANCE'
        or int(payment['value_msat']) != PAYMENT_SAT * 1000
    ):
        raise ValueError('Sender has not recorded the intended terminal failure')
    if any(attempt['status'] in ('IN_FLIGHT', 'SUCCEEDED') for attempt in payment['htlcs']):
        raise ValueError('Failed-payment evidence contains an unsettled or successful attempt')
    if (
        invoice.get('state') != 'OPEN'
        or int(invoice['value_msat']) != PAYMENT_SAT * 1000
        or int(invoice['amt_paid_msat']) != 0
    ):
        raise ValueError('Receiver is not the expected open, unpaid invoice')
    if int(invoice['creation_date']) + int(invoice['expiry']) <= at_time:
        raise ValueError('Expired invoice would confound the intended diagnosis')


def run_exercise(session, *, observe=None, checkpoint=None):
    """Run the exercise; optionally observe the validated failure before repair.

    The observer receives only sender incident context, never the lab diagnosis
    or remote-node truth. It must not mutate the running scenario.
    """
    baseline = build_and_pay(session)
    before = settled_channels(session)
    observation_times = {'preconditions': stamp()}
    if checkpoint is not None:
        checkpoint(
            'baseline',
            {
                'baseline': baseline,
                'preconditions': before,
                'observation_times_utc': dict(observation_times),
            },
        )
    if reserve_upper_bound(before['alice'][0]) <= DRAIN_SAT + FEE_LIMIT_SAT:
        raise ValueError('Baseline does not have enough capacity for the controlled drain')
    print('  Moving test balance Alice -> Router', file=sys.stderr, flush=True)
    drain = transfer(session, 'alice', 'router', DRAIN_SAT, ['router'])
    constrained = settled_channels(session)
    observation_times['constrained_channels'] = stamp()
    diagnosis = diagnose(constrained)
    print('  Verifying the reserve-constrained payment failure', file=sys.stderr, flush=True)
    request, failed_hash = new_invoice(session, 'alice', 'bob', PAYMENT_SAT)
    failed, exit_code, request_context = send_once(session, 'alice', request, failed_hash)
    unpaid = lightning(session, 'bob', 'lookupinvoice', failed_hash)
    failure_checked_at = time.time()
    validate_failure(failed, unpaid, failed_hash, at_time=failure_checked_at)
    after_failure = settled_channels(session)
    observation_times['channels_after_failure'] = stamp()
    diagnose(after_failure)
    failed_observation = {
        'source': 'Alice ListPayments and Bob LookupInvoice',
        'source_rpc': 'Lightning.ListPayments',
        'result_layer': 'LND payment outcome, not an RPC transport error code',
        'observed_at_utc': stamp(),
        'sender_status': failed['status'],
        'failure_reason': failed['failure_reason'],
        'receiver_state': unpaid['state'],
        'receiver_paid_msat': int(unpaid['amt_paid_msat']),
        'invoice_fresh_at_check': True,
        'invoice_creation_unix': int(unpaid['creation_date']),
        'invoice_expiry_seconds': int(unpaid['expiry']),
        'successful_htlc_count': 0,
        'cli_exit_code': exit_code,
    }
    observer_input = capture_sender(
        session, payment_hash=failed_hash, invoice=request, request=request_context
    )
    if checkpoint is not None:
        checkpoint(
            'failure',
            {
                'channels_after_failure': after_failure,
                'failure': failed_observation,
                'diagnosis': diagnosis,
                'observation_times_utc': dict(observation_times),
            },
        )
    if observe is not None:
        observe(
            session,
            {'payment_hash': failed_hash, 'payment_request': request, 'request': request_context},
        )
    print(
        '  Restoring test balance Router -> Alice and verifying a fresh invoice',
        file=sys.stderr,
        flush=True,
    )
    repair = transfer(session, 'router', 'alice', REPAIR_SAT, ['alice'])
    repaired = settled_channels(session)
    observation_times['repaired_channels'] = stamp()
    if reserve_upper_bound(repaired['alice'][0]) <= PAYMENT_SAT + FEE_LIMIT_SAT:
        raise ValueError('Repair did not restore sufficient sender capacity')
    if checkpoint is not None:
        checkpoint(
            'repaired',
            {
                'repair': repair,
                'repaired_channels': repaired,
                'observation_times_utc': dict(observation_times),
            },
        )
    verification = transfer(session, 'alice', 'bob', PAYMENT_SAT, ['router', 'bob'])
    # The repaired check uses a newly created invoice; never resubmit the failed
    # payment automatically. Keep the original failure visible until teardown.
    original = lightning(session, 'bob', 'lookupinvoice', failed_hash)
    # Freshness mattered at the attempt; a long run must not fail a good recheck.
    validate_failure(
        history(session, 'alice', failed_hash), original, failed_hash, at_time=failure_checked_at
    )
    final = settled_channels(session)
    observation_times['final_channels'] = stamp()
    if checkpoint is not None:
        checkpoint(
            'verified',
            {
                'verification': verification,
                'final_channels': final,
                'observation_times_utc': dict(observation_times),
            },
        )
    return {
        'scenario_id': SCENARIO_ID,
        'outcome': 'passed',
        'network': 'regtest',
        'lesson': LESSON,
        'observer_input': observer_input,
        'baseline': baseline,
        'preconditions': before,
        'induce': drain,
        'constrained_channels': constrained,
        'diagnosis': diagnosis,
        'failure': failed_observation,
        'channels_after_failure': after_failure,
        'repair': repair,
        'repaired_channels': repaired,
        'verification': verification,
        'final_channels': final,
        'channel_evidence_source': 'ListChannels on each named disposable node; snapshots are sequential RPC observations, not an atomic network snapshot.',
        'observation_times_utc': observation_times,
        'repair_policy': 'A deliberate Router -> Alice payment shifts test balance back; it does not create new capacity or use mainnet funds.',
        'limitations': [
            'Controlled single-path topology only.',
            'All remote observations are labeled lab ground truth.',
            'Fresh-invoice verification; the failed invoice remains unpaid.',
            'Full environment teardown/rebuild is the reset; persistent recovery is not tested.',
        ],
    }
