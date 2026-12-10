# Contributing to evidor

Contributions that improve span verification accuracy, document format support, and agent integration ergonomics are welcome.

## Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Quality Checks

Before opening a pull request, run the offline test suite and linter locally:

```bash
ruff check .
ruff format --check .
pytest -v
```

## Design Rules

1. **Abstain over guess**: Never silently fall back to unverified text when span bounds, manifest membership, or grounding checks fail.
2. **Offline CI**: Every default test path must execute deterministically on CPU without external API keys or network calls.
3. **Minimal dependencies**: Keep the core library restricted to Python 3.11+ stdlib and Pydantic v2; place optional model integrations behind protocols or optional extras.
4. **ASCII documentation**: Keep Markdown documentation clean ASCII (`-`, `--`, `->`) with no em dashes or en dashes.

## Pull Request Workflow

1. Reference the relevant backlog item from [ROADMAP.md](ROADMAP.md) or GitHub Issues.
2. Add unit tests covering both passing grounded claims and failing/abstain edge cases.
3. Keep commits focused on a single logical change with clear commit messages.
