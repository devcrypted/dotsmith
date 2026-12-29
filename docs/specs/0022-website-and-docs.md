# 0022: One release for the package, the website and the docs

Status: approved

## Why

`dot.kamal.sh` still serves a build from the older `dotfiles` repo, because deploying is a manual step.
The page in this repo has two links the spec 0020 layout broke. The README is still titled "dotfiles",
and `docs/usage.md` holds every topic on one page.

## Decisions

- One version, one pipeline: a change to the repo raises the version, and that releases the package, the
  website, the docs and the GitHub release together. (owner)
- The switch waits for spec 0021's handling of older clones, or those machines would break. (found in testing)
- The README is short and minimal: only what a user has to do. (owner)
- Everything on GitHub describes the current version. (owner)
- Short guides, one topic each; each fact still lives in one place. (plan)

## Behaviour

- **One version:** `version` in `pyproject.toml`. `CHANGELOG.md` has an entry for it; the website shows it.
- **CI check:** a change to anything users get (`dotsmith/`, `config/`, `windows/`, `web/`, `install.sh`,
  `README.md`, the guides) must raise the version and add its changelog entry, or CI fails.
- **`deploy.yaml`**, on a push to `main` whose version has no tag yet: test, build, publish to PyPI, tag,
  deploy the website, check it live, then make the GitHub release from the changelog entry. Rerunning a
  failed release carries on from the step that failed. A version already released does nothing.
- **Same version everywhere:** the Worker serves the page and both install scripts of its own release tag,
  not whatever is on `main`. The Cloudflare token is a GitHub secret; the account is named explicitly.
- **Page:** preset links point at `config/presets/`; the commands and steps match spec 0021; the name
  is `dotsmith` throughout.
- **README:** one screen, about 40 lines: what it is, one command per system, what happens next, how to
  customize, links to the guides. It is also the PyPI page, so its links are absolute.
- **GitHub page:** description, website link, topics and a release with notes for each version, all
  matching what ships. The older `dotfiles` repo's README points here.
- **Guides** in `docs/`: `get-started.md`, `customize.md`, `usage.md` (commands only), `windows.md`,
  `troubleshooting.md`.

## Acceptance

- [ ] Every repo link on the page names a path that exists in this repo.
- [ ] One merge with a new version releases PyPI, the tag, the website and the GitHub release, in that order.
- [ ] A change users get without a new version and changelog entry fails CI.
- [ ] A rerun after a failed step finishes the release; an already released version does nothing.
- [ ] The website fails its live check unless it serves the released version.
- [ ] Live: browser, curl and PowerShell each get this repo's version.
- [ ] The README is at most 45 lines and every command in it is run by a test or by hand before release.
- [ ] The GitHub description, website link, topics and latest release match the published version.
- [ ] No user-facing text calls the project "dotfiles".
- [ ] Every internal docs link resolves, and the index lists every guide.

## Out of scope

A visual redesign of the page, a new domain, a hosted docs site.

## Docs to update

- `web/README.md`
- `README.md`
- `docs/README.md`
- `docs/usage.md`
- `docs/managing.md`
- `docs/architecture.md`
