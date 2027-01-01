"""Load ``config.yaml`` (plus an optional local overlay) into typed, immutable objects.

Validation happens entirely up front: an unknown key, a wrong type or an inconsistent
value stops the run with a precise message before anything on the system changes.
"""

from __future__ import annotations

import re
import types
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, fields, is_dataclass, replace
from pathlib import Path
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

import yaml

from dotsmith.host import layout
from dotsmith.host.system import PACKAGE_MANAGERS

from . import rules

Shell = Literal["fish", "zsh", "bash"]

# Modules under home/ that are enabled implicitly by `shells.install`.
SHELL_MODULES = frozenset({"fish", "zsh", "bash", "shell"})

_ALIAS_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_REPO_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")

# Conditions an app's `when` may list; each one is a profile answer (see Profile).
# `persona` holds for an app that one of the machine's selected personas lists.
Condition = Literal["desktop", "server", "heavy", "docker", "gpu", "persona"]
Family = Literal["debian", "fedora", "omarchy"]  # package-manager families: apt, dnf and pacman
WindowManager = Literal["none", "sway"]  # spec 0016
KeySource = Literal["ask", "existing", "generate"]  # spec 0017
HardenLevel = Literal["none", "standard", "aggressive"]  # not "off": YAML reads that as false
HardenSection = Literal[
    "debloat", "telemetry", "services", "firewall", "kernel", "updates", "desktop", "cleanup"
]
CUDA_PATH = "/usr/local/cuda/bin"
_SWAP_SIZE = re.compile(r"^(auto|[1-9][0-9]*G)$")


class ConfigError(Exception):
    """A problem in the user's configuration."""


@dataclass(frozen=True)
class User:
    """Git identity. Personal, so it is never in config.yaml: onboarding asks for it and
    saves it in this machine's profile.yaml."""

    name: str = ""
    email: str = ""


@dataclass(frozen=True)
class Shells:
    default: Shell = "bash"
    install: tuple[Shell, ...] = ("bash",)


@dataclass(frozen=True)
class AptRepo:
    key: str
    url: str
    suite: str = "{codename}"
    components: str = "main"
    packages: tuple[str, ...] = ()


@dataclass(frozen=True)
class DnfRepo:
    """A vendor's dnf repository, written to /etc/yum.repos.d/<name>.repo."""

    key: str  # URL of the repository's GPG key
    url: str  # baseurl; may use {version}, {arch} and {rpm_arch}
    packages: tuple[str, ...] = ()
    gpgcheck: bool = True  # packages are signed
    repo_gpgcheck: bool = False  # the repository metadata is signed


@dataclass(frozen=True)
class Named:
    """A package whose name differs between families. Leaving a family out is reported as a
    gap; an empty name says the package is deliberately not wanted there."""

    apt: str | None = None
    dnf: str | None = None
    pacman: str | None = None


Package = str | Named  # a plain name is the same on every family


@dataclass(frozen=True)
class MaskRule:
    pattern: str
    replace: str = "****"


@dataclass(frozen=True)
class Docker:
    enabled: bool = False
    sudoless: bool = False  # Omarchy only: join the `docker` group (root-equivalent); others always do


@dataclass(frozen=True)
class Nvidia:
    enabled: bool | Literal["auto"] = "auto"
    # auto: open for GPUs that support it, the proprietary legacy branch for older ones (spec 0010)
    flavor: Literal["auto", "open", "proprietary"] = "auto"
    container_toolkit: bool = False
    cuda: bool = False
    legacy: dict[str, tuple[str, ...]] = field(default_factory=dict)  # apt/dnf: the first available is used
    hybrid_packages: tuple[str, ...] = ()  # laptops whose display runs on the integrated GPU


@dataclass(frozen=True)
class Profile:
    """Per-machine answers from onboarding, saved in profile.yaml (gitignored)."""

    role: Literal["desktop", "server"] = "desktop"
    gpu: bool = True  # NVIDIA driver + CUDA, only when such a GPU is present
    docker: bool = True
    heavy: bool = True  # apps marked `when: [heavy]`
    harden: HardenLevel = "none"  # dotsmith/scripts/mint/harden.sh; only asked on Linux Mint
    cinnamon: bool = False  # apply config/desktop/cinnamon/; only asked on a Mint Cinnamon desktop
    gnome: bool = False  # GNOME defaults (spec 0028); only asked on a GNOME desktop
    wm: WindowManager = "none"  # tiling window manager to set up beside the desktop (spec 0016)
    personas: tuple[str, ...] = ()  # names from `personas`: what this machine is used for
    skip_apps: tuple[str, ...] = ()  # names from `apps` this machine doesn't want (not asked)
    ai_skill: bool = True  # link the dotsmith skill into the AI tools found (spec 0012)
    bundles: tuple[str, ...] = ("essentials", "developer")  # names from `bundles` (spec 0013)
    add_apps: tuple[str, ...] = ()  # apps from `apps` wanted on top of the bundles


@dataclass(frozen=True)
class Deb:
    package: str  # installed package name, used to check whether it is there
    url: dict[str, str] = field(default_factory=dict)  # dpkg arch -> download URL


@dataclass(frozen=True)
class Rpm:
    package: str  # installed package name, used to check whether it is there
    url: dict[str, str] = field(default_factory=dict)  # architecture (amd64, arm64) -> download URL


@dataclass(frozen=True)
class Script:
    command: str  # skip the script when this command is already on PATH
    url: str
    apt: str = ""  # distro package to install instead on releases whose archive has it
    dnf: str = ""  # the same on Fedora
    only: tuple[Family, ...] = ()  # families the script suits; empty means all

    def suits(self, family: str) -> bool:
        return not self.only or family in self.only


