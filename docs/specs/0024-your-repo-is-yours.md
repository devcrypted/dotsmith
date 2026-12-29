# 0024: Your repo holds only what is yours

Status: done

## Why

"Make my own private copy" pushes the whole project to the user's GitHub: engine, shared defaults,
website, tests and workflows. GitHub then runs a release that must fail, and the user's few own files are
lost among hundreds that are not theirs. The copied commit check also needs `tools/`, which no machine has,
so `dots save` fails.

## Decisions

- The user's repo holds only what they customize, override or add. Nothing for running or managing the
  project, and not the shared files either. (owner)
- dotsmith itself lives in its own folder, like any installed program: `~/.local/share/dotsmith`. (plan)
- `~/.dotfiles` stays the user's folder, now with their files at its root. (plan)
- Copies made before this keep working; one command changes them over. Nothing is deleted. (plan)

## Behaviour

- **`~/.dotfiles`** is the user's git repo: `config.yaml`, `modules/`, `presets/`, `skills/`, a short
  `README.md` and a `.gitignore`. It has no workflows and no checks file.
- **`~/.local/share/dotsmith`** (`$DOTSMITH_ENGINE`) is a sparse clone of the project. Its `user` is a link
  to the user's folder, so the code reads both as before. The user never edits it.
- **First run** asks: 1) a repo I already have, 2) make a private one on GitHub, 3) only on this machine for
  now. With `--yes` and no repo named it is 3. `dots init --private` puts it on GitHub later.
- **`dots update`** brings in the newest dotsmith; the user's repo is not touched.
- **`dots edit`** copies a shared file into the user's repo; that copy wins. **`check`** and **`save`** work
  on the user's repo. The secret and personal-data checks run from dotsmith's folder and are kept inside
  `.git/`, so they don't show. **`save --push`** pushes even when there is nothing new to commit.
- **`dotsmith split`** changes an older copy over, after a yes: the old folder is kept as
  `~/.dotfiles.old-<date>`; `user/` becomes the root of the new one, with its history and with work that
  isn't committed; then it is pushed as a normal commit (never forced). It stops, changing nothing, when
  files outside `user/` were changed, and names them. `dots update` in an older copy mentions it.
- A clone with the whole project never becomes a new GitHub repo again: `init --private` points to `split`.
- The release workflow runs only in the project's own repo.

## Acceptance

- [x] A new repo on GitHub holds only the files listed above.
- [x] Plan, apply, edit, adopt, add, check, save, save-profile, update and doctor work with it.
- [x] A secret in the user's repo is refused by `save` and by a plain `git commit`.
- [x] `split` keeps every file of `user/`, committed or not, and its history; a second machine that still has
      the older copy ends up at the same commit.
- [x] An older copy, and a contributor's full clone, work as before without `split`.

## Out of scope

Windows, which uses the project's shared files directly. Removing old commits from a repo's history.

## Docs to update

- `docs/get-started.md`
- `docs/customize.md`
- `docs/usage.md`
- `docs/troubleshooting.md`
- `docs/managing.md`
- `docs/architecture.md`
- `docs/features.md`
- `docs/contributing.md`
- `config/skills/dotsmith/SKILL.md`
