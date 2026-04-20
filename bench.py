"""Enhanced benchmark suite for MarkupSafe escape performance.

Supports three modes:
- ``pyperf``  – delegates to ``pyperf timeit`` for statistically rigorous
  benchmarking (the original behaviour).
- ``direct``  – runs quick micro-benchmarks in-process using
  ``time.perf_counter``, suitable for rapid iteration during development.
- ``both``    – runs both modes sequentially.

Use ``--include-bulk`` to add bulk-escape benchmarks that exercise
:func:`markupsafe.escape_bulk`.
"""

from __future__ import annotations

import argparse
import statistics
import subprocess
import sys
import time
import typing as t

from markupsafe import Markup
from markupsafe import escape
from markupsafe import escape_bulk


# ---------------------------------------------------------------------------
# Benchmark case definitions
# ---------------------------------------------------------------------------

#: Each entry is ``(name, python_expression)`` where the expression produces
#: the value bound to ``s`` (or ``data`` for bulk cases) in the benchmark
#: setup block.
SINGLE_CASES: list[tuple[str, str]] = [
    ("short escape", '"<strong>Hello, World!</strong>"'),
    ("long escape", '"Hello, World!" * 1000'),
    ("short plain", '"Hello, World!"'),
    ("long plain", '"Hello, World!" * 1000'),
    ("long suffix", '"<strong>Hello, World!</strong>" + "x" * 100_000'),
]

BULK_CASES: list[tuple[str, str]] = [
    ("bulk short", '["<b>{}</b>".format(i) for i in range(100)]'),
    (
        "bulk mixed",
        '["Hello" if i % 2 else "<em>{}</em>".format(i) for i in range(100)]',
    ),
]


# ---------------------------------------------------------------------------
# Direct (in-process) micro-benchmark runner
# ---------------------------------------------------------------------------

class BenchmarkResult(t.NamedTuple):
    """Stores timing statistics for a single benchmark case."""

    name: str
    mean: float
    stdev: float
    minimum: float
    maximum: float
    iterations: int


def _run_single_direct(
    name: str,
    func: t.Callable[..., object],
    setup_expr: str,
    *,
    var_name: str = "s",
    n_iterations: int = 1000,
    n_repeats: int = 5,
) -> BenchmarkResult:
    """Time *func* on the value produced by *setup_expr*."""
    ns: dict[str, object] = {}
    exec(setup_expr, ns)  # noqa: S102  -- benchmark-only code
    data = ns[var_name]

    timings: list[float] = []
    for _ in range(n_repeats):
        start = time.perf_counter()
        for _ in range(n_iterations):
            func(data)
        elapsed = time.perf_counter() - start
        timings.append(elapsed / n_iterations)

    return BenchmarkResult(
        name=name,
        mean=statistics.mean(timings),
        stdev=statistics.stdev(timings) if len(timings) > 1 else 0.0,
        minimum=min(timings),
        maximum=max(timings),
        iterations=n_iterations * n_repeats,
    )


def run_direct_benchmarks(
    cases: list[tuple[str, str]],
    *,
    include_bulk: bool = False,
) -> list[BenchmarkResult]:
    """Run all direct benchmarks and return collected results."""
    results: list[BenchmarkResult] = []

    for name, expr in cases:
        result = _run_single_direct(name, escape, f"s = {expr}")
        results.append(result)

    if include_bulk:
        for name, expr in BULK_CASES:
            result = _run_single_direct(
                name, escape_bulk, f"data = {expr}", var_name="data"
            )
            results.append(result)

    return results


# ---------------------------------------------------------------------------
# HTML report formatting (uses Markup for safe output)
# ---------------------------------------------------------------------------

def format_results_html(results: list[BenchmarkResult]) -> Markup:
    """Render benchmark results as an HTML table."""
    header = Markup(
        "<tr>"
        "<th>Benchmark</th>"
        "<th>Mean (s)</th>"
        "<th>Stdev (s)</th>"
        "<th>Min (s)</th>"
        "<th>Max (s)</th>"
        "<th>Iterations</th>"
        "</tr>"
    )
    rows: list[Markup] = []
    for r in results:
        row = Markup("<tr>"
            "<td>{name}</td>"
            "<td>{mean:.9f}</td>"
            "<td>{stdev:.9f}</td>"
            "<td>{minimum:.9f}</td>"
            "<td>{maximum:.9f}</td>"
            "<td>{iterations}</td>"
            "</tr>"
        ).format(
            name=r.name,
            mean=r.mean,
            stdev=r.stdev,
            minimum=r.minimum,
            maximum=r.maximum,
            iterations=r.iterations,
        )
        rows.append(row)

    body = Markup("").join(rows)
    return Markup(
        "<table>\n<thead>\n{header}\n</thead>\n"
        "<tbody>\n{body}\n</tbody>\n</table>"
    ).format(header=header, body=body)


def format_results_text(results: list[BenchmarkResult]) -> str:
    """Render benchmark results as aligned plain-text columns."""
    lines: list[str] = []
    name_width = max((len(r.name) for r in results), default=12)
    hdr = f"{'Benchmark':<{name_width}}  {'Mean':>12}  {'Stdev':>12}  {'Min':>12}  {'Max':>12}"
    lines.append(hdr)
    lines.append("-" * len(hdr))
    for r in results:
        lines.append(
            f"{r.name:<{name_width}}  {r.mean:>12.9f}  {r.stdev:>12.9f}"
            f"  {r.minimum:>12.9f}  {r.maximum:>12.9f}"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# pyperf subprocess runner (original behaviour, refactored)
# ---------------------------------------------------------------------------

def run_pyperf_benchmark(name: str, mod: str, s_expr: str) -> subprocess.CompletedProcess[bytes]:
    """Launch a single ``pyperf timeit`` benchmark in a subprocess."""
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pyperf",
            "timeit",
            "--name",
            f"{name} {mod}",
            "-s",
            (
                "import markupsafe\n"
                f"from markupsafe._{mod} import _escape_inner\n"
                "markupsafe._escape_inner = _escape_inner\n"
                "from markupsafe import escape\n"
                f"s = {s_expr}"
            ),
            "escape(s)",
        ]
    )


def run_pyperf_benchmarks(cases: list[tuple[str, str]]) -> None:
    """Run pyperf benchmarks for all *cases* × {native, speedups}."""
    for name, s_expr in cases:
        for mod in ("native", "speedups"):
            run_pyperf_benchmark(name, mod, s_expr)


# ---------------------------------------------------------------------------
# CLI entry-point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="MarkupSafe escape benchmarks",
    )
    parser.add_argument(
        "--mode",
        choices=("pyperf", "direct", "both"),
        default="pyperf",
        help="Benchmark mode (default: pyperf)",
    )
    parser.add_argument(
        "--include-bulk",
        action="store_true",
        help="Include bulk-escape benchmarks (direct mode only)",
    )
    parser.add_argument(
        "--html-report",
        action="store_true",
        help="Output results as an HTML table (direct mode only)",
    )
    args = parser.parse_args(argv)

    if args.mode in ("pyperf", "both"):
        run_pyperf_benchmarks(SINGLE_CASES)

    if args.mode in ("direct", "both"):
        results = run_direct_benchmarks(
            SINGLE_CASES, include_bulk=args.include_bulk
        )
        print(format_results_text(results))

        if args.html_report:
            print()
            print(format_results_html(results))


if __name__ == "__main__":
    main()

