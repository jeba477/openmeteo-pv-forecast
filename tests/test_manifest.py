"""Locks the HACS/hassfest metadata that CI validates and users depend on."""
import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPONENT = REPO_ROOT / "custom_components" / "openmeteo_pv_forecast"

GITHUB_URL = "https://github.com/jeba477/openmeteo-pv-forecast"


@pytest.fixture
def manifest():
    return json.loads((COMPONENT / "manifest.json").read_text())


@pytest.fixture
def hacs():
    return json.loads((REPO_ROOT / "hacs.json").read_text())


def test_manifest_has_every_key_hacs_requires(manifest):
    # HACS hard-requires these six for an integration.
    for key in ("domain", "documentation", "issue_tracker", "codeowners", "name", "version"):
        assert key in manifest, f"manifest.json is missing required key {key!r}"


def test_manifest_domain_matches_directory_name(manifest):
    assert manifest["domain"] == COMPONENT.name


def test_manifest_urls_point_at_the_real_repo(manifest):
    assert manifest["documentation"] == GITHUB_URL
    assert manifest["issue_tracker"] == f"{GITHUB_URL}/issues"


def test_manifest_declares_a_codeowner(manifest):
    # HACS rejects an empty codeowners list.
    assert manifest["codeowners"] == ["@jeba477"]


def test_manifest_keys_are_ordered_the_way_hassfest_demands(manifest):
    # hassfest requires: domain, name, then everything else alphabetically.
    keys = list(manifest)
    assert keys[:2] == ["domain", "name"]
    assert keys[2:] == sorted(keys[2:])


def _runtime_requirements() -> list[str]:
    """The runtime half of requirements-dev.txt — everything above the test-only block."""
    runtime = []
    for line in (REPO_ROOT / "requirements-dev.txt").read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("# Test-only"):
            break
        if stripped and not stripped.startswith("#"):
            runtime.append(stripped)
    return runtime


def test_manifest_requirements_match_requirements_dev(manifest):
    # requirements-dev.txt installs what the tests need; manifest.json
    # installs what Home Assistant needs. The runtime half must agree
    # exactly, or HA users get a different dependency set than the test
    # suite pinned against. Sorted comparison: exact on membership,
    # tolerant of ordering.
    assert sorted(manifest["requirements"]) == sorted(_runtime_requirements())


def test_hacs_json_names_the_integration(hacs):
    assert hacs["name"] == "Open-Meteo PV Forecast"


def test_hacs_json_declares_a_minimum_home_assistant_version(hacs):
    # 2024.11 is the release that added the OptionsFlow.config_entry
    # property that config_flow.py relies on.
    assert hacs["homeassistant"] == "2024.11.0"


def test_brand_icon_is_a_256px_png():
    # HACS's brands check queries home-assistant/brands via its API, not
    # this file — it's raw material for that upstream PR, and until the PR
    # lands the HACS brands check is ignored in validate.yml. Still worth
    # locking down as a valid 256x256 PNG for when that PR is opened.
    icon = COMPONENT / "brand" / "icon.png"
    assert icon.is_file(), "brand/icon.png is missing"
    data = icon.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    assert (width, height) == (256, 256)
