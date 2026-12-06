# Problem 5 – Safety-Gated Portfolio Management and Execution System

**Candidate:** Rishika Cilji Saravanan  
**Institution:** Vellore Institute of Technology, Chennai  
**College Roll Number:** 23BAI1328  
**GitHub Repository:** https://github.com/RishikasCilji/YUBI-PORTFOLIO-SYSTEM  
**Target Commit SHA:** [INSERT FINAL COMMIT SHA BEFORE SUBMISSION]

## 1. Problem Definition

Portfolio execution systems must ensure that proposed transactions comply with account mandates, instrument eligibility, liquidity requirements, portfolio limits, and authorization rules. They must also prevent stale decisions, duplicate execution, overselling, and inconsistent ledger updates.

The objective is to implement a deterministic, safety-gated portfolio management system in which no proposed transaction can modify financial state without passing independent validation.

## 2. Solution Approach

The implementation separates portfolio decision-making from authorization and execution.

The workflow supports account onboarding, cash deployment, portfolio rebalancing, withdrawals, constraint curing, and de-risking.

Proposed transactions pass through compliance and risk validation before reaching the execution layer. Approved transactions are committed through the ledger, while rejected batches leave account state unchanged.

This design prioritizes correctness and explainability over allowing decision components to directly modify financial state.

## 3. User Interface

A React and TypeScript dashboard provides portfolio overview, client information, holdings, performance metrics, risk and compliance indicators, agent registry information, audit presentation, and workspace settings.

The dashboard consumes read-only backend API endpoints. Agent registry and sample audit events are illustrative presentation elements, not live agent telemetry.

## 4. Architecture and Technical Approach

The backend is implemented in Python 3.11 and organized into separate decision, compliance, execution, ledger, audit, and API responsibilities.

The compliance gate validates ownership, account versions, trading dates, instrument eligibility, transaction sides and quantities, liquidity, holdings, turnover limits, and post-trade portfolio constraints.

The ledger is the authoritative financial-state boundary. Thread synchronization protects critical state modifications, while account-version validation helps reject stale execution decisions.

Financial updates are applied atomically after validation. Audit records use SHA-256 hash linking, with an anchor manifest supporting integrity and truncation checks.

The system uses deterministic synthetic market and account data to make experiments reproducible.

## 5. Invariants and Edge Conditions

The implementation tests the following properties:

- Cash and asset holdings cannot become negative.
- Unauthorized accounts and instruments cannot execute transactions.
- Duplicate and invalid orders are rejected.
- Overselling is prevented.
- Stale account versions and prices are rejected.
- Rejected batches do not partially mutate account state.
- Post-trade portfolio constraints are enforced.
- Audit-chain integrity can be independently verified.

## 6. Empirical Validation

The recorded validation evidence reports:

| Experiment | Result |
|---|---:|
| Automated tests | 67/67 passed |
| Mutation testing | 28/28 mutants killed |
| Adversarial fuzz attempts | 30,000 |
| Fuzz oracle disagreements | 0 |
| Fuzz-approved transactions | 2,896 |
| Fuzz-rejected transactions | 27,104 |
| Base simulation | 50 accounts, 504 days |
| Scalability experiment | 500 accounts, 252,000 account-days |

The results are based on deterministic synthetic workloads. Detailed test logs, fuzz outputs, mutation reports, audit verification, and performance measurements are included in `backend/evidence/`.

## 7. Trade-offs and Scalability

The design favors deterministic validation, atomicity, and auditability over distributed execution throughput. Synchronized ledger operations can become a bottleneck as account concurrency and transaction volume increase.

At 10x workload, likely pressure points include ledger lock contention, repeated portfolio validation, audit serialization, and API response generation. Potential improvements include account-partitioned execution, optimized validation, batched audit persistence, and asynchronous read models.

The 500-account experiment demonstrates behavior only under the tested workload; it does not establish unlimited scalability.

## 8. AI Assistance Audit Log

**Tool used:** OpenAI ChatGPT.

AI assistance was used for architecture discussion, debugging support, documentation drafting, and test-design review.

One documentation error occurred when an AI-generated README draft assumed screenshot filenames that did not match the repository. Comparing the Markdown references against the actual `screenshots/` directory exposed the mismatch. The references were corrected to use the repository's real filenames.

All implementation behavior and reported test results must be verified against the source code and generated evidence files. The candidate remains responsible for the submitted implementation and its technical defense.

## Scope

This is a deterministic synthetic portfolio-management prototype. It does not connect to real brokerage accounts, execute real trades, or manage customer funds.