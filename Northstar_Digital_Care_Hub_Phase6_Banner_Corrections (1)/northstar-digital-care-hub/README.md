# Northstar Health System | Digital Care Hub

**Synthetic healthcare operations prototype** · Python · Streamlit · SQLite · pandas · Plotly

A locally runnable, interactive prototype for exploring **community-based care referral coordination**: tracking referral status, viewing caseloads and service-level obligations, explaining staff assignment recommendations, reviewing escalations, and exercising auditable workflows in an isolated sandbox.

> **Portfolio / demonstration only.** Northstar Health System, the staff, and all client records are fictional. The application is **not** an electronic health record, clinical decision-support system, authenticated care-management platform, or emergency response tool. Do not enter real patient information.

## At a glance

| Synthetic dataset | Included scope |
|---|---:|
| Referrals | 3,000 |
| Fictional clients | 2,600 |
| Staff | 30 |
| Teams | 4 |
| Service locations | 6 |
| Escalations | 700 |
| SQLite tables | 35 |

The immutable **historical snapshot is dated November 15, 2026**. Sandbox demonstrations use separate copies of the database with simulated actions. The summary counts above describe the **bundled source dataset**, not operational performance metrics.

## Key capabilities

- **Operations Overview:** KPI summaries and Plotly referral status, priority, and source charts.
- **Referral Queue and Details:** search, filtering, status and contextual history.
- **Team Capacity:** workload visibility for fictional teams.
- **Assignment Preview:** deterministic recommendations with candidate eligibility, capacity considerations, rationale, and explicit supervisor approval in the workflow engine.
- **Workflow Analytics:** trends and category breakdowns from the historical dataset.
- **Escalation Management:** SLA and escalation views, reviewer-scope checks, and audited supervisor actions in the sandbox.
- **Workflow Sandbox:** locally simulated referral status changes, outreach, assignments, escalation transitions, and audit inspection.
- **Outreach Validation:** rule-based contradiction checks block known incompatible combinations (for example, “No Answer” with “client answered the phone”). This is **not** general natural-language understanding.

## Application preview

Screenshots will be added after final visual review on Windows. See [screenshot capture guidance](docs/screenshots/README.md). No fabricated UI imagery is included.

## Quick start

### Requirements

- Python **3.12 or 3.13** recommended; SQLite comes with standard Python builds.
- A local desktop browser for the Streamlit UI.

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

For macOS/Linux, activate the virtual environment and run `python -m pip install -r requirements.txt`, then `python -m streamlit run app.py`.

**Existing project environment on Windows:** `& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py`. The root `START_NORTHSTAR.cmd` launcher uses that established environment. Always **extract ZIPs before running launchers**.

### Safe workflow use

1. Open the **Workflow Sandbox** page.
2. Click **Create my sandbox database**. This copies the bundled synthetic database into `.local_workspaces/` (ignored by Git).
3. Select a fictional staff identity and try a workflow action. Staff selection is *simulation*, not login.
4. Inspect the **Audit history** tab and reset the sandbox to discard local changes.

Historical dashboard data is read from the bundled SQLite snapshot; sandbox changes are isolated.

## Architecture

```mermaid
flowchart TD
    U[Local browser] --> UI[Streamlit application / app.py]
    UI --> D[Read-only analytics / dashboard_data.py]
    UI --> SB[Workflow Sandbox / workflow_sandbox_page.py]
    D --> H[(Bundled synthetic SQLite snapshot)]
    H -->|SQLite backup| W[(Isolated local sandbox SQLite)]
    SB --> E[Referral, triage, assignment and escalation engines]
    E --> W
    SB --> A[Audit and integrity views]
    A --> W
```

A fuller explanation of boundaries, data flows and database controls is available in [Architecture](docs/ARCHITECTURE.md).

## Repository map

```text
app.py                         Streamlit navigation and dashboards
dashboard_data.py              Historical read-only queries
assignment_preview.py          Recommendation preview
escalation_dashboard.py         Escalation analytics
workflow_sandbox.py            Local sandbox persistence and operations
workflow_sandbox_page.py       Sandbox user interface
outreach_validation.py         Known-pattern outreach note checks
workflow/                      Transactional business-rule engines
database/schema.sql            35-table relational schema
database/northstar_care_hub.sqlite  Bundled synthetic snapshot
scripts/generate_synthetic_data.py Deterministic data generator
tests/                         Unit, integration and validation checks
styles/main.css                Emerald / ivory / gold UI theme
docs/                          Architecture, safeguards, tests, screenshots
.github/workflows/tests.yml     Cross-platform automated testing
```

## Reproduce the tests

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -W always::ResourceWarning -m pytest tests -q
python tests/validate_schema.py
python tests/validate_synthetic_data.py
```

**Observed on a local Windows Python 3.12 run:** `109 passed, 20 subtests passed, 3 warnings` in pytest. No SQLite `ResourceWarning` appeared. The three other warnings are pandas notices generated when tests use connection wrappers. These are **test environment compatibility notices**, not a clinical-system safety assessment. Run outputs can vary across environments. See [Testing and acceptance](docs/TESTING.md).

## Data safety and engineering limitations

- Only **fictional, synthetic data** may be used. The included database is intended solely for demonstration.
- Simulated actor selection is **not identity verification or production role-based access control**.
- Workflow decisions, prioritization and assignment scoring reflect **illustrative rules**, not validated clinical or institutional policy.
- No HIPAA compliance certification, encrypted hosting, EHR/FHIR integration, live alerting, or multiuser deployment is claimed.
- Narrative contradiction checks only recognize specified patterns. They do not reliably interpret arbitrary clinical text.
- This is a **local single-user prototype**; concurrency, secure access, backups, monitoring, and production operations require separate design and validation.

See [Safety and boundaries](docs/SAFETY_AND_LIMITATIONS.md) before reusing any component.

## Project evolution

The project progressed from requirements and synthetic schema through transactional engines, Streamlit UI, sandbox controls, and Windows acceptance testing. Phase-specific notes are retained under [development history](docs/development-history/) for traceability, while this README describes the **current integrated prototype** rather than any single early phase.

## Portfolio context

This project demonstrates healthcare workflow modeling, relational database design, explainable business rules, Python service logic, Streamlit analytics, synthetic data engineering, audit trail design, automated regression testing, and local deployment troubleshooting.

**Release status:** GitHub publication candidate; final visual screenshots and repository publication are user-controlled steps.
