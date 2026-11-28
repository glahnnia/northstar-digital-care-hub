# Northstar Digital Care Hub | Phase 5.4 Technical Acceptance

**Status:** Conditional technical acceptance for a synthetic portfolio prototype. Browser acceptance and resource-warning cleanup remain open.

## Automated evidence

- **95/95 unit and integration tests pass** in the validation environment.
- `PRAGMA integrity_check` returns `ok`; `PRAGMA foreign_key_check` returns no violations.
- Bundled historical dataset retains **3,000 synthetic referrals**.
- Read-only SQLite connection rejects an attempted `UPDATE`.
- Source database SHA-256: `f2620a8353f6868bff736a70d38c12871217b38125c50b590c19073782b62961`; identical to Phase 5.3 source package.
- Explicit connection closure added to the `dashboard_data.py` read-only access layer, with regression coverage.
- Existing tests for assignment, escalation reviewer scope, outreach validation, and sandbox workflows pass.

## Outstanding items (do not call these passed)

1. The full regression run still emits SQLite `ResourceWarning: unclosed database` notices from other paths (including test fixtures); isolate and close the remaining connections before claiming warning-free execution.
2. The Phase 5.4 UI has not yet been launched and visually inspected on the user's Windows PC.
3. Real authentication and production authorization, patient data, EHR integration, live alerting, and clinical decision making are out of scope. The simulator uses selectable fictional identities.
4. The rule-based narrative validator cannot detect all natural-language contradictions; do not describe as general NLP or clinical validation.
5. Historic synthetic governance exceptions, e.g. mismatched reviewer assignments, are demonstration cases and are not automatically rewritten.

## Windows acceptance walkthrough

1. Extract ZIP. Double-click `START_NORTHSTAR.cmd` from the *outer* extracted package folder, or open inner `northstar-digital-care-hub` in VS Code and launch with the established `carehub-venv`.
2. Confirm **Operations Overview**, **Referral Queue**, **Referral Detail**, **Team Capacity**, **Assignment Preview**, **Workflow Analytics**, **Escalation Management**, **Workflow Sandbox**, and **System Documentation** load.
3. Verify dark emerald headings, readable radio labels, chart axes, and all message banners.
4. Create a sandbox and confirm `PRAGMA integrity_check` is OK with 0 foreign-key violations in the Audit tab.
5. Verify *No Answer* + *client answered the phone* flags a contradiction, then after acknowledgment still rejects save. Correct the notes to *Client did not answer* and verify save.
6. Verify supervisor scoped recommendation and escalation reviewer mismatch resolution; referral remains unchanged after escalation closure.
7. Confirm the bundled historical dashboards are independent of sandbox writes.

## Repeatable commands (from inner project folder)

```powershell
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m unittest discover -s tests -p "test_*.py" -q
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py
```

**Publishability:** Suitable to prepare portfolio documentation with explicit synthetic-data and prototype limitations, subject to the remaining acceptance items.
