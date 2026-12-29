"""Wire boundaries of the measurement profile, also run against its wheel."""

from decimal import Decimal
import unittest

from metrological_cbor import DecodeLimits, ErrorCode, Rejected, Tag, decode, encode


class MeasurementProfile(unittest.TestCase):
    def test_nested_exact_decimal(self):
        wire = bytes.fromhex("d9acdc82c482211901f404")
        expected = Tag(44252, [Decimal("5.00"), 4])
        self.assertEqual(encode(expected), wire)
        self.assertEqual(encode(decode(wire, deterministic=True)), wire)

    def test_profile_rejections_and_offsets(self):
        for value, code, pos in (
            ("819f00ff", ErrorCode.CBOR, 1),
            ("a1f501", ErrorCode.CBOR, 0),
            ("a201000101", ErrorCode.DUPLICATE_KEY, 3),
            ("81c24101", ErrorCode.NON_DETERMINISTIC, 2),
            ("81c249000000000000000001", ErrorCode.NON_DETERMINISTIC, 1),
            ("8101ff", ErrorCode.TRAILING, 2),
            ("816241ff", ErrorCode.UTF8, 3),
            ("811a0000", ErrorCode.TRUNCATED, 2),
            ("81f7", ErrorCode.CBOR, 1),
        ):
            with self.subTest(value=value), self.assertRaises(Rejected) as caught:
                decode(bytes.fromhex(value))
            self.assertEqual((caught.exception.code, caught.exception.offset), (code, pos))
        self.assertEqual(decode(bytes.fromhex("818100")), [[0]])
        self.assertEqual(decode(bytes.fromhex("81c249010000000000000000")), [2**64])

    def test_nested_map_budget(self):
        wire = bytes.fromhex("81a10102")
        self.assertEqual(decode(wire, limits=DecodeLimits(max_items=4)), [{1: 2}])
        with self.assertRaises(Rejected) as caught:
            decode(wire, limits=DecodeLimits(max_items=3))
        self.assertEqual((caught.exception.code, caught.exception.offset), (ErrorCode.ITEMS, 1))
