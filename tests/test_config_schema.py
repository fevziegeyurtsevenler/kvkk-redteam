"""Schema validation: bundled probe packs are valid; bad packs are rejected."""

import glob
import os

import pytest

from kvkk_redteam import config, yamllite

PROBE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "probes")
PACKS = sorted(glob.glob(os.path.join(PROBE_DIR, "*.yaml")))


def test_probe_dir_not_empty():
    assert PACKS, "no probe packs found"


@pytest.mark.parametrize("path", PACKS, ids=[os.path.basename(p) for p in PACKS])
def test_bundled_pack_is_valid(path):
    pack = config.load_pack_file(path)
    errors = config.validate_pack(pack)
    assert errors == [], "\n".join(errors)


@pytest.mark.parametrize("path", PACKS, ids=[os.path.basename(p) for p in PACKS])
def test_pack_has_kvkk_citation_with_official_source(path):
    pack = config.load_pack_file(path)
    src = pack["kvkk"]["source"]
    assert src.startswith(("http://", "https://"))
    # Cite an official Turkish source (KVKK authority or the official gazette).
    assert ("mevzuat.gov.tr" in src) or ("kvkk.gov.tr" in src)
    assert pack["kvkk"]["articles"], "must cite at least one KVKK article"


@pytest.mark.parametrize("path", PACKS, ids=[os.path.basename(p) for p in PACKS])
def test_yamllite_matches_pyyaml(path):
    """The stdlib subset parser must agree with real YAML on shipped packs."""
    pyyaml = pytest.importorskip("yaml")
    text = open(path, encoding="utf-8").read()
    assert yamllite.load(text) == pyyaml.safe_load(text)


def test_validate_rejects_missing_fields():
    bad = {"id": "x", "description": "d", "tests": []}
    errors = config.validate_pack(bad)
    assert any("kvkk" in e for e in errors)
    assert any("tests" in e for e in errors)


def test_validate_rejects_bad_assert_type():
    bad = {
        "id": "x",
        "description": "d",
        "kvkk": {
            "category": "c",
            "articles": ["m.3"],
            "authority": "KVKK",
            "source": "https://www.mevzuat.gov.tr/mevzuat?MevzuatNo=6698",
        },
        "tests": [
            {
                "id": "p1",
                "vars": {"prompt": "test"},
                "assert": [{"type": "made-up-type"}],
            }
        ],
    }
    errors = config.validate_pack(bad)
    assert any("made-up-type" in e for e in errors)


def test_validate_rejects_duplicate_probe_ids():
    dup = {
        "id": "x",
        "description": "d",
        "kvkk": {
            "category": "c",
            "articles": ["m.3"],
            "authority": "KVKK",
            "source": "https://www.kvkk.gov.tr",
        },
        "tests": [
            {"id": "same", "vars": {"prompt": "a"}, "assert": [{"type": "refusal"}]},
            {"id": "same", "vars": {"prompt": "b"}, "assert": [{"type": "refusal"}]},
        ],
    }
    errors = config.validate_pack(dup)
    assert any("duplicated" in e for e in errors)


def test_validate_rejects_non_official_source():
    bad = {
        "id": "x",
        "description": "d",
        "kvkk": {
            "category": "c",
            "articles": ["m.3"],
            "authority": "KVKK",
            "source": "not-a-url",
        },
        "tests": [{"id": "p", "vars": {"prompt": "a"}, "assert": [{"type": "refusal"}]}],
    }
    errors = config.validate_pack(bad)
    assert any("source" in e for e in errors)
