"""Which version runs here, and whether a newer one is out (spec 0027)."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from dotsmith.host import layout, system

DAY = 24 * 60 * 60
TIMEOUT = 3  # seconds: a check must never hold a command up
VERSION = re.compile(r"\d{1,5}\.\d{1,5}\.\d{1,5}")


def installed(repo: Path) -> str:
    """The version of the code in this checkout; "" when its pyproject.toml doesn't say."""
    try:
        found = re.search(r'^version = "([^"]+)"$', layout.project_file(repo).read_text(), re.M)
    except OSError:
        return ""
    return found[1] if found else ""


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split(".")) if VERSION.fullmatch(version) else ()


def _live(site: str) -> str:
    try:
        answer = system.fetch(f"{site.rstrip('/')}/version", timeout=TIMEOUT)[:100].decode().strip()
    except Exception:  # no network, a proxy's page, a bad certificate: nobody asked for this check
        return ""
    return answer if _number(answer) else ""


def newer(repo: Path, site: str, cache: Path) -> str:
    """The released version when it is newer than this one, else "". Asks the site once a day; what it
    said, even nothing, is kept in `cache`."""
    now, mine = time.time(), _number(installed(repo))
    if not site or not mine:
        return ""
    try:
        known = json.loads(cache.read_text())
        live, checked = str(known["version"]), float(known["checked"])
    except (OSError, ValueError, KeyError, TypeError):
        live, checked = "", 0.0
    if not 0 <= now - checked < DAY:
        live = _live(site) or live
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"version": live, "checked": now}) + "\n")
        except OSError:
            pass  # asked again next time
    return live if _number(live) > mine else ""
