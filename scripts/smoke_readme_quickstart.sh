#!/usr/bin/env bash
# Smoke test: run the README "60-second quickstart" commands exactly as documented.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
pip install -e ".[dev]" >/dev/null

evidor answer --docs docs/ --question "What is the Enterprise monthly uptime SLA and refund cap?" | tee /tmp/evidor_smoke_grounded.txt
grep -q "99.95%" /tmp/evidor_smoke_grounded.txt
grep -q "30%" /tmp/evidor_smoke_grounded.txt

evidor answer --docs docs/ --question "Does Kestrel Cloud hold FedRAMP High authorization?" | tee /tmp/evidor_smoke_abstain.txt
grep -q "ABSTAIN (no_evidence)" /tmp/evidor_smoke_abstain.txt

evidor answer --docs docs/ --question "How much do Starter plans cost?" --format json > /tmp/evidor_smoke_answer.json
python -c 'import json; d=json.load(open("/tmp/evidor_smoke_answer.json")); assert d["abstain"] is None; assert "$49" in d["claims"][0]["text"]'

evidor demo --docs docs/ | tee /tmp/evidor_smoke_demo.txt
grep -q "Side-by-Side Demo" /tmp/evidor_smoke_demo.txt

echo "README quickstart smoke test passed."