# 0038: Keep the default apps you choose

Status: done

## Why

`dots save` keeps the theme and font chosen in Omarchy's menus, but not the default browser, terminal, editor and AI agent.
On a new install the user gets dotsmith's defaults again. An app can also make itself the default, which nobody notices.

## Decisions (the owner's)

- What the user chose wins over dotsmith's default, also on a new install.
- A changed default is never kept without asking, because an app may have changed it. `-y` does not count as an answer here.

## Behaviour

- `save` shows each default app that differs from the one dotsmith set, old and new, and asks. A yes writes it to
  `omarchy.defaults` in `omarchy/config.yaml` in the user's repo, which already wins over dotsmith's own.
- With `-y`, `--json` or no terminal, it is left out and named in the result (`not_captured`).
- `apply` is unchanged: it sets each value once, now the user's. A later choice in the menu stays.
- `doctor` and the weekly reminder count these changes too. After a no, the reminder waits until the default changes again.
- A browser that Omarchy only knows by its desktop file is not offered: its command could not set it again.
- `omarchy.programs` names the program of a default that is called differently (`chrome`: `google-chrome-stable`), so
  that an installed one is recognised.
- Off: `omarchy: {defaults: {browser: null}}` leaves one alone; `skip_tasks: [defaults]` all. Other systems have none of this.

## Acceptance

- [x] A default changed after dotsmith set it is found; one that dotsmith has not set yet is not.
- [x] A yes is written to the user's repo and is what a new install sets.
- [x] `-y` and `--json` never keep it, and say so.
- [x] When the secret check refuses the save, the file and the state are as before.
- [x] Chrome, Edge and Zen are recognised as installed.

## Out of scope

Stopping an app from making itself the default, installing the chosen app, and the `local` AI agent.

## Docs to update

- `docs/features.md`
- `docs/usage.md`
- `docs/customize.md`
- `docs/architecture.md`
- `CHANGELOG.md`
