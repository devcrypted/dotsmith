"""Is the live website the version just released? (spec 0022)

python -m tools.live_check VERSION   # from a checkout of that version; waits up to two minutes
"""

from __future__ import annotations

import sys
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://dot.kamal.sh"
AGENTS = {
    "curl": "curl/8.0",
    "powershell": "Mozilla/5.0 (Windows NT; Windows NT 10.0) WindowsPowerShell/5.1",
    "browser": "Mozilla/5.0 (X11; Linux x86_64) Firefox/140.0",
}


def fetch(path: str, who: str) -> str:
    request = urllib.request.Request(SITE + path, headers={"User-Agent": AGENTS[who]})
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read().decode()


def problems(version: str, want: dict[str, str], get: Callable[[str, str], str]) -> list[str]:
    found = []
    live = get("/version", "curl").strip()
    if live != version:
        found.append(f"the website is version {live[:40]!r}, not {version}")
    if "<title>dotsmith" not in get("/", "browser"):
        found.append("a browser does not get the dotsmith page")
    if get("/", "curl") != want["linux"]:
        found.append("curl does not get this version's install.sh")
    if get("/", "powershell") != want["windows"]:
        found.append("PowerShell does not get this version's install.ps1")
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    want = {
        "linux": (ROOT / "install.sh").read_text(),
        "windows": (ROOT / "windows/install.ps1").read_text(),
    }
    found: list[str] = []
    for attempt in range(12):
        if attempt:
            time.sleep(10)
        try:
            found = problems(argv[0], want, fetch)
        except OSError as exc:
            found = [f"{SITE}: {exc}"]
        if not found:
            print(f"{SITE} serves {argv[0]}")
            return 0
    for problem in found:
        print(f"live check: {problem}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
