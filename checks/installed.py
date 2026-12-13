"""Run with python -I after installing the wheel in a clean virtual environment."""
from importlib.metadata import distribution
from importlib.resources import files
from pathlib import Path
import sys

from metrological_cbor import Document, Measurement, UnitRegistry
from metrological_cbor.runner import record

package = distribution("metrological-cbor")
assert record([])["version"] == package.version
assert package.locate_file("").resolve().is_relative_to(Path(sys.prefix).resolve())
assert files("metrological_cbor").joinpath("py.typed").is_file()
assert all("extra ==" in dep for dep in package.requires or [])
registry = UnitRegistry().register(40000, "pulse")
doc = Document.from_json('{"total":"1.00 kpulse"}', registry=registry)
received = Document.from_cbor(doc.to_cbor(), registry=registry)
assert received.data["total"] == Measurement.parse("1.00 kpulse", registry=registry)
print(f"Verified metrological-cbor {package.version} in {sys.prefix}")
