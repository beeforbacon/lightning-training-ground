'use strict';
// Stage 00, Lightning basics: concept illustrations only. Nothing here calls the API, runs a
// node or claims to show observed behavior; every amount is an example.
(() => {
  const {byId, element, setText} = LTG.dom;
  const sat = (value) => LTG.format.number(value) + ' sats';
  const PARTS = ['bitcoin', 'why', 'channel', 'through', 'node'];

  // ---- Part navigation (one part visible at a time, synced with the URL hash) ----
  function showPart(moveFocus) {
    const wanted = location.hash.slice(1);
    const part = PARTS.includes(wanted) ? wanted : PARTS[0];
    for (const id of PARTS) byId(id).hidden = id !== part;
    for (const link of document.querySelectorAll('.basics-parts a')) {
      if (link.dataset.part === part) link.setAttribute('aria-current', 'step');
      else link.removeAttribute('aria-current');
    }
    if (moveFocus) {
      byId(part + '-heading').focus({preventScroll: true});
      document.querySelector('.basics-parts').scrollIntoView({block: 'start'});
    }
  }

  // A channel drawn as segments on one scale: [{value, kind, label}], kinds styled in CSS.
  function renderBar(bar, capacity, segments) {
    // Stable segment order lets CSS interpolate from the previous split.
    segments.forEach(({value, kind}, index) => {
      let segment = bar.children[index];
      if (!segment) {
        segment = element('div', '', 'segment ' + kind);
        bar.append(segment);
      }
      segment.style.width = `${(100 * value) / capacity}%`;
    });
    bar.setAttribute('role', 'img');
    bar.setAttribute(
      'aria-label',
      segments
        .filter((s) => s.value > 0)
        .map((s) => `${s.label}: ${sat(s.value)}`)
        .join(', ')
    );
  }

  function renderAmounts(container, items) {
    container.replaceChildren(
      ...items.map(([label, value, kind]) => {
        const item = element('span', '', kind || '');
        item.append(element('small', label), element('strong', sat(value)));
        return item;
      })
    );
  }

  function renderCounts(container, items) {
    container.replaceChildren(
      ...items.map(([label, value]) => {
        const row = element('div');
        row.append(element('dt', label), element('dd', String(value)));
        return row;
      })
    );
  }

  // ---- 0.1 Why Lightning exists ----
  const why = {
    capacity: 100000,
    reset() {
      Object.assign(this, {
        blocks: [
          {label: 'Earlier payments'},
          {label: 'Earlier payments'},
          {label: 'Alice and Bob open a channel', open: true},
        ],
        waiting: [],
        alice: 60000,
        lnPayments: 0,
        onchainPayments: 0,
      });
      this.render('Pay Bob on-chain or over Lightning, in any order.');
    },
    payOnchain() {
      this.onchainPayments += 1;
      this.waiting.push({label: `Alice → Bob 5,000 · fee ≈ 300`, id: this.onchainPayments});
      this.render(
        'The payment is waiting for a block. Until a miner includes it, Bob can’t count on it.'
      );
    },
    mine() {
      const included = this.waiting.splice(0);
      this.blocks.push({
        label: included.length
          ? `${included.length} payment(s) from Alice`
          : 'Other people’s payments',
        ids: included.map((t) => t.id),
      });
      const height = this.blocks.length;
      this.render(
        included.length
          ? `Block ${height} includes Alice’s payment: 1 confirmation. Each later block adds one more.`
          : `Block ${height} added. Lightning payments don’t need it.`
      );
    },
    payLightning(amount, count) {
      const possible = Math.min(count, Math.floor(this.alice / amount));
      if (!possible) {
        this.render(
          'Alice’s side of the channel is empty, so she can’t send more until Bob pays her back.'
        );
        return;
      }
      this.alice -= possible * amount;
      this.lnPayments += possible;
      this.render(
        possible === 1
          ? 'Done as soon as Alice’s and Bob’s nodes agree on the new split. No new block, no miner fee.'
          : `${possible} payments done with no new block. None of them are recorded on Bitcoin.`
      );
    },
    render(message) {
      const chain = byId('why-chain');
      chain.replaceChildren(
        ...this.blocks.map((block, index) => {
          const height = index + 1;
          const confirmations = this.blocks.length - index;
          const el = element(
            'div',
            '',
            'block' + (block.open ? ' open' : '') + (block.ids?.length ? ' mine' : '')
          );
          el.append(element('small', `BLOCK ${height}`), element('span', block.label));
          if (block.ids?.length)
            el.append(
              element('em', `${confirmations} confirmation${confirmations === 1 ? '' : 's'}`)
            );
          return el;
        })
      );
      chain.scrollLeft = chain.scrollWidth;
      const waiting = byId('why-waiting');
      waiting.replaceChildren(
        ...(this.waiting.length
          ? this.waiting.map((t) => element('span', t.label + ' sats', 'tx-chip'))
          : [element('span', 'Nothing waiting', 'empty')])
      );
      const bob = this.capacity - this.alice;
      renderBar(byId('why-bar'), this.capacity, [
        {value: this.alice, kind: 'alice', label: 'Alice’s side'},
        {value: bob, kind: 'bob', label: 'Bob’s side'},
      ]);
      renderAmounts(byId('why-amounts'), [
        ['Alice’s side', this.alice, 'alice'],
        ['Bob’s side', bob, 'bob'],
      ]);
      renderCounts(byId('why-counts'), [
        ['Blocks', this.blocks.length],
        ['On-chain payments', this.onchainPayments],
        ['Lightning payments', this.lnPayments],
        ['Bitcoin transactions for Lightning payments', 0],
      ]);
      const lnDisabled = this.alice < 5000;
      const manyDisabled = this.alice < 1000;
      if (lnDisabled && document.activeElement === byId('why-ln')) {
        (manyDisabled ? byId('why-reset') : byId('why-ln-many')).focus();
      } else if (manyDisabled && document.activeElement === byId('why-ln-many')) {
        byId('why-reset').focus();
      }
      byId('why-ln').disabled = lnDisabled;
      byId('why-ln-many').disabled = manyDisabled;
      setText(byId('why-status'), message);
    },
  };

  // ---- 0.2 A channel is a shared balance ----
  // Each payment creates a new signed version of the split; older versions are cancelled.
  const channel = {
    capacity: 100000,
    amount: 10000,
    reset() {
      Object.assign(this, {
        alice: this.capacity,
        versions: [this.capacity],
        closed: null,
        moved: 0,
      });
      this.render(
        'Alice put in all 100,000 sats, so it all starts on her side. Bob can’t pay yet.'
      );
    },
    pay(from) {
      const to = from === 'alice' ? 'bob' : 'alice';
      const names = {alice: 'Alice', bob: 'Bob'};
      const available = from === 'alice' ? this.alice : this.capacity - this.alice;
      if (this.amount > available) {
        const side = from === 'alice' ? 'her' : 'his';
        this.render(
          `${names[from]} has only ${sat(available)} on ${side} side. A channel can’t send more than the sender’s side.`
        );
        return;
      }
      this.alice += from === 'alice' ? -this.amount : this.amount;
      this.versions.push(this.alice);
      this.moved += this.amount;
      this.render(
        `${names[from]} paid ${names[to]} ${sat(this.amount)}. Both signed version ${this.versions.length} of the split and cancelled the old one. Nothing was recorded on Bitcoin.`
      );
    },
    close() {
      this.closed = {kind: 'normal', alice: this.alice, bob: this.capacity - this.alice};
      this.render(
        `Closing records the latest split on Bitcoin: Alice gets ${sat(this.alice)}, Bob gets ${sat(this.capacity - this.alice)}, minus the closing fee.`
      );
    },
    cheat() {
      const old = this.versions.slice(0, -1);
      const best = Math.max(...old);
      const version = old.indexOf(best) + 1;
      this.closed = {kind: 'penalty', alice: 0, bob: this.capacity, version, claimed: best};
      this.render(
        `Alice broadcasts version ${version}, where she had ${sat(best)}. Her share is time-locked, so Bob’s node spots the cancelled version and takes all ${sat(this.capacity)}.`
      );
    },
    render(message) {
      const shownAlice = this.closed ? this.closed.alice : this.alice;
      const shownBob = this.closed ? this.closed.bob : this.capacity - this.alice;
      renderBar(byId('channel-bar'), this.capacity, [
        {value: shownAlice, kind: 'alice', label: 'Alice’s side'},
        {value: shownBob, kind: 'bob', label: 'Bob’s side'},
      ]);
      byId('channel-bar').classList.toggle('closed', Boolean(this.closed));
      renderAmounts(byId('channel-amounts'), [
        [this.closed ? 'Alice gets' : 'Alice can send', shownAlice, 'alice'],
        [this.closed ? 'Bob gets' : 'Bob can send', shownBob, 'bob'],
      ]);
      setText(
        byId('channel-capacity'),
        this.closed
          ? 'Channel closed · the funds are back on-chain'
          : `Capacity ${sat(this.capacity)} · stays the same`
      );

      // The signed versions: latest kept by both, up to three older ones shown as cancelled.
      const count = this.versions.length;
      const numbers = [];
      for (let n = count; n >= 1 && numbers.length < 4; n -= 1) numbers.push(n);
      const cheatedVersion = this.closed?.kind === 'penalty' ? this.closed.version : null;
      if (cheatedVersion && !numbers.includes(cheatedVersion)) numbers[3] = cheatedVersion;
      const shown = numbers.map((number) => ({number, alice: this.versions[number - 1]}));
      const hiddenCount = count - shown.length;
      byId('channel-versions').replaceChildren(
        element('span', 'SIGNED VERSIONS OF THE SPLIT', 'versions-label'),
        ...shown.map(({number, alice}) => {
          const latest = number === count;
          const cheated = this.closed?.kind === 'penalty' && number === this.closed.version;
          const card = element(
            'div',
            '',
            'version' + (latest ? ' latest' : ' cancelled') + (cheated ? ' cheated' : '')
          );
          card.append(
            element('small', `VERSION ${number}`),
            element('span', `Alice ${sat(alice)} · Bob ${sat(this.capacity - alice)}`),
            element(
              'em',
              cheated
                ? 'Cancelled, but broadcast by Alice'
                : latest
                  ? 'Latest · signed by both · kept off-chain'
                  : 'Cancelled'
            )
          );
          return card;
        }),
        ...(hiddenCount > 0
          ? [element('span', `+ ${hiddenCount} more, cancelled`, 'versions-more')]
          : [])
      );

      const blocks = [['Open', 'Alice locks 100,000 sats into a 2-of-2 multisig']];
      if (this.closed?.kind === 'normal') {
        blocks.push(['Close', `Alice ${sat(this.closed.alice)} · Bob ${sat(this.closed.bob)}`]);
      } else if (this.closed?.kind === 'penalty') {
        blocks.push(['Old version', `Alice claims ${sat(this.closed.claimed)} (time-locked)`]);
        blocks.push(['Penalty', `Bob takes all ${sat(this.capacity)}`]);
      }
      byId('channel-chain').replaceChildren(
        element('span', 'BITCOIN', 'mini-chain-label'),
        ...blocks.map(([title, text]) => {
          const kind = title === 'Open' ? ' open' : title === 'Penalty' ? ' penalty' : ' close';
          const el = element('div', '', 'block' + kind);
          el.append(element('small', title.toUpperCase()), element('span', text));
          return el;
        }),
        ...(this.closed
          ? []
          : [
              element(
                'span',
                `${count - 1} payment${count === 2 ? '' : 's'} in between · not recorded on Bitcoin`,
                'mini-chain-gap'
              ),
            ])
      );
      renderCounts(byId('channel-counts'), [
        ['Payments', count - 1],
        ['Capacity', sat(this.capacity)],
        ['Total moved', sat(this.moved)],
        ['Bitcoin transactions', 1 + (this.closed?.kind === 'normal' ? 1 : this.closed ? 2 : 0)],
      ]);
      for (const id of ['channel-a2b', 'channel-b2a', 'channel-close']) {
        byId(id).disabled = Boolean(this.closed);
      }
      byId('channel-cheat').disabled = Boolean(this.closed) || count < 2;
      for (const button of document.querySelectorAll('.amount-choice button')) {
        button.disabled = Boolean(this.closed);
        button.setAttribute('aria-pressed', String(Number(button.dataset.amount) === this.amount));
      }
      setText(byId('channel-status'), message);
    },
  };

  // ---- 0.3 Paying through a node you don't trust ----
  const AMOUNT = 10000;
  const FEE = 10;
  const STEP_LABELS = [
    'Bob makes a secret',
    'Alice locks sats to Router',
    'Router locks sats to Bob',
    'Bob decides',
  ];
  const through = {
    reset() {
      Object.assign(this, {
        step: 0,
        ar: {alice: 50000, router: 50000},
        rb: {router: 50000, bob: 50000},
        lockAR: 0,
        lockRB: 0,
        outcome: null,
      });
      this.render(
        'Bob wants 10,000 sats. Alice can reach him only through Router, and she doesn’t know or trust Router.'
      );
    },
    next() {
      this.step += 1;
      if (this.step === 1) {
        this.render(
          'Bob picks a random secret and sends Alice an invoice with its lock. Only Bob knows the secret.'
        );
      } else if (this.step === 2) {
        this.lockAR = AMOUNT + FEE;
        this.ar.alice -= this.lockAR;
        this.render(
          'Alice locks 10,010 sats toward Router: 10,000 for Bob plus Router’s fee. Router can claim them only by showing the secret.'
        );
      } else if (this.step === 3) {
        this.lockRB = AMOUNT;
        this.rb.router -= this.lockRB;
        this.render('Router locks 10,000 sats toward Bob with the same lock. Now Bob decides.');
      }
    },
    reveal() {
      this.rb.bob += this.lockRB;
      this.ar.router += this.lockAR;
      this.lockAR = this.lockRB = 0;
      this.outcome = 'paid';
      this.step = 4;
      this.render(
        'Bob shows the secret to claim 10,000 from Router; Router uses the same secret to claim 10,010 from Alice. Everyone is paid, and Router keeps 10 sats.'
      );
    },
    cancel() {
      this.ar.alice += this.lockAR;
      this.rb.router += this.lockRB;
      this.lockAR = this.lockRB = 0;
      this.outcome = 'cancelled';
      this.step = 4;
      this.render(
        'Bob cancels, so both locks are released. Nobody paid anything, and nobody lost anything.'
      );
    },
    routerKeeps() {
      this.ar.alice += this.lockAR;
      this.lockAR = 0;
      this.outcome = 'refunded';
      this.step = 4;
      this.render(
        'Router can’t claim Alice’s sats without the secret, and Bob reveals it only when he’s paid. At the deadline the lock expires and the sats go back to Alice.'
      );
    },
    render(message) {
      const steps = byId('through-steps');
      steps.replaceChildren(
        ...STEP_LABELS.map((label, index) => {
          const n = index + 1;
          const done = n < 4 ? this.step >= n : Boolean(this.outcome);
          const state = done ? 'done' : this.step + 1 === n ? 'current' : '';
          const item = element('li', '', state);
          item.append(element('span', String(n)), document.createTextNode(label));
          if (state === 'current') item.setAttribute('aria-current', 'step');
          return item;
        })
      );
      const lockLabel = 'Locked until the secret is shown';
      renderBar(byId('through-bar-ar'), 100000, [
        {value: this.ar.alice, kind: 'alice', label: 'Alice’s side'},
        {value: this.lockAR, kind: 'locked', label: lockLabel},
        {value: this.ar.router, kind: 'router', label: 'Router’s side'},
      ]);
      renderBar(byId('through-bar-rb'), 100000, [
        {value: this.rb.router, kind: 'router', label: 'Router’s side'},
        {value: this.lockRB, kind: 'locked', label: lockLabel},
        {value: this.rb.bob, kind: 'bob', label: 'Bob’s side'},
      ]);
      renderAmounts(byId('through-amounts-ar'), [
        ['Alice', this.ar.alice, 'alice'],
        ['Router', this.ar.router, 'router'],
      ]);
      renderAmounts(byId('through-amounts-rb'), [
        ['Router', this.rb.router, 'router'],
        ['Bob', this.rb.bob, 'bob'],
      ]);
      const lock = (amount) =>
        amount ? [element('span', `🔒 ${sat(amount)} locked`, 'lock-chip')] : [];
      byId('through-lock-ar').replaceChildren(...lock(this.lockAR));
      byId('through-lock-rb').replaceChildren(...lock(this.lockRB));

      const secret = byId('through-secret');
      const chips = [];
      if (this.step >= 1) {
        chips.push(
          element(
            'span',
            this.outcome === 'paid'
              ? '🔑 Secret: revealed (Alice’s receipt)'
              : '🔑 Secret: only Bob knows it',
            'secret-chip' + (this.outcome === 'paid' ? ' revealed' : '')
          ),
          element('span', '🔒 Lock: in Bob’s invoice, which Alice is paying', 'lock-chip')
        );
      }
      if (this.outcome) {
        const routerNet = this.ar.router - 50000 + (this.rb.router - 50000);
        chips.push(
          element(
            'span',
            routerNet
              ? `Router’s total change: +${LTG.format.number(routerNet)} sats`
              : 'Router’s total change: none',
            'net-chip'
          )
        );
      }
      secret.replaceChildren(...chips);

      const actions = byId('through-actions');
      const button = (label, handler, kind = 'action') => {
        const b = element('button', label, kind);
        b.addEventListener('click', () => {
          handler.call(this);
          const first = actions.querySelector('button');
          (first || byId('through-reset')).focus();
        });
        return b;
      };
      const buttons = [];
      if (this.step < 3)
        buttons.push(
          button(
            ['Bob makes a secret', 'Alice locks 10,010 sats', 'Router locks 10,000 sats'][
              this.step
            ] + ' →',
            this.next
          )
        );
      if (this.step === 2)
        buttons.push(
          button('What if Router just keeps Alice’s sats?', this.routerKeeps, 'action secondary')
        );
      if (this.step === 3) {
        buttons.push(
          button('Bob reveals the secret', this.reveal),
          button('Bob cancels', this.cancel, 'action secondary')
        );
      }
      actions.replaceChildren(...buttons);
      setText(byId('through-status'), message);
    },
  };

  // ---- 0.4 What Lightning node software is ----
  const NODE_PARTS = {
    ln: {
      title: 'Lightning node software',
      does: 'Holds the keys and an on-chain wallet, opens and closes channels, keeps connections to peers, and sends, receives and forwards payments.',
      matters: 'This is what you install, configure, update and back up. This course uses LND.',
    },
    btc: {
      title: 'Bitcoin node',
      does: 'Keeps its own copy of the Bitcoin blockchain, checks every transaction and broadcasts yours, including channel opens and closes.',
      matters:
        'The Lightning software depends on it to see what happens on Bitcoin. If it falls behind, so does your Lightning node.',
    },
    peers: {
      title: 'Peers',
      does: 'Other Lightning nodes yours connects to. Channels exist between peers, and payments travel across those channels.',
      matters:
        'Who you connect to, and whether they stay online, affects which payments you can make. Network foundations explores this on real nodes.',
    },
    chain: {
      title: 'Bitcoin network',
      does: 'Records channel opens and closes. Payments inside channels never appear here.',
      matters: 'Opening and closing channels costs on-chain fees and waits for confirmations.',
    },
    you: {
      title: 'You and your apps',
      does: 'You control the node with commands (in LND, a tool called lncli) or through apps and dashboards that talk to it.',
      matters:
        'Access to the node means access to its money, so who can control it is a security decision.',
    },
  };
  function showNodePart(id) {
    const info = NODE_PARTS[id];
    for (const b of document.querySelectorAll('.stack-part')) {
      b.setAttribute('aria-pressed', String(b.dataset.partId === id));
    }
    const detail = byId('node-detail');
    const doesBlock = element('div');
    doesBlock.append(element('h5', 'What it does'), element('p', info.does));
    const mattersBlock = element('div');
    mattersBlock.append(element('h5', 'Why it matters to you'), element('p', info.matters));
    detail.replaceChildren(element('h4', info.title), doesBlock, mattersBlock);
  }
  function showView(view) {
    for (const b of document.querySelectorAll('[data-view]')) {
      b.setAttribute('aria-pressed', String(b.dataset.view === view));
    }
    byId('duty-operator').hidden = view !== 'operator';
    byId('duty-manager').hidden = view !== 'manager';
  }

  // ---- Wiring ----
  document.addEventListener('DOMContentLoaded', () => {
    showPart(false);
    window.addEventListener('hashchange', () => showPart(true));

    why.reset();
    byId('why-onchain').addEventListener('click', () => why.payOnchain());
    byId('why-mine').addEventListener('click', () => why.mine());
    byId('why-ln').addEventListener('click', () => why.payLightning(5000, 1));
    byId('why-ln-many').addEventListener('click', () => why.payLightning(1000, 10));
    byId('why-reset').addEventListener('click', () => why.reset());

    channel.reset();
    for (const button of document.querySelectorAll('.amount-choice button')) {
      button.addEventListener('click', () => {
        channel.amount = Number(button.dataset.amount);
        channel.render(`Amount set to ${sat(channel.amount)}.`);
      });
    }
    byId('channel-a2b').addEventListener('click', () => channel.pay('alice'));
    byId('channel-b2a').addEventListener('click', () => channel.pay('bob'));
    byId('channel-close').addEventListener('click', () => {
      channel.close();
      byId('channel-reset').focus();
    });
    byId('channel-cheat').addEventListener('click', () => {
      channel.cheat();
      byId('channel-reset').focus();
    });
    byId('channel-reset').addEventListener('click', () => channel.reset());
    byId('channel-trivia-toggle').addEventListener('click', (event) => {
      const answer = byId('channel-trivia-answer');
      answer.hidden = !answer.hidden;
      event.currentTarget.setAttribute('aria-expanded', String(!answer.hidden));
      event.currentTarget.textContent = answer.hidden ? 'Show the answer' : 'Hide the answer';
    });

    through.reset();
    byId('through-reset').addEventListener('click', () => through.reset());

    showNodePart('ln');
    for (const b of document.querySelectorAll('.stack-part')) {
      b.addEventListener('click', () => showNodePart(b.dataset.partId));
    }
    for (const b of document.querySelectorAll('[data-view]')) {
      b.addEventListener('click', () => showView(b.dataset.view));
    }
  });
})();
