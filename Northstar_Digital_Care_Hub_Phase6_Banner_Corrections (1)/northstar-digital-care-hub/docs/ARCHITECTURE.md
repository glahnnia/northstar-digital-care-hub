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
| Business-rule engines | `workflow/referral_engine.py`, `triage_engine.py`, `assignment_engine.py`, `sla_escalation_engine.py` | Transition/eligibility validations and auditable database transactions |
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
- The sandbox creates a separate `.local_workspaces/<token>.sqlite` copy on the local machine. Its files are ignored by Git.
- Workflow engines write to the sandbox using SQLite transactions, validations, and audit/history tables.
- No app-level login, external database service, network API, or EHR connector is implemented.

## Demonstrated decision controls

- Referral status transition checks, team/owner scope checks, and documented closure outcomes.
- Triage classifications under illustrative deterministic priority rules with human confirmation/override logic.
- Assignment candidate ranking, staff eligibility/capacity logic and supervisor approval.
- SLA/escalation transitions, reviewer scope checks and auditable corrective reviewer reassignment.
- Outreach attempt notes checked for known contradiction phrases, with blocking when detected.

## Data integrity and testing

- Schema: **35 tables**; synthetic snapshot: **3,000 referrals** and **2,600 clients**.
- SQLite integrity and foreign-key checks pass on the shipped snapshot.
- Database resource handling uses explicit connection closure in the areas covered by acceptance tests.
- Cross-platform test workflow is included, but GitHub Actions test results should be reported **only after the workflow actually runs**.

## Deliberate non-goals

No secure login, identity proofing, PHI storage, clinical diagnosis, emergency escalation service, live integrations, distributed concurrency guarantees, or production access control.
