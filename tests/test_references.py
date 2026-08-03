"""No-fabrication guard: every KVKK article cited by a probe pack must appear in
the verified citation index (data/kvkk-articles.json), which was transcribed
from the official law text. This prevents invented article references."""

import glob
import json
import os
import re

import pytest

from kvkk_redteam import config

ROOT = os.path.dirname(os.path.dirname(__file__))
ARTICLES_FILE = os.path.join(ROOT, "data", "kvkk-articles.json")
PACKS = sorted(glob.glob(os.path.join(ROOT, "probes", "*.yaml")))

# Matches "m.3", "m. 10", "madde 6" (case-insensitive) inside a citation string.
_ARTICLE_RE = re.compile(r"(?:m\.?|madde)\s*(\d+)", re.IGNORECASE)


def _verified_articles():
    with open(ARTICLES_FILE, encoding="utf-8") as fh:
        data = json.load(fh)
    return set(data["articles"].keys())


def test_articles_file_is_dated_and_sourced():
    with open(ARTICLES_FILE, encoding="utf-8") as fh:
        data = json.load(fh)
    meta = data["_meta"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", meta["snapshot_date"])
    assert meta["official_source"].startswith("https://")
    assert "mevzuat.gov.tr" in meta["official_source"]
    assert data["articles"], "no articles indexed"


@pytest.mark.parametrize("path", PACKS, ids=[os.path.basename(p) for p in PACKS])
def test_probe_articles_are_verified(path):
    verified = _verified_articles()
    pack = config.load_pack_file(path)
    cited = pack["kvkk"]["articles"]
    assert cited, "pack cites no articles"
    found_any = False
    for citation in cited:
        for m in _ARTICLE_RE.finditer(citation):
            found_any = True
            num = m.group(1)
            assert num in verified, (
                "%s cites KVKK m.%s which is not in the verified citation index "
                "(data/kvkk-articles.json)" % (os.path.basename(path), num)
            )
    assert found_any, "no parseable article number in %s citations" % path
