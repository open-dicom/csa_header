"""Tests that read() returns every tag of the bundled headers exactly as csa_header 2.4.0 did."""

from __future__ import annotations

import pytest

from csa_header import CsaHeader
from tests.digests import digest_parsed
from tests.fixtures import DWI_CSA_IMAGE_HEADER_INFO, E11_CSA_SERIES_HEADER_INFO, RSFMRI_CSA_SERIES_HEADER_INFO

#: SHA-256 of read()'s whole result for each bundled header, as :func:`tests.digests.digest_parsed` gives it: every
#: tag's name, VR, VM and value, value types included. Recorded with csa_header 2.4.0; 2.3.1 gives the same.
EXPECTED_DIGESTS = {
    DWI_CSA_IMAGE_HEADER_INFO: "67de1a803375add68c1330e9cd678d30b5510f7541617ef280faec837eb77d76",
    E11_CSA_SERIES_HEADER_INFO: "52851803c28839556d065172f7e20119760ec1edd8f9057397ec4eb61907dd1e",
    RSFMRI_CSA_SERIES_HEADER_INFO: "17c06c18f4192e69aa976abdefb4ca3a5d2ce947dfc422f706dba830dd513c20",
}


@pytest.mark.parametrize(
    ("header_path", "expected_digest"), EXPECTED_DIGESTS.items(), ids=[path.name for path in EXPECTED_DIGESTS]
)
def test_bundled_header_reads_as_before(header_path, expected_digest):
    """Each bundled header reads to exactly what csa_header 2.4.0 returned."""
    tags = CsaHeader(header_path.read_bytes()).read()
    assert digest_parsed(tags) == expected_digest
