"""Command-line interface for evidor."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from evidor import __version__, answer
from evidor.demo import run_demo
from evidor.llm import OpenAICompatibleClient
from evidor.manifest import Manifest
from evidor.models import Answer
from evidor.verifier import Verifier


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
    ans_parser.add_argument(
        "--docs",
        required=True,
        type=Path,
        help="Directory of allowed session documents.",
    )
    ans_parser.add_argument(
        "--question",
        required=True,
        help="Natural-language question to answer.",
    )
    ans_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
        help="Output format (default: text).",
    )
    ans_parser.add_argument(
        "--max-claims",
        type=int,
        default=3,
        help="Maximum number of cited claims to emit in extractive mode (default: 3).",
    )
    ans_parser.add_argument(
        "--min-coverage",
        type=float,
        default=0.6,
        help="Minimum lexical token coverage required per claim (default: 0.6).",
    )
    ans_parser.add_argument(
        "--llm-model",
        default=None,
        help="Optional OpenAI-compatible model name (uses EVIDOR_API_KEY / OPENAI_API_KEY).",
    )
    ans_parser.add_argument(
        "--strict-exit",
        action="store_true",
        help="Exit with code 2 when evidor abstains.",
    )

    ver_parser = subparsers.add_parser(
        "verify",
        help="Verify an Answer JSON file against a session document folder.",
    )
    ver_parser.add_argument(
        "--docs",
        required=True,
        type=Path,
        help="Directory of allowed session documents.",
    )
    ver_parser.add_argument(
        "--answer",
        required=True,
        dest="answer_path",
        help="Path to Answer JSON file (or '-' for stdin).",
    )
    ver_parser.add_argument(
        "--min-coverage",
        type=float,
        default=0.6,
        help="Minimum lexical token coverage required per claim (default: 0.6).",
    )
    ver_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
        help="Output format (default: text).",
    )

    demo_parser = subparsers.add_parser(
        "demo",
        help="Run the side-by-side hallucinated answer vs evidor demo.",
    )
    demo_parser.add_argument(
        "--docs",
        type=Path,
        default=None,
        help="Optional docs folder (defaults to repo docs/ or built-in Kestrel sample).",
    )
    demo_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        dest="output_format",
        help="Output format (default: text).",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        output = run_demo(docs_dir=args.docs, output_format=args.output_format)
        print(output)
        return 0

    try:
        manifest = Manifest.from_directory(args.docs)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    verifier = Verifier(min_token_coverage=args.min_coverage)

    if args.command == "answer":
        try:
            llm_client = OpenAICompatibleClient(model=args.llm_model) if args.llm_model else None
            result = answer(
                args.question,
                manifest,
                llm_client=llm_client,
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

        if args.strict_exit and result.is_abstained:
            return 2
        return 0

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

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
