"""Tests for read_protocol(), which finds the MR protocol wherever a Siemens DICOM keeps it."""

from __future__ import annotations

import struct
from collections.abc import Sequence as SequenceOf
from typing import Any

import pydicom
import pytest
from pydicom.dataset import Dataset
from pydicom.sequence import Sequence

from csa_header import AscconvParseError, CsaAsciiHeader, CsaHeader, CsaReadError, read_protocol
from tests.fixtures import (
    E11_CSA_SERIES_HEADER_INFO,
    RSFMRI_CSA_SERIES_HEADER_INFO,
    XA30_SAMPLE_DICOM,
    XA60_SAMPLE_DICOM,
    fetch_example_dicom_or_skip,
)

#: Private group, creator and element offset of the series header.
CSA_GROUP = 0x0029
CSA_CREATOR = "SIEMENS CSA HEADER"
SERIES_HEADER_OFFSET = 0x20

#: Private group and creator of the XA "SDS" elements.
SDS_GROUP = 0x0021
SDS_CREATOR = "SIEMENS MR SDS 01"

#: Element offsets of the MR protocol sequence of an Enhanced file, and of the protocol's text.
PROTOCOL_SEQUENCE_OFFSET = 0xFE
PROTOCOL_TEXT_OFFSET = 0x19

#: Prefix of a CSA type 2 header: the "SV10" identifier and four unused bytes.
CSA2_PREFIX = b"SV10\x04\x03\x02\x01"

#: Valid check-bit value for a CSA tag.
CHECK_BIT = 77

#: Bytes to which a CSA item's value is padded.
ITEM_ALIGNMENT = 4

#: ASCCONV lines that are not valid, in a section that can be found.
INVALID_PROTOCOL = b"### ASCCONV BEGIN ###\nthis is not an assignment\n### ASCCONV END ###"


def build_protocol(source: str) -> bytes:
    """Return the text of a protocol that names the place it was put in."""
    return f'### ASCCONV BEGIN ###\ntProtocolName = ""{source}""\n### ASCCONV END ###'.encode()


def build_csa2_tag(name: str, values: SequenceOf[bytes], vr: str = "UN") -> bytes:
    """
    Build one tag of a CSA type 2 header.

    Parameters
    ----------
    name : str
        The tag's name
    values : sequence of bytes
        The value of each item; no values give a tag without items
    vr : str, default="UN"
        Value representation. The protocol tags of real headers have UN

    Returns
    -------
    bytes
        The encoded tag
    """
    vm = len(values)
    tag = struct.pack("<64si4s3i", name.encode(), vm, vr.encode(), 0, len(values), CHECK_BIT)
    for value in values:
        padding = b"\x00" * (-len(value) % ITEM_ALIGNMENT)
        tag += struct.pack("<4i", 0, len(value), 0, 0) + value + padding
    return tag


def add_series_header(dataset: Dataset, *tags: bytes) -> Dataset:
    """Give a dataset a CSA series header made of encoded tags."""
    raw_header = CSA2_PREFIX + struct.pack("<2I", len(tags), CHECK_BIT) + b"".join(tags)
    dataset.private_block(CSA_GROUP, CSA_CREATOR, create=True).add_new(SERIES_HEADER_OFFSET, "OB", raw_header)
    return dataset


def add_xa_enhanced_protocol(dataset: Dataset, text: bytes) -> Dataset:
    """Give a dataset protocol text where XA Enhanced files keep it."""
    protocol_item = Dataset()
    protocol_item.private_block(SDS_GROUP, SDS_CREATOR, create=True).add_new(PROTOCOL_TEXT_OFFSET, "OB", text)
    shared_group = Dataset()
    shared_block = shared_group.private_block(SDS_GROUP, SDS_CREATOR, create=True)
    shared_block.add_new(PROTOCOL_SEQUENCE_OFFSET, "SQ", Sequence([protocol_item]))
    dataset.SharedFunctionalGroupsSequence = Sequence([shared_group])
    return dataset


def add_classic_xa_protocol(dataset: Dataset, text: Any, vr: str = "OB") -> Dataset:
    """Give a dataset a value where classic XA files keep the protocol's text."""
    dataset.private_block(SDS_GROUP, SDS_CREATOR, create=True).add_new(PROTOCOL_TEXT_OFFSET, vr, text)
    return dataset


