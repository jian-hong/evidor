## Summary

What changed and why?

## Testing

- [ ] `ruff check . && ruff format --check .`
- [ ] `mypy src/evidor`
- [ ] `pytest --cov=evidor --cov-fail-under=80`
- [ ] `bash scripts/smoke_readme_quickstart.sh`

## Benchmarks

If behavior affecting attribution or verification changed, run:

```bash
python scripts/refresh_benchmark_results.py
python benchmarks/render_charts.py
python benchmarks/run_offline_eval.py --check
```

Commit updated files under `benchmarks/results/` and `assets/charts/` when numbers in the README shift.

## Linked issues

Closes #