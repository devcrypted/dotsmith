#!/usr/bin/env python3
"""PreToolUse hook (spec 0020): refuse an edit that skips the order of work.

Spec first, docs second, tests third, code last. Reads Claude Code's JSON payload on stdin; a refusal
exits 2 with the reason on stderr (the agent sees it and fixes the order). Anything it cannot read
or does not govern is allowed: a broken hook must never stop a person working.

The owner can switch it off for a shell: `DOTSMITH_GUARD=off`. An agent never does.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
LOCAL = {".claude/active-spec", ".claude/settings.local.json"}  # per-checkout state, never governed


def deny(reason: str) -> int:
    print(f"BLOCKED by .claude/hooks/guard.py: {reason}", file=sys.stderr)
    return 2


def check(root: Path, rel: str, scopes, workflow) -> str | None:
    data = scopes.load(root)
    scope = scopes.scope_of(rel, data)
    if scope is None:
        return (
            f"{rel} is in no scope. A new top-level file or folder is added to .github/scopes.toml and "
            "docs/architecture.md first (then to its scope's rules file)."
        )
    if scope["gate"] == "free":
        return None
    named = workflow.active_spec(root)
    if not named:
        return (
            f"{rel} is in the {scope['id']} scope, which needs an approved spec first. Use the spec skill: "
            "write docs/specs/NNNN-<slug>.md, get it approved, put its path in .claude/active-spec."
        )
    spec = root / named
    if not spec.is_file():
        return f".claude/active-spec names {named}, which does not exist."
    if workflow.status(spec) != "approved":
        return (
            f"{named} is `Status: {workflow.status(spec) or 'missing'}`; it must be `approved` before code."
        )
    pending = workflow.pending_docs(root, spec)
    if pending:
        return (
            f"Docs first: {named} lists docs that are not changed yet: {', '.join(pending)}. "
            "Update them (as if the work were done), then edit this file."
        )
    if scope["gate"] == "tdd" and not scopes.in_test_dir(rel, scope):
        tested = any(scopes.in_test_dir(f, scope) for f in workflow.changed(root))
        if not tested:
            return (
                f"Tests first: write the failing test under {scope['test_dir']} (and see it fail) before "
                f"editing {rel}."
            )
    return None


def main() -> int:
    if os.environ.get("DOTSMITH_GUARD") == "off":
        return 0
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0
    if payload.get("tool_name") not in EDIT_TOOLS:
        return 0
    args = payload.get("tool_input") or {}
    target = args.get("file_path") or args.get("notebook_path")
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or ".").resolve()
    if not target:
        return 0
    sys.path.insert(0, str(root))
    try:
        from tools import scopes, workflow
    except ImportError:
        return 0  # a checkout without tools/ has nothing to enforce
    try:
        rel = Path(target).resolve().relative_to(root).as_posix()
    except ValueError:
        return 0  # outside this project
    if rel in LOCAL:
        return 0
    try:
        reason = check(root, rel, scopes, workflow)
    except (OSError, KeyError, ValueError) as exc:  # a broken map or spec must not lock everyone out
        print(f"guard.py: skipped, could not read the rules ({exc})", file=sys.stderr)
        return 0
    return deny(reason) if reason else 0


if __name__ == "__main__":
    raise SystemExit(main())
