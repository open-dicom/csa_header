"""Tests for fetch_example_dicom_or_skip(), which skips example-data tests when Zenodo is down."""

from __future__ import annotations

from unittest import TestCase, mock

import pytest
import requests

from tests.fixtures import fetch_example_dicom_or_skip

#: Path the mocked download returns.
CACHED_EXAMPLE_PATH = "/cache/mprage_example_anon.dcm"


def make_http_error(status_code: int) -> requests.exceptions.HTTPError:
    """Return the HTTPError requests raises for a response with the given status code."""
    response = requests.Response()
    response.status_code = status_code
    return requests.exceptions.HTTPError(f"{status_code} Error", response=response)


class FetchExampleDicomOrSkipTestCase(TestCase):
    """Tests for fetch_example_dicom_or_skip()."""

    def run_with_download(self, **download_behaviour):
        """Call the helper with pooch available and the download mocked."""
        with (
            mock.patch("csa_header.examples.POOCH_AVAILABLE", True),
            mock.patch("csa_header.examples.fetch_example_dicom", **download_behaviour),
        ):
            return fetch_example_dicom_or_skip()

    def test_returns_downloaded_path(self):
        """Test that the downloaded path is returned when the download works."""
        self.assertEqual(self.run_with_download(return_value=CACHED_EXAMPLE_PATH), CACHED_EXAMPLE_PATH)

    def test_skips_on_server_error(self):
        """Test that a 5xx answer from Zenodo skips the test."""
        with pytest.raises(pytest.skip.Exception, match="server error"):
            self.run_with_download(side_effect=make_http_error(500))

    def test_skips_when_unreachable(self):
        """Test that a connection failure or timeout skips the test."""
        for error in (requests.exceptions.ConnectionError("refused"), requests.exceptions.Timeout("slow")):
            with self.subTest(error=type(error).__name__):
                with pytest.raises(pytest.skip.Exception, match="could not be reached"):
                    self.run_with_download(side_effect=error)

    def test_fails_on_client_error(self):
        """Test that a 4xx answer, such as a broken URL, still fails the test."""
        with pytest.raises(requests.exceptions.HTTPError):
            self.run_with_download(side_effect=make_http_error(404))

    def test_fails_on_checksum_mismatch(self):
        """Test that pooch's checksum error is not turned into a skip."""
        with pytest.raises(ValueError, match="hash"):
            self.run_with_download(side_effect=ValueError("SHA256 hash of downloaded file does not match"))

    def test_skips_without_pooch(self):
        """Test that the helper skips when pooch is not installed."""
        with mock.patch("csa_header.examples.POOCH_AVAILABLE", False):
            with pytest.raises(pytest.skip.Exception, match="Requires pooch"):
                fetch_example_dicom_or_skip()
