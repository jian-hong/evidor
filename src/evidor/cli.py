"""Command-line interface for evidor."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from evidor import __version__, answer, verify
from evidor.audit import export_audit_json
from evidor.demo import run_demo
from evidor.llm import LLMClient, LLMEngine, OpenAICompatibleClient
from evidor.manifest import Manifest
from evidor.models import Answer
from evidor.policy import AbstainPolicy
from evidor.verifier import Verifier, guard_draft


def _load_manifest(docs: Path) -> Manifest:
    return Manifest.from_directory(docs)


def _parse_policy(value: str) -> AbstainPolicy:
    try:
        return AbstainPolicy(value.lower())
    except ValueError as exc:
        msg = f"Invalid abstain policy '{value}'. Use 'hard' or 'soft'."
        raise argparse.ArgumentTypeError(msg) from exc


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evidor",
        description="Evidence-bound answering: every claim cites a source span, or abstains.",
    )
    parser.add_argument("--version", action="version", version=f"evidor {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    ans_parser = subparsers.add_parser(
        "answer",
        help="Answer a question against a session document folder.",
    )
    ans_parser.add_argument("--docs", required=True, type=Path, help="Session document directory.")
    ans_parser.add_argument("--question", required=True, help="Natural-language question.")
    ans_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
    )
    ans_parser.add_argument("--max-claims", type=int, default=3)
    ans_parser.add_argument("--min-coverage", type=float, default=0.6)
    ans_parser.add_argument("--llm-model", default=None)
    ans_parser.add_argument("--strict-exit", action="store_true")

    ver_parser = subparsers.add_parser("verify", help="Verify an Answer JSON file.")
    ver_parser.add_argument("--docs", required=True, type=Path)
    ver_parser.add_argument("--answer", required=True, dest="answer_path")
    ver_parser.add_argument("--min-coverage", type=float, default=0.6)
    ver_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
    )

    audit_parser = subparsers.add_parser("audit", help="Export a compliance audit JSON bundle.")
    audit_parser.add_argument("--docs", required=True, type=Path)
    audit_parser.add_argument("--question", required=True)
    audit_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write JSON file (stdout if omitted).",
    )
    audit_parser.add_argument("--policy", type=_parse_policy, default=AbstainPolicy.HARD)
    audit_parser.add_argument("--min-coverage", type=float, default=0.6)
    audit_parser.add_argument("--llm-model", default=None)

    guard_parser = subparsers.add_parser(
        "guard",
        help="Verify draft claim JSON before an agent speaks.",
    )
    guard_parser.add_argument("--docs", required=True, type=Path)
    guard_parser.add_argument(
        "--draft",
        required=True,
        help="Path to JSON list of claim dicts, or '-' for stdin.",
    )
    guard_parser.add_argument("--policy", type=_parse_policy, default=AbstainPolicy.HARD)
    guard_parser.add_argument("--min-coverage", type=float, default=0.6)
    guard_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
    )

    demo_parser = subparsers.add_parser("demo", help="Hallucination vs evidor side-by-side demo.")
    demo_parser.add_argument("--docs", type=Path, default=None)
    demo_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
    )

    return parser


def _load_llm(model: str | None) -> LLMClient | None:
    return OpenAICompatibleClient(model=model) if model else None


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        print(run_demo(docs_dir=args.docs, output_format=args.output_format))
        return 0

    try:
        manifest = _load_manifest(args.docs)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    min_cov = getattr(args, "min_coverage", 0.6)
    verifier = Verifier(min_token_coverage=min_cov)

    if args.command == "answer":
        try:
            result = answer(
                args.question,
                manifest,
                llm_client=_load_llm(args.llm_model),
                verifier=verifier,
                max_claims=args.max_claims,
            )
        except (ValueError, RuntimeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        if args.output_format == "json":
            print(json.dumps(result.model_dump(mode="json"), indent=2))
        else:
            print(result.render_text())
        return 2 if args.strict_exit and result.is_abstained else 0

    if args.command == "verify":
        try:
            raw_json = (
                sys.stdin.read()
                if args.answer_path == "-"
                else Path(args.answer_path).read_text(encoding="utf-8")
            )
            candidate = Answer.model_validate_json(raw_json)
        except (OSError, ValidationError, ValueError) as exc:
            print(f"error: invalid Answer payload: {exc}", file=sys.stderr)
            return 1

        report = verifier.verify(candidate, manifest)
        if args.output_format == "json":
            print(json.dumps(report.model_dump(mode="json"), indent=2))
        else:
            status = "PASSED" if report.passed else f"FAILED ({report.abstain_reason})"
            print(f"Verification {status}: {report.detail}")
        return 0 if report.passed else 1

    if args.command == "guard":
        try:
            raw = (
                sys.stdin.read()
                if args.draft == "-"
                else Path(args.draft).read_text(encoding="utf-8")
            )
            draft = json.loads(raw)
            if not isinstance(draft, list):
                raise ValueError("Draft JSON must be a list of claim objects.")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"error: invalid draft payload: {exc}", file=sys.stderr)
            return 1
        result = guard_draft(draft, manifest, verifier=verifier, policy=args.policy)
        if args.output_format == "json":
            print(json.dumps(result.model_dump(mode="json"), indent=2))
        else:
            print(result.render_text())
        return 0 if not result.is_abstained else 1

    if args.command == "audit":
        try:
            llm_client = _load_llm(args.llm_model)
            if llm_client is not None:
                result = LLMEngine(llm_client, verifier=verifier).answer(args.question, manifest)
                engine = f"evidor.llm:{args.llm_model}"
            else:
                result = answer(args.question, manifest, verifier=verifier)
                engine = "evidor.extractive"
            report = verify(result, manifest, verifier=verifier)
            payload = export_audit_json(
                question=args.question,
                manifest=manifest,
                answer=result,
                report=report,
                engine=engine,
                policy=args.policy.value,
            )
        except (ValueError, RuntimeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if args.output:
            args.output.write_text(payload + "\n", encoding="utf-8")
        else:
            print(payload)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
