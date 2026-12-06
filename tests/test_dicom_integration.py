"""Tests for DICOM integration via CsaHeader.from_dicom() method."""

from __future__ import annotations

from unittest import TestCase

import pydicom
from pydicom.sequence import Sequence

from csa_header.exceptions import CsaReadError
from csa_header.header import CsaHeader
from tests.fixtures import (
    DWI_CSA_IMAGE_HEADER_INFO,
    E11_CSA_SERIES_HEADER_INFO,
    RSFMRI_CSA_SERIES_HEADER_INFO,
)

#: Private group and creator under which Siemens stores CSA headers.
CSA_GROUP = 0x0029
CSA_CREATOR = "SIEMENS CSA HEADER"

#: Another Siemens private creator that commonly shares group 0x0029.
MEDCOM_CREATOR = "SIEMENS MEDCOM HEADER2"

#: Element offsets of the image and series headers within the CSA block.
IMAGE_OFFSET = 0x10
SERIES_OFFSET = 0x20


def read_bytes(path) -> bytes:
    """Return the contents of a test file."""
    with open(path, "rb") as test_file:
        return test_file.read()


def make_csa_dataset(
    image_bytes: bytes | None = None,
    series_bytes: bytes | None = None,
    *,
    creators_before: tuple[str, ...] = (),
) -> pydicom.Dataset:
    """
    Build a dataset with a CSA block holding the given headers.

    Parameters
    ----------
    image_bytes, series_bytes : bytes, optional
        Raw CSA image and series headers to store in the block.
    creators_before : tuple of str, optional
        Private creators to reserve in group 0x0029 before the CSA block, which
        pushes the CSA block past its usual (0029,0010) slot.
    """
    dataset = pydicom.Dataset()
    for creator in creators_before:
        dataset.private_block(CSA_GROUP, creator, create=True)
    csa_block = dataset.private_block(CSA_GROUP, CSA_CREATOR, create=True)
    if image_bytes is not None:
        csa_block.add_new(IMAGE_OFFSET, "OB", image_bytes)
    if series_bytes is not None:
        csa_block.add_new(SERIES_OFFSET, "OB", series_bytes)
    return dataset


class FromDicomValidationTestCase(TestCase):
    """Tests for CsaHeader.from_dicom() parameter validation."""

    def test_invalid_csa_type_raises_valueerror(self):
        """Test that invalid csa_type parameter raises ValueError."""
        dcm = pydicom.Dataset()
        invalid_types = ["invalid", "image_header", "series_header", "both", "data", "header"]
        for invalid_type in invalid_types:
            with self.subTest(csa_type=invalid_type):
                with self.assertRaises(ValueError) as cm:
                    CsaHeader.from_dicom(dcm, invalid_type)
                self.assertIn("Invalid csa_type", str(cm.exception))
                self.assertIn(invalid_type, str(cm.exception))

    def test_valid_csa_types_accepted(self):
        """Test that valid csa_type values, in any case, are accepted."""
        dcm = pydicom.Dataset()
        valid_types = ["image", "series", "IMAGE", "SERIES", "Image", "Series"]
        for valid_type in valid_types:
            with self.subTest(csa_type=valid_type):
                # No CSA block, so None rather than ValueError
                self.assertIsNone(CsaHeader.from_dicom(dcm, valid_type))


class FromDicomMissingDataTestCase(TestCase):
    """Tests for CsaHeader.from_dicom() when no CSA header can be found."""

    def test_returns_none_for_empty_dataset(self):
        """Test that None is returned for a dataset without any private elements."""
        dcm = pydicom.Dataset()
        self.assertIsNone(CsaHeader.from_dicom(dcm, "image"))
        self.assertIsNone(CsaHeader.from_dicom(dcm, "series"))

    def test_returns_none_when_block_lacks_requested_header(self):
        """Test that None is returned when the CSA block holds only the other header."""
        dcm = make_csa_dataset(image_bytes=read_bytes(DWI_CSA_IMAGE_HEADER_INFO))
        self.assertIsNotNone(CsaHeader.from_dicom(dcm, "image"))
        self.assertIsNone(CsaHeader.from_dicom(dcm, "series"))

    def test_returns_none_when_value_is_none(self):
        """Test that None is returned when the element exists but has no value."""
        dcm = make_csa_dataset()
        dcm.private_block(CSA_GROUP, CSA_CREATOR).add_new(IMAGE_OFFSET, "OB", None)
        self.assertIsNone(CsaHeader.from_dicom(dcm, "image"))

    def test_returns_none_for_other_private_creator(self):
        """Test that (0029,1010) reserved by a different creator is not read as CSA."""
        dcm = pydicom.Dataset()
        other_block = dcm.private_block(CSA_GROUP, MEDCOM_CREATOR, create=True)
        other_block.add_new(IMAGE_OFFSET, "OB", read_bytes(DWI_CSA_IMAGE_HEADER_INFO))
        self.assertEqual(other_block.get_tag(IMAGE_OFFSET), 0x00291010)
        self.assertIsNone(CsaHeader.from_dicom(dcm, "image"))


