'use strict';
const {byId, element, setText, showMessage, renderModeBanner} = LTG.dom;
const {LoadError, request, postAction, staticBuild, liveNeedsLab} = LTG.api;
const {number: nf, sat, msat, nodeName} = LTG.format;
const order = ['baseline', 'failure', 'repaired', 'verified', 'complete'];
const next = {
  idle: 'start',
  baseline: 'induce',
  failure: 'repair',
  repaired: 'verify',
  verified: 'reset',
  complete: 'start',
};
const scenarioIds = ['outbound-liquidity', 'disconnected-peer', 'expired-invoice'];
const recordings = {};
let recording,
  adapter = 'recorded',
  liveState,
  config,
  pollTimer,
  connected = false;
let prediction = '';
let selectedDiagnosis = '',
  hintIndex = 0,
  revealed = false,
  repairChoice = '';
let recordedState = {phase: 'idle', busy: false, stages: {}, allowed_action: 'start'};
let posting = false,
  renderedPathKey;
function state() {
  return adapter === 'recorded' ? recordedState : liveState;
}
function error(message) {
  showMessage('connection-error', message);
}
// Move focus off a control (or a container holding focus) before it is disabled or hidden,
// so keyboard focus never falls back to <body>.
function release(control, unavailable, fallback = 'stage-title') {
  if (unavailable && control.contains(document.activeElement)) byId(fallback).focus();
}
function setDisabled(control, disabled, fallback) {
  release(control, disabled, fallback);
  control.disabled = disabled;
}
function setHidden(control, hidden, fallback) {
  release(control, hidden, fallback);
  control.hidden = hidden;
}
function clearChoices() {
  selectedDiagnosis = '';
  hintIndex = 0;
  revealed = false;
  repairChoice = '';
  prediction = '';
}
function validateRecording(data) {
  if (
    data.schema_version !== 1 ||
    !scenarioIds.includes(data.scenario_id) ||
    data.provenance.kind !== 'recorded_regtest' ||
    !data.lesson?.diagnoses ||
    !data.ui?.repairs ||
    !data.provenance.lifecycle_checks?.run_data_removed ||
    !data.provenance.lifecycle_checks?.owned_processes_stopped ||
    !Object.values(data.provenance.lifecycle_checks).every((value) => value === true)
  ) {
    throw new Error(
      'Unsupported or incomplete recording. Regenerate the verified evidence bundle.'
    );
  }
  for (const phase of order.slice(0, 4)) {
    const stage = data.stages[phase];
    if (
      stage?.phase !== phase ||
      stage.network !== 'regtest' ||
      stage.scenario_id !== data.scenario_id ||
      !stage.channels.alice?.length
    ) {
      throw new Error('The recording has missing or incompatible phase evidence.');
    }
    const path = stage.payment_path;
    if (
      !path ||
      path.links?.length !== 2 ||
      path.channel_count !== 2 ||
      path.total_capacity_sat !== path.links.reduce((sum, link) => sum + link.capacity_sat, 0) ||
      path.links.some(
        (link) =>
          ![
            link.capacity_sat,
            link.left_balance_sat,
            link.right_balance_sat,
            link.other_allocation_sat,
          ].every(Number.isSafeInteger) ||
          link.capacity_sat <= 0 ||
          link.left_balance_sat < 0 ||
          link.right_balance_sat < 0 ||
          link.other_allocation_sat < 0 ||
          link.left_balance_sat + link.right_balance_sat + link.other_allocation_sat !==
            link.capacity_sat
      )
    ) {
      throw new Error(
        'Channel-side balances are missing or do not reconcile with capacity. Regenerate the recording.'
      );
    }
  }
  if (
    data.stages.baseline.payment.sender_status !== 'SUCCEEDED' ||
    (data.scenario_id === 'expired-invoice'
      ? data.stages.failure.payment.sender_payment_record !== 'absent' ||
        data.stages.failure.payment.failure_reason !== null
      : data.stages.failure.payment.sender_status !== 'FAILED') ||
    data.stages.verified.payment.receiver_state !== 'SETTLED'
  ) {
    throw new Error('Recording outcomes do not match the required exercise.');
  }
}
function renderPath(stage) {
  const path = stage?.payment_path;
  // Rebuild only when the evidence changes, so open details and focus survive renders and polls.
  const key = JSON.stringify(path ?? null);
  if (key === renderedPathKey) return;
  renderedPathKey = key;
  const previous = [...byId('channel-allocations').querySelectorAll('.channel-accounting')];
  const focused = previous.findIndex((details) => details.contains(document.activeElement));
  byId('path-capacity').replaceChildren(
    document.createTextNode(path ? nf(path.total_capacity_sat) + ' ' : '— '),
    element('small', 'sat')
  );
  if (!path) {
    byId('channel-allocations').replaceChildren(
      element('p', 'Start the baseline to inspect both sides of each channel.', 'path-empty')
    );
    return;
  }
  const cards = path.links.map((link, linkIndex) => {
    const card = element('article', undefined, 'channel-allocation');
    const heading = element('div', undefined, 'channel-allocation-heading');
    heading.append(
      element('h4', `${nodeName(link.left)} ↔ ${nodeName(link.right)}`),
      element('span', `${sat(link.capacity_sat)} capacity`)
    );
    const sides = element('div', undefined, 'channel-sides');
    for (const [side, balance] of [
      [link.left, link.left_balance_sat],
      [link.right, link.right_balance_sat],
    ]) {
      const sideLabel = element('div');
      sideLabel.append(
        element('span', `${nodeName(side)}’s side`),
        element('strong', sat(balance))
      );
      sides.append(sideLabel);
    }
    const bar = element('div', undefined, 'channel-balance-bar');
    bar.setAttribute('role', 'img');
    bar.setAttribute(
      'aria-label',
      `${nodeName(link.left)} ${link.left_balance_sat} sat; ${nodeName(link.right)} ${link.right_balance_sat} sat; other allocation ${link.other_allocation_sat} sat; total channel capacity ${link.capacity_sat} sat.`
    );
    for (const [balance, type] of [
      [link.left_balance_sat, 'left'],
      [link.other_allocation_sat, 'other'],
      [link.right_balance_sat, 'right'],
    ]) {
      const segment = element('span', undefined, `channel-balance-${type}`);
      segment.style.width = `${(100 * balance) / link.capacity_sat}%`;
      bar.append(segment);
    }
    const oldBar = previous[linkIndex]?.parentElement.querySelector('.channel-balance-bar');
    if (
      oldBar &&
      typeof bar.animate === 'function' &&
      !matchMedia('(prefers-reduced-motion: reduce)').matches
    ) {
      [...bar.children].forEach((part, i) => {
        const from = oldBar.children[i]?.style.width;
        if (from && from !== part.style.width)
          part.animate([{width: from}, {width: part.style.width}], 300);
      });
    }
    const details = element('details', undefined, 'channel-accounting');
    details.open = Boolean(previous[linkIndex]?.open);
    details.append(
      element('summary', `${sat(link.other_allocation_sat)} in other allocation`),
      element(
        'p',
        'This is capacity outside the two reported balances, such as the commitment transaction fee and, for anchor channels, two 330-sat anchor outputs. Reserves are already included in each side’s balance; they are not subtracted again here.'
      ),
      element(
        'p',
        `Source: ${nodeName(link.source_node)} · ListChannels. Channel ${link.active ? 'active' : 'inactive'} at observation.`
      )
    );
    card.append(heading, sides, bar, details);
    return card;
  });
  byId('channel-allocations').replaceChildren(...cards);
  if (focused >= 0) cards[focused]?.querySelector('summary')?.focus();
}
function activeSession() {
  return liveState && !['idle', 'complete', 'stopped', 'failed'].includes(liveState.phase);
}
async function loadScenario(id) {
  if (!scenarioIds.includes(id)) throw new Error('Unsupported scenario');
  if (!recordings[id]) {
    const data = await request(
      `recordings/${id}.json`,
      undefined,
      'The recording could not be loaded.'
    );
    validateRecording(data);
    recordings[id] = data;
  }
  recording = recordings[id];
  const currentUrl = new URL(location.href);
  currentUrl.searchParams.set('scenario', id);
  history.replaceState(null, '', currentUrl);
  byId('repair-select').replaceChildren(element('option', 'Select a repair…'));
  byId('repair-select').firstChild.value = '';
  for (const [key, repair] of Object.entries(recording.ui.repairs)) {
    const option = element('option', repair.label);
    option.value = key;
    byId('repair-select').append(option);
  }
}
async function selectScenario(id, focusAfter = 'lab-title') {
  if (posting || activeSession()) return;
  posting = true;
  render();
  try {
    if (adapter === 'live') {
      const current = await request('api/state');
      liveState = await postAction('api/action', config.csrf_token, {
        action: 'select',
        scenario_id: id,
        operation_id: current.operation_id,
        revision: current.revision,
      });
    }
    await loadScenario(id);
    clearChoices();
    recordedState = {phase: 'idle', busy: false, stages: {}, allowed_action: 'start'};
    error('');
    render();
  } catch (err) {
    error(`Cannot open this scenario: ${err.message}`);
  } finally {
    posting = false;
    render();
    // Land on the new scenario's title (or back on the scenario menu) once controls are enabled.
    byId(focusAfter).focus();
  }
}
async function poll() {
  clearTimeout(pollTimer);
  try {
    const fresh = await request('api/state');
    const previouslyConnected = connected;
    connected = true;
    const changed = liveState?.operation_id !== fresh.operation_id;
    const needsRender = !previouslyConnected || liveState?.revision !== fresh.revision;
    if (adapter === 'live' && fresh.scenario_id !== recording.scenario_id) {
      await loadScenario(fresh.scenario_id);
      clearChoices();
    }
    liveState = fresh;
    if (changed && adapter === 'live') clearChoices();
    if (adapter === 'live') error('');
    if (needsRender) render();
  } catch (_) {
    connected = false;
    if (adapter === 'live') {
      error(
        'Local API disconnected. No action will be replayed. Reconnect to recover the operation state; do not assume a timed-out payment failed.'
      );
      render();
    }
  }
  pollTimer = setTimeout(poll, 1500);
}
async function switchAdapter(mode) {
  if (activeSession() && mode !== adapter) return;
  if (mode === 'live' && staticBuild) {
    error(liveNeedsLab);
    return;
  }
  adapter = mode;
  clearChoices();
  error('');
  if (mode === 'live') {
    try {
      config = await request('api/config');
      if (config.network !== 'regtest') throw new Error('Wrong network');
      const fresh = await request('api/state');
      if (
        !activeSession() &&
        fresh.scenario_id !== recording.scenario_id &&
        fresh.allowed_action === 'start'
      ) {
        await postAction('api/action', config.csrf_token, {
          action: 'select',
          scenario_id: recording.scenario_id,
          operation_id: fresh.operation_id,
          revision: fresh.revision,
        });
      }
      await poll();
    } catch (_) {
      connected = false;
      error(
        'Live controls need the local dashboard server. Start: python3 scripts/serve_dashboard.py. Recorded mode works without a node backend.'
      );
    }
  }
  render();
}
// Only play observed outcomes. Never infer a failed hop or measure time from the animation.
function paymentCue(payment) {
  if (payment?.invoice_expired_at_attempt || payment?.sender_status === 'FAILED') return 'reject';
  if (payment?.sender_status !== 'SUCCEEDED' || payment.receiver_state !== 'SETTLED') return '';
  const route = payment.route?.join('>');
  if (route === 'alice>router>bob') return 'forward';
  if (route === 'router>alice') return 'return';
  return '';
}

