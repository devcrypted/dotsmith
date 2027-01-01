"""Where everything in the repo lives (spec 0020). The only module that writes a repo path:
everything else asks here, so moving a folder is a change to this file and `.github/scopes.toml`.

Standard library only, and the lowest layer: the PyPI launcher and `install.sh` use it before
anything is installed, and `host/hardware.py` reads the repo's data through it.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # the folder that holds dotsmith/, config/, user/, …

CODE = (
    "dotsmith"  # the three folders a machine's checkout holds (host/sparse.py); the rest is for contributors
)
CONFIG = "config"
USER = "user"
USER_FOLDERS = ("modules", "presets")  # what `dotsmith init` creates in the user's layer


# --- code ------------------------------------------------------------------------------------------


def git_dir(repo: Path) -> Path:
    return repo / ".git"


def git_hooks_dir(repo: Path) -> Path:
    return git_dir(repo) / "hooks"


def code_dir(repo: Path) -> Path:
    return repo / CODE


def entry_point(repo: Path) -> Path:
    """The file whose presence says "this folder has the code checked out"."""
    return code_dir(repo) / "__main__.py"


def scripts_dir(repo: Path) -> Path:
    return code_dir(repo) / "scripts"


def harden_script(repo: Path) -> Path:
    return scripts_dir(repo) / "mint" / "harden.sh"


def installer(repo: Path) -> Path:
    """The bootstrap script (`curl … | bash` fetches it by this path)."""
    return repo / "install.sh"


def pyproject(repo: Path) -> Path:
    return repo / "pyproject.toml"


# --- data: everything a machine gets that is not code ------------------------------------------------


def commit_checks(repo: Path) -> Path:
    return repo / ".pre-commit-config.yaml"


def secret_rules(repo: Path) -> Path:
    return repo / ".gitleaks.toml"


def config_dir(repo: Path) -> Path:
    return repo / CONFIG


def config_file(repo: Path) -> Path:
    return config_dir(repo) / "config.yaml"


def family_config(repo: Path, family: str) -> Path:
    """What differs on one family of systems, merged over config.yaml only there (spec 0034)."""
    return config_dir(repo) / family / "config.yaml"


def cloud_file(repo: Path) -> Path:
    return config_dir(repo) / "cloud.yaml"


def presets_dir(repo: Path) -> Path:
    return config_dir(repo) / "presets"


def modules_dir(repo: Path) -> Path:
    """Files symlinked into $HOME, one folder per module."""
    return config_dir(repo) / "modules"


def family_modules(repo: Path, family: str) -> Path:
    """Modules only one family gets, and its variants of shared module files (spec 0035)."""
    return config_dir(repo) / family / "modules"


def seeds_dir(repo: Path) -> Path:
    """Files copied into $HOME only where absent."""
    return config_dir(repo) / "seed"


def skills_dir(repo: Path) -> Path:
    """Agent Skills shipped to the user's AI tools."""
    return config_dir(repo) / "skills"


def etc_dir(repo: Path) -> Path:
    return config_dir(repo) / "etc"


def cinnamon_dir(repo: Path) -> Path:
    return config_dir(repo) / "desktop" / "cinnamon"


def gnome_dir(repo: Path) -> Path:
    return config_dir(repo) / "desktop" / "gnome"


def gnome_extension(repo: Path, uuid: str) -> tuple[Path, Path]:
    """The two folders of one of our own GNOME extensions: its data (metadata.json) and its code."""
    return gnome_dir(repo) / "extensions" / uuid, scripts_dir(repo) / "gnome" / uuid


def data_dir(repo: Path) -> Path:
    return config_dir(repo) / "data"


def data_file(repo: Path, name: str) -> Path:
    return data_dir(repo) / name


def windows_data_dir(repo: Path) -> Path:
    return config_dir(repo) / "windows"


def windows_data(repo: Path, name: str) -> Path:
    return windows_data_dir(repo) / name


# --- the user's own layer: the same shape as config/, merged over it ---------------------------------


def user_link(repo: Path) -> Path:
    return repo / USER


def is_split(repo: Path) -> bool:
    """True when ``repo`` is dotsmith's own folder and the user's files live in a repo of their own
    (spec 0024): `user` is then a link to it. In an older copy or a full clone it is a real folder."""
    return user_link(repo).is_symlink()


def user_dir(repo: Path) -> Path:
    link = user_link(repo)
    return link.resolve() if link.is_symlink() else link


def own_repo(repo: Path) -> Path:
    """The git repo that holds the user's layer."""
    return user_dir(repo) if is_split(repo) else repo


def name(repo: Path, path: Path) -> str:
    """``path`` as the user knows it: inside ``repo``, or the full path when it is in their own repo."""
    return str(path.relative_to(repo)) if path.is_relative_to(repo) else str(path)


def user_config(repo: Path) -> Path:
    return user_dir(repo) / "config.yaml"


def user_family_config(repo: Path, family: str) -> Path:
    return user_dir(repo) / family / "config.yaml"


def user_modules(repo: Path) -> Path:
    return user_dir(repo) / "modules"


def user_family_modules(repo: Path, family: str) -> Path:
    return user_dir(repo) / family / "modules"


def user_captured(repo: Path) -> Path:
    """Copies of what Omarchy's menus changed (spec 0036)."""
    return user_dir(repo) / "omarchy" / "captured"


def user_module_roots(repo: Path, family: str) -> tuple[Path, ...]:
    return user_modules(repo), user_family_modules(repo, family)


def module_roots(repo: Path, family: str) -> tuple[Path, ...]:
    """Every folder that holds modules on a system of ``family``. A file in a later one replaces the
    file at the same path in an earlier one."""
    return modules_dir(repo), family_modules(repo, family), *user_module_roots(repo, family)


def user_presets(repo: Path) -> Path:
    return user_dir(repo) / "presets"


def user_skills(repo: Path) -> Path:
    return user_dir(repo) / "skills"


def project_file(repo: Path) -> Path:
    """Holds the version of the code in this checkout."""
    return repo / "pyproject.toml"
