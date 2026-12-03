"""Fixtures for tests."""

from pathlib import Path

import pytest

TEST_FILES_DIR: Path = Path(__file__).parent / "files"
DWI_CSA_IMAGE_HEADER_INFO: Path = TEST_FILES_DIR / "dwi_image_header_info"
RSFMRI_CSA_SERIES_HEADER_INFO: Path = TEST_FILES_DIR / "rsfmri_series_header_info"
E11_CSA_SERIES_HEADER_INFO: Path = TEST_FILES_DIR / "e11_series_header_info"

# XA Enhanced DICOM test files (syngo MR XA30, XA60)
XA_ENHANCED_DIR: Path = TEST_FILES_DIR / "xa_enhanced"
XA30_SAMPLE_DICOM: Path = XA_ENHANCED_DIR / "xa30_sample.dcm"
XA60_SAMPLE_DICOM: Path = XA_ENHANCED_DIR / "xa60_sample.dcm"

#: Lowest HTTP status code of a server-side error, for which example-data tests skip.
HTTP_SERVER_ERROR_MIN_STATUS = 500


def fetch_example_dicom_or_skip() -> str:
    """
    Return the path of the example DICOM, skipping the test if it can't be fetched.

    The example DICOM is downloaded from Zenodo on first use. The calling test
    is skipped when pooch is not installed, when Zenodo can't be reached, or
    when Zenodo answers with a server error. A client error (such as a 404 from
    a broken URL) or a checksum mismatch still fails the test.

    Returns
    -------
    str
        Path of the cached example DICOM file.
    """
    from csa_header.examples import POOCH_AVAILABLE, fetch_example_dicom

    if not POOCH_AVAILABLE:
        pytest.skip("Requires pooch for example data")

    # pooch downloads with requests, so network failures surface as requests exceptions.
    import requests

    try:
        return fetch_example_dicom()
    except requests.exceptions.HTTPError as error:
        status_code = error.response.status_code if error.response is not None else None
        if status_code is None or status_code < HTTP_SERVER_ERROR_MIN_STATUS:
            raise
        pytest.skip(f"Zenodo returned a server error for the example DICOM: {error}")
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as error:
        pytest.skip(f"Zenodo could not be reached for the example DICOM: {error}")