class FromDicomUnexpectedValueTestCase(TestCase):
    """Tests for CsaHeader.from_dicom() on a header element that does not hold bytes."""

    #: VR and value of header elements that hold something other than bytes, as in a corrupted
    #: file, with the type name the error gives.
    NON_BYTES_ELEMENTS = (
        ("UL", 100, "int"),  # bytes(100) is 100 NUL bytes, which read as a header without tags
        ("SL", -1, "int"),
        ("US", [1, 2, 3], "MultiValue"),
        ("FD", 1.5, "float"),
        ("LO", "hello", "str"),
        ("SQ", Sequence([pydicom.Dataset()]), "Sequence"),
    )

    def test_non_bytes_value_raises_csa_read_error(self):
        """Test that the error names the header and the type of the value it found."""
        for vr, value, type_name in self.NON_BYTES_ELEMENTS:
            with self.subTest(vr=vr, value=value):
                dcm = make_csa_dataset()
                dcm.private_block(CSA_GROUP, CSA_CREATOR).add_new(SERIES_OFFSET, vr, value)
                with self.assertRaises(CsaReadError) as caught:
                    CsaHeader.from_dicom(dcm, "series")
                self.assertIn("series", str(caught.exception))
                self.assertIn(type_name, str(caught.exception))


class FromDicomExtractionTestCase(TestCase):
    """Tests for CsaHeader.from_dicom() CSA header extraction."""

    def test_extracts_image_header(self):
        """Test extracting the image CSA header."""
        csa_bytes = read_bytes(DWI_CSA_IMAGE_HEADER_INFO)
        csa_header = CsaHeader.from_dicom(make_csa_dataset(image_bytes=csa_bytes), "image")
        self.assertIsInstance(csa_header, CsaHeader)
        self.assertEqual(csa_header.raw, csa_bytes)

    def test_extracts_series_header(self):
        """Test extracting the series CSA header."""
        csa_bytes = read_bytes(E11_CSA_SERIES_HEADER_INFO)
        csa_header = CsaHeader.from_dicom(make_csa_dataset(series_bytes=csa_bytes), "series")
        self.assertIsInstance(csa_header, CsaHeader)
        self.assertEqual(csa_header.raw, csa_bytes)

    def test_image_is_the_default_type(self):
        """Test that csa_type defaults to the image header."""
        image_bytes = read_bytes(DWI_CSA_IMAGE_HEADER_INFO)
        series_bytes = read_bytes(E11_CSA_SERIES_HEADER_INFO)
        csa_header = CsaHeader.from_dicom(make_csa_dataset(image_bytes, series_bytes))
        self.assertEqual(csa_header.raw, image_bytes)

    def test_case_insensitive_csa_type(self):
        """Test that csa_type parameter is case-insensitive."""
        csa_bytes = read_bytes(DWI_CSA_IMAGE_HEADER_INFO)
        dcm = make_csa_dataset(image_bytes=csa_bytes)
        for csa_type in ["image", "IMAGE", "Image", "ImAgE"]:
            with self.subTest(csa_type=csa_type):
                result = CsaHeader.from_dicom(dcm, csa_type)
                self.assertIsNotNone(result)
                self.assertEqual(result.raw, csa_bytes)

    def test_finds_csa_block_outside_usual_slot(self):
        """Test that a CSA block reserved at (0029,0011) is found at (0029,11xx)."""
        image_bytes = read_bytes(DWI_CSA_IMAGE_HEADER_INFO)
        series_bytes = read_bytes(E11_CSA_SERIES_HEADER_INFO)
        dcm = make_csa_dataset(image_bytes, series_bytes, creators_before=(MEDCOM_CREATOR,))

        # The CSA block moved: nothing is stored at the usual tags
        self.assertEqual(dcm[(CSA_GROUP, 0x0011)].value, CSA_CREATOR)
        self.assertNotIn((CSA_GROUP, 0x1010), dcm)
        self.assertIn((CSA_GROUP, 0x1110), dcm)

        self.assertEqual(CsaHeader.from_dicom(dcm, "image").raw, image_bytes)
        self.assertEqual(CsaHeader.from_dicom(dcm, "series").raw, series_bytes)


class FromDicomMissingCreatorTestCase(TestCase):
    """Tests for CsaHeader.from_dicom() on a dataset whose private creator element, (0029,0010), is missing."""

    def test_header_at_the_usual_tag_is_found(self):
        """Test that each header is found at its usual tag when no element reserves the block."""
        image_bytes = read_bytes(DWI_CSA_IMAGE_HEADER_INFO)
        series_bytes = read_bytes(E11_CSA_SERIES_HEADER_INFO)
        dcm = pydicom.Dataset()
        dcm.add_new((CSA_GROUP, 0x1010), "OB", image_bytes)
        dcm.add_new((CSA_GROUP, 0x1020), "UN", series_bytes)
        self.assertEqual(CsaHeader.from_dicom(dcm, "image").raw, image_bytes)
        self.assertEqual(CsaHeader.from_dicom(dcm, "series").raw, series_bytes)

    def test_header_is_found_when_another_block_is_reserved(self):
        """Test that a creator of another block, here (0029,0011), does not hide the header."""
        series_bytes = read_bytes(E11_CSA_SERIES_HEADER_INFO)
        dcm = pydicom.Dataset()
        dcm.add_new((CSA_GROUP, 0x0011), "LO", MEDCOM_CREATOR)
        dcm.add_new((CSA_GROUP, 0x1020), "OB", series_bytes)
        self.assertEqual(CsaHeader.from_dicom(dcm, "series").raw, series_bytes)

    def test_other_values_at_the_usual_tag_are_not_read(self):
        """Test that without a creator, only bytes that start with SV10 count as a CSA header."""
        for vr, value in (("OB", b"\x00" * 100), ("OB", b""), ("OB", None), ("LO", "SV10"), ("UL", 100)):
            with self.subTest(vr=vr, value=value):
                dcm = pydicom.Dataset()
                dcm.add_new((CSA_GROUP, 0x1020), vr, value)
                self.assertIsNone(CsaHeader.from_dicom(dcm, "series"))


