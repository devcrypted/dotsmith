---
paths:
  - "docs/**"
  - "README.md"
  - "CHANGELOG.md"
---

# docs/: documentation and specs

Gate **free**, but docs come **first**: when behaviour changes, the doc changes before the code.

## Check first

- `docs/README.md` is the index: a new doc is linked there. One fact lives in one doc; others link to it.
- `README.md` (root) is the quick start only: keep it minimal.

## Rules

- `AGENTS.md` ≤ 120 lines, `docs/architecture.md` ≤ 200 (they load into every session).
- A relative link must resolve and a backticked repo path must exist (`tests/repo/test_docs.py`).
- Specs: `docs/specs/NNNN-<slug>.md` from `docs/specs/README.md`, `Status:` draft, approved, done or
  superseded. An old spec is history: leave it as written.
- No personal data, no hostnames, no secrets.

## Done when

`python3 -m pytest -q tests/repo`, commit `docs: …`.
