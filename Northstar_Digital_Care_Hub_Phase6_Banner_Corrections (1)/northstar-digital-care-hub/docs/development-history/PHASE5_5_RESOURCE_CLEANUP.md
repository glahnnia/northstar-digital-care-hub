# Phase 5.5 | SQLite Resource Cleanup

## Scope

Targeted the outstanding SQLite `ResourceWarning: unclosed database` notices from the Phase 5.4 test suite. No production authentication or live clinical systems are involved.

## Changes

Updated the SQLite test helper connections in:
- `tests/test_referral_engine.py`
- `tests/test_triage_engine.py`
- `tests/test_assignment_engine.py`
- `tests/test_escalation_reviewer_scope.py`

Previously, these helpers used `with sqlite3.connect(...) as connection`, which performs transaction commit/rollback but does **not** close the connection. They now use `with closing(sqlite3.connect(...)) as connection, connection:` to retain the transaction context and guarantee close even on error.

No changes to workflow engine business rules, UI, SQL schema, or bundled database.

## Verification (Python 3.13, Linux test runtime)

- Unit and integration tests: **95 passed**.
- With `-W always::ResourceWarning`: **0 `ResourceWarning` notices**.
- Remaining output: **3 pandas `UserWarning` notices** associated with compatibility messages from mocked SQLite connections. These do not report unclosed connections, and have not been suppressed.
- `python tests/validate_schema.py`: passed, 35 tables and 17 allowed status transitions.
- `python tests/validate_synthetic_data.py`: passed, including SQLite integrity and foreign-key checks.
- Python compilation: passed.
- Original synthetic SQLite database SHA-256 unchanged from Phase 5.4: `f2620a8353f6868bff736a70d38c12871217b38125c50b590c19073782b62961`.

## Repeat on Windows

From the extracted *inner* `northstar-digital-care-hub` project directory in PowerShell:

```powershell
& "$env:USERPROFILE\carehub-venv\Scripts\python.exe" -W always::ResourceWarning -m unittest discover -s tests -p "test_*.py" -q
```

Confirm 95 tests pass and no `ResourceWarning: unclosed database` messages appear. A `UserWarning` from pandas is a separate category and is not a failure of this resource cleanup.

## Limitations

Testing here was performed in the Linux Python 3.13 environment. The Windows runtime and visual behavior should be checked locally. The sandbox remains fictional, with simulated caller-selected identities, not real authentication. Narrative contradiction detection is rule-based, not general language understanding.
