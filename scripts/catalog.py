"""Authored learning metadata; never used as observed node evidence."""

from outbound_liquidity import LESSON
from peer_and_expiry import EXPIRY_LESSON, PEER_LESSON

CATALOG = {
    'outbound-liquidity': {
        'title': 'Outbound liquidity',
        'description': 'Channel balance and reserve',
        'intro': 'Explore how channel balance and reserves affect a payment.',
        'lesson': LESSON,
        'change': 'Move 970,000 test sat from Alice to Router, then submit a fresh 10,000-sat invoice for Bob.',
        'repaired_title': 'Balance repair complete.',
        'repaired_story': 'Router paid Alice 100,000 test sat on their existing channel. Verify a fresh invoice for Bob; the original failed invoice remains unpaid.',
        'explanation': 'Alice’s local balance includes a reserve. The remaining reserve-only upper bound is below the 10,000-sat principal, even before fees. The channel is active; its total capacity did not change.',
        'repairs': {
            'wallet': {
                'label': 'Add funds only to Alice’s on-chain wallet',
                'correct': False,
                'feedback': 'On-chain funds do not automatically change the directional balance of an existing channel.',
            },
            'balance': {'label': 'Transfer 100,000 test sat from Router to Alice', 'correct': True},
        },
        'repair_action': 'Transfer test balance back to Alice',
    },
    'disconnected-peer': {
        'title': 'Disconnected peer',
        'description': 'Stored balance and connectivity',
        'intro': 'Explore why a funded channel cannot carry a payment while its peer is disconnected.',
        'lesson': PEER_LESSON,
        'change': 'Disconnect Alice from Router, then submit a fresh 10,000-sat invoice for Bob.',
        'repaired_title': 'Peer connection restored.',
        'repaired_story': 'Alice reconnected to Router. The same channel is active and balances are unchanged. Verify the path by paying a fresh invoice for Bob.',
        'explanation': 'Alice’s only peer is absent and her stored channel is inactive. Its capacity and balances remain unchanged. The disconnected channel cannot carry the payment; the failure enum alone does not establish this cause.',
        'repairs': {
            'fund': {
                'label': 'Add more balance without reconnecting',
                'correct': False,
                'feedback': 'More balance does not restore the disconnected transport. The existing channel already has enough balance for this controlled payment.',
            },
            'reconnect': {'label': 'Reconnect Alice to Router', 'correct': True},
        },
        'repair_action': 'Reconnect the existing peer',
    },
    'expired-invoice': {
        'title': 'Expired invoice',
        'description': 'Invoice validity and submission time',
        'intro': 'Compare invoice expiry with submission time and distinguish rejection from a stored payment failure.',
        'lesson': EXPIRY_LESSON,
        'change': 'Create a three-second invoice, wait until it expires, then submit it exactly once.',
        'repaired_title': 'New invoice ready.',
        'repaired_story': 'Bob issued a new invoice. The expired invoice remains unpaid. Verify by paying the new invoice without changing channel balances or connectivity first.',
        'explanation': 'The invoice expired before submission. LND rejected the request before persisting a payment record. Channels stayed active and balances did not change. Missing history alone would not establish expiry.',
        'repairs': {
            'retry': {
                'label': 'Retry the original expired invoice',
                'correct': False,
                'feedback': 'Retrying does not extend a signed invoice’s validity. Ask Bob for a new invoice.',
            },
            'invoice': {'label': 'Request a new invoice from Bob', 'correct': True},
        },
        'repair_action': 'Issue a new invoice',
    },
}
