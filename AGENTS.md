# Repository Guidelines

## Project Scope

This repository builds the **OpenClaw Assistant－流浪翰自製加強版** Home Assistant add-on.
The add-on packages OpenClaw + nginx + ttyd and manages startup/configuration glue.

## Architecture at a Glance

- Add-on root metadata/docs:
  - `README.md`
  - `DOCS.md`
  - `SECURITY.md`
  - `repository.yaml`
- Runtime implementation (all add-on behavior lives here):
  - `openclaw_assistant/run.sh` (PID 1 orchestrator)
  - `openclaw_assistant/oc_config_helper.py` (safe JSON config edits)
  - `openclaw_assistant/oc_upgrade.py` (pre-upgrade state backup and version guard)
  - `openclaw_assistant/oc_disk.py` (persistent volume space warning)
  - `openclaw_assistant/oc_gateway_watch.sh` (Gateway process and health supervision)
  - `openclaw_assistant/render_nginx.py` (template rendering)
  - `openclaw_assistant/nginx.conf.tpl`
  - `openclaw_assistant/landing.html.tpl`
  - `openclaw_assistant/config.yaml` (HA options + schema)
  - `openclaw_assistant/translations/*.yaml` (all locale UI strings)
  - `openclaw_assistant/Dockerfile`
  - `openclaw_assistant/CHANGELOG.md`

## Core Rules

- Fix root causes, not symptoms.
- Keep edits surgical; do not refactor unrelated code.
- Never introduce insecure defaults.
- Never log secrets or auth tokens.
- Keep behavior backward-compatible unless the change explicitly requires a migration.

## Add-on Config Coupling Rules (Critical)

When adding/changing any add-on option, update **all** of the following in one change:

1. `openclaw_assistant/config.yaml`
   - `options:` default
   - `schema:` validation entry
   - comments/help text
2. `openclaw_assistant/translations/en.yaml`
3. `openclaw_assistant/translations/bg.yaml`
4. `openclaw_assistant/translations/de.yaml`
5. `openclaw_assistant/translations/es.yaml`
6. `openclaw_assistant/translations/pl.yaml`
7. `openclaw_assistant/translations/pt-BR.yaml`
8. `openclaw_assistant/translations/zh-Hant.yaml`
9. `DOCS.md` configuration reference and `openclaw_assistant/DOCS.md` when the option affects setup
10. `openclaw_assistant/CHANGELOG.md`

If any of these are skipped, the UX becomes inconsistent in HA.

## Runtime Safety Rules

- `run.sh` runs with `set -euo pipefail`; avoid constructs that fail unexpectedly under `set -e`.
- Validate all user-provided values from `/data/options.json` before injecting into shell/nginx/openclaw config.
- Keep `run.sh` idempotent on restart (multiple starts must not corrupt state).
- Treat `/config/` as persistent state; never wipe user data unless explicitly requested.

## Gateway/Auth/Security Rules

- OpenClaw v2026.2.22+ redacts sensitive values in `openclaw config get`.
  - For token retrieval guidance, prefer: `jq -r '.gateway.auth.token' /config/.openclaw/openclaw.json`.
- `trusted-proxy` mode may reject direct local CLI WS calls (`trusted_proxy_user_missing`); document this clearly instead of hiding it.
- For `lan_https` certificate logic, keep SAN generation deterministic and regeneration-triggered on SAN/IP changes.

## Template Coupling Rules

- If adding placeholders in `landing.html.tpl` or `nginx.conf.tpl`, update `render_nginx.py` in the same change.
- If landing-page guidance changes (commands/errors), sync corresponding troubleshooting text in `DOCS.md`.

## Versioning and Changelog

- User-visible changes should update:
  - `openclaw_assistant/CHANGELOG.md`
  - `openclaw_assistant/config.yaml` version
- Keep changelog entries user-facing and action-oriented.

## Coding Style

- Shell: POSIX-friendly Bash, explicit quoting, descriptive variable names.
- Python: small focused helpers, explicit error handling, no hidden side effects.
- YAML/Markdown: preserve existing style and structure.
- Avoid adding dependencies unless necessary.

## Validation Checklist (Run After Relevant Changes)

From repo root:

```sh
bash -n openclaw_assistant/run.sh
python3 -m py_compile openclaw_assistant/oc_config_helper.py
python3 -m py_compile openclaw_assistant/render_nginx.py
```

Run the repository regression tests before committing.

```sh
python3 -B -m unittest discover -s tests
bash -n tests/gateway_integration.sh
```

Write failing tests for new behavior or regressions first. Runtime integration tests run on both architectures without production data or credentials.

For option changes:
- verify `config.yaml` option + schema + all translations exist
- verify `DOCS.md` matches current behavior

For startup/auth/proxy/cert changes:
- verify log messages remain clear and actionable
- verify `landing.html.tpl` instructions match actual commands

## Commit Scope

- Group related changes only.
- Do not include unrelated formatting churn.
- Do not edit generated/cache folders (`__pycache__`, temporary outputs).


## Candidate builds, updates and releases

- Develop on `wanderhan/core-upgrade`. The Home Assistant store uses `candidate` for validated builds and `stable-0.5.99` for the prior baseline.
- `fork-candidate.yml` builds on native amd64 and arm64 runners and checks Gateway startup, SQLite, the scheduler, migration and rollback with offline fixtures.
- `openclaw-updates.yml` lives on the default branch and checks GitHub Releases hourly. Scheduled runs only check for releases. After the matching upstream core audit passes, use workflow_dispatch on main to propose the verified npm version against the development branch. Set the repository secret `OPENCLAW_UPDATE_TOKEN` to a repository-scoped credential with Contents and Pull requests write access that can trigger normal PR CI.
- Set repository secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to enable notifications for newly opened update PRs and candidate releases.
- Dispatch `publish-candidate.yml` from `main` with the exact development SHA and its successful validation run ID. The publication command verifies both architecture jobs and their required steps before publishing a prerelease or advancing the install branch.
- Update the [migration guide](openclaw_assistant/MIGRATION.md) for persistent state changes. A core rollback needs its matching pre-upgrade state, including SQLite and scheduled-job data.
