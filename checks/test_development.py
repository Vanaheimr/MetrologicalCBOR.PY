"""Checkout-only checks for benchmark logic and executable documentation."""
from pathlib import Path
import re
import subprocess
import sys
import tracemalloc
import unittest

import metrological_cbor as api
from benchmarks.suite import Case, markdown, measure, summarize, workloads


ROOT = Path(__file__).resolve().parents[1]


class Benchmarks(unittest.TestCase):
    def test_statistics(self):
        samples = list(range(20, 0, -1))
        metrics = summarize(samples, 21)
        self.assertEqual(metrics["median_ms"], 10.5)
        self.assertEqual(metrics["p95_ms"], 19)
        self.assertEqual(metrics["readings_per_second"], 2000)
        self.assertEqual(summarize([3, 5, 1], 1)["median_ms"], 3)
        for invalid in ([], [0], [-1], [float("inf")], [float("nan")]):
            self.assertRaises(ValueError, summarize, invalid, 1)
        self.assertRaises(ValueError, summarize, [1], 0)

    def test_timing_and_allocations_do_not_overlap(self):
        tracing = []

        def operation():
            tracing.append(tracemalloc.is_tracing())
            return bytes(1024)

        result = measure(Case("fixture", 1, 1024, 2, operation, bytes(1024)), quick=True)
        self.assertEqual(tracing, [False] * 7 + [True])
        self.assertEqual(len(result["samples_ms"]), 3)
        self.assertGreaterEqual(result["peak_bytes"], result["live_bytes"])
        self.assertGreaterEqual(result["live_bytes"], 1024)
        self.assertFalse(tracemalloc.is_tracing())
        report = markdown(dict(mode="quick", python="test", platform="test", timestamp="test", rows=[result]))
        self.assertIn("| fixture |", report)
        self.assertRaises(ValueError, measure, Case("wrong", 1, 1, 1, lambda: 1, 2), quick=True)

    def test_fixtures(self):
        cases = list(workloads((1000,)))
        self.assertEqual(len({case.name for case in cases}), 20)
        for case in cases:
            with self.subTest(case=case.name):
                self.assertEqual(case.operation(), case.expected)
                self.assertGreater(case.wire_bytes, 0)


class Documentation(unittest.TestCase):
    def test_public_names_and_errors(self):
        reference = (ROOT / "docs/api.md").read_text(encoding="utf-8")
        for name in [*api.__all__, *api.ErrorCode.__members__]:
            self.assertRegex(reference, rf"\b{re.escape(name)}\b")

    def test_examples_are_independent(self):
        for source in ("README.md", "docs/api.md"):
            text = (ROOT / source).read_text(encoding="utf-8")
            blocks = re.findall(r"^```python\n(.*?)^```", text, re.M | re.S)
            self.assertTrue(blocks, source)
            for i, block in enumerate(blocks, 1):
                with self.subTest(file=source, example=i):
                    subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", block],
                                   cwd=ROOT, check=True, timeout=30)
