'use strict';
const {byId, element, setText, showMessage, renderModeBanner} = LTG.dom;
const {LoadError, request, postAction, staticBuild, liveNeedsLab} = LTG.api;
const {sat, nodeName, nodeNames} = LTG.format;
const pairs = ['alice-router', 'router-bob', 'alice-bob'];
const liveRequested = new URLSearchParams(location.search).get('mode') === 'live';
let recording,
  mode = liveRequested && !staticBuild ? 'live' : 'recorded';
let recordedLog,
  renderedTraceKey = '';
let recordedKey = '110',
  selectedPair = 'alice-bob',
  selectedNode,
  liveAvailable = false;
let live,
  config,
  polling,
  posting = false,
  beforeAction,
  lastAction,
  notice = '',
  actionIssue = '',
  parkedFrom;
const pairName = (pair) => pair.split('-').map(nodeName).join(' ↔ ');
// A recorded trace carries the observation it produced; fall back to the state's snapshot.
const snapshot = () =>
  mode === 'recorded'
    ? recordedLog?.result_snapshot?.key === recordedKey
      ? recordedLog.result_snapshot
      : recording?.snapshots[recordedKey]
    : live?.snapshot;
const activeSession = () => live && ['starting', 'ready', 'stopping'].includes(live.phase);

