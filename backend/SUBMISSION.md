# Yubi Engineering Campus Challenge
## Problem Statement 5 — Safety-Gated Portfolio Management System

### 1. Project Summary

This submission presents a safety-gated portfolio management and execution backend designed to enforce investment constraints, prevent unauthorized transactions, maintain financial-state consistency, and provide verifiable audit records.

The central design principle is:

**A portfolio decision must not be executed simply because it was generated. It must be validated against the applicable mandate, authorization rules, and current account state before execution.**

The implementation emphasizes correctness, deterministic behavior, defense in depth, and testable financial invariants.

### 2. Architecture

The system separates responsibilities across the following components:

1. **Account and Portfolio State:** Maintains account balances, holdings, mandate information, and state versions.
2. **Decision Layer:** Produces proposed portfolio actions.
3. **Compliance and Risk Gate:** Validates account ownership, instrument eligibility, order constraints, liquidity, portfolio limits, and workflow authorization.
4. **Execution Venue:** Accepts approved decisions and prevents unauthorized execution.
5. **Ledger:** Performs financial state changes with invariant checks and atomic updates.
6. **Audit Subsystem:** Records events and verifies audit-chain integrity.

This separation prevents decision generation from directly modifying financial state.

### 3. Key Engineering Decisions

#### Fail-Closed Authorization

Every proposed action must pass the compliance and authorization gate. Rejected or invalid decisions cannot proceed through the approved execution path.

#### Ledger as the Financial State Boundary

The ledger is the authoritative component for cash and holdings modifications. Other components must use its validated interfaces instead of directly modifying account balances.

#### Optimistic Concurrency Protection

Execution decisions are bound to the account version against which they were approved. The ledger checks the expected version while holding its lock.

If an intervening contribution, withdrawal, or other account modification changes the version, the stale trade is rejected. This prevents an outdated decision from overwriting newer account state.

#### Atomic Execution

Financial updates are validated before commitment. Rejected or stale executions must not partially update balances or holdings.

#### Audit Integrity

The audit subsystem maintains hash-linked records and uses anchor manifests to detect integrity failures and truncation.

### 4. Portfolio Lifecycle

The implementation supports controlled lifecycle operations:

- **ONBOARD:** Initializes an account under the permitted onboarding workflow.
- **DEPLOY:** Allocates eligible idle cash.
- **CURE:** Addresses existing portfolio constraint violations.
- **WITHDRAW:** Processes withdrawals subject to liquidity and authorization rules.
- **DERISK:** Reduces portfolio risk when the required conditions are satisfied.

Each operation is subject to its own validation and authorization requirements.

### 5. Testing and Verification

The final regenerated evidence reports:

| Validation | Result |
|---|---:|
| Automated tests | 67/67 passed |
| Mutation testing | 28/28 mutants killed |
| Adversarial fuzz attempts | 30,000 |
| Fuzz oracle disagreements | 0 |
| Approved post-trade violations in fuzz testing | 0 |
| Ledger invariant failures in fuzz testing | 0 |
| Base simulation hard breaches | 0 |
| Unsuitable trades executed | 0 |
| Audit-chain entries verified | 3,013 |

The regression suite includes authorization, workflow, ledger, audit, concurrency, simulation, and stress-testing scenarios.

The concurrency regression specifically injects an account contribution between venue validation and ledger commitment. It verifies that the stale trade is rejected and that the intervening contribution survives.

### 6. Simulation and Scalability

The base simulation evaluates 50 accounts across 504 days, producing 25,200 audited account-days.

Results:

- Zero end-of-day hard breaches.
- Zero unsuitable trades executed.
- 722 approved baskets.
- 87 forced sells.
- All 50 accounts remained within their drawdown limits.

The 500-account scalability workload evaluates 252,000 account-days and reports:

- Zero end-of-day hard breaches.
- Zero unsuitable trades executed.
- All 500 accounts within their drawdown limits.
- A measured runtime of 170.2 seconds in the validated environment.

These results describe the tested synthetic workloads and are not production performance guarantees.

### 7. Adversarial and Stress Testing

The fuzz workload evaluates 30,000 transaction attempts. It reports zero oracle disagreements, zero approved post-trade violations, and zero ledger invariant failures.

The stress framework also evaluates conditions beyond the modeled operating assumptions:

- The 2.5x adversarial scenario completed without end-of-day hard breaches.
- The extreme 5x scenario detected 38 hard breaches, with a maximum cure time of one day.
- No unsuitable trades were executed in either scenario.

The extreme scenario demonstrates that the system detects conditions it cannot maintain within normal constraints rather than silently treating them as safe.

### 8. Known Limitations

This implementation is an engineering prototype using synthetic accounts, instruments, prices, and market scenarios.

It does not:

- Connect to a live broker or exchange.
- Execute real financial transactions.
- Manage real customer funds.
- Provide regulated investment advice.
- Guarantee production-grade distributed recovery.
- Claim unlimited scalability based on the tested workloads.

The audit-chain implementation provides integrity and truncation verification but is not a complete write-ahead logging or crash-recovery architecture.

### 9. Future Engineering Improvements

Potential extensions include persistent transactional storage, durable event sourcing, distributed execution and recovery, external audit anchoring, live market-data integration, broker sandbox connectivity, and expanded property-based testing.

### 10. Submission Evidence

The `evidence/` directory contains the regenerated outputs supporting the reported results:

- `test_log.txt`
- `fuzz.json`
- `demo_stdout.txt`
- `audit_verify.txt`
- `mutation_stdout.txt`
- `mutation_report.txt`
- Performance and scalability reports

### 11. Candidate and Repository Information

- **Candidate Name:** [Enter your name]
- **Institution:** [Enter your institution]
- **Roll Number:** [Enter your roll number]
- **GitHub Repository:** [Enter repository URL]
- **Target Commit Hash:** [Enter final commit hash]
- **AI Assistance Audit Log:** [Describe tools used and the extent of assistance, consistent with the challenge rules]

---

**Final engineering statement**

The system is designed around a strict separation between proposing a financial action and authorizing its execution. By combining compliance validation, account-version checks, atomic ledger updates, and tamper-evident audit verification, the implementation demonstrates how safety invariants can be enforced and tested throughout a portfolio execution lifecycle.