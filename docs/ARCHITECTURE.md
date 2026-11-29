# System architecture

## Purpose and scope

Northstar Digital Care Hub is a **single-machine learning/portfolio prototype** using synthetic community-based care records, not a health information system for real clients.

## Major parts

| Layer | Code | Responsibility |
|---|---|---|
| UI | `app.py`, `styles/main.css` | Streamlit dashboards, navigation and presentation |
| Historical read model | `dashboard_data.py`, `assignment_preview.py`, `escalation_dashboard.py` | Read from the bundled SQLite dataset; render operational views |
| Sandbox UI | `workflow_sandbox_page.py` | Form input, fictional actor selection, error/success feedback |
| Sandbox coordination | `workflow_sandbox.py` | Create/reset isolated SQLite copies, simulate timestamps, call workflow engines |
| Business-rule engines | `workflow/referral_engine.py`, `workflow/needs_engine.py`, `workflow/triage_engine.py`, `workflow/assignment_engine.py`, `workflow/sla_escalation_engine.py` | Documented needs, transition and eligibility checks, priority confirmation, and auditable database transactions |
| Data model | `database/schema.sql` | Relational entities, history, audit tables, constraints |
| Data generation | `scripts/generate_synthetic_data.py` | Reproducible fictional test dataset |
| Validation | `tests/` | Unit, integration, data and database integrity checks |

## Data path

```mermaid
flowchart LR
    X[Streamlit browser session] --> R[Historical dashboard readers]
    R --> H[(Source SQLite - synthetic snapshot)]
    H -->|backup on sandbox creation| S[(Local sandbox .sqlite)]
    X --> F[Sandbox UI / simulated actor]
    F --> G[Business-rule engines]
    G -->|validated SQL writes| S
    G -->|audited events| S
```

- The source dataset remains the immutable **historical reporting reference** through read-only dashboard query connections.
- The sandbox creates a separate `.local_workspaces/<token>.sqlite` copy on the local machine. Its files are ignored by Git. A browser URL locator reconnects to the same local copy after refresh; it is not an authentication or access-control token.
- Workflow engines write to the sandbox using SQLite transactions, validations, and audit/history tables.
- No app-level login, external database service, network API, or EHR connector is implemented.

## Demonstrated decision controls

- Referral status transition checks, team/owner scope checks, documented closure outcomes, and readiness prerequisites requiring an active need and a current confirmed priority assessment.
- Triage classifications under illustrative deterministic priority rules with human confirmation/override logic.
- Assignment candidate ranking, staff eligibility/capacity logic and supervisor approval.
- SLA/escalation transitions, reviewer scope checks and auditable corrective reviewer reassignment. A separate read-only escalation dashboard flags cross-lifecycle exceptions (open escalations linked to closed referrals) without mutating them.
- Outreach attempt notes checked for known contradiction phrases, with blocking when detected.

## Data integrity and testing

- Schema: **35 tables**; synthetic snapshot: **3,000 referrals** and **2,600 clients**.
- SQLite integrity and foreign-key checks pass on the shipped snapshot.
- Database resource handling uses explicit connection closure in the areas covered by acceptance tests.
- Cross-platform GitHub Actions testing has been verified: [136 tests and 29 subtests passed on Windows and Linux](https://github.com/glahnnia/northstar-digital-care-hub/actions/runs/46236294365) for the final functional correction. Later commits require their own verification.

## Deliberate non-goals

No secure login, identity proofing, PHI storage, clinical diagnosis, emergency escalation service, live integrations, distributed concurrency guarantees, or production access control.
