"""Tests for reading the MR protocol of XA Enhanced DICOMs (issue #31)."""

from __future__ import annotations

import struct
from io import BytesIO
from unittest import TestCase

import pydicom
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence
from pydicom.uid import ImplicitVRLittleEndian
from pydicom.values import convert_SQ

from csa_header import CsaAsciiHeader, CsaHeader
from csa_header.exceptions import CsaReadError
from tests.fixtures import XA30_SAMPLE_DICOM, XA60_SAMPLE_DICOM

#: Siemens' private group and creator for the XA "SDS" elements.
SDS_GROUP = 0x0021
SDS_CREATOR = "SIEMENS MR SDS 01"

#: Element offsets of the MR protocol sequence, (0021,10FE), and of its XProtocol text, (0021,1019).
PROTOCOL_SEQUENCE_OFFSET = 0xFE
XPROTOCOL_OFFSET = 0x19

#: The only top-level attributes the trimmed fixtures may carry (see tests/files/xa_enhanced/README.md).
FIXTURE_KEYWORDS = {
    "SOPClassUID",
    "SOPInstanceUID",
    "Modality",
    "Manufacturer",
    "ManufacturerModelName",
    "SoftwareVersions",
    "SharedFunctionalGroupsSequence",
}

#: Major version of the installed pydicom, whose writing API changed in 3.0.
PYDICOM_MAJOR_VERSION = int(pydicom.__version__.split(".")[0])

#: Expected protocol values of each fixture, keyed by fixture path.
EXPECTED_PROTOCOLS = {
    XA30_SAMPLE_DICOM: {"software": "syngo MR XA30", "protocol_name": "anat-T1w_acq-tfl", "n_slices": 1},
    XA60_SAMPLE_DICOM: {"software": "syngo MR XA60", "protocol_name": "localizer", "n_slices": 13},
}


def read_xprotocol(dataset: Dataset) -> bytes:
    """Return a fixture's raw XProtocol bytes, read by tag rather than by csa_header."""
    shared_group = dataset.SharedFunctionalGroupsSequence[0]
    return shared_group[(SDS_GROUP, 0x10FE)].value[0][(SDS_GROUP, 0x1019)].value


def reread_as_implicit_vr(dataset: Dataset) -> Dataset:
    """Write a dataset as Implicit VR Little Endian and read it back."""
    dataset.file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
    buffer = BytesIO()
    if PYDICOM_MAJOR_VERSION >= 3:
        pydicom.dcmwrite(buffer, dataset, implicit_vr=True, little_endian=True)
    else:
        dataset.is_implicit_VR = True
        dataset.is_little_endian = True
        pydicom.dcmwrite(buffer, dataset)
    buffer.seek(0)
    return pydicom.dcmread(buffer)


def make_xa_dataset(
    *,
    with_protocol_sequence: bool = True,
    with_protocol_item: bool = True,
    protocol: bytes | None = b"### ASCCONV BEGIN ###\nsSliceArray.lSize = 3\n### ASCCONV END ###",
) -> Dataset:
    """Build a dataset shaped like an XA Enhanced DICOM, with parts optionally missing."""
    protocol_item = Dataset()
    if protocol is not None:
        protocol_item.private_block(SDS_GROUP, SDS_CREATOR, create=True).add_new(XPROTOCOL_OFFSET, "OB", protocol)

    shared_group = Dataset()
    if with_protocol_sequence:
        protocol_items = [protocol_item] if with_protocol_item else []
        shared_block = shared_group.private_block(SDS_GROUP, SDS_CREATOR, create=True)
        shared_block.add_new(PROTOCOL_SEQUENCE_OFFSET, "SQ", Sequence(protocol_items))

    dataset = Dataset()
    dataset.SharedFunctionalGroupsSequence = Sequence([shared_group])
    return dataset


class XAEnhancedFixturesTestCase(TestCase):
    """Tests that the trimmed fixtures have the shape the other tests rely on."""

    def test_fixtures_carry_only_the_kept_attributes(self):
        """Test that no patient, site, date or pixel data has crept into the fixtures."""
        for path in EXPECTED_PROTOCOLS:
            with self.subTest(fixture=path.name):
                dataset = pydicom.dcmread(path)
                self.assertEqual({element.keyword for element in dataset}, FIXTURE_KEYWORDS)

    def test_fixtures_are_xa_enhanced_without_csa_headers(self):
        """Test that the fixtures hold XProtocol data and no binary CSA block."""
        for path, expected in EXPECTED_PROTOCOLS.items():
            with self.subTest(fixture=path.name):
                dataset = pydicom.dcmread(path)
                self.assertEqual(dataset.SoftwareVersions, expected["software"])
                self.assertNotIn("SIEMENS CSA HEADER", dataset.private_creators(0x0029))
                self.assertTrue(read_xprotocol(dataset).startswith(b"<XProtocol>"))


