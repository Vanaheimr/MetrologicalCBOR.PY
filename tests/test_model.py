from decimal import Decimal, Inexact, localcontext
from fractions import Fraction
import unittest

from metrological_cbor import (
    Distribution, ErrorCode, Measurement, Prefix, Rejected, Tag, Uncertainty,
    Unit, UnitFactor, decode, encode, parse, to_json,
)


class ModelTests(unittest.TestCase):
    def test_energy_and_resolution(self):
        energy = Measurement(Decimal("1.10"), Unit.WattHour, Prefix.Kilo)
        self.assertEqual(energy.to_cbor().hex(), "d9acdc83c48221186e0203")
        self.assertEqual(energy.to_json(), '"1.10 kWh"')
        self.assertEqual(Measurement.from_json(energy.to_json()), energy)
        self.assertEqual(Measurement.from_cbor(energy.to_cbor()), energy)
        self.assertEqual(Measurement.from_tag(parse("1.10 kWh")), energy)
        self.assertNotEqual(Measurement.parse("1.1 kWh"), energy)
        self.assertIsInstance(Measurement(5, Unit.Ampere).value, Decimal)
        self.assertEqual(str(Measurement.parse("1e2 V")), "100 V")

    def test_context_independent_decimal(self):
        with localcontext() as context:
            context.prec = 2
            context.traps[Inexact] = True
            # Pure Python decimal parses a long fixed-point input through int().
            # Keep the coefficient small and check the full fixed-point output.
            for literal, text in (
                ("-123456789012345678901234.56700", "-123456789012345678901234.56700"),
                ("0.000", "0.000"),
                ("9" * 1000, "9" * 1000),
                ("1E-10000", "0." + "0" * 9999 + "1"),
            ):
                m = Measurement(Decimal(literal), Unit.Volt)
                self.assertEqual(str(Measurement.from_cbor(m.to_cbor())), text + " V")
                self.assertEqual(to_json(decode(encode(m.value))), text)
            self.assertEqual(encode(Decimal("1E+3")), encode(1000))
            self.assertEqual(to_json(Decimal("1.200")), "1.200")
            self.assertEqual(str(Measurement(Decimal("-0.00"), Unit.Volt)), "0.00 V")

    def test_reject_inexact_and_excessive(self):
        for value, code in [(True, ErrorCode.NUMBER), (0.1, ErrorCode.NUMBER),
                            (Decimal("NaN"), ErrorCode.NUMBER), (Decimal("-Infinity"), ErrorCode.NUMBER),
                            (10**1000, ErrorCode.MANTISSA), (Decimal("1E+1000"), ErrorCode.MANTISSA),
                            (Decimal("1E-10001"), ErrorCode.EXPONENT)]:
            with self.subTest(value=value), self.assertRaises(Rejected) as caught:
                Measurement(value, Unit.Volt)
            self.assertEqual(caught.exception.code, code)

    def test_explicit_unity_is_only_implicit_in_text(self):
        for factor, suffix in (("1", "01"), ("1.0", "C482200A"), ("1.00", "C482211864")):
            with self.subTest(factor=factor):
                raw = bytes.fromhex("D9ACDC84050500A2010102" + suffix)
                value = Measurement.from_cbor(raw)
                self.assertEqual(value.to_cbor(), raw)
                self.assertEqual(str(value), "(5 ±1) V")
                parsed = Measurement.parse("(5 ±1) V, k=" + factor)
                self.assertEqual(parsed.to_cbor(), bytes.fromhex("D9ACDC8405050001"))

    def test_uncertainty(self):
        uncertainty = Uncertainty(Decimal("0.12"), 2, Decimal("0.95"), Distribution.Normal, 45)
        m = Measurement(Decimal("230.00"), Unit.Volt, uncertainty=uncertainty)
        text = "(230.00 ±0.12) V, k=2, p=0.95, dist=normal, ν=45"
        self.assertEqual(str(m), text)
        self.assertEqual(Measurement.parse(text), m)
        self.assertEqual(Measurement.from_cbor(m.to_cbor()), m)
        self.assertEqual(Measurement(1, Unit.Ohm, uncertainty=Uncertainty(0)).to_tag(),
                         Tag(44252, [1, 14, 0, 0]))
        self.assertNotEqual(Uncertainty(Decimal("0.10")), Uncertainty(Decimal("0.1")))
        for params in ({"magnitude": -1}, {"magnitude": 0, "coverage_factor": 0},
                       {"magnitude": 1, "coverage_probability": Decimal("1.01")},
                       {"magnitude": 1, "degrees_of_freedom": -2}, {"magnitude": 1, "distribution": 1}):
            with self.assertRaises(Rejected) as error:
                Uncertainty(**params)
            self.assertEqual(error.exception.code, ErrorCode.UNCERTAINTY)

    def test_registry_and_products(self):
        self.assertEqual((len(Unit), len(Prefix)), (50, 25))
        for unit in Unit:
            self.assertEqual(Measurement.parse("5 " + unit.symbol), Measurement(5, unit))
        for prefix in Prefix:
            m = Measurement(5, Unit.Ampere, prefix)
            self.assertEqual(Measurement.parse(str(m)), m)
        m = Measurement(Decimal("12.30"), (UnitFactor(Unit.Pascal), UnitFactor(Unit.Meter, Fraction(1, 2))))
        self.assertEqual(str(m), "12.30 Pa·m^1/2")
        self.assertEqual(Measurement.from_cbor(m.to_cbor()), m)
        self.assertEqual(Measurement.parse("9.81 m·s⁻²").unit,
                         (UnitFactor(Unit.Meter), UnitFactor(Unit.Second, -2)))
        self.assertRaises(Rejected, Measurement, 1, (UnitFactor(Unit.Volt),))
        self.assertRaises(Rejected, Measurement, 1, 4)
        self.assertRaises(Rejected, Measurement, 1, Unit.Volt, 3)
        self.assertRaises(Rejected, UnitFactor, Unit.Meter, 0)

    def test_explicit_default_factor_is_preserved_in_cbor_only(self):
        m = Measurement(5, Unit.Volt, uncertainty=Uncertainty(1, Decimal("1.00")))
        self.assertEqual(Measurement.from_cbor(m.to_cbor()), m)
        self.assertEqual(str(m), "(5 ±1) V")
        self.assertEqual(Measurement.parse("(5 ±1) V, k=1.00").uncertainty, Uncertainty(1))
