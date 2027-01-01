"""Keep the dotsmith skill linked into the AI tools found (spec 0012), when the machine's
profile says yes (`ai_skill`, asked once on the first run)."""

from __future__ import annotations

from functools import partial
from pathlib import Path

from dotsmith.host.fsops import remove_block, upsert_block, write_if_changed

from . import skill_links
from .base import Change, Context, Task


class Skill(Task):
    name = "skill"
    summary = "Link the dotsmith skill into the AI tools on this machine (Claude Code, Codex, Cursor, ...)"

    def enabled(self, ctx: Context) -> bool:
        return bool(ctx.config.ai_tools)

    def plan(self, ctx: Context) -> list[Change]:
        wanted = ctx.config.profile.ai_skill if ctx.config.profile else True
        state = skill_links.status(ctx)
        if not wanted:
            links = [Change("remove the dotsmith skill links", partial(skill_links.remove, ctx))]
            return (links if skill_links._existing(ctx) else []) + _instructions(ctx, "")
        changes = []
        if state["tools"] and (state["missing"] or state["stale"]):
            summary = f"link the dotsmith skill for {', '.join(state['tools'])}"
            changes.append(Change(summary, partial(skill_links.install, ctx)))
        text = ctx.config.ai_instructions.text.strip() if state["tools"] else ""
        return changes + _instructions(ctx, text)


def _instructions(ctx: Context, text: str) -> list[Change]:
    """The marked line in the assistants' global instructions (spec 0036); without ``text`` it goes."""
    if not ctx.config.ai_instructions.file:
        return []
    path = skill_links._path(ctx.home, ctx.config.ai_instructions.file)
    if path.is_symlink() or not path.parent.is_dir():
        return []  # somebody manages that file, or the assistant that reads it isn't here
    current = Path(path).read_text() if path.is_file() else ""
    want = upsert_block(current, text, comment="<!--") if text else remove_block(current, comment="<!--")
    if want == current:
        return []
    verb = "add the line about dotsmith to" if text else "remove the line about dotsmith from"
    return [Change(f"{verb} {ctx.show(path)}", partial(write_if_changed, path, want))]
