"""Spec 0017: `dotsmith ssh` puts the user's SSH key in place. Real ssh-keygen and install run
inside a throwaway HOME; only the terminal, `bw` and the agent are faked."""

from __future__ import annotations

import json
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import FACTS

from dotsmith.core.config import Config, ConfigError, Ssh, load
from dotsmith.host import layout
from dotsmith.tasks import ssh_key as sshkey
from dotsmith.tasks.ssh import Ssh as SshTask
from dotsmith.tasks.ssh_key import Options

REPO = layout.REPO
SECRET = "PRIVATE-KEY-TEXT"  # never allowed in output


class Console:
    """A scripted terminal: answers to prompts, whether it is a terminal, stdin bytes."""

    def __init__(self, answers=(), tty=False, stdin=b"", pasted=b""):
        self.answers, self.tty, self.stdin, self.pasted = list(answers), tty, stdin, pasted
        self.said, self.asked = [], []

    def say(self, message):
        self.said.append(message)

    def ask(self, question):
        self.asked.append(question)
        return self.answers.pop(0) if self.answers else ""

    def read_stdin(self):
        return self.stdin

    def read_pasted(self):
        return self.pasted

    @property
    def text(self):
        return "\n".join(self.said)


def _keygen(path: Path, passphrase: str = "") -> None:
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", passphrase, "-C", "test", "-f", str(path)], check=True
    )


@pytest.fixture
def src(tmp_path):
    """An existing, passphrase-less key somewhere else, plus its text."""
    path = tmp_path / "elsewhere" / "mykey"
    path.parent.mkdir()
    _keygen(path)
    return path


@pytest.fixture
def ctx(make_ctx):
    return make_ctx(Config(ssh=Ssh()))


def _ctx(make_ctx, **ssh):
    return make_ctx(Config(ssh=Ssh(**ssh)))


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@pytest.fixture(autouse=True)
def _no_agent_or_gh(monkeypatch):
    """No test may reach a real agent, `gh` or a terminal prompt."""
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)
    monkeypatch.delenv("BW_SESSION", raising=False)
    monkeypatch.setattr(sshkey, "_run_interactive", _refuse_interactive)


def _refuse_interactive(argv, **kw):
    raise AssertionError(f"unexpected interactive command: {argv}")


# --- config -------------------------------------------------------------------------


def test_key_source_defaults_to_ask_and_the_shipped_config_has_no_old_key():
    assert Ssh().key_source == "ask" and Ssh().key_name == "id_ed25519"
    assert "generate_key" not in (layout.config_file(REPO)).read_text()
    assert load(layout.config_file(REPO), repo=REPO).ssh.key_source == "ask"


@pytest.mark.parametrize(("old", "new"), [("true", "ask"), ("false", "existing")])
def test_the_old_generate_key_is_migrated_and_flagged(tmp_path, old, new):
    (tmp_path / "config.yaml").write_text(f"ssh: {{generate_key: {old}}}\n")
    config = load(tmp_path / "config.yaml")
    assert config.ssh.key_source == new and config.ssh.deprecated


def test_an_explicit_key_source_beats_the_old_key(tmp_path):
    (tmp_path / "config.yaml").write_text("ssh: {generate_key: true, key_source: generate}\n")
    assert load(tmp_path / "config.yaml").ssh.key_source == "generate"


@pytest.mark.parametrize(
    "text", ["ssh: {key_source: maybe}", "ssh: {key_name: ../evil}", "ssh: {key_name: ''}"]
)
def test_bad_ssh_settings_are_rejected(tmp_path, text):
    (tmp_path / "config.yaml").write_text(text + "\n")
    with pytest.raises(ConfigError, match="ssh"):
        load(tmp_path / "config.yaml")


def test_the_deprecation_is_warned_once(make_ctx):
    ctx = make_ctx(Config(ssh=Ssh(deprecated=True)))
    sshkey.warn_deprecated(ctx)
    assert any("generate_key" in n for n in ctx.notes)
    ctx.notes.clear()
    sshkey.warn_deprecated(ctx)
    assert ctx.notes == []  # remembered in the state


# --- which key source ---------------------------------------------------------------


def test_a_source_flag_beats_a_config_that_says_generate(make_ctx, src):
    ctx = _ctx(make_ctx, key_source="generate")
    con = Console()
    assert sshkey.setup(ctx, Options(from_file=src), con) == 0
    assert (ctx.home / ".ssh/id_ed25519").read_text() == src.read_text()