class CsaAsciiHeaderFromDicomTestCase(TestCase):
    """Tests for CsaAsciiHeader.from_dicom() on the XA30 and XA60 fixtures."""

    def test_returns_csa_ascii_header(self):
        """Test that from_dicom() returns a CsaAsciiHeader for XA Enhanced files."""
        for path in EXPECTED_PROTOCOLS:
            with self.subTest(fixture=path.name):
                self.assertIsInstance(CsaAsciiHeader.from_dicom(pydicom.dcmread(path)), CsaAsciiHeader)

    def test_parses_the_protocol(self):
        """Test that the parsed protocol has the fixture's protocol name and slice count."""
        for path, expected in EXPECTED_PROTOCOLS.items():
            with self.subTest(fixture=path.name):
                protocol_header = CsaAsciiHeader.from_dicom(pydicom.dcmread(path))
                parsed = protocol_header.parsed
                self.assertEqual(parsed["tProtocolName"], expected["protocol_name"])
                self.assertEqual(parsed["sSliceArray"]["lSize"], expected["n_slices"])
                self.assertEqual(protocol_header.n_slices, expected["n_slices"])

    def test_matches_parsing_the_element_directly(self):
        """Test that from_dicom() parses the same bytes as reading the element by tag."""
        for path in EXPECTED_PROTOCOLS:
            with self.subTest(fixture=path.name):
                dataset = pydicom.dcmread(path)
                direct = CsaAsciiHeader(read_xprotocol(dataset)).parsed
                self.assertEqual(CsaAsciiHeader.from_dicom(dataset).parsed, direct)

    def test_reads_implicit_vr_files(self):
        """Test files where pydicom reads the private protocol sequence as UN bytes."""
        for path, expected in EXPECTED_PROTOCOLS.items():
            with self.subTest(fixture=path.name):
                dataset = reread_as_implicit_vr(pydicom.dcmread(path))
                protocol_sequence = dataset.SharedFunctionalGroupsSequence[0][(SDS_GROUP, 0x10FE)]
                self.assertEqual(protocol_sequence.VR, "UN")

                protocol_header = CsaAsciiHeader.from_dicom(dataset)
                self.assertEqual(protocol_header.parsed["tProtocolName"], expected["protocol_name"])

    def test_binary_csa_lookup_finds_nothing(self):
        """Test that CsaHeader.from_dicom() returns None for XA files, keeping one return type."""
        for path in EXPECTED_PROTOCOLS:
            dataset = pydicom.dcmread(path)
            for csa_type in ("image", "series"):
                with self.subTest(fixture=path.name, csa_type=csa_type):
                    self.assertIsNone(CsaHeader.from_dicom(dataset, csa_type))


class CsaAsciiHeaderFromDicomMissingDataTestCase(TestCase):
    """Tests for CsaAsciiHeader.from_dicom() when part of the XA structure is missing."""

    def test_synthetic_dataset_is_read(self):
        """Test that the complete synthetic dataset is read, so the cases below are meaningful."""
        protocol_header = CsaAsciiHeader.from_dicom(make_xa_dataset())
        self.assertEqual(protocol_header.parsed, {"sSliceArray": {"lSize": 3}})

    def test_returns_none_for_empty_dataset(self):
        """Test that None is returned for a dataset without shared functional groups."""
        self.assertIsNone(CsaAsciiHeader.from_dicom(Dataset()))

    def test_returns_none_for_empty_shared_groups(self):
        """Test that None is returned when the shared functional groups have no item."""
        dataset = Dataset()
        dataset.SharedFunctionalGroupsSequence = Sequence([])
        self.assertIsNone(CsaAsciiHeader.from_dicom(dataset))

    def test_returns_none_without_protocol_sequence(self):
        """Test that None is returned when the shared group has no SDS block."""
        self.assertIsNone(CsaAsciiHeader.from_dicom(make_xa_dataset(with_protocol_sequence=False)))

    def test_returns_none_when_sds_block_lacks_protocol_sequence(self):
        """Test that None is returned when the shared group's SDS block holds other elements only."""
        shared_group = Dataset()
        shared_group.private_block(SDS_GROUP, SDS_CREATOR, create=True).add_new(0x01, "IS", "72")
        dataset = Dataset()
        dataset.SharedFunctionalGroupsSequence = Sequence([shared_group])
        self.assertIsNone(CsaAsciiHeader.from_dicom(dataset))

    def test_returns_none_for_empty_protocol_sequence(self):
        """Test that None is returned when the MR protocol sequence has no item."""
        self.assertIsNone(CsaAsciiHeader.from_dicom(make_xa_dataset(with_protocol_item=False)))

    def test_returns_none_without_protocol_element(self):
        """Test that None is returned when the protocol item has no XProtocol element."""
        self.assertIsNone(CsaAsciiHeader.from_dicom(make_xa_dataset(protocol=None)))

    def test_ignores_other_private_creators(self):
        """Test that (0021,10FE) reserved by another creator is not read as the protocol sequence."""
        shared_group = Dataset()
        other_block = shared_group.private_block(SDS_GROUP, "SOME OTHER CREATOR", create=True)
        other_block.add_new(PROTOCOL_SEQUENCE_OFFSET, "SQ", Sequence([Dataset()]))
        dataset = Dataset()
        dataset.SharedFunctionalGroupsSequence = Sequence([shared_group])
        self.assertIsNone(CsaAsciiHeader.from_dicom(dataset))


