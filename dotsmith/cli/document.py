"""`--json` (spec 0036): whatever a command prints, standard output gets one JSON document.

While a command runs, its text goes to a buffer and questions are off. The document is what it handed to
`emit`; a command that hands over nothing gets one made of its text.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from collections.abc import Callable
from typing import Any

from dotsmith.commands import onboard

_running = False
_made: list[dict[str, Any]] = []
_errors: list[str] = []


def emit(document: dict[str, Any]) -> None:
    """Hand over the command's document; the last one counts. Outside `run` it is printed right away."""
    if _running:
        _made.append(document)
    else:
        print(json.dumps(document, indent=2), flush=True)


def error(message: str) -> None:
    _errors.append(message)


def run(command: Callable[[], int]) -> int:
    """Run ``command`` and print its one document."""
    global _running
    _made.clear()
    _errors.clear()
    text, real = io.StringIO(), sys.stdout
    _running, onboard.asking = True, False
    try:
        with contextlib.redirect_stdout(text):
            code = command()
    finally:
        _running, onboard.asking = False, True
    said = text.getvalue().strip()
    if _made:
        document = _made[-1]
        if said:
            print(said, file=sys.stderr)
    else:
        document = {"ok": code == 0, "messages": said.splitlines()}
    if _errors:
        document = {**document, "error": "\n".join(_errors)}
    print(json.dumps(document, indent=2), file=real, flush=True)
    return code