def test_ask_offers_an_existing_key_first_then_reads_the_file(ctx, src):
    con = Console(answers=["", "f", str(src), "n"], tty=True)  # Enter = the first choice; no passphrase
    assert sshkey.setup(ctx, Options(), con) == 0
    assert "existing" in con.asked[0].lower() and con.asked[0].lower().index("existing") < con.asked[
        0
    ].lower().index("generate")
    assert (ctx.home / ".ssh/id_ed25519").exists()


def test_ask_without_a_terminal_does_nothing_and_exits_2(ctx):
    assert sshkey.setup(ctx, Options(), Console(tty=False)) == 2
    assert not (ctx.home / ".ssh").exists()


def test_conflicting_flags_are_a_usage_error(ctx, src):
    assert sshkey.setup(ctx, Options(source="generate", from_file=src), Console(tty=True)) == 2


def test_existing_without_a_source_needs_one_when_there_is_no_terminal(make_ctx):
    assert sshkey.setup(_ctx(make_ctx, key_source="existing"), Options(), Console(tty=False)) == 2


# --- an existing key at the target -----------------------------------------------------


def test_an_existing_key_is_never_overwritten_and_exit_is_0(ctx, src, tmp_path):
    target = ctx.home / ".ssh/id_ed25519"
    target.parent.mkdir(mode=0o700)
    target.write_text("mine\n")
    target.chmod(0o600)
    con = Console()
    assert sshkey.setup(ctx, Options(from_file=src), con) == 0
    assert target.read_text() == "mine\n"
    assert "already" in con.text
    assert sshkey.setup(ctx, Options(source="generate"), Console(tty=True)) == 0  # never generates over it
    assert target.read_text() == "mine\n"


def test_force_backs_the_old_key_up_with_a_timestamp(ctx, src):
    ssh = ctx.home / ".ssh"
    ssh.mkdir(mode=0o700)
    (ssh / "id_ed25519").write_text("old\n")
    (ssh / "id_ed25519.pub").write_text("old-pub\n")
    assert sshkey.setup(ctx, Options(from_file=src, force=True), Console()) == 0
    backups = sorted(p.name for p in ssh.glob("id_ed25519.bak-*"))
    assert len(backups) == 2 and all(b.split(".bak-")[1].replace(".pub", "").isdigit() for b in backups)
    assert (ssh / "id_ed25519").read_text() == src.read_text()
    assert next(ssh.glob("id_ed25519.bak-*[0-9]")).read_text() == "old\n"


def test_wrong_permissions_are_repaired_not_overwritten(ctx, src):
    ssh = ctx.home / ".ssh"
    ssh.mkdir(mode=0o755)
    key = ssh / "id_ed25519"
    key.write_text(src.read_text())
    key.chmod(0o644)
    assert sshkey.setup(ctx, Options(from_file=src), Console()) == 0
    assert _mode(ssh) == 0o700 and _mode(key) == 0o600
    assert key.read_text() == src.read_text()


# --- writing the key -------------------------------------------------------------------


def test_a_file_key_is_installed_with_the_right_modes_and_a_public_key(ctx, src):
    assert sshkey.setup(ctx, Options(from_file=src), Console()) == 0
    ssh = ctx.home / ".ssh"
    assert (
        _mode(ssh) == 0o700 and _mode(ssh / "id_ed25519") == 0o600 and _mode(ssh / "id_ed25519.pub") == 0o644
    )
    assert (ssh / "id_ed25519.pub").read_text().split()[:2] == src.with_suffix(".pub").read_text().split()[:2]


def test_a_key_from_stdin_is_installed(ctx, src):
    con = Console(stdin=src.read_bytes())
    assert sshkey.setup(ctx, Options(from_stdin=True), con) == 0
    assert (ctx.home / ".ssh/id_ed25519").read_bytes() == src.read_bytes()


# --- pasted (spec 0025) ----------------------------------------------------------------


