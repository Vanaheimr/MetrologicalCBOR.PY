"""Immutable tag 44252 model. All numeric conversions preserve decimal scale."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction

from .cbor import DEFAULT_LIMITS, DecodeLimits, Tag, decimal_item, decode, encode
from .documents import DEFAULT_MAX_OUTPUT_LENGTH, load_json, to_json
from .errors import ErrorCode, require
from .reading import canonical, parse, parts, render, validate_uncertainty
from .registry import STANDARD_REGISTRY, NamedUnit, PrivateUnit, UnitRegistry
from .units import Distribution, Prefix, Unit


def _decimal(item: Tag | int) -> Decimal:
    coefficient, exponent = parts(item)
    # scaleb() and arithmetic would round to the caller's decimal context.
    sign, digits, _ = Decimal(coefficient).as_tuple()
    return Decimal((sign, digits, exponent))


@dataclass(frozen=True)
class UnitFactor:
    unit: NamedUnit
    exponent: int | Fraction = 1

    def __post_init__(self):
        require(isinstance(self.unit, (Unit, PrivateUnit)), "expected a Unit", ErrorCode.UNIT)
        require(type(self.exponent) in (int, Fraction) and self.exponent != 0,
                "expected a nonzero integer or Fraction", ErrorCode.UNIT)

    def _wire(self) -> list:
        power = self.exponent
        return [self.unit.value, power.numerator if power.denominator == 1
                else [power.numerator, power.denominator]]


@dataclass(frozen=True, eq=False)
class Uncertainty:
    """Reported magnitude and optional GUM statements in the reading's unit."""
    magnitude: Decimal | int
    coverage_factor: Decimal | int | None = None
    coverage_probability: Decimal | int | None = None
    distribution: Distribution | None = None
    degrees_of_freedom: Decimal | int | None = None

    def __post_init__(self):
        require(self.distribution is None or isinstance(self.distribution, Distribution),
                "expected a Distribution", ErrorCode.UNCERTAINTY)
        for name in ("magnitude", "coverage_factor", "coverage_probability", "degrees_of_freedom"):
            value = getattr(self, name)
            if value is not None or name == "magnitude":
                object.__setattr__(self, name, _decimal(decimal_item(value)))
        # Use the same range checks as low-level tag readers.
        validate_uncertainty(self._wire())

    def _wire(self) -> int | Tag | dict:
        fields = {1: decimal_item(self.magnitude)}
        if self.coverage_factor is not None:
            fields[2] = decimal_item(self.coverage_factor)
        if self.coverage_probability is not None:
            fields[3] = decimal_item(self.coverage_probability)
        if self.distribution is not None:
            fields[4] = self.distribution.value
        if self.degrees_of_freedom is not None:
            fields[5] = decimal_item(self.degrees_of_freedom)
        return fields if len(fields) > 1 else fields[1]

    @classmethod
    def _from_wire(cls, value) -> Uncertainty:
        if not isinstance(value, dict):
            return cls(_decimal(value))
        return cls(_decimal(value[1]),
                   _decimal(value[2]) if 2 in value else None,
                   _decimal(value[3]) if 3 in value else None,
                   Distribution(value[4]) if 4 in value else None,
                   _decimal(value[5]) if 5 in value else None)

    def __eq__(self, other):
        if not isinstance(other, Uncertainty):
            return NotImplemented
        return self._wire() == other._wire()