@pytest.mark.parametrize("header_path", [RSFMRI_CSA_SERIES_HEADER_INFO, E11_CSA_SERIES_HEADER_INFO])
def test_reads_the_series_header_protocol(header_path):
    """A V-series file gives the same protocol as reading its series header."""
    raw_header = header_path.read_bytes()
    dataset = Dataset()
    dataset.private_block(CSA_GROUP, CSA_CREATOR, create=True).add_new(SERIES_HEADER_OFFSET, "OB", raw_header)
    assert read_protocol(dataset) == CsaHeader(raw_header).read()["MrPhoenixProtocol"]["value"]


@pytest.mark.parametrize("dicom_path", [XA30_SAMPLE_DICOM, XA60_SAMPLE_DICOM])
def test_reads_the_xa_enhanced_protocol(dicom_path):
    """An XA Enhanced file gives the same protocol as CsaAsciiHeader.from_dicom()."""
    dataset = pydicom.dcmread(dicom_path)
    assert read_protocol(dataset) == CsaAsciiHeader.from_dicom(dataset).parsed


def test_reads_the_example_dicom():
    """The example DICOM gives the same protocol as its series header."""
    dataset = pydicom.dcmread(fetch_example_dicom_or_skip())
    series_header = CsaHeader.from_dicom(dataset, "series").read()
    assert read_protocol(dataset) == series_header["MrPhoenixProtocol"]["value"]


@pytest.mark.parametrize("vr", ["OB", "UN"])
def test_reads_the_classic_xa_protocol(vr):
    """A classic XA file keeps the protocol at the top level of the dataset."""
    dataset = add_classic_xa_protocol(Dataset(), build_protocol("classic"), vr)
    assert read_protocol(dataset) == {"tProtocolName": "classic"}


def test_finds_the_classic_xa_protocol_through_its_private_creator():
    """The protocol is found when its block is not at the usual (0021,10xx)."""
    dataset = Dataset()
    dataset.private_block(SDS_GROUP, "SOME OTHER CREATOR", create=True).add_new(PROTOCOL_TEXT_OFFSET, "OB", b"other")
    add_classic_xa_protocol(dataset, build_protocol("classic"))
    assert (SDS_GROUP, 0x1119) in dataset
    assert read_protocol(dataset) == {"tProtocolName": "classic"}


def test_reads_the_older_mr_protocol_tag():
    """A VA or early VB series header keeps the protocol in MrProtocol and has no MrPhoenixProtocol."""
    dataset = add_series_header(Dataset(), build_csa2_tag("MrProtocol", [build_protocol("older tag")]))
    assert read_protocol(dataset) == {"tProtocolName": "older tag"}


def test_prefers_mr_phoenix_protocol_to_mr_protocol():
    """With both tags set, the protocol is the one that CsaHeader.read() parses."""
    dataset = add_series_header(
        Dataset(),
        build_csa2_tag("MrProtocol", [build_protocol("older tag")]),
        build_csa2_tag("MrPhoenixProtocol", [build_protocol("series header")]),
    )
    assert read_protocol(dataset) == {"tProtocolName": "series header"}


def test_tries_the_places_in_order():
    """The series header comes before XA Enhanced, which comes before classic XA."""
    dataset = add_classic_xa_protocol(Dataset(), build_protocol("classic"))
    assert read_protocol(dataset) == {"tProtocolName": "classic"}
    add_xa_enhanced_protocol(dataset, build_protocol("enhanced"))
    assert read_protocol(dataset) == {"tProtocolName": "enhanced"}
    add_series_header(dataset, build_csa2_tag("MrPhoenixProtocol", [build_protocol("series header")]))
    assert read_protocol(dataset) == {"tProtocolName": "series header"}


#: Tags of series headers that hold no protocol, by what is missing.
TAGS_WITHOUT_PROTOCOL = {
    "no tags": [],
    "no protocol tag": [build_csa2_tag("UsedPatientWeight", [b"70"], vr="IS")],
    "protocol tags without items": [build_csa2_tag("MrPhoenixProtocol", []), build_csa2_tag("MrProtocol", [])],
    "protocol tags with an empty item": [
        build_csa2_tag("MrPhoenixProtocol", [b""]),
        build_csa2_tag("MrProtocol", [b"\x00"]),
    ],
}


@pytest.mark.parametrize("tags", TAGS_WITHOUT_PROTOCOL.values(), ids=TAGS_WITHOUT_PROTOCOL.keys())
def test_goes_on_after_a_series_header_without_protocol(tags):
    """A series header that holds no protocol does not hide one kept elsewhere."""
    dataset = add_series_header(Dataset(), *tags)
    assert read_protocol(dataset) is None
    add_classic_xa_protocol(dataset, build_protocol("classic"))
    assert read_protocol(dataset) == {"tProtocolName": "classic"}