@pytest.mark.parametrize(
    "how",
    [
        lambda key: key,
        lambda key: b"  \x1b[200~" + key.replace(b"\n", b"\r") + b"\x1b[201~",  # a terminal's own marks
        lambda key: b" ".join(key.split(b"\n")),  # a password manager that lost the line breaks
    ],
)
def test_a_pasted_key_gives_both_files(ctx, src, how):
    con = Console(
        answers=["", "", "n"], tty=True, pasted=how(src.read_bytes())
    )  # Enter, Enter: existing, paste
    assert sshkey.setup(ctx, Options(), con) == 0
    key, pub = ctx.home / ".ssh/id_ed25519", ctx.home / ".ssh/id_ed25519.pub"
    assert (_mode(key), _mode(pub)) == (0o600, 0o644)
    assert pub.read_text().split()[:2] == src.with_suffix(".pub").read_text().split()[:2]
    assert "BEGIN OPENSSH" not in con.text


def test_a_pasted_public_key_or_other_text_is_refused(ctx, src):
    con = Console(tty=True, pasted=src.with_suffix(".pub").read_bytes() + b"\x04")
    assert sshkey.setup(ctx, Options(paste=True), con) == 4 and "public key" in con.text
    assert sshkey.setup(ctx, Options(paste=True), Console(tty=True, pasted=b"hello\x04")) == 4
    assert not (ctx.home / ".ssh/id_ed25519").exists()


def test_paste_needs_a_terminal_and_no_second_source(ctx, src):
    assert sshkey.setup(ctx, Options(paste=True), Console()) == 2
    assert sshkey.setup(ctx, Options(paste=True, from_file=src), Console(tty=True)) == 2


def test_a_real_terminal_shows_nothing_of_the_pasted_key(src):
    import os
    import pty

    long = b"-----BEGIN " + b"PRIVATE KEY----- " + b"A" * 6000 + b" -----END PRIVATE KEY-----"
    code = (
        "from dotsmith.tasks.ssh_key import TerminalConsole as T; print('ready', flush=True);"
        "print('got', len(T().read_pasted()), flush=True)"
    )
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(REPO)
        os.execv(sys.executable, [sys.executable, "-c", code])
    seen = b""
    while b"ready" not in seen:
        seen += os.read(fd, 1024)
    time.sleep(0.5)  # until echo is off
    for i in range(0, len(long), 500):
        os.write(fd, long[i : i + 500])
    while b"got" not in seen or not seen.endswith(b"\n"):
        seen += os.read(fd, 1024)
    os.waitpid(pid, 0)
    assert f"got {len(long)}".encode() in seen and b"AAAA" not in seen and b"BEGIN" not in seen


