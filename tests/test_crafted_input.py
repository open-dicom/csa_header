"""Tests that crafted or corrupted input fails fast instead of exhausting time or memory."""

from __future__ import annotations

import struct

import pytest

import csa_header
from csa_header.ascii.ascconv import MAX_ASCCONV_INDEX_GAP, AscconvParseError, parse_ascconv, parse_ascconv_text
from csa_header.exceptions import CsaError, CsaReadError
from csa_header.header import CsaHeader
from tests.fixtures import DWI_CSA_IMAGE_HEADER_INFO

#: Prefix of a CSA type 2 header: the "SV10" identifier and four unused bytes.
CSA2_PREFIX = b"SV10\x04\x03\x02\x01"

#: Valid check-bit value for a CSA tag.
CHECK_BIT = 77

#: Item length that moves the reader back to the start of the item's own header.
BACKWARDS_ITEM_LENGTH = -16

#: Item count of the crafted tag. Before the fix, every item re-read the same
#: 16 bytes, so this many items parsed "successfully" as empty strings.
CRAFTED_N_ITEMS = 10_000


def build_csa2_header_with_item_length(item_length: int) -> bytes:
    """
    Build a CSA type 2 header with one tag whose items all claim `item_length`.

    Parameters
    ----------
    item_length : int
        Length declared by the tag's first item

    Returns
    -------
    bytes
        Raw CSA header
    """
    name = b"Crafted".ljust(64, b"\x00")
    vr = b"XX\x00\x00"  # No converter, so items are kept as strings.
    vm = 0  # VM 0 means "as many values as there are items".
    tag = name + struct.pack("<i", vm) + vr + struct.pack("<3i", 0, CRAFTED_N_ITEMS, CHECK_BIT)
    item_header = struct.pack("<4i", 0, item_length, 0, 0)
    n_tags_and_unused = struct.pack("<2I", 1, CHECK_BIT)
    return CSA2_PREFIX + n_tags_and_unused + tag + item_header


def test_negative_item_length_raises():
    """A negative item length must not move the reader backwards."""
    raw = build_csa2_header_with_item_length(BACKWARDS_ITEM_LENGTH)
    with pytest.raises(CsaReadError, match="negative"):
        CsaHeader(raw).read()


def test_ascconv_index_gap_at_limit_is_accepted():
    """An index exactly MAX_ASCCONV_INDEX_GAP entries past the list's end still parses."""
    parsed = parse_ascconv_text(f"sA[{MAX_ASCCONV_INDEX_GAP}]\t = \t1")
    assert len(parsed["sA"]) == MAX_ASCCONV_INDEX_GAP + 1
    assert parsed["sA"][-1] == 1


def test_ascconv_index_gap_past_limit_raises():
    """An index further past the list's end than the limit is refused, not padded."""
    gap_past_limit = MAX_ASCCONV_INDEX_GAP + 1
    with pytest.raises(AscconvParseError, match="past the end"):
        parse_ascconv_text(f"sA[{gap_past_limit}]\t = \t1")


def test_ascconv_gap_is_measured_from_the_list_end():
    """A long list may be extended by up to the limit from its current end."""
    first_index = 10
    next_index = first_index + 1 + MAX_ASCCONV_INDEX_GAP
    parsed = parse_ascconv_text(f"sA[{first_index}]\t = \t1\nsA[{next_index}]\t = \t2")
    assert parsed["sA"][first_index] == 1
    assert parsed["sA"][next_index] == 2


#: Header bytes kept when truncating the bundled DWI image header.
TRUNCATED_HEADER_SIZES = (0, 6, 12, 100, 1000, 12000)


@pytest.mark.parametrize("n_bytes", TRUNCATED_HEADER_SIZES)
def test_truncated_header_raises_csa_read_error(n_bytes: int):
    """A truncated header raises CsaReadError (before 2.2.0 this was mostly struct.error)."""
    raw = DWI_CSA_IMAGE_HEADER_INFO.read_bytes()[:n_bytes]
    with pytest.raises(CsaReadError):
        CsaHeader(raw).read()