def encode_implicit_vr_element(group: int, element: int, value: bytes, length: int | None = None) -> bytes:
    """
    Encode an element or a sequence item as implicit VR little endian.

    Parameters
    ----------
    group, element : int
        The tag
    value : bytes
        The encoded value
    length : int, optional
        Length to declare, if it is not the value's own

    Returns
    -------
    bytes
        The tag, the length and the value
    """
    declared_length = len(value) if length is None else length
    return struct.pack("<HHL", group, element, declared_length) + value


#: Tag of a sequence item.
ITEM_TAG = (0xFFFE, 0xE000)

#: Length that says a sequence or item goes on until its delimiter.
UNDEFINED_LENGTH = 0xFFFFFFFF

#: Levels of nested sequences that exceed Python's recursion limit in pydicom's reader.
CRAFTED_NESTING_DEPTH = 2_000

#: One level of nesting: an item that holds an SDS protocol sequence, both of undefined length.
NESTED_SEQUENCE_START = encode_implicit_vr_element(*ITEM_TAG, b"", UNDEFINED_LENGTH) + encode_implicit_vr_element(
    SDS_GROUP, 0x10FE, b"", UNDEFINED_LENGTH
)

#: Protocol sequences pydicom cannot decode, by the exception it raises for each. Later versions may decode some.
UNDECODABLE_SEQUENCES = {
    OSError: b"\x01\x02\x03",
    struct.error: b"\xff" * 64,
    # An item whose Specific Character Set has a NUL byte in its name, which pydicom 3.1 only warns about
    ValueError: encode_implicit_vr_element(*ITEM_TAG, encode_implicit_vr_element(0x0008, 0x0005, b"ISO_IR\x00100")),
    RecursionError: NESTED_SEQUENCE_START * CRAFTED_NESTING_DEPTH,
}


def can_pydicom_decode(sequence_bytes: bytes) -> bool:
    """Return whether the installed pydicom decodes bytes as an implicit VR little endian sequence."""
    try:
        convert_SQ(sequence_bytes, True, True)
    except tuple(UNDECODABLE_SEQUENCES):
        return False
    return True


class CsaAsciiHeaderFromDicomUnexpectedValueTestCase(TestCase):
    """Tests for CsaAsciiHeader.from_dicom() on corrupted or crafted private elements."""

    def test_undecodable_protocol_sequence_raises_csa_read_error(self):
        """Test that whatever pydicom raises for the sequence's bytes becomes a CsaReadError."""
        for pydicom_error, sequence_bytes in UNDECODABLE_SEQUENCES.items():
            with self.subTest(pydicom_error=pydicom_error.__name__):
                if can_pydicom_decode(sequence_bytes):
                    self.skipTest(f"pydicom {pydicom.__version__} decodes these bytes")
                shared_group = Dataset()
                sds_block = shared_group.private_block(SDS_GROUP, SDS_CREATOR, create=True)
                sds_block.add_new(PROTOCOL_SEQUENCE_OFFSET, "UN", sequence_bytes)
                dataset = Dataset()
                dataset.SharedFunctionalGroupsSequence = Sequence([shared_group])
                with self.assertRaisesRegex(CsaReadError, "protocol sequence") as caught:
                    CsaAsciiHeader.from_dicom(dataset)
                self.assertIs(type(caught.exception.__cause__), pydicom_error)

    def test_non_text_protocol_raises_csa_read_error(self):
        """Test that a protocol element without text or bytes is refused, naming the type found."""
        for vr, value, type_name in (("US", 5, "int"), ("FD", 1.5, "float"), ("LO", ["a", "b"], "MultiValue")):
            with self.subTest(vr=vr, value=value):
                dataset = make_xa_dataset(protocol=None)
                shared_group = dataset.SharedFunctionalGroupsSequence[0]
                protocol_item = shared_group[(SDS_GROUP, 0x10FE)].value[0]
                protocol_block = protocol_item.private_block(SDS_GROUP, SDS_CREATOR, create=True)
                protocol_block.add_new(XPROTOCOL_OFFSET, vr, value)
                with self.assertRaisesRegex(CsaReadError, type_name):
                    CsaAsciiHeader.from_dicom(dataset)


class XAEnhancedIssue31RegressionTestCase(TestCase):
    """Regression tests for issue #31."""

    def test_binary_parser_rejects_xprotocol(self):
        """Test the error from issue #31: the XProtocol is not a binary CSA header."""
        xprotocol = read_xprotocol(pydicom.dcmread(XA30_SAMPLE_DICOM))
        with self.assertRaises(CsaReadError):
            CsaHeader(xprotocol).read()

    def test_ascii_parser_reads_xprotocol(self):
        """Test that the element from issue #31 parses with CsaAsciiHeader."""
        xprotocol = read_xprotocol(pydicom.dcmread(XA30_SAMPLE_DICOM))
        parsed = CsaAsciiHeader(xprotocol).parsed
        self.assertIn("sSliceArray", parsed)
