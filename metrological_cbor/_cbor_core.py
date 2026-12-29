# Copyright (c) 2026 GraphDefined GmbH <achim.friedland@graphdefined.com>
# Shared source: Vanaheimr/MetrologicalCBOR.PY, metrological_cbor/_cbor_core.py
# SPDX-License-Identifier: Apache-2.0

"""Private RFC 8949 wire primitives. Only the standard library is required.

Profiles own their object models, accepted input, error vocabulary and limits.
The cursor and item budget belong to one document, including nested tags.
"""

from __future__ import annotations

import math
import struct
from typing import Any, Iterable


class WireError(ValueError):
    def __init__(self, kind: str, message: str, offset: int | None = None):
        super().__init__(message)
        self.kind = kind
        self.offset = offset


def head(major: int, value: int) -> bytes:
    if type(value) is not int or value < 0:
        raise WireError("CBOR", "invalid header argument")
    prefix = major << 5
    if value < 24:
        return bytes([prefix | value])
    for ai, size in enumerate((1, 2, 4, 8), 24):
        if value < 1 << (size * 8):
            return bytes([prefix | ai]) + value.to_bytes(size, "big")
    raise WireError("CBOR", "argument exceeds uint64")


def preferred_float(value: float) -> bytes:
    """Shortest exact IEEE representation, including the sign of zero."""
    if math.isnan(value):
        return b"\xf9\x7e\x00"
    for marker, fmt in ((249, ">e"), (250, ">f")):
        try:
            raw = struct.pack(fmt, value)
        except OverflowError:
            continue
        approx = struct.unpack(fmt, raw)[0]
        if approx == value and math.copysign(1, approx) == math.copysign(1, value):
            return bytes([marker]) + raw
    return b"\xfb" + struct.pack(">d", value)


class Encoder:
    """A stateless writer. Only deterministic maps buffer their encoded keys."""

    tag_type: type[Any]
    max_bignum_bytes: int | None = None
    reject_duplicate_keys = False
    allow_int_subclasses = False

    def encode(self, value: Any, deterministic: bool = True) -> bytes:
        out = bytearray()
        self.write(value, out, deterministic)
        return bytes(out)

    def write(self, value: Any, out: bytearray, deterministic: bool) -> None:
        if value is None:
            out.append(246)
        elif type(value) is bool:
            out.append(245 if value else 244)
        elif type(value) is int or (self.allow_int_subclasses and isinstance(value, int)):
            negative = value < 0
            n = ~value if negative else value
            if n < 1 << 64:
                out.extend(head(int(negative), n))
            else:
                size = (n.bit_length() + 7) // 8
                if self.max_bignum_bytes is not None and size > self.max_bignum_bytes:
                    raise WireError("BIGNUM", "bignum limit")
                out.extend(head(6, 3 if negative else 2))
                out.extend(head(2, size))
                out.extend(n.to_bytes(size, "big"))
        elif isinstance(value, float):
            out.extend(preferred_float(value))
        elif isinstance(value, str):
            try:
                raw = value.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise WireError("UTF8", "unpaired surrogate") from exc
            out.extend(head(3, len(raw)))
            out.extend(raw)
        elif isinstance(value, bytes):
            out.extend(head(2, len(value)))
            out.extend(value)
        elif isinstance(value, self.tag_type):
            out.extend(head(6, value.number))
            self.write(value.value, out, deterministic)
        elif isinstance(value, list):
            out.extend(head(4, len(value)))
            for child in value:
                self.write(child, out, deterministic)
        elif isinstance(value, dict):
            self.write_map(value.items(), len(value), out, deterministic)
        else:
            self.write_extra(value, out, deterministic)

    def write_extra(self, value: Any, out: bytearray, deterministic: bool) -> None:
        raise NotImplementedError

    def write_map(self, entries: Iterable[tuple[Any, Any]], size: int,
                  out: bytearray, deterministic: bool) -> None:
        out.extend(head(5, size))
        if not deterministic:
            for key, value in entries:
                self.write(key, out, False)
                self.write(value, out, False)
            return
        pairs: list[tuple[bytes, bytes]] = []
        seen: set[bytes] = set()
        for key, value in entries:
            encoded = self.encode(key)
            if self.reject_duplicate_keys:
                if encoded in seen:
                    raise WireError("DUPLICATE_KEY", "Duplicate key in deterministic CBOR map!")
                seen.add(encoded)
            pairs.append((encoded, self.encode(value)))
        pairs.sort()
        for k, v in pairs:
            out.extend(k)
            out.extend(v)


