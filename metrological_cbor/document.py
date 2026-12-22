"""Typed document conversion for nested metering records."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .cbor import DEFAULT_LIMITS, MAX_EXPONENT, MANTISSA_BOUND, DecodeLimits, Tag, decode, encode
from .documents import DEFAULT_MAX_OUTPUT_LENGTH, load_json, to_json
from .errors import ErrorCode, Rejected, require
from .model import Measurement, _decimal
from .reading import parts
from .registry import STANDARD_REGISTRY, UnitRegistry


def _read(item: Any, registry: UnitRegistry) -> Any:
    if isinstance(item, Tag):
        if item.number == 44252:
            return Measurement.from_tag(item, registry=registry)
        if item.number == 4:
            n, exponent = parts(item, document=True)
            # Keep wider document fractions as tags rather than rounding them.
            if -MAX_EXPONENT <= exponent < 0 and abs(n) < MANTISSA_BOUND:
                return _decimal(item)
        return item
    if isinstance(item, list):
        return [_read(v, registry) for v in item]
    if isinstance(item, dict):
        return {k: _read(v, registry) for k, v in item.items()}
    return item


def _write(item: Any, registry: UnitRegistry) -> Any:
    if isinstance(item, Measurement):
        tag = item.to_tag()
        require(Measurement.from_tag(tag, registry=registry) == item,
                "measurement belongs to a different unit registry", ErrorCode.UNIT)
        return tag
    if isinstance(item, list):
        return [_write(v, registry) for v in item]
    if isinstance(item, dict):
        require(all(type(k) in (str, int) for k in item), "unsupported document key", ErrorCode.CBOR)
        return {k: _write(v, registry) for k, v in item.items()}
    return item


@dataclass
class Document:
    """A mutable tree of Python values, measurements and exact decimals."""
    data: Any
    registry: UnitRegistry = field(default=STANDARD_REGISTRY, kw_only=True, repr=False)

    @classmethod
    def from_json(cls, text: str | bytes, *, auto: bool = True, registry: UnitRegistry = STANDARD_REGISTRY,
                  limits: DecodeLimits = DEFAULT_LIMITS) -> Document:
        raw = load_json(text, auto=auto, registry=registry, limits=limits)
        return cls(_read(raw, registry), registry=registry)

    @classmethod
    def from_cbor(cls, data: bytes, *, registry: UnitRegistry = STANDARD_REGISTRY,
                  limits: DecodeLimits = DEFAULT_LIMITS, deterministic: bool = True) -> Document:
        raw = decode(data, limits=limits, deterministic=deterministic)
        return cls(_read(raw, registry), registry=registry)

    def to_cbor(self) -> bytes:
        try:
            return encode(_write(self.data, self.registry))
        except RecursionError as exc:
            raise Rejected("cyclic or deeply nested document", ErrorCode.DEPTH) from exc

    def to_json(self, *, max_output_length: int = DEFAULT_MAX_OUTPUT_LENGTH) -> str:
        try:
            return to_json(_write(self.data, self.registry), registry=self.registry,
                           max_output_length=max_output_length)
        except RecursionError as exc:
            raise Rejected("cyclic or deeply nested document", ErrorCode.DEPTH) from exc
