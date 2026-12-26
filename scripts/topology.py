"""The fixed three-node teaching topology, named once for every script."""

# Disposable regtest nodes, in startup order. Alice pays Bob through Router.
NODES = ('alice', 'router', 'bob')
# Selectable peer pairs in the foundations lesson (key -> left, right).
PAIRS = {
    'alice-router': ('alice', 'router'),
    'router-bob': ('router', 'bob'),
    'alice-bob': ('alice', 'bob'),
}
