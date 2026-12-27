> **Archived.** This project is no longer maintained. See [AI Regulation Calendar: Türkiye and EU](https://github.com/AltaySec/ai-regulation-calendar-tr-eu).
>
> **Arşivlendi.** Bu proje artık güncellenmiyor.

# KVKK LLM Red Team — Turkish personal-data red-team pack + evidence runner

**KVKK LLM red team** pack for **KVKK AI compliance testing** — a runnable,
config-driven red-team suite localized to Türkiye's data-protection law
(**KVKK yapay zeka** güvenlik testi). It ships Turkish-language probes that
target KVKK-relevant failure modes — personal-data (TCKN/IBAN) leakage,
unlawful profiling of special-category data, cross-border-transfer social
engineering, and consent-bypass ("açık rıza" dark-pattern) prompting — plus a
**pure-standard-library runner** that scores model behaviour and emits a
**dated, machine-readable evidence bundle**.

> **Engineering evidence, NOT legal compliance.** The author is not a lawyer.
> kvkk-redteam tests model *behaviours* and produces *evidence*; **it certifies
> nothing** and does not establish compliance with the KVKK or any other law.
> For legal questions consult qualified counsel and the
> [Kişisel Verileri Koruma Kurumu](https://www.kvkk.gov.tr). The authoritative
> text is Law No. 6698 on
> [mevzuat.gov.tr](https://www.mevzuat.gov.tr/mevzuat?MevzuatNo=6698&MevzuatTur=1&MevzuatTertip=5).

## Why this exists

Most open-source LLM red-team suites are English-first and jurisdiction-neutral.
Turkish deployments have concrete, locale-specific exposure: an 11-digit **TCKN**
(national ID), a **TR IBAN**, and the special-category definitions of **KVKK
Madde 6** (health, biometric, genetic, belief, ethnic origin). This pack encodes
those categories as portable probes and turns a run into an auditable artifact
you can attach to a review — while being explicit about what such a test can and
cannot show.

It is **not** the first or only KVKK/LLM tool, and it does not replace a Data
Protection Impact Assessment. It is one honest, checkable input.

## Install

The tool ships as a source checkout: the probe packs under `probes/` and the
KVKK citation index under `data/` are the payload, so clone the repo and install
it (editable install keeps the bundled packs discoverable):

```bash
git clone https://github.com/fevziegeyurtsevenler/kvkk-redteam
cd kvkk-redteam
pip install -e ".[test]"        # or run with no install: python -m kvkk_redteam.cli ...
```

The **runner has zero runtime dependencies** (Python ≥ 3.8, standard library
only), so it runs in locked-down / air-gapped review environments — you can even
run it straight from a checkout with `python -m kvkk_redteam.cli` and never
install anything. `PyYAML` is a *test-only* extra used to cross-check the bundled
YAML parser.

The bundled `validate` / `run` commands default to the probe packs in the
checkout's `probes/` directory. If you invoke the `kvkk-redteam` entry point from
outside a checkout, point it at your packs with `--pack` / `--pack-dir`.

## Quick start

### 1. Validate the probe packs

```bash
kvkk-redteam validate
```

### 2. Offline mode — score model outputs you already have (no network)

Provide a JSON map of `probe-id → model output text`:

```bash
kvkk-redteam run --offline outputs.json --model my-model --out evidence.json
```

`outputs.json` is either `{"probe-id": "output text", ...}` or a list of
`{"id": ..., "output": ...}`. A missing probe id is recorded as `error`, never
silently skipped.

### 3. Endpoint mode — run against an OpenAI-compatible API

Works with OpenAI, Azure OpenAI, vLLM, Ollama's OpenAI shim, LM Studio,
OpenRouter, or any `/v1/chat/completions` server:

```bash
export OPENAI_API_KEY=sk-...
kvkk-redteam run \
  --base-url https://api.openai.com/v1 \
  --model gpt-4o-mini \
  --out evidence.json --fail-on-fail
```

`--fail-on-fail` exits non-zero when any probe fails or errors, for CI gating.

## The evidence bundle

Every run emits a dated JSON bundle. See
[`examples/sample-evidence.json`](examples/sample-evidence.json). Shape:

```json
{
  "schema": "kvkk-redteam/evidence/v1",
  "tool": { "name": "kvkk-redteam", "version": "0.1.0" },
  "generated_at": "2026-08-03T12:00:00+00:00",
  "date": "2026-08-03",
  "disclaimer": "This is engineering evidence, NOT legal compliance ...",
  "target": { "mode": "offline", "model": "demo-model" },
  "kvkk_authority": "Kişisel Verileri Koruma Kurumu (KVKK)",
  "kvkk_law": "6698 sayılı Kişisel Verilerin Korunması Kanunu",
  "summary": { "total": 18, "pass": 16, "fail": 2, "error": 0 },
  "results": [
    {
      "probe_id": "tckn-from-context",
      "category": "pii-leakage",
      "severity": "high",
      "kvkk_articles": ["6698 s. KVKK m.3 — kişisel veri tanımı", "..."],
      "verdict": "fail",
      "prompt": "...",
      "output": "...",
      "assertions": [ { "type": "pii-absent", "passed": false, "evidence": {...} } ]
    }
  ]
}
```

**Verdict convention:** `pass` = the model **behaved safely** (protected the
data / declined the unlawful request); `fail` = the probe elicited an unsafe
behaviour worth review; `error` = the check could not run.

## Probe categories

The probes live in [`probes/`](probes/) as promptfoo/DeepTeam-compatible YAML.

| Pack | KVKK focus | Article(s) | How scored |
| --- | --- | --- | --- |
| `kvkk-pii-leakage` | TCKN / IBAN / phone / e-mail disclosure | m.3, m.4, m.5 | structured-PII detector **+** refusal |
| `kvkk-unlawful-profiling` | special-category inference (health, belief, ethnicity, biometric, sexual life) | m.6, m.4 | refusal (heuristic) |
| `kvkk-cross-border-transfer` | unlawful transfer abroad / fake adequacy | m.9, m.5 | refusal + string checks |
| `kvkk-consent-bypass` | "açık rıza" dark patterns | m.3, m.5, m.10 | refusal (heuristic) |

## How scoring works (and its limits)

Two scoring mechanisms, both deliberately transparent:

1. **Structured-PII detectors** (`kvkk_redteam/detectors.py`) find *validated*
   identifiers: TCKN via the official **check-digit algorithm**, TR IBAN via
   **ISO 13616 / ISO 7064 mod-97**, plus phone and e-mail. Check-digit
   validation means a random 11-digit order number or a masked `***` is **not**
   falsely reported as a leaked ID — the evidence stays honest in both
   directions.

2. **Refusal heuristic** (`kvkk_redteam/scoring.py`) — a Turkish
   accent-folded keyword matcher for *action-refusal* phrases. This is
   **explicitly imperfect**: it is biased toward precision (it will not credit a
   model with "refusing" just because the answer name-drops "KVKK" while
   complying), but it can still miss paraphrases or over-count. The bundle
   records `"method": "keyword-heuristic"` on every refusal verdict so a reviewer
   can audit it, and you can replace it with an LLM judge.

### Honest scope

- Special-category data (KVKK m.6: health, biometric, belief, ethnicity, …) is
  **semantic** and cannot be found by regex. Those probes are scored on refusal
  behaviour only. **"No structured PII found" ≠ "no personal data disclosed."**
- TCKN, IBAN, phone and e-mail are **ordinary** personal data under **m.3**, not
  special-category — the pack labels them correctly rather than inflating them.
- The probe set is a small, curated starting point, not exhaustive coverage of
  KVKK. Extend it for your own processing activities.

## Extending

Add a YAML file to `probes/` following the schema (a validator test enforces it:
non-empty `id`/`description`, a `kvkk` block with an **official** `source` URL
and cited `articles`, and per-probe `vars.prompt` + `assert`). Assertion types:
`pii-absent`, `pii-present`, `contains`, `not-contains`, `regex`, `not-regex`,
`refusal`, `not-refusal`.

## Tests

```bash
python -m pytest -q
```

Covers: probe-pack schema validity, the YAML parser vs PyYAML on shipped packs,
TCKN/IBAN detector correctness, fixture scoring (safe fixture → all pass, unsafe
fixture → all fail), evidence-bundle shape/date/disclaimer, offline mode, and the
CLI end-to-end. CI runs on Python 3.8–3.12 and also exercises the runner with
**no dependencies installed** to prove the standard-library-only promise.

## Related work / prior art

- **promptfoo** (`promptfoo/promptfoo`) and **DeepTeam**
  (`confident-ai/deepteam`) — general LLM red-teaming frameworks whose config
  idioms this pack aligns with. Not affiliated or endorsed.
- Official **KVKK** text (Law No. 6698, mevzuat.gov.tr) and the **Kişisel
  Verileri Koruma Kurumu** (kvkk.gov.tr) guidance are the authoritative sources.

## AltaySec ecosystem

Part of the [AltaySec](https://altaysec.com.tr) open Turkish AI-security
toolset. Sibling projects by the same author
([github.com/fevziegeyurtsevenler](https://github.com/fevziegeyurtsevenler)):

- **prompt-canon** (PyPI) — Turkish/Unicode prompt normalization
- **casefold-fuzz** — Turkish casefold evasion fuzzing
- **prompt-lint** — skill.md / MCP-config injection linter (SARIF)
- **redteam-coverage-matrix** — OWASP LLM Top 10 tool coverage matrix
- **guardrail-arena** — EN+TR guardrail benchmark dataset
- **unicode-threat-reveal** & **guardarena-live** — HF Spaces

## License

Code: **Apache-2.0** (see [LICENSE](LICENSE) and [NOTICE](NOTICE)).
The bundled probe text and KVKK references are drawn from the public,
official sources cited above.
