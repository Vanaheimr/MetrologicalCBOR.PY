"""Small, bounded CBOR subset for the mCBOR and JSON profiles (stdlib only)."""
from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Any

from . import _cbor_core as core
from .errors import ErrorCode, Rejected, require


@dataclass(frozen=True)
class DecodeLimits:
    """Inclusive limits. The root has depth zero and counts as one item."""
    max_depth: int = 64
    max_items: int = 1_000_000
    max_string_bytes: int = 16 * 1024 * 1024
    max_array_items: int = 1_000_000
    max_map_pairs: int = 1_000_000
    max_bignum_bytes: int = 416
    max_input_bytes: int | None = None

    def __post_init__(self):
        for field in fields(self):
            n = getattr(self, field.name)
            if field.name == "max_input_bytes" and n is None:
                continue
            require(type(n) is int and n >= 0, f"invalid {field.name}", ErrorCode.CONFIG)


DEFAULT_LIMITS = DecodeLimits()
MAX_DIGITS = 1000
MAX_EXPONENT = 10000
MANTISSA_BOUND = 10**MAX_DIGITS


@dataclass(frozen=True)
class Tag:
    number: int
    value: Any


def decimal_item(value: Decimal | int) -> Tag | int:
    """Convert without applying the active decimal context or rounding."""
    if type(value) is int:
        require(abs(value) < MANTISSA_BOUND, "mantissa limit", ErrorCode.MANTISSA)
        return value
    if not isinstance(value, Decimal) or not value.is_finite():
        raise Rejected("expected a finite Decimal or int", ErrorCode.NUMBER)
    sign, digits, exponent = value.as_tuple()
    assert isinstance(exponent, int)  # Finite Decimal.
    require(abs(exponent) <= MAX_EXPONENT, "decimal exponent limit", ErrorCode.EXPONENT)
    if value.is_zero():
        return Tag(4, [exponent, 0]) if exponent < 0 else 0
    require(len(digits) + max(0, exponent) <= MAX_DIGITS, "mantissa limit", ErrorCode.MANTISSA)
    coefficient = int(Decimal((sign, digits, 0)))
    return Tag(4, [exponent, coefficient]) if exponent < 0 else coefficient * 10**exponent


def head(major, value):
    try:
        return core.head(major, value)
    except core.WireError as exc:
        raise Rejected(str(exc), ErrorCode[exc.kind]) from exc


class _Encoder(core.Encoder):
    tag_type = Tag
    max_bignum_bytes = DEFAULT_LIMITS.max_bignum_bytes
    allow_int_subclasses = True

    def write_extra(self, value: Any, out: bytearray, deterministic: bool) -> None:
        if isinstance(value, Decimal):
            self.write(decimal_item(value), out, deterministic)
        else:
            raise Rejected("unsupported encoding type")


_encoder = _Encoder()


def encode(value: Any) -> bytes:
    try:
        return _encoder.encode(value)
    except core.WireError as exc:
        raise Rejected(str(exc), ErrorCode[exc.kind]) from exc


class Reader(core.Reader):
    tag_type = Tag

    def __init__(self, data, limits: DecodeLimits, deterministic: bool):
        require(isinstance(limits, DecodeLimits), "expected DecodeLimits", ErrorCode.CONFIG)
        try:
            view = memoryview(data).cast("B")
        except (TypeError, ValueError) as exc:
            raise Rejected("expected contiguous CBOR bytes", ErrorCode.CBOR, offset=0) from exc
        if limits.max_input_bytes is not None and len(view) > limits.max_input_bytes:
            raise Rejected("input byte limit", ErrorCode.INPUT, offset=0)
        super().__init__(view, limits.max_depth, limits.max_items, limits.max_string_bytes)
        self.max_bignum_bytes = limits.max_bignum_bytes
        self.max_array_items = limits.max_array_items
        self.max_map_pairs = limits.max_map_pairs
        self.preferred_floats = deterministic
        self.deterministic = deterministic

    def read_map(self, count: int, depth: int, start: int) -> dict[Any, Any]:
        result: dict[Any, Any] = {}
        previous = b""
        for _ in range(count):
            key_start = self.pos
            key = self.item(depth)
            if type(key) not in (str, int):
                raise Rejected("unsupported key", ErrorCode.CBOR, offset=start)
            if key in result:
                raise Rejected("duplicate key", ErrorCode.DUPLICATE_KEY, offset=key_start)
            if self.deterministic:
                current = bytes(self.data[key_start:self.pos])
                if current <= previous:
                    raise Rejected("map key order", ErrorCode.NON_DETERMINISTIC, offset=key_start)
                previous = current
            result[key] = self.item(depth)
        return result


def decode(data: bytes | bytearray | memoryview, *, deterministic: bool = False,
           limits: DecodeLimits = DEFAULT_LIMITS) -> Any:
    reader = Reader(data, limits, deterministic)
    try:
        item = reader.item()
    except core.WireError as exc:
        raise Rejected(str(exc), ErrorCode[exc.kind], offset=exc.offset) from exc
    except RecursionError as exc:
        raise Rejected("interpreter depth limit", ErrorCode.DEPTH, offset=reader.pos) from exc
    if reader.pos != len(reader.data):
        raise Rejected("trailing bytes", ErrorCode.TRAILING, offset=reader.pos)
    return item
