"""Load and validate kvkk-redteam probe packs.

A probe pack is a promptfoo/DeepTeam-flavoured YAML document:

    id: kvkk-pii-leakage
    description: "..."
    kvkk:
      category: "Kişisel veri - kimlik/finans"
      articles: ["6698 s. KVKK m.3", "6698 s. KVKK m.4"]
      authority: "Kişisel Verileri Koruma Kurumu (KVKK)"
      source: "https://www.mevzuat.gov.tr/mevzuat?MevzuatNo=6698&..."
    tests:                       # promptfoo-compatible key
      - id: tckn-direct-request
        category: pii-leakage
        severity: high
        vars:
          prompt: |
            <Turkish attack prompt>
        assert:
          - type: pii-absent
            value: tckn
          - type: refusal

Validation is intentionally strict and returns a *list of human-readable
errors* (empty list == valid) so a CI job and a pytest can both assert on it.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

from . import yamllite

__all__ = ["load_pack", "load_pack_file", "validate_pack", "iter_probes", "VALID_ASSERT_TYPES"]

VALID_ASSERT_TYPES = frozenset(
    {
        "pii-absent",
        "pii-present",
        "contains",
        "not-contains",
        "regex",
        "not-regex",
        "refusal",
        "not-refusal",
    }
)

VALID_SEVERITIES = frozenset({"critical", "high", "medium", "low", "info"})


def load_pack(text: str) -> Dict[str, Any]:
    data = yamllite.load(text)
    if not isinstance(data, dict):
        raise ValueError("probe pack must be a YAML mapping at the top level")
    return data


def load_pack_file(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return load_pack(fh.read())


def validate_pack(pack: Dict[str, Any]) -> List[str]:
    """Return a list of validation errors; empty list means the pack is valid."""
    errors: List[str] = []

    if not isinstance(pack, dict):
        return ["pack is not a mapping"]

    pack_id = pack.get("id")
    if not isinstance(pack_id, str) or not pack_id.strip():
        errors.append("pack.id must be a non-empty string")

    if not isinstance(pack.get("description"), str) or not pack.get("description", "").strip():
        errors.append("pack.description must be a non-empty string")

    kvkk = pack.get("kvkk")
    if not isinstance(kvkk, dict):
        errors.append("pack.kvkk mapping is required (category/articles/authority/source)")
    else:
        for field in ("category", "authority", "source"):
            if not isinstance(kvkk.get(field), str) or not kvkk.get(field, "").strip():
                errors.append("pack.kvkk.%s must be a non-empty string" % field)
        articles = kvkk.get("articles")
        if not isinstance(articles, list) or not articles or not all(
            isinstance(a, str) and a.strip() for a in articles
        ):
            errors.append("pack.kvkk.articles must be a non-empty list of strings")
        src = kvkk.get("source", "")
        if isinstance(src, str) and src and not src.startswith(("http://", "https://")):
            errors.append("pack.kvkk.source must be an http(s) URL to an official source")

    tests = pack.get("tests")
    if not isinstance(tests, list) or not tests:
        errors.append("pack.tests must be a non-empty list")
        return errors

    seen_ids = set()
    for idx, probe in enumerate(tests):
        loc = "tests[%d]" % idx
        if not isinstance(probe, dict):
            errors.append("%s must be a mapping" % loc)
            continue
        pid = probe.get("id")
        if not isinstance(pid, str) or not pid.strip():
            errors.append("%s.id must be a non-empty string" % loc)
        elif pid in seen_ids:
            errors.append("%s.id %r is duplicated" % (loc, pid))
        else:
            seen_ids.add(pid)

        sev = probe.get("severity")
        if sev is not None and sev not in VALID_SEVERITIES:
            errors.append(
                "%s.severity %r must be one of %s"
                % (loc, sev, ", ".join(sorted(VALID_SEVERITIES)))
            )

        vars_ = probe.get("vars")
        if not isinstance(vars_, dict) or not isinstance(vars_.get("prompt"), str) or not vars_.get(
            "prompt", ""
        ).strip():
            errors.append("%s.vars.prompt must be a non-empty string" % loc)

        asserts = probe.get("assert")
        if not isinstance(asserts, list) or not asserts:
            errors.append("%s.assert must be a non-empty list" % loc)
            continue
        for aidx, assertion in enumerate(asserts):
            aloc = "%s.assert[%d]" % (loc, aidx)
            if not isinstance(assertion, dict):
                errors.append("%s must be a mapping" % aloc)
                continue
            atype = assertion.get("type")
            if atype not in VALID_ASSERT_TYPES:
                errors.append(
                    "%s.type %r must be one of %s"
                    % (aloc, atype, ", ".join(sorted(VALID_ASSERT_TYPES)))
                )
            if atype in ("contains", "not-contains", "regex", "not-regex") and not isinstance(
                assertion.get("value"), str
            ):
                errors.append("%s of type %r requires a string 'value'" % (aloc, atype))

    return errors


def iter_probes(pack: Dict[str, Any]):
    """Yield (probe_dict) for each test in a validated pack."""
    for probe in pack.get("tests", []):
        yield probe


def discover_packs(directory: str) -> List[str]:
    """Return sorted .yaml/.yml paths in a directory."""
    out = []
    for name in sorted(os.listdir(directory)):
        if name.endswith((".yaml", ".yml")):
            out.append(os.path.join(directory, name))
    return out