def test_the_key_never_touches_a_temp_file_or_the_output(ctx, src, monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("a temp file was made")

    for name in ("mkstemp", "mkdtemp", "NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile"):
        monkeypatch.setattr(tempfile, name, boom)
    con = Console(stdin=src.read_bytes())
    assert sshkey.setup(ctx, Options(from_stdin=True), con) == 0
    body = src.read_text().splitlines()[1]
    assert body not in con.text and body not in capsys.readouterr().out
    assert {p.name for p in (ctx.home / ".ssh").iterdir()} <= {"id_ed25519", "id_ed25519.pub", "config"}


def test_a_custom_key_name_is_used(make_ctx, src):
    ctx = _ctx(make_ctx, key_name="id_work")
    assert sshkey.setup(ctx, Options(from_file=src), Console()) == 0
    assert (ctx.home / ".ssh/id_work").exists() and (ctx.home / ".ssh/id_work.pub").exists()


def test_an_invalid_key_is_removed_again_with_exit_4(ctx, tmp_path):
    bad = tmp_path / "bad"
    bad.write_text("this is not a key\n")
    assert sshkey.setup(ctx, Options(from_file=bad), Console()) == 4
    assert not (ctx.home / ".ssh/id_ed25519").exists()


def test_a_public_key_that_does_not_match_is_refused(ctx, src, tmp_path):
    other = tmp_path / "other"
    _keygen(other)
    src.with_suffix(".pub").write_text(other.with_suffix(".pub").read_text())  # wrong pair
    assert sshkey.setup(ctx, Options(from_file=src), Console()) == 4
    assert not (ctx.home / ".ssh/id_ed25519").exists()


def test_a_key_without_a_passphrase_is_offered_one_on_a_terminal(ctx, src, monkeypatch):
    calls = []
    monkeypatch.setattr(sshkey, "_run_interactive", lambda argv, **kw: calls.append(argv) or 0)
    con = Console(answers=["y"], tty=True)
    assert sshkey.setup(ctx, Options(from_file=src), con) == 0
    assert calls and calls[0][:2] == ["ssh-keygen", "-p"] and str(ctx.home / ".ssh/id_ed25519") in calls[0]
    quiet = Console(tty=False)
    other = ctx.home / "x"
    assert sshkey.setup(replace(ctx, home=other), Options(from_file=src), quiet) == 0
    assert "passphrase" in quiet.text  # no terminal: only a note


def test_an_encrypted_key_is_accepted_and_the_public_key_comes_from_its_pub_file(ctx, tmp_path):
    enc = tmp_path / "enc"
    _keygen(enc, "s3cret")
    assert sshkey.setup(ctx, Options(from_file=enc), Console(tty=False)) == 0
    assert (ctx.home / ".ssh/id_ed25519.pub").read_text().split()[:2] == enc.with_suffix(
        ".pub"
    ).read_text().split()[:2]


# --- Bitwarden -------------------------------------------------------------------------


def _item(src: Path, type_=5):
    return {
        "type": type_,
        "name": "ssh",
        "sshKey": {
            "privateKey": src.read_text(),
            "publicKey": src.with_suffix(".pub").read_text().strip(),
            "keyFingerprint": "SHA256:x",
        },
    }


@pytest.fixture
def bw(monkeypatch):
    state = {"item": None, "locked": False, "calls": []}
    monkeypatch.setattr(sshkey.shutil, "which", lambda n: "/usr/bin/bw" if n == "bw" else None)

    def fake(argv, env):
        state["calls"].append((argv, env.get("BW_SESSION")))
        if argv[:2] == ["bw", "get"]:
            if state["locked"] or not env.get("BW_SESSION"):
                return subprocess.CompletedProcess(argv, 1, "", "Vault is locked.")
            return subprocess.CompletedProcess(argv, 0, json.dumps(state["item"]), "")
        if argv[:2] == ["bw", "unlock"]:
            return subprocess.CompletedProcess(argv, 0, "SESSIONKEY", "")
        raise AssertionError(argv)

    monkeypatch.setattr(sshkey, "_bw", fake)
    return state


def test_a_bitwarden_ssh_key_item_is_installed(ctx, src, bw, monkeypatch):
    monkeypatch.setenv("BW_SESSION", "abc")
    bw["item"] = _item(src)
    assert sshkey.setup(ctx, Options(from_bitwarden="my item"), Console()) == 0
    assert (ctx.home / ".ssh/id_ed25519").read_text() == src.read_text()
    assert bw["calls"][0][0] == ["bw", "get", "item", "my item"]


def test_a_locked_vault_exits_3_without_a_terminal(ctx, src, bw):
    bw["item"] = _item(src)
    assert sshkey.setup(ctx, Options(from_bitwarden="x"), Console(tty=False)) == 3
    assert not (ctx.home / ".ssh").exists()


def test_a_locked_vault_is_unlocked_on_a_terminal(ctx, src, bw):
    bw["item"] = _item(src)
    assert sshkey.setup(ctx, Options(from_bitwarden="x"), Console(tty=True, answers=["n"])) == 0
    assert any(c[0][:2] == ["bw", "unlock"] for c in bw["calls"])
    assert bw["calls"][-1][1] == "SESSIONKEY"


def test_a_missing_bw_exits_3(ctx, monkeypatch):
    monkeypatch.setattr(sshkey.shutil, "which", lambda n: None)
    assert sshkey.setup(ctx, Options(from_bitwarden="x"), Console()) == 3


def test_a_bitwarden_item_of_another_type_exits_4(ctx, src, bw, monkeypatch):
    monkeypatch.setenv("BW_SESSION", "abc")
    bw["item"] = _item(src, type_=1)
    con = Console()
    assert sshkey.setup(ctx, Options(from_bitwarden="x"), con) == 4
    assert "type 1" in con.text and not (ctx.home / ".ssh/id_ed25519").exists()


# --- generating ------------------------------------------------------------------------


def test_generate_uses_ed25519_100_rounds_and_the_comment_and_uploads_nothing(make_ctx, monkeypatch):
    ctx = make_ctx(Config(ssh=Ssh(comment="ada@example.com")))
    calls = []

    def fake(argv, **kw):
        calls.append(argv)
        return subprocess.run([*argv, "-N", "pw"], check=False).returncode  # a passphrase, no prompt

    monkeypatch.setattr(sshkey, "_run_interactive", fake)
    con = Console(tty=True)
    assert sshkey.setup(ctx, Options(source="generate"), con) == 0
    keygen = calls[0]
    assert keygen[:5] == ["ssh-keygen", "-t", "ed25519", "-a", "100"] and "ada@example.com" in keygen
    assert not any(c[0] == "gh" for c in calls)
    assert "ssh-ed25519" in con.text and "github.com" in con.text
    assert _mode(ctx.home / ".ssh/id_ed25519") == 0o600


def test_generate_needs_a_terminal(ctx):
    assert sshkey.setup(ctx, Options(source="generate"), Console(tty=False)) == 2
    assert not (ctx.home / ".ssh/id_ed25519").exists()


# --- ssh config and the agent -----------------------------------------------------------


def test_the_config_block_is_idempotent_and_leaves_other_text_alone(ctx, src):
    ssh = ctx.home / ".ssh"
    ssh.mkdir(mode=0o700)
    (ssh / "config").write_text("Host work\n    User ada\n")
    for _ in range(2):
        sshkey.setup(ctx, Options(from_file=src, force=True), Console())
    text = (ssh / "config").read_text()
    assert text.startswith("Host work\n    User ada\n")
    assert text.count("# >>> dotsmith ssh >>>") == 1 and text.count("# <<< dotsmith ssh <<<") == 1
    assert "AddKeysToAgent yes" in text and "IdentityFile ~/.ssh/id_ed25519" in text
    assert _mode(ssh / "config") == 0o600


def test_an_agent_that_is_already_running_is_used_and_none_is_started(ctx, src, monkeypatch):
    seen = []
    monkeypatch.setenv("SSH_AUTH_SOCK", "/run/user/1/agent.sock")
    monkeypatch.setattr(sshkey, "_agent_keys", lambda: "")  # reachable, no keys loaded
    monkeypatch.setattr(sshkey, "_run_interactive", lambda argv, **kw: seen.append(argv) or 0)
    con = Console(tty=True, answers=["n"])  # no passphrase offer wanted
    assert sshkey.setup(ctx, Options(from_file=src), con) == 0
    assert ["ssh-add", str(ctx.home / ".ssh/id_ed25519")] in seen
    assert not any(a[0] == "ssh-agent" for a in seen)


def test_without_an_agent_it_says_how_and_starts_nothing(ctx, src):
    con = Console()
    assert sshkey.setup(ctx, Options(from_file=src), con) == 0
    assert "agent" in con.text


# --- status ------------------------------------------------------------------------------


def test_status_reports_each_item_and_the_exit_code(ctx, src, monkeypatch):
    con = Console()
    assert sshkey.status(ctx, con) == 1 and "missing" in con.text  # no key yet
    sshkey.setup(ctx, Options(from_file=src), Console())
    monkeypatch.setattr(sshkey, "_agent_keys", lambda: None)  # no agent
    con = Console()
    assert sshkey.status(ctx, con) == 1
    for word in ("key", "passphrase", "permissions", "agent", "config"):
        assert word in con.text
    key = ctx.home / ".ssh/id_ed25519"
    fingerprint = subprocess.run(
        ["ssh-keygen", "-lf", str(key) + ".pub"], capture_output=True, text=True, check=True
    ).stdout
    monkeypatch.setattr(sshkey, "_agent_keys", lambda: fingerprint)
    enc = Console()
    subprocess.run(
        ["ssh-keygen", "-p", "-P", "", "-N", "pw", "-f", str(key)], check=True, capture_output=True
    )
    assert sshkey.status(ctx, enc) == 0, enc.text


def test_status_finds_wrong_permissions(ctx, src):
    sshkey.setup(ctx, Options(from_file=src), Console())
    (ctx.home / ".ssh/id_ed25519").chmod(0o644)
    con = Console()
    assert sshkey.status(ctx, con) == 1 and "600" in con.text


# --- dry run, idempotence ------------------------------------------------------------------


def test_dry_run_changes_nothing_and_runs_nothing(ctx, src, bw, monkeypatch):
    for opts in (Options(from_file=src), Options(from_bitwarden="x"), Options(source="generate")):
        con = Console(tty=True)
        assert sshkey.setup(ctx, replace(opts, dry_run=True), con) == 0
        assert "would" in con.text.lower()
    assert not (ctx.home / ".ssh").exists() and bw["calls"] == []


def test_a_second_run_changes_nothing(ctx, src):
    sshkey.setup(ctx, Options(from_file=src), Console())
    ssh = ctx.home / ".ssh"
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in ssh.iterdir()}
    assert sshkey.setup(ctx, Options(from_file=src), Console()) == 0
    assert {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in ssh.iterdir()} == before


