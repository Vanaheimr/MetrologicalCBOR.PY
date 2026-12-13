"""Time the public API and measure Python allocations in separate passes."""
import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import gc
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import time
import tracemalloc
from typing import Callable, Iterator

from metrological_cbor import Document, Measurement, decode, from_json, to_json


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = {
    "energy": "1234.50 kWh",
    "uncertainty": "(230.00 ±0.12) V, k=2, p=0.95, dist=normal, ν=45",
    "product": "4.5 nV·Hz^-1/2",
    "bignum": "9" * 1000 + " A",
}


@dataclass(frozen=True)
class Case:
    name: str
    count: int
    wire_bytes: int
    iterations: int
    operation: Callable[[], object]
    expected: object


def workloads(sizes: tuple[int, ...]) -> Iterator[Case]:
    for name, text in EXAMPLES.items():
        value = Measurement.parse(text)
        wire = value.to_cbor()
        batch = 100 if name == "bignum" else 1000
        yield Case(name + "/encode", 1, len(wire), batch, value.to_cbor, wire)
        yield Case(name + "/decode", 1, len(wire), batch, lambda b=wire: Measurement.from_cbor(b), value)
        yield Case(name + "/parse", 1, len(wire), batch, lambda s=text: Measurement.parse(s), value)
        yield Case(name + "/format", 1, len(wire), batch, value.to_text, text)

    for count in sizes:
        text = json.dumps([f"{i}.10 kWh" for i in range(count)], separators=(",", ":"))
        wire = from_json(text)
        yield Case(f"json/encode/{count}", count, len(wire), 1, lambda s=text: from_json(s), wire)
        yield Case(f"json/decode/{count}", count, len(wire), 1, lambda b=wire: to_json(decode(b)), text)
        if count == 1000:
            doc = Document.from_json(text)
            yield Case("document/encode/1000", count, len(wire), 1, doc.to_cbor, wire)
            yield Case("document/decode/1000", count, len(wire), 1,
                       lambda b=wire: Document.from_cbor(b), doc)


def summarize(samples_ms: list[float], count: int) -> dict:
    if count <= 0 or not samples_ms or any(not math.isfinite(t) or t <= 0 for t in samples_ms):
        raise ValueError("expected positive sample durations and reading count")
    median = statistics.median(samples_ms)
    return {
        "median_ms": median,
        "p95_ms": sorted(samples_ms)[math.ceil(0.95 * len(samples_ms)) - 1],
        "readings_per_second": round(1000 * count / median, 2),
    }


def measure(case: Case, *, quick: bool) -> dict:
    if tracemalloc.is_tracing():
        raise RuntimeError("Run without external tracemalloc tracing for independent timings")
    iterations = min(10, case.iterations) if quick else case.iterations
    operation = case.operation
    if operation() != case.expected:
        raise ValueError(f"{case.name} failed validation")

    samples = []
    for _ in range(3 if quick else 7):
        start = time.perf_counter_ns()
        for _ in range(iterations):
            operation()
        samples.append((time.perf_counter_ns() - start) / iterations / 1e6)

    # Fixtures predate tracing. Keep the result alive through the snapshot.
    gc.collect()
    tracemalloc.start(1)
    try:
        result = operation()
        live, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if result != case.expected:
        raise ValueError(f"{case.name} failed memory pass validation")
    return {
        "name": case.name, "count": case.count, "wire_bytes": case.wire_bytes,
        "iterations": iterations, "samples_ms": samples, **summarize(samples, case.count),
        "live_bytes": live, "peak_bytes": peak,
    }


def source_digest() -> str:
    digest = hashlib.sha256()
    for folder in ("metrological_cbor", "benchmarks"):
        for path in sorted((ROOT / folder).glob("*.py")):
            digest.update(path.relative_to(ROOT).as_posix().encode())
            digest.update(path.read_text(encoding="utf-8").encode())
    return digest.hexdigest()


def markdown(report: dict) -> str:
    lines = [
        f"# Metrological CBOR benchmarks ({report['mode']})", "",
        f"{report['python']} on {report['platform']} · {report['timestamp']}", "",
        "| Operation | CBOR bytes | Median ms | P95 ms | Readings/s | Live bytes | Peak bytes |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in report["rows"]:
        lines.append("| {name} | {wire_bytes} | {median_ms:.6f} | {p95_ms:.6f} | "
                     "{readings_per_second:,.2f} | {live_bytes:,} | {peak_bytes:,} |".format(**row))
    lines += ["", "Times are per call. Memory figures cover traced Python allocations during "
              "a separate call, including its result. Inputs were prepared before tracing.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="Short batches, omit 100,000 readings")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "benchmarks" / "results")
    args = parser.parse_args()
    mode = "quick" if args.quick else "full"
    report = {
        "schema": 1, "mode": mode, "timestamp": datetime.now(timezone.utc).isoformat(),
        "python": f"{platform.python_implementation()} {platform.python_version()}",
        "platform": platform.platform(), "machine": platform.machine(), "cpu": platform.processor(),
        "source_sha256": source_digest(), "rows": [],
    }
    for case in workloads((1000,) if args.quick else (1000, 100000)):
        row = measure(case, quick=args.quick)
        report["rows"].append(row)
        print(f"{case.name:28s} {row['median_ms']:12.6f} ms  {row['peak_bytes']:12,d} peak bytes",
              flush=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    base = args.output_dir / mode
    base.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(markdown(report), encoding="utf-8")
