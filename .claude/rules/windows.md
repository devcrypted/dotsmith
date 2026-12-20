---
paths:
  - "windows/**"
---

# windows/: the Windows installer (PowerShell)

Gate **tdd**: approved spec, docs changed, a failing Pester test in `tests/windows/`, then code.

## Check first

- `docs/usage.md` (Windows section) and `config/windows/` (the data it reads).
- The script must keep working piped through `iex`: it finds files by `Get-RepoFile 'config/windows/…'`
  (a checkout beside it, or the raw GitHub URL). One lookup function, no second one.

## Rules

- Code only. Package lists, personas, presets and `harden.json` are data in `config/windows/`.
- Windows PowerShell 5.1 must run it: `Join-Path` takes two arguments there, use `[IO.Path]::Combine`.
- Persona names match `config/config.yaml`, plus the Windows-only `devops` (a test enforces it).
- No personal data. State lives in `%ProgramData%\dotsmith\`, never in the repo.
- Pester needs `pwsh`; when it is not installed, say the tests did not run.

## Done when

`pre-commit run --all-files` (PSScriptAnalyzer, Pester), spec `done`, commit `windows: …`.