@dataclass(frozen=True)
class Rule:
    """When an option fits a machine (spec 0010). Apps and personas carry the same fields."""

    # Compatibility rules (spec 0010; dotsmith/core/rules.py): facts it requires, options it needs
    # switched on, options it can't run with, and soft minimums such as RAM.
    requires: dict[str, tuple[str, ...]] = field(default_factory=dict)
    needs: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()
    warns: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Persona:
    """A named toolset for one kind of work (e.g. Node.js development). A machine's
    profile selects any number of them; `resolve` adds their parts to the base config."""

    about: str = ""  # one line, shown in the onboarding question
    docker: bool = False  # needs Docker: selecting the persona installs it
    packages: tuple[Package, ...] = ()  # packages from the distro archive
    tools: dict[str, str] = field(default_factory=dict)  # mise tools
    apps: tuple[str, ...] = ()  # names from `apps` whose `when` lists `persona`
    modules: tuple[str, ...] = ()  # config/modules/<module>/ to link
    aliases: dict[str, str] = field(default_factory=dict)
    # Compatibility rules (spec 0010; dotsmith/core/rules.py): facts it requires, options it needs
    # switched on, options it can't run with, and soft minimums such as RAM.
    requires: dict[str, tuple[str, ...]] = field(default_factory=dict)
    needs: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()
    warns: dict[str, int] = field(default_factory=dict)

    @property
    def rule(self) -> Rule:
        return Rule(self.requires, self.needs, self.conflicts, self.warns)


@dataclass(frozen=True)
class App:
    """One installable application. Every source given is used, so an app can pair
    an apt package with a flatpak (e.g. podman + Podman Desktop). The apt, dnf and
    download sources belong to one family each; flatpak, script and mise work on both.
    Omarchy gets a single source (`for_omarchy`)."""

    about: str = ""  # one line, shown by the web configurator
    category: str = ""  # an id from `categories` (spec 0013)
    when: tuple[Condition, ...] = ()
    only: tuple[Family, ...] = ()  # families that get it on purpose; empty means all
    apt: tuple[str, ...] = ()
    apt_repo: AptRepo | None = None
    dnf: tuple[str, ...] = ()
    dnf_repo: DnfRepo | None = None
    pacman: tuple[str, ...] = ()
    aur: tuple[str, ...] = ()  # used only when `omarchy.sources` allows it
    omarchy: tuple[str, ...] = ()  # one Omarchy setup command, run once after the packages
    flatpak: str = ""
    deb: Deb | None = None
    rpm: Rpm | None = None
    script: Script | None = None
    mise: dict[str, str] = field(default_factory=dict)
    seed: str = ""  # a folder under seed/ copied into $HOME when this app is installed
    # Compatibility rules (spec 0010; dotsmith/core/rules.py): facts it requires, options it needs
    # switched on, options it can't run with, and soft minimums such as RAM.
    requires: dict[str, tuple[str, ...]] = field(default_factory=dict)
    needs: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()
    warns: dict[str, int] = field(default_factory=dict)

    @property
    def rule(self) -> Rule:
        return Rule(self.requires, self.needs, self.conflicts, self.warns)

    def installable_on(self, family: str) -> bool:
        """True when some source of this app works on ``family``."""
        if family == "omarchy":
            return bool(self.pacman or self.mise or (self.script and self.script.suits(family)))
        shared = bool(self.flatpak or self.mise or (self.script and self.script.suits(family)))
        native = (
            self.dnf or self.dnf_repo or self.rpm
            if family == "fedora"
            else self.apt or self.apt_repo or self.deb
        )
        return shared or bool(native)

    def for_omarchy(self, allowed: str | None) -> App:
        """This app with the one source it gets on Omarchy: pacman, else what the user allowed
        (``aur`` or ``flatpak``), else mise, else the vendor's script."""
        only: dict[str, Any] = {}
        if self.pacman:
            only = {"pacman": self.pacman}
        elif allowed:
            only = {allowed: getattr(self, allowed)}
        elif self.mise:
            only = {"mise": self.mise}
        elif self.script and self.script.suits("omarchy"):
            only = {"script": self.script}
        blank = App()
        native = ("apt", "apt_repo", "deb", "dnf", "dnf_repo", "rpm", "pacman", "aur")
        sources = (*native, "flatpak", "mise", "script")
        return replace(self, **({s: getattr(blank, s) for s in sources} | only))


@dataclass(frozen=True)
class Cinnamon:
    """Linux Mint Cinnamon look and feel; only used on a desktop running Mint + Cinnamon."""

    enabled: bool = False
    applets: tuple[str, ...] = ()  # Spices applet UUIDs
    themes: tuple[str, ...] = ()  # Spices theme names
    packages: tuple[str, ...] = ()  # icon/cursor themes and applet dependencies


@dataclass(frozen=True)
class ThemeSource:
    """A GitHub project that themes come from, at a fixed commit (spec 0031)."""

    repo: str
    commit: str
    into: Literal["themes", "icons"]
    run: tuple[tuple[str, ...], ...] = ()  # arguments for its install.sh, once each
    unpack: tuple[str, ...] = ()  # archives in it that hold finished themes
    copy: dict[str, str] = field(default_factory=dict)  # a folder in it -> the theme's name


@dataclass(frozen=True)
class LookSide:
    theme: str
    icons: str
    cursor: str
    shell: str = ""  # empty: the same as theme


@dataclass(frozen=True)
class Look:
    """Matching themes that `dotsmith look` switches to together."""

    about: str
    dark: LookSide
    light: LookSide


@dataclass(frozen=True)
class Gnome:
    """Defaults for a GNOME desktop (spec 0028); settings are in config/desktop/gnome/."""

    enabled: bool = False
    extensions: dict[str, tuple[str, ...]] = field(default_factory=dict)  # UUID -> UUIDs that replace it
    optional_extensions: tuple[str, ...] = ()  # UUIDs the user asks for in their own config
    packages: tuple[Package, ...] = ()
    themes: tuple[Package, ...] = ()  # installed where the distribution has them
    sources: dict[str, ThemeSource] = field(default_factory=dict)
    looks: dict[str, Look] = field(default_factory=dict)


