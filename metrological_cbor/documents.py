"""Exact JSON text conversion, metrological-text.md section 3."""
import base64
from datetime import datetime, timedelta
from decimal import Decimal
from io import StringIO
import json
import math
from uuid import UUID

from .cbor import DEFAULT_LIMITS, DecodeLimits, Tag, decimal_item, encode
from .errors import ErrorCode, Rejected, require
from .registry import STANDARD_REGISTRY, UnitRegistry
from .reading import digits, number, parse, render


def epoch(seconds):
    require(type(seconds) in (int, float) and -62135596801 <= seconds <= 253402300800,
            "epoch outside supported range", ErrorCode.JSON)
    scaled = abs(seconds) * 1_000_000
    micros = math.floor(scaled)
    if scaled - micros >= 0.5:
        micros += 1
    millis = (-micros if seconds < 0 else micros) // 1000
    try:
        instant = datetime(1970, 1, 1) + timedelta(milliseconds=millis)
    except OverflowError as exc:
        raise Rejected("epoch outside supported range", ErrorCode.JSON) from exc
    return instant.isoformat(timespec="milliseconds") + "Z"


DEFAULT_MAX_OUTPUT_LENGTH = 64 * 1024 * 1024


def to_json(item, *, registry: UnitRegistry = STANDARD_REGISTRY,
            max_output_length: int = DEFAULT_MAX_OUTPUT_LENGTH) -> str:
    """Limit the complete compact JSON text to max_output_length UTF-16 code units."""
    require(type(max_output_length) is int and max_output_length >= 0,
            "invalid max_output_length", ErrorCode.CONFIG)
    output = StringIO()
    remaining = max_output_length

    def check(size):
        require(size <= remaining, "JSON output limit exceeded", ErrorCode.JSON_LIMIT)

    def emit(text):
        nonlocal remaining
        check(len(text))
        size = len(text) if text.isascii() else len(text) + sum(ord(c) > 0xffff for c in text)
        check(size)
        remaining -= size
        output.write(text)

    def quoted(value):
        check(len(value) + 2)
        emit('"')
        # Bound the temporary escaped string even for a single long value.
        for start in range(0, len(value), 8192):
            emit(json.dumps(value[start:start + 8192], ensure_ascii=False)[1:-1])
        emit('"')

    def write(value):
        if isinstance(value, Decimal):
            value = decimal_item(value)
        if isinstance(value, Tag):
            tag, inner = value.number, value.value
            if tag == 4:
                emit(digits(value, document=True))
            elif tag == 44252:
                quoted(render(value, registry=registry))
            elif tag == 55799:
                write(inner)
            elif tag == 1:
                quoted(epoch(inner))
            elif tag == 37 and isinstance(inner, bytes) and len(inner) == 16:
                quoted(str(UUID(bytes=inner)))
            else:
                require(tag in (0, 32, 33, 34, 36) and isinstance(inner, str), "unsupported tag", ErrorCode.JSON)
                quoted(inner)
        elif isinstance(value, bytes):
            check(2 + (4 * len(value) + 2) // 3)
            quoted(base64.urlsafe_b64encode(value).decode().rstrip("="))
        elif isinstance(value, str):
            quoted(value)
        elif isinstance(value, list):
            emit("[")
            for index, child in enumerate(value):
                if index:
                    emit(",")
                write(child)
            emit("]")
        elif isinstance(value, dict):
            emit("{")
            for index, (key, child) in enumerate(value.items()):
                require(isinstance(key, str), "non-text JSON key", ErrorCode.JSON)
                if index:
                    emit(",")
                quoted(key)
                emit(":")
                write(child)
            emit("}")
        else:
            require(not isinstance(value, float) or math.isfinite(value), "non-finite float", ErrorCode.JSON)
            emit(json.dumps(value, ensure_ascii=False))

    write(item)
    return output.getvalue()


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate JSON key", ErrorCode.DUPLICATE_KEY)
    return result


def _byte_length(text):
    if isinstance(text, (bytes, bytearray)):
        return len(text)
    require(isinstance(text, str), "expected JSON text", ErrorCode.JSON)
    try:
        return len(text.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise Rejected("unpaired surrogate", ErrorCode.UTF8) from exc


def load_json(text, *, auto: bool, limits: DecodeLimits, registry: UnitRegistry = STANDARD_REGISTRY):
    require(isinstance(limits, DecodeLimits), "expected DecodeLimits", ErrorCode.CONFIG)
    require(isinstance(text, (str, bytes, bytearray)), "expected JSON text", ErrorCode.JSON)
    if limits.max_input_bytes is not None:
        require(len(text) <= limits.max_input_bytes and _byte_length(text) <= limits.max_input_bytes,
                "JSON input limit", ErrorCode.INPUT)
    remaining = limits.max_items

    def convert(item, depth=0, *, key=False):
        nonlocal remaining
        require(depth <= limits.max_depth, "JSON depth limit", ErrorCode.DEPTH)
        remaining -= 1
        require(remaining >= 0, "JSON item limit", ErrorCode.ITEMS)
        if isinstance(item, list):
            require(len(item) <= limits.max_array_items, "JSON array limit", ErrorCode.ARRAY)
            return [convert(v, depth + 1) for v in item]
        if isinstance(item, dict):
            require(len(item) <= limits.max_map_pairs, "JSON map limit", ErrorCode.MAP)
            return {convert(k, depth + 1, key=True): convert(v, depth + 1) for k, v in item.items()}
        if isinstance(item, str):
            require(_byte_length(item) <= limits.max_string_bytes, "JSON string limit", ErrorCode.STRING)
            if auto and not key:
                try:
                    return parse(item, registry=registry)
                except Rejected:
                    pass
        return item

    def exact(token):
        return number(token, limit=65536)

    try:
        value = json.loads(text, parse_int=exact, parse_float=exact, parse_constant=exact,
                           object_pairs_hook=unique)
        return convert(value)
    except RecursionError as exc:
        raise Rejected("interpreter depth limit", ErrorCode.DEPTH) from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise Rejected("malformed JSON", ErrorCode.JSON) from exc


def from_json(text: str | bytes, auto: bool = True, *, limits: DecodeLimits = DEFAULT_LIMITS,
              registry: UnitRegistry = STANDARD_REGISTRY) -> bytes:
    """Convert JSON text to CBOR. Only the input byte cap precedes json.loads."""
    return encode(load_json(text, auto=auto, limits=limits, registry=registry))
