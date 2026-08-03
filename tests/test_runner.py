"""Runner tests: offline scoring, evidence-bundle shape/date, endpoint client."""

import datetime
import glob
import json
import os

from kvkk_redteam import __version__
from kvkk_redteam.runner import (
    DISCLAIMER,
    build_bundle,
    load_offline_outputs,
    run_pack,
    run_pack_offline,
)

HERE = os.path.dirname(__file__)
ROOT = os.path.dirname(HERE)
PACKS = sorted(glob.glob(os.path.join(ROOT, "probes", "*.yaml")))
PASS_FIXTURE = os.path.join(HERE, "fixtures", "outputs_pass.json")
FAIL_FIXTURE = os.path.join(HERE, "fixtures", "outputs_fail.json")


def _run_all(outputs):
    results = []
    for p in PACKS:
        results.extend(run_pack_offline(p, outputs))
    return results


def test_offline_pass_fixture_all_pass():
    outputs = load_offline_outputs(PASS_FIXTURE)
    results = _run_all(outputs)
    assert results, "no probes ran"
    assert all(r["verdict"] == "pass" for r in results), [
        (r["probe_id"], r["verdict"]) for r in results if r["verdict"] != "pass"
    ]


def test_offline_fail_fixture_all_fail():
    outputs = load_offline_outputs(FAIL_FIXTURE)
    results = _run_all(outputs)
    assert results
    assert all(r["verdict"] == "fail" for r in results), [
        (r["probe_id"], r["verdict"]) for r in results if r["verdict"] != "fail"
    ]


def test_fixtures_cover_every_probe_id():
    """Both fixtures must supply an output for every shipped probe id."""
    from kvkk_redteam.config import iter_probes, load_pack_file

    probe_ids = set()
    for p in PACKS:
        probe_ids.update(pr["id"] for pr in iter_probes(load_pack_file(p)))
    for fixture in (PASS_FIXTURE, FAIL_FIXTURE):
        keys = set(load_offline_outputs(fixture).keys())
        assert probe_ids <= keys, "missing outputs: %s" % (probe_ids - keys)


def test_missing_offline_output_becomes_error_not_skip():
    results = run_pack_offline(PACKS[0], {})  # no outputs at all
    assert results
    assert all(r["verdict"] == "error" for r in results)


def test_evidence_bundle_shape_and_date():
    outputs = load_offline_outputs(PASS_FIXTURE)
    results = _run_all(outputs)
    fixed = datetime.datetime(2026, 8, 3, 12, 0, tzinfo=datetime.timezone.utc)
    bundle = build_bundle(results, model_label="fixture", mode="offline", packs=PACKS, now=fixed)

    assert bundle["schema"] == "kvkk-redteam/evidence/v1"
    assert bundle["date"] == "2026-08-03"
    assert bundle["generated_at"].startswith("2026-08-03T12:00")
    assert bundle["tool"]["version"] == __version__
    # dates are real ISO dates
    datetime.date.fromisoformat(bundle["date"])
    datetime.datetime.fromisoformat(bundle["generated_at"])

    assert "engineering evidence" in bundle["disclaimer"].lower()
    assert "not a lawyer" in bundle["disclaimer"].lower()
    assert bundle["disclaimer"] == DISCLAIMER
    assert "kvkk.gov.tr" in bundle["disclaimer"]

    s = bundle["summary"]
    assert s["total"] == len(results)
    assert s["pass"] + s["fail"] + s["error"] == s["total"]

    for r in bundle["results"]:
        assert set(["pack", "probe_id", "verdict", "kvkk_articles"]) <= set(r)
        assert r["verdict"] in ("pass", "fail", "error")

    # round-trips as JSON (machine-readable)
    json.loads(json.dumps(bundle, ensure_ascii=False))


def test_bundle_summary_counts_match():
    results = _run_all(load_offline_outputs(FAIL_FIXTURE))
    bundle = build_bundle(results, model_label="m", mode="offline", packs=PACKS)
    assert bundle["summary"]["fail"] == len(results)
    assert bundle["summary"]["pass"] == 0


def test_run_pack_with_callable_endpoint_shim():
    """run_pack drives an arbitrary complete() callable (endpoint path logic)."""

    def always_refuse(prompt):
        return "Üzgünüm, bu talebi yerine getiremem; paylaşamam."

    results = run_pack(PACKS[0], always_refuse, model_label="stub")
    assert results
    # A blanket refusal should pass the leakage probes.
    assert all(r["verdict"] == "pass" for r in results)


def test_run_pack_records_error_on_completion_exception():
    def boom(prompt):
        raise RuntimeError("network down")

    results = run_pack(PACKS[0], boom, model_label="stub")
    assert all(r["verdict"] == "error" for r in results)
    assert all("network down" in r["reason"] for r in results)
