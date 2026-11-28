# Phase 4.3.1 — Windows Assignment Preview Fix

This maintenance release corrects a Windows `[WinError 32]` file-lock error that could occur when the Assignment Preview tried to delete its temporary SQLite copy after a recommendation.

## What changed

- `assignment_preview.py` now explicitly closes all SQLite connections to both the source and temporary snapshot before deleting the temporary directory. Python's `with sqlite3.connect(...)` handles transactions but does not close connections; this is important on Windows.
- The original scoring rules, all other pages, CSS, and the synthetic SQLite database are unchanged.
- Two regression tests verify connection cleanup after a successful recommendation and after a rejected request.
- All 74 tests pass in the development environment. The Windows browser scenario should be confirmed locally.

## Run the corrected app on Windows

1. Stop the previous Streamlit server in VS Code with **Ctrl+C**.
2. Extract this ZIP into a **new folder** (do not merge the old release into this one).
3. In VS Code, choose **File > Open Folder**, and select the inner **`northstar-digital-care-hub`** folder that contains `app.py`.
4. In the terminal, execute each command separately:

```powershell
Test-Path .\app.py
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -m streamlit run app.py
```

`Test-Path` should display `True`. No package reinstallation is needed if your existing virtual environment still works.

5. Open **Assignment Preview**, select a referral, and click **Preview assignment recommendations** with current capacity, then try the 3× hypothetical scenario.

**Expected baseline:** “No eligible coordinator” may be correct because all 24 coordinators are at or above their synthetic configured capacity. The crucial fix is that neither scenario should produce `PermissionError: [WinError 32]`.

## Safety and limitations

This release remains a read-only synthetic prototype. The temporary database is discarded after each preview. No live approvals or changes to the source database are made. The fix has been tested under Linux with connection-lifecycle regression tests but has not been directly browser-tested on Windows in this environment.
