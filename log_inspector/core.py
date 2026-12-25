"""Inspect local JSONL logs without sending data to an external service."""
import argparse
from collections import Counter
from datetime import UTC, datetime
import json
import math
from pathlib import Path
from typing import Iterable

def percentile(values: list[float], percent: float) -> float | None:
    if not 0 < percent <= 100:
        raise ValueError("percent must be in (0, 100]")
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(len(ordered) * percent / 100) - 1]

def _instant(value: object, field: str) -> datetime:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is not None:
                return parsed.astimezone(UTC)
        except (ValueError, OverflowError):
            pass
    raise ValueError(f"{field} must be an ISO 8601 timestamp with a UTC offset or Z")

def summarize(lines: Iterable[str], *, since: str | None = None, until: str | None = None) -> dict:
    start = _instant(since, "--since") if since is not None else None
    end = _instant(until, "--until") if until is not None else None
    if start is not None and end is not None and start > end:
        raise ValueError("--since must not be later than --until")
    filtering = start is not None or end is not None
    invalid_timestamps = []
    levels = Counter()
    errors = Counter()
    durations = []
    malformed = []
    invalid_durations = 0
    records = 0
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError("record must be an object")
            level = item.get("level", "UNKNOWN")
            if not isinstance(level, str):
                raise ValueError("level must be a string")
        except (ValueError, TypeError):
            malformed.append(number)
            continue
        if filtering:
            try:
                instant = _instant(item.get("timestamp"), "timestamp")
            except ValueError:
                invalid_timestamps.append(number)
                continue
            if (start is not None and instant < start) or (end is not None and instant > end):
                continue
        records += 1
        level = level.upper()
        levels[level] += 1
        if level in {"ERROR", "CRITICAL"}:
            message = item.get("message", "(no message)")
            errors[message if isinstance(message, str) else "(non-string message)"] += 1
        if "duration_ms" in item:
            value = item["duration_ms"]
            try:
                valid = type(value) in (int, float) and value >= 0 and math.isfinite(value)
            except OverflowError:
                valid = False
            if valid:
                durations.append(value)
            else:
                invalid_durations += 1
    report = {"records": records, "levels": dict(sorted(levels.items())),
            "malformed_lines": malformed, "invalid_durations": invalid_durations,
            "latency_ms": {"count": len(durations), "p50": percentile(durations, 50),
                           "p95": percentile(durations, 95)},
            "top_errors": [{"message": message, "count": count} for message, count in
                           sorted(errors.items(), key=lambda pair: (-pair[1], pair[0]))[:5]]}
    if filtering:
        report["invalid_timestamp_lines"] = invalid_timestamps
    return report

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--since", help="include records at or after this ISO timestamp with offset or Z")
    parser.add_argument("--until", help="include records at or before this ISO timestamp with offset or Z")
    args = parser.parse_args(argv)
    try:
        with args.path.open(encoding="utf-8") as stream:
            report = summarize(stream, since=args.since, until=args.until)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return int(bool(report["malformed_lines"] or report["invalid_durations"]
                    or report.get("invalid_timestamp_lines")))