@dataclass(frozen=True)
class Sway:
    """The sway tiling window manager (spec 0016); used when the profile's `wm` is sway."""

    enabled: bool = False
    packages: tuple[Package, ...] = ()  # sway itself, its bar, launcher, lock and notifier


@dataclass(frozen=True)
class Harden:
    """Linux Mint debloat and hardening; the profile's `harden` answer turns it on."""

    skip: tuple[HardenSection, ...] = ()


@dataclass(frozen=True)
class Ssh:
    """How `dotsmith ssh` and the `ssh` task get a key (spec 0017)."""

    key_source: KeySource = "ask"  # ask: prompt; existing: install the user's own; generate: make a new one
    key_name: str = "id_ed25519"  # the file under ~/.ssh
    comment: str = ""  # the key's comment; empty: the git email, else user@dotfiles
    deprecated: bool = False  # set by load() when the old `generate_key` was used; never in a file


@dataclass(frozen=True)
class Swap:
    """A swap file for machines that have no swap at all (small cloud VMs)."""

    enabled: bool = False
    size: str = "auto"  # auto (from RAM) or e.g. "4G"


@dataclass(frozen=True)
class Keep:
    """How many snapshots of each kind to keep; 0 turns that kind off."""

    hourly: int = 0
    daily: int = 0
    weekly: int = 0
    monthly: int = 0
    boot: int = 0  # Timeshift only


@dataclass(frozen=True)
class Exclude:
    """Services to handle while a folder's existing data moves into its own subvolume."""

    stop: tuple[str, ...] = ()  # stopped before the move, started after (if they were running)
    restart: tuple[str, ...] = ()  # restarted after the move (if they were running)


@dataclass(frozen=True)
class Snapshots:
    """System snapshots (Timeshift or Snapper) and the folders they leave out."""

    keep: Keep = field(default_factory=Keep)
    exclude: dict[str, Exclude] = field(default_factory=dict)


@dataclass(frozen=True)
class Btrfs:
    balance: bool = False  # monthly balance timer, plus one balance when much space is stuck


@dataclass(frozen=True)
class Bundle:
    """A ready-made set of apps (spec 0013)."""

    about: str = ""
    apps: tuple[str, ...] = ()


@dataclass(frozen=True)
class AiTool:
    """An AI assistant that reads Agent Skills (spec 0012): how to spot it, where its skills go."""

    about: str = ""
    commands: tuple[str, ...] = ()  # found when one is on PATH...
    dirs: tuple[str, ...] = ()  # ...or one of these exists (~ is $HOME)
    skills: str = ""  # the folder it reads skills from


@dataclass(frozen=True)
class SkillSettings:
    skip: tuple[str, ...] = ()  # tools from `ai_tools` that get no skill on this machine


@dataclass(frozen=True)
class Remove:
    """What Omarchy preinstalls and this machine doesn't want (spec 0034). Each item goes once."""

    packages: tuple[str, ...] = ()
    web_apps: tuple[str, ...] = ()  # by name: "all" would take the user's own too
    kept: str = ""  # a file naming web apps the user asked Omarchy for; those stay
    mark: str = ""  # a file Omarchy's own "remove preinstalls" leaves, so its keys follow


@dataclass(frozen=True)
class CapturedName:
    get: tuple[str, ...]  # prints the current value
    set: tuple[str, ...]  # sets it: the value is added at the end


@dataclass(frozen=True)
class Capture:
    """What Omarchy's menus write, which `dotsmith save` keeps (spec 0036)."""

    files: tuple[str, ...] = ()  # below $HOME; `*` matches names
    skip: tuple[str, ...] = ()  # of those, what apps install themselves
    ask: tuple[str, ...] = ()  # of those, never restored on another machine without asking
    names: dict[str, CapturedName] = field(default_factory=dict)  # kept by name, e.g. the theme


@dataclass(frozen=True)
class Doctor:
    large_gb: int = 5  # folders in the system snapshots from this size on are reported
    never: tuple[str, ...] = ("/", "/var", "/var/lib", "/var/cache", "/home", "/root")
    # Nor anything inside these: a restored snapshot would no longer match the installed packages.
    system: tuple[str, ...] = (
        *("/boot", "/dev", "/efi", "/etc", "/opt", "/proc", "/run", "/sys", "/usr"),
        *("/var/lib/dpkg", "/var/lib/pacman", "/var/lib/rpm", "/var/lib/systemd"),
    )


@dataclass(frozen=True)
class AiInstructions:
    """One line for the AI assistants' global instructions (spec 0036); an empty text removes it."""

    text: str = ""
    file: str = ""


@dataclass(frozen=True)
class Overlay:
    """How dotsmith's settings for one program sit beside Omarchy's own file (spec 0035). Paths are
    relative to $HOME."""

    files: dict[str, str] = field(default_factory=dict)  # module file -> where it goes; "": Omarchy's is kept
    into: str = ""  # Omarchy's file that gets the block
    block: str = ""  # what loads our file; must be harmless when that is missing or broken
    comment: str = "#"  # starts a comment in that file
    needs: str = ""  # the block is only added when a module provides this file (default: one of `files`)
    create: bool = False  # the file may be absent (e.g. ~/.gitconfig)
    first: bool = False  # the block goes on top, so the rest of the file wins
    env: dict[str, tuple[str, ...]] = field(default_factory=dict)  # variable -> files it lists, if they exist


DefaultKind = Literal["agent", "browser", "terminal", "editor"]


