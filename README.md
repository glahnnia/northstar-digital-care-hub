# Northstar Health System | Digital Care Hub

### Healthcare Informatics | Workflow Engineering | Python | Streamlit | SQLite | Operational Analytics

**Project type:** Functional healthcare operations prototype using synthetic data  
**Technologies:** Python, Streamlit, SQLite, SQL, pandas, Plotly, pytest  
**Status:** Public portfolio demonstration | Locally runnable single-user application

## 1. Project Overview

**Northstar Digital Care Hub** is an interactive healthcare operations prototype exploring how a centralized workspace can support **community-based care referral coordination** across intake, prioritization, staff assignment, outreach, escalation oversight, and workflow auditing.

The project combines descriptive operations dashboards with **deterministic, rule-driven workflow engines**. Users can examine a historical synthetic dataset, explore team capacity, preview explainable coordinator recommendations, and test permitted workflow actions in an isolated local sandbox.

The central design question is: **How can referral teams make decisions more consistent, transparent, and traceable while preserving human review?**

> **Synthetic-data demonstration only.** Northstar Health System and every client, staff member, and referral are fictional. The application is **not** an EHR, clinical decision-support system, authenticated care-management platform, or emergency response service. Do not enter real patient information.

### Project Objectives

- Model the referral lifecycle from intake through documentation and resolution.
- Demonstrate transparent prioritization and staff-assignment logic.
- Visualize workload capacity, referral volume, and escalation status.
- Enforce illustrated role, ownership, and supervisor-scope rules.
- Preserve documented changes and audit histories in a simulated environment.
- Detect selected inconsistencies in outreach documentation.
- Keep exploratory historical analysis separate from editable test scenarios.
- Validate business rules and data integrity through automated and hands-on testing.

## 2. Application Preview

These are **actual screenshots of the Streamlit application**, using fictional records. More views are available in [docs/screenshots](docs/screenshots/).

### Operations Overview

![Northstar operations dashboard with referral KPIs and status and priority charts](docs/screenshots/operations_overview_1.png)

*Operational KPI cards and referral distribution charts summarize the synthetic historical snapshot.*

### Referral Queue

![Northstar referral queue with filters and referral records](docs/screenshots/referral_queue_1.png)

*Filters and historical referral records support operational exploration of status, priority, location, and assigned care-coordination staff.*

### Team Capacity

![Northstar Team Capacity screen with staffing and workload indicators](docs/screenshots/team_capacity_1.png)

*Workload indicators provide visibility into assigned cases, staff status, and modeled capacity. Assignment availability is not equivalent to having unused capacity.*

### Explainable Assignment Preview

![Northstar assignment recommendation results showing ranked coordinators and explanations](docs/screenshots/assignment_preview_2.png)

*Eligible coordinators are ranked with stated reasons such as language fit, needs expertise, projected workload, and location experience. A preview does not approve an assignment.*

### Escalation Management

![Northstar escalation overview with historical oversight metrics](docs/screenshots/escalation_management_1.png)

*Historical escalation oversight identifies open escalations tied to closed referrals, with a lifecycle filter and record-level review warnings. The November 15, 2026 snapshot is synthetic and not a live alerting feed.*

### Workflow Sandbox

![Northstar interactive Workflow Sandbox screenshot](docs/screenshots/workflow_sandbox_2.png)

*The isolated sandbox supports intake referrals, need documentation, rule-based priority recommendations with human confirmation, status changes, outreach, supervisor-approved assignment, and audit inspection without modifying historical reporting records.*

## 3. Synthetic Dataset and Scope

| Component | Synthetic records |
|---|---:|
| Referrals | 3,000 |
| Clients | 2,600 |
| Staff | 30 |
| Teams | 4 |
| Service locations | 6 |
| Escalations | 700 |
| SQLite tables | 35 |

The historical dataset is a **November 15, 2026 snapshot**. These figures describe **fictional demonstration data**, not real healthcare volumes, client outcomes, or validated operational performance. A reproducible data generator and relational schema are provided in the repository.

