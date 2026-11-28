# Phase 4.3 — Assignment Recommendation Preview

This release adds an **Assignment Preview** page to the Northstar Health System Digital Care Hub.
It preserves the existing Operations Overview, Referral Queue, Referral Detail, Team Capacity,
Workflow Analytics and documentation pages, and continues to use the synthetic snapshot
of November 15, 2026.

## Start in VS Code (Windows PowerShell)

1. Extract the ZIP file. Open the **`northstar-digital-care-hub`** folder (the folder containing `app.py`) with **File > Open Folder** in VS Code.
2. In the VS Code terminal, run these commands *one at a time*:

```powershell
Test-Path .\app.py
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py
```

`Test-Path` should return `True`. The second command reuses your previously created Python environment.
If that environment doesn't exist, refer to the Phase 4.1 setup instructions and install dependencies first.

## What's new

- **Assignment Preview** sidebar page: choose an eligible unassigned referral;
  review its supervisor scope, priority and required language.
- Uses the *actual Phase 3.3 AssignmentEngine* on a disposable SQLite backup.
- Current-capacity baseline and clearly marked **2×, 3×, 4× hypothetical capacity** scenarios.
- Candidate ranking, score, projected workload, language, expertise and explanation details.
- Exclusion reasons when team members cannot be assigned.
- No authenticated supervisor session, no approval buttons, no assignment changes, and **no changes to the bundled source database**.
- Persistent layout styles in `styles/main.css` and an explicit light Streamlit theme in `.streamlit/config.toml`.

The original engine appends a recommendation audit event to its database. The UI adapter
intentionally runs the engine only on a temporary database copy; even the generated
audit event is discarded. A future release must integrate authentication, authorized
approval, persistent audit logging, and a single transactional concurrency-safe approval path.

The underlying dataset intentionally has coordinators over their proposed capacity limits.
At baseline, **no candidate** can be the correct result. The hypothetical scenarios are
solely meant to demonstrate ranking and explainability, *not* endorse overloading staff.

## Testing

```powershell
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m pytest -q
```

If pytest is absent in your local environment, run `python -m pip install pytest` using
that same environment's Python executable first.

## Project root

This release uses the permanent folder name **`northstar-digital-care-hub`**,
replacing the misleading previous inner folder name `northstar_phase3`.
