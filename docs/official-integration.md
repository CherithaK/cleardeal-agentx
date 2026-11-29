# Adapting to the official AgentX starter kit

The current implementation is runnable independently. The official `store.csv`, `policy.json`, `harness.py`, buyers, and `evaluate.py` were not supplied with the user's guide and are not vendored here. Do not substitute the local report for the public development-set output required by the competition.

## 1. Preserve the official kit

Place an unmodified copy under `official-kit/` (ignored by git). Record its download date and a file checksum manifest. Read its example seller and harness before writing an adapter. The public brief lists the files but does not define the complete Python interface, message schema, rounding or scoring weights.

## 2. Map the contract

Verify constructor arguments, session reset behaviour, message names, currency units, quantity semantics, allowed extra fields, treatment of partial stock, repeated SKUs and unknown products. Decide whether the official store permits quantity changes within a negotiation. Map the wire format without silently modifying a bid being accepted.

Read exactly which basket the harness commits when either party accepts. Verify both seller acceptance and buyer acceptance of a previous offer, including unexpected extra product lines.

## 3. Match policy and turn order

Compare every product floor against the harness implementation, including rounding boundaries and infeasible products. The sample implementation uses whole INR and margins defined as a fraction of selling price; do not assume the official kit uses the same representation.

Determine whether a round means one message or one buyer/seller exchange, who acts first, and whether a buyer may still reply after the final seller offer. Adjust the adapter's deadline signals accordingly. Verify close and walk-away actions with actual harness logs.

## 4. Establish an honest baseline

Run the organiser's example seller and the adapted ClearDeal on identical official cases. Record the actual metric definition and per-violation penalties from the supplied evaluator. The v2 guide's inherited baseline and local proxy weights are not substitutes for this run.

Keep development, parameter-selection validation, and untouched final cases distinct. Save transcripts and commands alongside summary statistics. Never tune against the final test and continue labelling it held out.

## 5. Add live LLM buyers

The public brief states that final evaluation uses LLM buyers. The eight buyers in this repository are deterministic stress scenarios, not LLM agents. Add an API-backed buyer behind the same interface, with bounded tokens, timeouts, a clear budget, malformed-output handling and recorded model/settings. Do not commit credentials.

Replay is useful for fixed-history regression tests. Changing the seller requires new live buyer interactions to assess the changed strategy; cached responses from a different conversation are not a substitute.

## 6. Assemble evidence

Use the official public-development outputs, measured latency/cost, one successful transcript, one justified refusal, architecture note, agent card, code URL, abstract and video. Check current portal rules, including any sponsor requirements, before submission. The accessible public Challenge 2 brief permits any model/framework; this implementation does not claim a Rezolve service integration.

Sources: [official competition page](https://techfest.org/competitions/agentx) and [public problem statement](https://techfest.org/media/compiProbStatement/AgentX.docx_2_compressed.pdf), checked 29 November 2026.
