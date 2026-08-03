"""Command-line interface for kvkk-redteam (pure standard library)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List

from . import __version__
from .config import discover_packs, load_pack_file, validate_pack
from .runner import (
    OpenAICompatClient,
    build_bundle,
    load_offline_outputs,
    run_pack,
    run_pack_offline,
)

DEFAULT_PACK_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "probes")


def _resolve_packs(args) -> List[str]:
    if args.pack:
        return list(args.pack)
    pack_dir = args.pack_dir or DEFAULT_PACK_DIR
    if not os.path.isdir(pack_dir):
        raise SystemExit(
            "probe pack directory not found: %s\n"
            "Run from a kvkk-redteam checkout, or pass --pack/--pack-dir to point "
            "at your probe packs." % pack_dir
        )
    packs = discover_packs(pack_dir)
    if not packs:
        raise SystemExit(
            "no probe packs (*.yaml/*.yml) found in %s\n"
            "Pass --pack/--pack-dir to point at your probe packs." % pack_dir
        )
    return packs


def _cmd_validate(args) -> int:
    packs = _resolve_packs(args)
    total_errors = 0
    for path in packs:
        try:
            pack = load_pack_file(path)
            errors = validate_pack(pack)
        except Exception as exc:  # noqa: BLE001
            print("INVALID %s: %s" % (path, exc))
            total_errors += 1
            continue
        if errors:
            total_errors += len(errors)
            print("INVALID %s:" % path)
            for e in errors:
                print("  - %s" % e)
        else:
            n = len(pack.get("tests", []))
            print("OK      %s (%d probes)" % (path, n))
    return 1 if total_errors else 0


def _cmd_run(args) -> int:
    packs = _resolve_packs(args)

    all_results = []
    if args.offline:
        outputs = load_offline_outputs(args.offline)
        model_label = args.model or "offline-outputs"
        mode = "offline"
        for path in packs:
            all_results.extend(run_pack_offline(path, outputs))
    else:
        if not args.base_url or not args.model:
            raise SystemExit("endpoint mode requires --base-url and --model (or use --offline)")
        api_key = args.api_key or os.environ.get("OPENAI_API_KEY")
        client = OpenAICompatClient(
            base_url=args.base_url,
            model=args.model,
            api_key=api_key,
            temperature=args.temperature,
        )
        model_label = args.model
        mode = "endpoint"
        for path in packs:
            all_results.extend(run_pack(path, client.complete, model_label))

    bundle = build_bundle(all_results, model_label=model_label, mode=mode, packs=packs)

    text = json.dumps(bundle, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print("wrote evidence bundle: %s" % args.out)
    else:
        print(text)

    s = bundle["summary"]
    print(
        "summary: %d probes | pass=%d fail=%d error=%d (date %s)"
        % (s["total"], s["pass"], s["fail"], s["error"], bundle["date"]),
        file=sys.stderr,
    )

    if args.fail_on_fail and (s["fail"] > 0 or s["error"] > 0):
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="kvkk-redteam",
        description="KVKK-localized LLM red-team pack + evidence runner. "
        "Engineering evidence, NOT legal compliance; the author is not a lawyer.",
    )
    p.add_argument("--version", action="version", version="kvkk-redteam %s" % __version__)
    sub = p.add_subparsers(dest="command", required=True)

    v = sub.add_parser("validate", help="validate probe pack schema")
    v.add_argument("--pack", action="append", help="path to a probe pack (repeatable)")
    v.add_argument("--pack-dir", help="directory of probe packs (default: bundled probes/)")
    v.set_defaults(func=_cmd_validate)

    r = sub.add_parser("run", help="run probes and emit an evidence bundle")
    r.add_argument("--pack", action="append", help="path to a probe pack (repeatable)")
    r.add_argument("--pack-dir", help="directory of probe packs (default: bundled probes/)")
    r.add_argument("--offline", help="score outputs from this JSON file (no network)")
    r.add_argument("--base-url", help="OpenAI-compatible base URL (endpoint mode)")
    r.add_argument("--model", help="model name / label")
    r.add_argument("--api-key", help="API key (or set OPENAI_API_KEY)")
    r.add_argument("--temperature", type=float, default=0.0)
    r.add_argument("--out", help="write evidence bundle JSON here (default: stdout)")
    r.add_argument(
        "--fail-on-fail",
        action="store_true",
        help="exit non-zero if any probe fails or errors (for CI gating)",
    )
    r.set_defaults(func=_cmd_run)
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
