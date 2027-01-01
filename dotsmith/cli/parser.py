"""The command line, on Click (spec 0037): commands, options, their help and tab completion.

Options may stand anywhere, and every command accepts all of them, so a script or alias keeps working;
a command's help and completion show only its own.
"""

from __future__ import annotations

import difflib
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import click
from click.shell_completion import CompletionItem, shell_complete

from dotsmith.core import completion, release
from dotsmith.host import layout
from dotsmith.tasks import TASKS


class Args(SimpleNamespace):
    """What was asked for: `command`, `names` and every option."""


@dataclass(frozen=True)
class Spec:
    topic: str
    about: str
    takes: str = ""  # how its arguments read in the help
    words: tuple[str, ...] = ()  # arguments to complete
    files: bool = False  # complete files


MACHINE, APPS, FILES, REPO, MORE = "This machine", "Apps", "Your files", "Your repo", "More"
SPECS = {
    "apply": Spec(MACHINE, "Show the plan, ask, then make this machine match your config (the default)."),
    "plan": Spec(MACHINE, "Show every change `apply` would make."),
    "status": Spec(MACHINE, "One line per task: ok, pending or done."),
    "upgrade": Spec(MACHINE, "Apply, then upgrade all software."),
    "reinstall": Spec(APPS, "Install apps, tools or packages again from scratch.", "NAME..."),
    "setup": Spec(MACHINE, "Answer the questions about this machine again."),
    "cloud": Spec(MORE, "Set up a Claude Code cloud VM."),
    "adopt": Spec(
        FILES, "Move files from your home folder into your repo and link them back.", "PATH...", files=True
    ),
    "catalog": Spec(
        MORE, "Print the choices the website offers.", "[web|windows-presets]", ("web", "windows-presets")
    ),
    "hardware": Spec(MACHINE, "Show the hardware found."),
    "init": Spec(REPO, "Set up the folder with your own files."),
    "update": Spec(REPO, "Get the newest dotsmith; your repo is not touched."),
    "check": Spec(REPO, "Look for secrets in your repo."),
    "save": Spec(REPO, "Check for secrets, then commit your changes."),
    "doctor": Spec(MACHINE, "Check your repo and this machine, and say how to fix what is wrong."),
    "split": Spec(REPO, "A repo from before 0.3.2: leave only your own files in it."),
    "which": Spec(FILES, "Show which file in your repo a path comes from.", "PATH", files=True),
    "edit": Spec(FILES, "Open your own copy of a config file.", "PATH", files=True),
    "release": Spec(FILES, "Give a file back: a plain file instead of a link.", "PATH", files=True),
    "scan": Spec(FILES, "List config files that are not in your repo yet."),
    "search": Spec(APPS, "Find an app or package.", "TERM"),
    "add": Spec(APPS, "Add an app to your config.", "NAME"),
    "remove": Spec(APPS, "Take an app out of your config.", "NAME"),
    "completion": Spec(
        MORE, "Print the tab completion script for a shell.", "bash|zsh|fish", completion.SHELLS
    ),
    "skill": Spec(
        MORE,
        "The dotsmith skill for AI assistants.",
        "[status|install|remove]",
        ("status", "install", "remove"),
    ),
    "ssh": Spec(MACHINE, "Put your SSH key in place.", "[setup|status]", ("setup", "status")),
    "look": Spec(MACHINE, "GNOME: switch apps, shell, icons and cursor together.", "[NAME]"),
    "save-profile": Spec(REPO, "Save this machine's answers as a preset.", "NAME"),
    "after-update": Spec(MORE, "Put your settings back after an Omarchy update (its update hook runs this)."),
}
COMMANDS = tuple(SPECS)

RUN = ("apply", "plan", "status", "upgrade")  # what runs the tasks
PROFILE = ("apply", "plan", "upgrade", "setup")  # what takes answers about the machine
EXCLUSIVE = (("--no-once", "--once-only"), ("--dark", "--light"))


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _names(value: str) -> list[str]:
    return [] if value.strip() in ("none", "") else _csv(value)


