# Contributing and testing

The order of work, the scopes and who owns them are in [architecture.md](architecture.md); the rules
for agents and people are in [AGENTS.md](../AGENTS.md). In short: spec, docs, failing test, code,
verify, and one scope per commit.

## Commit hooks

Install them once with `pre-commit install --install-hooks && pre-commit install --hook-type commit-msg`.
The `commit-msg` hook (`tools/check_commit_msg.py`) wants `scope: summary` where `scope` is a commit
prefix from [`.github/scopes.toml`](../.github/scopes.toml), and every staged file in that one scope
(its tests may come along). A mechanical move across scopes says so in a trailer:
`Scopes: all - <reason>`. CI runs `tools/docs_first.py` on every push: a change in a `spec` or `tdd`
scope needs the docs its spec lists, and a `tdd` scope needs a changed test; waive with
`Docs-Impact: none - <reason>` or `Tests-Impact: none - <reason>`.

## Tests

`python3 -m pytest -q` and `pre-commit run --all-files` run everything automatically (see
[AGENTS.md](../AGENTS.md#checks-all-must-pass-before-a-commit)). They cover:

- **Hardware detection** against recorded systems (`tests/dotsmith/**/test_hardware.py`): NVIDIA
  current, Pascal and Kepler, AMD, Intel, a hybrid laptop, a VM with and without a passed-through
  GPU, WSL, a container and ARM64.
- **Compatibility rules**: every case in `tests/fixtures/rules_cases.json` runs in pytest and in the
  website's `node --test`, so the installer and the page always agree.
- **Every hardware type × every distro** (`tests/dotsmith/**/test_hardware_matrix.py`): with a profile that
  asks for everything, nothing the rules forbid is kept, and every drop is explained.
- **What a user has**, in the same containers: dotsmith in its own folder and a repo with only their files.
  To try your own changes that way, commit them and set `DOTSMITH_SOURCE=file://<your clone>`,
  `DOTSMITH_ENGINE` and `DOTFILES_DIR` to spare folders, then run `dotsmith`.
- **Full installs** in containers for Ubuntu 24.04/26.04, Debian 12/13 and Fedora 42/43/45 (CI e2e).
- **Omarchy** has no container. Its rules are tested with fake commands and facts from a real install
  (`tests/fixtures/omarchy/`). A weekly job checks the newest Omarchy source for every command and file dotsmith relies on
  (`omarchy.relies_on`, `python3 -m tools.omarchy_check`). Before a release that touches Omarchy, run `dotsmith` twice in a
  virtual machine, then `omarchy update` and `omarchy reinstall configs`.

## On real hardware

Containers can't load drivers or reboot. Before a release that touches drivers, hardware
detection or rules, run this on any real machine you have, and note the machine in the PR:

1. `./install.sh hardware`: the CPU, GPU (and its generation), laptop/desktop, Secure Boot and RAM
   are right, and the link opens the website with them filled in.
2. `./install.sh plan`: nothing is planned that the machine can't run; skipped items say why.
3. `./install.sh`, reboot, then:
   - NVIDIA: `nvidia-smi` works and `cat /proc/driver/nvidia/version` shows the expected flavor
     (open for GTX 16/RTX and newer, proprietary 580 for older).
   - With Secure Boot on: the next boot showed the MOK enrollment screen, and `mokutil --list-enrolled`
     includes the key.
   - Hybrid laptop: the desktop runs on the built-in GPU, and `switcherooctl launch glxinfo -B`
     shows the NVIDIA GPU.
   - `docker run --rm hello-world` works (and `--gpus all nvidia/cuda:… nvidia-smi` with NVIDIA).
4. `./install.sh plan` again: `0 to change`.