@dataclass(frozen=True)
class Omarchy:
    """Only read on Omarchy; the values are in config/omarchy/config.yaml."""

    remove: Remove = field(default_factory=Remove)
    keep: tuple[str, ...] = ()  # packages that must stay, also when Omarchy stops shipping them
    defaults: dict[DefaultKind, str] = field(default_factory=dict)
    programs: dict[str, str] = field(default_factory=dict)  # a default -> its program, when named differently
    sources: dict[str, Literal["aur", "flatpak"]] = field(default_factory=dict)  # app -> source allowed
    modules: tuple[str, ...] = ()  # folders in config/omarchy/modules/ that only Omarchy gets
    overlays: dict[str, Overlay] = field(default_factory=dict)
    shipped: dict[str, str] = field(
        default_factory=dict
    )  # folder of Omarchy's defaults -> its place in $HOME
    capture: Capture = field(default_factory=Capture)
    aliases: str = ""  # Omarchy's own shell aliases, for `doctor`
    relies_on: tuple[str, ...] = ()  # paths in Omarchy's source that must exist (tools/omarchy_check.py)


@dataclass(frozen=True)
class Config:
    user: User = field(default_factory=User)
    shells: Shells = field(default_factory=Shells)
    prompt: Literal["starship", "builtin"] = "starship"
    modules: tuple[str, ...] = ()
    seeds: tuple[str, ...] = ()  # folders under seed/: copied into $HOME where the file is absent
    packages: tuple[Package, ...] = ()
    apt_repos: dict[str, AptRepo] = field(default_factory=dict)
    dnf_repos: dict[str, DnfRepo] = field(default_factory=dict)
    tools: dict[str, str] = field(default_factory=dict)
    fonts: tuple[str, ...] = ()
    aliases: dict[str, str] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)
    path: tuple[str, ...] = ()
    mask: tuple[MaskRule, ...] = ()
    upgrade: bool = True
    docker: Docker = field(default_factory=Docker)
    nvidia: Nvidia = field(default_factory=Nvidia)
    ssh: Ssh = field(default_factory=Ssh)
    swap: Swap = field(default_factory=Swap)
    snapshots: Snapshots = field(default_factory=Snapshots)
    btrfs: Btrfs = field(default_factory=Btrfs)
    cinnamon: Cinnamon = field(default_factory=Cinnamon)
    gnome: Gnome = field(default_factory=Gnome)
    sway: Sway = field(default_factory=Sway)
    omarchy: Omarchy = field(default_factory=Omarchy)
    skip_tasks: tuple[str, ...] = ()  # tasks that never run here
    harden: Harden = field(default_factory=Harden)
    sudo_nopasswd: bool = False
    pre_commit: bool = True
    blocked_words: tuple[str, ...] = ()
    apps: dict[str, App] = field(default_factory=dict)
    personas: dict[str, Persona] = field(default_factory=dict)
    rules: dict[str, Rule] = field(default_factory=dict)  # built-in options (rules.BUILTIN_OPTIONS)
    upstream: str = ""  # the shared repo a user's ~/.dotfiles merges updates from (`dots update`)
    dots_command: bool = False  # install `dots` from this repo with uv (spec 0011)
    ai_tools: dict[str, AiTool] = field(default_factory=dict)  # spec 0012
    categories: dict[str, str] = field(default_factory=dict)  # id -> label (spec 0013)
    bundles: dict[str, Bundle] = field(default_factory=dict)
    skill: SkillSettings = field(default_factory=SkillSettings)
    ai_instructions: AiInstructions = field(default_factory=AiInstructions)
    doctor: Doctor = field(default_factory=Doctor)
    reminders: bool = True  # at most one a week (spec 0036)
    updates: Literal["ask", "auto", "never"] = "ask"  # a newer dotsmith (spec 0027)
    site: str = ""  # the configurator website, for links such as `./install.sh hardware`
    profile: Profile | None = None
    preset: str = ""  # name of the preset layered in (set by load(), never in a file)

    @property
    def enabled_modules(self) -> tuple[str, ...]:
        """Every home/ module to link: the shells, the shared `shell` module, then `modules`."""
        return (*self.shells.install, "shell", *self.modules)


def load(
    base: Path,
    overlay: Path | None = None,
    *,
    repo: Path | None = None,
    profile: Path | None = None,
    preset: Any = None,
    family: str = "",
) -> Config:
    """Read ``base``, deep-merge ``preset``, ``profile`` and then ``overlay``, and validate
    the result. Later layers win: the base < preset < the user's layer (``config.yaml`` in the
    repo's ``user/``) < profile.yaml < the overlay. With ``family``, what differs on that family
    (spec 0034) comes right after the base, and the user's own right after their layer.

    ``preset`` is a ``presets.Preset`` (its ``overlay`` and ``profile`` are merged in).
    ``repo`` is the repo root; when given, the user's layer is read from it and module and seed
    names are checked against its folders.
    """
    data = _read(base)
    sources = [base.name]

    def add_layer(path: Path) -> None:
        nonlocal data
        if path.exists():
            data = merge(data, _read(path))
            sources.append(layout.name(repo, path) if repo is not None else path.name)

    if repo is not None and family:
        add_layer(layout.family_config(repo, family))
    if preset is not None:
        layer = dict(preset.overlay)
        if preset.profile:
            layer["profile"] = dict(preset.profile)
        data = merge(data, layer)
        sources.append(f"preset {preset.name}")
    if repo is not None:  # the user's own layer (spec 0011)
        add_layer(layout.user_config(repo))
        if family:
            add_layer(layout.user_family_config(repo, family))
    for extra in (profile, overlay):
        if extra is not None and extra.exists():
            layer = _read(extra)
            if extra is profile:
                layer.pop("preset", None)  # which preset: the CLI reads it, it isn't config
            data = merge(data, layer)
            sources.append(extra.name)
    legacy = _migrate_ssh(data)
    try:
        config = _convert(Config, data, "")
        if legacy:
            config = replace(config, ssh=replace(config.ssh, deprecated=True))
        _check(config, repo)
        if preset is not None:
            _check_preset_answers(preset, config)
    except ConfigError as exc:
        raise ConfigError(f"{' + '.join(sources)}: {exc}") from None
    return replace(config, preset=preset.name) if preset is not None else config


