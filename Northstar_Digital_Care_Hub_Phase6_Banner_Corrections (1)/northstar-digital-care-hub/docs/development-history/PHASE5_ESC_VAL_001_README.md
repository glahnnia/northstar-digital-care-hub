# Phase 5.1 — Escalation Reviewer Scope Correction (ESC-VAL-001)

This update addresses the synthetic reviewer/team mismatch discovered during the Windows Streamlit workflow sandbox test.

## Root cause

Historical synthetic escalation **#700** for **NS-02987** has reviewer **NS-SUP-026**, while its active case owner **NS-CNC-018** belongs to Care Navigation Team 3 under **NS-SUP-027**. The previous scope check correctly rejected NS-SUP-026 but did not offer an audited correction pathway.

## Changes

- `workflow/sla_escalation_engine.py`: validates explicit reviewers at opening, provides a read-only reviewer-scope diagnostic, and adds an authorized `reassign_reviewer()` operation. A team supervisor with referral scope or program administrator may reassign to a reviewer who also has valid scope. The action is transactional, requires a reason, and writes an immutable escalation event and before/after audit record.
- `workflow_sandbox.py`: exposes the reviewer diagnostic and controlled reassignment adapters.
- `workflow_sandbox_page.py`: shows a reviewer/team mismatch warning and an explicit correction control (no automatic mutation).
- `tests/test_escalation_reviewer_scope.py`: eight regression tests, including full escalation lifecycle and preservation of referral status.

**Not changed:** synthetic historical database, original referral assignments, prior escalation history, assignment scoring, separate CSS, or other sandbox functions.

## Windows verification (new sandbox)

1. Unzip, and open the **inner** `northstar-digital-care-hub` folder (containing `app.py`) in VS Code.
2. In its terminal run `Test-Path .\app.py` and verify `True`.
3. Start Streamlit with `& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py`.
4. Open **Workflow Sandbox** and click **Create my sandbox database**. Previous sandbox sessions are not automatically migrated to this release; recreate any needed demonstrations.
5. Set simulated staff actor to **NS-SUP-027**, open **Escalations**, choose **#700 · NS-02987 · ESC-02 · Open**.
6. Confirm the mismatch warning. Enter a documented reason and click **Reassign escalation reviewer to staff #27**. This modifies **only the sandbox copy**. It does not close the escalation or referral.
7. The next interaction should show assigned reviewer **27**; move the escalation **Open → Under Review → Action Taken → Closed**, documenting actions and closure disposition. Observe the referral remains **Assigned** throughout.
8. Open **Audit history** and confirm `ESCALATION_REVIEWER_REASSIGNED` and subsequent `ESCALATION_TRANSITION` events, `SQLite integrity: ok`, and 0 foreign-key violations.

The application uses **fictional, user-selected staff IDs** to illustrate rules. It does not authenticate real employees or provide clinical services. The source database may contain *other* reviewer/team mismatches; they are **not silently rewritten**. Each needs an authorized, audited correction in the sandbox.

## Validation

Run `python -m unittest discover -s tests -p 'test_*.py' -q` from the project root. The new release passed 80 tests in this build environment. Browser rendering and Windows behavior still require user testing.
