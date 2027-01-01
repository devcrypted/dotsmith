"""The choices the web configurator offers, read from config.yaml and config/windows/personas.json.

Output only: nothing here changes a machine. It is committed as web/public/catalog.json
and a test keeps the two in step.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import get_args

from dotsmith.host import layout

from . import link, presets, rules
from .config import App, Config, ConfigError, HardenLevel, Profile, WindowManager, load, names_for

FAMILIES = ("debian", "fedora", "omarchy")


def _families(name: str, layers: dict[str, Config]) -> list[str]:
    """The package-manager families this app can be installed on, each with its own layer's sources."""

    def runs(family: str, app: App | None) -> bool:
        if app is None or (app.only and family not in app.only):
            return False
        allowed = family == "omarchy" and name in layers[family].omarchy.sources
        return allowed or app.installable_on(family)

    return [f for f, config in layers.items() if runs(f, config.apps.get(name))]


def build(repo: Path) -> dict[str, object]:
    config = load(layout.config_file(repo), repo=repo)
    layers = {f: load(layout.config_file(repo), repo=repo, family=f) for f in FAMILIES}  # spec 0034
    windows = json.loads(layout.windows_data(repo, "personas.json").read_text())
    base = json.loads(layout.windows_data(repo, "packages.json").read_text())
    return {
        "linux": {
            "harden": list(get_args(HardenLevel)),
            "wm": list(get_args(WindowManager)),
            "personas": {
                name: {"about": p.about, "docker": p.docker, "apps": list(p.apps)}
                for name, p in config.personas.items()
            },
            "apps": {
                name: {
                    "about": a.about,
                    "category": a.category,
                    "when": list(a.when),
                    "families": _families(name, layers),
                    **_rule(a),
                }
                for name, a in config.apps.items()
            },
            "base": {
                "packages": {f: names_for(c.packages, f) for f, c in layers.items()},
                "tools": list(config.tools),
            },
            # Options a family leaves to the system itself, e.g. the NVIDIA driver on Omarchy.
            "off": {f: list(c.skip_tasks) for f, c in layers.items() if c.skip_tasks},
        },
        "rules": {**rules.labels(), "options": {name: _rule(r) for name, r in config.rules.items()}},
        "categories": dict(config.categories),
        "default_bundles": list(Profile().bundles),
        "settings": link.describe(config),  # what a setup link may set (spec 0014), with defaults
        "bundles": {name: {"about": b.about, "apps": list(b.apps)} for name, b in config.bundles.items()},
        "windows": {
            "personas": {name: {"about": p["about"], "apps": p["packages"]} for name, p in windows.items()},
            "apps": [p["PackageIdentifier"] for s in base["Sources"] for p in s["Packages"]],
        },
        "presets": {
            name: {
                "about": p.about,
                "os": list(p.os),
                "profile": p.profile,
                "windows": list(p.windows_personas),
            }
            for name, p in presets.available([layout.presets_dir(repo)]).items()
        },
    }


def _rule(item: object) -> dict[str, object]:
    """An option's compatibility rules (spec 0010), only the keys it sets."""
    found = {
        "requires": {k: list(v) for k, v in item.requires.items()},
        "needs": list(item.needs),
        "conflicts": list(item.conflicts),
        "warns": dict(item.warns),
    }
    return {k: v for k, v in found.items() if v}


def windows_presets(repo: Path) -> dict[str, object]:
    """What the Windows installer's -Preset reads: the presets that support Windows, with their personas."""
    return {
        name: {"about": p.about, "personas": list(p.windows_personas)}
        for name, p in presets.available([layout.presets_dir(repo)], "windows").items()
    }


def dump(repo: Path, what: str = "web") -> str:
    if what not in ("web", "windows-presets"):
        raise ConfigError(f"catalog: unknown output {what!r} (web, windows-presets)")
    data = windows_presets(repo) if what == "windows-presets" else build(repo)
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