function showError(message = '') {
  showMessage('foundation-error', message);
}
// Keyboard focus must not fall to <body> when the focused control is disabled or hidden:
// park it on the pair heading. A briefly disabled control gets focus back once usable again;
// a hidden one (start/stop) does not, so focus never jumps to it later unasked.
function setUnavailable(id, unavailable, property = 'disabled') {
  const control = byId(id);
  if (unavailable && control === document.activeElement) {
    parkedFrom = property === 'disabled' ? id : undefined;
    byId('pair-title').focus();
  }
  control[property] = unavailable;
}
function restoreFocus() {
  const control = parkedFrom && byId(parkedFrom);
  if (!control || control.hidden || document.activeElement !== byId('pair-title'))
    parkedFrom = undefined;
  else if (!control.disabled) {
    parkedFrom = undefined;
    control.focus();
  }
}
function validateRecording(data) {
  if (
    data.schema_version !== 1 ||
    data.lesson_id !== 'network-foundations' ||
    data.initial_key !== '110' ||
    data.provenance?.kind !== 'recorded_regtest_states' ||
    !data.provenance.lifecycle_checks?.run_data_removed ||
    !data.provenance.lifecycle_checks?.listeners_released ||
    !Object.values(data.provenance.lifecycle_checks).every((value) => value === true)
  ) {
    throw new Error('The recorded demo needs a complete verified regtest recording.');
  }
  if (
    data.command_schema_version !== 2 ||
    !data.command_previews ||
    Object.keys(data.transitions || {}).length !== 24 ||
    Object.keys(data.reset_examples || {}).length !== 8 ||
    Object.keys(data.inspect_examples || {}).length !== 8 ||
    !data.initial_checks?.entries?.length ||
    [
      data.initial_checks,
      ...Object.values(data.transitions),
      ...Object.values(data.reset_examples),
      ...Object.values(data.inspect_examples),
    ].some(
      (log) =>
        log.state !== 'complete' ||
        !log.passes?.at(-1)?.converged ||
        log.result_snapshot?.key !== log.to_key
    )
  ) {
    throw new Error('The recording is missing observed command traces.');
  }
  for (let number = 0; number < 8; number++) {
    const key = number.toString(2).padStart(3, '0');
    const state = data.snapshots?.[key];
    if (
      state?.key !== key ||
      state.network !== 'regtest' ||
      !state.observed_at_utc ||
      !state.unchanged_channels_and_balances ||
      state.links?.length !== 3 ||
      state.links.some(
        (link, index) =>
          link.id !== pairs[index] ||
          link.connected !== (key[index] === '1') ||
          link.channel_count !== (index < 2 ? 1 : 0) ||
          link.active !== (index < 2 && key[index] === '1') ||
          link.capacity_sat !== (index < 2 ? 1000000 : 0)
      ) ||
      !state.node_info
    ) {
      throw new Error('A recorded connection state is missing or inconsistent.');
    }
  }
}
function selectPair(pair) {
  selectedPair = pair;
  byId('pair-select').value = pair;
  render();
}
function counts(state) {
  return [
    state.links.filter((link) => link.connected).length,
    state.links.reduce((sum, link) => sum + link.channel_count, 0),
    state.links.filter((link) => link.active).length,
  ];
}
function render() {
  const state = snapshot();
  const ready =
    mode === 'recorded'
      ? Boolean(recording)
      : liveAvailable && live?.phase === 'ready' && !live.busy;
  const blocked = posting || !ready;
  const selected = state?.links.find((link) => link.id === selectedPair);
  renderModeBanner(
    {
      recorded: 'practice-mode',
      live: 'foundation-live-mode',
      label: 'foundation-mode-label',
      description: 'foundation-mode-description',
    },
    mode === 'live',
    mode === 'recorded'
      ? 'Explore a recording without running nodes or sending payments.'
      : 'Your controls act on disposable Bitcoin Core and LND nodes. Changes appear only after the nodes confirm them.'
  );
  setUnavailable('practice-mode', posting || activeSession());
  setUnavailable('foundation-live-mode', posting);
  LTG.dom.showWorkspace(mode === 'live' || Boolean(recording));
  if (mode === 'recorded' && !recording) {
    setUnavailable('connection-action', true);
    return;
  }
  byId('network-map').classList.toggle('unobserved', !state);
  for (const pair of pairs) {
    const link = state?.links.find((item) => item.id === pair);
    const edge = byId('edge-' + pair);
    // Only animate a change between observed states, not startup or repeated polls.
    const previous = edge.dataset.mode === mode ? edge.dataset.peer : undefined;
    edge.dataset.mode = mode;
    const peer = link ? String(link.connected) : '';
    if (previous !== peer) {
      edge.classList.toggle('energized', previous === 'false' && peer === 'true');
      edge.dataset.peer = peer;
    }
    edge.classList.toggle('connected', Boolean(link?.connected));
    edge.classList.toggle('active', Boolean(link?.active));
    edge.classList.toggle('funded', Boolean(link?.channel_count));
    edge.classList.toggle('selected', pair === selectedPair);
    // No channel is drawn without observations. The unconnected third pair never has a funded line.
    // SVG elements have no `hidden` property; inline display is what hides the wire.
    edge.querySelectorAll('.funded-wire').forEach((wire) => {
      wire.style.display = link?.channel_count ? '' : 'none';
    });
    const button = document.querySelector(`[data-pair="${CSS.escape(pair)}"]`);
    button.setAttribute('aria-pressed', String(pair === selectedPair));
    button.querySelector('.map-peer-status').textContent = link
      ? link.connected
        ? 'Peer: connected'
        : 'Peer: disconnected'
      : 'Peer: Not observed';
    const channelLabel = button.querySelector('.map-channel-status');
    channelLabel.textContent = link
      ? `Channel: ${link.channel_count ? (link.active ? 'Active' : 'Inactive') : 'None'}`
      : 'Channel: Not observed';
    channelLabel.dataset.state = !link
      ? 'unknown'
      : !link.channel_count
        ? 'none'
        : link.active
          ? 'active'
          : 'inactive';
  }
  for (const button of document.querySelectorAll('[data-node]')) {
    button.classList.toggle('isolated', state?.peers[button.dataset.node].length === 0);
    button.setAttribute('aria-pressed', String(button.dataset.node === selectedNode));
  }
  const totals = state ? counts(state) : ['—', '—', '—'];
  ['peer-count', 'funded-count', 'active-count'].forEach((id, index) => {
    byId(id).textContent = totals[index];
  });
  byId('map-description').textContent = state
    ? `Three Lightning nodes share a Bitcoin Core regtest backend. ${totals[0]} peer connections, ${totals[1]} funded channels, ${totals[2]} active channels. ` +
      state.links
        .map(
          (link) =>
            `${pairName(link.id)}: peer connection ${link.connected ? 'present' : 'absent'}; ${link.channel_count ? (link.active ? 'active funded channel' : 'inactive funded channel') : 'no direct channel'}.`
        )
        .join(' ')
    : mode === 'recorded'
      ? 'Recording unavailable.'
      : 'Start the live lab to inspect the network.';
  byId('network-status').textContent =
    mode === 'recorded'
      ? 'Verified recording'
      : !liveAvailable
        ? 'LIVE STATE UNAVAILABLE'
        : live?.phase === 'ready'
          ? live.busy
            ? 'CHECKING NODES'
            : 'LAST CHECKED STATE'
          : state
            ? 'LAST OBSERVED · SESSION ENDED'
            : 'AWAITING LIVE NODES';

  byId('pair-funded').classList.toggle(
    'inactive',
    Boolean(selected?.channel_count && !selected.active)
  );
  byId('pair-connected').textContent = selected
    ? selected.connected
      ? 'Connected'
      : 'Disconnected'
    : 'Not observed';
  byId('pair-funded').classList.toggle('active', Boolean(selected?.active));
  byId('pair-capacity').textContent = selected?.channel_count ? sat(selected.capacity_sat) : '—';
  byId('pair-funded').textContent = selected
    ? selected.channel_count
      ? selected.active
        ? 'Active'
        : 'Inactive'
      : 'None'
    : 'Not observed';
  setText(
    byId('pair-explanation'),
    !selected
      ? 'Start the live lab to inspect and change this pair.'
      : !selected.channel_count
        ? selected.connected
          ? 'The nodes can now communicate. Connecting them didn’t open a channel or move funds.'
          : 'Connect the peers. Does the channel count change?'
        : selected.active
          ? 'These peers are connected and share a funded channel. Disconnect them to see what happens to that channel.'
          : 'The channel is inactive, but its capacity and balances are unchanged. Reconnect the peers to reactivate it.'
  );
  byId('pair-next').hidden = !(selected?.channel_count && !selected.active);
  byId('connection-action').textContent = selected
    ? `${selected.connected ? 'Disconnect' : selected.channel_count ? 'Reconnect' : 'Connect'} ${selectedPair
        .split('-')
        .map(nodeName)
        .join(' & ')}`
    : 'Prepare live nodes first';
  setUnavailable('connection-action', blocked);
  setUnavailable('restore-network', blocked);
  byId('inspect-network').hidden = false;
  byId('inspect-network').textContent = mode === 'live' ? 'Check nodes' : 'View node checks';
  setUnavailable('inspect-network', blocked);
  setUnavailable(
    'start-foundation',
    mode !== 'live' ||
      !live ||
      !(
        ['idle', 'complete'].includes(live.phase) ||
        (live.phase === 'failed' && live.restart_allowed)
      ),
    'hidden'
  );
  const cleanup =
    mode === 'live' && ['complete', 'failed'].includes(live?.phase) ? live.cleanup : null;
  byId('foundation-cleanup').hidden = !(
    mode === 'live' && ['complete', 'failed'].includes(live?.phase)
  );
  byId('foundation-cleanup').textContent = !cleanup
    ? 'Cleanup checks: not confirmed.'
    : 'Cleanup checks: ' +
      [
        ['owned_processes_stopped', 'processes stopped'],
        ['listeners_released', 'listeners released'],
        ['run_data_removed', 'run data removed'],
      ]
        .map(
          ([key, label]) =>
            `${label} ${cleanup[key] === true ? '✓' : cleanup[key] === false ? '✗ (kept privately)' : '—'}`
        )
        .join(' · ');
  setUnavailable('start-foundation', posting || !liveAvailable);
  setUnavailable('stop-foundation', mode !== 'live' || !activeSession(), 'hidden');
  setUnavailable('stop-foundation', posting || live?.phase === 'stopping');
  setText(
    byId('foundation-operation'),
    notice || (mode === 'recorded' ? '' : live?.message || 'Connecting to the local backend…')
  );
  if (selectedNode && state) {
    const info = state.node_info?.[selectedNode];
    const channels = state.links.filter(
      (link) => link.channel_count && (link.left === selectedNode || link.right === selectedNode)
    ).length;
    setText(
      byId('node-inspection'),
      info
        ? `${nodeName(selectedNode)} · lncli getinfo reports num_peers ${info.num_peers}, num_active_channels ${info.num_active_channels}, num_inactive_channels ${info.num_inactive_channels}. Peers and channels are counted separately: a peer can exist without a channel, and a channel can exist without a connected peer.`
        : `${nodeName(selectedNode)} uses the shared Bitcoin Core backend. Connected peers: ${state.peers[selectedNode].length}. Funded channels: ${channels}. These counts describe different things.`
    );
  } else {
    setText(
      byId('node-inspection'),
      'Each Lightning node uses the Bitcoin backend. Select a node to inspect it, or select a pair to change its connection.'
    );
  }
  const provenance = mode === 'recorded' ? recording?.provenance : live;
  byId('foundation-provenance').textContent = state
    ? `${mode === 'recorded' ? 'Recorded observation' : 'Last live observation'}: ${state.observed_at_utc}. Source: ${state.source}. LND ${provenance?.versions?.lnd || 'version unavailable'}; Bitcoin Core ${provenance?.versions?.bitcoin || 'version unavailable'}.` +
      (mode === 'recorded'
        ? ` Recording: ${recording.provenance.source} (SHA-256 ${recording.provenance.source_sha256}), all 24 connection changes plus reset and checks from all eight states captured on real nodes.`
        : ' A snapshot, not continuous monitoring; Check nodes inspects again.')
    : mode === 'recorded'
      ? 'Recording unavailable.'
      : 'No live observations yet. The recorded demo remains available without running nodes.';
  const rows = (state?.links || []).map((link) => {
    const row = element('tr');
    for (const value of [
      pairName(link.id),
      link.connected ? 'Connected' : 'No peer connection',
      link.channel_count ? (link.active ? 'Active' : 'Inactive') : 'None',
      sat(link.capacity_sat),
    ])
      row.append(element('td', value));
    return row;
  });
  byId('foundation-evidence-rows').replaceChildren(...rows);
  renderCommands();
  restoreFocus();
}
function describeChange(previous, current, action, pair) {
  const prefix = mode === 'recorded' ? 'Recorded result: ' : '';
  if (action === 'reset')
    return (
      prefix +
      'Starting connections restored: Alice ↔ Router ↔ Bob. The two funded channels are unchanged.'
    );
  if (action === 'inspect')
    return mode === 'recorded'
      ? 'Recorded result: the captured checks of all three nodes for this state.'
      : 'Peer and channel state checked again on all three nodes.';
  if (!previous || !current || !pair) return '';
  const from = previous.links.find((link) => link.id === pair);
  const to = current.links.find((link) => link.id === pair);
  return (
    prefix +
    `${pairName(pair)}: peer connection ${from.connected ? 'connected' : 'not connected'} → ${to.connected ? 'connected' : 'not connected'}. Funded channels: ${from.channel_count} → ${to.channel_count}.` +
    (to.channel_count
      ? ` The channel is ${to.active ? 'active' : 'inactive'}.`
      : ' No channel was created.')
  );
}
async function poll() {
  clearTimeout(polling);
  try {
    const next = await request('api/foundations/state');
    if (mode !== 'live') return;
    live = next;
    liveAvailable = true;
    if (!live.busy && beforeAction) {
      // An unverified change keeps the server's message, which never claims success.
      notice =
        live.phase === 'ready' && live.last_action?.verified !== false
          ? describeChange(beforeAction, live.snapshot, lastAction.action, lastAction.pair)
          : '';
      beforeAction = undefined;
    }
    if (live.busy || live.phase !== 'ready') notice = '';
    showError(actionIssue);
    render();
  } catch (error) {
    if (mode !== 'live') return;
    liveAvailable = false;
    showError(
      'Live state unavailable. Live mode needs the local lab server; see Setup & help or use the recorded demo.' +
        (activeSession() ? ' The live session may still be running.' : '')
    );
    for (const id of [
      'connection-action',
      'restore-network',
      'inspect-network',
      'start-foundation',
    ])
      setUnavailable(id, true);
    byId('network-status').textContent = 'LIVE STATE UNAVAILABLE';
  }
  if (mode === 'live') polling = setTimeout(poll, 900);
}
async function act(action, pair) {
  if (posting) return;
  actionIssue = '';
  showError();
  if (mode === 'recorded') {
    if (!recording) return;
    const previous = snapshot();
    if (action === 'reset') recordedKey = recording.initial_key;
    else if (pair) {
      const bits = recordedKey.split('');
      bits[pairs.indexOf(pair)] = action === 'connect' ? '1' : '0';
      recordedKey = bits.join('');
    }
    recordedLog =
      action === 'reset'
        ? recording.reset_examples[previous.key]
        : action === 'inspect'
          ? recording.inspect_examples[previous.key]
          : recording.transitions[previous.key + '>' + recordedKey];
    renderedTraceKey = '';
    notice = describeChange(previous, snapshot(), action, pair);
    render();
    return;
  }
  if (!liveAvailable || !live || (live.busy && action !== 'stop')) return;
  posting = true;
  clearTimeout(polling);
  beforeAction = live.snapshot;
  lastAction = {action, pair};
  notice = '';
  render();
  try {
    if (action === 'start') config = undefined;
    config = config || (await request('api/config'));
    const payload = {action, operation_id: live.operation_id, revision: live.revision};
    if (pair) payload.pair = pair;
    live = await postAction('api/foundations/action', config.csrf_token, payload);
  } catch (error) {
    // Reconcile state without retrying any mutation, including ambiguous network failures.
    // Drop the cached CSRF token so a server restart does not leave the tab stuck on 403.
    config = undefined;
    beforeAction = undefined;
    actionIssue = error.message;
  } finally {
    posting = false;
    render();
    await poll();
  }
}
async function setMode(next) {
  if (next === 'live' && staticBuild) {
    showError(liveNeedsLab);
    return;
  }
  if (mode === next) return;
  if (next === 'recorded' && activeSession()) {
    showError('Stop the live session before switching to the recorded demo.');
    return;
  }
  clearTimeout(polling);
  mode = next;
  notice = '';
  actionIssue = '';
  beforeAction = undefined;
  const url = new URL(location.href);
  if (mode === 'live') url.searchParams.set('mode', 'live');
  else url.searchParams.delete('mode');
  history.replaceState(null, '', url);
  showError(mode === 'recorded' && !recording ? 'The recording could not be loaded.' : '');
  render();
  if (mode === 'live') await poll();
}
byId('retry-recording').addEventListener('click', () => location.reload());
byId('practice-mode').addEventListener('click', () => setMode('recorded'));
byId('foundation-live-mode').addEventListener('click', () => setMode('live'));
byId('pair-select').addEventListener('change', (event) => selectPair(event.target.value));
document
  .querySelectorAll('[data-pair]')
  .forEach((button) => button.addEventListener('click', () => selectPair(button.dataset.pair)));
