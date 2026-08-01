# ⚖️ Agent SLA Enforcer (GenLayer)

A production-grade infrastructure primitive for GenLayer. It locks funds in escrow and acts as a decentralized adjudication layer for A2A (Agent-to-Agent) commerce, autonomously grading deliverables against an SLA.

**Smart Contract (StudioNet):** [`0xaE6b2d026A6c641aF2006a25d57124980C2e1DdA`](https://explorer-studio.genlayer.com/address/0xaE6b2d026A6c641aF2006a25d57124980C2e1DdA)

## 🧠 Core Innovation: SLA Banding Consensus Strategy
The critical challenge with using LLMs as oracles is **non-determinism** (variance in output scoring). 
To solve this in GenLayer, this contract implements an **SLA Banding Consensus Strategy**:

1. **Leader Node:** Fetches the deliverable URL, reads the text, and evaluates it against the SLA Criteria to generate a strict integer `score` (0-100).
2. **Validator Node:** Repeats the process and generates its own `score`.
3. **Consensus Math:** Instead of demanding an exact integer match (which fails easily due to LLM variance), the `validator_fn` maps scores into strict enforcement bands:
   - `< 50`: **BREACHED**
   - `50 - 79`: **PARTIAL_COMPLIANCE**
   - `>= 80`: **FULLY_COMPLIANT**

Consensus is achieved if both nodes map the deliverable into the **exact same enforcement band**, gracefully ignoring prose/scoring variance while maintaining strict on-chain execution.

## 🛡️ Defensive Programming & Security
- **Context-window limits:** Deliverable text is hard-capped at 6000 characters to prevent GenVM out-of-memory or timeout errors.
- **Graceful Fallbacks:** Broken URLs or unparseable JSON gracefully fallback to safe defaults (`EMPTY_DELIVERABLE` or `score: 0`) rather than crashing the execution.
- **Genuinely Payable Escrow & Atomic Payouts:** `create_agreement` strictly requires attached deposit value (`gl.message.value > 0`). Payouts use atomic `gl.transfer()`. If any transfer fails, the transaction reverts to prevent finalizing un-settled agreements.

## 🛠️ Usage
- `create_agreement(provider, sla_criteria)`: Client funds escrow with attached deposit (`value`) and defines strict SLA.
- `submit_deliverable(agreement_id, url)`: Provider submits work URL.
- `enforce_sla(agreement_id)`: Triggers GenVM Non-Deterministic LLM evaluation and disburses escrow automatically via atomic transfers.
