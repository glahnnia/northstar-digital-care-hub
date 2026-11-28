# Phase 5.3 | Outreach Narrative Validation

**Change:** Addresses the Windows acceptance-test case in which `No Answer` was paired with the note **“Client answered the phone, successful contact completed.”** Earlier phrase matching did not flag this wording.

The `outreach_validation.py` helper now recognizes additional affirmative-contact expressions (e.g., *client answered*, *client picked up*, *spoke with client*, *contacted client*) and unsuccessful-contact statements (e.g., *did not answer*, *unable to reach*, *no answer*). It includes limited negation and hypothetical wording handling to reduce false alarms.

A recognized conflict produces an inline warning and is **blocked when Record outreach attempt is pressed**, regardless of the acknowledgment checkbox. Users can resolve it by correcting the contact result or their notes. The business engine still enforces structured attempt-result and successful-contact consistency, as implemented in Phase 5.2.

This is **rule-based phrase screening**: it is not reliable language understanding and will not recognize all contradictory narratives. Human review remains essential. Ambiguous cases should not be automatically labeled correct.

## Windows launch

Extract the ZIP. In VS Code choose **File → Open Folder**, select the **inner** `northstar-digital-care-hub` folder containing `app.py`, then launch with:

```powershell
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py
```

If your VS Code terminal is in the **outer** package folder, either `Set-Location .\northstar-digital-care-hub` first or specify `".\northstar-digital-care-hub\app.py"` as the target.

## Acceptance checks

1. Initialize a fresh workflow sandbox, choose the assigned staff actor `NS-CNC-024` and referral `NS-03000`, select `No Answer`.
2. Enter `Client answered the phone, successful contact completed.` and verify the yellow warning appears.
3. Even with the notes-review checkbox checked, press **Record outreach attempt**; verify the application rejects the contradictory entry (no outreach record created).
4. Replace it with `Client did not answer the phone. Follow-up contact will be attempted.`; confirm the warning disappears. Review and save the valid entry; check Audit History and SQLite integrity.
5. Optionally test `Reached` with `Client did not answer`, which should also be flagged.

The bundled SQLite source database and the separate CSS theme are unchanged. All examples are synthetic and not patient records.
