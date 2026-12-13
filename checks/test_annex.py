"""Exercise the protocol CLI against the four specification suites."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from metrological_cbor import Measurement, Rejected


class Annex(unittest.TestCase):
    def cases(self, suite):
        source = Path(os.environ["MCBOR_VECTORS"]) / (suite + ".json")
        raw = source.read_bytes()
        vectors = json.loads(raw)
        self.assertEqual(vectors["suite"], suite)
        self.assertTrue(vectors["cases"], suite)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "recording.json"
            subprocess.run([sys.executable, "-m", "metrological_cbor.runner",
                            "--protocol", "1", output, source], check=True)
            data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["protocolVersion"], 1)
        self.assertEqual(data["runner"], "python")
        self.assertEqual(data["inputSha256"], [hashlib.sha256(raw).hexdigest()])
        self.assertEqual(len(data["results"]), len(vectors["cases"]))
        for case in vectors["cases"]:
            key = suite + ":" + case["id"]
            checks = data["results"][key]
            for result in checks.values():
                self.assertIn(result["status"], ("ok", "rejected"), (key, result))
            yield case, checks

    def refused(self, check, phase):
        self.assertEqual(check["status"], "rejected", check)
        self.assertEqual(check["phase"], phase)

    def test_values(self):
        for case, checks in self.cases("values"):
            with self.subTest(case=case["id"]):
                expected = case.get("canonicalHex", case["hex"])
                reading = Measurement.from_cbor(bytes.fromhex(case["hex"]))
                self.assertEqual(reading.to_cbor(), bytes.fromhex(expected))
                self.assertEqual(checks["decode"]["status"], "ok")
                self.assertEqual(checks["reencode"]["hex"], expected)
                if "text" in case:
                    self.assertEqual(str(reading), case["text"])
                    self.assertEqual(Measurement.parse(case["text"]).to_cbor(), bytes.fromhex(expected))
                    self.assertEqual(checks["format"]["text"], case["text"])
                    self.assertEqual(checks["parse"]["hex"], expected)
                for i, entry in enumerate(case.get("parseTexts", [])):
                    parsed = checks[f"parse:{i}"]
                    if entry["expect"] == "reject":
                        self.refused(parsed, "parse")
                    elif entry["expect"] != "survey":
                        self.assertEqual(parsed["hex"], entry.get("hex", expected))

    def test_invalid_values(self):
        for case, checks in self.cases("values-invalid"):
            with self.subTest(case=case["id"]):
                phase = "decode" if "hex" in case else "parse"
                if case.get("expect") != "survey":
                    self.refused(checks[phase], phase)
                    with self.assertRaises(Rejected):
                        if phase == "decode":
                            Measurement.from_cbor(bytes.fromhex(case["hex"]))
                        else:
                            Measurement.parse(case["text"])

    def test_documents(self):
        for case, checks in self.cases("documents"):
            with self.subTest(case=case["id"]):
                if case.get("expectToJsonError"):
                    self.refused(checks["toJson"], "toJson")
                    continue
                if "json" in case:
                    self.assertEqual(checks["toJson"]["json"], case["json"])
                if "roundtripHex" in case or case.get("roundtrip") is True:
                    self.assertEqual(checks["roundtrip"]["hex"], case.get("roundtripHex", case["cborHex"]))

    def test_json_to_cbor(self):
        for case, checks in self.cases("json-to-cbor"):
            with self.subTest(case=case["id"]):
                self.assertEqual(checks["toCbor"]["hex"], case["cborHex"])
