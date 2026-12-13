"""Regression coverage for the CLI shipped in the wheel."""
import json
import platform
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from metrological_cbor._version import __version__
from metrological_cbor.runner import main, record


class RunnerTests(unittest.TestCase):
    def test_recordings(self):
        value = "D9ACDC820504"
        suites = {
            "values": {"hex": value, "text": "5 A", "parseTexts": [{"text": "+5 A"}]},
            "values-invalid": {"text": "5A"},
            "parse-texts": {"text": "5 A"},
            "default-encoding": {"text": "5 A"},
            "cbor-robustness": {"hex": "01"},
            "default-readings": {"json": '"5 A"'},
            "json-to-cbor": {"json": '"5 A"'},
            "documents": {"cborHex": value},
            "json-tags": {"cborHex": "FF"},
            "unknown": {},
        }
        with tempfile.TemporaryDirectory() as directory:
            paths = []
            for suite, item in suites.items():
                path = Path(directory) / (suite + ".json")
                path.write_text(json.dumps({"suite": suite, "cases": [{"id": "test", **item}]}),
                                encoding="utf-8")
                paths.append(str(path))
            output = Path(directory) / "output.json"
            with patch.object(sys, "argv", ["mcbor-conformance", "--protocol", "1", str(output), *paths]):
                main()
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertRaises(ValueError, record, [Path(paths[0])] * 2)
        self.assertEqual(result["protocolVersion"], 1)
        self.assertEqual(result["version"], __version__)
        self.assertEqual(result["runtime"], platform.python_version())
        self.assertEqual(len(result["inputSha256"]), len(suites))
        checks = result["results"]
        self.assertEqual(checks["values:test"]["parse:0"]["hex"], value)
        self.assertEqual(checks["values-invalid:test"]["parse"]["status"], "rejected")
        self.assertEqual(checks["parse-texts:test"]["parse"]["hex"], value)
        self.assertEqual(checks["default-encoding:test"]["defaultEncoding"]["hex"], value)
        self.assertEqual(checks["cbor-robustness:test"]["decode"]["hex"], "01")
        self.assertEqual(checks["default-readings:test"]["defaultReadings"]["hex"], "63352041")
        self.assertEqual(checks["json-to-cbor:test"]["toCbor"]["hex"], value)
        self.assertEqual(checks["documents:test"]["roundtrip"]["hex"], value)
        self.assertEqual(checks["json-tags:test"]["toJson"]["status"], "rejected")
        self.assertEqual(checks["unknown:test"]["runner"]["status"], "error")
