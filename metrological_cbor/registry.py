"""Immutable unit registries. A private ID has meaning only within its registry."""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Iterable, Iterator

from .errors import ErrorCode, Rejected, require
from .units import IDS, Unit


@dataclass(frozen=True)
class PrivateUnit:
    value: int
    symbol: str
    aliases: tuple[str, ...] = ()


NamedUnit = Unit | PrivateUnit


class UnitRegistry:
    """Start with the standard units. register() returns a new registry."""

    def __init__(self) -> None:
        self._units: MappingProxyType[int, NamedUnit] = MappingProxyType({u.value: u for u in Unit})
        self._symbols = MappingProxyType(dict(IDS))

    def __len__(self) -> int:
        return len(self._units)

    def __iter__(self) -> Iterator[NamedUnit]:
        return iter(self._units.values())

    def by_id(self, identifier: int) -> NamedUnit:
        if type(identifier) is not int or identifier not in self._units:
            raise Rejected("unknown unit ID", ErrorCode.UNIT)
        return self._units[identifier]

    def by_symbol(self, symbol: str) -> NamedUnit:
        if not isinstance(symbol, str) or symbol not in self._symbols:
            raise Rejected("unknown unit symbol", ErrorCode.UNIT)
        return self.by_id(self._symbols[symbol])

    def find_id(self, symbol: str) -> int | None:
        return self._symbols.get(symbol)

    def register(self, identifier: int, symbol: str, *, aliases: Iterable[str] = ()) -> UnitRegistry:
        require(type(identifier) is int and 32768 <= identifier <= 65535,
                "private unit IDs must be in 32768..65535", ErrorCode.UNIT)
        require(identifier not in self._units, "unit ID already registered", ErrorCode.UNIT)
        require(not isinstance(aliases, str), "expected an iterable of aliases", ErrorCode.UNIT)
        unit = PrivateUnit(identifier, symbol, tuple(aliases))
        symbols = dict(self._symbols)
        for token in (symbol, *unit.aliases):
            # Reject grammar delimiters and spellings the text parser rewrites.
            require(isinstance(token, str) and token.isprintable() and token
                    and not any(c.isspace() or c in ",*·^=±()×μΩ⁻⁰¹²³⁴⁵⁶⁷⁸⁹" for c in token),
                    "invalid unit spelling", ErrorCode.UNIT)
            require(token not in symbols, "unit symbol or alias already registered", ErrorCode.UNIT)
            symbols[token] = identifier
        extended = UnitRegistry()
        extended._units = MappingProxyType({**self._units, identifier: unit})
        extended._symbols = MappingProxyType(symbols)
        return extended


STANDARD_REGISTRY = UnitRegistry()
