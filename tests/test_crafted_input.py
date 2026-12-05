"""Tests that crafted or corrupted input fails fast instead of exhausting time or memory."""

from __future__ import annotations

import struct

import pytest

from csa_header.ascii.ascconv import MAX_ASCCONV_INDEX_GAP, AscconvParseError, parse_ascconv_text
from csa_header.exceptions import CsaReadError
from csa_header.header import CsaHeader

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
