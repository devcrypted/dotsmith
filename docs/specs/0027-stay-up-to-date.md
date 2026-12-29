# 0027: Tell people about a newer version

Status: done

## Why

An installed dotsmith never says that a newer version exists, so people stay on old ones, with bugs that are
long fixed. There is also no way to ask which version is running.

## Decisions

- Tell people, and offer the update when they apply; updating by itself is opt-in. (owner)
- `dotsmith --version` prints the current version. (owner)
- Ask the website which release is live, at most once a day. (plan)

## Behaviour

- `dotsmith --version` (or `-V`) prints `dotsmith X.Y.Z`: the version of the code that runs.
- `plan`, `status`, `apply` and `upgrade` look at `<site>/version`, at most once every 24 hours, and end with one
  line when it is newer. The request carries nothing about the machine or the user. No network, a slow answer
  or a strange one: silence, and the command goes on.
- `updates` in the config: `ask` (default), `auto` or `never`.
  - `ask`: `apply` and `upgrade` on a terminal ask "Update first? [Y/n]". On yes they update and start again on the
    new version. With `--yes` or without a terminal nothing is updated; the line at the end stays.
  - `auto`: `apply` and `upgrade` update first, without asking.
  - `never`: no request, no line.
- An update that fails is reported and the command goes on with the version it has.
- Nothing is checked with `--json`, on the first run, in a full clone (a contributor's), or for a version pinned
  with `--ref`.
- A shared preset can't change `updates`.
- After `dotsmith update` the plan is shown by the new code, in a new process: the old code may refuse a key the
  new config has. Until 0.3.3 is gone, a new key therefore stays out of the shipped `config.yaml`.

## Acceptance

- [x] An older install says so once per run and asks the website at most once a day.
- [x] Yes updates and then applies with the new version; no applies with the old one.
- [x] Offline, nothing is slower than a few seconds once a day, and nothing fails.
- [x] `--version` works before and after setup.

## Out of scope

Windows, which downloads the released files on every run. Versions up to 0.3.3: they can't show it.

## Docs to update

- `docs/usage.md`, `docs/customize.md`, `docs/architecture.md`, `README.md`, `CHANGELOG.md`
