# Safety and limitations

This application is an educational prototype using **only fictional synthetic records**. Neither staff identities nor client identities correspond to real persons. Do not upload or type actual protected health information (PHI).

### Explicit limitations

- **No real authentication.** Selecting a fictional staff ID demonstrates authorization rules but does not establish identity.
- **Not a deployed healthcare product.** No HIPAA-compliant infrastructure or security assessment is claimed.
- **Not clinical decision support.** Urgency/priority/SLA rules are illustrative business rules, not professional medical advice, diagnostic tools or validated care pathways.
- **Not an emergency system.** No emergency response, dispatch, monitoring or real-time patient alert capability.
- **No live integration.** No EHR, HL7/FHIR, insurer, CRM or patient database connection.
- **Known rule limitations.** Contradiction detection is pattern-based; unusual wording may evade checks. Historic synthetic governance anomalies are included as demonstrations.
- **Single-user local architecture.** Multiuser authorization, concurrency, backups, encryption, logging retention, disaster recovery and monitoring require separate work.

### Data separation

The database file at `database/northstar_care_hub.sqlite` is a bundled synthetic snapshot. The sandbox uses copies in `.local_workspaces/` and does not intentionally write to the historical source. Local sandbox copies are ignored in Git.

### Appropriate reuse

Use as a portfolio demonstration, teaching environment, or base for nonclinical prototyping. Perform new security, privacy, clinical governance and deployment reviews before any attempt to incorporate real records.
