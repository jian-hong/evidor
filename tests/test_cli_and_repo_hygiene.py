"""CLI end-to-end tests and repository documentation hygiene checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evidor.cli import main
from evidor.demo import _FALLBACK_DOCS

REPO_ROOT = Path(__file__).resolve().parent.parent
REPO_DOCS = REPO_ROOT / "docs"


def test_cli_answer_grounded_json_and_text(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(
        [
            "answer",
            "--docs",
            str(REPO_DOCS),
            "--question",
            "How much do Starter plans cost per seat?",
            "--format",
            "json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["abstain"] is None
    assert len(payload["claims"]) >= 1
    assert "$49" in payload["claims"][0]["text"]


def test_cli_answer_abstain_and_strict_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    rc_normal = main(
        [
            "answer",
            "--docs",
            str(REPO_DOCS),
            "--question",
            "Does Kestrel Cloud offer HIPAA BAA contracts?",
        ]
    )
    assert rc_normal == 0
    assert "ABSTAIN (no_evidence)" in capsys.readouterr().out

    rc_strict = main(
        [
            "answer",
            "--docs",
            str(REPO_DOCS),
            "--question",
            "Does Kestrel Cloud offer HIPAA BAA contracts?",
            "--strict-exit",
        ]
    )
    assert rc_strict == 2
    capsys.readouterr()


def test_cli_audit_and_guard_subcommands(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    audit_out = tmp_path / "audit.json"
    assert (
        main(
            [
                "audit",
                "--docs",
                str(REPO_DOCS),
                "--question",
                "How much do Starter plans cost per seat?",
                "--output",
                str(audit_out),
            ]
        )
        == 0
    )
    audit_data = json.loads(audit_out.read_text(encoding="utf-8"))
    assert audit_data["schema_version"] == "evidor.audit.v1"
    assert audit_data["bundle_sha256"]

    draft = tmp_path / "draft.json"
    draft.write_text(
        json.dumps(
            [
                {
                    "text": "Starter plans cost $49 per seat per month.",
                    "source_id": "company_overview.md",
                    "quote": (
                        "Starter plans cost $49 per seat per month with self-serve onboarding."
                    ),
                },
                {
                    "text": "Starter plans cost $9 per seat per month.",
                    "source_id": "company_overview.md",
                    "quote": (
                        "Starter plans cost $49 per seat per month with self-serve onboarding."
                    ),
                },
            ]
        ),
        encoding="utf-8",
    )
    assert (
        main(
            [
                "guard",
                "--docs",
                str(REPO_DOCS),
                "--draft",
                str(draft),
                "--policy",
                "soft",
                "--format",
                "json",
            ]
        )
        == 0
    )
    guarded = json.loads(capsys.readouterr().out)
    assert guarded["abstain"] is None
    assert len(guarded["claims"]) == 1
    assert guarded["dropped_claims"]

    assert (
        main(
            [
                "guard",
                "--docs",
                str(REPO_DOCS),
                "--draft",
                str(draft),
                "--policy",
                "hard",
            ]
        )
        == 1
    )
    assert "ABSTAIN" in capsys.readouterr().out


def test_cli_verify_subcommand_pass_and_fail(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc_ans = main(
        [
            "answer",
            "--docs",
            str(REPO_DOCS),
            "--question",
            "What encryption protects customer data at rest?",
            "--format",
            "json",
        ]
    )
    assert rc_ans == 0
    good_json = capsys.readouterr().out

    good_file = tmp_path / "good_answer.json"
    good_file.write_text(good_json, encoding="utf-8")

    assert main(["verify", "--docs", str(REPO_DOCS), "--answer", str(good_file)]) == 0
    assert "Verification PASSED" in capsys.readouterr().out

    tampered_data = json.loads(good_json)
    tampered_data["claims"][0]["citation"]["source_id"] = "rogue_doc.md"
    bad_file = tmp_path / "bad_answer.json"
    bad_file.write_text(json.dumps(tampered_data), encoding="utf-8")

    assert main(["verify", "--docs", str(REPO_DOCS), "--answer", str(bad_file)]) == 1
    assert "outside_manifest" in capsys.readouterr().out


def test_cli_demo_runs_and_fallback_docs_stay_synced(
    capsys: pytest.CaptureFixture[str],
) -> None:
    for filename, expected_text in _FALLBACK_DOCS.items():
        actual = (REPO_DOCS / filename).read_text(encoding="utf-8")
        assert actual == expected_text

    rc = main(["demo", "--docs", str(REPO_DOCS), "--format", "json"])
    assert rc == 0
    demo_data = json.loads(capsys.readouterr().out)
    scenarios = demo_data["scenarios"]
    assert len(scenarios) == 4
    assert scenarios[0]["evidor_answer"]["abstain"] is None
    assert scenarios[1]["evidor_answer"]["abstain"]["reason"] == "no_evidence"
    assert scenarios[2]["evidor_answer"]["abstain"]["reason"] == "unsupported_claim"
    assert scenarios[3]["evidor_answer"]["abstain"]["reason"] == "outside_manifest"


def test_markdown_files_contain_no_em_or_en_dashes() -> None:
    md_files = sorted(
        p for p in REPO_ROOT.rglob("*.md") if ".venv" not in p.parts and ".git" not in p.parts
    )
    assert md_files, "Expected markdown documentation files in repository."
    for md_path in md_files:
        content = md_path.read_text(encoding="utf-8")
        assert "\u2014" not in content, f"Found forbidden em dash in {md_path}"
        assert "\u2013" not in content, f"Found forbidden en dash in {md_path}"


def test_backlog_seeder_dry_run_has_all_15_enhancements() -> None:
    import subprocess
    import sys

    script = REPO_ROOT / "scripts" / "seed_backlog_issues.py"
    out = subprocess.check_output([sys.executable, str(script), "--dry-run"], text=True)
    items = json.loads(out)
    assert len(items) == 15
    for item in items:
        assert item["labels"] == ["enhancement"]
        assert "\u2014" not in item["title"] and "\u2014" not in item["body"]
        assert "\u2013" not in item["title"] and "\u2013" not in item["body"]