class FromDicomReadEquivalenceTestCase(TestCase):
    """Tests verifying from_dicom() produces the same results as manual extraction."""

    def test_image_header_equivalence(self):
        """Test that from_dicom() for the image header matches manual extraction."""
        dcm = make_csa_dataset(image_bytes=read_bytes(DWI_CSA_IMAGE_HEADER_INFO))
        result_from_dicom = CsaHeader.from_dicom(dcm, "image").read()
        result_manual = CsaHeader(dcm[(CSA_GROUP, 0x1010)].value).read()
        self.assertEqual(result_from_dicom, result_manual)

    def test_series_header_equivalence(self):
        """Test that from_dicom() for the series header matches manual extraction."""
        dcm = make_csa_dataset(series_bytes=read_bytes(RSFMRI_CSA_SERIES_HEADER_INFO))
        result_from_dicom = CsaHeader.from_dicom(dcm, "series").read()
        result_manual = CsaHeader(dcm[(CSA_GROUP, 0x1020)].value).read()
        self.assertEqual(result_from_dicom, result_manual)


class FromDicomBothHeadersTestCase(TestCase):
    """Tests for datasets containing both image and series headers."""

    def test_extract_both_headers_independently(self):
        """Test extracting both image and series headers from the same dataset."""
        image_bytes = read_bytes(DWI_CSA_IMAGE_HEADER_INFO)
        series_bytes = read_bytes(E11_CSA_SERIES_HEADER_INFO)
        dcm = make_csa_dataset(image_bytes, series_bytes)

        csa_image = CsaHeader.from_dicom(dcm, "image")
        csa_series = CsaHeader.from_dicom(dcm, "series")
        self.assertEqual(csa_image.raw, image_bytes)
        self.assertEqual(csa_series.raw, series_bytes)
        self.assertGreater(len(csa_image.read()), 0)
        self.assertGreater(len(csa_series.read()), 0)


class FromDicomExampleDataTestCase(TestCase):
    """Tests for from_dicom() on the real example DICOM."""

    def test_example_series_header_matches_manual_extraction(self):
        """Test that from_dicom() finds the example file's series header at (0029,1020)."""
        from tests.fixtures import fetch_example_dicom_or_skip

        dcm = pydicom.dcmread(fetch_example_dicom_or_skip())
        csa_header = CsaHeader.from_dicom(dcm, "series")
        self.assertIsNotNone(csa_header)
        self.assertEqual(csa_header.raw, dcm[(CSA_GROUP, 0x1020)].value)
        self.assertIn("MrPhoenixProtocol", csa_header.read())


class CsaBlockConstantsTestCase(TestCase):
    """Tests for the class constants that locate the CSA block."""

    def test_private_group_and_creator(self):
        """Test the CSA private group and creator."""
        self.assertEqual(CsaHeader.CSA_PRIVATE_GROUP, CSA_GROUP)
        self.assertEqual(CsaHeader.CSA_PRIVATE_CREATOR, CSA_CREATOR)

    def test_element_offsets(self):
        """Test the element offsets of the image and series headers."""
        self.assertEqual(CsaHeader.CSA_ELEMENT_OFFSETS, {"image": IMAGE_OFFSET, "series": SERIES_OFFSET})


class ExtractCsaBytesTestCase(TestCase):
    """Tests for the _extract_csa_bytes() helper."""

    def test_extracts_bytes_when_present(self):
        """Test that the raw bytes are returned when the header is present."""
        expected_bytes = read_bytes(DWI_CSA_IMAGE_HEADER_INFO)
        dcm = make_csa_dataset(image_bytes=expected_bytes)
        self.assertEqual(CsaHeader._extract_csa_bytes(dcm, "image"), expected_bytes)

    def test_returns_none_without_csa_block(self):
        """Test that None is returned when the dataset has no CSA block."""
        self.assertIsNone(CsaHeader._extract_csa_bytes(pydicom.Dataset(), "image"))

    def test_converts_to_bytes(self):
        """Test that the returned value is bytes."""
        dcm = make_csa_dataset(image_bytes=b"test_csa_data")
        self.assertIsInstance(CsaHeader._extract_csa_bytes(dcm, "image"), bytes)
