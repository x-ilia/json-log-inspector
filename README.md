# json-log-inspector

Summarize JSON Lines application logs with level counts, latency percentiles and top errors.

A small, dependency-free Python project designed to be useful on its own and easy
for coding agents to understand. Runs locally; no API keys or services required.

## Quick start

Requires Python 3.11 or newer. From the repository root:

```sh
python -m log_inspector examples/app.jsonl
python -m unittest discover -s tests -v
```

Optional installation in a virtual environment:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
json-log-inspector --help
```

## Behavior and limits

Each nonblank line must be a JSON object. `level` is a string (default UNKNOWN);
`message` groups ERROR/CRITICAL events. Optional `duration_ms` must be a finite,
nonnegative number; booleans are rejected. Percentiles use nearest rank, without
interpolation. Invalid records are reported by line number and skipped; invalid
durations do not discard otherwise valid records. Latencies are kept in memory
for exact percentiles. Top errors sort by count, then message, limited to five.

### Inspect an incident window

Use either bound or both. This example includes the last two events in the sample.

```sh
python -m log_inspector examples/app.jsonl --since 2026-01-01T10:01:00Z --until 2026-01-01T11:02:00+01:00
```

Both bounds are inclusive. Each bound and each record's `timestamp` must be an
ISO 8601 string with a UTC offset or `Z`. The inspector compares instants in UTC
before counting levels, durations or errors. Missing or invalid timestamps on
otherwise valid records exclude those records and add their original one-based
line numbers to `invalid_timestamp_lines`. Without either option the inspector
ignores timestamps and omits this field.

Exit codes are 0 for clean input, 1 for malformed records, invalid durations or
invalid record timestamps, and 2 for invalid bounds, I/O or encoding errors.

## Layout

- `log_inspector/core.py`: public functions and command-line interface.
- `tests/`: unit and command-line regression tests.
- `examples/`: small, synthetic inputs safe to share publicly.
- `AGENTS.md`: orientation and working conventions for coding agents.
- `docs/architecture.md`: data flow and extension points.

## Possible next steps

- Add per-service summaries.
- Add bounded-memory approximate percentiles.

These are suggestions for future work, not implemented features.

## Development

Tests use the Python standard library. The CI workflow runs them on Python 3.11
and 3.12. Keep changes focused and add regression tests for behavior changes.
The project is intentionally small; it does not claim production readiness.

## License

MIT. See [LICENSE](LICENSE).