# --- apply and WSL ---------------------------------------------------------------------------


def test_apply_generates_only_when_the_config_says_generate(make_ctx, monkeypatch):
    ran = []
    monkeypatch.setattr("dotsmith.tasks.ssh.run", lambda argv, **kw: ran.append(argv))
    for source in ("ask", "existing"):
        ctx = _ctx(make_ctx, key_source=source)
        assert SshTask().plan(ctx) == []
        assert any("dotsmith ssh" in n for n in ctx.notes)
    ctx = _ctx(make_ctx, key_source="generate")
    changes = SshTask().plan(ctx)
    assert len(changes) == 1
    changes[0].apply()
    assert ran and ran[0][:2] == ["ssh-keygen", "-q"]


def test_apply_never_touches_an_existing_key(make_ctx):
    ctx = _ctx(make_ctx, key_source="generate")
    (ctx.home / ".ssh").mkdir()
    (ctx.home / ".ssh/id_ed25519").write_text("mine\n")
    assert SshTask().plan(ctx) == []


def test_on_wsl_a_master_key_needs_allow_master(make_ctx, src):
    ctx = _ctx(make_ctx)
    ctx.facts = replace(FACTS, wsl=True)
    con = Console()
    assert sshkey.setup(ctx, Options(from_file=src), con) == 2
    assert "--allow-master" in con.text and not (ctx.home / ".ssh/id_ed25519").exists()
    assert sshkey.setup(ctx, Options(from_file=src, allow_master=True), Console()) == 0