@dataclass(frozen=True, eq=False)
class Measurement:
    """An exact reading. Equality includes scale, prefix and uncertainty."""
    value: Decimal | int
    unit: NamedUnit | tuple[UnitFactor, ...]
    prefix: Prefix = Prefix.None_
    uncertainty: Uncertainty | None = None
    registry: UnitRegistry = field(default=STANDARD_REGISTRY, kw_only=True, repr=False)

    def __post_init__(self):
        object.__setattr__(self, "value", _decimal(decimal_item(self.value)))
        require(isinstance(self.prefix, Prefix), "expected a Prefix", ErrorCode.PREFIX)
        require(isinstance(self.unit, (Unit, PrivateUnit)) or
                (isinstance(self.unit, tuple) and all(isinstance(f, UnitFactor) for f in self.unit)),
                "expected a Unit or tuple of UnitFactor", ErrorCode.UNIT)
        require(self.uncertainty is None or isinstance(self.uncertainty, Uncertainty),
                "expected an Uncertainty", ErrorCode.UNCERTAINTY)
        units = (f.unit for f in self.unit) if isinstance(self.unit, tuple) else (self.unit,)
        for unit in units:
            require(self.registry.by_id(unit.value) == unit, "unit does not match registry", ErrorCode.UNIT)
        canonical(self.to_tag(), registry=self.registry)

    def to_tag(self) -> Tag:
        unit = self.unit.value if isinstance(self.unit, (Unit, PrivateUnit)) else [f._wire() for f in self.unit]
        fields = [decimal_item(self.value), unit]
        if self.prefix.value or self.uncertainty is not None:
            fields.append(self.prefix.value)
        if self.uncertainty is not None:
            fields.append(self.uncertainty._wire())
        return Tag(44252, fields)

    @classmethod
    def from_tag(cls, item: Tag, *, registry: UnitRegistry = STANDARD_REGISTRY) -> Measurement:
        fields = canonical(item, registry=registry).value
        raw = fields[1]
        unit: NamedUnit | tuple[UnitFactor, ...]
        if isinstance(raw, list):
            unit = tuple(UnitFactor(registry.by_id(symbol), Fraction(*power) if isinstance(power, list) else power)
                         for symbol, power in raw)
        else:
            unit = registry.by_id(raw)
        return cls(_decimal(fields[0]), unit, Prefix(fields[2]) if len(fields) > 2 else Prefix.None_,
                   Uncertainty._from_wire(fields[3]) if len(fields) > 3 else None, registry=registry)

    @classmethod
    def parse(cls, text: str, *, registry: UnitRegistry = STANDARD_REGISTRY) -> Measurement:
        return cls.from_tag(parse(text, registry=registry), registry=registry)

    def to_text(self) -> str:
        return render(self.to_tag(), registry=self.registry)

    def __str__(self) -> str:
        return self.to_text()

    def to_prefix(self, prefix: Prefix) -> Measurement:
        """Rescale the value and reported magnitude together, without rounding."""
        require(isinstance(prefix, Prefix), "expected a Prefix", ErrorCode.PREFIX)
        if prefix == self.prefix:
            return self
        units = (f.unit for f in self.unit) if isinstance(self.unit, tuple) else (self.unit,)
        require(Unit.Celsius not in units, "ambiguous Celsius conversion", ErrorCode.UNIT)
        shift = self.prefix.value - prefix.value

        def rescale(value: int | Decimal) -> Decimal:
            sign, digits, exponent = Decimal(value).as_tuple()
            assert isinstance(exponent, int)
            return Decimal((sign, digits, exponent + shift))

        uncertainty = self.uncertainty
        if uncertainty is not None:
            uncertainty = replace(uncertainty, magnitude=rescale(uncertainty.magnitude))
        return replace(self, value=rescale(self.value), prefix=prefix, uncertainty=uncertainty)

    def __eq__(self, other):
        if not isinstance(other, Measurement):
            return NotImplemented
        return self.unit == other.unit and self.to_tag() == other.to_tag()

    def to_cbor(self) -> bytes:
        return encode(self.to_tag())

    @classmethod
    def from_cbor(cls, data: bytes, *, limits: DecodeLimits = DEFAULT_LIMITS,
                  deterministic: bool = True, registry: UnitRegistry = STANDARD_REGISTRY) -> Measurement:
        return cls.from_tag(decode(data, limits=limits, deterministic=deterministic), registry=registry)

    def to_json(self, *, max_output_length: int = DEFAULT_MAX_OUTPUT_LENGTH) -> str:
        """Return the JSON string literal specified for a tag 44252 value."""
        return to_json(str(self), max_output_length=max_output_length)

    @classmethod
    def from_json(cls, text: str, *, limits: DecodeLimits = DEFAULT_LIMITS,
                  registry: UnitRegistry = STANDARD_REGISTRY) -> Measurement:
        value = load_json(text, auto=False, limits=limits)
        require(isinstance(value, str), "expected a JSON string", ErrorCode.JSON)
        return cls.parse(value, registry=registry)
