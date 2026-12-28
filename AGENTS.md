# Working on MetrologicalCBOR.PY

This library implements the measurement and JSON profiles of Metrological CBOR
(tag 44252) with the Python standard library alone. The
[specification](https://github.com/OpenChargingTechnology/Whitepapers/tree/master/MetrologicalCBOR)
decides what is correct. Use English for code, comments, documentation and
commit messages.

## Find the right module

| Area | Modules in `metrological_cbor/` |
| --- | --- |
| CBOR reader and writer with limits | `cbor.py` |
| Values, units and uncertainty | `model.py`, `units.py`, `registry.py` |
| Text form of a reading | `reading.py` |
| Documents and JSON | `document.py` (typed tree), `documents.py` (exact text conversion) |
| Error codes | `errors.py` |
| Adapter for the conformance suite | `runner.py` |

`__init__.py` defines the public API. Signatures and certificates belong in
[COSE.PY](https://github.com/Vanaheimr/COSE.PY).

## Rules to keep

- No dependency at run time. `hypothesis`, `coverage` and `mypy` are for
  development only.
- Never change a reading. `5` and `5.0` are different values on the wire,
  absent uncertainty is not zero uncertainty, and nothing is rounded silently.
  Use `Decimal` and `int`. A `float` must not come between CBOR, text and JSON.
- `cbor.py` is a subset on purpose. It refuses indefinite lengths, longer than
  necessary heads and duplicate keys.
- Invalid input raises `Rejected` with an `ErrorCode`. Codes are part of the
  API. Do not rename one, and pick the code that names the real cause.
- Keep every limit of the decoder and test it at the boundary and one beyond it.
- Model objects are immutable. Private units belong to one `UnitRegistry` and
  are never registered globally.
- `runner.py` records what the library does. It must not read the expected
  results in the vector files.

## Build and test

You need Python 3.10 or newer.

```sh
python -m pip install -e ".[test]" build mypy
python -m unittest discover -s tests -v
python -m unittest discover -s properties
python -m unittest discover -s checks -p test_development.py -v
python -m mypy metrological_cbor
```

- Run one file with `python -m unittest discover -s tests -p test_model.py -v`.
- `tests/` also runs against the installed wheel, so it must not import other
  files of the checkout. Tests that need them belong in `checks/`.
  `test_development.py` there runs the examples of the README and `docs/api.md`.
- `checks/test_annex.py` runs the vectors of the specification. Set
  `MCBOR_VECTORS` to its `MetrologicalCBOR/test-vectors` folder first.
- Coverage must stay at 85% or more. The commands are in the
  [README](README.md#building-and-testing).
- Run `python -m benchmarks --quick` if you change the codec.
- Do not edit or commit `dist/`, `coverage.xml` or `*.egg-info`.

## Prepare the change

- Add a test that fails without the change, with the expected bytes written out
  and not computed by the encoder under test.
- [MCBORConformanceTests](https://github.com/Vanaheimr/MCBORConformanceTests)
  compares this library with those in C#, TypeScript and Rust. Run it for
  changes to encoding, text, JSON or limits.
- Update [docs/api.md](docs/api.md) and the examples in [README.md](README.md)
  if they are affected.
- The version is in `metrological_cbor/_version.py`. Leave it to the maintainer.
- State which checks you ran and which you left out.
