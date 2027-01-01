# shellcheck shell=sh
# cprof: switch between several Claude Code logins (CLAUDE_CONFIG_DIR), for bash and zsh. Fish has its own
# in conf.d/claude-profile.fish; all shells share ~/.claude-profiles.
#   cprof              show profiles and which are logged in
#   cprof 2            switch to profile 2 (logs in first if needed); also: cprof use 2
#   cprof login 2      force a fresh login for profile 2
# Override before this is loaded: CLAUDE_PROFILES_HOME, CLAUDE_PROFILE_COUNT

: "${CLAUDE_PROFILES_HOME:=$HOME/.claude-profiles}" "${CLAUDE_PROFILE_COUNT:=3}"

_cprof_dir() { printf '%s\n' "$CLAUDE_PROFILES_HOME/profile-$1"; }

_cprof_valid() {
  case "$1" in '' | *[!0-9]*) return 1 ;; esac
  [ "$1" -ge 1 ] && [ "$1" -le "$CLAUDE_PROFILE_COUNT" ]
}

# Linux/WSL keep the login in <dir>/.credentials.json.
_cprof_logged_in() { [ -s "$1/.credentials.json" ]; }

_cprof_current() { [ ! -f "$CLAUDE_PROFILES_HOME/current" ] || cat "$CLAUDE_PROFILES_HOME/current"; }

# _cprof_login N DIR
_cprof_login() {
  echo "Profile $1 has no login. Starting Claude login..."
  echo "Open the link it prints in your browser, sign in, and paste the code back here if asked."
  CLAUDE_CONFIG_DIR="$2" command claude auth login || return 1
  _cprof_logged_in "$2" && return 0
  echo "Login for profile $1 did not complete." >&2
  return 1
}

# _cprof_show MARK N DIR: the email or "not logged in", then a line with the usage bars.
_cprof_show() {
  if _cprof_logged_in "$3"; then
    python3 -I "$HOME/.config/shell/claude-usage" "$3/.claude.json" 2>/dev/null |
      awk -F '\t' -v head="$1 $2  " '{ print head $1; if ($2) print "      " $2 }'
  else
    echo "$1 $2  not logged in  $3"
  fi
}

_cprof_use() {
  _cprof_valid "$1" || {
    echo "Profile must be a number from 1 to $CLAUDE_PROFILE_COUNT." >&2
    return 1
  }
  set -- "$1" "$(_cprof_dir "$1")"
  mkdir -p "$2" || return 1
  _cprof_logged_in "$2" || _cprof_login "$1" "$2" || return 1
  echo "$1" >|"$CLAUDE_PROFILES_HOME/current"
  export CLAUDE_CONFIG_DIR="$2"
  echo "Active Claude profile: $1 ($2)"
  _cprof_show ">" "$1" "$2"
}

_cprof_status() {
  set -- 1 "$(_cprof_current)"
  while [ "$1" -le "$CLAUDE_PROFILE_COUNT" ]; do
    if [ "$1" = "$2" ]; then _cprof_show "*" "$1" "$(_cprof_dir "$1")"; else _cprof_show " " "$1" "$(_cprof_dir "$1")"; fi
    set -- "$(($1 + 1))" "$2"
  done
  echo "(* = active in new shells; this shell uses: ${CLAUDE_CONFIG_DIR:-default ~/.claude})"
}

cprof() {
  command -v claude >/dev/null 2>&1 || {
    echo "claude CLI not found on PATH." >&2
    return 1
  }
  mkdir -p "$CLAUDE_PROFILES_HOME" || return 1
  case "${1:-status}" in
    status | list | ls) _cprof_status ;;
    use) _cprof_use "${2:-}" ;;
    login)
      _cprof_valid "${2:-}" || {
        echo "Usage: cprof login <1-$CLAUDE_PROFILE_COUNT>" >&2
        return 1
      }
      set -- "$2" "$(_cprof_dir "$2")"
      mkdir -p "$2" || return 1
      rm -f "$2/.credentials.json"
      _cprof_login "$1" "$2"
      ;;
    *[!0-9]*)
      echo "Usage: cprof [N | use N | login N | list]" >&2
      return 1
      ;;
    *) _cprof_use "$1" ;;
  esac
}

# New shells restore the last chosen profile (never prompts for login).
if _cprof_valid "$(_cprof_current)"; then
  CLAUDE_CONFIG_DIR="$(_cprof_dir "$(_cprof_current)")"
  export CLAUDE_CONFIG_DIR
fi
