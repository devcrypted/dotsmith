#!/bin/sh
# Super+/: every shortcut with what it does, read from the config itself, so it is always right.
# A line "#: What it does" above a bindsym describes it. --print writes the list instead of opening it.
dir="$HOME/.config/sway"

list() {
  set -- "$dir/config"
  for file in "$dir"/config.d/*; do
    [ -f "$file" ] && set -- "$@" "$file"
  done
  awk '
        /^#: / { about = substr($0, 4); next }
        /^bindsym / {
            at = 2
            while ($at ~ /^--/) at++
            key = $at
            if (about == "" && FILENAME ~ /\/config\.d\//) { # your own key: show its command
                about = $0
                sub(/^bindsym +(--[^ ]+ +)*[^ ]+ +/, "", about)
            }
            if (about != "") {
                gsub(/\$mod|Mod4/, "Super", key)
                sub(/^Super\+Ctrl\+/, "Ctrl+Super+", key)
                sub(/Return$/, "Enter", key)
                sub(/Escape$/, "Esc", key)
                sub(/slash$/, "/", key)
                sub(/minus$/, "-", key)
                sub(/space$/, "Space", key)
                if (key ~ /\+[a-z]$/) key = substr(key, 1, length(key) - 1) toupper(substr(key, length(key)))
                printf "%-22s  %s\n", key, about
            }
        }
        { about = "" }
    ' "$@"
}

if [ "$1" = --print ]; then
  list
else
  list | wofi --dmenu --prompt "Shortcuts" --width 720 --height 640 >/dev/null
fi