def test_goes_on_after_an_empty_xa_enhanced_protocol():
    """An empty protocol element of an Enhanced file counts as no protocol."""
    dataset = add_xa_enhanced_protocol(Dataset(), b"")
    assert read_protocol(dataset) is None
    add_classic_xa_protocol(dataset, build_protocol("classic"))
    assert read_protocol(dataset) == {"tProtocolName": "classic"}


@pytest.mark.parametrize("empty_value", [None, b""])
def test_returns_none_for_an_empty_classic_xa_protocol(empty_value):
    """An empty protocol element of a classic file counts as no protocol."""
    assert read_protocol(add_classic_xa_protocol(Dataset(), empty_value)) is None


def test_returns_none_without_any_protocol():
    """A dataset without Siemens elements has no protocol."""
    assert read_protocol(Dataset()) is None


def test_returns_none_when_the_sds_block_has_no_protocol():
    """An SDS block that holds other elements only, as in XA structured reports, has no protocol."""
    dataset = Dataset()
    dataset.private_block(SDS_GROUP, SDS_CREATOR, create=True).add_new(0x01, "IS", "72")
    assert read_protocol(dataset) is None


#: Datasets whose first protocol is invalid, by the place it is in.
DATASETS_WITH_INVALID_PROTOCOL = {
    "MrPhoenixProtocol": add_series_header(
        Dataset(),
        build_csa2_tag("MrPhoenixProtocol", [INVALID_PROTOCOL]),
        build_csa2_tag("MrProtocol", [build_protocol("older tag")]),
    ),
    "MrProtocol": add_series_header(Dataset(), build_csa2_tag("MrProtocol", [INVALID_PROTOCOL])),
    "XA Enhanced": add_xa_enhanced_protocol(Dataset(), INVALID_PROTOCOL),
    "classic XA": add_classic_xa_protocol(Dataset(), INVALID_PROTOCOL),
}


@pytest.mark.parametrize("dataset", DATASETS_WITH_INVALID_PROTOCOL.values(), ids=DATASETS_WITH_INVALID_PROTOCOL.keys())
def test_invalid_protocol_raises(dataset):
    """A protocol that is there but cannot be parsed is an error, not a reason to look elsewhere."""
    with pytest.raises(AscconvParseError):
        read_protocol(dataset)


def test_truncated_series_header_raises():
    """A series header that cannot be read raises, as CsaHeader.read() does."""
    dataset = Dataset()
    csa_block = dataset.private_block(CSA_GROUP, CSA_CREATOR, create=True)
    csa_block.add_new(SERIES_HEADER_OFFSET, "OB", RSFMRI_CSA_SERIES_HEADER_INFO.read_bytes()[:1000])
    with pytest.raises(CsaReadError):
        read_protocol(dataset)


@pytest.mark.parametrize("tag_name", ["MrPhoenixProtocol", "MrProtocol"])
@pytest.mark.parametrize(("values", "vr", "type_name"), [([b"a", b"b"], "UN", "list"), ([b"0"], "IS", "int")])
def test_non_text_series_header_protocol_raises(tag_name, values, vr, type_name):
    """A protocol tag with several values or a number, even zero, is refused by name."""
    dataset = add_series_header(Dataset(), build_csa2_tag(tag_name, values, vr))
    with pytest.raises(CsaReadError, match=f"{tag_name}.*{type_name}"):
        read_protocol(dataset)


@pytest.mark.parametrize(("vr", "value", "type_name"), [("US", 0, "int"), ("LO", ["a", "b"], "MultiValue")])
def test_non_text_classic_xa_protocol_raises(vr, value, type_name):
    """A classic protocol element without text or bytes is refused, naming the type found."""
    with pytest.raises(CsaReadError, match=type_name):
        read_protocol(add_classic_xa_protocol(Dataset(), value, vr))


def test_from_dicom_methods_still_ignore_classic_xa():
    """Code may take None from either from_dicom() to mean "not this format", so both keep returning it."""
    dataset = add_classic_xa_protocol(Dataset(), build_protocol("classic"))
    assert CsaHeader.from_dicom(dataset, "series") is None
    assert CsaAsciiHeader.from_dicom(dataset) is None
