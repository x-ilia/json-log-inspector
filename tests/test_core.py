import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from log_inspector.core import percentile, summarize

class LogTests(unittest.TestCase):
    def test_nearest_rank(self):
        self.assertEqual(percentile(list(range(1, 101)), 95), 95)
        self.assertEqual(percentile([1, 2], 50), 1)
        self.assertIsNone(percentile([], 95))
        with self.assertRaises(ValueError):
            percentile([1], 0)

    def test_bad_records_and_blank_lines(self):
        report = summarize(["\n", "bad", "[]", '{"level":1}', '{}'])
        self.assertEqual(report["malformed_lines"], [2, 3, 4])
        self.assertEqual(report["records"], 1)

    def test_latency_validation(self):
        values = [True, -1, "12", None, float("nan"), float("inf"), 10**400, 0, 20]
        report = summarize(json.dumps({"duration_ms": value}) for value in values)
        self.assertEqual(report["invalid_durations"], 7)
        self.assertEqual(report["latency_ms"], {"count": 2, "p50": 0, "p95": 20})

    def test_errors_and_levels(self):
        report = summarize([json.dumps({"level": "error", "message": "timeout"})] * 2)
        self.assertEqual(report["levels"], {"ERROR": 2})
        self.assertEqual(report["top_errors"], [{"message": "timeout", "count": 2}])

    def test_empty(self):
        self.assertEqual(summarize([])["records"], 0)

    def test_inclusive_window_compares_instants_before_aggregation(self):
        lines = [
            '{"timestamp":"2026-01-01T00:00:00.999999Z","level":"error","duration_ms":-1}',
            '{"timestamp":"2025-12-31T19:00:01-05:00","level":"info","duration_ms":12}',
            '{"timestamp":"2026-01-01T05:30:01+05:30","level":"error","message":"slow"}',
            '{"timestamp":"2026-01-01T00:00:01.000001Z","duration_ms":200}',
        ]
        report = summarize(lines, since="2026-01-01T00:00:01Z", until="2026-01-01T01:00:01+01:00")
        self.assertEqual(report["records"], 2)
        self.assertEqual(report["levels"], {"ERROR": 1, "INFO": 1})
        self.assertEqual(report["top_errors"], [{"message": "slow", "count": 1}])
        self.assertEqual(report["invalid_durations"], 0)
        self.assertEqual(report["latency_ms"], {"count": 1, "p50": 12, "p95": 12})
        self.assertEqual(report["invalid_timestamp_lines"], [])
        self.assertEqual(summarize(lines, until="2025-12-31T23:59:59Z")["records"], 0)

    def test_timestamp_diagnostics_are_opt_in(self):
        lines = ["", "bad", "{}", '{"timestamp":42}', '{"timestamp":"invalid"}',
                 '{"timestamp":"2026-01-01T12:00:00"}', '{"level":[]}', '{"timestamp":null}']
        unfiltered = summarize(lines)
        self.assertNotIn("invalid_timestamp_lines", unfiltered)
        self.assertEqual(unfiltered["records"], 5)
        report = summarize(lines, since="2026-01-01T00:00:00Z")
        self.assertEqual(report["records"], 0)
        self.assertEqual(report["malformed_lines"], [2, 7])
        self.assertEqual(report["invalid_timestamp_lines"], [3, 4, 5, 6, 8])

    def test_cli_time_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            path.write_text('{"timestamp":"2026-01-01T00:00:00Z"}\n{}\n', encoding="utf-8")
            cmd = [sys.executable, "-m", "log_inspector", path]
            result = subprocess.run(cmd + ["--until", "2026-01-01T00:00:00Z"],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(json.loads(result.stdout)["invalid_timestamp_lines"], [2])
            for args in [["--since", "2026-01-01T00:00:00"], ["--until", "bad"],
                         ["--since", "2026-01-01T00:00:00Z", "--until", "2026-01-01T01:00:00+02:00"]]:
                with self.subTest(args=args):
                    result = subprocess.run(cmd + args, text=True, capture_output=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(args[0], result.stderr)
                    self.assertNotIn("Traceback", result.stderr)

    def test_cli(self):
        result = subprocess.run([sys.executable, "-m", "log_inspector", "examples/app.jsonl"],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["records"], 3)
