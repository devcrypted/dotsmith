"""Generated env/PATH/alias/abbr snippets in ~/.config/dotsmith/shell/."""

from __future__ import annotations

from functools import partial

from dotsmith.core.render import generated_files
from dotsmith.host.fsops import write_if_changed

from .base import Change, Context, Task


class ShellEnv(Task):
    name = "shellenv"
    summary = "Render `aliases`, `env`, `path` and `mask` into bash/zsh and fish snippets"

    def plan(self, ctx: Context) -> list[Change]:
        directory = ctx.home / ".config" / "dotsmith" / "shell"
        changes = []
        for name, content in generated_files(ctx.config, ctx.home).items():
            path = directory / name
            if not path.is_file() or path.read_text() != content:
                changes.append(Change(f"write {ctx.show(path)}", partial(write_if_changed, path, content)))
        return changes