def _check_preset_answers(preset: Any, config: Config) -> None:
    """The personas and apps a preset's profile names must exist (the preset's own values)."""
    for name in preset.profile.get("personas", ()):
        if name not in config.personas:
            raise ConfigError(
                f"preset {preset.name}: no such persona {name!r} (available: {', '.join(config.personas)})"
            )
    for name in preset.profile.get("skip_apps", ()):
        if name not in config.apps:
            raise ConfigError(
                f"preset {preset.name}: no such app {name!r} (available: {', '.join(config.apps)})"
            )


def names_for(packages: Iterable[Package], family: str) -> list[str]:
    """The package names ``family`` uses; a package it has no name for is left out."""
    attr = PACKAGE_MANAGERS[family]
    return [name for p in packages if (name := p if isinstance(p, str) else getattr(p, attr))]


def _selected(config: Config, nvidia_gpu: bool):
    """What the profile allows, before the family is considered: (profile, gpu, personas,
    docker, holds, apps)."""
    profile = config.profile or Profile()
    gpu = profile.gpu and nvidia_gpu and config.nvidia.enabled is not False
    personas = [config.personas[name] for name in profile.personas]
    docker = config.docker.enabled and (profile.docker or any(p.docker for p in personas))
    listed = {name for p in personas for name in p.apps}
    holds = {
        "desktop": profile.role == "desktop",
        "server": profile.role == "server",
        "heavy": profile.heavy,
        "docker": docker,
        "gpu": gpu,
    }
    # Spec 0013: what the machine asked for (its bundles, its personas' apps, apps added by
    # name), minus what it skips; each app still only where its `when` holds.
    # A config without bundles (a fork's own, or a test's) keeps the older rule: every app.
    bundled = {a for b in profile.bundles if b in config.bundles for a in config.bundles[b].apps}
    chosen = bundled | listed | set(profile.add_apps) if config.bundles else set(config.apps)
    apps = {
        name: app
        for name, app in config.apps.items()
        if name in chosen
        and name not in profile.skip_apps
        and all(name in listed if c == "persona" else holds[c] for c in app.when)
    }
    return profile, gpu, personas, docker, holds, apps


def apply_rules(config: Config, facts: Mapping[str, str]) -> tuple[Config, list[str]]:
    """Fit the config to this machine (spec 0010): drop the apps, personas and built-in
    options whose rules its facts rule out, switch on what a kept app needs, and return one
    note per change. Only options the machine asked for get a note."""
    profile = config.profile or Profile()
    ctx = {**facts, "role": profile.role}
    _, _, _, docker_on, _, selected = _selected(config, facts.get("gpu", "").startswith("nvidia"))
    nvidia_on = profile.gpu and config.nvidia.enabled is not False
    wanted = {
        "docker": docker_on,
        "nvidia": nvidia_on,
        "cuda": nvidia_on and config.nvidia.cuda,
        "container_toolkit": nvidia_on and config.nvidia.container_toolkit and docker_on,
        "harden": profile.harden != "none",
        "cinnamon": profile.cinnamon and config.cinnamon.enabled,
    }
    on = {name for name, want in wanted.items() if want} | set(selected) | set(profile.personas)
    notes: list[str] = []
    blocked = set()
    for name in rules.BUILTIN_OPTIONS:
        reasons = rules.check(config.rules[name], ctx, on) if name in config.rules else []
        if reasons:
            blocked.add(name)
            if wanted[name]:
                notes.append(f"skipped {name}: {'; '.join(reasons)}")
    if not config.docker.enabled:
        blocked.add("docker")  # vetoed in config: nothing may switch it on
    on -= blocked
    switched: set[str] = set()
    apps = {}
    for name, app in config.apps.items():
        reasons = rules.check(app.rule, ctx, on)
        for need in rules.switch_on(app.rule, on | switched):
            if need in blocked or need not in ("docker",):
                reasons.append(f"needs {need}, which this machine can't run")
            elif name in selected:
                switched.add(need)
                notes.append(f"switched on {need}: {name} needs it")
        if reasons:
            if name in selected:
                notes.append(f"skipped {name}: {'; '.join(reasons)}")
            continue
        apps[name] = app
        if name in selected:
            notes += [f"{name}: {w}" for w in rules.warnings(app.rule, ctx)]
    personas = []
    for name in profile.personas:
        reasons = rules.check(config.personas[name].rule, ctx, on) if name in config.personas else []
        if reasons:
            notes.append(f"skipped persona {name}: {'; '.join(reasons)}")
        else:
            personas.append(name)
    docker_blocked = "docker" in blocked and config.docker.enabled
    kept_profile = replace(
        profile,
        personas=tuple(personas),
        docker=(profile.docker or "docker" in switched) and not docker_blocked,
        harden="none" if "harden" in blocked else profile.harden,
    )
    nvidia_off = "nvidia" in blocked
    nvidia = replace(
        config.nvidia,
        enabled=False if nvidia_off else config.nvidia.enabled,
        cuda=config.nvidia.cuda and not nvidia_off and "cuda" not in blocked,
        container_toolkit=config.nvidia.container_toolkit and not nvidia_off and "docker" not in blocked,
    )
    return (
        replace(
            config,
            apps=apps,
            profile=kept_profile,
            docker=replace(config.docker, enabled=config.docker.enabled and not docker_blocked),
            nvidia=nvidia,
            cinnamon=replace(config.cinnamon, enabled=config.cinnamon.enabled and "cinnamon" not in blocked),
        ),
        notes,
    )