def _options() -> list[tuple[click.Option, tuple[str, ...]]]:
    """Every option with the commands whose help shows it."""
    found: list[tuple[click.Option, tuple[str, ...]]] = []

    def value(commands: tuple[str, ...], *names: str, **how: Any) -> None:
        found.append((click.Option(names, **how), commands))

    def flag(commands: tuple[str, ...], *names: str, **how: Any) -> None:
        found.append((click.Option(names, is_flag=True, default=False, **how), commands))

    path = click.Path(path_type=Path)
    flag(("adopt",), "--upstream", help="Into the shared config/ (maintainers).")
    value(("adopt",), "--module", help="The module's name (default: guessed from the path).")
    flag(("edit",), "--print", help="Print the file's path instead of opening it.")
    flag(("init",), "--private", help="Create your own private GitHub repo (needs gh).")
    value(
        ("init",), "--name", default="dotfiles", help="With --private: the repo's name (default: dotfiles)."
    )
    value(("save",), "-m", "--message", default="Update my dotfiles", help="The commit message.")
    flag(("save",), "--push", help="Push to your own repo after committing.")
    value(RUN, "--only", type=_csv, metavar="TASK,..", help="Run only these tasks.")
    value(RUN, "--skip", type=_csv, metavar="TASK,..", help="Skip these tasks.")
    flag(RUN, "--no-once", help="Skip one-time tasks.")
    flag(RUN, "--once-only", help="Run only one-time tasks.")
    value(RUN, "--rerun", type=_csv, metavar="TASK,..", help="Run one-time tasks again.")

    flag(("ssh",), "--existing", help="Install the key you already have.")
    flag(("ssh",), "--generate", help="Make a new key.")
    flag(("ssh",), "--paste", help="Paste your private key (it is not shown).")
    value(("ssh",), "--from-file", type=path, metavar="PATH", help="Read your private key from a file.")
    flag(("ssh",), "--from-stdin", help="Read your private key from standard input.")
    value(("ssh",), "--from-bitwarden", metavar="ITEM", help="Read an SSH-key item with the bw CLI.")
    flag(("ssh", "save-profile"), "--force", help="Replace one that exists (an SSH key is backed up first).")
    flag(("ssh",), "--dry-run", help="List what would happen, change nothing.")
    flag(("ssh",), "--allow-master", help="Allow your main key on WSL.")
    flag(("look",), "--dark", help="The dark side.")
    flag(("look",), "--light", help="The light side.")

    def choice(name: str, what: str) -> None:
        found.append((click.Option([f"--{name}/--no-{name}"], default=None, help=what), PROFILE))

    roles = click.Choice(["desktop", "server"])
    value(PROFILE, "--role", type=roles, help="server: command line only, no GUI apps or fonts.")
    value(
        PROFILE,
        *("personas", "--persona", "--personas"),
        type=_names,
        metavar="NAME,..",
        help="Toolsets from `personas` in config.yaml, e.g. node,k8s (`none`: the base only).",
    )
    choice("gpu", "NVIDIA driver and CUDA.")
    choice("docker", "Docker Engine.")
    choice("heavy", "Heavy apps.")
    choice("ai-skill", "The dotsmith skill for the AI assistants found.")
    value(
        PROFILE,
        "--bundles",
        type=_names,
        metavar="NAME,..",
        help="App bundles from `bundles` in config.yaml, e.g. essentials,gaming (`none` for none).",
    )
    value(PROFILE, "--add-apps", type=_names, metavar="NAME,..", help="Apps to add on top of the bundles.")
    value(
        PROFILE,
        "--skip-apps",
        type=_names,
        metavar="NAME,..",
        help="Apps to leave out of this machine (`none` to skip nothing).",
    )
    levels = click.Choice(["none", "standard", "aggressive"])
    value(PROFILE, "--harden", type=levels, help="Linux Mint: remove extras and harden.")
    choice("cinnamon", "Linux Mint Cinnamon: apply the saved desktop look.")
    choice("gnome", "GNOME: dock, shortcuts, defaults and themes.")
    value(
        PROFILE,
        "--wm",
        type=click.Choice(["none", "sway"]),
        help="Set up a tiling window manager beside the desktop.",
    )
    value(
        PROFILE,
        "--preset",
        metavar="NAME|FILE",
        help="Start from a preset: one of presets/, your own, or a file (`none` clears it).",
    )
    value(PROFILE, "--link", help="A setup link's query, e.g. preset=x&bundles=gaming.")

    value(COMMANDS, "--config", type=path, metavar="FILE", help="Another config file.")
    flag(COMMANDS, "--json", help="Print one JSON document and nothing else, and never ask.")
    flag(COMMANDS, "-v", "--verbose", help="Show every command that runs and its output.")
    flag(COMMANDS, "-y", "--yes", help="Don't ask: use defaults, apply without confirming.")
    return found


class _Command(click.Command):
    def collect_usage_pieces(self, ctx: click.Context) -> list[str]:
        takes = SPECS[self.name].takes if self.name in SPECS else ""
        return ["[OPTIONS]", *([takes] if takes else [])]


