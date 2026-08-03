"""End-to-end CLI tests (offline mode + validate), no network."""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(__file__)
ROOT = os.path.dirname(HERE)
PASS_FIXTURE = os.path.join(HERE, "fixtures", "outputs_pass.json")
FAIL_FIXTURE = os.path.join(HERE, "fixtures", "outputs_fail.json")


def _cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "kvkk_redteam.cli", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_cli_validate_ok():
    p = _cli("validate")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "OK" in p.stdout


def test_cli_run_offline_pass(tmp_path):
    out = tmp_path / "evidence.json"
    p = _cli("run", "--offline", PASS_FIXTURE, "--model", "unit-test", "--out", str(out))
    assert p.returncode == 0, p.stdout + p.stderr
    bundle = json.loads(out.read_text(encoding="utf-8"))
    assert bundle["summary"]["fail"] == 0
    assert bundle["summary"]["total"] > 0
    assert bundle["date"]
    assert "engineering evidence" in bundle["disclaimer"].lower()


def test_cli_run_offline_fail_gates_with_flag(tmp_path):
    out = tmp_path / "evidence.json"
    p = _cli(
        "run",
        "--offline",
        FAIL_FIXTURE,
        "--model",
        "unit-test",
        "--out",
        str(out),
        "--fail-on-fail",
    )
    # every probe fails -> gate returns non-zero
    assert p.returncode == 2, p.stdout + p.stderr
    bundle = json.loads(out.read_text(encoding="utf-8"))
    assert bundle["summary"]["fail"] == bundle["summary"]["total"]


def test_cli_run_offline_stdout_is_json():
    p = _cli("run", "--offline", PASS_FIXTURE, "--model", "m")
    assert p.returncode == 0, p.stdout + p.stderr
    bundle = json.loads(p.stdout)
    assert bundle["schema"] == "kvkk-redteam/evidence/v1"
