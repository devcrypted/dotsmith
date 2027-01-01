"""Command line entry point: ``apply`` (default), ``plan``, ``status``, ``upgrade``, ``reinstall``,
``setup``, ``cloud`` and ``adopt``."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import traceback
from dataclasses import fields, replace
from datetime import datetime
from functools import partial
from pathlib import Path

import yaml

from dotsmith.commands import after_update, files, look, machine, onboard, reinstall, repo, software, split
from dotsmith.commands.adopt import AdoptError, adopt
from dotsmith.core import catalog, completion, link, paths, presets, release, rules
from dotsmith.core.config import Config, ConfigError, Profile, apply_rules, gaps, load, resolve
from dotsmith.core.paths import machine_dir
from dotsmith.core.state import State, fingerprint
from dotsmith.host import layout, python, sparse, system
from dotsmith.host.fsops import display
from dotsmith.host.hardware import link_query
from dotsmith.host.system import CommandError, Facts, UnsupportedSystem, detect, sudo
from dotsmith.pkg.pm import package_manager
from dotsmith.tasks import TASKS, Change, Context, Task, active, captured, skill_links, ssh_key, unknown_skips
from dotsmith.tasks.gnome import Gnome

from . import document
from .output import Output

REPO = layout.REPO
COMMANDS = (
    *("apply", "plan", "status", "upgrade", "reinstall", "setup", "cloud", "adopt", "catalog", "hardware"),
    *("init", "update", "check", "save", "doctor", "split"),
    *(
        "which",
        "edit",
        "release",
        "scan",
        "search",
        "add",
        "remove",
        "completion",
        "skill",
        "ssh",
        "look",
        "save-profile",
        "after-update",
    ),
)
FILE_COMMANDS = ("adopt", "which", "edit", "release", "scan", "search", "add", "remove")
REPO_COMMANDS = ("init", "update", "check", "save", "doctor", "split")
# Commands that ask the profile questions when this machine hasn't answered them yet.
_ONBOARDING = ("apply", "plan", "upgrade")


def main(argv: list[str] | None = None) -> int:
    args = _parse(argv)
    return document.run(lambda: _main(args, argv)) if args.json else _main(args, argv)


def _main(args: argparse.Namespace, argv: list[str] | None) -> int:
    system.verbose = args.verbose
    if os.geteuid() == 0 and os.environ.get("SUDO_USER"):
        _error("run as your normal user, not with sudo; it asks for a password when needed")
        return 2
    if args.command == "adopt" and args.upstream:
        return _adopt(args)  # maintainers: into home/ and config.yaml
    if args.command in FILE_COMMANDS:
        return _file_command(args)
    if args.command == "skill":
        return _skill_command(args)
    if args.command == "ssh":
        return _ssh_command(args)
    if args.command == "completion":
        try:
            print(completion.script(args.names[0] if args.names else ""), end="")
        except ValueError as exc:
            _error(f"{exc}: dotsmith completion bash|zsh|fish")
            return 2
        return 0
    if args.command == "after-update":
        return _after_update(args)
    if args.command == "look":
        return _look_command(args)
    if args.command == "hardware":
        return _hardware(args)
    if args.command in REPO_COMMANDS:
        return _repo_command(args)
    if args.command == "catalog":
        try:
            text = catalog.dump(REPO, args.names[0] if args.names else "web")
            if args.json:
                document.emit(json.loads(text))
            else:
                print(text, end="")
        except ConfigError as exc:
            _error(str(exc))
            return 2
        return 0
    if args.names and args.command not in ("reinstall", "save-profile", *FILE_COMMANDS):
        _error(f"unexpected arguments: {' '.join(args.names)} (only `adopt` and `reinstall` take any)")
        return 2
    if args.command == "cloud":
        try:
            _use_cloud_overlay(_config_path(args))
        except ConfigError as exc:
            _error(str(exc))
            return 2
        args.command, args.yes = "apply", True  # a VM's setup script has nobody to ask
    try:
        ctx = _context(args)
        tasks = _select(args)
    except (ConfigError, UnsupportedSystem, ValueError) as exc:
        _error(str(exc))
        return 2
    if args.command == "save-profile":
        return _save_profile(ctx, args)
    if args.command == "setup":
        print("Saved profile.yaml. Preview with ./install.sh plan, apply with ./install.sh")
        return 0
    try:
        if args.command == "reinstall":
            return _reinstall(ctx, args.names)
        found = _newer(ctx, args)
        if found and _update_first(ctx, args, found):
            python.start_again(sys.argv[1:] if argv is None else argv, {UPDATED: "1"})
        code = run(ctx, args, tasks)
        if found:
            print(f"\ndotsmith {found} is out, you have {release.installed(REPO)}: run `dotsmith update`")
        return code
    except KeyboardInterrupt:
        print("\ninterrupted")
        return 130
    except BrokenPipeError:  # output piped into `head` or a pager that quit
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 141
    finally:
        sudo.stop()


UPDATED = "DOTSMITH_UPDATED"  # set for the process that starts on the version just updated to


def _newer(ctx: Context, args: argparse.Namespace) -> str:
    """The newer release to tell about (spec 0027), or "" when there is none or it isn't the time."""
    if os.environ.pop(UPDATED, "") or os.environ.get(RESUMED) or args.json or ctx.config.updates == "never":
        return ""
    if not ctx.state.path.exists() or not sparse.is_sparse(REPO) or sparse.is_pinned(REPO):
        return ""  # the first run, a contributor's clone, a version somebody chose
    return release.newer(REPO, ctx.config.site, paths.state_file().with_name("release.json"))


