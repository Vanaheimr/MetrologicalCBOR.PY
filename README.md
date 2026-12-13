# MetrologicalCBOR.PY

[![CI](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/ci.yml)
[![Nightly](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/nightly.yml/badge.svg?branch=master)](https://github.com/Vanaheimr/MetrologicalCBOR.PY/actions/workflows/nightly.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![License Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

Independent Python implementation of Metrological CBOR (tag 44252) for the
measurement and JSON profiles of [MCBORConformanceTests](https://github.com/Vanaheimr/MCBORConformanceTests).
Requires Python 3.10 or later and uses only the standard library.
The bounded CBOR subset covers the supported profiles. COSE and X.509 are out of scope.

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
