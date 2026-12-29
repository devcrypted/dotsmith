---
paths:
  - "web/**"
---

# web/: the website and the install-URL Worker

Gate **tdd**: approved spec, docs changed, a failing test in `tests/web/`, then code.

## Check first

- `web/README.md`, and `docs/get-started.md` for the commands the page shows.
- `web/public/catalog.json` is generated: `dotsmith catalog > web/public/catalog.json` (a test fails when stale).

## Rules

- `web/worker.js` serves `/install.sh` and `/windows/install.ps1` from the repo's raw URLs: those two
  paths stay put; moving them is a spec.
- The page makes no outside requests and has no inline script or style (a test checks the CSP).
- The page logic and compatibility rules mirror `dotsmith/core/rules.py`; both run
  `tests/fixtures/rules_cases.json`.
- Run `node --test tests/web/*.test.mjs`.

## Done when

Node tests pass, spec `done`, commit `web: …`.
