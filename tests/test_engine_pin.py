"""The deployment pin is a file, not a memory.

The manifest admits an upstream range; it does not say which wheel was actually
verified here. `deploy/engine-pin.txt` is that claim, and this test keeps it
consistent with the manifest and with what is installed.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PIN = REPO / "deploy" / "engine-pin.txt"


def _pin() -> dict[str, str]:
    assert PIN.exists(), f"missing deployment pin: {PIN}"
    out: dict[str, str] = {}
    for line in PIN.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    for key in ("version", "wheel", "sha256", "source", "verified"):
        assert key in out, f"pin is missing {key!r}"
    return out


def test_pin_is_a_real_wheel_hash():
    pin = _pin()
    assert re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]), "sha256 must be 64 lowercase hex"
    assert pin["wheel"].endswith(".whl")
    assert pin["version"] in pin["wheel"], "wheel name must carry the pinned version"
    # A zero hash is the classic silent failure: a 0-byte download that still
    # produces a plausible-looking checksum.
    assert pin["sha256"] != hashlib.sha256(b"").hexdigest()


def test_pin_sits_inside_the_admitted_range():
    from packaging.requirements import Requirement

    spec = next(s for s in _requirements() if s.startswith("yantrikdb"))
    admitted = Requirement(spec).specifier
    version = _pin()["version"]
    assert admitted.contains(version), (
        f"deployment pin {version} is outside the manifest range {admitted}"
    )


def test_pin_hash_matches_the_local_wheel_when_present():
    pin = _pin()
    house = Path(os.environ.get("YANTRIKDB_WHEELHOUSE", "/srv/companion/hermes_hugo/vela/dist/engine"))
    wheel = house / pin["wheel"]
    if not wheel.exists():
        pytest.skip(f"wheelhouse {house} does not hold {pin['wheel']}")
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert digest == pin["sha256"], (
        f"{wheel.name} has sha256 {digest}, pin says {pin['sha256']} — "
        "the wheel on disk is not the wheel that was verified"
    )


def test_installed_engine_matches_the_pin():
    # Do NOT `import yantrikdb` here: from inside the repo that name resolves to
    # THIS plugin's own package, not to the engine. Ask the distribution instead.
    from importlib.metadata import PackageNotFoundError, version

    try:
        installed = version("yantrikdb")
    except PackageNotFoundError:  # pragma: no cover - engine not installed
        pytest.skip("engine distribution is not installed in this interpreter")
    assert installed == _pin()["version"], (
        f"installed engine {installed} is not the pinned {_pin()['version']}"
    )


def _requirements() -> list[str]:
    pyproject = (REPO / "pyproject.toml").read_text()
    block = re.search(r"dependencies\s*=\s*\[(.*?)\]", pyproject, re.S)
    assert block, "pyproject has no dependencies block"
    return re.findall(r'"([^"]+)"', block.group(1))