def _update_first(ctx: Context, args: argparse.Namespace, found: str) -> bool:
    """Before a command that changes the machine: update, if they want it. True when updated."""
    if args.command not in ("apply", "upgrade"):
        return False
    if ctx.config.updates != "auto":
        tty = None if args.yes else onboard.terminal()
        if tty is None:
            return False
        print(f"dotsmith {found} is out, you have {release.installed(REPO)}.")
        if not onboard.confirm(tty, "Update first?", default=True):
            return False
    before = release.installed(REPO)
    try:
        repo.update(REPO)
    except repo.RepoError as exc:
        _error(f"dotsmith was not updated: {exc}")
        return False
    now = release.installed(REPO)
    if now == before:
        return False
    print(f"Updated dotsmith from {before} to {now}.\n")
    return python.usable()


def _parse(argv: list[str] | None) -> argparse.Namespace:
    names = ", ".join(t.name for t in TASKS)
    p = argparse.ArgumentParser(
        prog="install.sh",
        description="Bring this machine in line with config.yaml. Safe to rerun at any time.",
        epilog=f"tasks, in run order: {names}",
    )
    p.add_argument(
        "-V", "--version", action="version", version=f"dotsmith {release.installed(REPO) or 'unknown'}"
    )
    p.add_argument(
        "command",
        nargs="?",
        default="apply",
        choices=COMMANDS,
        help="what to do (default: apply); every command is described in docs/usage.md#the-dots-command",
    )
    p.add_argument(
        "names",
        nargs="*",
        help="adopt: files or directories under $HOME; reinstall: apps, tools or packages",
    )
    p.add_argument("--module", help="adopt: module name (default: guessed from the path)")
    p.add_argument("--upstream", action="store_true", help="adopt: into the shared home/ (maintainers)")
    p.add_argument("--print", action="store_true", help="edit: print the file's path instead of opening it")
    p.add_argument("--config", type=Path, help="config file (default: config.yaml)")
    p.add_argument("--json", action="store_true", help="print one JSON document and nothing else")
    p.add_argument("--link", help="a setup link's query (spec 0014), e.g. preset=x&bundles=gaming")
    p.add_argument("--private", action="store_true", help="init: create your own private GitHub copy (gh)")
    p.add_argument(
        "--name", default="dotfiles", help="init --private: the repository name (default: dotfiles)"
    )
    p.add_argument("-m", "--message", default="Update my dotfiles", help="save: the commit message")
    p.add_argument(
        "--push", action="store_true", help="save: push to your own repo (origin) after committing"
    )
    p.add_argument("--only", type=_csv, default=[], metavar="TASK,..", help="run only these tasks")
    p.add_argument("--skip", type=_csv, default=[], metavar="TASK,..", help="skip these tasks")
    once = p.add_mutually_exclusive_group()
    once.add_argument("--no-once", action="store_true", help="skip one-time tasks")
    once.add_argument("--once-only", action="store_true", help="run only one-time tasks")
    p.add_argument("--rerun", type=_csv, default=[], metavar="TASK,..", help="run one-time tasks again")
    p.add_argument("-v", "--verbose", action="store_true", help="show every command and its output")
    ssh = p.add_argument_group("ssh: put your SSH key in place (dotsmith ssh [setup|status], spec 0017)")
    ssh.add_argument("--existing", action="store_true", help="ssh: install the key you already have")
    ssh.add_argument("--generate", action="store_true", help="ssh: make a new key")
    ssh.add_argument("--paste", action="store_true", help="ssh: paste your private key (it is not shown)")
    ssh.add_argument("--from-file", type=Path, metavar="PATH", help="ssh: read your private key from a file")
    ssh.add_argument("--from-stdin", action="store_true", help="ssh: read your private key from stdin")
    ssh.add_argument("--from-bitwarden", metavar="ITEM", help="ssh: read an SSH-key item with the bw CLI")
    ssh.add_argument("--force", action="store_true", help="ssh: replace a key that exists (backed up first)")
    ssh.add_argument("--dry-run", action="store_true", help="ssh: list what would happen, change nothing")
    ssh.add_argument("--allow-master", action="store_true", help="ssh: allow your main key on WSL")
    looks = p.add_argument_group("look: switch GNOME's themes together (dotsmith look [NAME], spec 0031)")
    sides = looks.add_mutually_exclusive_group()
    for name in ("dark", "light"):
        what = f"look: the {name} side"
        sides.add_argument(f"--{name}", dest="side", action="store_const", const=name, help=what)
    prof = p.add_argument_group("machine profile (saved to profile.yaml; asked on the first run)")
    prof.add_argument("--role", choices=("desktop", "server"), help="server: CLI only, no GUI apps or fonts")
    prof.add_argument(
        "--persona",
        "--personas",
        dest="personas",
        type=_personas,
        metavar="NAME,..",
        help="toolsets from `personas` in config.yaml, e.g. node,k8s (`none` for the base only)",
    )
    for name, what in (("gpu", "NVIDIA driver + CUDA"), ("docker", "Docker Engine"), ("heavy", "heavy apps")):
        prof.add_argument(f"--{name}", action=argparse.BooleanOptionalAction, help=what)
    prof.add_argument(
        "--ai-skill",
        dest="ai_skill",
        action=argparse.BooleanOptionalAction,
        help="the dotsmith skill for the AI assistants found (spec 0012)",
    )
    prof.add_argument(
        "--bundles",
        dest="bundles",
        type=_personas,
        metavar="NAME,..",
        help="app bundles from `bundles` in config.yaml, e.g. essentials,gaming (`none` for none)",
    )
    prof.add_argument(
        "--add-apps",
        dest="add_apps",
        type=_personas,
        metavar="NAME,..",
        help="apps from `apps` in config.yaml to add on top of the bundles",
    )
    prof.add_argument(
        "--skip-apps",
        dest="skip_apps",
        type=_personas,
        metavar="NAME,..",
        help="apps from `apps` in config.yaml to leave out of this machine (`none` to skip nothing)",
    )
    prof.add_argument(
        "--harden",
        choices=("none", "standard", "aggressive"),
        help="Linux Mint: debloat and harden with dotsmith/scripts/mint/harden.sh",
    )
    prof.add_argument(
        "--cinnamon",
        action=argparse.BooleanOptionalAction,
        help="Linux Mint Cinnamon: apply the saved desktop look (config/desktop/cinnamon/)",
    )
    prof.add_argument(
        "--gnome",
        action=argparse.BooleanOptionalAction,
        help="GNOME: dock, shortcuts, defaults and themes (config/desktop/gnome/; spec 0028)",
    )
    prof.add_argument(
        "--wm",
        choices=("none", "sway"),
        help="set up a tiling window manager beside the desktop (sway; spec 0016)",
    )
    prof.add_argument(
        "--preset",
        metavar="NAME|FILE",
        help="start from a preset in presets/ (or ~/.config/dotsmith/presets/, or a file); `none` clears it",
    )
    prof.add_argument(
        "-y", "--yes", action="store_true", help="don't ask: use defaults, apply without confirming"
    )
    if "_ARGCOMPLETE" in os.environ:  # a shell asking for completions (argcomplete); exits
        import argcomplete

        argcomplete.autocomplete(p)
    # Options may come between the command and its arguments (`dots adopt --json PATH`), on every Python.
    return p.parse_intermixed_args(argv)


