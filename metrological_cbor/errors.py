"""Stable failure categories shared by the wire, text and model APIs."""
from enum import Enum


class ErrorCode(str, Enum):
    CBOR = "invalid_cbor"
    TRUNCATED = "truncated"
    TRAILING = "trailing_bytes"
    UTF8 = "invalid_utf8"
    DUPLICATE_KEY = "duplicate_key"
    NON_DETERMINISTIC = "non_deterministic"
    CONFIG = "invalid_limits"
    DEPTH = "depth_limit"
    ITEMS = "item_limit"
    STRING = "string_limit"
    ARRAY = "array_limit"
    MAP = "map_limit"
    BIGNUM = "bignum_limit"
    INPUT = "input_limit"
    NUMBER = "invalid_number"
    MANTISSA = "mantissa_limit"
    EXPONENT = "exponent_limit"
    READING = "invalid_reading"
    UNIT = "invalid_unit"
    PREFIX = "invalid_prefix"
    UNCERTAINTY = "invalid_uncertainty"
    TEXT = "invalid_text"
    JSON = "invalid_json"
    JSON_LIMIT = "json_output_limit"


class Rejected(ValueError):
    """A rejected input. CBOR offsets are zero-based byte positions."""

    def __init__(self, message: str, code: ErrorCode = ErrorCode.CBOR, *,
                 offset: int | None = None):
        super().__init__(message)
        self.code = code
        self.offset = offset


def require(condition, reason: str, code: ErrorCode) -> None:
    if not condition:
        raise Rejected(reason, code)
