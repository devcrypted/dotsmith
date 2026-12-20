---
paths:
  - "config/**"
---

# config/: everything a machine gets that is not code

Gate **free** (a data edit needs no spec). Still: docs after, tests stay green.

## Check first

- Adding software: the `add-app` skill (package source order, checks). Then `docs/managing.md`.
- Every key of `config.yaml` is commented where it is defined: keep it that way.

## Put where

| What | Where |
| --- | --- |
| Packages, tools, personas, apps, aliases, settings | `config/config.yaml` |
| Overrides for Claude Code cloud VMs | `config/cloud.yaml` |
| A shareable base profile | `config/presets/<name>.yaml` (no personal data; a test enforces it) |
| Files symlinked into `$HOME` | `config/modules/<name>/` |
| Files copied only if absent | `config/seed/<name>/` |
| Agent Skills shipped to users | `config/skills/` (not `.claude/skills`, which is for this repo) |
| System files under `/etc` | `config/etc/` |
| Windows lists | `config/windows/` |

## Rules

- Data only: no `.py`, `.js`, `.mjs` here. Logic goes in `dotsmith/`.
- After a preset or persona change: `dotsmith catalog > web/public/catalog.json` and
  `dotsmith catalog windows-presets > config/windows/presets.json` (tests fail when stale).
- No personal data, no secrets, ever (public repo).

## Done when

`python3 -m pytest -q tests/config tests/dotsmith`, commit `config: …`.
