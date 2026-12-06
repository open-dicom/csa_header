"""Tests that the bundled protocols parse exactly as Python's own parser parsed them up to 2.3."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pydicom
import pytest

from csa_header import CsaAsciiHeader, CsaHeader
from csa_header.ascii import ascconv
from csa_header.ascii.ascconv import parse_ascconv
from tests.ascii.fixtures import TEST_ASCCONV_FILE
from tests.digests import digest_parsed
from tests.fixtures import (
    E11_CSA_SERIES_HEADER_INFO,
    RSFMRI_CSA_SERIES_HEADER_INFO,
    XA30_SAMPLE_DICOM,
    XA60_SAMPLE_DICOM,
)

#: SHA-256 of each bundled protocol's parse result, in the form
#: :func:`tests.digests.describe_parsed` gives it, recorded with the ``ast``-based parser of
#: csa_header 2.3.
EXPECTED_DIGESTS = {
    "e11_series_header_info": "b76a1713c364dd5ad4d238ca6368171cf709655e43d57012bffab2e6d1dbd469",
    "rsfmri_series_header_info": "88cfa154e8452810cd7dbac97c4c063f99f3340320d3f331ea1258fa6e92e1c4",
    "ascconv_sample.txt": "3d3a863a06b93c28ad640664f8535b482c5f50c50f90fcbe3146584a140f7045",
    "xa30_sample.dcm": "a24c1501f71f9aa0b8d6ab174435cbb2944f8d179e5d1785f4d1316c61b1bc34",
    "xa60_sample.dcm": "00d933b7df118a771f657e6f1e498d89dff6091ff16cbeaa16ed98ea18797360",
}


def parse_series_header_protocol(header_path: Path) -> Any:
    """Parse the protocol of a bundled CSA series header through CsaHeader.read()."""
    return CsaHeader(header_path.read_bytes()).read()["MrPhoenixProtocol"]["value"]


def parse_xa_protocol(dicom_path: Path) -> dict:
    """Parse the protocol of a bundled XA Enhanced DICOM through CsaAsciiHeader.from_dicom()."""
    protocol_header = CsaAsciiHeader.from_dicom(pydicom.dcmread(dicom_path))
    assert protocol_header is not None
    return protocol_header.parsed


#: How each bundled protocol is read, keyed as in EXPECTED_DIGESTS.
BUNDLED_PROTOCOL_PARSERS = {
    "e11_series_header_info": lambda: parse_series_header_protocol(E11_CSA_SERIES_HEADER_INFO),
    "rsfmri_series_header_info": lambda: parse_series_header_protocol(RSFMRI_CSA_SERIES_HEADER_INFO),
    "ascconv_sample.txt": lambda: parse_ascconv(TEST_ASCCONV_FILE.read_text(), '""')[0],
    "xa30_sample.dcm": lambda: parse_xa_protocol(XA30_SAMPLE_DICOM),
    "xa60_sample.dcm": lambda: parse_xa_protocol(XA60_SAMPLE_DICOM),
}


@pytest.mark.parametrize("name", EXPECTED_DIGESTS)
def test_bundled_protocol_parses_as_before(name: str):
    """Each bundled protocol parses to exactly what csa_header 2.3 returned."""
    parsed = BUNDLED_PROTOCOL_PARSERS[name]()
    assert digest_parsed(parsed) == EXPECTED_DIGESTS[name]


@pytest.mark.parametrize("name", EXPECTED_DIGESTS)
def test_fallback_parses_bundled_protocol_alike(name: str, monkeypatch: pytest.MonkeyPatch):
    """The parser's line-by-line fallback alone gives what its whole-line expression gives."""
    never_matching_re = re.compile(r"(?!)")
    monkeypatch.setattr(ascconv, "_compile_assignment_line_re", lambda _delimiter: never_matching_re)
    parsed = BUNDLED_PROTOCOL_PARSERS[name]()
    assert digest_parsed(parsed) == EXPECTED_DIGESTS[name]


def test_description_tells_types_apart():
    """The description keeps the difference between 1, 1.0 and "1"."""
    digests = {digest_parsed({"lA": value}) for value in (1, 1.0, "1")}
    assert len(digests) == 3
