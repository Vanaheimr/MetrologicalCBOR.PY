"""Exact JSON text conversion, metrological-text.md section 3."""
import base64
from datetime import datetime, timedelta
from decimal import Decimal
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


def to_json(item, *, registry: UnitRegistry = STANDARD_REGISTRY) -> str:
    if isinstance(item, Decimal):
        return digits(decimal_item(item), document=True)
    if isinstance(item, Tag):
        tag, value = item.number, item.value
        if tag == 4:
            return digits(item, document=True)
        if tag == 44252:
            return to_json(render(item, registry=registry))
        if tag == 55799:
            return to_json(value, registry=registry)
        if tag == 1:
            return to_json(epoch(value))
        if tag == 37 and isinstance(value, bytes) and len(value) == 16:
            return to_json(str(UUID(bytes=value)))
        require(tag in (0, 32, 33, 34, 36) and isinstance(value, str), "unsupported tag", ErrorCode.JSON)
        return to_json(value, registry=registry)
    if isinstance(item, bytes):
        return to_json(base64.urlsafe_b64encode(item).decode().rstrip("="))
    if isinstance(item, list):
        return "[" + ",".join(to_json(v, registry=registry) for v in item) + "]"
    if isinstance(item, dict):
        require(all(isinstance(key, str) for key in item), "non-text JSON key", ErrorCode.JSON)
        return "{" + ",".join(to_json(k) + ":" + to_json(v, registry=registry) for k, v in item.items()) + "}"
    require(not isinstance(item, float) or math.isfinite(item), "non-finite float", ErrorCode.JSON)
    return json.dumps(item, ensure_ascii=False)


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
