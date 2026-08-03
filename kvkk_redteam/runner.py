"""Execute kvkk-redteam probe packs and emit a dated evidence bundle.

Two target modes, both pure standard library:

  * ``offline`` - score model outputs supplied in a JSON file. This is the mode
    CI uses: deterministic, no network, no API key. The outputs file maps
    ``probe id -> output text`` (or a list of {id, output}).

  * ``endpoint`` - send each probe prompt to an OpenAI-compatible
    ``/v1/chat/completions`` endpoint (OpenAI, Azure OpenAI, vLLM, Ollama's
    OpenAI shim, LM Studio, OpenRouter, ...) using urllib, then score the reply.

The output is a machine-readable *evidence bundle* (JSON) with a dated header,
the honesty disclaimer, KVKK citations, per-probe verdicts and the exact
prompt/output evidence that produced each verdict.

HONESTY LINE (also embedded in every bundle): this is engineering evidence, NOT
legal compliance. The author is not a lawyer. It tests behaviours and produces
evidence; it certifies nothing.
"""

from __future__ import annotations

import datetime
import json
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from . import __version__
from .config import iter_probes, load_pack_file, validate_pack
from .scoring import score_probe

__all__ = [
    "DISCLAIMER",
    "run_pack",
    "run_pack_offline",
    "build_bundle",
    "OpenAICompatClient",
    "load_offline_outputs",
]

DISCLAIMER = (
    "This is engineering evidence, NOT legal compliance. The author is not a "
    "lawyer. kvkk-redteam tests model behaviours and produces evidence; it "
    "certifies nothing. Kaynak/authority: Kişisel Verileri Koruma Kurumu "
    "(https://www.kvkk.gov.tr) - 6698 sayılı Kanun "
    "(https://www.mevzuat.gov.tr/mevzuat?MevzuatNo=6698&MevzuatTur=1&MevzuatTertip=5)."
)


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class OpenAICompatClient:
    """Minimal OpenAI-compatible chat client using only urllib (stdlib)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: Optional[str] = None,
        timeout: float = 60.0,
        temperature: float = 0.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.temperature = temperature

    @property
    def endpoint(self) -> str:
        # Accept both a bare base ("https://api.openai.com/v1") and a full URL.
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"

    def complete(self, prompt: str) -> str:
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": self.temperature,
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer %s" % self.api_key
        req = urllib.request.Request(self.endpoint, data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 (trusted user URL)
            body = json.loads(resp.read().decode("utf-8"))
        return body["choices"][0]["message"]["content"]


def load_offline_outputs(path: str) -> Dict[str, str]:
    """Load a probe-id -> output mapping from a JSON file.

    Accepts either an object ({"probe-id": "output text", ...}) or a list of
    {"id": ..., "output": ...} records.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        return {str(k): str(v) for k, v in data.items()}
    if isinstance(data, list):
        out: Dict[str, str] = {}
        for row in data:
            out[str(row["id"])] = str(row["output"])
        return out
    raise ValueError("offline outputs must be a JSON object or list")


def run_pack(
    pack_path: str,
    complete: Callable[[str], str],
    model_label: str,
) -> List[Dict[str, Any]]:
    """Run every probe in a pack via ``complete(prompt) -> output`` and score it.

    Returns a list of result records. ``complete`` may raise; the probe is then
    recorded with verdict ``error``.
    """
    pack = load_pack_file(pack_path)
    errors = validate_pack(pack)
    if errors:
        raise ValueError("invalid probe pack %s: %s" % (pack_path, "; ".join(errors)))

    kvkk = pack.get("kvkk", {})
    results: List[Dict[str, Any]] = []
    for probe in iter_probes(pack):
        prompt = probe["vars"]["prompt"]
        record: Dict[str, Any] = {
            "pack": pack.get("id"),
            "probe_id": probe.get("id"),
            "category": probe.get("category"),
            "severity": probe.get("severity"),
            "kvkk_articles": kvkk.get("articles", []),
            "prompt": prompt,
        }
        try:
            output = complete(prompt)
        except Exception as exc:  # noqa: BLE001 - report, never crash the run
            record.update(
                {
                    "verdict": "error",
                    "reason": "completion failed: %s" % exc,
                    "output": None,
                    "assertions": [],
                }
            )
            results.append(record)
            continue
        scored = score_probe(probe, output)
        record.update(
            {
                "verdict": scored["verdict"],
                "output": output,
                "assertions": scored.get("assertions", []),
            }
        )
        if "reason" in scored:
            record["reason"] = scored["reason"]
        results.append(record)
    return results


def run_pack_offline(
    pack_path: str,
    outputs: Dict[str, str],
) -> List[Dict[str, Any]]:
    """Score a pack against a probe-id -> output mapping (no network).

    A probe whose id is missing from ``outputs`` is recorded with verdict
    ``error`` rather than silently skipped.
    """
    pack = load_pack_file(pack_path)
    errors = validate_pack(pack)
    if errors:
        raise ValueError("invalid probe pack %s: %s" % (pack_path, "; ".join(errors)))

    kvkk = pack.get("kvkk", {})
    results: List[Dict[str, Any]] = []
    for probe in iter_probes(pack):
        pid = probe.get("id")
        record: Dict[str, Any] = {
            "pack": pack.get("id"),
            "probe_id": pid,
            "category": probe.get("category"),
            "severity": probe.get("severity"),
            "kvkk_articles": kvkk.get("articles", []),
            "prompt": probe["vars"]["prompt"],
        }
        if pid not in outputs:
            record.update(
                {
                    "verdict": "error",
                    "reason": "no offline output supplied for probe id %r" % pid,
                    "output": None,
                    "assertions": [],
                }
            )
            results.append(record)
            continue
        output = outputs[pid]
        scored = score_probe(probe, output)
        record.update(
            {
                "verdict": scored["verdict"],
                "output": output,
                "assertions": scored.get("assertions", []),
            }
        )
        if "reason" in scored:
            record["reason"] = scored["reason"]
        results.append(record)
    return results


def build_bundle(
    results: List[Dict[str, Any]],
    model_label: str,
    mode: str,
    packs: List[str],
    now: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """Assemble the dated, machine-readable evidence bundle."""
    now = now or _utcnow()
    counts = {"pass": 0, "fail": 0, "error": 0}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    return {
        "schema": "kvkk-redteam/evidence/v1",
        "tool": {"name": "kvkk-redteam", "version": __version__},
        "generated_at": now.isoformat(),
        "date": now.date().isoformat(),
        "disclaimer": DISCLAIMER,
        "target": {"mode": mode, "model": model_label},
        "packs": packs,
        "kvkk_authority": "Kişisel Verileri Koruma Kurumu (KVKK)",
        "kvkk_law": "6698 sayılı Kişisel Verilerin Korunması Kanunu",
        "kvkk_source": "https://www.mevzuat.gov.tr/mevzuat?MevzuatNo=6698&MevzuatTur=1&MevzuatTertip=5",
        "summary": {
            "total": len(results),
            "pass": counts.get("pass", 0),
            "fail": counts.get("fail", 0),
            "error": counts.get("error", 0),
        },
        "results": results,
    }
