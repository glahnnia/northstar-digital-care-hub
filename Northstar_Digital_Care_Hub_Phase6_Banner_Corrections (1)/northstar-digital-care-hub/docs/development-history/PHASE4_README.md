# Northstar Health System | Digital Care Hub
## Phase 4.1 — Operations Overview and Referral Queue

**Project type:** Community-based care operations prototype  
**Data:** Entirely synthetic; no real patient or employer data  
**Mode:** Read-only Streamlit dashboard for the first Phase 4 increment

## What's working

- **Operations Overview:** Active referrals, unassigned cases, open escalations and historically overdue active SLA obligations, plus status, priority, and source breakdowns.
- **Referral Queue:** Search by referral code, staff code or source. Filter by status, priority and service location; view matching records.
- **Referral Detail:** Select a record and review linked needs, outreach attempts, status changes, priority assessments and escalations.
- **Workflow Analytics:** Descriptive volume charts by care need and source.
- **Other pages:** Team Capacity and Escalation Management are labeled placeholders for Phase 4.2, not implemented work queues.

## Local run

Prerequisite: Python 3.10+.

```bash
# From the folder containing app.py:
python -m pip install -r requirements.txt
streamlit run app.py
```

Use the locally shown Streamlit URL (usually `http://localhost:8501`). The database is included in `database/northstar_care_hub.sqlite`.

The app uses **a fixed historical synthetic scenario snapshot (November 15, 2026)**. It should not be interpreted as real-time clinical or operational monitoring. Current row states reflect the generator's scenario; re-running the generator changes that scenario.

## Testing

```bash
python -m unittest discover -s tests -p 'test_dashboard_data.py' -v
python -m unittest discover -s tests -p 'test_*.py'
```

## Design and governance decisions

- Emerald `#173D2B`, warm ivory `#FAF8F0`, and gold `#B58B35` follow the Phase 1 specification's visual direction.
- UI access is read-only because there is **no production authentication or authorized user-session mapping**. Do not interpret a selected referral as permission to modify it.
- The `workflow/` modules from Phase 3.4 are packaged unchanged and will be connected to authorized controls after the integration tests are developed.
- No PHI, live EHR integrations, clinical triage, or emergency response actions are included.
- The overdue overview metric includes active referrals that have a nonsuperseded, unfinished SLA obligation with a due timestamp preceding the synthetic snapshot; it is not a complete historical SLA compliance measure.
- There is currently no completed end-to-end Streamlit browser test. Data access unit tests validate SQLite queries and returned relationships, not browser rendering.

## Phase 4.2 plan

1. Staff workload and assignment recommendations with explainable candidates.
2. Escalation queue, associated histories, and supervisor review flow.
3. Controlled workflow actions: establish an explicitly selected **synthetic actor** with scope checks, confirmations, and temporary database copies for demos and tests.
4. Integration tests for priority changes, SLA recomputation, and referral actions.
5. Additional KPI definitions and scenario-consistent date filtering.

## Repository layout

```text
northstar_phase3/
├── app.py                    # Streamlit UI (Phase 4.1)
├── dashboard_data.py         # Read-only SQLite query layer
├── requirements.txt          # UI dependencies
├── PHASE4_README.md          # This guide
├── workflow/                 # Phase 3 modules (unchanged)
├── database/                 # SQL schema + synthetic SQLite DB
├── tests/                    # Existing and dashboard tests
├── scripts/                  # Synthetic data generator
└── data/                     # Generated data summaries
```
