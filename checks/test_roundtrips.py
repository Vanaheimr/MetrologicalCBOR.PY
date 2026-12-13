"""Reproduce a nightly run by setting MCBOR_SEED to its GitHub run ID."""
import os
import random
import unittest

from metrological_cbor import Measurement, decode, encode, from_json, parse, render, to_json


class RoundTrips(unittest.TestCase):
    def test_generated_readings(self):
        seed = int(os.environ.get("MCBOR_SEED", "44252"))
        rng = random.Random(seed)
        for i in range(5000):
            bits = rng.choice((5, 8, 16, 32, 53, 63, 64, 128, 256, 1024, 3321))
            magnitude = rng.getrandbits(bits)
            scale = rng.randrange(32)
            digits = str(magnitude).zfill(scale + 1)
            if scale:
                digits = digits[:-scale] + "." + digits[-scale:]
            sign = "-" if magnitude and rng.randrange(2) else ""
            unit = rng.choice(("V", "mA", "kWh", "Ω", "°C", "Pa", "m·s^-2"))
            text = f"{sign}{digits} {unit}"
            with self.subTest(seed=seed, index=i, text=text):
                binary = encode(parse(text))
                reading = Measurement.from_cbor(binary)
                self.assertEqual(Measurement.from_json(reading.to_json()).to_cbor(), binary)
                self.assertEqual(render(decode(binary, deterministic=True)), text)
                document = encode({"reading": parse(text)})
                self.assertEqual(from_json(to_json(decode(document))), document)
