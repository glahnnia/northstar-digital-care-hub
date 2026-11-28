# Phase 4.4 — Escalation Management (read-only)

This release extends the **Phase 4.3.1 Windows-safe Streamlit project**. It preserves the original `northstar-digital-care-hub` root, synthetic SQLite database, existing assignment preview, and separate stylesheet.

## New page

Select **Escalation Management** from the sidebar. The interface provides:
- Open escalation, high/critical open, distinct affected-referral, and closed-escalation/active-referral metrics.
- A synthetic governance flag where an escalation remains open although its referral is closed.
- Category and status visualizations.
- An escalation queue filtered by status, severity, category and a text search of referral codes, reviewer codes and reasons.
- A selected escalation detail view with referral status, reviewer, reason, closure disposition and immutable action history.

**No writes occur.** Escalation review and closure controls are intentionally not exposed because supervisor authentication and live authorization have not been integrated and tested.

## Snapshot values

Based on the original November 15, 2026 synthetic snapshot: **700 total escalations**, **230 open**, **60 critical/high open**, **171 closed escalations with active referrals**. Values are fictional, not operational alerts. The governing source of truth is `database/northstar_care_hub.sqlite`.

## Launch on Windows

Extract this ZIP. In VS Code, use **File → Open Folder** and select the inner `northstar-digital-care-hub` folder containing `app.py` (not the outer downloaded release folder). Open a terminal and confirm:

```powershell
Test-Path .\app.py
```

That should return `True`. Then run:

```powershell
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py
```

No new Python dependency is needed beyond the prior release. Keep your Phase 4.3.1 directory as a backup.

## Automated testing

From the project root, with `pytest` installed:

```powershell
python -m pytest -q tests
```

Seven new read-only escalation data tests were added. The combined application/workflow unit suite passed **81 tests** in the development environment. Streamlit browser behavior and Windows UI interactions must still be verified on the user's computer.

## Remaining

Phase 4.5: integrated authorization and workflow actions (with isolated data copies). Phase 5: full end-to-end and usability validation. Phase 6: GitHub publication.
