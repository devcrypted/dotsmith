"""The link is the config (spec 0014): a setup link's query becomes this machine's answers.

`https://dot.kamal.sh/?preset=x&bundles=essentials,gaming&set.prompt=builtin` opens the page with
those choices and, through `curl … | bash`, installs them. The query is checked character by
character first, then every key and value against a fixed list: a link can choose among the
project's own options, never run anything, name a URL or path, or change who you are.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

MAX_LENGTH = 2048
SAFE = re.compile(r"^[A-Za-z0-9.,=&+\-_]*$")  # the Worker allows exactly the same characters
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
GPU_TYPES = ("none", "nvidia", "nvidia-legacy", "amd", "intel")
LINK_OS = {"linuxmint": "mint"}  # os-release ID -> the link's name for it


class LinkError(ValueError):
    pass


@dataclass
class Parsed:
    answers: dict[str, Any] = field(default_factory=dict)  # profile answers (and preset)
    declared: dict[str, str] = field(default_factory=dict)  # hardware the link says it is for
    settings: dict[str, Any] = field(default_factory=dict)  # advanced config.yaml settings


def _bool(key: str, value: str) -> bool:
    if value not in ("0", "1"):
        raise LinkError(f"{key}: expected 0 or 1, got {value!r}")
    return value == "1"


def _choice(*allowed: str) -> Callable[[str, str], str]:
    def check(key: str, value: str) -> str:
        if value not in allowed:
            raise LinkError(f"{key}: expected {' or '.join(allowed)}, got {value!r}")
        return value

    return check


def _names(key: str, value: str) -> list[str]:
    if value == "none":
        return []
    names = value.split(",")
    for name in names:
        if not NAME.match(name):
            raise LinkError(f"{key}: {name!r} isn't a name (a-z, 0-9, - and _)")
    return names


def _int(key: str, value: str) -> int:
    if not value.isdigit():
        raise LinkError(f"{key}: expected a whole number, got {value!r}")
    return int(value)


def _size(key: str, value: str) -> str:
    if not re.fullmatch(r"auto|[1-9][0-9]?G", value):
        raise LinkError(f"{key}: expected auto or a size such as 4G, got {value!r}")
    return value


ANSWERS: dict[str, Callable[[str, str], Any]] = {
    "role": _choice("desktop", "server"),
    "harden": _choice("none", "standard", "aggressive"),
    "docker": _bool,
    "heavy": _bool,
    "personas": _names,
    "bundles": _names,
}
DECLARED: dict[str, Callable[[str, str], str]] = {
    "os": _choice("mint", "ubuntu", "debian", "fedora", "windows"),
    "hybrid": _choice("0", "1"),
    "arch": _choice("amd64", "arm64"),
    "machine": _choice("desktop", "laptop", "vm"),
}
# Advanced settings a link may set; anything else under `set.` is refused.
SETTINGS: dict[str, Callable[[str, str], Any]] = {
    **{f"snapshots.keep.{k}": _int for k in ("hourly", "daily", "weekly", "monthly", "boot")},
    "btrfs.balance": lambda k, v: _bool(k, v),
    "swap.enabled": lambda k, v: _bool(k, v),
    "swap.size": _size,
    "nvidia.flavor": _choice("auto", "open", "proprietary"),
    "nvidia.container_toolkit": lambda k, v: _bool(k, v),
    "nvidia.cuda": lambda k, v: _bool(k, v),
    "shells.default": _choice("bash", "zsh", "fish"),
    "prompt": _choice("starship", "builtin"),
}


def parse(query: str) -> Parsed:
    if len(query) > MAX_LENGTH or not SAFE.match(query):
        raise LinkError("this link has characters a setup link never has; nothing was used")
    parsed = Parsed()
    for pair in filter(None, query.split("&")):
        key, _, value = pair.partition("=")
        if key == "preset":
            if not NAME.match(value):
                raise LinkError(f"preset: {value!r} isn't a preset name")
            parsed.answers["preset"] = value
        elif key == "gpu":
            if value in GPU_TYPES:
                parsed.declared["gpu"] = value
                parsed.answers["gpu"] = value.startswith("nvidia")
            else:
                try:
                    parsed.answers["gpu"] = _bool("gpu", value)
                except LinkError:
                    raise LinkError(f"gpu: expected 0, 1 or one of {', '.join(GPU_TYPES)}") from None
        elif key == "apps":
            for item in _plus_minus(value):
                parsed.answers.setdefault("add_apps" if item[0] == "+" else "skip_apps", []).append(item[1:])
        elif key in ANSWERS:
            parsed.answers[key] = ANSWERS[key](key, value)
        elif key in DECLARED:
            parsed.declared[key] = DECLARED[key](key, value)
        elif key.startswith("set."):
            setting = key[4:]
            if setting not in SETTINGS:
                raise LinkError(f"{key} can't be set from a link (allowed: {', '.join(SETTINGS)})")
            _nest(parsed.settings, setting.split("."), SETTINGS[setting](key, value))
        else:
            raise LinkError(f"unknown key {key!r}")
    return parsed


def _plus_minus(value: str) -> list[str]:
    items = value.split(",")
    for item in items:
        if item[:1] not in ("+", "-") or not NAME.match(item[1:]):
            raise LinkError(f"apps: each name starts with + or -, e.g. apps=+vlc,-zed (got {item!r})")
    return items


def _nest(target: dict[str, Any], keys: list[str], value: Any) -> None:
    for key in keys[:-1]:
        target = target.setdefault(key, {})
    target[keys[-1]] = value


def apply(parsed: Parsed, args: Any) -> None:
    """The link's answers become command-line flags, unless the same flag was typed."""
    for key, value in parsed.answers.items():
        if getattr(args, key, None) is None:
            setattr(args, key, value)


def mismatches(declared: dict[str, str], facts: Any) -> list[str]:
    """Where the link describes different hardware than this machine has (detected wins)."""
    hw = facts.hardware
    here = {
        "os": LINK_OS.get(facts.distro_id, facts.distro_id),
        "gpu": hw.gpu,
        "hybrid": "1" if hw.hybrid else "0",
        "arch": hw.arch,
        "machine": "vm" if hw.virt != "none" else ("laptop" if hw.laptop else "desktop"),
    }
    notes = []
    for key, value in declared.items():
        if here.get(key) not in (None, value):
            verb = "has" if key in ("gpu",) else "is"
            notes.append(f"link said {key}={value}; this machine {verb} {here[key]}: using what is here")
    return notes
