"""Workflow qui essaie le plugin dans un vrai Calibre (Issue #560)."""

import re
from pathlib import Path

import pytest
import yaml


RACINE = Path(__file__).parent.parent
WORKFLOW = RACINE / ".github" / "workflows" / "essai-calibre.yml"


@pytest.fixture(scope="module")
def workflow() -> dict:
    return dict(yaml.safe_load(WORKFLOW.read_text()))


@pytest.fixture(scope="module")
def job(workflow: dict) -> dict:
    return dict(workflow["jobs"]["essai"])


def test_ne_se_lance_que_si_le_plugin_ou_son_zip_change(workflow: dict) -> None:
    declencheurs = workflow[True]  # PyYAML lit la clé `on` comme True
    attendus = {
        "tools/calibre-plugin/**",
        "src/back_office_lmelp/services/plugin_calibre_service.py",
        ".github/workflows/essai-calibre.yml",
    }

    assert set(declencheurs["pull_request"]["paths"]) == attendus
    # sur main aussi : le cache créé là sert à toutes les PR
    assert declencheurs["push"]["branches"] == ["main"]
    assert set(declencheurs["push"]["paths"]) == attendus
    assert "workflow_dispatch" in declencheurs
    for chemin in attendus:
        assert (RACINE / chemin.removesuffix("/**")).exists(), chemin


def test_machine_et_calibre_sont_fixes_et_le_temps_borne(job: dict) -> None:
    assert job["runs-on"] == "ubuntu-26.04"
    assert job["timeout-minutes"] <= 15
    assert re.fullmatch(r"\d+\.\d+\.\d+", job["env"]["CALIBRE_VERSION"])
    assert re.fullmatch(r"[0-9a-f]{64}", job["env"]["CALIBRE_SHA256"])


def test_l_archive_est_en_cache_et_toujours_verifiee(job: dict) -> None:
    etapes = {etape.get("name"): etape for etape in job["steps"]}

    cache = etapes["Cache Calibre"]
    assert cache["with"]["key"] == "calibre-${{ env.CALIBRE_VERSION }}"
    telecharger = etapes["Download Calibre"]
    assert telecharger["if"] == "steps.cache.outputs.cache-hit != 'true'"
    verifier = etapes["Check and unpack Calibre"]
    assert "if" not in verifier
    assert "sha256sum --check" in verifier["run"]


def test_l_essai_est_bien_lance(job: dict) -> None:
    essai = job["steps"][-1]

    assert "pytest tools/calibre-plugin/essais" in essai["run"]
    assert essai["env"]["CALIBRE_DEBUG"].endswith("/calibre-debug")
