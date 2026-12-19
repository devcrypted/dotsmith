---
paths:
  - "tools/**"
---

# tools/: maintainer and CI tooling

Gate **tdd**: approved spec, docs changed, a failing test in `tests/repo/`, then code.

## Rules

- Standard library only (hooks and CI run it before anything is installed).
- `scopes.py` reads `.github/scopes.toml`; `workflow.py` is the order of work as code; `docs_first.py`
  and `check_commit_msg.py` are what CI and the `commit-msg` hook run. Hooks in `.claude/hooks/` import
  from here, so a change here changes what agents are allowed to do: read `docs/architecture.md` first.
- `.github/CODEOWNERS` is generated: `python tools/scopes.py codeowners > .github/CODEOWNERS`.
- Data a script needs is data: it goes in `config/`, not in a Python literal.

## Done when

`tests/repo/` passes, spec `done`, commit `tools: …`.
