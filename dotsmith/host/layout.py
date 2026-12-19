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


def config_dir(repo: Path) -> Path:
    return repo / CONFIG


def config_file(repo: Path) -> Path:
    return config_dir(repo) / "config.yaml"


def cloud_file(repo: Path) -> Path:
    return config_dir(repo) / "cloud.yaml"


def presets_dir(repo: Path) -> Path:
    return config_dir(repo) / "presets"


def modules_dir(repo: Path) -> Path:
    """Files symlinked into $HOME, one folder per module."""
    return config_dir(repo) / "modules"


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


def data_dir(repo: Path) -> Path:
    return config_dir(repo) / "data"


def data_file(repo: Path, name: str) -> Path:
    return data_dir(repo) / name


def windows_data_dir(repo: Path) -> Path:
    return config_dir(repo) / "windows"


def windows_data(repo: Path, name: str) -> Path:
    return windows_data_dir(repo) / name


# --- the user's own layer: the same shape as config/, merged over it ---------------------------------


def user_dir(repo: Path) -> Path:
    return repo / USER


def user_config(repo: Path) -> Path:
    return user_dir(repo) / "config.yaml"


def user_modules(repo: Path) -> Path:
    return user_dir(repo) / "modules"


def user_presets(repo: Path) -> Path:
    return user_dir(repo) / "presets"


def user_skills(repo: Path) -> Path:
    return user_dir(repo) / "skills"