def _after_update(args: argparse.Namespace) -> int:
    """Omarchy's update hook (spec 0035): whatever happens here, the update goes on."""
    os.environ[system.NO_SUDO] = "1"
    try:
        lines = after_update.run(_context(args))
    except Exception as exc:  # never fail somebody's system update
        lines = [f"could not check your settings: {exc}. Run `dots apply` to see why."]
    finally:
        del os.environ[system.NO_SUDO]
    if args.json:
        document.emit({"messages": lines})
    else:
        for line in lines:
            print(f"dotsmith: {line}")
    return 0


def _adopt(args: argparse.Namespace) -> int:
    if not args.names:
        _error("adopt needs at least one path, e.g. ./install.sh adopt ~/.config/htop")
        return 2
    config = _config_path(args)
    try:
        paths = [Path(name) for name in args.names]
        messages = adopt(paths, repo=REPO, home=Path.home(), config=config, module=args.module)
    except AdoptError as exc:
        _error(str(exc))
        return 2
    print("\n".join(messages))
    return 0


def _reinstall(ctx: Context, names: list[str]) -> int:
    if not names:
        _error("reinstall needs at least one name, e.g. ./install.sh reinstall ghostty node")
        return 2
    try:
        changes = reinstall.plan(ctx, names)
        for change in changes:
            print(f"  {change.summary}", flush=True)
            change.apply()
    except ConfigError as exc:
        _error(str(exc))
        return 2
    except (CommandError, OSError) as exc:
        _error(f"{exc}\n{getattr(exc, 'output', '').strip()}".strip())
        return 1
    print(f"Done: {len(changes)} reinstalled.")
    return 0


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _personas(value: str) -> list[str]:
    return [] if value.strip() in ("none", "") else _csv(value)


def _config_path(args: argparse.Namespace) -> Path:
    return (args.config or layout.config_file(REPO)).resolve()


_machine_dir = machine_dir


def _overlay_path(config_path: Path) -> Path:
    return _machine_dir() / "config.local.yaml"


def _use_cloud_overlay(config_path: Path) -> None:
    """Link the local overlay to the committed cloud overlay, so later runs keep using it."""
    overlay = _overlay_path(config_path)
    cloud = layout.cloud_file(REPO)
    if overlay.is_symlink() and overlay.resolve() == cloud.resolve():
        return
    if overlay.exists() or overlay.is_symlink():
        raise ConfigError(f"{overlay} already exists; move its settings into {cloud.name} or delete it")
    overlay.parent.mkdir(parents=True, exist_ok=True)
    overlay.symlink_to(cloud.resolve())


def _preset_folders() -> list[Path]:
    """Shipped presets first; the user's own (presets/ in their repo, then this machine's)
    replace a shipped one of the same name."""
    return [layout.presets_dir(REPO), layout.user_presets(REPO), _machine_dir() / "presets"]


def _tty(args: argparse.Namespace):
    """The terminal to ask on, opened once; None with -y or when there is none."""
    if not hasattr(args, "_tty"):
        args._tty = None if args.yes else onboard.terminal()
    return args._tty


