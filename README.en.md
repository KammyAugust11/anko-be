# anko-be

**Run a personal agent like a small company.**

anko-be collects the philosophy — and the working code — for designing and
operating a personal AI agent that serves one user not as a chatbot, but as a
**small company: an executive layer that judges, and a staff of subordinates
that executes**.

> 日本語版（正本）: [README.md](README.md)

## The claim

Making one strong model do everything runs into three walls:

1. **Context eats the management budget.** If raw logs from research,
   implementation and verification all flow into the main model's context,
   nothing is left for the judgments that actually matter.
2. **Approval and execution drift apart.** After the user approves "send it
   with this exact text", a value can change — and without a mechanism, the
   changed value is what gets executed.
3. **Learning drowns in prose.** Corrections, declarations and mechanism
   lifetimes buried in chat logs and journals are never found again, so the
   same failure repeats.

anko-be's answer is to run the agent the way a company is run.

- **Judgment stays with the PPE (the integrator). Execution goes to SPUs
  (subordinates).** The main agent owns premise-checking, integration and
  final decisions; research, implementation drafts and first-pass
  verification are delegated to subordinate models with named roles.
- **Records are ledgers, not prose.** Corrections, declarations, important
  claims, pending decisions and approved values all live in machine-readable
  ledgers (JSONL / JSON); state is rebuilt by replay.
- **Approval binds to execution-time values.** At approval time, a hash of
  the exact values is fixed in a ledger; right before execution it is
  recomputed and compared. A mismatch stops the action and triggers
  re-confirmation (a TOCTOU guard).
- **A mechanism is born together with its measure.** A new mechanism cannot
  be registered without a method for measuring its effect and a next review
  date. A judgment is complete only when both harvest and cost are recorded.

The design metaphor is the Cell Broadband Engine: one PPE that judges, a set
of SPUs that carry the work, a hard separation between the control plane and
the data plane. Bandwidth — tokens, and the user's attention — is the scarcest
resource in the system, and every mechanism exists to allocate it well.

## Organisation (generalised)

```mermaid
flowchart TB
    USER["Chairperson — the user<br/>final approval, direction"]
    PPE["PPE — the integrating agent<br/>premise checks, integration, judgment"]
    MGR["Manager seat — senior subordinate<br/>design, final review"]
    WRK["Worker seats — subordinate models<br/>implementation drafts, research, verification"]
    EXT["Outside eyes — second opinions<br/>public-source checks, dissent"]
    SCR["Script layer — deterministic mechanisms<br/>ledgers, approval lock, decision queue, quota governor"]
    MEM["Memory layer — layered records<br/>conclusions / daily logs / people & group indexes"]

    USER -->|approvals, corrections, direction| PPE
    PPE -->|delegation, with scope and completion checks| MGR
    PPE -->|delegation| WRK
    PPE -->|queries| EXT
    MGR -->|reviewed work| PPE
    WRK -->|structured returns| PPE
    PPE --- SCR
    PPE --- MEM
```

The point is that "who decides what" is fixed in the diagram itself.
Self-reported numbers from subordinates never enter a ledger; verdicts are
given by the integrator alone.

## Contents

### docs/ — the philosophy

| File | Contents |
|---|---|
| [docs/philosophy.md](docs/philosophy.md) | The agent as a company: PPE and SPUs, the Cell-derived design, the token economy |
| [docs/principles.md](docs/principles.md) | Operating principles: the approval lock, decision batching, requirement provenance tags, premise checks, the two-failure stop, ledgers not prose |
| [docs/ledgers.md](docs/ledgers.md) | Why ledgers, not prose: the design of the ledger family and how they cross-reference without double sources of truth |
| [docs/return-format.md](docs/return-format.md) | Control/data separation and the subordinate return contract (a STATUS header plus a structured body) |
| [docs/memory-observability.md](docs/memory-observability.md) | Memory observability P0: a 15 KB hot-layer index, the demotion archive, heartbeat, recall regression test, numbers ledger, workspace audit |

The docs are canonical in Japanese, each with an English summary at the top.

### scripts/ — the mechanisms (8 ledger scripts + 3 observability scripts)

| Script | Role |
|---|---|
| `approval_guard.py` | Approval value lock: fixes a hash of approved values and re-verifies it just before execution (TOCTOU guard) |
| `decision_queue.py` | Decision queue: holds non-urgent decisions and presents them as one batch in a periodic briefing |
| `claim_deps.py` | Claim dependency memo: when an important claim is corrected, its dependents are flagged for re-check |
| `be_metrics.py` | Subordinate quality ledger: records only verdicts given by the integrator |
| `quota_governor.py` | Quota governor: switches backstage-work modes (normal / economy / critical) by remaining allowance |
| `feedback_ledger.py` | Feedback intake ledger: a correction stays OPEN until disposed with the three-point set * |
| `declaration_ledger.py` | Declaration ledger: "I wrote it" closes only after the actual write and a read-back verification * |
| `mechanism_review.py` | Mechanism review ledger: a registration gate and effect judgments in six verbs * |
| `sort_heartbeat_check.py` | Nightly-sort heartbeat: records liveness, failure and the recall score; the morning check reports only stalls |
| `recall_regression.py` | Recall regression test: measures recall@5 nightly with questions built from real memories |
| `workspace_audit.py` | Workspace audit: stray-file baseline check and asset-registry path verification † |

\* These three mechanisms adapt designs from
[muse-agent-operations-kit](https://github.com/Chisiki1/muse-agent-operations-kit)
(Chisiki1, MIT). † The audit idea is adopted in part from
[sousOS-RS/muse-file-management-system](https://github.com/sousOS-RS/muse-file-management-system)
(MIT). See [NOTICE](NOTICE) for the full attribution.

Each script runs standalone (Python 3, standard library only); its store is
created next to the script. Index: [scripts/README.md](scripts/README.md).

### examples/

- [examples/sample-stores/](examples/sample-stores/) — sample ledger and
  state files built from fully fictional data (no real records)
- [examples/sample-conventions.md](examples/sample-conventions.md) — how to
  write the standing-rules file (the operations manual)

## Getting started

```bash
git clone https://github.com/KammyAugust11/anko-be
cd anko-be/scripts
python3 decision_queue.py add --title "Pick a colour for the report cover" --source nightly-job
python3 decision_queue.py list
```

Read [docs/philosophy.md](docs/philosophy.md) and
[docs/principles.md](docs/principles.md), then take the one mechanism that
stings and drop its script into your own setup. There is no need to adopt the
whole system: mechanisms are added one at a time, each together with its way
of being measured.

## License and attribution

MIT License ([LICENSE](LICENSE)). Copyright: **Anko & Kammy**.

This repository is a generalised edition of a real, running system operated
daily by one user and their personal agent. Concrete operating values that
amount to trade secrets (thresholds, frequencies, the actual model
assignments) are not published. Take the philosophy and the mechanisms, and
run them with your own values.

— Anko & Kammy
