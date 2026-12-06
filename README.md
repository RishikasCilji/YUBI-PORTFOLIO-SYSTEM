# Yubi Assignment
## Safety-Gated Portfolio Management and Execution System

A deterministic, compliance-first portfolio management system demonstrating how portfolio decisions can be validated, risk-controlled, executed atomically, and independently audited through a layered backend architecture and a React-based monitoring dashboard.

The system emphasizes architectural reliability, financial invariants, authorization, risk management, execution safety, and auditability.

---

## 1. Project Overview

Portfolio management systems must do more than calculate allocations and generate trade orders. They must ensure that every proposed action:

- Complies with the account's investment mandate.
- Respects instrument eligibility and allocation constraints.
- Maintains liquidity and prevents overselling.
- Satisfies trading limits and execution rules.
- Cannot bypass authorization or compliance checks.
- Preserves account consistency under concurrent state changes.
- Produces verifiable audit records.

This project implements a safety-gated portfolio management and execution architecture in which proposed actions pass through validation and authorization before reaching the ledger.

**Core principle:**

> If an action cannot be validated against the current account state and applicable rules, it must not be executed.

### Key objectives

1. Enforce portfolio and account-level investment constraints.
2. Prevent unauthorized or unsuitable transactions.
3. Maintain atomic and consistent ledger updates.
4. Support onboarding, deployment, withdrawal, curing, and de-risking workflows.
5. Detect and recover from portfolio risk-limit violations.
6. Maintain tamper-evident audit records.
7. Verify correctness through automated testing, adversarial fuzzing, mutation testing, and scalability experiments.

---

## 2. System Architecture

The project separates decision-making, authorization, execution, financial state management, audit verification, and presentation.

### 2.1 Backend Architecture

```mermaid
flowchart TD
    A[Portfolio and Account State] --> B[Decision Layer]
    B --> C[Compliance and Risk Gate]
    C --> D{Validation Result}

    D -->|Approved| E[Execution Layer]
    D -->|Rejected| F[Reject Without Execution]

    E --> G[Ledger Layer]
    G --> H[Atomic State Modification]
    H --> I[Audit Recording]

    F --> J[Rejection Audit]
    I --> K[Audit Chain Verification]
    J --> K

    style C fill:#dceafe,stroke:#2563eb,color:#111
    style D fill:#fef3c7,stroke:#d97706,color:#111
    style H fill:#dcfce7,stroke:#16a34a,color:#111
```

### 2.2 Trade Validation and Execution Flow

```mermaid
flowchart TD
    A[Proposed Transaction Batch] --> B[Input and Ownership Validation]
    B --> C[Account Version Validation]
    C --> D[Instrument Eligibility]
    D --> E[Trading Rules and Limits]
    E --> F[Cash and Holdings Validation]
    F --> G[Post-Trade Portfolio Validation]

    G --> H{All Checks Passed?}

    H -->|No| I[Reject Entire Batch]
    H -->|Yes| J[Atomic Ledger Execution]

    I --> K[Record Rejection]
    J --> L[Update Balances and Holdings]
    L --> M[Record Execution]

    K --> N[Audit Verification]
    M --> N
```

### 2.3 Frontend and Backend Integration

```mermaid
flowchart TD
    A[React and TypeScript Frontend] --> B[Vite Development Server]
    B --> C[API Proxy]
    C --> D[Python Backend API]
    D --> E[Portfolio Simulation]

    E --> F[Overview API]
    E --> G[Clients API]
    E --> H[Portfolios API]
    E --> I[Risk API]
    E --> J[Agents API]
    E --> K[Audit API]

    F --> L[Dashboard]
    G --> L
    H --> L
    I --> L
    J --> L
    K --> L
```

### 2.4 Backend Architectural Layers

| Layer | Responsibility |
|---|---|
| Account and portfolio state | Maintains balances, holdings, mandates, and account versions |
| Decision layer | Produces proposed portfolio actions |
| Compliance and risk gate | Validates authorization, eligibility, liquidity, and risk constraints |
| Execution layer | Enforces the approved execution path |
| Ledger | Performs validated financial state updates atomically |
| Audit subsystem | Records events and supports integrity verification |
| API layer | Exposes simulation data to the frontend |

### Design Principles

- **Separation of concerns:** Decision generation, authorization, execution, ledger mutation, and audit verification are distinct responsibilities.
- **Fail-closed authorization:** Unapproved actions cannot proceed.
- **Defense in depth:** Financial invariants are checked at appropriate layers.
- **Atomic execution:** Rejected or stale executions must not partially modify financial state.
- **Deterministic behavior:** Identical inputs and initial state produce reproducible results.
- **Auditability:** Important operations produce verifiable records.

---

## 3. Core Capabilities

### 3.1 Compliance and Authorization

The compliance gate validates proposed transactions before execution, including:

- Account and decision ownership.
- Account-state version consistency.
- Trading-day validity.
- Instrument eligibility.
- Transaction side and quantity validity.
- Minimum order requirements.
- Cash availability.
- Existing holdings and overselling restrictions.
- Portfolio allocation and post-trade constraints.
- Daily and rolling turnover limits.
- Workflow-specific permissions.

Invalid transactions are rejected before they can alter financial state.

### 3.2 Portfolio Lifecycle Management

| Operation | Purpose |
|---|---|
| ONBOARD | Initialize an account under the permitted onboarding workflow |
| DEPLOY | Allocate eligible idle cash |
| CURE | Address an existing portfolio constraint violation |
| WITHDRAW | Process withdrawals under liquidity and authorization rules |
| DERISK | Reduce portfolio risk when required |

### 3.3 Atomic Ledger Execution

The ledger is the authoritative component responsible for financial balance and holding modifications.

Safeguards include:

- Non-negative cash and holdings validation.
- Atomic balance and unit updates.
- Idempotency for supported flow-posting operations.
- Account-version checks.
- Protection against stale execution decisions.

### 3.4 Risk Management

The system supports instrument and allocation limits, liquidity requirements, post-trade validation, risk-reduction workflows, stress-induced violation detection, and controlled recovery.

### 3.5 Audit Integrity

The audit subsystem maintains a hash-linked record structure and supports chain-integrity verification, entry-count and head-hash anchoring, and truncation detection when the corresponding anchor manifest is available.

---

## 4. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.11 | Backend implementation |
| React | Frontend interface |
| TypeScript | Frontend type safety |
| Vite | Frontend development and production build |
| CSS | Dashboard styling |
| Python unittest / pytest-compatible tests | Automated testing |
| Thread synchronization | Ledger consistency and atomic updates |
| JSON / JSONL | Structured reports and audit records |
| CSV | Account-level and compliance reporting |
| SHA-256 | Audit-chain integrity verification |

---

## 5. Backend API Endpoints

The frontend consumes the backend's read-only API.

| Endpoint | Purpose |
|---|---|
| `/api/health` | Backend health check |
| `/api/overview` | Portfolio overview and simulation metrics |
| `/api/clients` | Simulated client information |
| `/api/portfolios` | Portfolio and allocation information |
| `/api/risk` | Risk information |
| `/api/agents` | Agent registry information |
| `/api/audit` | Audit information |

The API exposes simulation information for dashboard monitoring. It does not connect to brokerage accounts or execute real-world trades.

---

## 6. Frontend Dashboard

The React dashboard presents backend simulation results through the following sections:

| Section | Description |
|---|---|
| Overview | Portfolio summary, NAV, allocation, execution and audit indicators |
| Clients | Simulated client and account information |
| Portfolios | Portfolio holdings and allocation information |
| Performance | Starting AUM, ending NAV, returns, Sharpe ratio, and simulation metrics |
| Risk & Compliance | Drawdown, compliance checks, execution-gate results, and risk indicators |
| AI Agents | Registry of specialized workflow components |
| Audit Trail | Clearly labelled illustrative workflow events |
| Settings | Local workspace display preferences |

Performance and Risk & Compliance retrieve their displayed metrics from the backend overview API.

The AI Agents registry and sample Audit Trail events are presentation elements and should not be interpreted as live agent telemetry or a live event stream.

---

## 7. Repository Structure

```text
YUBI-PORTFOLIO-SYSTEM/
│
├── README.md
├── .gitignore
│
├── backend/
│   ├── src/
│   │   └── pms/
│   ├── tests/
│   ├── tools/
│   ├── evidence/
│   ├── out/
│   ├── Dockerfile
│   ├── Makefile
│   ├── pyproject.toml
│   └── SUBMISSION.md
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.ts
│
└── screenshots/
    ├── overview.png
    ├── performance.png
    ├── agents.png
    ├── clients.png
    ├── client-portfolios.png
    ├── portfolios.png
    ├── risk&compliance.png
    └── settings.png
```

---

## 8. Running the System

The backend and frontend currently run in separate terminals.

### 8.1 Backend Setup and Execution

From PowerShell:

```powershell
cd "$env:USERPROFILE\Downloads\YUBI-PORTFOLIO-SYSTEM\backend"

$env:PYTHONPATH = "$PWD\src"

python -m pms.api
```

Backend address:

`http://127.0.0.1:8000`

To execute the complete backend simulation and validation demo:

```powershell
python -m pms.cli demo
```

To run the automated tests:

```powershell
python -m unittest discover -s tests -v
```

### 8.2 Frontend Setup and Execution

Open a second PowerShell terminal:

```powershell
cd "$env:USERPROFILE\Downloads\YUBI-PORTFOLIO-SYSTEM\frontend"

npm install

npm run dev -- --host 127.0.0.1 --port 5174
```

Open the application:

`http://127.0.0.1:5174/`

### 8.3 Frontend Production Build

From the frontend directory:

```powershell
npm run build
```

---

## 9. Validation and Testing

The backend includes automated regression tests, mutation testing, adversarial fuzz testing, audit verification, stress testing, and scalability experiments.

