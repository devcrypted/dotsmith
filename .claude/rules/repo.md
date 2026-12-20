---
paths:
  - ".github/**"
  - ".vscode/**"
  - ".dockerignore"
  - ".editorconfig"
  - ".gitignore"
  - ".gitleaks.toml"
  - ".gitleaksignore"
  - ".markdownlint.yaml"
  - ".pre-commit-config.yaml"
  - ".shellcheckrc"
  - "LICENSE"
  - "pyproject.toml"
  - "uv.lock"
---

# repo: CI, packaging and repo-wide tool settings

Gate **spec**: approved spec and docs changed first. A mistake here breaks every contributor or the release.

## Files

`.github/` (CI, `scopes.toml`, generated `CODEOWNERS`), `.pre-commit-config.yaml`, `pyproject.toml`
(packaging, ruff, pytest), `.gitleaks.toml` (secrets and PII scans), `uv.lock`, editor and lint settings.

## Rules

- Never bypass the commit checks. A real false positive is allowlisted in `.gitleaks.toml`, with a reason.
- Actions are pinned to commit SHAs (a test checks it). No secret is referenced in workflows.
- The release builds a wheel that holds only `dotsmith/`; a tag `vX.Y.Z` must equal `pyproject.toml`'s version.
- A new root file or folder starts in `.github/scopes.toml` and `docs/architecture.md`.
- `uv.lock` is generated: never edit it by hand.

## Done when

`pre-commit run --all-files`, `python3 -m pytest -q tests/repo`, commit `repo: …`.
