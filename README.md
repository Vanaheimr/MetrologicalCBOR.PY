# MetrologicalCBOR.PY

[![CI](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/ci.yml)
[![Nightly](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/nightly.yml/badge.svg?branch=master)](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/nightly.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![License Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

Independent Python implementation of Metrological CBOR (tag 44252) for the
measurement and JSON profiles of [MCBORConformanceTests](https://github.com/Vanaheimr/MCBORConformanceTests).
Requires Python 3.10 or later and uses only the standard library.
The bounded CBOR subset covers the supported profiles. COSE and X.509 are out of scope.

## Working with measurements

```python
from decimal import Decimal
from metrological_cbor import Measurement, Prefix, Uncertainty, Unit

energy = Measurement(Decimal("1.10"), Unit.WattHour, Prefix.Kilo)
assert str(energy) == "1.10 kWh"
assert energy.to_cbor().hex() == "d9acdc83c48221186e0203"
assert Measurement.from_cbor(energy.to_cbor()) == energy
assert Measurement.parse("1.1 kWh") != energy

voltage = Measurement(Decimal("230.00"), Unit.Volt,
                      uncertainty=Uncertainty(Decimal("0.12"), coverage_factor=2))
assert voltage.to_json() == '"(230.00 ±0.12) V, k=2"'
assert Measurement.from_json(voltage.to_json()) == voltage
```

Construct a `Decimal` from the original text to keep its resolution.
The model accepts integers and finite decimals, rejects floats and booleans,
and preserves fractional zeros independently of the active decimal context.
Nonnegative exponents become integers. CBOR does not retain the sign of zero.
Equality compares the representation, including scale and uncertainty.

```python
from fractions import Fraction
from metrological_cbor import UnitFactor

toughness = Measurement(Decimal("12.30"),
                        (UnitFactor(Unit.Pascal), UnitFactor(Unit.Meter, Fraction(1, 2))))
assert str(toughness) == "12.30 Pa·m^1/2"
```

## Decoding and diagnostics

```python
from metrological_cbor import DecodeLimits, ErrorCode, Rejected

try:
    Measurement.from_cbor(energy.to_cbor(), limits=DecodeLimits(max_input_bytes=8))
except Rejected as error:
    assert error.code == ErrorCode.INPUT
    assert error.offset == 0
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
from metrological_cbor import decode, encode, parse, render

data = encode(parse("5 A"))
assert data.hex() == "d9acdc820504"
assert render(decode(data)) == "5 A"
```

Run the standalone tests from the repository root.

```sh
python -m unittest discover -s tests
```

The protocol v1 runner accepts an output path followed by one or more
vector files. The conformance suite judges the resulting observations.

```sh
python -m metrological_cbor.runner --protocol 1 results.json path/to/values.json
```

## Continuous integration

CI runs on pushes to `master`, pull requests and manual dispatch. Linux runs
Python 3.10 through 3.14. Windows and macOS run Python 3.14. The Linux 3.14
job also checks the CLI against the [pinned specification annex](https://github.com/OpenChargingTechnology/Whitepapers/tree/3045decf2ac8b00ec82d073d0498c5e8b9a0686e/MetrologicalCBOR/test-vectors).

Nightly runs at 03:37 UTC and on manual dispatch. It tests the latest stable
Python on all three platforms against the current annex on `master` and
generates 5,000 readings to check CBOR, text and JSON round trips.
To reproduce a run, use the same specification revision and set
`MCBOR_SEED` to the GitHub Actions run ID.

```sh
export MCBOR_VECTORS=/path/to/Whitepapers/MetrologicalCBOR/test-vectors
export MCBOR_SEED=44252
python -m unittest discover -s checks -v
```

Licensed under Apache-2.0. The implementation and tests originated in
`runners/python` in MCBORConformanceTests.
