# Metrological CBOR for Python

[![CI](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/ci.yml/badge.svg?branch=master&event=push)](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/ci.yml?query=branch%3Amaster+event%3Apush)
[![Nightly](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/nightly.yml/badge.svg?branch=master&event=schedule)](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/nightly.yml?query=branch%3Amaster+event%3Aschedule)
[![Conformance CI](https://github.com/Vanaheimr/MCBORConformanceTests/actions/workflows/ci.yml/badge.svg?branch=master&event=push)](https://github.com/Vanaheimr/MCBORConformanceTests/actions/workflows/ci.yml?query=branch%3Amaster+event%3Apush)

Independent Python implementation of Metrological CBOR (tag 44252) for the
measurement and JSON profiles of [MCBORConformanceTests](https://github.com/Vanaheimr/MCBORConformanceTests).
Requires Python 3.10 or later and uses only the standard library.
The bounded CBOR subset covers the supported profiles. COSE and X.509 are out of scope.

The [Metrological CBOR specification](https://github.com/OpenChargingTechnology/Whitepapers/tree/master/MetrologicalCBOR) defines the shared test vectors.
The suite compares this package with [MetrologicalCBOR.NET](https://github.com/Vanaheimr/MetrologicalCBOR.NET) (C#),
[MetrologicalCBOR.TS](https://github.com/Vanaheimr/MetrologicalCBOR.TS) and
[MetrologicalCBOR.RS](https://github.com/Vanaheimr/MetrologicalCBOR.RS) for measurements and JSON.
[COSE.PY](https://github.com/Vanaheimr/COSE.PY) covers signed messages in Python.
Both projects ship the same private RFC 8949 reader and writer. The measurement
profile keeps its own map, preferred encoding, decimal and diagnostic rules.

[Quick start](#quick-start) · [API reference](docs/api.md) ·
[Metering documents](#metering-documents) · [Diagnostics](#decoding-and-diagnostics) ·
[Benchmarks](#runtime-and-memory-benchmarks) · [Testing](#building-and-testing)

## Choosing an API

| What you have | What to call | What you get |
|---|---|---|
| Plain measurement text such as `1.10 kWh` | `Measurement.parse(text)` | An immutable reading with its original decimal scale |
| One reading as a quoted JSON string | `Measurement.from_json(text)` | A validated reading |
| A nested JSON record | `Document.from_json(text)` | An editable tree at `.data` with typed readings |
| JSON that just needs encoding | `from_json(text)` | CBOR bytes without a typed document |
| A single binary reading | `Measurement.from_cbor(data)` | A validated tag 44252 reading |
| A binary record | `Document.from_cbor(data)` | A document with nested readings and decimals |
| CBOR fields to inspect | `decode(data)` | Wire values including `Tag` objects |

Use the [complete API reference](docs/api.md) for arguments, return types,
registry rules, error codes and the differences between typed and wire values.
The [implementation comparison](docs/compatibility.md) describes the common
range for interoperation with TypeScript and C#.

## Quick start

Install from a checkout in a virtual environment. Each Python example below
includes its own imports and data. The wheel includes a PEP 561 `py.typed` marker.

```sh
git clone https://github.com/Vanaheimr/MetrologicalCBOR.PY.git
cd MetrologicalCBOR.PY
python -m pip install .
```

To build a wheel for another machine, see [Building and testing](#building-and-testing).
After installation, run the examples from outside the checkout to exercise
the installed package. The library imports as `metrological_cbor`.

### Read a meter value and send it as CBOR

```python
from metrological_cbor import Measurement, Prefix, Unit

energy = Measurement.parse("1.10 kWh")
assert energy.unit is Unit.WattHour
assert energy.prefix is Prefix.Kilo

payload = energy.to_cbor()
assert payload.hex() == "d9acdc83c48221186e0203"
received = Measurement.from_cbor(payload)
assert str(received) == "1.10 kWh"
assert received == energy
```

### Keep the resolution of a decimal reading

Both readings below have the same numerical value. The meter reported one
to hundredths of a kWh and the other to tenths.

```python
from decimal import Decimal
from metrological_cbor import Measurement, Prefix, Unit

energy = Measurement(Decimal("1.10"), Unit.WattHour, Prefix.Kilo)
coarser = Measurement.parse("1.1 kWh")
assert energy.value == coarser.value
assert energy != coarser
assert energy.to_cbor() != coarser.to_cbor()
```

Construct a `Decimal` from the original text to keep its resolution.
The model accepts integers and finite decimals, rejects floats and booleans,
and preserves fractional zeros independently of the active decimal context.
Nonnegative exponents become integers. CBOR does not retain the sign of zero.
Equality compares the representation, including scale and uncertainty.

### Record uncertainty from a calibration certificate

Keep the reported magnitude and coverage factor together. The remaining
fields are optional. A single measurement becomes a JSON string.

```python
from decimal import Decimal
from metrological_cbor import Distribution, Measurement, Uncertainty, Unit

voltage = Measurement(
    value=Decimal("230.00"),
    unit=Unit.Volt,
    uncertainty=Uncertainty(
        magnitude=Decimal("0.12"),
        coverage_factor=2,
        coverage_probability=Decimal("0.95"),
        distribution=Distribution.Normal,
        degrees_of_freedom=45,
    ),
)
assert str(voltage) == "(230.00 ±0.12) V, k=2, p=0.95, dist=normal, ν=45"
assert Measurement.from_json(voltage.to_json()) == voltage
assert Measurement.from_cbor(voltage.to_cbor()) == voltage
```

### Normalize instrument text

The parser recognizes scientific notation, ASCII aliases and superscripts.
Use `str()` for the canonical spelling. Include a space between the number
and its unit.

```python
from metrological_cbor import Measurement

assert str(Measurement.parse("5.0e-3 A")) == "0.0050 A"
assert str(Measurement.parse("3 μOhm")) == "3 µΩ"
assert str(Measurement.parse("9.81 m*s⁻²")) == "9.81 m·s^-2"
assert str(Measurement.parse("(12 +-0.10) V, nu=5, dist=t")) == "(12 ±0.10) V, dist=student-t, ν=5"
```

### Build a compound unit with a fractional power

Fracture toughness is often expressed in pascals times the square root
of a meter. Use a `Fraction` for the exponent to keep it exact.

```python
from decimal import Decimal
from fractions import Fraction
from metrological_cbor import Measurement, Unit, UnitFactor

unit = (UnitFactor(Unit.Pascal), UnitFactor(Unit.Meter, Fraction(1, 2)))
toughness = Measurement(Decimal("12.30"), unit)
assert str(toughness) == "12.30 Pa·m^1/2"
assert Measurement.parse(str(toughness)) == toughness
```

### Change an SI prefix explicitly

```python
from metrological_cbor import Measurement, Prefix

reading = Measurement.parse("(1.230 ±0.010) kWh, k=2")
base = reading.to_prefix(Prefix.None_)
assert base.to_text() == "(1230 ±10) Wh, k=2"
assert base.to_prefix(Prefix.Kilo) == reading
```

The value and uncertainty magnitude move together. The coverage factor stays
unchanged. Integer encoding cannot express resolution coarser than one unit,
so keep the original reading when its displayed scale matters. Prefix changes
on Celsius are rejected to avoid confusing temperatures with differences.

### Register a private unit for one application

The standard registry contains 50 units. Private IDs range from 32768 to
65535. Both ends of the connection must agree on their meaning. Only the ID
travels in the encoded measurement.

```python
from metrological_cbor import Measurement, STANDARD_REGISTRY

units = STANDARD_REGISTRY.register(40000, "pulse", aliases=("pulses",))
assert len(STANDARD_REGISTRY) == 50
assert units.by_id(40000) == units.by_symbol("pulses")
reading = Measurement.parse("1.20 kpulses", registry=units)
assert str(reading) == "1.20 kpulse"
assert Measurement.from_cbor(reading.to_cbor(), registry=units) == reading
```

Each registration returns a new registry. Duplicate IDs, symbols and aliases
are rejected. An exact unit spelling takes precedence over a prefix split.
If a new symbol would make a prefixed reading ambiguous, the formatter
writes an explicit power of ten.

## Metering documents

### Edit a nested record in Python

`Document.data` exposes a mutable tree. Recognized readings become
`Measurement` objects. Decimal fractions within the model bounds become
`Decimal` values. Set `auto=False` on JSON input to leave all strings alone.

```python
from decimal import Decimal
from metrological_cbor import Document, Measurement, UnitRegistry

units = UnitRegistry().register(40000, "pulse")
record = Document.from_json('{"counts":["12 pulse"],"price":0.30}', registry=units)
assert record.data["price"].as_tuple() == Decimal("0.30").as_tuple()
record.data["counts"].append(Measurement.parse("15 pulse", registry=units))
received = Document.from_cbor(record.to_cbor(), registry=units)
assert received.data["counts"][1].value == 15
assert received.to_json() == '{"price":0.30,"counts":["12 pulse","15 pulse"]}'
```

You can also build a document directly.

```python
from metrological_cbor import Document, Measurement

session = Document({"label": "5 A", "current": Measurement.parse("16.0 A")})
received = Document.from_cbor(session.to_cbor())
assert received.data["label"] == "5 A"
assert received.data["current"].to_text() == "16.0 A"
```

### Convert an entire JSON record

The module-level `from_json()` returns CBOR bytes. By default it recognizes
measurement strings in values, including inside arrays. Object keys and
ordinary strings stay text. Decode the bytes before calling `to_json()`.

`to_json`, `Document.to_json` and `Measurement.to_json` accept the keyword
`max_output_length`. It defaults to 67,108,864 UTF-16 code units for the entire
JSON text, including escapes and punctuation. Exceeding it raises `Rejected`
with `ErrorCode.JSON_LIMIT`. Zero permits no output.

```python
import json
from metrological_cbor import Measurement, decode, from_json, to_json

source = (
    '{"meter":"DE-01","energy":"1.10 kWh",'
    '"voltage":"(230.00 ±0.12) V, k=2","power":"11.0 kW"}'
)
payload = from_json(source)
record = decode(payload, deterministic=True)
assert record["meter"] == "DE-01"
assert record["energy"].number == 44252
assert Measurement.from_tag(record["power"]) == Measurement.parse("11.0 kW")
assert json.loads(to_json(record)) == json.loads(source)
assert len(source.encode("utf-8")) == 90
assert len(payload) == 76
```

CBOR map ordering may change the order of JSON fields. The comparison above
checks the contents. The byte counts apply to this particular record.

### Keep identifiers that look like measurements as text

If a charger labels a connector `5 A`, automatic recognition would interpret
the label as a current. Disable it for the document and tag only the fields
whose meaning you know.

```python
from metrological_cbor import Measurement, decode, encode, from_json

source = '{"label":"5 A","current":"16.0 A"}'
record = decode(from_json(source, auto=False))
record["current"] = Measurement.parse(record["current"]).to_tag()
received = decode(encode(record))
assert received["label"] == "5 A"
assert Measurement.from_tag(received["current"]).value == 16
```

### Calculate the energy delivered during a charging session

This example assumes two consecutive readings from the same cumulative
register with no reset or rollover. Check the units and prefixes before
subtracting. If needed, use `to_prefix` to select a common scale first.

```python
from decimal import Decimal
from metrological_cbor import Measurement, Prefix, Unit, decode, from_json

payload = from_json('{"meter":"DE-01","readings":["1200.00 kWh","1218.35 kWh"]}')
record = decode(payload)
start, end = [Measurement.from_tag(item) for item in record["readings"]]
if not (start.unit == end.unit == Unit.WattHour and start.prefix == end.prefix == Prefix.Kilo):
    raise ValueError("Both meter readings must be in kWh")
if end.value < start.value:
    raise ValueError("The cumulative meter reading decreased")

delivered = Measurement(end.value - start.value, start.unit, start.prefix)
assert delivered.value == Decimal("18.35")
assert str(delivered) == "18.35 kWh"
```

## Decoding and diagnostics

### Reject an invalid measurement

When a field must contain a reading, parse it explicitly. Automatic document
conversion leaves unrecognized strings untouched.

```python
from metrological_cbor import ErrorCode, Measurement, Rejected

try:
    Measurement.parse("5.0mA")
except Rejected as error:
    assert error.code == ErrorCode.TEXT
else:
    raise AssertionError("Expected a missing separator to be rejected")

assert str(Measurement.parse("5.0 mA")) == "5.0 mA"
```

### Set a byte budget before decoding

```python
from metrological_cbor import DecodeLimits, ErrorCode, Measurement, Rejected

payload = Measurement.parse("1.10 kWh").to_cbor()
limits = DecodeLimits(max_input_bytes=8, max_depth=16, max_items=100)
try:
    Measurement.from_cbor(payload, limits=limits)
except Rejected as error:
    assert error.code == ErrorCode.INPUT
    assert error.offset == 0
else:
    raise AssertionError("Expected the 11-byte payload to exceed the budget")
```

`Measurement.from_cbor` checks deterministic encoding by default.
`decode` keeps its original default of `deterministic=False`.
Both accept `limits=`. Use `Rejected.code` for branching and `str(error)`
for diagnostics. `offset` is a zero-based byte position for CBOR reader
errors and otherwise may be `None`.

| Limit | Inclusive default |
|---|---:|
| `max_input_bytes` | None |
| `max_depth` | 64, root at 0 |
| `max_items` | 1,000,000 including the root and map keys |
| `max_string_bytes` | 16,777,216 per byte or UTF-8 string |
| `max_array_items` | 1,000,000 per array |
| `max_map_pairs` | 1,000,000 per map |
| `max_bignum_bytes` | 416 per CBOR bignum |

`from_json` and `Measurement.from_json` also accept `limits=`. Set
`max_input_bytes` to cap input before the standard JSON parser runs.
Structural limits apply to its parsed tree. The bignum limit is CBOR-only.

See the [implementation comparison](docs/compatibility.md) for scope and known differences.

## Low-level API

Use `Measurement.from_tag` and `measurement.to_tag()` to cross between the
typed model and the original API. Generic `decode` returns the wire model,
including tag 4 for decimal fractions. Generic `encode` accepts `Decimal`.

```python
from metrological_cbor import Measurement, Tag, decode, encode, parse, render

data = encode(parse("5 A"))
assert data.hex() == "d9acdc820504"
tag = decode(data)
assert tag == Tag(44252, [5, 4])  # Unit ID 4 represents amperes.
assert render(tag) == "5 A"
assert Measurement.from_tag(tag).to_tag() == tag
```

### Understand a measurement on the wire

The eleven bytes of `1.10 kWh` separate the displayed number from its unit
and prefix. The decimal exponent records two decimal places. The prefix
exponent applies to the whole quantity.

| Bytes | Meaning |
|---|---|
| `d9 ac dc` | Metrological CBOR tag 44252 |
| `83` | Three fields follow |
| `c4 82 21 18 6e` | Decimal tag 4 with exponent −2 and mantissa 110 |
| `02` | Unit ID 2, watt-hour |
| `03` | SI exponent 3, kilo |

```python
from metrological_cbor import Tag, decode, render

data = bytes.fromhex("d9acdc83c48221186e0203")
reading = decode(data, deterministic=True)
assert reading == Tag(44252, [Tag(4, [-2, 110]), 2, 3])
assert render(reading) == "1.10 kWh"
```

Keep the original bytes if they are covered by a signature. A symbolic unit
can become a numeric ID when converted through the measurement model.

## Runtime and memory benchmarks

Run these commands from the repository root with Python 3.10 or later.
The benchmark suite uses only the standard library.

```sh
python -m benchmarks --quick
python -m benchmarks
python -m benchmarks --output-dir local-results
```

The short run covers 20 operations. The full run adds JSON conversion in
both directions for arrays of 100,000 readings. The default output directory
is `benchmarks/results/`. Open `quick.md` or `full.md` for the table and
`quick.json` or `full.json` for raw samples and environment metadata.

### What the suite measures

| Case | Work per call |
|---|---|
| `energy`, `uncertainty`, `product`, `bignum` | Encode, decode, parse or format one reading. Cases include a GUM statement, a fractional power and a 1,000-digit mantissa. |
| `json/encode/N` | Convert a compact JSON array of N measurement strings to CBOR with automatic recognition. |
| `json/decode/N` | Decode CBOR and render the array as JSON text. |
| `document/encode/1000` | Encode an already constructed typed document. |
| `document/decode/1000` | Decode into a typed document with 1,000 measurements and deterministic checks. |

Each operation runs once for validation and warm-up. The full run times
seven batches with `perf_counter_ns`. A batch contains 1,000 single-reading
calls, 100 bignum calls or one document call. The short run uses three
batches with at most ten calls each. Median and nearest-rank P95 refer to
the mean time per call in each batch. With seven batches P95 is the slowest
batch average. Throughput divides the reading count by the median time.

A separate call runs under `tracemalloc` after garbage collection. **Live
bytes** include the result still held at the end of the call. **Peak bytes**
include temporary allocations during that call. Neither metric includes
prebuilt inputs or measures total process RSS. Compare runs using the same
Python build and hardware under similar load. Timing is informational.

### Example measurements

The following local run used CPython 3.14.5 on Windows 11 x64. These numbers
illustrate the size of the workloads and vary with the environment.

| Operation | CBOR bytes | Median per call | Readings/s | Peak traced memory |
|---|---:|---:|---:|---:|
| Encode one energy reading | 14 | 0.019 ms | 52,463 | 1.67 KiB |
| JSON → CBOR, 1,000 readings | 12,687 | 52.66 ms | 18,989 | 547 KiB |
| CBOR → JSON, 1,000 readings | 12,687 | 43.12 ms | 23,190 | 492 KiB |
| JSON → CBOR, 100,000 readings | 1,398,689 | 4.14 s | 24,129 | 53.12 MiB |
| CBOR → JSON, 100,000 readings | 1,398,689 | 2.86 s | 34,953 | 47.86 MiB |

## Building and testing

Install the optional test tools, run the generated properties and collect
branch coverage. The default installation has no third-party dependencies.

```sh
python -m pip install '.[test]' build mypy
python -m mypy metrological_cbor
python -m coverage run -m unittest discover -s tests
python -m coverage run --append -m unittest discover -s properties
python -m coverage report
python -m unittest discover -s checks -p test_development.py -v
python -m build
```

The build produces a source distribution and a wheel in `dist/`. CI tests
the wheel in a separate environment, checks the installed
`mcbor-conformance` command and stores both distributions and the coverage
report as a workflow artifact. The coverage threshold is 85%.

## Tests and conformance runner

Run the standalone tests from the repository root.

```sh
python -m unittest discover -s tests
```

The protocol v1 runner accepts an output path followed by one or more
vector files. The conformance suite judges the resulting observations.

```sh
python -m metrological_cbor.runner --protocol 1 results.json path/to/values.json
```

The recording distinguishes the package `version` from the Python `runtime`
and the runner's `protocolVersion`. The package and the runner read the
same version from `metrological_cbor/_version.py`.

## Continuous integration

CI runs on pushes to `master`, pull requests and manual dispatch. Linux runs
Python 3.10 through 3.14. Windows and macOS run Python 3.14. The Linux 3.14
job also checks the CLI against the [pinned specification annex](https://github.com/OpenChargingTechnology/Whitepapers/tree/3045decf2ac8b00ec82d073d0498c5e8b9a0686e/MetrologicalCBOR/test-vectors).
The package job checks public API coverage in the reference, runs the
Python examples independently and uploads the short benchmark reports.

Nightly runs at 03:37 UTC and on manual dispatch. It tests the latest stable
Python on all three platforms against the current annex on `master` and
generates 5,000 readings to check CBOR, text and JSON round trips.
The Linux job also publishes the full benchmark table in the run summary
and the two reports in the `python-benchmarks` artifact.

In both workflows macOS is a run of its own, with its own run ID. If GitHub has
no macOS runner free, it is skipped with a warning. A failure on macOS still
fails the workflow.

To reproduce a run, use the same specification revision and set
`MCBOR_SEED` to the GitHub Actions run ID.

```sh
export MCBOR_VECTORS=/path/to/Whitepapers/MetrologicalCBOR/test-vectors
export MCBOR_SEED=44252
python -m unittest discover -s checks -v
```

Licensed under Apache-2.0. The implementation and tests originated in
`runners/python` in MCBORConformanceTests.
