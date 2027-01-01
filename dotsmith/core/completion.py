"""Tab completion for `dotsmith` and its `dots` alias (specs 0011 and 0037), from Click's templates.

The Dots task writes one file per shell into ~/.config/dotsmith/shell/ when it installs the command,
so a new shell only reads a file and never starts Python to set completion up.
"""

from __future__ import annotations

COMMAND = "dotsmith"
SHELLS = ("bash", "zsh", "fish")
ASKING = "_DOTSMITH_COMPLETE"  # set by a shell that asks for completions
FUNCTION = "_dotsmith_completion"

# zsh and fish complete an alias (fish: an abbreviation) as the command it stands for; bash
# looks completion up by the word typed, so `dots` gets its own function.
BASH_ALIAS = f"""
# `dots` is an alias of dotsmith (spec 0011): complete it as dotsmith.
_dotsmith_dots() {{ {FUNCTION} {COMMAND} "$2" "$3"; }}
complete -o nosort -F _dotsmith_dots dots
"""


def script(shell: str) -> str:
    """The completion script for ``shell``."""
    if shell not in SHELLS:
        raise ValueError(f"completion is for bash, zsh or fish, not {shell!r}")
    from click.shell_completion import get_completion_class  # the launcher reads this file without Click

    made = get_completion_class(shell)
    names = {"complete_func": FUNCTION, "complete_var": ASKING, "prog_name": COMMAND}
    return made.source_template % names + (BASH_ALIAS if shell == "bash" else "")
