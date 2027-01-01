"""Spec 0021: install.sh gets what is missing, installs dotsmith and hands over to it. Every outside
command is a fake that writes its arguments to a log, so nothing here touches the machine."""

from __future__ import annotations

import os
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from dotsmith.host import layout

SCRIPT = layout.installer(layout.REPO)
FEDORA = 'ID=fedora\nVERSION_ID=43\nPRETTY_NAME="Fedora Linux 43"\n'
OMARCHY = 'ID=omarchy\nID_LIKE=arch\nVERSION_ID="4.6.3"\nPRETTY_NAME="Omarchy"\n'
ARCH = 'ID=arch\nPRETTY_NAME="Arch Linux"\n'
UBUNTU = 'ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\nPRETTY_NAME="Ubuntu 24.04"\n'


@pytest.fixture
def box(tmp_path):
    """Run install.sh the way `curl | bash` does (on stdin), on a made-up machine."""
    bin_dir, home, log = tmp_path / "bin", tmp_path / "home", tmp_path / "log"
    bin_dir.mkdir()
    home.mkdir()
    log.touch()
    for tool in ("bash", "sh", "cat", "mkdir", "chmod", "env", "sort", "head"):
        (bin_dir / tool).symlink_to(shutil.which(tool))

    def fake(name: str, body: str = "") -> None:
        path = bin_dir / name
        path.write_text(f'#!/bin/sh\necho "{name} $*" >>"{log}"\n{body}\n')
        path.chmod(0o755)

    def run(*args: str, os_release: str = FEDORA, **env: str):
        release = tmp_path / "os-release"
        release.write_text(os_release)
        done = subprocess.run(
            ["bash", "-s", "--", *args],
            stdin=SCRIPT.open(),
            capture_output=True,
            text=True,
            check=False,
            start_new_session=True,  # no /dev/tty
            env={
                "PATH": str(bin_dir),
                "HOME": str(home),
                "DOTSMITH_OS_RELEASE": str(release),
                "DOTSMITH_OMARCHY": str(tmp_path / "no-omarchy"),  # also when the tests run on Omarchy
                **env,
            },
        )
        return done.returncode, done.stdout + done.stderr, log.read_text()

    ours = home / ".local/bin"
    appear = f'printf \'#!/bin/sh\\n\' >"{bin_dir}/git"; chmod +x "{bin_dir}/git"'
    for pm in ("dnf", "apt-get"):  # installing git makes git appear
        fake(pm, f'case "$*" in *install*git*) {appear};; esac')
    fake("sudo", '"$@"')
    fake("git")
    (tmp_path / "dotsmith").write_text(f'#!/bin/sh\necho "dotsmith $*" >>"{log}"\n')
    put = f'mkdir -p "{ours}"; cat "{tmp_path}/dotsmith" >"{ours}/dotsmith"; chmod +x "{ours}/dotsmith"'
    fake("uv", f'case "$*" in "tool install"*) {put};; esac')
    # The uv installer, as curl would print it.
    (tmp_path / "get-uv").write_text(
        f'mkdir -p "{ours}"; cat "{bin_dir}/uv.off" >"{ours}/uv"; chmod +x "{ours}/uv"\n'
    )
    fake("curl", f'cat "{tmp_path}/get-uv"')
    return SimpleNamespace(run=run, fake=fake, bin=bin_dir, home=home)


def test_with_everything_there_it_installs_dotsmith_and_hands_over(box):
    code, out, log = box.run("plan", "--yes")
    assert code == 0, out
    assert "uv tool install" in log and "dnf" not in log and "curl" not in log
    assert log.strip().splitlines()[-1].startswith("dotsmith plan --yes")


def test_missing_git_and_uv_are_installed_first(box):
    (box.bin / "git").unlink()
    (box.bin / "uv").rename(box.bin / "uv.off")
    code, out, log = box.run("plan", "--yes")
    assert code == 0, out
    assert "dnf install -y -q git" in log and "https://astral.sh/uv/install.sh" in log
    assert log.index("dnf install") < log.index("curl") < log.index("uv tool install")


