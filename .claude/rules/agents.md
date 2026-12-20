---
paths:
  - ".claude/**"
  - "AGENTS.md"
  - "CLAUDE.md"
---

# agents: rules, hooks and skills for AI agents

Gate **spec**: approved spec and docs changed first. You are editing the rules that govern you:
slow down, and tell the owner what changes about what an agent may do.

## Files

- `AGENTS.md` (≤120 lines, loaded always; `CLAUDE.md` only imports it), `.claude/rules/<scope>.md`
  (one per scope, ≤60 lines, `paths:` frontmatter must cover the scope's paths), `.claude/hooks/`,
  `.claude/settings.json`, `.claude/skills/`.
- `.claude/active-spec` and `settings.local.json` are local and never committed.

## Rules

- Hooks use `$CLAUDE_PROJECT_DIR`, never the working directory, and fail open on a payload they
  cannot read; a denial exits 2 with the reason on stderr.
- A new scope: `.github/scopes.toml`, `docs/architecture.md`, its rules file here, `CODEOWNERS`.
- Never add a way for an agent to switch the guard off. `DOTSMITH_GUARD=off` is for a person.

## Done when

`python3 -m pytest -q tests/repo`, commit `agents: …`.