## 4. Application Modules

| Module | Main purpose |
|---|---|
| **Operations Overview** | Referral KPIs, status distribution, priority and source visualizations |
| **Referral Queue and Detail** | Filtering, historical case lookup, related context and records |
| **Team Capacity** | Staff workload, modeled utilization, and team context |
| **Assignment Preview** | Eligibility screening, ranked candidates, reasons and exclusions |
| **Workflow Analytics** | Descriptive care-need and referral-source comparisons |
| **Escalation Management** | Historical escalation queue, reviewer and event oversight, and explicit cross-lifecycle exception filtering |
| **Workflow Sandbox** | Fictional intake, documented needs, priority confirmation, status transitions, outreach, assignment approvals, escalations and audit inspection |
| **System Documentation** | Context, boundaries, rules and technical explanations |

## 5. Workflow Engines and Decision Controls

The **Python workflow engines** distinguish Northstar from a read-only analytics dashboard. Business rules are separated from Streamlit presentation code, validated against the relational SQLite model, and implemented with transactions and history or audit events where applicable.

### 5.1 Referral Lifecycle Engine

**Source:** [workflow/referral_engine.py](workflow/referral_engine.py)

The referral engine controls transitions rather than allowing arbitrary edits. It validates referral state, actor roles and team scope, relevant prerequisites, and reasons for sensitive actions.

Key behaviors include referral status transition checks; staff ownership and supervisor-scope validation; explicit supervisor-approved assignment; referral history recording; and transactional changes to the sandbox database. A referral cannot move to **Ready for Assignment** unless it has an active documented need and a current confirmed priority assessment covering the active needs.

The selected fictional actor ID is a **simulation of role checks**, not a verified identity or production login.

### 5.2 Structured Prioritization

**Source:** [workflow/triage_engine.py](workflow/triage_engine.py) and [workflow/triage_rules.py](workflow/triage_rules.py)

The triage engine applies **illustrative, deterministic priority rules** to structured referral data. In the sandbox, fictional staff can document needs, generate a recommendation, and explicitly confirm a priority. If active needs change after confirmation, the readiness check requires a new assessment. The engine includes documented override behavior rather than autonomous clinical prioritization.

The synthetic workflow uses **Critical, High, Standard, and Routine** classifications. These are **prototype business-rule categories**, not validated medical triage criteria.

### 5.3 Explainable Staff Assignment Recommendations

**Source:** [workflow/assignment_engine.py](workflow/assignment_engine.py) and [assignment_preview.py](assignment_preview.py)

Assignment recommendations follow two distinct stages:

**Eligibility checks** consider active coordinator roles, supervisor and team scope, staff availability, configured capacity, and required service language.

**Ranking factors** include language proficiency, documented-need expertise, projected utilization, and previous familiarity with the referring location.

The engine returns ranked candidates, explanations for the rankings, and reasons for exclusion. It can return a **no-match** outcome rather than forcing an ineligible assignment.

The rule set is versioned (**ASG-1.0**), and recommendation actions generate audit information. **A supervisor must separately approve an actual assignment.** Hypothetical capacity multipliers in the preview are what-if exercises, not evidence-based staffing guidance.

### 5.4 SLA Obligations and Escalation Engine

**Source:** [workflow/sla_escalation_engine.py](workflow/sla_escalation_engine.py)

The engine supports synthetic SLA policies with **clock-hour or business-day deadlines**, operating calendars and time zones, on-track/approaching/overdue classifications, and reconciliation against qualifying outreach.

Escalation workflows also demonstrate:

- Open, Under Review, Action Taken, and Closed status transitions
- Reviewer and actor authorization based on **actual referral-team scope**
- Reasons for corrective reviewer reassignment
- History and audit events for permitted actions
- Separation of escalation changes from referral status changes

A reviewer name in a record alone does **not** establish authorization. The reviewer must have appropriate supervisory or administrative scope. Historical escalation dashboards are read-only and do not send alerts.

