#!/usr/bin/env bash
# Set up this machine with dotsmith. Safe to run again.
#
#   curl -fsSL https://dot.kamal.sh | bash                    # a new machine
#   curl -fsSL https://dot.kamal.sh | bash -s -- plan         # with arguments: only preview
#   ./install.sh [apply|plan|status|upgrade] [options]        # from a clone
#
# From the web it installs what is missing (git, uv), then `dotsmith`, and starts it: dotsmith asks
# where your own settings are, shows the plan and asks before it changes anything (spec 0021). From a clone it
# runs that clone's code with the system's Python. All real work lives in dotsmith/ (Python).
set -euo pipefail

CLONE_DIR="${DOTFILES_DIR:-$HOME/.dotfiles}"
ENGINE_DIR="${DOTSMITH_ENGINE:-${XDG_DATA_HOME:-$HOME/.local/share}/dotsmith}"
PACKAGE="${DOTSMITH_PACKAGE:-dotsmith}"              # tests install a local wheel
OS_RELEASE="${DOTSMITH_OS_RELEASE:-/etc/os-release}" # tests describe another system
OMARCHY="${DOTSMITH_OMARCHY:-/usr/share/omarchy}"    # its folder; tests name another
UV_INSTALLER=https://astral.sh/uv/install.sh

die() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

say() { printf '==> %s\n' "$*"; }

# Which folders a machine checks out is decided in one place, dotsmith/host/sparse.py (RUNTIME).
sparse_checkout() {
  local repo="$1"
  git -C "$repo" sparse-checkout set dotsmith
  PYTHONPATH="$repo${PYTHONPATH:+:$PYTHONPATH}" "$PY3" -m dotsmith.host.sparse "$repo"
}

as_root() {
  if [[ $EUID -eq 0 ]]; then
    "$@"
  elif command -v sudo >/dev/null; then
    sudo "$@"
  else
    die "sudo is not installed, so this can't run: $*
Run that as root (su -c '...'), then run this again."
  fi
}

os_value() { (
  # shellcheck disable=SC1090 # the system's own file
  . "$OS_RELEASE" 2>/dev/null && printf '%s' "${!1:-}"
) || true; }

# True when version $1 is at least $2.
at_least() { [[ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -1)" == "$2" ]]; }

# Debian family (apt), Fedora family (dnf) or Omarchy. Anything else is refused before a change is made.
package_manager() {
  local id like version need="" found=""
  id="$(os_value ID)" like="$(os_value ID_LIKE)" version="$(os_value VERSION_ID)"
  case " $id $like " in
    *" debian "* | *" ubuntu "*) found=apt ;;
    *" fedora "*) found=dnf ;;
    *" omarchy "*) found=omarchy ;;
    *" arch "*) [[ ! -d "$OMARCHY" ]] || found=omarchy ;;
  esac
  case "$id" in
    debian) need=12 ;;
    ubuntu) need=24.04 ;;
    linuxmint) need=22 ;;
    fedora) need=42 ;;
  esac
  if [[ -z "$found" ]] || { [[ -n "$need" && -n "$version" ]] && ! at_least "$version" "$need"; }; then
    die "$(os_value PRETTY_NAME) is not supported. dotsmith needs Debian 12, Ubuntu 24.04, Linux Mint 22, Fedora 42 or Omarchy, or newer. Nothing was changed."
  fi
  echo "$found"
}

install_packages() {
  local pm="$1"
  shift
  say "Installing $*"
  if [[ $pm == apt ]]; then
    as_root apt-get update -qq || die "apt could not update its lists: check the network, then run this again"
    as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" >/dev/null ||
      die "apt could not install: $*"
  elif [[ $pm == omarchy ]]; then
    omarchy pkg add "$@" || die "Omarchy could not install: $*"
  else
    as_root dnf install -y -q "$@" >/dev/null || die "dnf could not install: $*"
  fi
}

# --- from the web -------------------------------------------------------------------------------