class Reader:
    """Shared bounded cursor. Indefinite lengths require explicit profile support."""

    preferred_heads = True
    allow_indefinite = False
    preferred_floats = False
    max_bignum_bytes: int | None = None
    max_array_items: int | None = None
    max_map_pairs: int | None = None

    def __init__(self, data: memoryview, max_depth: int, max_items: int,
                 max_string_bytes: int):
        self.data = data
        self.pos = 0
        self.remaining = max_items
        self.max_depth = max_depth
        self.max_string_bytes = max_string_bytes

    def take(self, count: int) -> memoryview:
        end = self.pos + count
        if count < 0 or end > len(self.data):
            raise WireError("TRUNCATED", "truncated CBOR", self.pos)
        raw = self.data[self.pos:end]
        self.pos = end
        return raw

    def count_item(self) -> None:
        if self.remaining == 0:
            raise WireError("ITEMS", "item limit", self.pos)
        self.remaining -= 1

    def argument(self, ai: int, start: int) -> int:
        if ai < 24:
            return ai
        if ai >= 28:
            raise WireError("CBOR", "reserved or indefinite head", start)
        n = int.from_bytes(self.take(1 << (ai - 24)), "big")
        if self.preferred_heads and n < (24, 256, 65536, 1 << 32)[ai - 24]:
            raise WireError("NON_DETERMINISTIC", "non-preferred head", start)
        return n

    def string(self, major: int, n: int, start: int, previous: int = 0) -> bytes | str:
        if n + previous > self.max_string_bytes:
            raise WireError("STRING", "string limit", start)
        raw = bytes(self.take(n))
        if major == 2:
            return raw
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WireError("UTF8", "invalid UTF-8", self.pos - n + exc.start) from exc

    def item(self, depth: int = 0, *, bignum: bool = False) -> Any:
        start = self.pos
        if depth > self.max_depth:
            raise WireError("DEPTH", "depth limit", start)
        self.count_item()
        major, ai = divmod(self.take(1)[0], 32)
        if bignum and major != 2:
            raise WireError("CBOR", "expected bignum byte string", start)
        if major == 7:
            if ai in (20, 21, 22):
                return (False, True, None)[ai - 20]
            if ai not in (25, 26, 27):
                return self.simple(ai, start)
            value = struct.unpack(">" + "efd"[ai - 25], self.take(1 << (ai - 24)))[0]
            if self.preferred_floats and preferred_float(value) != self.data[start:self.pos]:
                raise WireError("NON_DETERMINISTIC", "non-preferred float", start)
            return value
        if ai == 31 and self.allow_indefinite and 2 <= major <= 5:
            return self.indefinite(major, depth)
        n = self.argument(ai, start)
        if major < 2:
            return n if major == 0 else ~n
        if major in (2, 3):
            if bignum and self.max_bignum_bytes is not None:
                if n > self.max_bignum_bytes:
                    raise WireError("BIGNUM", "bignum limit", start)
                if n <= 8:
                    raise WireError("NON_DETERMINISTIC", "non-preferred bignum", start)
            return self.string(major, n, start)
        if major == 4:
            if self.max_array_items is not None and n > self.max_array_items:
                raise WireError("ARRAY", "array limit", start)
            if n > self.remaining:
                raise WireError("ITEMS", "item limit", start)
            return [self.item(depth + 1) for _ in range(n)]
        if major == 5:
            if self.max_map_pairs is not None and n > self.max_map_pairs:
                raise WireError("MAP", "map limit", start)
            if 2 * n > self.remaining:
                raise WireError("ITEMS", "item limit", start)
            return self.read_map(n, depth + 1, start)
        child = self.item(depth + 1, bignum=n in (2, 3) and self.max_bignum_bytes is not None)
        if n in (2, 3):
            if not isinstance(child, bytes):
                raise WireError("CBOR", "expected bignum byte string", start)
            if self.max_bignum_bytes is not None and not child[0]:
                raise WireError("NON_DETERMINISTIC", "non-preferred bignum", start)
            magnitude = int.from_bytes(child, "big")
            return magnitude if n == 2 else ~magnitude
        return self.tag_type(n, child)

    tag_type: type[Any]

    def simple(self, ai: int, start: int) -> Any:
        raise WireError("CBOR", "unsupported simple value", start)

    def indefinite(self, major: int, depth: int) -> Any:
        raise WireError("CBOR", "indefinite head", self.pos - 1)

    def read_map(self, count: int, depth: int, start: int) -> Any:
        raise NotImplementedError
