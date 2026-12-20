#!/usr/bin/env bash
# Bootstrap: make sure git, Python >= 3.11 and PyYAML exist, then hand over to dotsmith.
#
#   ./install.sh [apply|plan|status|upgrade] [options]   # from a clone
#   curl -fsSL https://dot.kamal.sh | bash          # fresh machine: clones first
#   curl -fsSL https://dot.kamal.sh | bash -s -- plan --role server   # with arguments
#
# All real work lives in dotsmith/ (Python); see README.md and docs/usage.md.
set -euo pipefail

REPO_URL="${DOTFILES_REPO:-https://github.com/devcrypted/dotsmith.git}"
CLONE_DIR="${DOTFILES_DIR:-$HOME/.dotfiles}"
OLD_CLONE_DIR="$HOME/dotfiles" # before spec 0011

die() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

# Which folders a machine checks out is decided in one place, dotsmith/host/sparse.py (RUNTIME):
# this script only gets the code far enough to ask it (specs 0018, 0020).
sparse_checkout() {
  local repo="$1"
  git -C "$repo" sparse-checkout set dotsmith
  PYTHONPATH="$repo${PYTHONPATH:+:$PYTHONPATH}" "$PY3" -m dotsmith.host.sparse "$repo"
}

# Clone only what a machine needs (spec 0018): full history, files on demand, and the runtime
# folders checked out. Remember the repo for this machine (spec 0019).
clone_sparse() {
  git clone --filter=blob:none --sparse "$REPO_URL" "$CLONE_DIR"
  sparse_checkout "$CLONE_DIR"
  local home_dir="${DOTSMITH_HOME:-${XDG_CONFIG_HOME:-$HOME/.config}/dotsmith}"
  if [[ ! -e "$home_dir/source.yaml" ]]; then
    mkdir -p "$home_dir"
    printf '# Which dotfiles repo this machine uses (spec 0019). Never in git; no secrets here.\nurl: "%s"\n' "$REPO_URL" >"$home_dir/source.yaml"
    [[ "$CLONE_DIR" == "$HOME/.dotfiles" ]] || printf 'path: "%s"\n' "$CLONE_DIR" >>"$home_dir/source.yaml"
  fi
}

as_root() { if [[ $EUID -eq 0 ]]; then "$@"; else sudo "$@"; fi; }

# Debian family (apt) or Fedora family (dnf); anything else is not supported.
package_manager() {
  if [[ -r /etc/debian_version ]]; then
    echo apt
  elif command -v dnf >/dev/null && grep -qiE '^ID(_LIKE)?=.*fedora' /etc/os-release 2>/dev/null; then
    echo dnf
  else
    die "only Debian/Ubuntu and Fedora based systems are supported"
  fi
}

# Everything runs from main(), so `curl | bash` parses the whole script before running it.
main() {
  pm="$(package_manager)"
  [[ $EUID -ne 0 || -z "${SUDO_USER:-}" ]] || die "run as your normal user, not with sudo"

  # The distro's Python, which is where apt installs python3-yaml. A `python3` earlier on
  # PATH (mise, pyenv, conda) usually lacks PyYAML, so only fall back to it if needed.
  PY3=/usr/bin/python3
  [[ -x "$PY3" ]] || PY3="$(command -v python3 || echo /usr/bin/python3)"

  missing=()
  command -v git >/dev/null || missing+=(git)
  if ! "$PY3" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    missing+=(python3)
  fi
  yaml_package=python3-yaml
  [[ $pm == apt ]] || yaml_package=python3-pyyaml
  "$PY3" -c 'import yaml' 2>/dev/null || missing+=("$yaml_package")
  if ((${#missing[@]})); then
    echo "Installing bootstrap packages: ${missing[*]}"
    if [[ $pm == apt ]]; then
      as_root apt-get update -qq
      as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${missing[@]}" >/dev/null
    else
      as_root dnf install -y -q "${missing[@]}" >/dev/null
    fi
    PY3=/usr/bin/python3
    "$PY3" -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
      die "Python 3.11+ is required (Debian 12 / Ubuntu 24.04 / Fedora 40 or newer)"
    "$PY3" -c 'import yaml' 2>/dev/null || die "$yaml_package is installed but $PY3 can't import it"
  fi

  # Run from the clone this script lives in. Piped from curl there is no script file:
  # use (or make) the clone in $CLONE_DIR.
  here=""
  if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
    here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  if [[ -n "$here" && -f "$here/dotsmith/__main__.py" ]]; then
    repo="$here"
  else
    if [[ ! -e "$CLONE_DIR" && -d "$OLD_CLONE_DIR/.git" && -z "${DOTFILES_DIR:-}" ]]; then
      echo "Moving $OLD_CLONE_DIR to $CLONE_DIR (links are repaired by this run)"
      mv "$OLD_CLONE_DIR" "$CLONE_DIR"
    fi
    [[ -d "$CLONE_DIR/.git" ]] || clone_sparse
    repo="$CLONE_DIR"
  fi

  # A sparse clone made before the layout of spec 0020 lacks dotsmith/ after a `git pull`:
  # check out what the runtime needs, which also picks up any folder added since.
  if [[ -d "$repo/.git" && "$(git -C "$repo" config --get core.sparseCheckout || true)" == true ]]; then
    sparse_checkout "$repo"
  fi

  # `upgrade` starts with the dotfiles themselves. A clone with local commits or changes
  # that can't fast-forward is left as it is: the rest of the upgrade still runs.
  if [[ "${1:-}" == upgrade && -d "$repo/.git" ]]; then
    git -C "$repo" pull --ff-only --quiet 2>/dev/null ||
      echo "note: could not fast-forward $repo (local changes or no upstream); using it as is" >&2
  fi

  # A setup link (spec 0014): the Worker adds `DOT_LINK='…'` as the script's second line. It
  # goes first, so flags typed after `bash -s --` still win.
  if [[ -n "${DOT_LINK:-}" ]]; then set -- --link "$DOT_LINK" "$@"; fi
  PYTHONPATH="$repo${PYTHONPATH:+:$PYTHONPATH}" exec "$PY3" -m dotsmith "$@"
}

main "$@"
