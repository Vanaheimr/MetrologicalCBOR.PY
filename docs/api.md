# Python API reference

Import public names from `metrological_cbor`. This reference covers the
[measurement model](#measurement), [units](#units-and-prefixes),
[uncertainty](#uncertainty), [documents](#document), [low-level functions](#wire-and-text-functions)
and [diagnostics](#limits-and-errors). See the [README](../README.md) for a
walkthrough and the [implementation comparison](compatibility.md) for differences
between runtimes.

The shared `_cbor_core` module is private. Use `decode` and `encode` for the
measurement profile and its stable `Rejected` diagnostics. The COSE package
installs separately and handles its own envelope format.

## Measurement

```text
Measurement(value, unit, prefix=Prefix.None_, uncertainty=None, *, registry=STANDARD_REGISTRY)
```

A frozen reading. Construct it from fields when the source provides structured
values. Use `Measurement.parse` for a reading written by a person or device.

| Field | Accepted input | Stored meaning |
|---|---|---|
| `value` | `int` or finite `Decimal` | Decimal in the displayed unit, before prefix conversion |
| `unit` | `NamedUnit` or nonempty tuple of `UnitFactor` | One named unit or an ordered product |
| `prefix` | `Prefix` | Power of ten applied to the entire quantity |
| `uncertainty` | `Uncertainty` or `None` | Statement in the same unit and prefix |
| `registry` | `UnitRegistry` | Resolves identifiers and spellings for this reading |

The model accepts at most 1,000 significant mantissa digits and 10,000
decimal places. Positive exponents expand to integers within the mantissa
limit. Fractional trailing zeros survive. The sign of zero does not.
Construct decimals from source strings. Floats, booleans and nonfinite
numbers are rejected. Equality includes scale, unit representation,
prefix and uncertainty. It does not convert quantities before comparing.

### Constructors and conversions

The class methods below take a keyword-only `registry=STANDARD_REGISTRY`.
Where present, `limits` defaults to `DEFAULT_LIMITS`.

| Class method | Input and behavior |
|---|---|
| `Measurement.parse(text)` | One reading such as `"5.0 mA"`. A separator between number and unit is required. |
| `Measurement.from_json(text, *, limits=…)` | A JSON string literal, including the surrounding quotes. Other JSON shapes are rejected. |
| `Measurement.from_cbor(data, *, limits=…, deterministic=True)` | One complete encoded tag 44252. Checks wire encoding and measurement semantics. |
| `Measurement.from_tag(item)` | A decoded `Tag`. Validates the fields and resolves symbolic units to IDs. |

| Instance method | Result |
|---|---|
| `to_text()` or `str(m)` | Canonical measurement text |
| `to_json(*, max_output_length=…)` | A JSON string literal as a Python `str` |
| `to_tag()` | A fresh `Tag(44252, fields)` with numeric unit IDs |
| `to_cbor()` | Deterministically encoded `bytes` |
| `to_prefix(prefix)` | A rescaled reading. An unchanged prefix returns the same instance. |

```python
from metrological_cbor import Measurement, Prefix

current = Measurement.from_json('"1250.0 mA"')
amperes = current.to_prefix(Prefix.None_)
assert amperes.to_text() == "1.2500 A"
assert current.to_text() == "1250.0 mA"
assert Measurement.from_tag(amperes.to_tag()) == amperes
```

A prefix change shifts the decimal exponent of both the reported value
and the uncertainty magnitude. It leaves statistical annotations intact.
The operation rejects changes involving Celsius, including Celsius in a
product. An integer can no longer express a resolution coarser than one
unit. Retain the original reading if that distinction matters.

## Units and prefixes

`Unit` and `Prefix` are enums. Each member has a numeric `.value`, a
case-sensitive `.symbol` and a Python `.name`. `Unit(2)` is
`Unit.WattHour`. `Prefix(3)` is `Prefix.Kilo`. Unknown enum values raise
Python's `ValueError`. Lookups through a registry raise `Rejected`.

`UnitFactor(unit, exponent=1)` takes a named unit and a nonzero `int` or
`fractions.Fraction`. Use a tuple of factors for a product. For a single
factor with exponent one, supply the named unit directly. The decoder
rejects unreduced wire fractions and denominators less than two.

```python
from decimal import Decimal
from fractions import Fraction
from metrological_cbor import Measurement, Prefix, Unit, UnitFactor

noise = Measurement(Decimal("4.5"),
                    (UnitFactor(Unit.Volt), UnitFactor(Unit.Hertz, Fraction(-1, 2))),
                    Prefix.Nano)
assert str(noise) == "4.5 nV·Hz^-1/2"
assert Measurement.parse(str(noise)) == noise
```

### UnitRegistry

`STANDARD_REGISTRY` and a fresh `UnitRegistry()` each expose the 50
standard units. `NamedUnit` is the union of `Unit` and `PrivateUnit`.
A private definition carries `value`, `symbol` and a tuple of `aliases`.
Register it before use. The wire carries no registry or alias list.

| Operation | Return or failure |
|---|---|
| `len(registry)`, `iter(registry)` | Count or iterate definitions once each, excluding aliases |
| `by_id(identifier)` | Standard or private definition for an integer ID |
| `by_symbol(symbol)` | Exact symbol or alias lookup, without prefix splitting |
| `find_id(symbol)` | Integer ID or `None` if absent |
| `register(identifier, symbol, *, aliases=())` | New registry with a private ID from 32768 through 65535 |

Duplicate IDs and spellings are rejected. Use printable tokens without
spaces, grammar separators or superscript powers. Symbols are case sensitive.
When parsing readings, exact names take precedence over prefix splitting.
The formatter uses explicit scale if folding the prefix would change the
meaning. Both parties must agree on private ID assignments before decoding.

```python
from metrological_cbor import Measurement, STANDARD_REGISTRY

units = STANDARD_REGISTRY.register(40000, "pulse", aliases=("pulses",))
assert units.find_id("pulses") == 40000
assert STANDARD_REGISTRY.find_id("pulses") is None
rate = Measurement.parse("2.50 kpulses·s^-1", registry=units)
assert Measurement.from_cbor(rate.to_cbor(), registry=units).to_text() == "2.50 kpulse·s^-1"
```

## Uncertainty

```text
Uncertainty(magnitude, coverage_factor=None, coverage_probability=None,
            distribution=None, degrees_of_freedom=None)
```

Numeric fields follow the same rules as `Measurement.value`. The library
stores the magnitude as reported. It does not divide by the coverage factor.

| CBOR key | Field | Constraint |
|---|---|---|
| 1 | `magnitude` | Required, nonnegative |
| 2 | `coverage_factor` | Positive when present, implicitly one when omitted |
| 3 | `coverage_probability` | Greater than zero and at most one |
| 4 | `distribution` | A `Distribution` member |
| 5 | `degrees_of_freedom` | Positive when present |

`Distribution` supports `Normal`, `Rectangular`, `Triangular`, `UShaped`
and `StudentT` (wire values 1 through 5). A magnitude alone uses the bare
number form. Additional fields use a map. A stated factor equal to one is
retained in typed CBOR but omitted in canonical text and measurement JSON.

## Document

`Document(data, *, registry=STANDARD_REGISTRY)` wraps a mutable Python tree.
It retains the supplied data by reference. Lists and dictionaries can contain
readings, decimals, strings, integers, booleans and nulls. Use text keys for
JSON. CBOR also accepts integer map keys in this profile.

| Method | Behavior |
|---|---|
| `Document.from_json(text, *, auto=True, registry=…, limits=…)` | Read a JSON `str` or UTF-8 bytes. Recognize measurement strings in values, never keys. |
| `Document.from_cbor(data, *, registry=…, limits=…, deterministic=True)` | Read one CBOR value and convert nested readings to `Measurement` objects. |
| `doc.to_json(*, max_output_length=…)` | Return compact JSON text. Bytes use unpadded base64url. |
| `doc.to_cbor()` | Encode the current tree. Checks typed readings against the document registry. |

Document decimals within measurement bounds become `Decimal` objects.
Wider tag 4 fractions remain tags. Other tags can remain `Tag` objects.
Automatic recognition leaves invalid readings as plain text. If a field
must contain a reading, disable recognition and parse it explicitly.

```python
from metrological_cbor import Document, Measurement

record = Document.from_json('{"label":"5 A","sample":"1.00 A"}', auto=False)
record.data["sample"] = Measurement.parse(record.data["sample"])
copy = Document.from_cbor(record.to_cbor())
assert isinstance(copy.data["label"], str)
assert isinstance(copy.data["sample"], Measurement)
```

A JSON string cannot carry the distinction between an ordinary label and a
reading with the same spelling. Choose an appropriate recognition policy on
each JSON import. CBOR map ordering can differ from JSON insertion order.

## Wire and text functions

`Tag(number, value)` stores a tag number and its contents. Constructing it
does not validate the measurement. Read `.number` and `.value` to inspect
the representation. Pass it to `canonical` or `Measurement.from_tag` for
semantic validation.

| Module-level function | Result |
|---|---|
| `parse(text, *, registry=…)` | Parsed measurement as a `Tag` |
| `canonical(item, *, registry=…)` | Validated reading tag with numeric unit IDs |
| `render(item, *, registry=…)` | Canonical reading text |
| `encode(value)` | CBOR bytes from supported wire values, including `Decimal`, bytes, lists, dictionaries and tags |
| `decode(data, *, deterministic=False, limits=…)` | One decoded wire value. Decimal fractions and readings remain tags. |
| `from_json(text, auto=True, *, limits=…, registry=…)` | CBOR bytes directly from a JSON document |
| `to_json(item, *, registry=…, max_output_length=…)` | JSON text from a decoded wire value |

```python
from metrological_cbor import Tag, canonical, decode, encode, render

wire = encode(Tag(44252, [5, "A"]))
reading = canonical(decode(wire))
assert reading.value == [5, 4]
assert render(reading) == "5 A"
assert encode(reading) != wire
```

Keep original bytes when verifying signatures. Re-encoding can change
unit spelling and map order. Generic decoding rejects trailing data,
indefinite lengths, nonpreferred integer heads, duplicate keys and invalid
UTF-8. Deterministic mode also checks float width, canonical NaN and map order.
See [profile boundaries](compatibility.md) for additional restrictions.

## Limits and errors

Pass a frozen `DecodeLimits` instance to override `DEFAULT_LIMITS`.
The seven keyword arguments are nonnegative integers. Only
`max_input_bytes` also accepts `None`.

| Argument | Default | Scope |
|---|---:|---|
| `max_input_bytes` | `None` | Complete encoded input before parsing |
| `max_depth` | 64 | Nesting, starting at zero |
| `max_items` | 1,000,000 | Total items including the root and map keys |
| `max_string_bytes` | 16,777,216 | Each UTF-8 or byte string |
| `max_array_items` | 1,000,000 | Each array |
| `max_map_pairs` | 1,000,000 | Each map |
| `max_bignum_bytes` | 416 | CBOR bignum payload |

The output budget `max_output_length` defaults to `DEFAULT_MAX_OUTPUT_LENGTH`
(67,108,864 UTF-16 code units). Escapes, property names and separators all
count. An overrun raises `Rejected` with `ErrorCode.JSON_LIMIT`. A negative
or non-integer budget raises `ErrorCode.CONFIG`.

JSON structure limits apply after standard library parsing. Set an input
byte cap when reading untrusted documents. Increasing limits cannot remove
Python's own recursion limit.

`Rejected` subclasses `ValueError`. Compare its `.code` with an
`ErrorCode` member. The enum's string `.value` is suitable for logging.
`.offset` is a zero-based byte position for CBOR reader failures and may
be `None` for semantic failures. Message wording is diagnostic.

| Category | ErrorCode members |
|---|---|
| CBOR | `CBOR`, `TRUNCATED`, `TRAILING`, `UTF8`, `DUPLICATE_KEY`, `NON_DETERMINISTIC` |
| Limits | `CONFIG`, `INPUT`, `DEPTH`, `ITEMS`, `STRING`, `ARRAY`, `MAP`, `BIGNUM` |
| Numbers | `NUMBER`, `MANTISSA`, `EXPONENT` |
| Measurements | `READING`, `UNIT`, `PREFIX`, `UNCERTAINTY`, `TEXT` |
| Documents | `JSON`, `JSON_LIMIT` |

```python
from metrological_cbor import ErrorCode, Rejected, decode

try:
    decode(bytes.fromhex("8201"))
except Rejected as exc:
    assert exc.code == ErrorCode.TRUNCATED
    assert exc.offset == 2
else:
    raise AssertionError("Expected a second array element")
```
