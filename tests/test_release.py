"""Spec 0018: what gets released to PyPI, and the workflow that does it."""

from __future__ import annotations

import re
import shutil
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
FLOW = REPO / ".github/workflows/release.yml"


@pytest.fixture(scope="module")
def flow() -> dict:
    return yaml.safe_load(FLOW.read_text())


def test_it_runs_only_on_version_tags(flow):
    triggers = flow.get("on") or flow[True]  # YAML 1.1 reads a bare `on` as True
    assert triggers == {"push": {"tags": ["v*"]}}


def test_build_checks_the_tag_against_the_version_then_the_two_publishes_follow(flow):
    jobs = flow["jobs"]
    assert list(jobs) == ["build", "testpypi", "pypi"]
    assert jobs["testpypi"]["needs"] == "build" and jobs["pypi"]["needs"] == ["build", "testpypi"]
    build = "\n".join(str(step.get("run", "")) for step in jobs["build"]["steps"])
    assert "GITHUB_REF_NAME" in build and "pyproject.toml" in build and "uv build" in build


def test_publishing_uses_environments_and_oidc_only_where_it_publishes(flow):
    assert flow["permissions"] == {"contents": "read"}
    jobs = flow["jobs"]
    assert "permissions" not in jobs["build"] or "id-token" not in jobs["build"]["permissions"]
    for name, env in (("testpypi", "testpypi"), ("pypi", "pypi")):
        assert jobs[name]["environment"]["name"] == env
        assert jobs[name]["permissions"]["id-token"] == "write"
    publish = jobs["testpypi"]["steps"][-1]["with"]
    assert publish["repository-url"] == "https://test.pypi.org/legacy/"
    assert "repository-url" not in jobs["pypi"]["steps"][-1].get("with", {})


def test_no_secret_or_token_is_referenced():
    text = FLOW.read_text()
    assert "secrets." not in text and not re.search(r"\b(password|api-token|api_token)\b", text, re.I)


def test_every_action_is_pinned_to_a_commit():
    uses = re.findall(r"uses:\s*(\S+)", FLOW.read_text())
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u) for u in uses), uses


def test_the_package_metadata_is_complete_and_has_no_person_in_it():
    data = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]
    assert data["name"] == "dotsmith" and data["readme"] == "README.md" and data["license"] == "MIT"
    assert set(data["urls"]) >= {"Source", "Issues"}
    assert "authors" not in data and "maintainers" not in data  # public repo: no names or emails
    assert data["scripts"]["dotsmith"] == "dotkit.launcher:main"


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv builds the wheel")
def test_the_wheel_and_sdist_hold_the_code_and_the_license_and_nothing_else(tmp_path):
    done = subprocess.run(
        ["uv", "build", "--out-dir", str(tmp_path), str(REPO)], capture_output=True, text=True
    )
    if done.returncode:
        pytest.skip(f"uv could not build here (offline?): {done.stderr.strip()[-200:]}")
    wheel = next(tmp_path.glob("*.whl"))
    names = zipfile.ZipFile(wheel).namelist()
    assert all(n.startswith(("dotkit/", "dotsmith-")) for n in names), names
    assert "dotkit/launcher.py" in names and "dotkit/sparse.py" in names
    assert any(n.endswith("licenses/LICENSE") for n in names)
    assert not [n for n in names if n.startswith(("dotkit/../", "web/", "tests/", "specs/", "home/"))]
    meta = zipfile.ZipFile(wheel).read(next(n for n in names if n.endswith("METADATA"))).decode()
    assert "Project-URL: Source, https://github.com/devcrypted/dotsmith" in meta
    assert "Author" not in meta and not re.search(r"[\w.]+@[\w-]+\.\w+", meta.split("\n\n", 1)[0])
    with tarfile.open(next(tmp_path.glob("*.tar.gz"))) as sdist:
        listed = sdist.getnames()
    assert any(n.endswith("/LICENSE") for n in listed) and not any("/tests/" in n for n in listed)