document.querySelectorAll('[data-try]').forEach((button) =>
  button.addEventListener('click', () => {
    selectPair(button.dataset.try);
    byId('pair-select').focus();
  })
);
document.querySelectorAll('[data-node]').forEach((button) =>
  button.addEventListener('click', () => {
    selectedNode = button.dataset.node;
    render();
  })
);
byId('connection-action').addEventListener('click', () => {
  const link = snapshot()?.links.find((item) => item.id === selectedPair);
  if (link) act(link.connected ? 'disconnect' : 'connect', selectedPair);
});
byId('restore-network').addEventListener('click', () => act('reset'));
byId('inspect-network').addEventListener('click', () => act('inspect'));
byId('start-foundation').addEventListener('click', () => act('start'));
byId('stop-foundation').addEventListener('click', () => act('stop'));

function commandPreviewSource() {
  return mode === 'live' && liveAvailable && live?.phase === 'ready' && live.command_previews
    ? live.command_previews
    : recording?.command_previews;
}
function plannedCommands(action) {
  const state = snapshot(),
    source = commandPreviewSource();
  if (!source) return [];
  const read = (method) =>
    ['alice', 'router', 'bob'].map((node) => ({
      node,
      command: `lncli --network=regtest ${method}`,
    }));
  const observed = () => [...read('listchannels'), ...read('listpeers'), ...read('getinfo')];
  if (action === 'inspect') return observed();
  if (action === 'connection') {
    const link = state?.links.find((item) => item.id === selectedPair);
    return [
      ...read('listpeers'),
      source[selectedPair][link?.connected ? 'disconnect' : 'connect'],
      ...observed(),
    ];
  }
  if (action === 'reset' && state) {
    return pairs.flatMap((pair, index) => [
      ...read('listpeers'),
      ...(state.key[index] !== '110'[index]
        ? [source[pair]['110'[index] === '1' ? 'connect' : 'disconnect']]
        : []),
      ...observed(),
    ]);
  }
  return [];
}
function peerLabel(key) {
  const placeholder = /^\$([A-Z]+)_PUBKEY$/.exec(key || '');
  if (placeholder) return nodeNames[placeholder[1].toLowerCase()] || key;
  const alias = Object.entries(live?.node_targets || {}).find(
    ([, target]) => target.pubkey === key
  )?.[0];
  return alias ? nodeName(alias) : String(key).slice(0, 10) + '…';
}
// Trace entries carry no method field. The lncli subcommand is the first word after `lncli` that is
// not an option; this assumes options use the `--name=value` form, as every captured command does.
const methodOf = (command) =>
  command
    .split(/\s+/)
    .slice(1)
    .find((word) => !word.startsWith('-'));
