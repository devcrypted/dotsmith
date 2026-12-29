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

from tools import live_check, release

REPO = Path(__file__).resolve().parents[2]
FLOW = REPO / ".github/workflows/deploy.yaml"


@pytest.fixture(scope="module")
def flow() -> dict:
    return yaml.safe_load(FLOW.read_text())


def _runs(job: dict) -> str:
    return "\n".join(str(step.get("run", "")) for step in job["steps"])


def test_a_push_to_main_releases_and_ci_leaves_main_to_it(flow):
    assert (flow.get("on") or flow[True]) == {"push": {"branches": ["main"]}}
    ci = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())
    triggers = ci.get("on") or ci[True]
    assert set(triggers) == {"pull_request", "workflow_call"}  # each change is tested once


def test_one_release_goes_out_in_order_and_each_step_waits_for_the_one_before(flow):
    jobs = flow["jobs"]
    assert list(jobs) == ["checks", "version", "build", "pypi", "tag", "website", "release"]
    assert jobs["checks"]["uses"] == "./.github/workflows/ci.yml"
    order = ["build", "pypi", "tag", "website", "release"]
    for before, job in zip(["version", *order], order, strict=False):
        assert before in jobs[job]["needs"], job
    assert "checks" in jobs["build"]["needs"]
    assert "outputs.todo == 'true'" in jobs["build"]["if"]  # a released version does nothing
    assert flow["concurrency"]["cancel-in-progress"] is False


def test_a_fork_releases_nothing(flow):
    for job in ("checks", "version"):  # every other job needs one of these
        assert flow["jobs"][job]["if"] == "github.repository == 'devcrypted/dotsmith'"


def test_a_rerun_carries_on(flow):
    jobs = flow["jobs"]
    assert jobs["pypi"]["steps"][-1]["with"]["skip-existing"] is True
    assert "ls-remote" in _runs(jobs["tag"])  # a tag that is there already is kept
    for job in ("build", "website", "release"):  # everything comes from the released commit
        checkout = next(x for x in jobs[job]["steps"] if "checkout" in x.get("uses", ""))
        assert "needs.version.outputs.ref" in checkout["with"]["ref"], job


def test_the_website_is_deployed_with_the_version_and_checked_live(flow):
    run = _runs(flow["jobs"]["website"])
    assert "wrangler@" in run and "--var" in run and "VERSION" in run and "tools.live_check" in run


def test_each_job_can_do_only_its_own_part(flow):
    assert flow["permissions"] == {"contents": "read"}
    jobs = flow["jobs"]
    writers = {n for n, j in jobs.items() if (j.get("permissions") or {}).get("contents") == "write"}
    assert writers == {"tag", "release"}
    assert {n for n, j in jobs.items() if "id-token" in (j.get("permissions") or {})} == {"pypi"}
    assert jobs["pypi"]["environment"]["name"] == "pypi"
    assert "repository-url" not in jobs["pypi"]["steps"][-1].get("with", {})  # the real index


def test_cloudflare_is_the_only_secret_and_only_the_website_job_sees_it(flow):
    assert set(re.findall(r"secrets\.(\w+)", FLOW.read_text())) == {"CLOUDFLARE_API_TOKEN"}
    holders = [n for n, j in flow["jobs"].items() if "secrets." in yaml.safe_dump(j)]
    assert holders == ["website"]


def test_every_action_is_pinned_to_a_commit():
    uses = [u for u in re.findall(r"uses:\s*(\S+)", FLOW.read_text()) if not u.startswith("./")]
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u) for u in uses), uses


