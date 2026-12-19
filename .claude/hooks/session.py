#!/usr/bin/env python3
"""SessionStart hook (spec 0020): print where the work stands. Its stdout is added to the agent's context."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def main() -> int:
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ".").resolve()
    sys.path.insert(0, str(root))
    try:
        from tools import workflow
    except ImportError:
        return 0
    lines = [
        f"Branch: {workflow.branch(root)}",
        "Read docs/architecture.md first (scopes, layers, order of work); AGENTS.md has the rules.",
    ]
    named = workflow.active_spec(root)
    if not named:
        lines.append(
            "Active spec: none. A change beyond a data edit needs one (spec skill), "
            "then its path goes in .claude/active-spec."
        )
    elif not (root / named).is_file():
        lines.append(f"Active spec: {named} (missing file: fix .claude/active-spec).")
    else:
        spec = root / named
        lines.append(f"Active spec: {named} (Status: {workflow.status(spec) or 'missing'})")
        pending = workflow.pending_docs(root, spec)
        lines.append(
            f"Docs still to update before code: {', '.join(pending)}"
            if pending
            else "Docs to update: all changed."
        )
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
