"""Small, bounded CBOR subset for the mCBOR and JSON profiles (stdlib only)."""
from dataclasses import dataclass, fields
from decimal import Decimal
import struct
from typing import Any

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
    require(type(value) is int and value >= 0, "invalid header argument", ErrorCode.CBOR)
    if value < 24:
        return bytes([major * 32 + value])
    for ai, size in enumerate((1, 2, 4, 8), 24):
        if value < 1 << (size * 8):
            return bytes([major * 32 + ai]) + value.to_bytes(size, "big")
    raise Rejected("argument exceeds uint64")


def encode(value: Any) -> bytes:
    if isinstance(value, Decimal):
        return encode(decimal_item(value))
    if value is None:
        return b"\xf6"
    if isinstance(value, bool):
        return b"\xf5" if value else b"\xf4"
    if isinstance(value, int):
        negative = value < 0
        n = ~value if negative else value
        if n < 1 << 64:
            return head(int(negative), n)
        size = (n.bit_length() + 7) // 8
        require(size <= DEFAULT_LIMITS.max_bignum_bytes, "bignum limit", ErrorCode.BIGNUM)
        return head(6, 3 if negative else 2) + encode(n.to_bytes(size, "big"))
    if isinstance(value, float):
        # Prefer the narrowest IEEE representation that preserves the value.
        if value != value:
            return b"\xf9\x7e\x00"
        for marker, fmt in ((249, ">e"), (250, ">f"), (251, ">d")):
            try:
                raw = struct.pack(fmt, value)
            except OverflowError:
                continue
            if struct.unpack(fmt, raw)[0] == value:
                return bytes([marker]) + raw
    if isinstance(value, str):
        try:
            raw = value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise Rejected("unpaired surrogate", ErrorCode.UTF8) from exc
        return head(3, len(raw)) + raw
    if isinstance(value, bytes):
        return head(2, len(value)) + value
    if isinstance(value, Tag):
        return head(6, value.number) + encode(value.value)
    if isinstance(value, list):
        return head(4, len(value)) + b"".join(map(encode, value))
    if isinstance(value, dict):
        pairs = sorted((encode(k), encode(v)) for k, v in value.items())
        return head(5, len(pairs)) + b"".join(k + v for k, v in pairs)
    raise Rejected("unsupported encoding type")


class Reader:
    def __init__(self, data, limits: DecodeLimits, deterministic: bool):
        require(isinstance(limits, DecodeLimits), "expected DecodeLimits", ErrorCode.CONFIG)
        self.limits = limits
        self.deterministic = deterministic
        try:
            self.data = memoryview(data).cast("B")
        except (TypeError, ValueError) as exc:
            raise Rejected("expected contiguous CBOR bytes", ErrorCode.CBOR, offset=0) from exc
        self.pos = 0
        self.remaining = limits.max_items
        if limits.max_input_bytes is not None and len(self.data) > limits.max_input_bytes:
            raise Rejected("input byte limit", ErrorCode.INPUT, offset=0)

    def take(self, count):
        end = self.pos + count
        if end > len(self.data):
            raise Rejected("truncated CBOR", ErrorCode.TRUNCATED, offset=self.pos)
        raw = self.data[self.pos:end]
        self.pos = end
        return raw

    def item(self, depth=0, *, bignum=False):
        start = self.pos

        def check(condition, message, code=ErrorCode.CBOR):
            if not condition:
                raise Rejected(message, code, offset=start)

        limits = self.limits
        check(depth <= limits.max_depth, "depth limit", ErrorCode.DEPTH)
        check(self.remaining > 0, "item limit", ErrorCode.ITEMS)
        self.remaining -= 1
        major, ai = divmod(self.take(1)[0], 32)
        check(not bignum or major == 2, "expected bignum byte string")
        if major == 7:
            if ai in (20, 21, 22):
                return (False, True, None)[ai - 20]
            check(ai in (25, 26, 27), "unsupported simple value")
            value = struct.unpack(">" + "efd"[ai - 25], self.take(1 << (ai - 24)))[0]
            if self.deterministic:
                check(encode(value) == self.data[start:self.pos], "non-preferred float",
                      ErrorCode.NON_DETERMINISTIC)
            return value
        check(ai < 28, "reserved or indefinite head")
        n = ai
        if ai >= 24:
            n = int.from_bytes(self.take(1 << (ai - 24)), "big")
            check(n >= (24, 256, 65536, 1 << 32)[ai - 24], "non-preferred head",
                  ErrorCode.NON_DETERMINISTIC)
        if major < 2:
            return n if major == 0 else ~n
        if major in (2, 3):
            if bignum:
                check(n <= limits.max_bignum_bytes, "bignum limit", ErrorCode.BIGNUM)
                check(n > 8, "non-preferred bignum", ErrorCode.NON_DETERMINISTIC)
            check(n <= limits.max_string_bytes, "string limit", ErrorCode.STRING)
            raw = bytes(self.take(n))
            if major == 2:
                return raw
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise Rejected("invalid UTF-8", ErrorCode.UTF8, offset=self.pos - n + exc.start) from exc
        if major == 4:
            check(n <= limits.max_array_items, "array limit", ErrorCode.ARRAY)
            check(n <= self.remaining, "item limit", ErrorCode.ITEMS)
            return [self.item(depth + 1) for _ in range(n)]
        if major == 5:
            check(n <= limits.max_map_pairs, "map limit", ErrorCode.MAP)
            check(2 * n <= self.remaining, "item limit", ErrorCode.ITEMS)
            result = {}
            previous = b""
            for _ in range(n):
                key_start = self.pos
                key = self.item(depth + 1)
                check(type(key) in (str, int), "unsupported key")
                if key in result:
                    raise Rejected("duplicate key", ErrorCode.DUPLICATE_KEY, offset=key_start)
                if self.deterministic:
                    current = bytes(self.data[key_start:self.pos])
                    if current <= previous:
                        raise Rejected("map key order", ErrorCode.NON_DETERMINISTIC, offset=key_start)
                    previous = current
                result[key] = self.item(depth + 1)
            return result
        value = self.item(depth + 1, bignum=n in (2, 3))
        if n in (2, 3):
            check(value[0], "non-preferred bignum", ErrorCode.NON_DETERMINISTIC)
            magnitude = int.from_bytes(value, "big")
            return magnitude if n == 2 else ~magnitude
        return Tag(n, value)


def decode(data: bytes | bytearray | memoryview, *, deterministic: bool = False,
           limits: DecodeLimits = DEFAULT_LIMITS) -> Any:
    reader = Reader(data, limits, deterministic)
    try:
        item = reader.item()
    except RecursionError as exc:
        raise Rejected("interpreter depth limit", ErrorCode.DEPTH, offset=reader.pos) from exc
    if reader.pos != len(reader.data):
        raise Rejected("trailing bytes", ErrorCode.TRAILING, offset=reader.pos)
    return item