// Compare a read with the same node's previous read of the same kind in this trace.
function readChange(entry, previous) {
  if (!previous || entry.outcome !== 'returned' || previous.outcome !== 'returned') return '';
  const kind = methodOf(entry.command),
    before = previous.output,
    after = entry.output;
  if (kind === 'listpeers') {
    const was = new Set(before.peers.map((peer) => peer.pub_key)),
      now = new Set(after.peers.map((peer) => peer.pub_key));
    return [
      ...[...now]
        .filter((key) => !was.has(key))
        .map((key) => `${peerLabel(key)} now listed as a peer`),
      ...[...was]
        .filter((key) => !now.has(key))
        .map((key) => `${peerLabel(key)} no longer listed as a peer`),
    ].join('; ');
  }
  if (kind === 'listchannels') {
    const prior = Object.fromEntries(
      before.channels.map((channel) => [channel.remote_pubkey, channel])
    );
    return after.channels
      .filter(
        (channel) =>
          prior[channel.remote_pubkey] && prior[channel.remote_pubkey].active !== channel.active
      )
      .map(
        (channel) =>
          `channel with ${peerLabel(channel.remote_pubkey)}: active ${prior[channel.remote_pubkey].active} → ${channel.active}`
      )
      .join('; ');
  }
  if (kind === 'getinfo') {
    return ['num_peers', 'num_active_channels', 'num_inactive_channels']
      .filter((field) => (before[field] ?? 0) !== (after[field] ?? 0))
      .map((field) => `${field} ${before[field] ?? 0} → ${after[field] ?? 0}`)
      .join('; ');
  }
  return '';
}
// Account for capacity that is in neither balance. Balances are whole sat truncated
// from msat, so together they can lose at most 1 sat.
function capacityNote(output) {
  return (output?.channels || [])
    .filter((channel) => channel.commit_fee !== undefined)
    .map((channel) => {
      const capacity = Number(channel.capacity),
        local = Number(channel.local_balance),
        remote = Number(channel.remote_balance);
      const fee = Number(channel.commit_fee),
        rest = capacity - local - remote - fee;
      const anchors =
        /ANCHOR|TAPROOT/.test(channel.commitment_type || '') && rest >= 660 && rest <= 661;
      return (
        `Channel with ${peerLabel(channel.remote_pubkey)}: ${sat(local)} local + ${sat(remote)} remote + ${sat(fee)} commitment fee` +
        (anchors
          ? ` + 660 sat in two 330-sat anchor outputs${rest > 660 ? ' + 1 sat of msat rounding' : ''} = ${sat(capacity)} capacity.`
          : `; ${sat(rest)} of the ${sat(capacity)} capacity is outside both balances and not itemized here.`)
      );
    })
    .join('\n');
}
function traceGroup(entry, log) {
  const where = entry.section && log.action === 'reset' ? `${pairName(entry.section)} · ` : '';
  if (entry.step === 'precheck')
    return [where + 'Read current peers before changing anything', 'neutral'];
  if (entry.step === 'change')
    return [where + 'The change: LND acknowledges it, then the nodes converge', 'change'];
  if (entry.step === 'info') return ['Version read', 'neutral'];
  const label = entry.step === 'recheck' ? 'Re-check after an unverified change' : 'Check';
  const pass = log.passes?.find((item) => item.number === entry.pass);
  if (!pass) return [`${where}${label} · pass ${entry.pass} · in progress`, 'neutral'];
  return pass.converged
    ? [`${where}${label} · pass ${pass.number} · converged`, 'converged']
    : [
        `${where}${label} · pass ${pass.number} · not yet converged (${pass.note}), so checked again`,
        'pending',
      ];
}
function renderTrace(log) {
  const items = [],
    lastRead = {};
  let group = '';
  (log?.entries || []).forEach((entry, index) => {
    const groupKey = `${entry.step}|${entry.section}|${entry.pass}`;
    if (groupKey !== group) {
      group = groupKey;
      const [label, tone] = traceGroup(entry, log);
      items.push(element('p', label, `trace-group trace-${tone}`));
    }
    const readKey = entry.node + '|' + methodOf(entry.command);
    const change =
      entry.output_scope === 'selected_json_fields' ? readChange(entry, lastRead[readKey]) : '';
    if (entry.output_scope === 'selected_json_fields') lastRead[readKey] = entry;
    const details = element('details', undefined, 'command-result');
    const summary = element('summary');
    summary.append(
      element('span', `${index + 1} · ${nodeName(entry.node)}`, 'command-node'),
      element('code', entry.command)
    );
    if (change) summary.append(element('span', 'Changed: ' + change, 'command-change'));
    if (entry.outcome !== 'returned')
      summary.append(element('span', 'Failed or unknown result', 'command-change command-failed'));
    details.append(summary);
    const scope =
      entry.outcome !== 'returned'
        ? 'Command failed or its result is unknown. No successful output is claimed.'
        : entry.output_scope === 'selected_json_fields'
          ? 'Selected fields from the returned JSON; other fields are omitted.'
          : 'Returned CLI response. “initiated” means LND accepted the request; the following checks show when it took effect.';
    details.append(
      element('p', scope, 'command-output-note'),
      element(
        'pre',
        entry.output === null
          ? 'No successful output captured.'
          : JSON.stringify(entry.output, null, 2)
      )
    );
    const capacity = methodOf(entry.command) === 'listchannels' ? capacityNote(entry.output) : '';
    if (capacity) details.append(element('p', capacity, 'command-output-note capacity-note'));
    details.append(element('p', entry.observed_at_utc, 'command-time'));
    items.push(details);
  });
  byId('command-results').replaceChildren(...items);
}
function renderCommands() {
  const source = commandPreviewSource(),
    state = snapshot();
  const connected = state?.links.find((item) => item.id === selectedPair)?.connected;
  const preview = source?.[selectedPair][connected ? 'disconnect' : 'connect'];
  byId('next-command-node').textContent = preview
    ? `${nodeName(preview.node)} · REGTEST`
    : 'WAITING FOR COMMAND DATA';
  byId('next-command').textContent = preview?.command || 'Command preview unavailable';
  const currentTargets =
    mode === 'live' && live?.command_previews && live?.phase === 'ready' && liveAvailable;
  byId('next-command-note').textContent = currentTargets
    ? 'Exact subcommand and arguments for this node. The lab adds its RPC, TLS and macaroon options.'
    : mode === 'recorded'
      ? 'In this recording, $NAME replaces a node key or port.'
      : 'Template until the live lab is ready.';
  const plan = plannedCommands(byId('command-plan-action').value);
  byId('command-plan').textContent = plan.length
    ? plan.map((entry) => `[${nodeName(entry.node)}] ${entry.command}`).join('\n')
    : 'Start the live lab to preview this operation for the current topology.';
  const log = mode === 'recorded' ? recordedLog : live?.command_log;
  const labels = {
    connect: 'Connect peers',
    disconnect: 'Disconnect peers',
    reset: 'Reset connections',
    inspect: 'Check nodes',
    initial_checks: 'Initial checks after lab preparation',
  };
  const versions = mode === 'recorded' ? recording?.provenance?.versions : live?.versions;
  byId('command-log-label').textContent =
    (mode === 'recorded'
      ? `RECORDED · ${recording?.provenance?.checked_at_utc?.slice(0, 10) || 'DATE UNKNOWN'}`
      : 'LIVE · YOUR DISPOSABLE NODES') +
    (versions?.lnd ? ` · LND ${versions.lnd.split(' ')[0]}` : '');
  byId('command-log-heading').textContent = log
    ? labels[log.action] || 'Node commands'
    : 'No node commands captured yet';
  byId('command-log-context').textContent = log
    ? (log.pair && log.from_key
        ? `${pairName(log.pair)}: ${log.from_key[pairs.indexOf(log.pair)] === '1' ? 'connected' : 'no peer connection'} → ${log.to_key ? (log.to_key[pairs.indexOf(log.pair)] === '1' ? 'connected' : 'no peer connection') : 'checking'}.`
        : log.action === 'reset'
          ? 'Restore the initial Alice ↔ Router ↔ Bob connections.'
          : log.action === 'inspect'
            ? 'Peer, channel and summary reads from all three nodes.'
            : '') +
      (log.state === 'failed'
        ? ' This operation was not verified. Later entries show what the nodes reported afterwards.'
        : log.state === 'running'
          ? ' Still running.'
          : '')
    : 'Start the live lab, then use the controls to capture commands and their results.';
  const key = log
    ? `${mode}:${log.id}:${log.entries.length}:${log.passes?.length}:${log.state}:${log.omitted_count}`
    : mode + ':none';
  if (key !== renderedTraceKey) {
    renderedTraceKey = key;
    renderTrace(log);
  }
  byId('command-count').textContent = log
    ? `${log.entries.length} command${log.entries.length === 1 ? '' : 's'} captured${log.omitted_count ? `; ${log.omitted_count} additional calls omitted` : ''}`
    : 'No commands yet';
}
byId('command-plan-action').addEventListener('change', renderCommands);
byId('view-command-results').addEventListener('click', () => {
  const details = byId('command-details');
  details.open = true;
  details.scrollIntoView({block: 'start', behavior: 'instant'});
  details.querySelector('summary').focus({preventScroll: true});
});

(async () => {
  try {
    recording = await request(
      'recordings/network-foundations.json',
      undefined,
      'The recording could not be loaded.'
    );
    validateRecording(recording);
    recordedLog = recording.initial_checks;
    if (liveRequested && staticBuild) showError(liveNeedsLab);
  } catch (error) {
    recording = undefined;
    showError(
      error instanceof LoadError ? error.message : 'Recorded demo unavailable: ' + error.message
    );
  }
  render();
  if (mode === 'live') await poll();
})();