def gaps(config: Config, family: str, *, nvidia_gpu: bool) -> list[str]:
    """What the profile asks for that ``family`` has no way to install, for the run summary."""
    _, _, personas, _, _, apps = _selected(config, nvidia_gpu)
    attr, found = PACKAGE_MANAGERS[family], []
    for package in (*config.packages, *(p for persona in personas for p in persona.packages)):
        if isinstance(package, Named) and getattr(package, attr) is None:
            found.append(
                f"package {package.apt or package.dnf or package.pacman}: no {attr} name "
                "(use an empty string to leave it out on purpose)"
            )
    options = "dnf, dnf_repo, rpm" if family == "fedora" else "apt, apt_repo, deb"
    for name, app in apps.items():
        if (app.only and family not in app.only) or _source_on(config, name, app, family):
            continue
        if family == "omarchy":
            others = [s for s in ("aur", "flatpak") if getattr(app, s)]
            where = {"aur": f"the AUR ({', '.join(app.aur)})", "flatpak": "Flathub"}
            found.append(
                f"app {name}: only in {' or '.join(where[s] for s in others)}; to allow that, put "
                f"`omarchy: {{sources: {{{name}: {others[0]}}}}}` in your config.yaml"
                if others
                else f"app {name}: no source for omarchy (add pacman, aur, mise or script)"
            )
        else:
            found.append(f"app {name}: no source for {family} (add {options}, script, flatpak or mise)")
    return found


def _source_on(config: Config, name: str, app: App, family: str) -> bool:
    allowed = family == "omarchy" and name in config.omarchy.sources
    return allowed or app.installable_on(family)


def resolve(config: Config, *, nvidia_gpu: bool, family: str = "debian") -> Config:
    """Apply the machine profile: add the selected personas, keep only the apps whose
    `when` holds and that ``family`` can install, and fold their packages, repos and mise
    tools into the matching top-level sections.

    config.yaml says what is allowed on any machine; the profile narrows it, so
    `docker.enabled: false` there still wins over a profile that wants Docker.
    """
    profile, gpu, personas, docker, holds, selected = _selected(config, nvidia_gpu)
    apps = {
        name: app.for_omarchy(config.omarchy.sources.get(name)) if family == "omarchy" else app
        for name, app in selected.items()
        if (not app.only or family in app.only) and _source_on(config, name, app, family)
    }
    fedora = family == "fedora"
    packages = list(names_for(config.packages, family))
    if family == "omarchy":
        packages += config.omarchy.keep
    repos, dnf_repos, tools = dict(config.apt_repos), dict(config.dnf_repos), dict(config.tools)
    modules, aliases, seeds = list(config.modules), {}, list(config.seeds)
    sway = config.sway.enabled and holds["desktop"] and profile.wm == "sway"
    sway = sway and "sway" not in config.skip_tasks  # a skipped task links no files either
    if sway:
        modules.append("sway")  # config/modules/sway/: the window manager's config files
    for persona in personas:
        packages += names_for(persona.packages, family)
        tools.update(persona.tools)
        modules += persona.modules
        aliases.update(persona.aliases)
    for name, app in apps.items():
        packages += getattr(app, PACKAGE_MANAGERS[family])
        if fedora and app.dnf_repo:
            dnf_repos[name] = app.dnf_repo
        elif family == "debian" and app.apt_repo:
            repos[name] = app.apt_repo
        tools.update(app.mise)
        if app.seed:
            seeds.append(app.seed)
    cuda = gpu and config.nvidia.cuda
    return replace(
        config,
        apps=apps,
        packages=tuple(dict.fromkeys(packages)),
        apt_repos=repos,
        dnf_repos=dnf_repos,
        tools=tools,
        modules=tuple(dict.fromkeys(modules)),
        seeds=tuple(dict.fromkeys(seeds)),
        aliases={**aliases, **config.aliases},
        # Servers are reached over SSH: fonts belong on the client's terminal.
        fonts=config.fonts if holds["desktop"] else (),
        docker=replace(config.docker, enabled=docker),
        cinnamon=replace(
            config.cinnamon, enabled=config.cinnamon.enabled and holds["desktop"] and profile.cinnamon
        ),
        gnome=replace(config.gnome, enabled=config.gnome.enabled and holds["desktop"] and profile.gnome),
        sway=replace(config.sway, enabled=sway),
        nvidia=replace(
            config.nvidia,
            enabled=config.nvidia.enabled if profile.gpu else False,
            container_toolkit=config.nvidia.container_toolkit and docker,
            cuda=cuda,
        ),
        path=(*config.path, CUDA_PATH) if cuda and CUDA_PATH not in config.path else config.path,
    )


def merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge mappings. Lists and scalars replace; ``null`` deletes a key."""
    out = dict(base)
    for key, value in overlay.items():
        if value is None:
            out.pop(key, None)
        elif isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge(out[key], value)
        else:
            out[key] = value
    return out


def _migrate_ssh(data: dict[str, Any]) -> bool:
    """Spec 0017: `ssh.generate_key` became `ssh.key_source`. `true` meant "make a key if there
    is none", which must never override an existing one, so it loads as `ask`; `false` loads as
    `existing`. An explicit `key_source` wins. True when the old key was found."""
    ssh = data.get("ssh")
    if not isinstance(ssh, dict) or "generate_key" not in ssh:
        return False
    old = ssh.pop("generate_key")
    if isinstance(old, bool):
        ssh.setdefault("key_source", "ask" if old else "existing")
    return True


def _read(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text())
    except OSError as exc:
        raise ConfigError(f"{path}: {exc.strerror or exc}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    return data


def _convert(tp: Any, value: Any, where: str) -> Any:
    """Convert parsed YAML ``value`` into type ``tp``, raising ConfigError on mismatch."""
    origin = get_origin(tp)

    if is_dataclass(tp):
        if not isinstance(value, dict):
            raise _type_error(where, "a mapping", value)
        hints = get_type_hints(tp)
        known = [f.name for f in fields(tp)]
        unknown = sorted(set(value) - set(known))
        if unknown:
            raise ConfigError(
                f"{where or 'top level'}: unknown key {', '.join(map(repr, unknown))} "
                f"(expected: {', '.join(known)})"
            )
        kwargs = {k: _convert(hints[k], v, _join(where, k)) for k, v in value.items()}
        try:
            return tp(**kwargs)
        except TypeError:
            required = [f.name for f in fields(tp) if f.name not in kwargs]
            raise ConfigError(f"{where}: missing required key(s): {', '.join(required)}") from None

    if origin is Literal:
        allowed = get_args(tp)
        # `True in ("auto",)` is False, but guard against bool/int aliasing anyway.
        if any(value == a and type(value) is type(a) for a in allowed):
            return value
        raise _type_error(where, " | ".join(map(str, allowed)), value)

    if origin in (Union, types.UnionType):
        others = [a for a in get_args(tp) if a is not type(None)]
        if value is not None and len(others) == 1:  # `X | None`: report X's own error
            return _convert(others[0], value, where)
        for arg in get_args(tp):
            try:
                return _convert(arg, value, where)
            except ConfigError:
                continue
        raise _type_error(where, " or ".join(_describe(a) for a in get_args(tp)), value)

    if origin is tuple:
        if not isinstance(value, list):
            raise _type_error(where, "a list", value)
        item = get_args(tp)[0]
        return tuple(_convert(item, v, f"{where}[{i}]") for i, v in enumerate(value))

    if origin is dict:
        if not isinstance(value, dict):
            raise _type_error(where, "a mapping", value)
        key_type, value_type = get_args(tp)
        return {
            _convert(key_type, k, where): _convert(value_type, v, _join(where, str(k)))
            for k, v in value.items()
        }

    if tp is type(None):
        if value is None:
            return None
        raise _type_error(where, "null", value)

    if tp is bool:
        if isinstance(value, bool):
            return value
        raise _type_error(where, "true or false", value)

    if tp is int:
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        raise _type_error(where, "a whole number", value)

    if tp is str:
        if isinstance(value, str):
            return value
        hint = ' (quote it, e.g. "3.12")' if isinstance(value, (int, float)) else ""
        raise _type_error(where, "a string" + hint, value)

    raise TypeError(f"unsupported config type {tp!r}")  # programming error, not user error


def _check_rule(where: str, rule: Any, options: set[str]) -> None:
    for key, values in rule.requires.items():
        if key not in rules.LABELS:
            raise ConfigError(f"{where}.requires: unknown fact {key!r} (known: {', '.join(rules.LABELS)})")
        for value in values:
            if value not in rules.LABELS[key]:
                known = ", ".join(rules.LABELS[key])
                raise ConfigError(f"{where}.requires.{key}: unknown value {value!r} (known: {known})")
    for kind in ("needs", "conflicts"):
        for name in getattr(rule, kind):
            if name not in options:
                raise ConfigError(f"{where}.{kind}: unknown option {name!r}")
    for key in rule.warns:
        if key not in rules.WARNS:
            raise ConfigError(f"{where}.warns: unknown key {key!r} (known: {', '.join(rules.WARNS)})")


def _check_catalogue(config: Config) -> None:
    """Categories and bundles (spec 0013) name only things that exist."""
    if config.categories:
        for name, app in config.apps.items():
            if app.category not in config.categories:
                known = ", ".join(config.categories)
                raise ConfigError(f"apps.{name}.category: {app.category!r} is not one of: {known}")
    # A bundle may name an app a later layer removed (`apps: {x: null}`): it just drops out.
    if config.profile and config.bundles:
        for name in config.profile.bundles:
            if name not in config.bundles:
                raise ConfigError(
                    f"profile.bundles: no such bundle {name!r} (available: {', '.join(config.bundles)})"
                )
        for name in config.profile.add_apps:
            if name not in config.apps:
                raise ConfigError(f"profile.add_apps: no such app {name!r}")


def _check_rules(config: Config) -> None:
    options = set(config.apps) | set(config.personas) | set(rules.BUILTIN_OPTIONS)
    for name in config.rules:
        if name not in rules.BUILTIN_OPTIONS:
            raise ConfigError(
                f"rules: {name!r} is not a built-in option ({', '.join(rules.BUILTIN_OPTIONS)})"
            )
    for kind, items in (("apps", config.apps), ("personas", config.personas), ("rules", config.rules)):
        for name, item in items.items():
            _check_rule(f"{kind}.{name}", item, options)


def _check_snapshots(snapshots: Snapshots) -> None:
    for kind, count in vars(snapshots.keep).items():
        if count < 0:
            raise ConfigError(f"snapshots.keep.{kind}: expected 0 or more, got {count}")
    for path in snapshots.exclude:
        if not path.startswith("/") or path.rstrip("/") == "":
            raise ConfigError(f"snapshots.exclude: {path!r} must be an absolute folder other than /")


def _check(config: Config, repo: Path | None) -> None:
    """Cross-field rules that the type system can't express."""
    shells = config.shells
    if not shells.install:
        raise ConfigError("shells.install: list at least one shell")
    if shells.default not in shells.install:
        raise ConfigError(f"shells.default: {shells.default!r} must also be in shells.install")

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", config.ssh.key_name):
        raise ConfigError(f"ssh.key_name: {config.ssh.key_name!r} must be a plain file name (no folders)")
    _check_modules("modules", config.modules, repo)
    seed_dir = layout.seeds_dir(repo) if repo is not None else None
    _check_seeds("seeds", config.seeds, seed_dir)
    for name, app in config.apps.items():
        _check_seeds(f"apps.{name}.seed", (app.seed,) if app.seed else (), seed_dir)
    _check_aliases("aliases", config.aliases)
    if not _SWAP_SIZE.match(config.swap.size):
        raise ConfigError(f"swap.size: expected auto or a size such as 4G, got {config.swap.size!r}")
    _check_snapshots(config.snapshots)
    _check_rules(config)
    _check_catalogue(config)
    for name in config.env:
        if not _ENV_NAME.match(name):
            raise ConfigError(f"env: invalid variable name {name!r}")
    _check_packages("packages", config.packages)
    for kind, repos in (("apt_repos", config.apt_repos), ("dnf_repos", config.dnf_repos)):
        for name, definition in repos.items():
            if not _REPO_NAME.match(name):
                raise ConfigError(f"{kind}: invalid name {name!r} (use a-z, 0-9 and -)")
            if not definition.packages:
                raise ConfigError(f"{kind}.{name}.packages: list at least one package")

    for name, app in config.apps.items():
        where = f"apps.{name}"
        if not _REPO_NAME.match(name):
            raise ConfigError(f"apps: invalid name {name!r} (use a-z, 0-9 and -)")
        if not (app.aur or any(app.installable_on(family) for family in PACKAGE_MANAGERS)):
            raise ConfigError(
                f"{where}: give at least one of apt, apt_repo, dnf, dnf_repo, pacman, aur, flatpak, deb, "
                "rpm, script, mise"
            )
        for kind, definition, repos in (
            ("apt_repo", app.apt_repo, config.apt_repos),
            ("dnf_repo", app.dnf_repo, config.dnf_repos),
        ):
            if definition and not definition.packages:
                raise ConfigError(f"{where}.{kind}.packages: list at least one package")
            if definition and name in repos:
                raise ConfigError(
                    f"{where}: {kind.replace('_repo', '_repos')}.{name} already exists; rename one of them"
                )
        for kind, download in (("deb", app.deb), ("rpm", app.rpm)):
            if download and not download.url:
                raise ConfigError(f"{where}.{kind}.url: map at least one architecture to a URL")
        clash = sorted(app.mise.keys() & config.tools.keys())
        if clash:
            raise ConfigError(f"{where}.mise: {', '.join(clash)} is also in tools; keep one")

    for name, source in config.omarchy.sources.items():
        if name in config.apps and not getattr(config.apps[name], source):
            raise ConfigError(f"omarchy.sources.{name}: apps.{name} has no {source} source")
    _check_modules("omarchy.modules", config.omarchy.modules, repo, family="omarchy")
    for name, overlay in config.omarchy.overlays.items():
        where = f"omarchy.overlays.{name}"
        if overlay.into and not (overlay.block and (overlay.needs or overlay.files)):
            raise ConfigError(f"{where}: `into` needs a `block`, and `files` or `needs`")
        for variable in overlay.env:
            if not _ENV_NAME.match(variable):
                raise ConfigError(f"{where}.env: invalid variable name {variable!r}")

    _check_personas(config, repo)


