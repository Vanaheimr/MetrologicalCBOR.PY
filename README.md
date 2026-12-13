# MetrologicalCBOR.PY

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

Licensed under Apache-2.0. The implementation and tests originated in
`runners/python` in MCBORConformanceTests.
