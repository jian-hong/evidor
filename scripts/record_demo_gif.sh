#!/usr/bin/env bash
# Re-record hero demo.cast + demo.gif from real CLI output (asciinema + agg).
# Prerequisites: project venv with evidor installed; asciinema in dev extras.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
source .venv/bin/activate

RECORD="$ROOT/assets/record_demo.sh"
cat >"$RECORD" <<EOF
#!/usr/bin/env bash
set -euo pipefail
cd "$ROOT"
source .venv/bin/activate
evidor answer --docs docs/ --question "What is the Enterprise monthly uptime SLA and refund cap?"
echo
evidor answer --docs docs/ --question "Does Kestrel Cloud hold FedRAMP High authorization?"
EOF
chmod +x "$RECORD"

ASCIINEMA_SETTINGS='{ "idle_time_limit": 1 }' \
  asciinema rec --overwrite -c "$RECORD" "$ROOT/assets/demo.cast"

AGG="${AGG:-agg}"
if ! command -v "$AGG" >/dev/null 2>&1; then
  echo "agg not found; install from https://github.com/asciinema/agg/releases" >&2
  echo "Recorded cast: $ROOT/assets/demo.cast" >&2
  exit 1
fi
"$AGG" "$ROOT/assets/demo.cast" "$ROOT/assets/demo.gif"
echo "Wrote $ROOT/assets/demo.gif"