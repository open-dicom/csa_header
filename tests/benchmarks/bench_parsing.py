"""
Performance benchmarks for CSA header and ASCCONV protocol parsing.

Each bundled header or protocol is parsed the way users read it: CSA headers
through ``CsaHeader.read()``, the nibabel ASCCONV sample through
``parse_ascconv()``, and XA Enhanced DICOMs through
``CsaAsciiHeader.from_dicom().parsed``.

Run with: python tests/benchmarks/bench_parsing.py [n_iterations]
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from pathlib import Path

import pydicom

from csa_header import CsaAsciiHeader, CsaHeader
from csa_header.ascii.ascconv import parse_ascconv

# Test data paths
TEST_FILES_DIR = Path(__file__).parent.parent / "files"
DWI_FILE = TEST_FILES_DIR / "dwi_image_header_info"
E11_FILE = TEST_FILES_DIR / "e11_series_header_info"
RSFMRI_FILE = TEST_FILES_DIR / "rsfmri_series_header_info"
ASCCONV_SAMPLE_FILE = TEST_FILES_DIR / "ascconv_sample.txt"
XA30_FILE = TEST_FILES_DIR / "xa_enhanced" / "xa30_sample.dcm"
XA60_FILE = TEST_FILES_DIR / "xa_enhanced" / "xa60_sample.dcm"

#: Iterations of each benchmark, unless given on the command line.
DEFAULT_N_ITERATIONS = 1000

#: String delimiter of the protocols in CSA headers and XA Enhanced DICOMs.
CSA_DELIMITER = '""'


def benchmark(parse: Callable[[], object], n_iterations: int) -> dict[str, float]:
    """
    Time `parse` over `n_iterations` calls, after one warm-up call.

    Parameters
    ----------
    parse : Callable[[], object]
        Parses one header or protocol from scratch
    n_iterations : int
        Number of iterations to run

    Returns
    -------
    dict[str, float]
        Performance metrics
    """
    parse()
    start_time = time.perf_counter()
    for _ in range(n_iterations):
        parse()
    total_time = time.perf_counter() - start_time
    return {
        "iterations": n_iterations,
        "total_time_sec": total_time,
        "avg_time_ms": total_time / n_iterations * 1000,
        "throughput_per_sec": n_iterations / total_time,
    }


def read_csa_header(file_path: Path) -> Callable[[], object]:
    """
    Return a callable that reads the CSA header in `file_path`.

    Parameters
    ----------
    file_path : Path
        Path to a raw CSA header

    Returns
    -------
    Callable[[], object]
        Reads the header with ``CsaHeader.read()``
    """
    raw = file_path.read_bytes()
    return lambda: CsaHeader(raw).read()


def parse_ascconv_file(file_path: Path) -> Callable[[], object]:
    """
    Return a callable that parses the ASCCONV text in `file_path`.

    Parameters
    ----------
    file_path : Path
        Path to an ASCCONV text file with doubled-quote strings

    Returns
    -------
    Callable[[], object]
        Parses the text with ``parse_ascconv()``
    """
    text = file_path.read_text()
    return lambda: parse_ascconv(text, CSA_DELIMITER)


def read_xa_protocol(file_path: Path) -> Callable[[], object]:
    """
    Return a callable that reads the protocol of the XA Enhanced DICOM in `file_path`.

    Parameters
    ----------
    file_path : Path
        Path to an XA Enhanced DICOM

    Returns
    -------
    Callable[[], object]
        Reads the protocol with ``CsaAsciiHeader.from_dicom().parsed``
    """
    dataset = pydicom.dcmread(file_path)
    return lambda: CsaAsciiHeader.from_dicom(dataset).parsed  # type: ignore[union-attr]


#: Each benchmark: its description, the file it reads, and how it reads it.
BENCHMARKS: list[tuple[str, Path, Callable[[Path], Callable[[], object]]]] = [
    ("DWI Image Header (small)", DWI_FILE, read_csa_header),
    ("E11 Series Header (medium)", E11_FILE, read_csa_header),
    ("rsfMRI Series Header (large)", RSFMRI_FILE, read_csa_header),
    ("nibabel ASCCONV sample", ASCCONV_SAMPLE_FILE, parse_ascconv_file),
    ("XA30 Enhanced DICOM protocol", XA30_FILE, read_xa_protocol),
    ("XA60 Enhanced DICOM protocol", XA60_FILE, read_xa_protocol),
]


def main():
    """Run all benchmarks."""
    n_iterations = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_N_ITERATIONS
    print("CSA Header Parsing Performance Benchmarks")
    print("=" * 60)
    print()

    for description, file_path, make_parse in BENCHMARKS:
        if not file_path.exists():
            print(f"⚠️  {description}: File not found")
            continue

        print(f"{description}")
        print("-" * 60)

        results = benchmark(make_parse(file_path), n_iterations)

        print(f"  File:             {file_path.name:>10}")
        print(f"  File size:        {file_path.stat().st_size:>10,} bytes")
        print(f"  Iterations:       {results['iterations']:>10,}")
        print(f"  Total time:       {results['total_time_sec']:>10.3f} sec")
        print(f"  Average time:     {results['avg_time_ms']:>10.3f} ms")
        print(f"  Throughput:       {results['throughput_per_sec']:>10.1f} parses/sec")
        print()


if __name__ == "__main__":
    main()
