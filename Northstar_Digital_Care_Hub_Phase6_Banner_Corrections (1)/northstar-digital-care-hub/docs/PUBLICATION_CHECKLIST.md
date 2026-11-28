# GitHub publication checklist

## Before uploading

- [ ] Review source code and synthetic records; verify there are no secrets or genuine personal data.
- [ ] Confirm `.local_workspaces/`, `.venv/`, `__pycache__/` and `secrets.toml` are excluded.
- [ ] Capture real screenshots of the current app and add them under `docs/screenshots/`.
- [ ] Add screenshot links to the main README after verifying filenames.
- [ ] Select repository visibility (public/private) and choose a software license, if desired. No license is supplied by default.
- [ ] Decide whether the 10 MB fictional SQLite snapshot should remain versioned; included here so the app works immediately.

## Suggested GitHub repo settings

- **Repository name:** `northstar-digital-care-hub`
- **Description:** `Synthetic healthcare referral operations prototype built with Python, Streamlit, SQLite, and auditable workflow rules.`
- **Suggested topics:** `python`, `streamlit`, `sqlite`, `health-informatics`, `healthcare-analytics`, `workflow-automation`, `synthetic-data`, `portfolio-project`

## Publish

1. Create a new GitHub repository **without automatically adding a README**, because this package already has one.
2. From the extracted `northstar-digital-care-hub` root, initialize Git or upload the project contents to the new repository.
3. If using Git locally:

```bash
git init
git add .
git status
git commit -m "Publish Northstar Digital Care Hub prototype"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/northstar-digital-care-hub.git
git push -u origin main
```

Replace `YOUR-USERNAME` with your own GitHub username; do not paste the example verbatim. Authentication and repository creation are user-controlled.
4. Review the GitHub Actions results and correct any environment-dependent failures before adding a passing-build claim.
5. Check the README rendering, Mermaid diagram and screenshot links.
6. Add this project to the GitHub profile and professional portfolio only after checking the published view.

## Do not publish as

A production clinical platform, HIPAA-compliant system, or validated real-world triage engine.