class _Root(click.Group):
    def format_commands(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        for topic in (MACHINE, APPS, FILES, REPO, MORE):
            with formatter.section(topic):
                formatter.write_dl(
                    [(name, spec.about) for name, spec in SPECS.items() if spec.topic == topic]
                )


def _names_argument(spec: Spec) -> click.Argument:
    def complete(ctx: click.Context, param: click.Parameter, start: str) -> list[CompletionItem]:
        if spec.files:
            return [CompletionItem(start, type="file")]
        return [CompletionItem(word) for word in spec.words if word.startswith(start)]

    return click.Argument(["names"], nargs=-1, shell_complete=complete)


def _command(name: str, spec: Spec) -> click.Command:
    options = []
    for option, commands in _options():
        option.hidden = name not in commands
        options.append(option)
    return _Command(
        name,
        params=[_names_argument(spec), *options],
        help=spec.about,
        epilog=f"Tasks, in run order: {', '.join(t.name for t in TASKS)}" if name in RUN else None,
        context_settings={"help_option_names": ["-h", "--help"]},
    )


def _root() -> click.Group:
    everywhere = [option for option, commands in _options() if commands == COMMANDS]
    version = click.Option(["-V", "--version"], is_flag=True, help="Show the version and exit.")
    return _Root(
        "dotsmith",
        commands={name: _command(name, spec) for name, spec in SPECS.items()},
        params=[*everywhere, version],
        help="Bring this machine in line with your config. Safe to run again at any time.",
        epilog="`dotsmith COMMAND --help` explains one command and its options.",
        context_settings={"help_option_names": ["-h", "--help"]},
        subcommand_metavar="[COMMAND] [ARGS]...",
    )


def _switches() -> dict[str, tuple[click.Option | None, bool]]:
    """Each way to write an option -> the option and whether it takes a value."""
    found: dict[str, tuple[click.Option | None, bool]] = dict.fromkeys(
        ("-h", "--help", "-V", "--version"), (None, False)
    )
    for option, _commands in _options():
        found |= dict.fromkeys((*option.opts, *option.secondary_opts), (option, not option.is_flag))
    return found


def _full(written: str, switches: dict[str, tuple[click.Option | None, bool]]) -> str:
    """A long option's full name; a beginning that fits only one will do."""
    if written in switches:
        return written
    fits = [name for name in switches if name.startswith("--") and name.startswith(written)]
    if len(fits) > 1 and len({id(switches[name][0]) for name in fits}) > 1:
        raise click.UsageError(f"{written} could be {', '.join(fits)}.")
    if not fits:
        near = difflib.get_close_matches(written, switches, 1)
        raise click.UsageError(f"No such option: {written}." + (f" Did you mean {near[0]}?" if near else ""))
    return fits[0]


def _sort(argv: list[str]) -> tuple[list[str], list[str]]:
    """(words, options): the command and its arguments; the options, in full, with their values attached."""
    switches, rest = _switches(), list(argv)
    words: list[str] = []
    options: list[str] = []

    def value(name: str) -> str:
        if not rest or (rest[0].startswith("-") and rest[0] != "-"):
            raise click.UsageError(f"{name} needs a value.")
        return rest.pop(0)

    while rest:
        word = rest.pop(0)
        if word == "--":
            words += rest
            break
        if word.startswith("--"):
            written, attached, text = word.partition("=")
            name = _full(written, switches)
            if switches[name][1]:
                options.append(f"{name}={text if attached else value(name)}")
            elif attached:
                raise click.UsageError(f"{name} does not take a value.")
            else:
                options.append(name)
        elif word.startswith("-") and word != "-":
            letters = word[1:]
            while letters:
                name, letters = f"-{letters[0]}", letters[1:]
                if name not in switches:
                    raise click.UsageError(f"No such option: {name}.")
                option, takes = switches[name]
                if takes and option:
                    long = next(o for o in option.opts if o.startswith("--"))
                    options.append(f"{long}={letters.removeprefix('=') or value(name)}")
                    letters = ""
                else:
                    options.append(name)
        else:
            words.append(word)
    for first, second in EXCLUSIVE:
        if first in options and second in options:
            raise click.UsageError(f"{first} and {second} exclude each other.")
    return words, options


def _read(argv: list[str], repo: Path) -> Args:
    words, options = _sort(argv)
    if {"-V", "--version"} & set(options):
        click.echo(f"dotsmith {release.installed(repo) or 'unknown'}")
        raise click.exceptions.Exit(0)
    if not words and {"-h", "--help"} & set(options):
        root = _root()
        ctx = click.Context(root, info_name="dotsmith", help_option_names=["-h", "--help"])
        click.echo(root.get_help(ctx))
        raise click.exceptions.Exit(0)
    name, names = (words[0], words[1:]) if words else ("apply", [])
    if name not in SPECS:
        near = difflib.get_close_matches(name, COMMANDS, 1)
        raise click.UsageError(
            f"No such command: {name}."
            + (f" Did you mean {near[0]}?" if near else "")
            + " `dotsmith --help` lists them."
        )
    command = _command(name, SPECS[name])
    with command.make_context(f"dotsmith {name}", [*options, "--", *names]) as ctx:
        params = dict(ctx.params)
    params["names"] = list(params["names"])
    for csv in ("only", "skip", "rerun"):
        params[csv] = params[csv] or []
    dark, light = params.pop("dark"), params.pop("light")
    params["side"] = "dark" if dark else "light" if light else None
    return Args(command=name, **params)


def parse(argv: list[str] | None = None, *, repo: Path = layout.REPO) -> Args:
    """What was asked for. Help and the version exit 0, a mistake exits 2 with a line on standard error."""
    try:
        return _read(list(sys.argv[1:] if argv is None else argv), repo)
    except click.exceptions.Exit as done:
        sys.exit(done.exit_code)
    except click.ClickException as mistake:
        mistake.show()
        sys.exit(mistake.exit_code)


def complete() -> int:
    """Answer a shell that asks for completions."""
    answer: Callable[..., int] = shell_complete
    return answer(_root(), {}, completion.COMMAND, completion.ASKING, os.environ[completion.ASKING])
