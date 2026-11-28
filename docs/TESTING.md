# Testing and acceptance

## Commands (run at repository root)

```powershell
python -m pip install -r requirements.txt -r requirements-dev.txt
python -W always::ResourceWarning -m pytest tests -q
python tests/validate_schema.py
python tests/validate_synthetic_data.py
```

The automated regression tests include referral transitions, triage, assignment, escalations, outreach validation, sandbox isolation, read-only database access, connection closure and database integrity.

## Evidence from Phase 5.5

On Windows (Python 3.12, pytest 9.2.0), the user ran:

```text
109 passed, 3 warnings, 20 subtests passed in 7.79s
```

The test run displayed **zero SQLite ResourceWarnings**. Three pandas `UserWarning` notices were reported by the acceptance test's wrapped/mock database connections. Do not present these as an entirely warning-free suite. A previous Linux Python 3.13 `unittest` run reported 95 passing tests; these runners count tests differently.

## Database validation

The bundled snapshot has 35 tables and 3,000 referrals. `PRAGMA integrity_check` returned `ok`, and `PRAGMA foreign_key_check` returned no violations in preparation for Phase 6.

## Human browser acceptance checklist

- [ ] All nine sidebar destinations load and labels/charts are readable on Windows.
- [ ] Sandbox can be created and reset without altering original historical charts.
- [x] No Answer + contradictory phrase triggers blocking validation in Phase 5.3 hands-on test.
- [ ] Confirm a valid note saves and its audit event is visible in current version.
- [ ] Capture current release screenshots without usernames, system paths or genuine personal information.

These unchecked items are not claimed as accepted.

## CI

`.github/workflows/tests.yml` defines Windows/Linux automated test jobs. Their status remains **unverified until the repository is pushed and the jobs actually complete**.
