"""Document-wide JSON output limits."""
import unittest

from metrological_cbor import Document, ErrorCode, Measurement, Rejected, Tag, to_json


class JsonOutputTests(unittest.TestCase):
    def test_exact_budget(self):
        for value in [None, b"ab", {"é": ["😀", "\n", True]}, Tag(4, [-6, 1]), "x" * 8192 + '"']:
            text = to_json(value)
            size = len(text.encode("utf-16-le")) // 2
            self.assertEqual(to_json(value, max_output_length=size), text)
            with self.assertRaises(Rejected) as caught:
                to_json(value, max_output_length=size - 1)
            self.assertEqual(caught.exception.code, ErrorCode.JSON_LIMIT)

    def test_model_and_document(self):
        for item in (Document.from_json("[1]"), Measurement.from_json('"1 A"')):
            with self.assertRaises(Rejected) as caught:
                item.to_json(max_output_length=0)
            self.assertEqual(caught.exception.code, ErrorCode.JSON_LIMIT)

    def test_invalid_budget(self):
        for bad in (-1, 0.1, True):
            with self.assertRaises(Rejected) as caught:
                to_json(None, max_output_length=bad)
            self.assertEqual(caught.exception.code, ErrorCode.CONFIG)
