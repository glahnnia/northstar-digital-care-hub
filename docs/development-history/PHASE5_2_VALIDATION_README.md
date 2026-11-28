# Northstar Digital Care Hub — Phase 5.2 Validation

## Fixes
- Structured outreach results and successful-conversation flags are cross-validated by the Python workflow engine. `Reached` requires a true conversation flag; `No Answer`, `Voicemail`, and `Undeliverable` require false. `Declined` and `Other` remain configurable because the outcome alone does not establish whether a conversation took place.
- The Streamlit Outreach tab derives contact success for unambiguous results. For ambiguous results, users explicitly select the conversation outcome. The form requires a notes-review acknowledgement and checks several obvious contradictory phrases; this is a limited heuristic, not reliable natural-language validation.
- Referral action selectors display the external referral code alongside the internal database ID.
- Prior reviewer/team authority checks and the approved escalation-reassignment path are retained.
- Historical synthetic SQLite database remains unchanged; interactive actions run in a sandbox copy.

## Windows instructions
Open the inner `northstar-digital-care-hub` folder containing `app.py` in VS Code. Check `Test-Path .\app.py` returns `True`. Then use `& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py`.

## Test commands
`python -m unittest discover -s tests -p "test_*.py"`

## Limitations
This is synthetic demonstration software: caller-selected fictional staff identities are not authentication; text-note validation cannot establish semantic consistency for arbitrary notes; no live healthcare systems, clinical triage, or real notifications. Browser/Windows acceptance testing remains necessary.
