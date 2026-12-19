---
paths:
  - "tests/**"
---

# tests/: tests mirror the source tree

Gate **spec**: approved spec, docs changed. (Tests written for a scope's change need no extra spec: they
ride along with it.)

## Layout (checked by `tests/repo/test_tests_layout.py`)

- `tests/dotsmith/<package>/` mirrors `dotsmith/<package>/`; a test there imports from that package.
- `tests/windows/` (Pester), `tests/web/` (node), `tests/config/` (data checks), `tests/repo/`
  (governance), `tests/e2e/` (Docker), `tests/fixtures/` (shared data), `tests/conftest.py`.
- Nothing else sits in `tests/`, and no `test_*.py` loose at the top.

## Rules

- Write the test, run it, see it fail, then the code. Never weaken or delete a test to get green.
- Repo paths in tests come from `dotsmith.host.layout` (a throwaway repo uses the same helpers).
- Shared helpers (`FIXTURES`, `FACTS`, `write`, the `repo` fixture for CLI runs) live in `tests/conftest.py`;
  never import one test module from another.
- Personal data: `example.com`, `Ada Lovelace`. Say which tests did not run (no pwsh, no Docker).
