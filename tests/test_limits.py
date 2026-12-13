from dataclasses import fields
import unittest

from metrological_cbor import (
    DecodeLimits, ErrorCode, Measurement, Rejected, Tag, decode, encode, from_json, parse,
)


class LimitsTests(unittest.TestCase):
    def test_inclusive_boundaries(self):
        for value, key, bound, code, offset in [
            ([[0]], "max_depth", 2, ErrorCode.DEPTH, 2),
            (Tag(1, [1, 2]), "max_items", 4, ErrorCode.ITEMS, 1),
            ("Ω", "max_string_bytes", 2, ErrorCode.STRING, 0),
            (b"ab", "max_string_bytes", 2, ErrorCode.STRING, 0),
            ([1, 2], "max_array_items", 2, ErrorCode.ARRAY, 0),
            ({1: 2}, "max_map_pairs", 1, ErrorCode.MAP, 0),
            (2**64, "max_bignum_bytes", 9, ErrorCode.BIGNUM, 1),
            (1234, "max_input_bytes", 3, ErrorCode.INPUT, 0),
        ]:
            with self.subTest(key=key):
                raw = encode(value)
                self.assertEqual(decode(raw, limits=DecodeLimits(**{key: bound})), value)
                with self.assertRaises(Rejected) as caught:
                    decode(raw, limits=DecodeLimits(**{key: bound - 1}))
                self.assertEqual((caught.exception.code, caught.exception.offset), (code, offset))
                self.assertEqual(decode(raw), value)

    def test_limit_configuration(self):
        for field in fields(DecodeLimits):
            for invalid in (-1, True, 1.5, "1"):
                with self.assertRaises(Rejected) as caught:
                    DecodeLimits(**{field.name: invalid})
                self.assertEqual(caught.exception.code, ErrorCode.CONFIG)
        self.assertEqual(decode(b"\x80", limits=DecodeLimits(max_depth=0, max_array_items=0)), [])

    def test_limits_before_payload_and_nested_measurement(self):
        with self.assertRaises(Rejected) as caught:
            decode(bytes.fromhex("c25a01000000"))
        self.assertEqual(caught.exception.code, ErrorCode.BIGNUM)
        raw = Measurement.parse("5 A").to_cbor()
        with self.assertRaises(Rejected) as caught:
            Measurement.from_cbor(raw, limits=DecodeLimits(max_depth=1))
        self.assertEqual(caught.exception.code, ErrorCode.DEPTH)
        self.assertEqual(Measurement.from_cbor(raw, limits=DecodeLimits(max_depth=2)).value, 5)

    def test_json_limits_and_keys(self):
        for text, key, bound, code in [
            ('"Ω"', "max_input_bytes", 4, ErrorCode.INPUT),
            ('"Ω"', "max_string_bytes", 2, ErrorCode.STRING),
            ('[1]', "max_depth", 1, ErrorCode.DEPTH),
            ('[1]', "max_array_items", 1, ErrorCode.ARRAY),
            ('{"a":1}', "max_map_pairs", 1, ErrorCode.MAP),
            ('{"a":1}', "max_items", 3, ErrorCode.ITEMS),
        ]:
            with self.subTest(key=key):
                from_json(text, limits=DecodeLimits(**{key: bound}))
                with self.assertRaises(Rejected) as caught:
                    from_json(text, limits=DecodeLimits(**{key: bound - 1}))
                self.assertEqual(caught.exception.code, code)
        self.assertEqual(decode(from_json('{"5 A":"5 A"}')), {"5 A": parse("5 A")})
        with self.assertRaises(Rejected) as caught:
            Measurement.from_json('"5 A"', limits=DecodeLimits(max_input_bytes=4))
        self.assertEqual(caught.exception.code, ErrorCode.INPUT)

    def test_structured_errors(self):
        for raw, code, pos in [
            ("1817", ErrorCode.NON_DETERMINISTIC, 0), ("a202000100", ErrorCode.NON_DETERMINISTIC, 3),
            ("fa3fc00000", ErrorCode.NON_DETERMINISTIC, 0), ("f97e01", ErrorCode.NON_DETERMINISTIC, 0),
            ("81", ErrorCode.TRUNCATED, 1), ("0001", ErrorCode.TRAILING, 1),
            ("a201000101", ErrorCode.DUPLICATE_KEY, 3), ("82616161ff", ErrorCode.UTF8, 4),
        ]:
            with self.subTest(raw=raw):
                with self.assertRaises(Rejected) as caught:
                    decode(bytes.fromhex(raw), deterministic=True)
                self.assertEqual((caught.exception.code, caught.exception.offset), (code, pos))
        self.assertEqual(decode(bytes.fromhex("fa3fc00000")), 1.5)
        for func, arg, code in [(parse, "foo", ErrorCode.TEXT), (parse, "5 xyz", ErrorCode.UNIT),
                                (from_json, "{", ErrorCode.JSON), (from_json, '{"x":0,"x":1}', ErrorCode.DUPLICATE_KEY)]:
            with self.assertRaises(Rejected) as caught:
                func(arg)
            self.assertEqual(caught.exception.code, code)