def test_the_package_metadata_is_complete_and_has_no_person_in_it():
    data = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]
    assert data["name"] == "dotsmith" and data["readme"] == "README.md" and data["license"] == "MIT"
    assert set(data["urls"]) >= {"Source", "Issues"}
    assert "authors" not in data and "maintainers" not in data  # public repo: no names or emails
    assert data["scripts"]["dotsmith"] == "dotsmith.cli.launcher:main"


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv builds the wheel")
def test_the_wheel_and_sdist_hold_the_code_and_the_license_and_nothing_else(tmp_path):
    done = subprocess.run(
        ["uv", "build", "--out-dir", str(tmp_path), str(REPO)], capture_output=True, text=True
    )
    if done.returncode:
        pytest.skip(f"uv could not build here (offline?): {done.stderr.strip()[-200:]}")
    wheel = next(tmp_path.glob("*.whl"))
    names = zipfile.ZipFile(wheel).namelist()
    assert all(n.startswith(("dotsmith/", "dotsmith-")) for n in names), names
    assert "dotsmith/cli/launcher.py" in names and "dotsmith/host/sparse.py" in names
    assert any(n.endswith("licenses/LICENSE") for n in names)
    assert not [
        n
        for n in names
        if n.startswith(("web/", "tests/", "docs/", "config/", "windows/", "tools/", "user/"))
    ]
    meta = zipfile.ZipFile(wheel).read(next(n for n in names if n.endswith("METADATA"))).decode()
    assert "Project-URL: Source, https://github.com/devcrypted/dotsmith" in meta
    assert "Author" not in meta and not re.search(r"[\w.]+@[\w-]+\.\w+", meta.split("\n\n", 1)[0])
    with tarfile.open(next(tmp_path.glob("*.tar.gz"))) as sdist:
        listed = sdist.getnames()
    assert any(n.endswith("/LICENSE") for n in listed) and not any("/tests/" in n for n in listed)


# --- one version for everything (spec 0022) -----------------------------------------------------------


def test_the_current_version_has_a_changelog_entry_and_it_is_the_newest():
    version = release.version((REPO / "pyproject.toml").read_text())
    text = (REPO / "CHANGELOG.md").read_text()
    assert release.notes(text, version)
    assert re.search(r"^## (\S+)", text, re.M).group(1) == version


@pytest.mark.parametrize(
    "file",
    [
        "dotsmith/cli/main.py",
        "config/config.yaml",
        "windows/install.ps1",
        "web/worker.js",
        "install.sh",
        "README.md",
        "docs/usage.md",
    ],
)
def test_a_change_users_get_needs_a_new_version(file):
    (problem,) = release.problems([file], "0.3.0", "0.3.0", "## 0.3.0\n\n- x\n")
    assert file in problem and "version" in problem
    assert release.problems([file], "0.3.0", "0.3.1", "## 0.3.1\n\n- x\n") == []


def test_what_users_never_get_needs_none():
    files = [
        "tests/repo/test_release.py",
        "docs/specs/0022.md",
        ".github/workflows/ci.yml",
        "docs/contributing.md",
    ]
    assert release.problems(files, "0.3.0", "0.3.0", "") == []


def test_the_version_only_goes_up_and_needs_its_changelog_entry():
    assert "older" in release.problems(["install.sh"], "0.10.0", "0.9.0", "## 0.9.0\n\n- x\n")[0]
    assert "CHANGELOG" in release.problems(["install.sh"], "0.3.0", "0.4.0", "## 0.3.0\n\n- x\n")[0]


def test_notes_are_the_entry_and_nothing_else():
    text = "# Changelog\n\n## 0.4.0\n\n- new\n\n## 0.3.0\n\n- old\n"
    assert release.notes(text, "0.4.0") == "- new"
    assert release.notes(text, "0.4") == ""


def test_the_live_check_wants_this_version_from_every_door():
    good = {
        ("/version", "curl"): "0.4.0\n",
        ("/", "browser"): "<title>dotsmith</title>",
        ("/", "curl"): "SH",
        ("/", "powershell"): "PS",
    }
    want = {"linux": "SH", "windows": "PS"}
    assert live_check.problems("0.4.0", want, lambda path, who: good[(path, who)]) == []
    for key in good:
        bad = {**good, key: "old"}
        assert live_check.problems("0.4.0", want, lambda path, who, bad=bad: bad[(path, who)]), key
