# Bonus Round: Could Lightning Retire the Security Deposit?

Research checked **October 19, 2026**. Optional reading after the outbound-liquidity exercise. These questions explore protocol research; they do not describe features enabled in this lab. Pick an answer before opening each explanation.

## 1. Why leave coins behind?

Alice wants to empty her channel balance. Why does a penalty-based channel ask her to keep a reserve?

- A. To give her something to lose if she publishes a revoked state.
- B. To pay a subscription to the Lightning network.
- C. To give the routing node a guaranteed fee.

<details>
<summary>Reveal the answer</summary>

**A. Think of a security deposit.** BOLT 2 explains the reserve as a deterrent to publishing an old, revoked commitment. It suggests 1% of capacity; that is not a universal fixed amount. The lab observed a 10,000 sat reserve on Alice's 1,000,000 sat channel. [Source: BOLT 2, channel-opening rationale](https://github.com/lightning/bolts/blob/master/02-peer-protocol.md#the-open_channel-message).

</details>

## 2. What if the latest scoreboard wins?

In the proposed eltoo / LN-Symmetry family, what replaces the penalty mechanism?

- A. Trust that nobody submits an old state.
- B. Allow a newer agreed state to override an older one during a challenge period.
- C. Ask miners to decide which balance looks fair.

<details>
<summary>Reveal the answer</summary>

**B. Correct the scoreboard instead of confiscating a deposit.** Eltoo replaces punishment with enforcement of the latest agreed state. The other party must still respond within the protocol's time window. [Sources: the authors' introduction](https://blog.blockstream.com/en-eltoo-next-lightning/), [original paper, sections 3–4](https://blockstream.com/eltoo.pdf).

**What this could change:** combining that design with BOLT 2's explanation gives a specific inference: the reserve's penalty-incentive purpose could disappear. It does **not** prove every future design can spend every last sat. Fees, dust rules, contract limits, and available directional balance still need accounting. Settlement fees are explicitly addressed in section 4.1.5 of [the paper](https://blockstream.com/eltoo.pdf). This is a design implication, not an observed result from our LND exercise.

</details>

## 3. Opcode or signature rule?

Which description of `SIGHASH_ANYPREVOUT` is accurate?

- A. A new standalone opcode that automatically upgrades existing channels.
- B. A proposed signature mechanism that can avoid committing to the exact previous output.
- C. A way to create extra bitcoin for routing.

<details>
<summary>Reveal the answer</summary>

**B. The name is a clue: SIGHASH.** BIP 118 proposes a new tapscript public-key type and signature rules, enabling a signed transaction to be rebound to compatible previous outputs. It changes existing signature-opcode behavior rather than adding an `OP_ANYPREVOUT`. Its recorded status is **Draft**. [Source: BIP 118](https://github.com/bitcoin/bips/blob/master/bip-0118.mediawiki).

</details>

## 4. No reserve, infinite payments?

Suppose a future channel design removes the penalty reserve. Alice has 8,000 sat of outbound balance. Can she now send Bob 10,000 sat?

- A. Yes, because removing the reserve creates capacity.
- B. No; removing one constraint does not supply missing directional balance.

<details>
<summary>Reveal the answer</summary>

**B. Better rules do not refill an empty side of a channel.** This is a reasoning check using the lesson's balance model, not a prediction of a future implementation's exact limits. Compare it with our actual experiment: a reverse payment restored Alice's balance without enlarging the channel.

There is another wrinkle: LND's channel acceptor already supports accepting channels with a remote reserve of zero in specific arrangements. A zero value alone is therefore not evidence of a new consensus feature or a penalty-free protocol. [Source: Lightning Labs channel-acceptor documentation](https://github.com/lightninglabs/docs.lightning.engineering/blob/master/lightning-network-tools/lnd/channel-acceptor.md). This is not advice to lower a real node's reserve.

</details>

## Research shelf: proposals, not a release promise

| Item | What to know | Status in the source at review |
| --- | --- | --- |
| [BIP 118 / ANYPREVOUT](https://github.com/bitcoin/bips/blob/master/bip-0118.mediawiki) | Signature flexibility relevant to eltoo-style constructions | Draft |
| [BIP 119 / CHECKTEMPLATEVERIFY](https://github.com/bitcoin/bips/blob/master/bip-0119.mediawiki) | Proposed opcode constraining a spending transaction to a committed template | Draft |
| [BIP 348 / CHECKSIGFROMSTACK](https://github.com/bitcoin/bips/blob/master/bip-0348.md) | Proposed opcode checking a signature against a message supplied on the stack | Draft |

These are distinct tools, not three individually sufficient “remove reserve” switches. Greg Sanders' [January 2026 LN-Symmetry update](https://delvingbitcoin.org/t/ln-symmetry-project-recap/359/17) describes an ANYPREVOUT proof of concept on Bitcoin Inquisition signet and a separate TEMPLATEHASH + CSFS + internal-key variant tested in regtest. Test-network experiments do not establish mainnet availability or production LND support. This lab enables none of them. A [BIP listing itself does not imply consensus or adoption](https://github.com/bitcoin/bips#readme); no activation date is promised here.

## Keeping the bonus round accurate

Recheck the linked primary sources before a lab release and during the [upstream review](../MAINTENANCE.md). Record changes to proposal status, deployment evidence, prototype limitations, and any claim about LND support. If status cannot be verified, label it unknown or remove that status claim. Retain the research date on recorded website content. New trivia must have a clear connection to the completed exercise, sourced explanations, and a distinction between observation and inference.