# --- the command line ---------------------------------------------------------------------------


def _main(repo, *argv):
    from dotsmith.cli import main as cli

    return cli.main(["--config", str(layout.config_file(repo)), *argv])


def test_ssh_installs_a_key_from_a_file(repo, src, tmp_path, capsys):
    assert _main(repo, "ssh", "--from-file", str(src)) == 0
    assert (tmp_path / "home/.ssh/id_ed25519").read_text() == src.read_text()
    assert src.read_text().splitlines()[1] not in capsys.readouterr().out


def test_ssh_status_exits_1_when_there_is_no_key(repo, capsys):
    assert _main(repo, "ssh", "status") == 1
    assert "missing" in capsys.readouterr().out


def test_ssh_usage_errors_exit_2(repo, src, tmp_path):
    assert _main(repo, "ssh", "nope") == 2
    assert _main(repo, "ssh", "--existing", "--generate") == 2
    assert _main(repo, "ssh", "--generate", "--from-file", str(src)) == 2
    assert _main(repo, "ssh", "--existing") == 2  # no source, no terminal
    assert _main(repo, "ssh") == 2  # ask, no terminal
    assert not (tmp_path / "home/.ssh").exists()


def test_ssh_dry_run_changes_nothing(repo, src, tmp_path, capsys):
    assert _main(repo, "ssh", "--from-file", str(src), "--dry-run") == 0
    assert "would" in capsys.readouterr().out and not (tmp_path / "home/.ssh").exists()


def test_ssh_force_replaces_an_existing_key_after_a_backup(repo, src, tmp_path):
    ssh = tmp_path / "home/.ssh"
    ssh.mkdir(parents=True, mode=0o700)
    (ssh / "id_ed25519").write_text("old\n")
    assert _main(repo, "ssh", "--from-file", str(src)) == 0  # not overwritten
    assert (ssh / "id_ed25519").read_text() == "old\n"
    assert _main(repo, "ssh", "--from-file", str(src), "--force") == 0
    assert (ssh / "id_ed25519").read_text() == src.read_text() and list(ssh.glob("id_ed25519.bak-*"))


def test_ssh_is_a_command_and_completes():
    from dotsmith.cli import main as cli

    assert "ssh" in cli.COMMANDS


def test_ssh_on_a_fresh_machine_does_not_save_a_profile(repo, src):
    """`dotsmith ssh` is often the first thing run: it must not skip the first-run questions."""
    assert not (repo / "profile.yaml").exists()
    _main(repo, "ssh", "--from-file", str(src))
    _main(repo, "ssh", "status")
    assert not (repo / "profile.yaml").exists()
