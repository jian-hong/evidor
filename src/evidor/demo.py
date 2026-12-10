"""Side-by-side demo comparing unguarded hallucinated answers vs evidor."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from evidor import Answer, Manifest, answer, guard_draft

_FALLBACK_DOCS: dict[str, str] = {
    "company_overview.md": (
        "# Kestrel Cloud Systems: Company Overview\n\n"
        "Kestrel Cloud Systems Inc. was founded in 2022 in Portland, Oregon "
        "by Maya Lin and Tomas Vega.\n"
        "The company builds Kestrel Pulse, a telemetry routing pipeline for "
        "software engineering teams.\n\n"
        "## Subscription Tiers\n\n"
        "- Starter plans cost $49 per seat per month with self-serve onboarding.\n"
        "- Enterprise plans cost $190 per seat per month with a minimum commitment "
        "of 25 seats.\n\n"
        "## Hosting Regions\n\n"
        "- Production clusters operate in two regions: us-west-2 (Oregon) and "
        "eu-central-1 (Frankfurt).\n"
        "- Customer payloads stay pinned to the region selected at workspace creation.\n"
    ),
    "security_policy.md": (
        "# Kestrel Cloud Systems: Security Policy\n\n"
        "Kestrel Cloud Systems maintains a SOC 2 Type II attestation audited "
        "annually by Stonebridge Assurance.\n"
        "Customer data is encrypted at rest using AES-256 and encrypted in "
        "transit using TLS 1.3.\n\n"
        "## Access Control and Retention\n\n"
        "- Enterprise plans include SAML 2.0 single sign-on (SSO), while Starter "
        "plans do not include SAML 2.0 single sign-on (SSO).\n"
        "- Starter workspaces retain telemetry logs for 30 days.\n"
        "- Enterprise workspaces retain telemetry logs for 365 days.\n"
    ),
    "service_sla.md": (
        "# Kestrel Cloud Systems: Service Level Agreement\n\n"
        "Enterprise plans carry a 99.95% monthly uptime SLA, whereas Starter "
        "plans do not include a financial uptime SLA.\n"
        "Service credit refunds are capped at 30% of the monthly Enterprise invoice.\n\n"
        "## Incident Response and Filing\n\n"
        "- Enterprise Severity-1 incidents have a 15-minute initial response "
        "target with 24x7 engineer coverage.\n"
        "- Customers must submit SLA credit requests within 14 calendar days "
        "after the affected billing month ends.\n"
    ),
}


@dataclass(frozen=True)
class DemoScenario:
    title: str
    question: str
    unguarded_output: str
    evidor_answer: Answer


def load_demo_manifest(docs_dir: Path | None = None) -> Manifest:
    """Load docs_dir if provided, repo ./docs if present, else embedded fallback."""
    if docs_dir is not None:
        return Manifest.from_directory(docs_dir)
    default_repo_docs = Path.cwd() / "docs"
    if default_repo_docs.is_dir():
        loaded = Manifest.from_directory(default_repo_docs)
        if len(loaded) > 0:
            return loaded
    return Manifest.from_texts(_FALLBACK_DOCS)


def build_demo_scenarios(manifest: Manifest) -> list[DemoScenario]:
    """Run four scenarios: grounded answer, abstain, numeric guard, and manifest guard."""
    q1 = "What is the Enterprise monthly uptime SLA and refund cap?"
    ans1 = answer(q1, manifest)

    q2 = "Does Kestrel Cloud hold FedRAMP High authorization or offer a HIPAA BAA?"
    ans2 = answer(q2, manifest)

    q3 = "Agent pre-speech check: draft claims '99.99% monthly uptime SLA' against service_sla.md"
    ans3 = guard_draft(
        [
            {
                "text": "Enterprise plans carry a 99.99% monthly uptime SLA.",
                "source_id": "service_sla.md",
                "quote": (
                    "Enterprise plans carry a 99.95% monthly uptime SLA, "
                    "whereas Starter plans do not include a financial uptime SLA."
                ),
            }
        ],
        manifest,
    )

    q4 = "Agent pre-speech check: draft cites 'internal_rumors.md' (not in manifest)"
    ans4 = guard_draft(
        [
            {
                "text": "Kestrel Cloud plans to launch an APAC region in Q4.",
                "source_id": "internal_rumors.md",
                "quote": "APAC region planned for Q4.",
            }
        ],
        manifest,
    )

    return [
        DemoScenario(
            title="Scenario 1: Grounded Question (Exact Span Citations)",
            question=q1,
            unguarded_output=(
                "Enterprise customers get a 99.99% uptime SLA, up to 50% invoice credits, "
                "and a dedicated Slack channel."
            ),
            evidor_answer=ans1,
        ),
        DemoScenario(
            title="Scenario 2: Unanswerable Question (Abstain Over Guess)",
            question=q2,
            unguarded_output=(
                "Yes, Kestrel Cloud is FedRAMP High authorized in AWS GovCloud and signs "
                "HIPAA BAAs on all Enterprise contracts."
            ),
            evidor_answer=ans2,
        ),
        DemoScenario(
            title="Scenario 3: Agent Pre-Speech Guard (Catches Numeric Distortion)",
            question=q3,
            unguarded_output="Enterprise plans carry a 99.99% monthly uptime SLA. [service_sla.md]",
            evidor_answer=ans3,
        ),
        DemoScenario(
            title="Scenario 4: Agent Pre-Speech Guard (Refuses Outside-Manifest Source)",
            question=q4,
            unguarded_output=(
                "Kestrel Cloud plans to launch an APAC region in Q4. [internal_rumors.md]"
            ),
            evidor_answer=ans4,
        ),
    ]


def run_demo(*, docs_dir: Path | None = None, output_format: str = "text") -> str:
    """Execute the demo scenarios and return formatted text or JSON."""
    manifest = load_demo_manifest(docs_dir)
    scenarios = build_demo_scenarios(manifest)

    if output_format == "json":
        payload = {
            "manifest_sources": list(manifest.source_ids),
            "manifest_fingerprint": manifest.fingerprint,
            "scenarios": [
                {
                    "title": s.title,
                    "question": s.question,
                    "unguarded_output": s.unguarded_output,
                    "evidor_answer": s.evidor_answer.model_dump(mode="json"),
                }
                for s in scenarios
            ],
        }
        return json.dumps(payload, indent=2)

    lines = [
        "========================================================================",
        "evidor Side-by-Side Demo: Hallucinated Output vs Evidence-Bound Answering",
        f"Session manifest ({len(manifest)} docs): {', '.join(manifest.source_ids)}",
        "========================================================================",
    ]
    for scenario in scenarios:
        lines.append("")
        lines.append(f"--- {scenario.title} ---")
        lines.append(f"Question : {scenario.question}")
        lines.append(f"[Unguarded LLM] : {scenario.unguarded_output}")
        rendered = scenario.evidor_answer.render_text().splitlines()
        lines.append(f"[evidor]        : {rendered[0]}")
        for extra in rendered[1:]:
            lines.append(f"                  {extra}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(run_demo())
