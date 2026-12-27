# Metrological CBOR implementation comparison

This review covers the Python measurement and JSON profiles. It compares
the [tag specification](https://github.com/OpenChargingTechnology/Whitepapers/blob/3045decf2ac8b00ec82d073d0498c5e8b9a0686e/MetrologicalCBOR/README.md)
and [text mapping](https://github.com/OpenChargingTechnology/Whitepapers/blob/3045decf2ac8b00ec82d073d0498c5e8b9a0686e/MetrologicalCBOR/metrological-text.md)
with the TypeScript 0.13.0 development checkout at `458007c` and
[Styx](https://github.com/Vanaheimr/Styx/tree/a6be9f36/Styx/Illias/Metrology)
at `a6be9f36`. Commit IDs refer to the checkouts used in MCBORConformanceTests.
The C# code has since moved from Styx to
[MetrologicalCBOR.NET](https://github.com/Vanaheimr/MetrologicalCBOR.NET).
The comparison does not cover
[MetrologicalCBOR.RS](https://github.com/Vanaheimr/MetrologicalCBOR.RS), which was added later.

## Findings by requirement

| Area | Python | TypeScript | Styx |
|---|---|---|---|
| §3.1 values | `Measurement.value` stores a finite Decimal. Integers and tag 4 preserve resolution up to 1,000 digits and 10,000 decimal places. | `DecimalNumber` uses bigint and an exponent with the same model bounds. | `MetrologicalValue` uses System.Decimal. Its coefficient and scale have a smaller range. |
| §3.2 and §4 units | All 50 standard IDs, aliases, ordered products and exact rational powers via `UnitFactor`. Invalid wire fractions are rejected before Fraction construction. | Named units and products, including a configurable UnitRegistry. | UnitOfMeasure and UnitExpression, with integer bounds on powers. |
| §3.3 prefixes | 25 exponents, including zero. The encoder omits zero unless the uncertainty slot follows. It never rescales a Celsius reading. | Typed prefixes and quantity comparisons. | SIPrefix, ConvertTo, TryToBaseUnit and EquivalentTo. |
| §3.4 uncertainty | Bare and map forms, all five fields and distributions, range checks, reported magnitude retained. | Uncertainty model and helpers including standardUncertainty. | MeasurementUncertainty and conversion from standard deviations. |
| Text §2 and JSON §3 | Parse, format and convert documents. Typed measurement JSON is a string. Generic conversion can disable recognition of readings. | Text formatting including ASCII output and JSON text conversion. | Text parse/format, CBOR serialization and a separate object JSON API. |
| Resource bounds | Configurable depth, item count, array length, map size, string bytes, CBOR bignum bytes and total input bytes. | DecodeLimits covers the first six bounds. | CBORReaderOptions controls depth, duplicates, UTF-8, determinism and preferred bignums. |
| Diagnostics | Rejected remains a ValueError. ErrorCode identifies a category. The CBOR reader records byte positions. | McborError codes with additional context. | Throwing methods and TryParse variants. |

## Boundaries and deliberate differences

- Preserve the original bytes for signed data. Numeric IDs replace symbolic aliases on re-encoding.
  The text mapping omits a coverage factor equal to one, including `1.00`.
  The TypeScript checkout reviewed above used to print the explicit factor.
  The shared coverage-factor tests now require the short text in all four
  languages, and all four preserve explicit unity in typed CBOR.
- Equality compares representations. Python supports private registries and
  explicit SI prefix changes except for Celsius. Dimensional equivalence,
  calculation of standard uncertainty and an ASCII formatter remain separate
  work. Python accepts a maximum of nine significant digits in
  the text parser's unit exponent components.
- The CBOR subset always rejects indefinite lengths, nonpreferred heads,
  nonpreferred bignums and duplicate keys. Map keys must be integers or text.
  Deterministic mode additionally checks map order and preferred floats.
  Raising the reader's bignum limit does not raise the writer's 416-byte cap
  or the measurement model's 1,000-digit limit.
- JSON structure checks follow standard library parsing. Set an input byte
  limit before parsing untrusted documents. Deeply nested inputs remain subject
  to interpreter recursion limits. Whole-document conversions are in memory.
- COSE, X.509, streaming and arbitrary CBOR tags are outside this comparison.

## Evidence and regression checks

The pinned annex contains 36 valid readings, 64 invalid or survey cases,
39 documents and 17 JSON inputs. `checks/test_annex.py` compares the CLI
against expected outputs and checks the typed API on valid readings and
normative refusals. Survey observations are informational. The nightly
generator adds 5,000 deterministic cases per seed. The parent suite compares
all four implementations on the measurement and JSON profiles.

Run these from the Python checkout with the pinned Whitepapers checkout
beside it. The standalone tests need no sibling repository.

```sh
python -m unittest discover -s tests -v
MCBOR_VECTORS=../specification/MetrologicalCBOR/test-vectors python -m unittest discover -s checks -v
```

Passing these cases establishes agreement on the exercised inputs. It does
not establish full grammar coverage or interchangeability outside the
common numeric range.