def build_csa2_header_with_value(name: str, vr: str, value: bytes) -> bytes:
    """
    Build a CSA type 2 header with one tag holding one item.

    Parameters
    ----------
    name : str
        Tag name
    vr : str
        Value representation
    value : bytes
        The item's raw value

    Returns
    -------
    bytes
        Raw CSA header
    """
    padding = b"\x00" * (-len(value) % 4)
    tag = name.encode().ljust(64, b"\x00") + struct.pack("<i", 1) + vr.encode().ljust(4, b"\x00")
    tag += struct.pack("<3i", 0, 1, CHECK_BIT)
    item = struct.pack("<4i", len(value), len(value), 0, 0) + value + padding
    return CSA2_PREFIX + struct.pack("<2I", 1, CHECK_BIT) + tag + item


def test_invalid_numeric_value_raises_csa_read_error_naming_the_tag():
    """A value that doesn't match its VR raises CsaReadError, still catchable as ValueError."""
    raw = build_csa2_header_with_value("EchoTime", "IS", b"NotANumber\x00")
    with pytest.raises(CsaReadError, match="'EchoTime'") as caught:
        CsaHeader(raw).read()
    assert isinstance(caught.value, ValueError)


def test_empty_protocol_tag_reads_as_none():
    """An ASCII header tag without items has the value None, like any other empty tag."""
    tag = b"MrPhoenixProtocol".ljust(64, b"\x00") + struct.pack("<i", 1) + b"UN\x00\x00"
    tag += struct.pack("<3i", 0, 0, CHECK_BIT)
    raw = CSA2_PREFIX + struct.pack("<2I", 1, CHECK_BIT) + tag
    assert CsaHeader(raw).read()["MrPhoenixProtocol"]["value"] is None


def test_multi_valued_protocol_tag_raises_csa_read_error():
    """An ASCII header tag holding several values can't be one protocol text."""
    protocol_parts = [b"### ASCCONV BEGIN ###\x00", b"### ASCCONV END ###\x00"]
    vm = 0  # VM 0 means "as many values as there are items".
    tag = b"MrPhoenixProtocol".ljust(64, b"\x00") + struct.pack("<i", vm) + b"UN\x00\x00"
    tag += struct.pack("<3i", 0, len(protocol_parts), CHECK_BIT)
    items = b"".join(
        struct.pack("<4i", len(part), len(part), 0, 0) + part + b"\x00" * (-len(part) % 4) for part in protocol_parts
    )
    raw = CSA2_PREFIX + struct.pack("<2I", 1, CHECK_BIT) + tag + items
    with pytest.raises(CsaReadError, match="holds 2 values"):
        CsaHeader(raw).read()


#: ASCCONV lines that are not valid ASCCONV, as found by fuzzing.
MALFORMED_ASCCONV_LINES = {
    "digit-named member before the end": "sA.0.lB\t = \t1",
    "empty value": "lA\t = \t",
    "keyword as a name": "sA.lambda\t = \t1",
    "unterminated string": 'tA\t = \t""x""y""',
    "name as index": "sA[lB]\t = \t1",
    "string index": 'sA["x"]\t = \t1',
    "float index": "sA[1.5]\t = \t1",
    "negative index": "sA[-1]\t = \t1",
    "slice index": "sA[1:2]\t = \t1",
}


@pytest.mark.parametrize("line", MALFORMED_ASCCONV_LINES.values(), ids=MALFORMED_ASCCONV_LINES.keys())
def test_malformed_ascconv_line_raises_ascconv_parse_error(line: str):
    """Every malformed ASCCONV line raises AscconvParseError, which is a CsaReadError."""
    protocol = f"### ASCCONV BEGIN ###\n{line}\n### ASCCONV END ###"
    with pytest.raises(AscconvParseError) as caught:
        parse_ascconv(protocol, '""')
    assert isinstance(caught.value, CsaReadError)


def test_errors_are_importable_from_the_package():
    """The errors read() raises can be imported from csa_header itself."""
    assert csa_header.CsaError is CsaError
    assert csa_header.CsaReadError is CsaReadError
    assert {"CsaError", "CsaReadError"} <= set(csa_header.__all__)


def test_exception_hierarchy():
    """One `except CsaReadError` catches every parsing error, and ValueError still catches them."""
    assert issubclass(AscconvParseError, CsaReadError)
    assert issubclass(CsaReadError, CsaError)
    assert issubclass(CsaReadError, ValueError)
