"""`dotsmith ssh` (spec 0017): put the user's SSH key in place on this machine.

Either the user's EXISTING key (pasted, or from a file, stdin or Bitwarden) or a NEW one, with the right
folder and permissions, a passphrase, and an ssh config block so an agent picks it up. The
private key lives only in memory and at its final path: no temp file, never printed.

Exit codes: 0 done or nothing to do, 1 `status` found a problem, 2 usage (or no terminal),
3 Bitwarden unavailable or locked, 4 the key is invalid or the wrong kind of item.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import termios
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from .base import Context

OK, PROBLEM, USAGE, BITWARDEN, INVALID = 0, 1, 2, 3, 4
BEGIN, END = "# >>> dotsmith ssh >>>", "# <<< dotsmith ssh <<<"
KEY_END = re.compile(rb"-----END [A-Z0-9 ]*PRIVATE KEY-----")
KEY_TEXT = re.compile(
    rb"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----)(.*?)(-----END [A-Z0-9 ]*PRIVATE KEY-----)", re.S
)
PASTE_MAX = 64_000  # far more than any key
GITHUB_NEW_KEY = "https://github.com/settings/ssh/new"
DEPRECATED = (
    "ssh.generate_key is deprecated: use ssh.key_source (ask | existing | generate). "
    "Your old setting was read as "
)


class SshError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Options:
    source: str | None = None  # "existing" | "generate" | None (config, then ask)
    from_file: Path | None = None
    from_bitwarden: str | None = None
    from_stdin: bool = False
    paste: bool = False
    force: bool = False
    dry_run: bool = False
    allow_master: bool = False


class Console(Protocol):
    tty: bool

    def say(self, message: str) -> None: ...
    def ask(self, question: str) -> str: ...
    def read_stdin(self) -> bytes: ...
    def read_pasted(self) -> bytes: ...


class TerminalConsole:
    """The real terminal. Prompts read from the terminal itself, so they work when stdin
    carries the key."""

    def __init__(self) -> None:
        self.tty = sys.stdout.isatty() and _has_terminal()

    def say(self, message: str) -> None:
        print(message, file=sys.stderr if message.startswith("error:") else sys.stdout)

    def ask(self, question: str) -> str:
        print(question, end=" ", flush=True)
        if sys.stdin.isatty():
            return sys.stdin.readline().strip()
        with open("/dev/tty") as tty:
            return tty.readline().strip()

    def read_stdin(self) -> bytes:
        return sys.stdin.buffer.read()

    def read_pasted(self) -> bytes:
        """What is pasted, up to the end of a private key, without showing it. Read raw: a terminal cuts
        a line at 4096 characters otherwise, which a key pasted as one line can exceed."""
        fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
        try:
            before = termios.tcgetattr(fd)
            quiet = termios.tcgetattr(fd)
            quiet[3] &= ~(termios.ECHO | termios.ICANON)  # Ctrl-C still stops it
            data = b""
            try:
                termios.tcsetattr(fd, termios.TCSADRAIN, quiet)
                while not KEY_END.search(data) and b"\x04" not in data and len(data) < PASTE_MAX:
                    got = os.read(fd, 4096)
                    if not got:
                        break
                    data += got
            finally:
                termios.tcsetattr(fd, termios.TCSAFLUSH, before)  # and drop what came after the key
        finally:
            os.close(fd)
        print()
        return data


def _has_terminal() -> bool:
    try:
        with open("/dev/tty"):
            return True
    except OSError:
        return False


# --- running things (the seams the tests use) ----------------------------------------------


def _run_interactive(argv: list[str], **kwargs) -> int:
    """A command that talks to the user's terminal (passphrase prompts)."""
    return subprocess.run(argv, check=False, **kwargs).returncode


