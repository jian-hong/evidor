"""Enable `python -m evidor` CLI execution."""

from __future__ import annotations

from evidor.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