function render() {
  if (!recording) return;
  const current = state() || {phase: 'idle', busy: false, stages: {}, allowed_action: 'start'};
  const phase = current.phase;
  const scenario = recording.scenario_id,
    ui = recording.ui;
  byId('lab-title').textContent = ui.title + ' lab';
  byId('lab-intro').textContent = ui.intro;
  setDisabled(byId('export'), posting);
  byId('scenario-select').value = scenario;
  setDisabled(byId('scenario-select'), Boolean(posting || activeSession()), 'lab-title');
  for (const button of document.querySelectorAll('[data-scenario]')) {
    setDisabled(button, Boolean(posting || activeSession()), 'lab-title');
    button.classList.toggle('selected', button.dataset.scenario === scenario);
    button.setAttribute('aria-pressed', String(button.dataset.scenario === scenario));
  }
  document.body.dataset.phase = phase;
  const learning = byId('learning').value;
  const guide = learning === 'guided';
  const live = adapter === 'live';
  const stage =
    current.stages?.[phase] ||
    order
      .slice(0, 4)
      .map((key) => current.stages?.[key])
      .filter(Boolean)
      .at(-1);
  const activeLive = activeSession();
  renderModeBanner(
    {
      recorded: 'recorded-mode',
      live: 'live-mode',
      label: 'mode-label',
      description: 'mode-description',
    },
    live,
    live
      ? 'Controls run disposable local nodes. Each pause expires after 3 minutes; closed tabs do not immediately stop the session.'
      : 'Explore a recording without running nodes or sending payments.'
  );
  setDisabled(byId('recorded-mode'), Boolean(posting || activeLive));
  setDisabled(byId('live-mode'), Boolean(posting || (activeLive && !live)));
  for (const li of document.querySelectorAll('.journey li')) {
    const stepIndex = order.indexOf(li.dataset.step),
      currentIndex = order.indexOf(phase);
    li.classList.toggle('active', li.dataset.step === phase);
    li.classList.toggle('done', currentIndex > stepIndex);
    if (li.dataset.step === phase) li.setAttribute('aria-current', 'step');
    else li.removeAttribute('aria-current');
  }
  byId('balance').replaceChildren(
    element('span', stage ? nf(stage.channels.alice[0].local_balance_sat) : '—'),
    document.createTextNode(' '),
    element('small', 'sat')
  );
  byId('reserve').replaceChildren(
    element('span', stage ? nf(stage.channels.alice[0].local_reserve_sat) : '—'),
    document.createTextNode(' '),
    element('small', 'sat')
  );
  // Metric values are styled independently of their labels.
  byId('balance').firstChild.className = 'metric-value';
  byId('reserve').firstChild.className = 'metric-value';
  byId('channel-one').textContent = stage
    ? stage.channels.alice[0].active
      ? 'Active channel'
      : 'Inactive channel'
    : 'Awaiting evidence';
  byId('channel-two').textContent = stage
    ? stage.payment_path.links[1].active
      ? 'Active channel'
      : 'Inactive channel'
    : 'Awaiting evidence';
  const inactive = Boolean(stage && !stage.payment_path.links[0].active);
  const topology = byId('payment-topology');
  topology.classList.toggle('disconnected', inactive);
  topology.dataset.cue = paymentCue(current.stages?.[phase]?.payment);
  topology.classList.toggle('observed', Boolean(stage));
  byId('payment-topology').setAttribute(
    'aria-label',
    `Alice → Router → Bob: one forwarding node, two channels. Alice–Router ${stage ? (inactive ? 'inactive' : 'active') : 'not observed'}.`
  );
  renderPath(stage);
  byId('balance-explainer').hidden = !stage || scenario !== 'outbound-liquidity';
  const timing = current.stages?.failure?.payment;
  byId('invoice-timing').hidden = scenario !== 'expired-invoice' || !timing;
  if (scenario === 'expired-invoice' && timing) {
    byId('invoice-expires').textContent = new Date(
      timing.invoice_expires_unix * 1000
    ).toLocaleTimeString();
    byId('invoice-attempt').textContent = new Date(
      timing.attempt_started_unix * 1000
    ).toLocaleTimeString();
    byId('invoice-timing-result').textContent =
      'Submitted after expiry · RPC rejected · no stored payment record.';
  }
  if (stage) {
    const a = stage.channels.alice[0],
      local = a.local_balance_sat;
    const reserved = Math.min(local, a.local_reserve_sat),
      remainder = Math.max(0, local - a.local_reserve_sat);
    byId('reserve-segment').style.width = `${local ? (reserved / local) * 100 : 0}%`;
    byId('payment-segment').style.width = `${local ? Math.min(100, (10000 / local) * 100) : 100}%`;
    byId('balance-diagram').setAttribute(
      'aria-label',
      `Alice local balance ${local} sat: ${reserved} sat reserved, ${remainder} sat remaining before fees and other constraints.`
    );
    byId('reserve-label').textContent = `${sat(reserved)} reserved`;
    byId('remainder-label').textContent = `${sat(remainder)} remainder`;
    byId('comparison-result').textContent = sat(10000);
    byId('comparison-result').classList.toggle('shortfall', remainder < 10000);
    byId('balance-equation').textContent =
      phase === 'failure' && !guide && !revealed && !selectedDiagnosis
        ? 'Compare the reserve, the remaining balance, and the payment amount. What does this tell you?'
        : `At most ${nf(remainder)} sat remains after the reserve. Fees and other constraints can reduce the usable amount further.`;
  }
  byId('phase-badge').textContent =
    phase === 'idle'
      ? 'NOT STARTED'
      : scenario === 'expired-invoice' && phase === 'failure'
        ? 'REQUEST REJECTED'
        : phase.toUpperCase();
  byId('phase-badge').className = `status-tag ${phase}`;
  const rows = [];
  if (stage) {
    const p = stage.payment,
      alice = stage.channels.alice[0];
    rows.push([
      'Payment status',
      p.sender_status ||
        (phase === 'repaired' ? 'No verification payment yet' : 'No stored payment record'),
      'Sender · ListPayments',
    ]);
    if (p.receiver_state)
      rows.push(['Receiver invoice', p.receiver_state, 'Receiver · LookupInvoice']);
    if (stage.repair?.action)
      rows.push(['Repair action', stage.repair.action, 'Controlled lab action']);
    if (stage.snapshot_reused)
      rows.push([
        'Channel snapshot',
        'Reused from rejection; no separate capture',
        'Recording limitation',
      ]);
    if (p.grpc_code)
      rows.push([
        'Submission result',
        `gRPC ${p.grpc_code}: ${p.sanitized_description}`,
        p.source_rpc,
      ]);
    if (p.invoice_expired_at_attempt)
      rows.push([
        'Invoice timing',
        'Expired before submission',
        'DecodePayReq + receiver timestamps',
      ]);
    if (p.failure_reason) rows.push(['LND failure reason', p.failure_reason, p.source_rpc]);
    rows.push([
      'Alice channel activity',
      alice.active ? 'Active' : 'Inactive',
      'Alice · ListChannels',
    ]);
    rows.push(['Pending HTLCs', String(alice.pending_htlc_count), 'Alice · ListChannels']);
    if (p.invoice_fresh_at_check !== undefined)
      rows.push([
        'Invoice timing at check',
        p.invoice_fresh_at_check ? 'Fresh; unpaid' : 'Unknown',
        'Bob · invoice timestamps',
      ]);
    if (p.route)
      rows.push(['Verified payment route', p.route.join(' → '), 'Validated successful HTLC']);
    if (p.amount_sat)
      rows.push([
        'This phase’s payment',
        sat(p.amount_sat),
        phase === 'repaired' ? 'Repair transfer' : 'Sender + receiver',
      ]);
    if (p.fee_msat !== undefined)
      rows.push(['Routing fee', msat(p.fee_msat), 'Sender · ListPayments']);
  } else
    rows.push([
      'No snapshot selected',
      live ? 'Start the live baseline' : 'View the recorded baseline',
      'Awaiting action',
    ]);
  byId('evidence').replaceChildren(
    ...rows.map((cells) => {
      const tr = element('tr');
      cells.forEach((cell) => {
        const td = element('td', cell);
        if (cell === 'FAILED') td.className = 'status-failed';
        if (['SUCCEEDED', 'SETTLED'].includes(cell)) td.className = 'status-success';
        tr.append(td);
      });
      return tr;
    })
  );
  const content = {
    idle: [
      'Check the first payment.',
      'Alice pays Bob 10,000 sat through Router. Compare what Alice sent with what Bob received.',
    ],
    starting: [
      'Starting the local lab.',
      'The lab checks the tools, starts isolated nodes, opens channels and verifies the first payment.',
    ],
    baseline: [
      'Baseline payment verified.',
      'Alice paid Bob through one forwarding node, Router, using two channels. Next: ' + ui.change,
    ],
    failure: [
      scenario === 'expired-invoice'
        ? 'Investigate the rejected request.'
        : 'Investigate the failed payment.',
      recording.lesson.story,
    ],
    repaired: [ui.repaired_title, ui.repaired_story],
    verified: [
      'The fresh payment settled.',
      'Sender success and receiver settlement agree. Compare the evidence, then reset the disposable environment.',
    ],
    complete: ['Scenario complete.', recording.lesson.takeaway],
    stopped: [
      'Review the cleanup receipt.',
      'Cancelled runs retain private diagnostic files. Successful reset removes only the owned disposable environment.',
    ],
    failed: [
      'The lab could not verify this run.',
      'Inspect the private lifecycle receipt and logs. No failed operation is presented as a successful repair.',
    ],
  }[phase] || [
    'Recovering operation state.',
    'Refresh retrieves the current state without repeating actions.',
  ];
  byId('stage-title').textContent = content[0];
  byId('stage-story').textContent = content[1];
  setHidden(byId('prediction'), phase !== 'baseline');
  byId('prediction-select').value = prediction;
  setText(
    byId('prediction-feedback'),
    phase !== 'failure' || !prediction
      ? ''
      : prediction === 'failure'
        ? 'Your prediction matches the observed result. Now identify the evidence that explains it.'
        : 'The controlled attempt did not settle. Compare the evidence with your prediction.'
  );
  const investigating = phase === 'failure';
  setHidden(byId('diagnosis'), !investigating);
  const diagnosisNodes = Object.entries(recording.lesson.diagnoses).map(([id, choice]) => {
    const label = element('label', undefined, 'diagnosis-choice');
    const input = element('input');
    input.type = 'radio';
    input.name = 'diagnosis';
    input.value = id;
    input.checked = selectedDiagnosis === id;
    input.addEventListener('change', () => {
      selectedDiagnosis = id;
      render();
    });
    label.append(input, document.createTextNode(choice.label));
    return label;
  });
  const focusId =
    document.activeElement?.name === 'diagnosis' ? document.activeElement.value : null;
  byId('diagnosis-options').replaceChildren(...diagnosisNodes);
  if (focusId)
    document.querySelector(`input[name="diagnosis"][value="${CSS.escape(focusId)}"]`)?.focus();
  setText(byId('feedback'), recording.lesson.diagnoses[selectedDiagnosis]?.feedback || '');
  setText(byId('hint'), hintIndex ? recording.lesson.hints[hintIndex - 1] : '');
  setDisabled(byId('hint-button'), hintIndex >= recording.lesson.hints.length, 'hint');
  const correct = Boolean(recording.lesson.diagnoses[selectedDiagnosis]?.correct);
  const showAnswer = investigating && (guide || revealed || correct);
  // Shown before the reveal button hides, so focus can move to the explanation.
  byId('explanation').hidden = !showAnswer;
  if (byId('explanation').textContent !== ui.explanation)
    byId('explanation').replaceChildren(element('p', ui.explanation));
  setHidden(byId('reveal-button'), guide || revealed, 'explanation');
  setHidden(byId('repair-choice'), !showAnswer);
  byId('repair-select').value = repairChoice;
  const chosenRepair = ui.repairs[repairChoice];
  setText(
    byId('repair-feedback'),
    chosenRepair && !chosenRepair.correct ? chosenRepair.feedback : ''
  );
  const labels = live
    ? {
        start: 'Build live baseline',
        induce: 'Induce the failure',
        repair: 'Apply selected repair',
        verify: 'Verify a fresh payment',
        reset: 'Reset & shut down',
      }
    : {
        start: 'View baseline',
        induce: 'View recorded failure',
        repair: 'View recorded repair',
        verify: 'View recorded verification',
        reset: 'Reset recorded walkthrough',
      };
  const action = current.allowed_action;
  byId('primary-action').replaceChildren(
    document.createTextNode(
      current.busy || posting ? 'Operation in progress…' : labels[action] || 'Waiting for recovery'
    ),
    element('span', current.busy ? '· · ·' : '→')
  );
  setDisabled(
    byId('primary-action'),
    Boolean(
      !action ||
      current.busy ||
      posting ||
      (live && (!connected || !config)) ||
      (investigating && (!showAnswer || !chosenRepair?.correct))
    )
  );
  setHidden(byId('cancel-action'), !live || !activeLive);
  setDisabled(byId('cancel-action'), posting || !connected);
  setText(
    byId('operation-message'),
    current.message || (live ? 'Live state is retrieved from the local server.' : '')
  );
  // #results is a persistent live region: rebuild it only when its text changes.
  const results = [];
  if (['verified', 'complete'].includes(phase)) {
    const failed = current.stages.failure,
      verified = current.stages.verified;
    const before =
      failed?.payment.sender_status ||
      (failed?.payment.sender_payment_record === 'absent'
        ? 'Request rejected; no stored payment'
        : 'Unknown');
    results.push(
      `${live ? 'Live' : 'Recorded'} before: ${before}. After: ${verified?.payment.sender_status || 'Unknown'} / ${verified?.payment.receiver_state || 'Unknown'}. ${phase === 'complete' ? (live ? 'Owned nodes stopped and successful run data removed.' : 'Walkthrough reset; no nodes ran in this browser.') : live ? 'Reset to stop owned nodes.' : 'No payment ran in this browser.'}`
    );
    const beforeChannel = failed?.channels.alice[0],
      afterChannel = verified?.channels.alice[0];
    if (beforeChannel && afterChannel)
      results.push(
        `Alice local balance: ${nf(beforeChannel.local_balance_sat)} → ${nf(afterChannel.local_balance_sat)} sat. Alice–Router channel: ${beforeChannel.active ? 'active' : 'inactive'} → ${afterChannel.active ? 'active' : 'inactive'}.`
      );
  }
  if (byId('results').textContent !== results.join(''))
    byId('results').replaceChildren(
      ...results.map((text, line) => (line ? element('p', text) : document.createTextNode(text)))
    );
  setHidden(byId('transfer-question'), !['verified', 'complete'].includes(phase));
  byId('transfer-text').textContent = recording.lesson.transfer_question;
  setDisabled(byId('next-scenario'), Boolean(posting || activeSession()), 'lab-title');
  byId('capture-time').textContent = stage?.snapshot_reused
    ? 'REUSED CHANNEL SNAPSHOT · NO SEPARATE REPAIR TIME'
    : stage?.observed_at_utc
      ? `OBSERVED ${new Date(stage.observed_at_utc).toLocaleString()}`
      : 'NO OBSERVATION YET';
  renderProvenance(current);
}
function renderProvenance(current) {
  const p = recording.provenance;
  const parts =
    adapter === 'recorded'
      ? [
          `Source: ${p.source} · run ${p.run_id} · captured ${p.captured_at_utc}.`,
          `Bitcoin ${p.versions.bitcoin}; LND ${p.versions.alice}. Source SHA-256: ${p.source_sha256}.`,
          p.revision_note,
          'The bundle contains selected fields from a verified recording. Choices and feedback are authored learning material. Exercise answers are hidden in the interface until requested or submitted; the static source remains inspectable.',
        ]
      : [
          `Operation: ${current.operation_id || 'not started'} · state revision ${current.revision ?? 'unknown'}.`,
          `Observed software versions: ${current.versions ? JSON.stringify(current.versions) : 'not collected yet'}.`,
          'The same Python scenario harness drives these controls. Credentials stay in the local backend. All three controlled scenarios are available in recorded and live-local modes.',
          'A pause expires after 3 minutes. Disconnecting the browser does not repeat actions or immediately stop nodes. A normal reset removes owned successful run data; cancelled/failed run data stays private for diagnosis.',
        ];
  parts.push(
    'Scope: one fixed regtest topology with two channels and one forwarding node. LND’s successful route contains two hop entries: Router and destination Bob. A failed payment with no HTLC attempts does not establish any traversed route. No remote-balance inference or calibrated causal probabilities.'
  );
  if (current.cleanup) parts.push(`Lifecycle checks: ${JSON.stringify(current.cleanup)}`);
  byId('provenance').replaceChildren(...parts.map((text) => element('p', text)));
}
async function act(actionOverride) {
  const current = state();
  if (!current || posting) return;
  const action = actionOverride || current.allowed_action;
  if (adapter === 'recorded') {
    const phase = {
      start: 'baseline',
      induce: 'failure',
      repair: 'repaired',
      verify: 'verified',
      reset: 'complete',
    }[action];
    if (!phase) return;
    if (action === 'start') {
      recordedState.stages = {};
      clearChoices();
    }
    if (recording.stages[phase]) recordedState.stages[phase] = recording.stages[phase];
    recordedState.phase = phase;
    recordedState.allowed_action = next[phase];
    recordedState.message = `Recorded ${phase === 'complete' ? 'walkthrough reset' : phase + ' evidence'}. No live operation was executed.`;
    // Focus the new stage heading before the activated control can be disabled.
    byId('stage-title').focus();
    render();
    return;
  }
  posting = true;
  byId('stage-title').focus();
  render();
  try {
    liveState = await postAction('api/action', config.csrf_token, {
      scenario_id: recording.scenario_id,
      action,
      operation_id: current.operation_id,
      revision: current.revision,
    });
    error('');
  } catch (err) {
    error(`${err.message.replace(/\.$/, '')}. Refreshing status without repeating the action.`);
    try {
      liveState = await request('api/state');
    } catch (_) {
      connected = false;
    }
  } finally {
    posting = false;
    render();
  }
}
byId('retry-recording').addEventListener('click', () => location.reload());
byId('scenario-select').addEventListener('change', (e) =>
  selectScenario(e.target.value, 'scenario-select')
);
for (const button of document.querySelectorAll('[data-scenario]'))
  button.addEventListener('click', () => selectScenario(button.dataset.scenario));
