"""Task registry. Order matters: tasks run top to bottom."""

from __future__ import annotations

from dotsmith.core.config import Config
from dotsmith.tasks.apps import Apps
from dotsmith.tasks.base import Change, Context, Task, active
from dotsmith.tasks.btrfs import Btrfs
from dotsmith.tasks.captured import Captured
from dotsmith.tasks.cinnamon import Cinnamon
from dotsmith.tasks.cuda import Cuda
from dotsmith.tasks.debloat import Debloat
from dotsmith.tasks.defaults import Defaults
from dotsmith.tasks.docker import Docker
from dotsmith.tasks.dots import Dots
from dotsmith.tasks.fonts import Fonts
from dotsmith.tasks.git import Git
from dotsmith.tasks.gnome import Gnome
from dotsmith.tasks.harden import Harden
from dotsmith.tasks.hooks import Hooks
from dotsmith.tasks.keep import Keep
from dotsmith.tasks.links import Links
from dotsmith.tasks.mise import Mise
from dotsmith.tasks.nvidia import Nvidia
from dotsmith.tasks.overlays import Overlays
from dotsmith.tasks.packages import Packages
from dotsmith.tasks.repos import Repos
from dotsmith.tasks.seeds import Seeds
from dotsmith.tasks.shellenv import ShellEnv
from dotsmith.tasks.shells import Shells
from dotsmith.tasks.skill import Skill
from dotsmith.tasks.snapshots import Snapshots
from dotsmith.tasks.ssh import Ssh
from dotsmith.tasks.sudo import Sudo
from dotsmith.tasks.swap import Swap
from dotsmith.tasks.sway import Sway
from dotsmith.tasks.themes import Themes
from dotsmith.tasks.upgrade import Upgrade

TASKS: tuple[Task, ...] = (
    Swap(),  # first: small machines need it for the installs below
    Btrfs(),  # before installs: Docker, Flatpak and caches land outside snapshots
    Upgrade(),
    Debloat(),  # before packages: nothing it removes can be something they install
    Packages(),
    Repos(),
    Links(),  # before shells: prunes stale rc symlinks so shells can write real files
    Captured(),  # before overlays: what it restores gets its block back
    Overlays(),  # after links: each block loads a file they put in place
    ShellEnv(),
    Shells(),
    Git(),
    Mise(),
    Dots(),  # after mise: uv comes from `tools`
    Hooks(),  # after git (commits need an identity) and mise (pre-commit comes from uv)
    Skill(),  # after dots: the skill tells AI assistants to use dotsmith
    Fonts(),
    Apps(),
    Keep(),  # after packages and apps: marks what they installed
    Defaults(),  # after apps: a default must be installed
    Snapshots(),  # after apps: configures the snapshot tool they installed
    Seeds(),  # after apps: a seed describes an installed app's first run
    Cinnamon(),  # after apps: the panel's favorites and shortcuts point at them
    Gnome(),  # after apps: its shortcuts open them
    Themes(),  # its build tools come via `packages`
    Sway(),  # its packages come via `packages`, its config via `links`
    Docker(),
    Nvidia(),  # after docker: the container toolkit registers itself with Docker
    Cuda(),  # after nvidia: on Debian both use NVIDIA's CUDA repo
    Ssh(),
    Sudo(),
    Harden(),  # last: removes preinstalled apps, then locks down the firewall and kernel
)


def unknown_skips(config: Config) -> list[str]:
    """Names in `skip_tasks` that no task has: a typo would silently leave the task on."""
    return [name for name in config.skip_tasks if name not in {t.name for t in TASKS}]


__all__ = ["TASKS", "Change", "Context", "Task", "active", "unknown_skips"]
