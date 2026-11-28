# Northstar Digital Care Hub | Phase 4.2 (Read-only Capacity Foundation)

## Changes
- Moved the former inline CSS into `styles/main.css`; `app.py` loads it with an absolute path based on `__file__`.
- Preserved the corrected high-contrast emerald/ivory/gold styling and existing Operations Overview, Referral Queue, Referral Detail, and Workflow Analytics.
- Added a read-only Team Capacity page using real queries against the bundled synthetic SQLite database.
- Displays active assignments, weighted workload, configured capacity, and team filters.

## Run on Windows PowerShell
Extract this ZIP to a new folder, then in VS Code choose **File > Open Folder** and select the inner `northstar_phase3` folder.

In its terminal:

```powershell
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py
```

This version is read-only; staff assignment recommendations in the existing engine can write audit events and are **not** called by the UI. Full supervised approval and permissions integration remain future work.

All data is synthetic. Capacity thresholds and workload weights are fictional demonstrations.