byId('next-scenario').addEventListener('click', () =>
  selectScenario(scenarioIds[(scenarioIds.indexOf(recording.scenario_id) + 1) % scenarioIds.length])
);
byId('prediction-select').addEventListener('change', (e) => {
  prediction = e.target.value;
});
byId('recorded-mode').addEventListener('click', () => switchAdapter('recorded'));
byId('live-mode').addEventListener('click', () => switchAdapter('live'));
byId('learning').addEventListener('change', () => {
  const url = new URL(location.href);
  url.searchParams.set('learning', byId('learning').value);
  history.replaceState(null, '', url);
  clearChoices();
  render();
});
byId('hint-button').addEventListener('click', () => {
  hintIndex = Math.min(hintIndex + 1, recording.lesson.hints.length);
  render();
});
byId('reveal-button').addEventListener('click', () => {
  revealed = true;
  render();
});
byId('repair-select').addEventListener('change', (e) => {
  repairChoice = e.target.value;
  render();
});
byId('primary-action').addEventListener('click', () => act());
byId('cancel-action').addEventListener('click', () => act('cancel'));
byId('export').addEventListener('click', () => {
  if (!recording || posting) return;
  const payload = {
    schema_version: 1,
    mode: adapter === 'live' ? 'live_local_regtest' : 'recorded_regtest',
    scenario_id: recording.scenario_id,
    provenance: adapter === 'recorded' ? recording.provenance : null,
    state: state(),
  };
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(payload, null, 2)], {type: 'application/json'})
  );
  const link = element('a');
  link.href = url;
  link.download = 'failure-lab-evidence.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
