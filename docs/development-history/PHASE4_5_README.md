# Phase 4.5 — Integrated Workflow Sandbox

**Northstar Health System Digital Care Hub** — local synthetic portfolio prototype.

This release preserves every Phase 4.4 dashboard and adds a **Workflow Sandbox** navigation page. The sandbox is the only page that changes records. It uses a separately copied SQLite database; all original dashboard pages continue to read the bundled historical dataset.

## Run on Windows (VS Code PowerShell)

1. Extract the ZIP. In VS Code choose **File → Open Folder** and select the **inner `northstar-digital-care-hub` folder**, the one containing `app.py`.
2. Verify the terminal's directory with `Test-Path .\app.py` (expect `True`).
3. Run this command on **one line**, by itself:

```powershell
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py
```

If using a different Python installation, install `requirements.txt` in a virtual environment, then run `python -m streamlit run app.py`.

## What can you do?

- **Referral actions**: create a synthetic intake referral, submit a permitted status change, and view its status history. Choose a fictional staff actor and document a reason.
- **Outreach**: record a contact attempt on a currently assigned case; only its owner may submit it.
- **Assignment review**: run the Phase 3 recommendation engine and approve an eligible coordinator within the simulated supervisor's team. All baseline coordinators are over capacity. An explicitly selected capacity multiplier can be applied **only to the working copy**; this is a what-if scenario, not a staffing recommendation. An approval re-runs eligibility rules.
- **Escalations**: advance an escalation through the permitted states, document actions, and close it with a disposition. The referral's independent status remains unchanged.
- **Audit history**: inspect recent events and run SQLite integrity/foreign-key checks.

## Important safeguards and limitations

- Clicking **Create my sandbox database** creates a separate local file under `.local_workspaces/<session-token>.sqlite` via SQLite backup. **`database/northstar_care_hub.sqlite` is never a write target.**
- **Reset sandbox** discards simulated actions by restoring the working copy from the bundled dataset.
- Staff identity is selected from a dropdown; it is **not verified or authenticated**. This is an educational simulation of Python business-rule permissions, NOT production authorization or a HIPAA-ready application.
- Assignment approval is a single-user local demonstration. For production use, recommendation revalidation and assignment would need a single atomic transaction with real authentication and stricter concurrency controls.
- Simulated action timestamps start on November 29, 2026 and advance by two minutes with each successful UI action. No real-world alerts or healthcare decisions are generated.
- The historical dashboards retain their original November 15, 2026 snapshot; sandbox actions do not appear in those read-only historical dashboards.
- A sandbox creates local files. Do not publish `.local_workspaces/` in GitHub, and do not deploy this action interface to a public internet server.
- The original Phase 3 workflow engines and their business rules are retained. This release does not yet represent a completed security, accessibility, or browser-interaction review; comprehensive assessment is planned for Phase 5.

## Tests

From the project root:

```powershell
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m unittest discover -s tests -v
```

New `tests/test_workflow_sandbox.py` covers isolated copy/reset, no source mutation, valid/invalid status transitions, outreach ownership, escalation independence, capacity-gated assignment approval, and SQLite integrity. Existing workflows and dashboard tests are also retained.