**Cross-lifecycle exception review:** The historical snapshot includes **141 non-closed escalations associated with closed referrals**. These two statuses have independent lifecycles; the Escalation Management page surfaces the mismatch through a metric, **Referral lifecycle** filter, **Lifecycle review** column and record-level warning. It does not automatically close or reopen any records.

### 5.5 Outreach Documentation Validation

**Source:** [outreach_validation.py](outreach_validation.py)

The sandbox checks structured outreach attempt outcomes against specified narrative phrases. An example is **No Answer** paired with *“Client answered the phone, successful contact completed.”*

The application recognizes selected contradictions, presents warnings, and **blocks saving a known conflicting entry**, even when a review acknowledgment has been selected. Mixed notes describing an initially unsuccessful attempt followed by successful contact require a documented review reason. Consistent notes can be recorded through the normal workflow.

This is **pattern-based text screening**, not comprehensive natural-language understanding or a substitute for human documentation review.

### 5.6 Audit History and Sandbox Isolation

**Source:** [workflow_sandbox.py](workflow_sandbox.py) and [workflow_sandbox_page.py](workflow_sandbox_page.py)

The application creates a **local editable copy** of the bundled SQLite snapshot for workflow simulations. Historical reporting remains tied to the source dataset. The sandbox supports simulated actions, history review, and reset. For a running local Streamlit instance, a browser URL workspace locator enables refresh to reopen the same sandbox and reconstruct the synthetic action clock; this locator is **not authentication or an access-control mechanism**.

Workflow events and histories make changes inspectable for testing. This is **not** a production-grade immutable audit service, secure identity system, or HIPAA-compliant platform.

## 6. Architecture

```mermaid
flowchart TD
    U[Local browser] --> UI[Streamlit application]
    UI --> D[Read-only analytics]
    UI --> S[Workflow sandbox]
    D --> H[(Synthetic historical SQLite)]
    H -->|Local database copy| W[(Sandbox SQLite)]
    S --> E[Referral / triage / assignment / SLA engines]
    E -->|Validated transactions| W
    E -->|Events and history| W
    S --> A[Audit and integrity views]
    A --> W
```

The **historical snapshot** powers descriptive views. The **sandbox copy** receives authorized synthetic test actions. Workflow modules are independently testable and do not depend on the browser UI for their business rules.

See [System Architecture](docs/ARCHITECTURE.md) for the full explanation.

## 7. Technical Approach

| Technology | Application |
|---|---|
| **Python** | Business-rule engines, data validation, workflow coordination and synthetic data generator |
| **SQLite / SQL** | 35-table relational model, constraints, transactions, historical event recording |
| **Streamlit** | Local web interface, simulation controls and dashboards |
| **pandas** | Data retrieval and tabular preparation |
| **Plotly** | Interactive operational charts |
| **pytest / unittest** | Unit, regression, integration, and acceptance testing |
| **CSS** | Emerald, ivory and gold application theme |
| **GitHub** | Project code, documentation, visual demonstrations and version history |

## 8. Testing and Acceptance

Development included automated regression testing and manual Windows Streamlit walkthroughs of referral creation, documented needs, priority confirmation, assignment-readiness checks, outreach validation, browser-refresh restoration, capacity scenarios, supervisor-approved assignment, and cross-lifecycle escalation review.

**Latest verified GitHub Actions run** (Python 3.12, Windows and Linux):

| Check | Windows | Linux |
|---|---|---|
| pytest tests | **136 passed** | **136 passed** |
| Additional subtests | **29 passed** | **29 passed** |
| Other warnings | **3 pandas warnings** | **3 pandas warnings** |
| Synthetic database validation | **Passed** | **Passed** |

