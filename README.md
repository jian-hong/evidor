# evidor

[![CI](https://github.com/jian-hong/evidor/actions/workflows/ci.yml/badge.svg)](https://github.com/jian-hong/evidor/actions/workflows/ci.yml)

Evidence-bound answering: every claim cites a source span, or the system abstains.

`evidor` is a lightweight Python 3.11+ library and CLI inspired by abstain-over-guess document management architectures. Instead of letting an LLM or retrieval pipeline emit free-form prose with unverifiable footnotes, `evidor` enforces a hard contract before any answer leaves the system:

1. Every factual claim must bind to a document registered in the active session `Manifest`.
2. Every citation must point to an exact half-open character span `[start, end)` inside that document.
3. The `Verifier` checks lexical grounding, numeric/unit anchors, negation polarity, and optional NLI entailment.
4. If any check fails -- or no supporting span exists -- `evidor` returns a structured `Abstain` with an explicit reason instead of guessing.

## Install

Requires Python 3.11 or newer.

```bash
git clone https://github.com/jian-hong/evidor.git
cd evidor
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

For local development (tests and linter):

```bash
pip install -e ".[dev]"
```

## Quickstart

### 1. CLI Answering (Offline, Zero API Keys)

The repository ships with a tiny fictional company corpus in `docs/` (Kestrel Cloud Systems: overview, security policy, and SLA).

Grounded question:

```bash
evidor answer --docs docs/ --question "What is the Enterprise monthly uptime SLA and refund cap?"
```

Output:

```text
1. Service credit refunds are capped at 30% of the monthly Enterprise invoice. [service_sla.md:163..238]
   quote: "Service credit refunds are capped at 30% of the monthly Enterprise invoice."
2. Enterprise plans carry a 99.95% monthly uptime SLA, whereas Starter plans do not include a financial uptime SLA. [service_sla.md:50..162]
   quote: "Enterprise plans carry a 99.95% monthly uptime SLA, whereas Starter plans do not include a financial uptime SLA."
```

Unanswerable question (abstains instead of fabricating):

```bash
evidor answer --docs docs/ --question "Does Kestrel Cloud hold FedRAMP High authorization?"
```

Output:

```text
ABSTAIN (no_evidence): Question references entity or value absent from session manifest: FedRAMP, High.
```

Emit structured JSON or fail CI pipelines on abstention with `--strict-exit` (exits `2`):

```bash
evidor answer --docs docs/ --question "How much do Starter plans cost?" --format json
evidor verify --docs docs/ --answer answer.json
```

### 2. Pre-Speech Library API for Agents

Agents call `evidor.guard()` or `evidor.guard_draft()` right before speaking to ensure no hallucinated number, flipped negation, or out-of-session source reaches the user:

```python
from evidor import Manifest, answer, guard_draft

manifest = Manifest.from_directory("docs/")

# 1. Deterministic offline evidence extraction
res = answer("What encryption protects customer data?", manifest)
print(res.render_text())
# 1. Customer data is encrypted at rest using AES-256 and encrypted in transit using TLS 1.3. [security_policy.md:145..233]

# 2. Gate an upstream agent/LLM draft before emitting to the user
safe_answer = guard_draft(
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
assert safe_answer.is_abstained
print(safe_answer.render_text())
# ABSTAIN (unsupported_claim): Claim 1 failed verification: Claim contains numeric/unit anchors absent from cited span: 99.99%.
```

### 3. Optional LLM and Pluggable NLI Hooks

- **Optional LLM mode**: Pass `--llm-model gpt-4o-mini` (with `EVIDOR_API_KEY` or `OPENAI_API_KEY` and optional `EVIDOR_BASE_URL`), or inject any `LLMClient` into `LLMEngine`. Draft quotes emitted by the model are mapped to exact character spans and verified before returning.
- **Optional NLI mode**: Pass an `EntailmentChecker` (or `CallableEntailmentChecker`) to `Verifier(entailment_checker=...)` to layer neural entailment scoring on top of lexical and anchor checks.

## Side-by-Side Demo

Run the built-in comparison showing how an unguarded LLM hallucinates versus how `evidor` cites exact spans or abstains:

```bash
evidor demo
```

Sample output:

```text
========================================================================
evidor Side-by-Side Demo: Hallucinated Output vs Evidence-Bound Answering
Session manifest (3 docs): company_overview.md, security_policy.md, service_sla.md
========================================================================

--- Scenario 1: Grounded Question (Exact Span Citations) ---
Question : What is the Enterprise monthly uptime SLA and refund cap?
[Unguarded LLM] : Enterprise customers get a 99.99% uptime SLA, up to 50% invoice credits, and a dedicated Slack channel.
[evidor]        : 1. Service credit refunds are capped at 30% of the monthly Enterprise invoice. [service_sla.md:163..238]
                     quote: "Service credit refunds are capped at 30% of the monthly Enterprise invoice."
                  2. Enterprise plans carry a 99.95% monthly uptime SLA, whereas Starter plans do not include a financial uptime SLA. [service_sla.md:50..162]
                     quote: "Enterprise plans carry a 99.95% monthly uptime SLA, whereas Starter plans do not include a financial uptime SLA."

--- Scenario 2: Unanswerable Question (Abstain Over Guess) ---
Question : Does Kestrel Cloud hold FedRAMP High authorization or offer a HIPAA BAA?
[Unguarded LLM] : Yes, Kestrel Cloud is FedRAMP High authorized in AWS GovCloud and signs HIPAA BAAs on all Enterprise contracts.
[evidor]        : ABSTAIN (no_evidence): Question references entity or value absent from session manifest: FedRAMP, High, HIPAA, BAA.

--- Scenario 3: Agent Pre-Speech Guard (Catches Numeric Distortion) ---
Question : Agent pre-speech check: draft claims '99.99% monthly uptime SLA' against service_sla.md
[Unguarded LLM] : Enterprise plans carry a 99.99% monthly uptime SLA. [service_sla.md]
[evidor]        : ABSTAIN (unsupported_claim): Claim 1 failed verification: Claim contains numeric/unit anchors absent from cited span: 99.99%.

--- Scenario 4: Agent Pre-Speech Guard (Refuses Outside-Manifest Source) ---
Question : Agent pre-speech check: draft cites 'internal_rumors.md' (not in manifest)
[Unguarded LLM] : Kestrel Cloud plans to launch an APAC region in Q4. [internal_rumors.md]
[evidor]        : ABSTAIN (outside_manifest): Draft claim 1 cited 'internal_rumors.md', which is outside the session manifest.
```

## Abstain Reasons

| `AbstainReason` | Meaning |
| --- | --- |
| `no_evidence` | No span in the session manifest has sufficient coverage for the question, or a queried entity is absent. |
| `outside_manifest` | A claim cited a `source_id` that is not registered in the active session `Manifest`. |
| `invalid_span` | Character offsets `[start, end)` are out of bounds, blank, ambiguous, or do not match `quote`. |
| `unsupported_claim` | Cited span fails lexical token coverage, numeric/unit anchor parity, negation polarity, or NLI entailment. |
| `malformed_output` | Upstream agent or LLM emitted invalid JSON or omitted required citation fields. |

## Testing and Linting

All unit and integration tests run offline with zero API keys:

```bash
pytest -v
ruff check .
ruff format --check .
```

## Roadmap and Contributing

- Upcoming milestones are tracked in [ROADMAP.md](ROADMAP.md) and GitHub Issues.
- Contribution guidelines and development workflow are documented in [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