def _check_packages(where: str, packages: tuple[Package, ...]) -> None:
    for i, package in enumerate(packages):
        if isinstance(package, Named) and not (package.apt or package.dnf or package.pacman):
            raise ConfigError(f"{where}[{i}]: give an apt, dnf or pacman name")


def _check_seeds(where: str, seeds: tuple[str, ...], seed_dir: Path | None) -> None:
    for seed in seeds:
        if seed_dir is not None and not (seed_dir / seed).is_dir():
            raise ConfigError(
                f"{where}: no such seed {seed!r} (expected a folder {layout.seeds_dir(Path())}/{seed}/)"
            )


def _check_modules(where: str, modules: tuple[str, ...], repo: Path | None, family: str = "") -> None:
    for module in modules:
        if module in SHELL_MODULES:
            raise ConfigError(f"{where}: {module!r} is enabled automatically by shells.install; remove it")
        roots: tuple[Path, ...] = ()
        if repo is not None:
            shared = (layout.modules_dir(repo), layout.user_modules(repo))
            roots = layout.module_roots(repo, family) if family else shared
        if roots and not any((root / module).is_dir() for root in roots):
            available = sorted(
                {p.name for root in roots if root.is_dir() for p in root.iterdir() if p.is_dir()}
                - set(SHELL_MODULES)
            )
            raise ConfigError(f"{where}: no such module {module!r} (available: {', '.join(available)})")


def _check_aliases(where: str, aliases: dict[str, str]) -> None:
    for name in aliases:
        if not _ALIAS_NAME.match(name):
            raise ConfigError(f"{where}: invalid alias name {name!r}")


def _check_personas(config: Config, repo: Path | None) -> None:
    versions = {tool: ("tools", version) for tool, version in config.tools.items()}
    for name, persona in config.personas.items():
        where = f"personas.{name}"
        if not _REPO_NAME.match(name):
            raise ConfigError(f"personas: invalid name {name!r} (use a-z, 0-9 and -)")
        if name in get_args(Condition):
            raise ConfigError(f"personas: {name!r} is a `when` condition; pick another name")
        for app in persona.apps:
            if app not in config.apps:
                raise ConfigError(f"{where}.apps: no such app {app!r}")
            if "persona" not in config.apps[app].when:
                raise ConfigError(f"apps.{app}.when: add `persona` ({where} lists this app)")
        _check_packages(f"{where}.packages", persona.packages)
        _check_modules(f"{where}.modules", persona.modules, repo)
        _check_aliases(f"{where}.aliases", persona.aliases)
        # Personas combine, so a tool must have one version wherever it is named.
        for tool, version in persona.tools.items():
            origin, other = versions.setdefault(tool, (where, version))
            if other != version:
                raise ConfigError(f"{tool}: {where} wants {version!r} but {origin} has {other!r}")
    if config.profile:
        for name in config.profile.personas:
            if name not in config.personas:
                available = ", ".join(config.personas) or "none defined"
                raise ConfigError(f"profile.personas: no such persona {name!r} (available: {available})")
        for name in config.profile.skip_apps:
            if name not in config.apps:
                available = ", ".join(config.apps) or "none defined"
                raise ConfigError(f"profile.skip_apps: no such app {name!r} (available: {available})")


def _join(where: str, key: str) -> str:
    return f"{where}.{key}" if where else key


def _describe(tp: Any) -> str:
    if get_origin(tp) is Literal:
        return " | ".join(map(str, get_args(tp)))
    return {bool: "true or false", str: "a string"}.get(tp, getattr(tp, "__name__", str(tp)))


def _type_error(where: str, expected: str, value: Any) -> ConfigError:
    return ConfigError(f"{where or 'top level'}: expected {expected}, got {value!r}")