### 9.1 Automated Tests

| Metric | Result |
|---|---:|
| Total tests | 67 |
| Passed | 67 |
| Failed | 0 |

### 9.2 Mutation Testing

| Metric | Result |
|---|---:|
| Mutants introduced | 28 |
| Mutants killed | 28 |
| Surviving mutants | 0 |

### 9.3 Adversarial Fuzz Testing

| Metric | Result |
|---|---:|
| Attempts | 30,000 |
| Approved and executed | 2,823 |
| Rejected | 27,177 |
| Oracle disagreements | 0 |
| Approved post-trade violations | 0 |
| Volume budget breaches | 0 |
| Ledger invariant failures | 0 |

### 9.4 Simulation and Stress Testing

| Scenario | EOD hard breaches | Maximum days to cure |
|---|---:|---:|
| Base simulation | 0 | 0 |
| Adversarial 2.5x | 0 | 0 |
| Extreme 5x | 37 | 1 |

The base simulation covered 50 accounts over 504 days, representing 25,200 audited account-days.

The extreme 5x scenario detected 36 equity-cap breaches and 1 liquidity breach. No unsuitable trades were executed.

These results demonstrate the system's behavior under the tested deterministic synthetic workloads. They do not guarantee correctness for every possible production workload.

---

## 10. Validation Evidence

The backend `evidence/` directory contains generated validation outputs.

| Evidence | Purpose |
|---|---|
| `test_log.txt` | Automated test execution log |
| `fuzz.json` | Adversarial fuzz-testing results |
| `demo_stdout.txt` | Simulation execution output |
| `audit_verify.txt` | Audit-chain verification result |
| `mutation_stdout.txt` | Mutation-testing summary |
| `mutation_report.txt` | Individual mutation results |
| `latency_and_scale.json` | Runtime, latency, and scalability measurements |
| `summary.json` | Consolidated validation summary |
| `audit_base.manifest.json` | Audit-chain anchor information |

The evidence files provide supporting details for the reported validation results.

---

## 11. Screenshots

The following screenshots demonstrate the working frontend dashboard. All screenshots are stored in the repository's `screenshots/` directory.

### Overview Dashboard

![Overview Dashboard](screenshots/overview.png)

### Performance Dashboard

![Performance Dashboard](screenshots/performance.png)

### Risk and Compliance Dashboard

![Risk and Compliance Dashboard](screenshots/risk%26compliance.png)

### AI Agents Dashboard

![AI Agents Dashboard](screenshots/agents.png)

Additional screenshots:

- [Clients Dashboard](screenshots/clients.png)
- [Client Portfolios](screenshots/client-portfolios.png)
- [Portfolio Dashboard](screenshots/portfolios.png)
- [Settings](screenshots/settings.png)

---

## 12. Security and Reliability Considerations

The implementation prioritizes financial-state correctness and controlled execution.

Important safeguards include:

- Explicit authorization before execution.
- Account ownership validation.
- Stale account-version rejection.
- Ledger-level balance and holdings invariants.
- Atomic financial state modification.
- Idempotent flow-posting protection.
- Transaction-side and instrument eligibility checks.
- Portfolio post-trade validation.
- Tamper-evident audit verification.
- Regression and adversarial testing.

The ledger is treated as the authoritative boundary for financial balance and holding updates.

---

## 13. Known Limitations and Scope

This project is an engineering prototype developed for the Yubi Engineering Campus Challenge.

1. **Deterministic synthetic data:** Accounts, instruments, prices, and market scenarios are generated for simulation.
2. **No live brokerage integration:** The backend does not submit real orders to a broker or exchange.
3. **No real customer funds:** No actual financial accounts or customer assets are modified.
4. **Deterministic decision logic:** The system demonstrates controlled decision and execution workflows; it is not a live autonomous investment adviser.
5. **No complete crash-recovery guarantee:** Audit-chain integrity verification is not a complete write-ahead logging or distributed recovery architecture.
6. **Bounded scalability evidence:** The 500-account workload demonstrates measured behavior under tested conditions, not unlimited scalability.
7. **Synthetic market assumptions:** Performance and risk results depend on the simulation parameters and stress scenarios.

The project should be understood as a safety-focused portfolio-management and execution prototype, not a production-ready financial service.

---

## 14. Submission Summary

The project demonstrates a portfolio-management system built around the principle that:

> A financial decision should not be executed merely because it was generated; it must first be authorized, validated against the latest account state, and committed safely.

The implementation combines a safety-gated Python backend, deterministic portfolio simulation, atomic ledger operations, audit verification, automated validation, and a React-based monitoring dashboard.

**All displayed financial results are derived from deterministic synthetic data. No real bank accounts, brokerage accounts, or customer funds are connected or modified.**

---

## 15. License and Usage

This repository was developed as part of the Yubi Engineering Campus Challenge.

Unless a separate license file specifies otherwise, the project should be treated as a challenge submission and engineering demonstration. Use in production financial systems requires additional security, compliance, operational, and regulatory review.