def _bw(argv: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run `bw`. `unlock` keeps stderr on the terminal so its password prompt shows."""
    unlock = argv[:2] == ["bw", "unlock"]
    return subprocess.run(
        argv,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=None if unlock else subprocess.PIPE,
        check=False,
    )


def _agent_keys() -> str | None:
    """`ssh-add -l` output of the running agent ("" when it holds no keys); None without one."""
    if not os.environ.get("SSH_AUTH_SOCK"):
        return None
    try:
        result = subprocess.run(["ssh-add", "-l"], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return None
    return result.stdout if result.returncode in (0, 1) else None


# --- the entry points ----------------------------------------------------------------------


def warn_deprecated(ctx: Context) -> None:
    """Say once per machine that the old `generate_key` setting was read."""
    if ctx.config.ssh.deprecated and not ctx.state.get("ssh_generate_key_warned"):
        ctx.note(DEPRECATED + f"{ctx.config.ssh.key_source!r}.")
        ctx.state.put("ssh_generate_key_warned", True)


def setup(ctx: Context, opts: Options, con: Console) -> int:
    try:
        return _setup(ctx, opts, con)
    except SshError as exc:
        con.say(f"error: {exc}")
        return exc.code


def status(ctx: Context, con: Console) -> int:
    path = _key_path(ctx)
    pub = path.with_name(path.name + ".pub")
    shown = ctx.show(path)
    problems = 0

    def report(ok: bool, label: str, detail: str) -> None:
        nonlocal problems
        problems += not ok
        con.say(f"  {'ok  ' if ok else 'FAIL'} {label}: {detail}")

    if not path.exists():
        report(False, "key", f"{shown} is missing (run `dotsmith ssh`)")
        return PROBLEM
    report(True, "key", shown)
    state, _ = _derive_public(path)
    report(
        state == "encrypted",
        "passphrase",
        {
            "encrypted": "the key is encrypted",
            "plain": f"none: add one with `ssh-keygen -p -f {shown}`",
            "invalid": "the file is not a usable private key",
        }[state],
    )
    wrong = _wrong_modes(path)
    report(not wrong, "permissions", "ok (700 / 600 / 644)" if not wrong else "; ".join(wrong))
    text = (ctx.home / ".ssh" / "config").read_text() if (ctx.home / ".ssh" / "config").exists() else ""
    report(
        BEGIN in text and f"IdentityFile ~/.ssh/{path.name}" in text,
        "config",
        "~/.ssh/config has the dotsmith block" if BEGIN in text else "no dotsmith block in ~/.ssh/config",
    )
    keys = _agent_keys()
    fingerprint = _fingerprint(pub)
    if keys is None:
        report(False, "agent", "no ssh-agent reachable (SSH_AUTH_SOCK is not set)")
    elif not fingerprint:
        report(False, "agent", f"cannot read {ctx.show(pub)} to look the key up")
    else:
        report(
            fingerprint in keys, "agent", "key loaded" if fingerprint in keys else "key not loaded (ssh-add)"
        )
    return PROBLEM if problems else OK


# --- setup ------------------------------------------------------------------------------------


def _key_path(ctx: Context) -> Path:
    return ctx.home / ".ssh" / ctx.config.ssh.key_name


def _setup(ctx: Context, opts: Options, con: Console) -> int:
    given = [x for x in (opts.from_file, opts.from_bitwarden, opts.from_stdin, opts.paste) if x]
    if len(given) > 1:
        raise SshError(USAGE, "give one of --paste, --from-file, --from-stdin, --from-bitwarden")
    if opts.paste and not con.tty and not opts.dry_run:
        raise SshError(USAGE, "--paste needs a terminal; in a script, use --from-stdin")
    if given and opts.source == "generate":
        raise SshError(USAGE, "--generate can't be combined with a key to install")
    warn_deprecated(ctx)
    path = _key_path(ctx)
    pub = path.with_name(path.name + ".pub")

    if (path.exists() or path.is_symlink()) and not opts.force:
        return _report_existing(ctx, path, pub, opts, con)

    source, opts = _choose(ctx, opts, bool(given), con)
    if source == "existing" and ctx.facts.wsl and not opts.allow_master:
        raise SshError(
            USAGE,
            "this is WSL, a Windows machine: installing your main key here needs --allow-master "
            "(or use --generate for a separate key)",
        )
    if source == "ask":  # a dry run of the question
        con.say("would ask: use an existing key or generate a new one?")
        return OK
    if source == "generate" and not con.tty and not opts.dry_run:
        raise SshError(USAGE, "generating a key asks for a passphrase and needs a terminal")
    if opts.dry_run:
        return _dry_run(ctx, opts, source, path, con)

    key = _read_key(opts, con) if source == "existing" else None  # before anything is changed
    if (path.exists() or path.is_symlink()) and opts.force:
        _backup(path, pub, con)
    _make_dir(ctx.home / ".ssh")

    if key is None:
        _generate(ctx, path, pub, con)
    else:
        _install_existing(ctx, key, path, pub, con)
    _ensure_config(ctx.home / ".ssh" / "config", path.name)
    con.say(f"updated {ctx.show(ctx.home / '.ssh' / 'config')}")
    _agent(ctx, path, pub, con)
    return OK


def _choose(ctx: Context, opts: Options, has_source: bool, con: Console) -> tuple[str, Options]:
    """(existing | generate, options with the key's source filled in), or "ask" in a dry run
    that would have to ask. Order: flags, then `ssh.key_source`, then the question."""
    chosen = opts.source or ("existing" if has_source else None)
    if chosen is None and ctx.config.ssh.key_source != "ask":
        chosen = ctx.config.ssh.key_source
    if chosen is None:
        if ctx.facts.wsl and not opts.allow_master:
            con.say(
                "WSL is a Windows machine: making a separate key here instead of installing your main one"
            )
            return "generate", opts
        if opts.dry_run:
            return "ask", opts
        if not con.tty:
            raise SshError(
                USAGE,
                "no terminal to ask on: pass --existing or --generate (or a source such as --from-file), "
                "or set ssh.key_source",
            )
        answer = con.ask("Use an existing key or generate a new one? [E]xisting / [g]enerate:").lower()
        chosen = "generate" if answer.startswith("g") else "existing"
    if chosen == "existing" and not has_source and not opts.dry_run:
        opts = _ask_source(opts, con)
    return chosen, opts


def _ask_source(opts: Options, con: Console) -> Options:
    """`existing` without a source flag: ask where the key is (a terminal is needed)."""
    if not con.tty:
        raise SshError(USAGE, "give the key with --from-file, --from-stdin or --from-bitwarden")
    where = con.ask("[p]aste it, read it from a [f]ile, or get it from [b]itwarden? [P/f/b]:").lower()
    if where.startswith("b"):
        return replace(opts, from_bitwarden=con.ask("Bitwarden item name or id:"))
    if where.startswith("f"):
        return replace(opts, from_file=Path(con.ask("Path to the private key file:")).expanduser())
    return replace(opts, paste=True)


def _report_existing(ctx: Context, path: Path, pub: Path, opts: Options, con: Console) -> int:
    """A key is already there: never overwrite or generate; only repair permissions."""
    shown = ctx.show(path)
    wrong = _wrong_modes(path)
    if wrong and opts.dry_run:
        con.say(f"would repair permissions: {'; '.join(wrong)}")
    elif wrong:
        _repair_modes(path)
        con.say(f"repaired permissions: {'; '.join(wrong)}")
    con.say(f"{shown} already exists: left as it is (--force replaces it, after a backup)")
    return OK


def _dry_run(ctx: Context, opts: Options, source: str, path: Path, con: Console) -> int:
    say = con.say
    if source == "generate":
        say(
            f"would run: ssh-keygen -t ed25519 -a 100 -C {_comment(ctx)} -f {ctx.show(path)} "
            "(asks for a passphrase)"
        )
    else:
        where = (
            f"file {opts.from_file}"
            if opts.from_file
            else f"Bitwarden item {opts.from_bitwarden!r} (bw)"
            if opts.from_bitwarden
            else "stdin"
            if opts.from_stdin
            else "what you paste"
            if opts.paste
            else "the source you name when asked"
        )
        say(f"would read the key from {where}")
        say(
            f"would write {ctx.show(path)} (600) and {ctx.show(path)}.pub (644) "
            "after checking it with ssh-keygen -y"
        )
        say("would offer to add a passphrase if it has none")
    if (path.exists() or path.is_symlink()) and opts.force:
        say(f"would back {ctx.show(path)} up with a timestamp first")
    say(f"would make {ctx.show(ctx.home / '.ssh')} (700) and add the dotsmith block to its config")
    say("would use the running ssh-agent if there is one (ssh-add), and start none")
    return OK


def _backup(path: Path, pub: Path, con: Console) -> None:
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    for src, name in ((path, f"{path.name}.bak-{stamp}"), (pub, f"{path.name}.bak-{stamp}.pub")):
        if src.exists() or src.is_symlink():
            shutil.copy2(src, src.with_name(name))
            src.unlink()
            con.say(f"backed up {src.name} as {name}")
    for backup in path.parent.glob(f"{path.name}.bak-{stamp}"):
        backup.chmod(0o600)


def _make_dir(directory: Path) -> None:
    subprocess.run(["install", "-d", "-m", "700", str(directory)], check=True)
    directory.chmod(0o700)


def _comment(ctx: Context) -> str:
    return ctx.config.ssh.comment or ctx.config.user.email or f"{ctx.facts.user}@dotfiles"


# --- an existing key ---------------------------------------------------------------------------


def _install_existing(
    ctx: Context, key: tuple[bytes, str | None], path: Path, pub: Path, con: Console
) -> None:
    data, supplied = key
    old = os.umask(0o077)
    try:
        # The key goes to its final path through a pipe: never a temp file, never an argument.
        done = subprocess.run(
            ["install", "-m", "600", "/dev/stdin", str(path)], input=data, capture_output=True, check=False
        )
    finally:
        os.umask(old)
    if done.returncode:
        raise SshError(INVALID, f"could not write {ctx.show(path)}")
    state, derived = _derive_public(path)
    if state == "invalid":
        path.unlink(missing_ok=True)
        raise SshError(INVALID, "that is not a usable private key (ssh-keygen could not read it)")
    if state == "encrypted" and derived is None and con.tty:
        derived = _derive_with_prompt(path)
    final = derived or supplied
    if derived and supplied and _blob(derived) != _blob(supplied):
        path.unlink(missing_ok=True)
        raise SshError(
            INVALID, "the public key you gave does not belong to this private key; nothing was kept"
        )
    if final:
        pub.write_text(final.strip() + "\n")
        pub.chmod(0o644)
        if not derived:
            con.say("note: the public key was not checked against the private key (it is encrypted)")
    else:
        con.say(
            f"note: no public key written: make it with `ssh-keygen -y -f {ctx.show(path)} > {ctx.show(pub)}`"
        )
    con.say(f"installed {ctx.show(path)}")
    if state == "plain":
        _offer_passphrase(ctx, path, con)


def _read_key(opts: Options, con: Console) -> tuple[bytes, str | None]:
    """The private key's bytes, and a public key that came with it (to check against)."""
    supplied: str | None = None
    if opts.from_file:
        try:
            data = opts.from_file.read_bytes()
        except OSError as exc:
            raise SshError(INVALID, f"cannot read {opts.from_file}: {exc.strerror}") from None
        sibling = opts.from_file.with_name(opts.from_file.name + ".pub")
        if sibling.exists():
            supplied = sibling.read_text()
    elif opts.from_stdin:
        data = con.read_stdin()
    elif opts.paste:
        con.say(
            "Paste the private key, from -----BEGIN to -----END. "
            "It is not shown; the public key is made from it."
        )
        data = _pasted(con.read_pasted())
    else:
        text, supplied = _from_bitwarden(str(opts.from_bitwarden), con)
        data = text.encode()
    data = data.replace(b"\r\n", b"\n")
    if not data.strip():
        raise SshError(INVALID, "the key is empty")
    return (data if data.endswith(b"\n") else data + b"\n"), supplied


def _pasted(data: bytes) -> bytes:
    """The private key in what was pasted, with its line breaks as they belong."""
    found = KEY_TEXT.search(data.replace(b"\r", b"\n"))
    if not found:
        if re.search(rb"\b(ssh-(ed25519|rsa|dss)|ecdsa-sha2-\S+) AAAA", data):
            raise SshError(INVALID, "that is a public key; paste the private one (it starts with -----BEGIN)")
        raise SshError(
            INVALID, "that is not a private key (it goes from -----BEGIN to -----END); nothing changed"
        )
    begin, body, end = found.groups()
    if b"\n" not in body.strip() and b"ENCRYPTED" not in body:  # the line breaks were lost on the way
        text = b"".join(body.split())
        body = b"\n" + b"\n".join(text[i : i + 70] for i in range(0, len(text), 70)) + b"\n"
    return begin + body + end + b"\n"


def _from_bitwarden(item: str, con: Console) -> tuple[str, str | None]:
    if not shutil.which("bw"):
        raise SshError(BITWARDEN, "the Bitwarden CLI (`bw`) is not installed")
    env = dict(os.environ)
    if not env.get("BW_SESSION"):
        if not con.tty:
            raise SshError(BITWARDEN, "the vault is locked: run `export BW_SESSION=$(bw unlock --raw)` first")
        unlocked = _bw(["bw", "unlock", "--raw"], env)
        if unlocked.returncode or not unlocked.stdout.strip():
            raise SshError(BITWARDEN, "could not unlock the vault")
        env["BW_SESSION"] = unlocked.stdout.strip()
    got = _bw(["bw", "get", "item", item], env)
    if got.returncode:
        reason = (
            "the vault is locked" if "locked" in (got.stderr or "").lower() else "bw could not get that item"
        )
        raise SshError(BITWARDEN, f"{reason} (item {item!r})")
    try:
        data = json.loads(got.stdout)
    except ValueError:
        raise SshError(INVALID, f"bw returned something that is not an item (item {item!r})") from None
    # Bitwarden's own model: an SSH key item has type 5 and the key at sshKey.privateKey.
    if data.get("type") != 5:
        raise SshError(INVALID, f"item {item!r} is type {data.get('type')}, not an SSH key (5)")
    key = (data.get("sshKey") or {}).get("privateKey")
    if not key:
        raise SshError(INVALID, f"item {item!r} has no private key")
    return key, (data.get("sshKey") or {}).get("publicKey") or None


def _derive_public(path: Path) -> tuple[str, str | None]:
    """("plain", public key) | ("encrypted", None) | ("invalid", None), without prompting."""
    result = subprocess.run(
        ["ssh-keygen", "-y", "-P", "", "-f", str(path)], capture_output=True, text=True, check=False
    )
    if result.returncode == 0 and result.stdout.strip():
        return "plain", result.stdout.strip()
    return ("encrypted", None) if "passphrase" in result.stderr.lower() else ("invalid", None)


def _derive_with_prompt(path: Path) -> str | None:
    """The public key of an encrypted key; ssh-keygen asks for the passphrase on the terminal."""
    result = subprocess.run(
        ["ssh-keygen", "-y", "-f", str(path)], stdout=subprocess.PIPE, text=True, check=False
    )
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


def _blob(public: str) -> tuple[str, ...]:
    return tuple(public.split()[:2])


def _offer_passphrase(ctx: Context, path: Path, con: Console) -> None:
    shown = ctx.show(path)
    if not con.tty:
        con.say(f"note: this key has no passphrase: add one with `ssh-keygen -p -f {shown}`")
        return
    question = "This key has no passphrase. Add one to this copy? (the public key stays the same) [Y/n]:"
    wanted = con.ask(question).lower() in ("", "y", "yes")
    if wanted and _run_interactive(["ssh-keygen", "-p", "-f", str(path)]):
        con.say(f"note: the passphrase was not changed: try `ssh-keygen -p -f {shown}`")


# --- a new key ---------------------------------------------------------------------------------


def _generate(ctx: Context, path: Path, pub: Path, con: Console) -> None:
    argv = ["ssh-keygen", "-t", "ed25519", "-a", "100", "-C", _comment(ctx), "-f", str(path)]
    if _run_interactive(argv) or not pub.exists():
        raise SshError(INVALID, "ssh-keygen did not make a key")
    con.say(f"made {ctx.show(path)} (passphrase-protected). Your public key:")
    con.say(pub.read_text().strip())
    con.say(f"Add it to GitHub: {GITHUB_NEW_KEY}  or  gh ssh-key add {ctx.show(pub)}  (nothing was uploaded)")


# --- permissions, config, agent ----------------------------------------------------------------


def _wrong_modes(path: Path) -> list[str]:
    pub = path.with_name(path.name + ".pub")
    wrong = []
    for item, want, label in ((path.parent, 0o700, "folder"), (path, 0o600, "key"), (pub, 0o644, ".pub")):
        if not item.exists():
            continue
        mode = stat.S_IMODE(item.stat().st_mode)
        bad = mode != want if label != ".pub" else bool(mode & 0o133)
        if bad:
            wrong.append(f"{label} is {mode:o}, should be {want:o}")
    return wrong


def _repair_modes(path: Path) -> None:
    pub = path.with_name(path.name + ".pub")
    path.parent.chmod(0o700)
    path.chmod(0o600)
    if pub.exists():
        pub.chmod(0o644)


def block_text(name: str) -> str:
    return f"{BEGIN}\nHost *\n    AddKeysToAgent yes\n    IdentityFile ~/.ssh/{name}\n{END}\n"


def _ensure_config(config: Path, name: str) -> bool:
    """Add or refresh the marked block in ~/.ssh/config; everything outside it is untouched."""
    block = block_text(name)
    text = config.read_text() if config.exists() else ""
    start, end = text.find(BEGIN), text.find(END)
    if start != -1 and end > start:
        new = text[:start] + block + text[end + len(END) :].lstrip("\n")
    else:
        new = text + ("\n" if text and not text.endswith("\n\n") else "") + block
    if new != text:
        old = os.umask(0o077)
        try:
            config.write_text(new)
        finally:
            os.umask(old)
    config.chmod(0o600)
    return new != text


def _fingerprint(pub: Path) -> str:
    if not pub.exists():
        return ""
    result = subprocess.run(["ssh-keygen", "-lf", str(pub)], capture_output=True, text=True, check=False)
    parts = result.stdout.split()
    return parts[1] if result.returncode == 0 and len(parts) > 1 else ""


def _agent(ctx: Context, path: Path, pub: Path, con: Console) -> None:
    """Use the agent that is already running (system agent, gnome-keyring); never start one."""
    keys = _agent_keys()
    if keys is None:
        con.say(
            "no ssh-agent is running: your desktop's agent usually starts at login, or run "
            '`eval "$(ssh-agent -s)"`. AddKeysToAgent will load the key the first time it is used.'
        )
        return
    fingerprint = _fingerprint(pub)
    if fingerprint and fingerprint in keys:
        con.say("the key is already loaded in the ssh-agent")
    elif con.tty:
        _run_interactive(["ssh-add", str(path)])
    else:
        con.say(f"note: load it into the agent with `ssh-add {ctx.show(path)}`")
