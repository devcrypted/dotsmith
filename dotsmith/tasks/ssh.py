"""An ed25519 SSH key for this machine, only when `ssh.key_source` is `generate` (spec 0017).

Anything else is left to `dotsmith ssh`, which asks whether to use the user's existing key or
make a new one. A key that already exists is never touched.
"""

from __future__ import annotations

from functools import partial

from dotsmith.core.config import Named
from dotsmith.host.system import run

from .base import Change, Context, Task
from .ssh_key import warn_deprecated


class Ssh(Task):
    name = "ssh"
    summary = "Generate ~/.ssh/id_ed25519 when ssh.key_source is `generate` and no key exists"
    once = True

    def enabled(self, ctx: Context) -> bool:
        return True  # the package is always wanted: `dotsmith ssh` needs it too

    def packages(self, ctx: Context) -> list[Named]:
        return [Named(apt="openssh-client", dnf="openssh-clients")]

    def fingerprint(self, ctx: Context) -> object:
        return {"source": ctx.config.ssh.key_source, "name": ctx.config.ssh.key_name}

    def plan(self, ctx: Context) -> list[Change]:
        warn_deprecated(ctx)
        key = ctx.home / ".ssh" / ctx.config.ssh.key_name
        if key.exists() or key.is_symlink():
            return []
        if ctx.config.ssh.key_source != "generate":
            ctx.note(
                f"No SSH key at {ctx.show(key)}: run `dotsmith ssh` "
                "to install your existing key or make a new one"
            )
            return []
        return [Change(f"generate {ctx.show(key)}", partial(_keygen, ctx))]


def _keygen(ctx: Context) -> None:
    ssh_dir = ctx.home / ".ssh"
    ssh_dir.mkdir(mode=0o700, exist_ok=True)
    key = ssh_dir / ctx.config.ssh.key_name
    comment = ctx.config.ssh.comment or ctx.config.user.email or f"{ctx.facts.user}@dotfiles"
    run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", comment, "-f", str(key)])
    ctx.note(
        f"New SSH public key: {ctx.show(key)}.pub (add it to GitHub with `gh ssh-key add`); "
        f"it has no passphrase: add one with `ssh-keygen -p -f {ctx.show(key)}`"
    )