[View the successful cross-platform GitHub Actions run](https://github.com/glahnnia/northstar-digital-care-hub/actions/runs/46236294365). The suite is **not entirely warning-free**. Automated and browser acceptance checks demonstrate specified prototype workflows; they do not establish production security, clinical safety, or regulatory compliance.

### Reproduce the tests

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -W always::ResourceWarning -m pytest tests -q
python tests/validate_schema.py
python tests/validate_synthetic_data.py
```

For test coverage, warnings and remaining manual checks, see [Testing and Acceptance](docs/TESTING.md).

## 9. Run Locally

Use **Python 3.12 or 3.13** and a local browser. From the repository root:

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The included [START_NORTHSTAR.cmd](START_NORTHSTAR.cmd) was configured for the original Windows project environment; users on other machines may need to adjust its virtual-environment path.

### Try a sandbox workflow

1. Open **Workflow Sandbox** and create a local sandbox copy if prompted.
2. Select a fictional staff identity and choose **Referral actions**.
3. Create a fictional intake referral, document at least one need, generate a priority recommendation, and confirm it.
4. Move the referral through **Under Review** to **Ready for Assignment**.
5. Open **Assignment review**, select the referral and authorized simulated supervisor, and request ranked candidates. When no staff qualify under baseline capacity, the sandbox can demonstrate an explicitly fictional capacity scenario.
6. Inspect the recorded action and audit history; **Reset sandbox** discards local test modifications.

Never enter real patient data. Fictional staff selection does not authenticate a person.

## 10. Repository Structure

```text
northstar-digital-care-hub/
├── README.md
├── app.py
├── dashboard_data.py
├── assignment_preview.py
├── escalation_dashboard.py
├── outreach_validation.py
├── workflow_sandbox.py
├── workflow_sandbox_page.py
├── workflow/                 # Referral, needs, triage, assignment and escalation engines
├── database/                 # Schema and synthetic SQLite dataset
├── scripts/                  # Synthetic data generator
├── data/                     # Data generation summaries
├── styles/                   # UI CSS
├── tests/                    # Automated tests and validators
├── .github/workflows/        # Windows and Linux continuous integration
├── docs/
│   ├── ARCHITECTURE.md
│   ├── TESTING.md
│   ├── SAFETY_AND_LIMITATIONS.md
│   ├── development-history/
│   └── screenshots/          # Additional screenshots
├── requirements.txt
├── requirements-dev.txt
└── START_NORTHSTAR.cmd
```

## 11. Limitations and Responsible Use

- **Synthetic records only:** no real patient records or protected health information.
- **No production authentication:** simulated roles are not verified user identities.
- **Not clinical decision support:** prioritization and SLA rules are examples, not medically validated pathways.
- **No live integrations:** no EHR, HL7/FHIR, CRM, insurer or patient-system connection.
- **No live response service:** no emergency dispatch, real-time monitoring, or notifications.
- **Single-user local architecture:** secure hosting, encryption controls, multiuser concurrency, backups, monitoring and formal privacy/security assessment would require separate engineering.
- **Limited text validation:** contradiction detection recognizes selected language patterns only.

See [Safety and Limitations](docs/SAFETY_AND_LIMITATIONS.md).

## 12. Development Process and Project Significance

Northstar was developed through requirements definition, **synthetic relational data modeling**, transactional **Python business-rule engines**, Streamlit interface development, isolated workflow simulation, iterative defect correction, and automated and hands-on acceptance testing. Phase-specific notes remain in [Development History](docs/development-history/).

Unlike a static dashboard, the prototype illustrates how a care-coordination system might **evaluate requests, check eligibility, explain recommendations, enforce workflow restrictions, preserve histories, and support review of operational exceptions**.

This project demonstrates transferable experience in **healthcare informatics, systems analysis, database design, workflow engineering, explainable decision support, data-quality rules, audit trail design, application development, and test-driven refinement**.

Potential future enhancements include authenticated staff accounts, securely managed integrations, governed organizational policy configuration, multiuser support and formal security/performance validation. **None are claimed as implemented.**

---

**Project Type:** Healthcare Informatics and Applied Software Engineering Portfolio Project  
**Data Classification:** Synthetic / Demonstration  
**Historical Snapshot:** November 15, 2026  
**Deployment Scope:** Local, single-user prototype  

**Developed by Glahnnia “Renee” Rates, MSHS, CCHW II**  
*Public Health Informatics | Applied AI | Workforce Development | Data Analytics*
