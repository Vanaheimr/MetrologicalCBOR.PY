from decimal import Decimal
import unittest

from metrological_cbor import (
    DecodeLimits, Document, ErrorCode, Measurement, Prefix, Rejected, STANDARD_REGISTRY,
    Tag, Unit, UnitFactor, UnitRegistry, decode, encode, from_json, parse, render, to_json,
)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.units = STANDARD_REGISTRY.register(32768, "pulse", aliases=("pulses",))

    def test_isolation_and_aliases(self):
        derived = self.units.register(65535, "cycle")
        self.assertEqual(len(STANDARD_REGISTRY), 50)
        self.assertEqual(len(list(derived)), 52)
        self.assertEqual(derived.by_id(65535).symbol, "cycle")
        self.assertEqual(derived.by_symbol("Ohm"), Unit.Ohm)
        self.assertEqual(derived.by_symbol("pulses"), self.units.by_id(32768))
        self.assertRaises(Rejected, self.units.by_symbol, "cycle")
        self.assertRaises(Rejected, STANDARD_REGISTRY.by_id, 32768)
        self.assertRaises(Rejected, Measurement.parse, "1 pulse")

    def test_collisions_and_invalid_ids(self):
        for identifier in (0, 40, 32767, 65536, 32768, True, 35000.0):
            self.assertRaises(Rejected, self.units.register, identifier, "sample")
        for symbol in ("", "Wh", "Ohm", "pulse", "pulses", "two words", "a,b", "m^2", "x·y", "x²"):
            self.assertRaises(Rejected, self.units.register, 40000, symbol)
        for aliases in (("x", "x"), ("sample",), ("new", "A"), ("pulses",), "bad"):
            self.assertRaises(Rejected, self.units.register, 40000, "sample", aliases=aliases)
        self.assertRaises(Rejected, self.units.by_symbol, "new")

    def test_measurement_paths(self):
        u = self.units
        tag = Tag(44252, [5, "pulses"])
        m = Measurement.from_tag(tag, registry=u)
        self.assertEqual(m.to_tag(), Tag(44252, [5, 32768]))
        self.assertEqual(Measurement.from_json('"5 pulses"', registry=u), m)
        self.assertEqual(Measurement.from_cbor(m.to_cbor(), registry=u), m)
        self.assertRaises(Rejected, Measurement.from_cbor, m.to_cbor())
        self.assertEqual(str(m), "5 pulse")
        self.assertEqual(parse("5 pulses", registry=u), m.to_tag())
        self.assertEqual(render(tag, registry=u), "5 pulse")
        rate = Measurement.parse("1.20 kpulse·s^-1", registry=u)
        self.assertEqual(rate.unit, (UnitFactor(u.by_id(32768)), UnitFactor(Unit.Second, -1)))
        self.assertEqual(Measurement.from_cbor(rate.to_cbor(), registry=u), rate)
        self.assertEqual(str(rate), "1.20 kpulse·s^-1")
        other = UnitRegistry().register(32768, "tick")
        self.assertNotEqual(Measurement.from_cbor(m.to_cbor(), registry=other), m)
        self.assertRaises(Rejected, Document(m, registry=other).to_cbor)
        self.assertRaises(Rejected, Measurement, 5, m.unit)

    def test_prefix_shadowing_uses_explicit_scale(self):
        u = self.units.register(41000, "kpulse")
        folded = Measurement(3, u.by_symbol("pulse"), Prefix.Kilo, registry=u)
        self.assertEqual(str(folded), "3×10^3 pulse")
        self.assertEqual(Measurement.parse(str(folded), registry=u), folded)
        self.assertEqual(Measurement.parse("3 kpulse", registry=u).unit.value, 41000)

    def test_exact_rescaling(self):
        source = Measurement.parse("(1.230 ±0.010) kpulse, k=2", registry=self.units)
        base = source.to_prefix(Prefix.None_)
        self.assertEqual(base.to_text(), "(1230 ±10) pulse, k=2")
        self.assertEqual(base.to_prefix(Prefix.Kilo), source)
        self.assertIs(source.to_prefix(Prefix.Kilo), source)
        self.assertRaises(Rejected, source.to_prefix, 3)
        self.assertRaises(Rejected, Measurement.parse("20 °C").to_prefix, Prefix.Milli)
        self.assertRaises(Rejected, Measurement(10**999, Unit.Volt).to_prefix, Prefix.Milli)


class Documents(unittest.TestCase):
    def test_nested_data_and_exact_json(self):
        registry = UnitRegistry().register(40000, "pulse")
        text = '{"a":["1.20 kpulse",0.30],"b":{"5 A":"3 V"}}'
        doc = Document.from_json(text, registry=registry)
        self.assertIsInstance(doc.data["a"][0], Measurement)
        self.assertIsInstance(doc.data["a"][1], Decimal)
        self.assertEqual(doc.data["a"][1].as_tuple(), Decimal("0.30").as_tuple())
        self.assertEqual(doc.data["b"]["5 A"].unit, Unit.Volt)
        self.assertEqual(from_json(text, registry=registry), doc.to_cbor())
        self.assertEqual(to_json(decode(doc.to_cbor()), registry=registry), text)
        self.assertEqual(Document.from_cbor(doc.to_cbor(), registry=registry).to_json(), text)
        self.assertRaises(Rejected, Document.from_cbor, doc.to_cbor())
        self.assertEqual(doc.to_json(), text)

    def test_selective_and_manual_construction(self):
        doc = Document.from_json('{"label":"5 A","voltage":"230.00 V"}', auto=False)
        doc.data["voltage"] = Measurement.parse(doc.data["voltage"])
        result = Document.from_cbor(doc.to_cbor())
        self.assertEqual(result.data, {"label": "5 A", "voltage": Measurement.parse("230.00 V")})
        self.assertEqual(Document(Measurement.parse("2 V")).to_json(), '"2 V"')
        self.assertEqual(Document.from_cbor(encode(Tag(1, 0))).to_json(), '"1970-01-01T00:00:00.000Z"')
        self.assertEqual(Document.from_cbor(encode(Tag(4, [-10001, 1]))).data, Tag(4, [-10001, 1]))

    def test_limits_and_invalid_inputs(self):
        with self.assertRaises(Rejected) as caught:
            Document.from_json('["1 V"]', limits=DecodeLimits(max_depth=0))
        self.assertEqual(caught.exception.code, ErrorCode.DEPTH)
        self.assertRaises(Rejected, Document.from_cbor, encode([1]), limits=DecodeLimits(max_items=1))
        self.assertRaises(Rejected, Document.from_cbor, encode(Tag(44252, [1, 0])))
        raw = bytes.fromhex("A202000100")
        self.assertRaises(Rejected, Document.from_cbor, raw)
        self.assertEqual(Document.from_cbor(raw, deterministic=False).data, {1: 0, 2: 0})
        cyclic = []
        cyclic.append(cyclic)
        self.assertRaises(Rejected, Document(cyclic).to_json)
        self.assertRaises(Rejected, Document(cyclic).to_cbor)