def test_debian_family_uses_apt(box):
    (box.bin / "git").unlink()
    code, out, log = box.run("plan", "--yes", os_release=UBUNTU)
    assert code == 0, out
    assert "apt-get install -y -qq" in log and "dnf" not in log


@pytest.mark.parametrize(
    "release",
    [
        ARCH,
        'ID=debian\nVERSION_ID="11"\nPRETTY_NAME="Debian 11"\n',
        'ID=ubuntu\nID_LIKE=debian\nVERSION_ID="22.04"\nPRETTY_NAME="Ubuntu 22.04"\n',
        'ID=fedora\nVERSION_ID=41\nPRETTY_NAME="Fedora Linux 41"\n',
    ],
)
def test_an_unsupported_system_is_refused_before_anything_is_installed(box, release):
    (box.bin / "git").unlink()
    code, out, log = box.run("--yes", os_release=release)
    assert code == 1 and log == ""
    assert "Fedora 42" in out and release.split('PRETTY_NAME="')[1].split('"')[0] in out


def test_omarchy_uses_its_own_command(box):
    (box.bin / "git").unlink()
    (box.bin / "uv").rename(box.bin / "uv.off")
    install = f'cp "{box.bin}/uv.off" "{box.bin}/uv"; cp "{box.bin}/uv.off" "{box.bin}/git"'
    (box.bin / "cp").symlink_to(shutil.which("cp"))
    box.fake("omarchy", install)
    code, out, log = box.run("plan", "--yes", os_release=OMARCHY)
    assert code == 0, out
    assert "omarchy pkg add git uv" in log
    assert not any(word in log for word in ("dnf", "apt-get", "curl", "sudo"))


def test_arch_with_omarchys_folder_is_omarchy(box, tmp_path):
    (tmp_path / "omarchy").mkdir()
    code, out, _ = box.run("plan", "--yes", os_release=ARCH, DOTSMITH_OMARCHY=str(tmp_path / "omarchy"))
    assert code == 0, out


def test_missing_sudo_says_how_to_go_on(box):
    (box.bin / "git").unlink()
    (box.bin / "sudo").unlink()
    code, out, log = box.run("--yes")
    if os.geteuid() == 0:
        pytest.skip("root needs no sudo")
    assert code == 1 and "sudo" in out and "git" in out and "dnf" not in log


def test_a_download_that_fails_names_the_network_and_the_proxy(box):
    (box.bin / "uv").rename(box.bin / "uv.off")
    box.fake("curl", "exit 6")
    code, out, log = box.run("--yes")
    assert code == 1 and "https_proxy" in out and "dotsmith" not in log


def test_it_never_names_a_repo_for_you(
    box,
):  # with --yes and none named, dotsmith starts one here (spec 0024)
    assert "--repo" not in box.run("--yes")[2]
    assert (
        "--repo https://example.com/a/b"
        in box.run("--yes", "--repo", "https://example.com/a/b")[2].splitlines()[-1]
    )


def test_a_setup_link_is_passed_on_first(box):
    log = box.run("plan", "--yes", DOT_LINK="preset=x")[2]
    assert "dotsmith --link preset=x plan --yes" in log


@pytest.mark.parametrize("folder", [".local/share/dotsmith", ".dotfiles"])  # now, and an older copy
def test_a_dotsmith_that_already_works_is_not_reinstalled(box, folder):
    (box.home / folder / "dotsmith").mkdir(parents=True)
    (box.home / folder / "dotsmith/__main__.py").touch()
    (box.home / folder / "config").mkdir()
    (box.home / folder / "config/config.yaml").touch()
    box.run("plan", "--yes")
    code, _, log = box.run("status")
    assert code == 0 and log.count("uv tool install") == 1 and log.endswith("dotsmith status\n")
