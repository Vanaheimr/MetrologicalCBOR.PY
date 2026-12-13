"""Generated invariants. Install the test extra to run this suite."""
from decimal import Decimal
import unittest

from hypothesis import given, settings, strategies as st

from metrological_cbor import (
    DecodeLimits, Document, ErrorCode, Measurement, Prefix, Rejected, Unit, UnitRegistry,
    Uncertainty, decode, encode,
)


@st.composite
def decimal_values(draw):
    coefficient = draw(st.integers(-(10**60), 10**60))
    places = draw(st.integers(0, 40))
    return Decimal(f"{coefficient}e-{places}")


readings = st.builds(Measurement, decimal_values(), st.sampled_from(list(Unit)),
                     st.sampled_from(list(Prefix)),
                     st.one_of(st.none(), st.builds(Uncertainty, decimal_values().map(Decimal.copy_abs))))


class Properties(unittest.TestCase):
    @settings(max_examples=300, deadline=None)
    @given(readings)
    def test_text_binary_and_json(self, m):
        self.assertEqual(Measurement.parse(str(m)), m)
        self.assertEqual(Measurement.from_json(m.to_json()), m)
        self.assertEqual(Measurement.from_cbor(m.to_cbor()), m)
        self.assertEqual(encode(decode(m.to_cbor(), deterministic=True)), m.to_cbor())

    @given(st.lists(readings, max_size=6), decimal_values())
    def test_documents(self, items, value):
        doc = Document({"readings": items, "price": value})
        # CBOR sorts keys. Compare deterministic bytes to retain decimal scale
        # without requiring JSON writers to preserve insertion order.
        binary = doc.to_cbor()
        received = Document.from_cbor(binary)
        self.assertEqual(received.data["readings"], items)
        self.assertEqual(Document.from_json(received.to_json()).to_cbor(), binary)
        self.assertEqual(Document.from_json(doc.to_json()).to_cbor(), binary)

    @given(st.integers(32768, 65535), decimal_values(), st.sampled_from(list(Prefix)))
    def test_private_units_stay_local(self, identifier, value, prefix):
        registry = UnitRegistry().register(identifier, "pulse")
        m = Measurement(value, registry.by_id(identifier), prefix, registry=registry)
        self.assertEqual(Measurement.parse(str(m), registry=registry), m)
        self.assertRaises(Rejected, Measurement.from_cbor, m.to_cbor())

    @given(st.binary(min_size=1, max_size=256))
    def test_string_budget(self, raw):
        binary = encode(raw)
        self.assertEqual(decode(binary, limits=DecodeLimits(max_string_bytes=len(raw))), raw)
        with self.assertRaises(Rejected) as caught:
            decode(binary, limits=DecodeLimits(max_string_bytes=len(raw) - 1))
        self.assertEqual(caught.exception.code, ErrorCode.STRING)
