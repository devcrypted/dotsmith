# 0033: Push with any login that works

Status: done

## Why

`dots save --push` failed in Sway on a machine where it works in GNOME. The repo has an `https://` address, so git asked
the GitHub CLI for its token. The CLI keeps that in the desktop's password store, which GNOME starts at login and Sway
did not. The SSH key on the same machine worked, but dotsmith never tried it.

## Decisions (the owner's)

- Order for a repo on GitHub: the GitHub CLI's login, then the SSH key, then git's own HTTPS login.

## Behaviour

- Only a login problem moves on to the next way. Anything else, such as a rejected push or a secret found by the check,
  stops at once with its message.
- An `origin` that is an SSH address is tried first as it is, then the GitHub CLI. Other hosts: only as it is.
- `origin` itself is never changed. The message says which login was used.
- When none works, the message lists what each said, and names `gh auth login` and `dotsmith ssh`.
- `dotsmith split` pushes the same way.
- Sway starts the password store (`oo7-daemon`, Fedora) at login, as GNOME does, so that the GitHub CLI and other apps find
  their logins. Where there is none, nothing happens.

## Acceptance

- [x] With no usable CLI login and a working key, the push goes through SSH and `origin` stays as it was.
- [x] A rejected push is not tried again another way.
- [x] When nothing works, all reasons are shown.
- [x] The Sway config starts the store.

## Docs to update

- `docs/usage.md`, `docs/troubleshooting.md`
- `CHANGELOG.md`