install_uv() {
  command -v uv >/dev/null && return
  say "Installing uv"
  local script
  script="$(curl -fsSL "$UV_INSTALLER")" ||
    die "could not download $UV_INSTALLER: check the network (behind a proxy, set https_proxy), then run this again"
  UV_NO_MODIFY_PATH=1 sh -c "$script" >/dev/null || die "the uv installer failed"
  command -v uv >/dev/null || die "uv was installed, but not in ~/.local/bin"
}

# A folder with dotsmith's code and config: its own, or an older copy that holds both.
works() { [[ -f "$1/dotsmith/__main__.py" && -f "$1/config/config.yaml" ]]; }

from_web() {
  local pm="$1"
  shift
  export PATH="$HOME/.local/bin:$PATH"
  local missing=()
  command -v git >/dev/null || missing+=(git)
  command -v curl >/dev/null || missing+=(curl ca-certificates)
  if [[ $pm == omarchy ]] && ! command -v uv >/dev/null; then missing+=(uv); fi # a package there
  ((${#missing[@]} == 0)) || install_packages "$pm" "${missing[@]}"
  install_uv

  # Keep a dotsmith that belongs to a working setup: `dotsmith apply` looks after that one itself.
  if [[ ! -x "$HOME/.local/bin/dotsmith" ]] || { ! works "$ENGINE_DIR" && ! works "$CLONE_DIR"; }; then
    say "Installing dotsmith"
    uv tool install --quiet --force --refresh-package dotsmith "$PACKAGE" || die "uv could not install dotsmith (see above)"
  fi

  # stdin is this script, so questions are asked on the terminal itself, when there is one.
  if { : </dev/tty; } 2>/dev/null; then exec "$HOME/.local/bin/dotsmith" "$@" </dev/tty; fi
  exec "$HOME/.local/bin/dotsmith" "$@" </dev/null
}

# --- from a clone -------------------------------------------------------------------------------

from_clone() {
  local pm="$1" repo="$2"
  shift 2
  # The distro's Python, which is where apt installs its libraries. A `python3` earlier on
  # PATH (mise, pyenv, conda) usually lacks them, so only fall back to it if needed.
  PY3=/usr/bin/python3
  [[ -x "$PY3" ]] || PY3="$(command -v python3 || echo /usr/bin/python3)"
  local missing=() yaml_package=python3-yaml click_package=python3-click
  case $pm in
    dnf) yaml_package=python3-pyyaml ;;
    omarchy) yaml_package=python-yaml click_package=python-click ;;
  esac
  command -v git >/dev/null || missing+=(git)
  "$PY3" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null || missing+=(python3)
  "$PY3" -c 'import yaml' 2>/dev/null || missing+=("$yaml_package")
  "$PY3" -c 'import click' 2>/dev/null || missing+=("$click_package")
  if ((${#missing[@]})); then
    install_packages "$pm" "${missing[@]}"
    PY3=/usr/bin/python3
    "$PY3" -c 'import yaml, click' 2>/dev/null || die "$yaml_package and $click_package are installed but $PY3 can't import them"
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
  PYTHONPATH="$repo${PYTHONPATH:+:$PYTHONPATH}" exec "$PY3" -m dotsmith "$@"
}

# Everything runs from main(), so `curl | bash` parses the whole script before running it.
main() {
  [[ $EUID -ne 0 || -z "${SUDO_USER:-}" ]] || die "run as your normal user, not with sudo"
  local pm here=""
  pm="$(package_manager)"

  # A setup link (spec 0014): the Worker adds `DOT_LINK='…'` as the script's second line. It
  # goes first, so flags typed after `bash -s --` still win.
  if [[ -n "${DOT_LINK:-}" ]]; then set -- --link "$DOT_LINK" "$@"; fi

  # Piped from curl there is no script file.
  if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
    here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  if [[ -n "$here" && -f "$here/dotsmith/__main__.py" ]]; then
    from_clone "$pm" "$here" "$@"
  else
    from_web "$pm" "$@"
  fi
}

main "$@"