(async () => {
  try {
    const params = new URLSearchParams(location.search);
    if (params.get('learning') === 'exercise') byId('learning').value = 'exercise';
    const wanted = params.get('scenario');
    const known = !wanted || scenarioIds.includes(wanted);
    await loadScenario(known ? wanted || scenarioIds[0] : scenarioIds[0]);
    LTG.dom.showWorkspace(true);
    byId('learning').disabled = false;
    if (!known) error('That scenario link is not available, so the first scenario is shown.');
    render();
    // Read-only discovery recovers an existing live operation; it never starts one.
    // A static build has no live API, so it makes no request at all.
    if (!staticBuild) {
      try {
        const recovered = await request('api/state');
        liveState = recovered;
        connected = true;
        if (!['idle', 'complete', 'stopped', 'failed'].includes(recovered.phase)) {
          config = await request('api/config');
          adapter = 'live';
          await loadScenario(recovered.scenario_id);
        }
        poll();
      } catch (_) {
        /* Without the local server, recorded mode still works. */
      }
    }
    render();
  } catch (err) {
    error(
      err instanceof LoadError ? err.message : `Cannot load the recorded evidence: ${err.message}`
    );
    LTG.dom.showWorkspace(false);
    byId('primary-action').disabled = true;
    byId('live-mode').disabled = true;
  }
})();
