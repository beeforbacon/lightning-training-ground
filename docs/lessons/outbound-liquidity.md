# Exercise: Why Did a Payment Fail When the Balance Looked Sufficient?

Scenario ID: `outbound-liquidity`. Network: disposable regtest. Supported toolset: the [pinned manifest](../../versions.json), currently Bitcoin Core 31.1 and standalone LND 0.21.4-beta on the documented Ubuntu host.

## Learning objective
Distinguish total capacity, local balance, and usable outbound liquidity. Support a diagnosis with constraints and payment/invoice evidence, propose a balance-restoring repair, and verify both ends of a fresh payment. Explain what you can and cannot infer outside a controlled lab.

## Run and replay
After [setup](../SETUP.md):

```bash
python3 scripts/run_scenario.py outbound-liquidity --mode exercise
```

This command automatically executes the complete experiment twice, including repairs and full teardown/rebuild. It then presents the recorded worksheet; it is not a live interactive control panel. Existing test wallets and the separate mainnet node are never used.

Explore the saved report without starting nodes or sending another payment:

```bash
python3 scripts/run_scenario.py outbound-liquidity --replay --mode exercise --hint 1
python3 scripts/run_scenario.py outbound-liquidity --replay --mode exercise --answer expiry
python3 scripts/run_scenario.py outbound-liquidity --replay --mode guided
```

Hints are optional and numbered 1–3. Diagnosis choices are `reserve`, `capacity`, and `expiry`. The guided view reveals the explanation and verified repair; exercise mode withholds that text until requested or the relevant answer feedback is selected. The complete JSON remains an inspectable answer key, not access-controlled content. Replay requires the latest saved report to have passed its lifecycle and fresh-rebuild checks; a failed attempt is not presented as a completed lesson.

Outputs: `.lab/last-outbound-liquidity.json` for the aggregate evidence, `.lab/last-outbound-liquidity-run.json` for the latest individual run, and separate guided/exercise Markdown views under `.lab/`. Failed diagnostic directories remain private. Reviewed copies live in [verification](../verification/).

## Operator story and evidence
A 10,000 sat Alice -> Router -> Bob payment succeeded. After a controlled balance shift, a fresh invoice for the same amount fails. Alice still displays **16,528 sat** locally. Is this an invoice problem, a small channel, or something about the balance she can use?

| Observation | Source and meaning |
| --- | --- |
| Channel capacity: 1,000,000 sat | Alice ListChannels; unchanged through repair |
| Alice local balance: 16,528 sat | Alice ListChannels; a balance observation, not a spendability guarantee |
| Alice required reserve: 10,000 sat | Local ChannelConstraints; this must remain in her balance |
| Pending HTLCs / unsettled balance: zero | Each node's ListChannels at the checked phases |
| Expected channels remain active | ListChannels on all three disposable nodes |
| Invoice is fresh, OPEN, and unpaid | Bob LookupInvoice; creation time plus expiry are checked |
| Sender recorded FAILED / FAILURE_REASON_INSUFFICIENT_BALANCE | Alice Lightning.ListPayments; structured payment evidence |

The last row is a terminal **payment outcome**, not a transport/authentication RPC error code. The explanation is grounded in the other rows and the controlled intervention, rather than treating the enum as a universal root-cause detector.

## Plain-language reasoning
Alice has coins on her side of the channel, but she cannot send all of them: **10,000 sat must remain as reserve**. Subtracting that from 16,528 sat leaves an upper bound of **6,528 sat**, already below the invoice principal. Fees or other constraints can make actual spendable capacity lower still.

This comparison requires the checked active, settled channel state. It is not a general exact-spendability formula. An upper bound above a requested amount also would not prove a route can succeed. Router's onward balance is a lab control observed with access to Router; arbitrary remote balances are not normally available to an operator.

## Controlled sequence
1. Establish the successful [three-node baseline](../SETUP.md), including a settled 10,000 sat payment.
2. Verify sender capacity for the experiment, then pay **970,000 sat Alice -> Router** on the existing channel. Confirm both sender history and Router settlement.
3. Observe the resulting reserve-constrained state, issue a fresh 10,000 sat Bob invoice, and submit Alice's payment exactly once.
4. Require the intended payment hash, amount, terminal FAILED status, and the pinned release's structured INSUFFICIENT_BALANCE reason. Require Bob's invoice to remain fresh, OPEN, and unpaid. A CLI exit code, expired invoice, in-flight status, timeout reason, or successful HTLC cannot count as the expected failure.
5. Pay **100,000 sat Router -> Alice** on their existing test channel. Verify settlement and restored sender capacity; this shifts directional balance without increasing channel capacity.
6. Create and pay a **new 10,000 sat Bob invoice**, verify the actual Router -> Bob hops, sender history, receiver settlement, and cleared HTLCs. Keep the original failed invoice open and unpaid until teardown.
7. Shut down the four owned processes, verify exit codes and released listeners, remove the run data, then repeat from a new chain and fresh wallet identities.

Payments are submitted once. Bounded read-only polling observes their outcomes; a subprocess timeout is an ambiguous outcome that fails the run for investigation, not a trigger to submit again. The repair is a deliberate lab action, not automated real-node liquidity management.

## What makes this a workshop
The recorded lesson includes a short story, evidence, actual structured LND result, optional progressive hints, diagnosis choices with evidence-based feedback, a plain-language explanation, before/after channel observations, and a transfer question about on-chain funds. The [workshop plan](../LESSON_DESIGN.md) makes prediction, interactive inspection, learner-selected repairs, and accessible visual feedback required for the later web dashboard.

After the lesson, try the optional [future Lightning trivia](bonus-reserve-trivia.md): why reserves exist, how penalty-free designs could change their purpose, and why removing a reserve would not create missing liquidity. Answers include primary sources and a dated proposal-status check.

## Verification and limits
The verification evidence is [the complete two-run report](../verification/step-4-outbound-liquidity.json), [guided view](../verification/step-4-guided.md), and [worksheet](../verification/step-4-exercise.md). It covers success -> induced failure -> verified repair -> fresh payment -> teardown/reset/rebuild.

Reset currently discards and reconstructs the entire disposable environment; persistent restart recovery and an in-place reset are not claimed. This exercise does not establish reliability on public routes, production safety, learner effectiveness, or support for other versions. Independent learner testing, the remaining scenarios, and interactive web controls are later checkpoints. Full invoices, preimages, credentials, and raw logs are excluded from reviewed exports.
