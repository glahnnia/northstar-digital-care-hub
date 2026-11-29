# Testing and acceptance

Northstar is a **synthetic, local demonstration prototype**. The tests below evaluate specified business rules and data-integrity properties, not production clinical safety, identity authentication, privacy compliance, or security.

## Reproduce the automated checks

From the repository root, with a compatible Python environment:

```powershell
python -m pip install -r requirements.txt -r requirements-dev.txt
python -W always::ResourceWarning -m pytest tests -q
python tests/validate_schema.py
python tests/validate_synthetic_data.py
```

The suite covers referral lifecycle transitions, documented needs, triage recommendation and confirmation, assignment capacity and supervisor approval, outreach narrative contradictions and mixed-note review, escalation lifecycle/reviewer scope, cross-lifecycle dashboard filters, sandbox restoration, read-only data access, connection closure, and database integrity.

## Verified cross-platform continuous integration

[GitHub Actions run 46236294365](https://github.com/glahnnia/northstar-digital-care-hub/actions/runs/46236294365), Python 3.12:

| Verification | Windows | Linux |
|---|---|---|
| Automated tests | 136 passed | 136 passed |
| Additional subtests | 29 passed | 29 passed |
| pandas warnings | 3 | 3 |
| Schema and synthetic data validation scripts | Passed | Passed |

The warnings were reported, so the run should **not** be called warning-free. Automated checks do not substitute for real-world security, performance, operational or clinical validation.

The local bundled historical snapshot contains **3,000 fictional referrals** and **35 tables**. Database checks include SQLite integrity and foreign-key validation. Sandbox writes target a separate local copy rather than the bundled historical snapshot.

## Browser acceptance evidence

The following functional paths were exercised in the Windows Streamlit interface:

- [x] Referral created in the sandbox; its record and `REFERRAL_CREATED` audit event remained visible after a browser refresh.
- [x] A new fictional referral received a documented Food Assistance need, priority recommendation, explicit human confirmation, and valid status changes through **Ready for Assignment**.
- [x] That **same fictional referral** appeared under **Assignment review**. With a matching simulated supervisor and an explicitly fictional 3× capacity scenario, two eligible coordinators were ranked and one was approved for assignment.
- [x] An existing synthetic referral returned no eligible staff under baseline capacity and recorded a no-match recommendation rather than forcing an allocation.
- [x] Outreach validation accepted consistent notes, permitted justified mixed-contact notes, and blocked contradictory notes in the sandbox.
- [x] **Escalation Management** displayed a **Referral lifecycle** filter isolating **141** non-closed escalations whose linked referrals were Closed, along with a record-level review warning for escalation #107 (NS-00495).
- [x] Selected interface controls and readable labels were visually checked during the correction walkthroughs.

**Scope boundaries:** These acceptance checks do not establish full visual inspection of all nine sidebar destinations on the final release or exhaustive state/role combinations. The last escalation check was performed against the correction branch, which was then merged without further code changes to those reviewed files.

## CI configuration

The tracked workflow at [`.github/workflows/tests.yml`](../.github/workflows/tests.yml) runs the automated tests and data validators on Windows and Linux. View the [current Actions status](https://github.com/glahnnia/northstar-digital-care-hub/actions) before representing future commits as verified.

## Historical testing notes

Earlier phase-specific evidence and results are retained in [development-history](development-history/). Those counts describe earlier versions and should not be substituted for the verified run above.
