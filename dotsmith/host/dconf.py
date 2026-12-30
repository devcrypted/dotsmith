"""The text `dconf dump` prints and `dconf load` reads."""

from __future__ import annotations


def parse(text: str) -> dict[str, str]:
    """Keyfile text -> {"/section/key": "gvariant text"}."""
    values, section = {}, ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip("/")
            continue
        key, sep, value = line.partition("=")
        if sep:
            values[f"/{section}/{key.strip()}".replace("//", "/")] = value.strip()
    return values


def render(values: dict[str, str]) -> str:
    """The reverse of ``parse``."""
    sections: dict[str, list[str]] = {}
    for path, value in values.items():
        folder, _, key = path.strip("/").rpartition("/")
        sections.setdefault(folder or "/", []).append(f"{key}={value}")
    return "\n".join(f"[{name}]\n" + "\n".join(lines) + "\n" for name, lines in sections.items())