def _on_disk(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _preset_ref(args: argparse.Namespace, path: Path) -> str:
    """Which preset applies: --preset, else the picker on a first run or `setup`, else the saved one."""
    saved = presets.saved(path)
    if args.preset is not None:
        return "" if args.preset == "none" else args.preset
    first = args.command == "setup" or (
        args.command in _ONBOARDING and not ({"profile", "preset"} & set(_on_disk(path)))
    )
    if first and (tty := _tty(args)):
        options = {n: p.about for n, p in presets.available(_preset_folders(), "linux").items()}
        if options:
            print("\nThis machine has no profile yet." if not saved else "\nUpdating this machine's profile.")
            return onboard.choose_preset(tty, options, saved)
    return saved


def _context(args: argparse.Namespace) -> Context:
    config_path = _config_path(args)
    parsed = link.parse(args.link) if getattr(args, "link", None) is not None else None
    if parsed:
        link.apply(parsed, args)  # flags typed on the command line win
        if parsed.settings:
            onboard.save_settings(_machine_dir() / "profile.yaml", parsed.settings)
    for line in paths.migrate():
        print(f"note: {line}")
    overlay = _overlay_path(config_path)
    profile_path = _machine_dir() / "profile.yaml"
    ref = _preset_ref(args, profile_path)
    preset = presets.find(ref, _preset_folders()) if ref else None
    if parsed and preset:
        link.fit_preset(parsed, args, preset.profile)
    facts = detect()
    system.prepare(facts.family)
    config = load(config_path, overlay, repo=REPO, profile=profile_path, preset=preset, family=facts.family)
    if unknown := unknown_skips(config):
        known = ", ".join(t.name for t in TASKS)
        raise ConfigError(f"skip_tasks: no such task {unknown[0]!r} (tasks: {known})")
    config = _profile(args, config, facts, profile_path, preset, ref, settled=link.settled(parsed))
    config, rule_notes = apply_rules(config, facts.rule_facts())
    home = Path.home()
    ctx = Context(
        config=resolve(config, nvidia_gpu=facts.nvidia_gpu, family=facts.family),
        facts=facts,
        repo=REPO,
        home=home,
        state=State(paths.state_file()),
        run_id=datetime.now().strftime("%Y%m%d-%H%M%S"),
        pm=package_manager(facts),
    )
    for gap in gaps(config, facts.family, nvidia_gpu=facts.nvidia_gpu):
        ctx.note(f"skipped {gap}")
    for note in rule_notes:
        ctx.note(note)
    for note in link.mismatches(parsed.declared, facts) if parsed else []:
        ctx.note(note)
    return ctx


NEEDS = {"which": 1, "edit": 1, "release": 1, "search": 1, "add": 1, "remove": 1, "scan": 0}


def _file_command(args: argparse.Namespace) -> int:
    """which, edit, adopt, release, scan, search, add, remove (spec 0011)."""
    wanted = NEEDS.get(args.command)
    if (wanted is not None and len(args.names) != wanted) or (args.command == "adopt" and not args.names):
        _error(
            f"usage: dots {args.command} "
            + ("PATH..." if args.command == "adopt" else "NAME" if wanted else "")
        )
        return 2
    try:
        ctx = _context(args)
        name = args.names[0] if args.names else ""
        handlers = {
            "which": lambda: files.which(ctx, name),
            "edit": lambda: files.edit(ctx, name),
            "adopt": lambda: files.adopt(ctx, args.names, module=args.module),
            "release": lambda: files.release(ctx, name),
            "scan": lambda: files.scan(ctx),
            "search": lambda: software.search(ctx, name),
            "add": lambda: software.add(ctx, name),
            "remove": lambda: software.remove(ctx, name),
        }
        result = handlers[args.command]()
    except (files.FilesError, software.SoftwareError, ConfigError) as exc:
        _error(str(exc))
        return 1
    if args.json:
        document.emit(result)
        return 0
    _print_file_result(args.command, result)
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if args.command == "edit" and not args.print and editor and sys.stdout.isatty():
        return subprocess.call([*shlex.split(editor), str(REPO / result["source"])])
    if args.command in ("adopt", "release", "add", "remove", "edit"):
        print("next: `dots plan` to preview, `dots apply`, then `dots save`")
    return 0


def _print_file_result(command: str, result: dict) -> None:
    if command == "which":
        where = (
            f"{result['source']} ({result['layer']}, module {result['module']})"
            if result["module"]
            else "not managed"
        )
        print(f"{result['path']}: {where}")
    elif command == "edit":
        print(("copied into your layer: " if result["copied"] else "") + result["source"])
    elif command == "adopt":
        print(f"adopted into {_yours()}modules/{result['module']}/: " + ", ".join(result["adopted"]))
    elif command == "release":
        print(f"released {result['released']} (a real file again)")
    elif command == "scan":
        for c in result["candidates"]:
            print(f"  {c['path']}" + ("  (may hold secrets: check before adopting)" if c["risky"] else ""))
        print(
            f"{len(result['candidates'])} unmanaged; adopt with `dots adopt PATH`"
            if result["candidates"]
            else "Nothing to adopt."
        )
    elif command == "search":
        for source in ("catalogue", "packages", "flatpak", "mise"):
            items = result.get(source) or []
            if items:
                names = [i["name"] if isinstance(i, dict) else i for i in items]
                print(f"{source}: {', '.join(names)}")
    else:
        print(f"{result['name']}: {result['how']}")


def _look_command(args: argparse.Namespace) -> int:
    if len(args.names) > 1:
        _error("usage: dotsmith look [NAME] [--light|--dark]")
        return 2
    try:
        ctx = _context(args)
        if not Gnome().enabled(ctx):
            _error("looks are for GNOME desktops whose profile says yes to GNOME (dotsmith setup)")
            return 2
        name = args.names[0] if args.names else ""
        if not name and args.json:
            looks = {key: value.about for key, value in ctx.config.gnome.looks.items()}
            document.emit({"now": look.current(ctx) or look.ORIGINAL, "looks": looks})
            return 0
        if not name:
            print(look.listing(ctx))
            tty = _tty(args)
            name = look.ask(ctx, tty) if tty else ""
            if not name:
                return 0
        message = look.switch(ctx, name, args.side or "")
    except (ConfigError, UnsupportedSystem, ValueError) as exc:
        _error(str(exc))
        return 2
    except (CommandError, OSError) as exc:
        _error(f"{exc}\n{getattr(exc, 'output', '')}".strip())
        return 1
    if args.json:
        document.emit({"message": message})
    else:
        print(message)
    return 0


class _SshConsole(ssh_key.TerminalConsole):
    def say(self, message: str) -> None:
        super().say(message)
        if message.startswith("error:"):
            document.error(message.removeprefix("error:").strip())


def _ssh_command(args: argparse.Namespace) -> int:
    """dotsmith ssh [setup|status] (spec 0017)."""
    action = args.names[0] if args.names else "setup"
    if action not in ("setup", "status") or len(args.names) > 1:
        _error(
            "usage: dotsmith ssh [setup|status] "
            "[--from-file PATH | --from-stdin | --from-bitwarden ITEM | --generate]"
        )
        return 2
    if args.existing and args.generate:
        _error("--existing and --generate can't be used together")
        return 2
    try:
        ctx = _context(args)
    except ConfigError as exc:
        _error(str(exc))
        return 1
    con = _SshConsole()
    if action == "status":
        code = ssh_key.status(ctx, con)
    else:
        opts = ssh_key.Options(
            source="generate" if args.generate else "existing" if args.existing else None,
            from_file=args.from_file,
            from_bitwarden=args.from_bitwarden,
            from_stdin=args.from_stdin,
            paste=args.paste,
            force=args.force,
            dry_run=args.dry_run,
            allow_master=args.allow_master,
        )
        code = ssh_key.setup(ctx, opts, con)
    for note in ctx.notes:
        print(f"note: {note}")
    if not args.dry_run:
        ctx.state.save()
    return code


def _skill_command(args: argparse.Namespace) -> int:
    """dotsmith skill [status|install|remove] (spec 0012)."""
    action = args.names[0] if args.names else "status"
    if action not in ("status", "install", "remove") or len(args.names) > 1:
        _error("usage: dotsmith skill [status|install|remove]")
        return 2
    try:
        ctx = _context(args)
    except ConfigError as exc:
        _error(str(exc))
        return 1
    result = {"status": skill_links.status, "install": skill_links.install, "remove": skill_links.remove}[
        action
    ](ctx)
    if args.json:
        document.emit(result)
    elif action == "remove":
        print(f"removed {len(result['removed'])} skill link(s)")
    else:
        print(
            f"AI tools found: {', '.join(result['tools']) or 'none'}; skills: {', '.join(result['skills'])}"
        )
        if result["missing"] or result["stale"]:
            print(
                "not linked yet: `dotsmith skill install`"
                if result["missing"]
                else "stale links: `dotsmith skill install`"
            )
    for note in ctx.notes:
        print(f"note: {note}")
    return 0


def _save_profile(ctx: Context, args: argparse.Namespace) -> int:
    """Keep this machine's answers in your repo as a preset, so a rebuilt machine can use them."""
    name = args.names[0] if len(args.names) == 1 else ""
    if not name:
        _error("usage: dotsmith save-profile NAME")
        return 2
    try:
        path = presets.save(layout.user_presets(REPO), name, ctx.config.profile, force=args.force)
    except ConfigError as exc:
        _error(str(exc))
        return 2
    print(
        f"Saved {layout.name(REPO, path)}. Commit it with `dotsmith save`; "
        f"on another machine: --preset {name}"
    )
    return 0


def _repo_command(args: argparse.Namespace) -> int:
    """init, update, check, save, doctor (spec 0011): the user's repo, not the machine."""
    if args.command == "init" and args.private and not args.yes:
        tty = onboard.terminal()
        if tty is None:
            _error("init --private creates a private GitHub repo and pushes to it; rerun with -y to confirm")
            return 2
        if not onboard.confirm(tty, f"Create a private GitHub repo `{args.name}` and push your dotfiles?"):
            return 2
    try:
        upstream = load(_config_path(args)).upstream  # only the URL: no module checks needed
        if args.command == "split":
            return _split(args, upstream)
        if args.command == "init":
            result = repo.init(REPO, upstream=upstream, private=args.private, name=args.name)
        elif args.command == "update":
            result = repo.update(REPO)
        elif args.command == "check":
            result = repo.check(REPO)
        elif args.command == "save":
            result = _save(args)
        else:
            result = _doctor(args)
    except (repo.RepoError, ConfigError) as exc:
        _error(str(exc))
        return 1
    except KeyboardInterrupt:
        print("\ninterrupted")
        return 130
    ok = result.get("ok", True) and all(c["ok"] for c in result.get("checks", []))
    if args.json:
        document.emit(result)
    else:
        _print_repo_result(args.command, result)
    if args.command == "update" and result["merged"] and not args.json:
        print("\nWhat the update changes on this machine:")
        if (
            python.usable()
        ):  # by the new code: this process is still the old one, and may not know the new config
            config = ["--config", str(args.config)] if args.config else []
            python.start_again(["plan", *config], {UPDATED: "1"})
    return 0 if ok else 1


def _save(args: argparse.Namespace) -> dict:
    """On Omarchy, first what its menus changed (spec 0036): shown, asked about, then copied."""
    try:
        ctx = _context(args) if detect().family == "omarchy" else None
    except UnsupportedSystem:
        ctx = None
    if ctx is None:
        return repo.save(REPO, message=args.message, push=args.push)
    new = captured.unsaved(ctx)
    tty = None if args.yes or args.json else onboard.terminal()
    picked = new if args.yes else []
    if new and tty:
        print("Omarchy's menus changed:")
        for item in new:
            print(f"\n{captured.difference(item)}")
            if onboard.confirm(tty, f"Keep {item.name} in your repo?", default=True):
                picked.append(item)
        captured.decline(ctx, [i for i in new if i not in picked])
    undo = captured.take(ctx, picked)
    try:
        result = repo.save(REPO, message=args.message, push=args.push)
    except repo.RepoError:
        undo()
        raise
    ctx.state.save()
    left = [i.name for i in new if i not in picked]
    return {**result, "captured": [i.name for i in picked], "not_captured": left}


def _doctor(args: argparse.Namespace) -> dict:
    """The user's repo, then the machine; on a terminal it offers to keep large folders out of snapshots."""
    result = repo.doctor(REPO)
    tty = None if args.json else onboard.terminal()
    try:
        ctx = _context(args)
        found = machine.doctor(ctx, ask_password=tty is not None)
    except (ConfigError, UnsupportedSystem, ValueError) as exc:
        result["checks"].append({"name": "your config", "ok": False, "fix": str(exc)})
        return result
    if tty and found["large"] and not args.yes:
        try:
            changes = machine.offer(ctx, found["large"], partial(onboard.confirm, tty))
            for change in changes:
                print(f"  {change.summary}", flush=True)
                change.apply()
            if changes:
                found = machine.doctor(ctx)  # report the machine as it is now
        except (CommandError, OSError) as exc:
            raise repo.RepoError(f"{exc}\n{getattr(exc, 'output', '')}".strip()) from None
        for note in ctx.notes:
            if note.startswith("btrfs:"):
                print(f"note: {note}")
    result["checks"] += found["checks"]
    return result | {"notes": found["notes"], "large": found["large"]}


def _yours() -> str:
    """The folder with the user's files, as the user knows it."""
    if layout.is_split(REPO):
        return display(layout.own_repo(REPO), Path.home()).rstrip("/") + "/"
    return f"{layout.USER}/"


def _split(args: argparse.Namespace, upstream: str) -> int:
    """An older copy of the whole project becomes dotsmith's folder plus a repo of the user's own files."""
    problem = split.problem(REPO, upstream)
    if problem:
        raise repo.RepoError(problem)
    old = display(REPO, Path.home())
    if not args.json:
        print(
            f"{old} will hold only your own files, and dotsmith moves to "
            f"{display(paths.engine_dir(), Path.home())}.\n"
            "The folder as it is now is kept beside it, "
            "and the change is pushed to your repo as a normal commit."
        )
    if not args.yes:
        tty = onboard.terminal()
        if tty is None:
            _error("rerun with -y to confirm")
            return 2
        if not onboard.confirm(tty, "Go on?"):
            return 2
    linked = bool(State(paths.state_file()).get("links", []))
    code = 0

    def relink() -> None:  # links in $HOME and the command itself still point at the old folder
        nonlocal code
        env = {**os.environ, "PYTHONPATH": str(paths.engine_dir())}
        argv = [sys.executable, "-P", "-m", "dotsmith", "apply", "--yes", "--only", "links,hooks,dots,skill"]
        code = subprocess.call(argv, env=env, stdout=sys.stderr if args.json else None)

    result = split.split(REPO, upstream, paths.engine_dir(), *([relink] if linked else []))
    if args.json:
        document.emit(result)
    else:
        print(f"Done. Yours: {old}. The folder as it was: {result['backup']}")
        if result["push_failed"]:
            print(f"Not pushed yet: {result['push_failed']}\nWhen that is fixed: dotsmith save --push")
    return code


def _print_repo_result(command: str, result: dict) -> None:
    if command == "init":
        for path in result["created"]:
            print(f"  + {path}")
        if result["private_copy"]:
            print(f"your repo: {result['origin']}")
        else:
            print("Your changes aren't backed up yet: `dots init --private` puts your repo on GitHub.")
    elif command == "update":
        merged = result["merged"]
        now = f"dotsmith {release.installed(REPO)}"
        print(f"Updated to {now}." if merged else f"Up to date: {now}.")
        if result["older_copy"]:
            print(
                "Your repo still holds the whole project. `dotsmith split` leaves only your own files in it."
            )
    elif command == "check":
        print(f"No secrets or personal data in {_yours()}." if result["ok"] else result["findings"])
    elif command == "save":
        print(
            f"Saved {len(result['committed'])} file(s)."
            if result["committed"]
            else f"Nothing new to save in {_yours()}."
        )
        if result["pushed"]:
            print(f"Pushed to your repo with {result['login']}.")
        if result["outside_user"]:
            print("Not saved (outside user/): " + ", ".join(result["outside_user"]) + ". Use `dots edit`.")
        if result.get("not_captured"):
            print(f"Omarchy menu changes left out: {', '.join(result['not_captured'])}. `-y` keeps them all.")
    else:
        for c in result["checks"]:
            mark = "ok" if c["ok"] else "!!"
            print(f"  {mark} {c['name']}" + (f": {c['fix']}" if c["fix"] else ""))
        for note in result.get("notes", ()):
            print(f"  -- {note}")


def _hardware(args: argparse.Namespace) -> int:
    """Print what this machine is (spec 0010) and a website link pre-filled with it."""
    facts = detect()
    hw = facts.hardware
    words = rules.LABELS
    gpu = words["gpu"][hw.gpu] + (", hybrid laptop" if hw.hybrid else "")
    rows = [
        ("System", facts.pretty),
        ("CPU", words["arch"][hw.arch]),
        (
            "Machine",
            words["virt"][hw.virt] if hw.virt != "none" else ("a laptop" if hw.laptop else "a desktop"),
        ),
        ("GPU", gpu + (f" [{hw.nvidia_device}]" if hw.nvidia_device else "")),
        ("Secure Boot", "on" if hw.secure_boot else "off"),
        ("RAM", f"{hw.ram_gb} GB"),
        ("Root disk", hw.root_fs or "unknown"),
    ]
    for name, value in rows:
        print(f"{name:<12} {value}")
    try:
        site = load(_config_path(args), repo=REPO).site
    except ConfigError:
        site = ""
    if site:
        query = link_query(hw, os=link.os_name(facts))
        print(f"\nOpen the configurator with this hardware:\n  {site.rstrip('/')}/?{query}")
    return 0


def _profile(
    args: argparse.Namespace,
    config: Config,
    facts: Facts,
    path: Path,
    preset: presets.Preset | None = None,
    ref: str = "",
    settled: frozenset[str] = frozenset(),
) -> Config:
    """Make sure the config has a machine profile, asking for one on the first run. ``settled``
    names answers a setup link's page already showed: they are not asked."""
    keys = _profile_keys()
    given = {k: getattr(args, k) for k in (*keys, "skip_apps") if getattr(args, k) is not None}
    disk = _on_disk(path)
    fresh = config.profile is None or (preset is not None and not ({"profile", "preset"} & set(disk)))
    switched = ref != presets.saved(path)
    from_preset = frozenset(preset.profile) if preset else frozenset()
    own = disk.get("profile")
    answered = from_preset | (frozenset(own) if isinstance(own, dict) else frozenset())
    # Nothing of this machine's own on disk (a profile that comes from config.local.yaml, e.g.
    # config/cloud.yaml): there is no older profile.yaml to complete.
    has_own = isinstance(own, dict) or preset is not None
    missing = frozenset(keys) - answered if has_own and not fresh else frozenset()
    if missing and args.command in _ONBOARDING and not given and not switched:
        # profile.yaml predates a question: ask just that one, keep the other answers.
        tty = _tty(args)
        profile = onboard.onboard(config, facts, given={}, tty=tty, only=missing, answered=answered)
        if tty is None:
            # Nobody to ask (CI, no terminal, -y): use the defaults for this run only, so
            # the question is still asked the next time a terminal is attached.
            answers = ", ".join(f"{k}: {getattr(profile, k)}" for k in sorted(missing))
            print(f"note: {path.name} has no answer for {answers} (default, not saved); ./install.sh setup")
        else:
            onboard.save(path, profile, config.user, preset, ref)
        return replace(config, profile=profile)
    if not (fresh or given or switched or args.command == "setup"):
        return config
    if fresh and args.command in (
        "status",
        "ssh",
        "doctor",
        "save",
        "after-update",
    ):  # read-only for the profile: the questions stay unasked
        if args.command == "status":
            print(f"note: no {path.name} yet; showing detected defaults (./install.sh setup to choose)")
        return replace(
            config, profile=onboard.onboard(config, facts, given=given, tty=None, answered=answered)
        )
    asking = args.command == "setup" or (fresh and args.command in _ONBOARDING)
    tty = _tty(args) if asking else None
    if tty and preset:
        print(f"Preset {preset.name}: {preset.about}\nIts answers are not asked again.\n")
    elif tty and settled:
        print("What you chose on the website is not asked again.\n")
    profile = onboard.onboard(
        config, facts, given=given, tty=tty, answered=answered, skip=from_preset | settled
    )
    # Identity is asked with the other questions; a flags-only change keeps what is saved.
    user = onboard.identity(config, tty, onboard.git_identity()) if asking else config.user
    if tty and preset and not given and onboard.confirm_changes(tty):
        again = replace(config, profile=profile)
        profile = onboard.onboard(again, facts, given={}, tty=tty, answered=frozenset(keys))
    onboard.save(path, profile, user, preset, ref)
    if tty is None and fresh and not preset:
        print(f"note: wrote {path.name} from detected defaults; edit it or run ./install.sh setup")
    return replace(config, profile=profile, user=user)


def _profile_keys() -> list[str]:
    """The profile answers that are questions (skip_apps is only ever set by a flag)."""
    return [f.name for f in fields(Profile) if f.name != "skip_apps"]


def _unanswered(path: Path, keys: list[str]) -> frozenset[str]:
    """Profile answers that ``path`` doesn't contain yet."""
    try:
        saved = (yaml.safe_load(path.read_text()) or {}).get("profile") or {}
    except (OSError, yaml.YAMLError, AttributeError):
        return frozenset()
    return frozenset(k for k in keys if k not in saved)


def _select(args: argparse.Namespace) -> list[Task]:
    known = [t.name for t in TASKS]
    for name in (*args.only, *args.skip, *args.rerun):
        if name not in known:
            raise ConfigError(f"unknown task {name!r} (tasks: {', '.join(known)})")
    tasks = [t for t in TASKS if (not args.only or t.name in args.only) and t.name not in args.skip]
    if args.no_once:
        tasks = [t for t in tasks if not t.once or t.name in args.rerun]
    if args.once_only:
        tasks = [t for t in tasks if t.once]
    return tasks


NEXT_STEPS = """
Your machine is ready. Open a new terminal, then:
  dots status        what is set up, and what is pending
  dots add <app>     add an app to your setup
  dots edit <file>   change a config file
  dots save --push   back your changes up to your repo
  dots update        get the newest improvements"""


RESUMED = "DOTSMITH_RESUMED"  # set for the process that carries on after Python was replaced


def run(ctx: Context, args: argparse.Namespace, tasks: list[Task]) -> int:
    """Run the command. One that changes the machine shows its plan and asks first (spec 0021);
    --yes shows the plan and goes on. Exit 2: not confirmed, nothing changed."""
    if args.command not in ("apply", "upgrade"):
        code = Runner(ctx, args).run(tasks)
        _remind(ctx, args, code)
        return code
    first = not ctx.state.path.exists()
    resumed = os.environ.pop(RESUMED, "")  # the second half of a run that was already agreed to
    if resumed and args.yes:
        first = resumed == "first"
    elif not (args.json and args.yes):
        if not args.yes and (answers := onboard.terminal()):
            ctx.ask = partial(onboard.confirm, answers)
        kept = list(ctx.notes)
        preview = Runner(ctx, args, preview=True)
        code = preview.run(tasks)
        if code:
            return code
        if any(preview.out.counts.values()) and not args.yes:
            tty = None if args.json else onboard.terminal()
            if tty is None:
                _error("nothing was changed: rerun with --yes to apply these changes")
                return 2
            print()
            if not onboard.confirm(tty, "Apply these changes?"):
                print("Nothing was changed.")
                return 2
        if not any(preview.out.counts.values()):
            if args.json:
                return 0
            args.quiet = True  # the preview already said there is nothing to do
        ctx.notes[:] = kept  # planning again says them again
    code = Runner(ctx, args, first=first).run(tasks)
    if args.json:
        return code
    if code:
        print(f"Fix the error above, then run `dotsmith {args.command}` again: it carries on from there.")
    elif first:
        print(NEXT_STEPS)
    else:
        _remind(ctx, args, code)
    return code


def _remind(ctx: Context, args: argparse.Namespace, code: int) -> None:
    """The weekly line (spec 0036), only for a person who is looking."""
    if code == 0 and not args.json and sys.stdout.isatty():
        for line in machine.reminder(ctx):
            print(f"reminder: {line} (`reminders: false` turns this off)")


class Runner:
    def __init__(
        self, ctx: Context, args: argparse.Namespace, *, preview: bool = False, first: bool = False
    ) -> None:
        self.ctx = ctx
        self.args = args
        self.first = first
        self.python = python.stamp()
        self.command = args.command
        self.rerun = set(args.rerun)
        self.applying = self.command in ("apply", "upgrade") and not preview
        self.quiet = getattr(args, "quiet", False)
        self._current: Change | None = None
        if self.command == "upgrade":
            self.rerun.add("upgrade")  # the one-time system full-upgrade task
        self.out = Output(json_mode=getattr(args, "json", False), emit=document.emit)
        self.lines: list[dict[str, str]] = []  # `status --json`
        self.color = self.out.color

    def run(self, tasks: list[Task]) -> int:
        ctx = self.ctx
        shells = ", ".join(
            f"{s} (default)" if s == ctx.config.shells.default else s for s in ctx.config.shells.install
        )
        self._say(self._paint("1", f"dotfiles {self.command}") + f"  {ctx.facts.pretty} · {shells}")
        if ctx.config.profile:
            p = ctx.config.profile
            extras = [*p.personas, *(name for name in ("gpu", "docker", "heavy") if getattr(p, name))]
            if p.harden != "none":
                extras.append("harden" if p.harden == "standard" else "harden:aggressive")
            if p.cinnamon and ctx.facts.distro_id == "linuxmint":
                extras.append("cinnamon")
            if p.gnome and ctx.config.gnome.enabled and shutil.which("gnome-shell"):
                extras.append("gnome")
            if p.wm != "none":
                extras.append(p.wm)
            self._say(
                self._paint("2", f"  profile: {p.role}{''.join(f' +{e}' for e in extras)} (profile.yaml)")
            )

        changed = unchanged = 0
        for at, task in enumerate(tasks):
            if not active(task, ctx):
                if self.command == "status":
                    self._line("-", task.name, "disabled")
                continue
            try:
                did_change = self._run_task(task)
            except BrokenPipeError:
                raise  # nobody is reading the output: not a task failure
            except (
                Exception
            ) as exc:  # one step's failure, even a bug, ends in a message, never in a traceback
                detail = f"{exc}\n{getattr(exc, 'output', '')}"
                if not isinstance(exc, (CommandError, OSError)):  # those two are the network and the system
                    detail = f"{type(exc).__name__}: {exc}\nDetails for a bug report: {self._keep(exc)}"
                self.out.failed(task.name, self._current or Change("plan", lambda: None), detail)
                ctx.state.save()
                self._finish_notes()
                self.out.finish(applying=self.applying, failed=True)
                return 1
            changed += did_change
            unchanged += not did_change
            if self.applying and not self.out.json and python.stamp() != self.python:
                return self._start_again(tasks[at + 1 :])

        if self.applying:
            ctx.state.save()
        if self.command == "status":
            if self.out.json:
                document.emit({"tasks": self.lines, "pending": changed, "up_to_date": unchanged})
            print(f"Status: {changed} with pending changes, {unchanged} up to date.")
            return 0
        if self.quiet and not any(self.out.counts.values()):
            return 0
        self._finish_notes()
        self.out.finish(applying=self.applying)
        return 0

    def _keep(self, exc: Exception) -> str:
        path = self.ctx.state.path.with_name("last-error.txt")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(traceback.format_exception(exc)))
        return display(path, self.ctx.home)

    def _start_again(self, left: list[Task]) -> int:
        """That task replaced the Python this runs on: do the rest in a new process."""
        self.ctx.state.save()
        self._finish_notes()
        if not left:
            self.out.finish(applying=True)
            return 0
        if not python.usable():
            self._say("\nThe system's Python was replaced by a new version, so dotsmith has to start again.")
            return 1
        self._say("\nPython itself was updated. Starting again on the new one, to do the rest.\n")
        args = [self.command, "--yes", "--only", ",".join(t.name for t in left)]
        if rerun := [t.name for t in left if t.name in self.rerun]:
            args += ["--rerun", ",".join(rerun)]
        if config := getattr(self.args, "config", None):
            args += ["--config", str(config)]
        if system.verbose:
            args.append("--verbose")
        python.start_again(args, {RESUMED: "first" if self.first else "again"})
        return 0  # not reached: this process was replaced

    def _finish_notes(self) -> None:
        notes = self.ctx.notes
        self.out.skipped([n for n in notes if n.startswith("skipped ")])
        for note in notes:
            if not note.startswith("skipped "):
                self.out.note(note)

    def _say(self, text: str) -> None:
        if not self.out.json and not self.quiet:
            print(text, flush=True)

    def _run_task(self, task: Task) -> bool:
        """Plan (and when applying, execute) one task. Returns True if it had changes."""
        ctx = self.ctx
        print_id = fingerprint(task.fingerprint(ctx))
        record = ctx.state.once_record(task.name) if task.once else None
        if record and record["fingerprint"] == print_id and task.name not in self.rerun:
            if self.command == "status":
                self._line("=", task.name, f"done {record['at'][:10]} (one-time; --rerun {task.name})")
            return False

        changes = task.plan(ctx)
        if self.command == "upgrade":
            changes = [*changes, *task.upgrade(ctx)]
        if self.command == "status":
            self._line("+" if changes else "=", task.name, f"{len(changes)} pending" if changes else "ok")
        elif changes and not self.applying:
            self.out.plan_task(task.name, changes)
        elif changes:
            for change in changes:
                self._current = change
                self.out.start(task.name, change)
                change.apply()
                self.out.done(task.name, change)
            self._current = None

        if self.applying:
            task.commit(ctx)
            if task.once:
                ctx.state.mark_once(task.name, print_id)
            ctx.state.save()
        return bool(changes)

    def _line(self, mark: str, name: str, detail: str) -> None:
        status = {"=": "ok", "+": "pending", "-": "disabled"}[mark]
        self.lines.append({"task": name, "status": status, "detail": detail})
        color = {"=": "2", "+": "32", "-": "2"}[mark]
        print(f"  {self._paint(color, mark)} {name:<9} {self._paint('2', detail)}".rstrip(), flush=True)

    def _paint(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.color and text else text


def _error(message: str) -> None:
    document.error(message)
    print(f"error: {message}", file=sys.stderr)
