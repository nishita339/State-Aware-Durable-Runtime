# State-Aware Durable Runtime (SADR)

**A Governed, State-Externalized Execution Runtime for Long-Horizon AI Agents with $\mathcal{O}(1)$ Working Context Projection, Formal Behavioral Contracts, Physical Workspace Rollback, and Cryptographic Auditability.**

[![Tests](https://img.shields.io/badge/tests-74%20passed-brightgreen?style=flat-square&logo=pytest)](https://github.com/nishita339/State-Aware-Durable-Runtime)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.14-blue?style=flat-square&logo=python)](https://github.com/nishita339/State-Aware-Durable-Runtime)
[![FastAPI](https://img.shields.io/badge/server-FastAPI%20%2B%20WebSockets-009688?style=flat-square&logo=fastapi)](https://github.com/nishita339/State-Aware-Durable-Runtime)
[![Frontend](https://img.shields.io/badge/dashboard-React%20%2B%20Tailwind%20CSS-38bdf8?style=flat-square&logo=react)](https://github.com/nishita339/State-Aware-Durable-Runtime)
[![License: MIT](https://img.shields.io/badge/license-MIT-green?style=flat-square)](LICENSE)

---

## Overview

Autonomous LLM agents frequently fail over extended multi-step trajectories because standard frameworks treat the **conversation transcript as the primary state store**. As execution horizons grow:

1. **Context Bloat & Attention Dilution:** Appending every thought, tool call, and raw observation scales working context linearly per step ($\mathcal{O}(t^2)$ cumulative token processing).
2. **Context & Memory Poisoning:** Prompt injections or erroneous tool outputs persist in the prompt window and corrupt downstream decisions.
3. **Unchecked Speculative Mutations:** Partial writes or destructive commands mutate disk/environment state with no transactional rollback path.
4. **Fabricated Completion Claims:** Agents declare tasks complete when physical environment state contradicts the claim.

**SADR (State-Aware Durable Runtime)** solves this by treating long-horizon reliability as a **systems and state-management problem**. The LLM acts strictly as an untrusted, ephemeral *Proposer* inside a deterministic 7-layer supervisory runtime:

```
┌────────────────────────────────────────────────────────────────────┐
│                   LLM Proposer (Ephemeral Context)                 │
│   Proposes atomic actions; cannot directly mutate canonical state  │
│   or bypass environment-grounded completion verification.          │
└─────────────────────────────────┬──────────────────────────────────┘
                                  │ ActionProposal
                                  ▼
┌────────────────────────────────────────────────────────────────────┐
│  Layer 3: Behavioral Contracts & Drift Monitor (contracts.py)      │
│   • PreActionGate (forbidden rules & preconditions before dispatch)│
│   • ActionMonitor (mid-flight invariant assertions)                │
│   • PostActionAudit (postconditions & sliding-window drift D*<0.27)│
└─────────────────────────────────┬──────────────────────────────────┘
                                  │ Approved Action
                                  ▼
┌────────────────────────────────────────────────────────────────────┐
│  Layer 1 & 2: MAGE State Tree & MEA Loop (state_store.py, mea_loop)│
│   • Manager -> Executor (fresh O(1) context) -> Deterministic      │
│     Auditor evaluating workspace files & predicates                │
│   • Hierarchical StateTree: Grow, Compress, Maintain, Revise       │
│   • JSON StateStore + ACID WAL-mode SQLiteStateStore               │
└─────────────────────────────────┬──────────────────────────────────┘
                                  │ Verified State Diff
                                  ▼
┌────────────────────────────────────────────────────────────────────┐
│  Layer 4: Memory Lifecycle Governor (memory_governor.py)           │
│   • Write-path injection filter & polarity/numeric contradiction   │
│     detection against Canonical ground truth                       │
│   • Tiered decay (Episodic 15%, Semantic 2%, Procedural 0.5%)      │
└─────────────────────────────────┬──────────────────────────────────┘
                                  │ Checkpoint / Failure
                                  ▼
┌────────────────────────────────────────────────────────────────────┐
│  Layer 5: Recovery Engine (recovery.py)                            │
│   • Physical workspace file snapshots (SHA-256 + reversible bytes) │
│   • Rewind-IL loop/cycle/regression detection                      │
│   • Escalation: RETRY -> ROLLBACK -> BRANCH -> ESCALATE -> ABORT   │
└─────────────────────────────────┬──────────────────────────────────┘
                                  │ Completion Claim
                                  ▼
┌────────────────────────────────────────────────────────────────────┐
│  Layer 6: 3-Tier Anti-Fabrication Firewall (firewall.py)           │
│   • Tier 1: ToolSchema parameter validation                        │
│   • Tier 2: Workspace path confinement + EnvironmentCheck suite    │
│   • Tier 3: Single-use execution nonces + HMAC-SHA256 attestation  │
└─────────────────────────────────┬──────────────────────────────────┘
                                  │ Sealed Event
                                  ▼
┌────────────────────────────────────────────────────────────────────┐
│  Layer 7: Cryptographic Hash-Chained WAL (lineage.py)              │
│   • os.fsync append-only JSONL DAG with CRC32 + SHA-256 chaining   │
│   • Full tamper detection & deterministic state replay             │
└────────────────────────────────────────────────────────────────────┘
```

---

## Core Architectural Modules

| Module | Responsibility | Key Capabilities |
|:---|:---|:---|
| [runtime.py](src/state_aware_runtime/runtime.py) | Master Orchestrator | Ties all 7 layers together; manages sessions, metrics, checkpoints, and firewall verification |
| [state_store.py](src/state_aware_runtime/state_store.py) | MAGE State Plane | `StateTree` (`grow`, `compress`, `maintain`, `revise`, `get_context_view`), `StateStore`, and ACID `SQLiteStateStore` |
| [mea_loop.py](src/state_aware_runtime/mea_loop.py) | Manage-Execute-Audit | Strict role separation, bounded `O(1)` milestone window, blocked-action feedback, and strict predicate `Auditor` |
| [contracts.py](src/state_aware_runtime/contracts.py) | Behavioral Contracts | `PreActionGate`, `ActionMonitor`, `PostActionAudit`, and sliding-window drift $D^*$ tracking |
| [memory_governor.py](src/state_aware_runtime/memory_governor.py) | Memory Governance | Regex anti-poisoning, token+3-gram cosine similarity, canonical contradiction quarantine, and tiered decay |
| [recovery.py](src/state_aware_runtime/recovery.py) | Recovery & Snapshots | `CheckpointManager` with physical workspace file restore, `RollbackEngine`, and `SelfConsistencyMonitor` |
| [firewall.py](src/state_aware_runtime/firewall.py) | 3-Tier Firewall | `ToolSchema` checks, path confinement, observable `EnvironmentCheck` predicates, and HMAC-SHA256 attestation |
| [lineage.py](src/state_aware_runtime/lineage.py) | Cryptographic WAL | CRC32 + SHA-256 hash-chained JSONL log, `verify_integrity()`, causal DAG export, and `replay()` |
| [llm_adapter.py](src/state_aware_runtime/llm_adapter.py) | LLM Provider Layer | `OpenAIAdapter`, `AnthropicAdapter`, and offline deterministic `MockLLMAdapter` with token tracking |
| [sandbox.py](src/state_aware_runtime/sandbox.py) | Sandboxed Executor | `LocalSandboxExecutor` with path confinement, dangerous-shell blocking, timeouts, and HMAC attestation |
| [presets.py](src/state_aware_runtime/presets.py) | Policy Presets | `ContractPresets` and `FirewallPresets` for instant safety contracts and schema validation |
| [client.py](src/state_aware_runtime/client.py) | Async Python SDK | `SADRClient` and `RemoteSession` for connecting external agents or swarms |
| [server/](src/state_aware_runtime/server/app.py) | FastAPI + WebSockets | Multi-tenant REST API, Prometheus `/metrics`, live WebSocket event multiplexer, and React static serving |
| [frontend/](frontend/src/App.jsx) | React + Tailwind UI | Interactive Governance Console with live stream, $D^*$ drift meter, `O(1)` context view, WAL replay, and memory inspector |

---

## Empirical Benchmark & Ablation Results

Evaluated using the reproducible filesystem-backed benchmark harness (`benchmarks/run_experiment.py --trials 25 --stages 15`, output archived in [benchmarks/results/experiment_results.json](benchmarks/results/experiment_results.json)) under stochastic context-rot drift, prompt-injection memory poisoning, transient corrupting writes, and premature completion claims:

| Configuration | Task Completion | Fault Recovery | Mean Total Tokens | Final Context | Hard Violations | Fab. Leakage | Physical RTO |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Linear ReAct (Baseline)** | 0.0% | 0.0% | 62,504 | 3,331 tok | 8.40 | 100.0% | N/A |
| **Sliding-Window ReAct ($k=6$)** | 0.0% | 0.0% | 29,064 | 890 tok | 7.88 | 100.0% | N/A |
| **SADR: MAGE + MEA Only** | 0.0% | 0.0% | 9,577 | 724 tok | 2.36 | 0.0% | N/A |
| **SADR: + Behavioral Contracts** | 24.0% | 0.0% | 16,512 | 703 tok | **0.00** | 0.0% | N/A |
| **SADR: + MemGov & Physical Rollback** | **100.0%** | **100.0%** | 24,689 | 710 tok | **0.00** | 0.0% | 21.44 ms |
| **Full SADR (All 7 Layers + Firewall)** | **100.0%** | **100.0%** | **24,401 (-61.0%)** | **698 tok (-79.1%)** | **0.00** | **0.0%** | **20.65 ms** |

Key measured findings:
- **Horizon Scaling (5 to 25 stages, up to 61 steps):** Linear ReAct reaches `168,818` cumulative tokens (`5,585` final working context tokens), while Full SADR consumes `52,066` tokens (**-69.2% token reduction**, `908` final working context tokens).
- **Adversarial Security Probes ($n=25$ each):** Completion fabrication blocked **100.0%** with Firewall enabled vs. **0.0%** disabled; HMAC-SHA256 attestation tampering blocked **100.0%**; memory poisoning & canonical contradictions blocked **100.0%**.
- **Cryptographic WAL & Significance:** **100.0%** of SADR sessions pass CRC32 + SHA-256 hash-chain verification (`p = 1.23e-5`, two-sided Wilcoxon signed-rank test vs. Linear ReAct for both completion and token savings).

---

## Quick Start

### 1. Installation

```bash
git clone https://github.com/nishita339/State-Aware-Durable-Runtime.git
cd State-Aware-Durable-Runtime

# Install core runtime, test suite, and server dependencies
pip install -e ".[dev,server]"

# Optional: install LLM provider SDKs (OpenAI / Anthropic)
pip install -e ".[llm]"
```

### 2. CLI Commands

```bash
# Run deterministic end-to-end MEA demo (no API key required)
python -m state_aware_runtime.cli demo --objective "Analyze and verify microservice"

# Run governed agent inside LocalSandboxExecutor with preset safety contracts
python -m state_aware_runtime.cli run --objective "Create and verify workspace summary" --provider mock

# List persisted state sessions
python -m state_aware_runtime.cli sessions

# Inspect MAGE StateTree statistics for a session
python -m state_aware_runtime.cli inspect <session_id>

# View lineage summary
python -m state_aware_runtime.cli lineage <session_id>

# Verify CRC32 + SHA-256 hash chain and deterministically replay WAL
python -m state_aware_runtime.cli replay <session_id>
```

### 3. Examples & Empirical Benchmarks

```bash
# End-to-end governed runtime demo
python examples/demo_run.py

# Adversarial contract, firewall, and recovery verification
python examples/verify_governance.py

# Run full multi-trial comparative & ablation benchmark suite
python benchmarks/run_experiment.py --trials 25 --stages 15
```

---

## React + Tailwind Governance Console & API Server

### Launch Backend + Built React UI

The production React + Tailwind bundle is compiled into `src/state_aware_runtime/server/static/` and served directly by FastAPI:

```bash
uvicorn state_aware_runtime.server.app:app --app-dir src --host 0.0.0.0 --port 8000
```

- **Governance Console:** `http://localhost:8000`
- **Swagger / OpenAPI Docs:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health`
- **Prometheus Metrics:** `http://localhost:8000/metrics`
- **WebSocket Stream:** `ws://localhost:8000/v1/sessions/{session_id}/stream`

### Frontend Development Mode (Vite Hot Reload)

```bash
cd frontend
npm install
npm run dev       # Vite dev server on http://localhost:5173 (proxies API & WS to :8000)
npm run build     # Rebuilds static bundle into src/state_aware_runtime/server/static/
```

---

## Python Client SDK

```python
import asyncio
from state_aware_runtime.client import SADRClient

async def main():
    async with SADRClient(base_url="http://localhost:8000") as client:
        session = await client.create_session(
            objective="Migrate database schema and update backend models",
            tenant_id="engineering_team",
            max_drift_score=0.27,
        )

        # Fetch O(1) bounded working context
        context = await session.get_bounded_context(max_tokens=4096)

        # Pre-Action Gate evaluation
        eval_result = await session.propose_and_evaluate(
            tool_name="execute_migration",
            parameters={"migration_file": "v2_schema.sql"},
            rationale="Apply indexed column additions",
        )

        if eval_result["allowed"]:
            await session.commit_result(
                tool_name="execute_migration",
                parameters={"migration_file": "v2_schema.sql"},
                output="Migration completed in 42ms.",
                state_diff={"db_schema_version": "v2.0"},
                tokens_used=180,
            )

        # Environment-grounded completion verification
        claim = await session.claim_completion(
            artifacts=["v2_schema.sql"],
            evidence={"db_schema_version": "v2.0"},
        )
        print("Completion Verified:", claim["allowed"], claim["verdict"])

asyncio.run(main())
```

---

## Docker & Kubernetes Deployment

```bash
# Multi-service stack (FastAPI + Redis + PostgreSQL + MinIO + Prometheus)
cd deploy
docker compose up -d

# Kubernetes deployment with HPA (5 to 100 pods)
kubectl apply -f deploy/k8s/deployment.yaml
```

---

## Automated Test Suite

Run the full test suite covering all 7 runtime layers, cryptographic WAL tamper detection and replay, physical workspace rollback, 3-tier firewall attestation, semantic contradiction quarantine, ACID SQLite persistence, client SDK, and FastAPI/WebSocket endpoints:

```bash
pytest tests/ -v
```

Currently **74 tests pass** (`test_runtime.py`, `test_research_features.py`, `test_server.py`, `test_client.py`).

---

## Repository Structure

```text
State-Aware-Durable-Runtime/
├── .github/workflows/ci.yml           # Python CI + Docker build + React/Vite build
├── benchmarks/
│   ├── run_experiment.py              # Multi-trial comparative & ablation benchmark suite
│   └── results/experiment_results.json
├── deploy/
│   ├── Dockerfile                     # Multi-stage non-root container
│   ├── docker-compose.yml             # FastAPI + Redis + Postgres + MinIO + Prometheus
│   ├── prometheus.yml
│   └── k8s/deployment.yaml            # Kubernetes manifest with HPA
├── examples/
│   ├── demo_run.py                    # End-to-end runtime walkthrough
│   └── verify_governance.py           # Contract, firewall & recovery verification
├── frontend/                          # React + Vite + Tailwind CSS Governance Console
│   ├── src/
│   │   ├── api/sadrApi.js
│   │   ├── components/                # TopBar, CommandBar, Sidebar, SessionHero, InspectorTabs
│   │   └── App.jsx
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.js
├── src/state_aware_runtime/
│   ├── __init__.py
│   ├── cli.py
│   ├── client.py
│   ├── config.py
│   ├── contracts.py
│   ├── firewall.py
│   ├── lineage.py
│   ├── llm_adapter.py
│   ├── mea_loop.py
│   ├── memory_governor.py
│   ├── presets.py
│   ├── recovery.py
│   ├── runtime.py
│   ├── sandbox.py
│   ├── state_store.py
│   └── server/
│       ├── app.py
│       ├── config.py
│       ├── schemas.py
│       ├── state_manager.py
│       ├── ws_manager.py
│       └── static/                    # Production React + Tailwind build output
├── tests/
│   ├── test_client.py
│   ├── test_research_features.py
│   ├── test_runtime.py
│   └── test_server.py
├── pyproject.toml
├── LICENSE
└── README.md
```

---

## License

Released under the **MIT License**. See [LICENSE](LICENSE) for details.
Copyright (c) 2026 Nishita Singh.
