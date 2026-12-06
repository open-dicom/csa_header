"""Tests that crafted or corrupted input fails fast instead of exhausting time or memory."""

from __future__ import annotations

import struct
import subprocess
import sys
import time

import pytest

import csa_header
from csa_header.ascii.ascconv import (
    MAX_ASCCONV_INDEX_GAP,
    MAX_ASCCONV_PADDING_ENTRIES,
    MAX_ASCCONV_PATH_DEPTH,
    AscconvParseError,
    parse_ascconv,
    parse_ascconv_text,
)
from csa_header.ascii.header import CsaAsciiHeader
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


#: Longest a crafted protocol may take to be read or refused, in seconds.
#: Before 2.3.1 each timed input below took about 5 seconds or more.
MAX_CRAFTED_READ_SECONDS = 1.0

#: Runs of the ambiguous BEGIN-line input. Each run multiplied the old section
#: pattern's work by about 8: 8 runs took about 5 seconds, 14 never returned.
AMBIGUOUS_BEGIN_RUNS = 8

#: BEGIN markers in the input that has no END marker. 8,000 took 6.3 seconds
#: before 2.3.1, and the time quadrupled when the count doubled.
REPEATED_BEGIN_MARKERS = 8_000

#: Nesting depth of the deeply nested inputs. Before 2.3.1, Python 3.11 to
#: 3.13 refused to parse it as Python source with RecursionError or
#: MemoryError.
DEEP_NESTING_LEVELS = 20_000

#: Lists the protocol padding budget allows, when each line pads its own list
#: by the most one line may.
LISTS_AT_PADDING_BUDGET = MAX_ASCCONV_PADDING_ENTRIES // MAX_ASCCONV_INDEX_GAP


def wrap_in_ascconv_section(lines: str) -> str:
    """
    Wrap ASCCONV lines in the BEGIN and END lines of a protocol section.

    Parameters
    ----------
    lines : str
        ASCCONV assignment lines

    Returns
    -------
    str
        The protocol text
    """
    return f"### ASCCONV BEGIN ###\n{lines}\n### ASCCONV END ###"


def build_protocol_header(protocol: str, vr: str = "UN") -> bytes:
    """
    Build a CSA type 2 header whose MrPhoenixProtocol tag holds `protocol`.

    Parameters
    ----------
    protocol : str
        Protocol text, null-terminated in the header
    vr : str, optional
        Value representation of the tag

    Returns
    -------
    bytes
        Raw CSA header
    """
    return build_csa2_header_with_value("MrPhoenixProtocol", vr, protocol.encode("latin-1") + b"\x00")


def time_refused_read(raw: bytes) -> float:
    """
    Read `raw`, expecting AscconvParseError, and return how long that took.

    Parameters
    ----------
    raw : bytes
        Raw CSA header holding a malformed protocol

    Returns
    -------
    float
        Seconds the refused read took
    """
    started = time.perf_counter()
    with pytest.raises(AscconvParseError):
        CsaHeader(raw).read()
    return time.perf_counter() - started


def test_ambiguous_begin_line_is_refused_quickly():
    """A BEGIN line the section pattern could split many ways is refused at once."""
    protocol = "### ASCCONV BEGIN x" + "=bbbbbbbbbb" * AMBIGUOUS_BEGIN_RUNS + "!"
    assert time_refused_read(build_protocol_header(protocol)) < MAX_CRAFTED_READ_SECONDS


def test_begin_markers_without_end_are_refused_quickly():
    """Many BEGIN markers and no END marker are refused in linear time."""
    protocol = "### ASCCONV BEGIN ###\n" * REPEATED_BEGIN_MARKERS
    assert time_refused_read(build_protocol_header(protocol)) < MAX_CRAFTED_READ_SECONDS


def test_begin_attribute_with_two_equals_signs_raises_ascconv_parse_error():
    """A BEGIN-line attribute must be one name=value pair (a=bb=c raised ValueError)."""
    protocol = "### ASCCONV BEGIN a=bb=c ###\nlA\t = \t1\n### ASCCONV END ###"
    with pytest.raises(AscconvParseError):
        CsaHeader(build_protocol_header(protocol)).read()


def test_numeric_protocol_tag_raises_csa_read_error():
    """A protocol tag holding one number raises CsaReadError (it raised TypeError)."""
    raw = build_csa2_header_with_value("MrPhoenixProtocol", "IS", b"5\x00")
    with pytest.raises(CsaReadError, match="the number 5"):
        CsaHeader(raw).read()


def test_deeply_nested_path_raises_ascconv_parse_error():
    """A path too deep for Python's parser raises AscconvParseError (it raised RecursionError)."""
    line = "s" + ".a" * DEEP_NESTING_LEVELS + "\t = \t1"
    with pytest.raises(AscconvParseError):
        CsaHeader(build_protocol_header(wrap_in_ascconv_section(line))).read()


def test_deeply_nested_value_raises_ascconv_parse_error():
    """A value too deep for Python's parser raises AscconvParseError (it raised MemoryError)."""
    line = "lA\t = \t" + "-" * DEEP_NESTING_LEVELS + "1"
    with pytest.raises(AscconvParseError):
        CsaHeader(build_protocol_header(wrap_in_ascconv_section(line))).read()


#: Steps of the path that crashed the Python 3.10 interpreter with a
#: segmentation fault inside Python's own parser, before 2.4.0.
INTERPRETER_CRASH_PATH_STEPS = 131_593

#: Longest the child process reading the crash input may take, in seconds.
CRASH_CHILD_TIMEOUT_SECONDS = 60

#: What the child process prints when the crash input raises AscconvParseError.
CRASH_CHILD_REFUSED_OUTPUT = "AscconvParseError"

#: Script the child process runs: it parses the crash input and reports the
#: AscconvParseError it expects.
CRASH_CHILD_SCRIPT = f"""
from csa_header.ascii.ascconv import AscconvParseError, parse_ascconv

line = "s" + ".a" * {INTERPRETER_CRASH_PATH_STEPS} + " = 1"
protocol = "### ASCCONV BEGIN ###\\n" + line + "\\n### ASCCONV END ###"
try:
    parse_ascconv(protocol, '""')
except AscconvParseError:
    print("{CRASH_CHILD_REFUSED_OUTPUT}")
"""


def test_path_that_crashed_python_310_raises_ascconv_parse_error():
    """
    The path that crashed Python 3.10 raises AscconvParseError on every Python.

    It runs in a child process, so that a regression crashes the child and
    fails this test instead of crashing the test run.
    """
    completed = subprocess.run(  # noqa: S603 (runs this Python on a fixed script)
        [sys.executable, "-c", CRASH_CHILD_SCRIPT],
        capture_output=True,
        text=True,
        timeout=CRASH_CHILD_TIMEOUT_SECONDS,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr[-2000:]
    assert completed.stdout.strip() == CRASH_CHILD_REFUSED_OUTPUT


def test_path_at_depth_limit_parses():
    """A path exactly MAX_ASCCONV_PATH_DEPTH steps deep still parses."""
    steps_after_name = MAX_ASCCONV_PATH_DEPTH - 1
    parsed = parse_ascconv_text("s" + ".a" * steps_after_name + "\t = \t1")
    node = parsed["s"]
    for _ in range(steps_after_name):
        node = node["a"]
    assert node == 1


def test_path_past_depth_limit_raises():
    """A path one step deeper than MAX_ASCCONV_PATH_DEPTH is refused."""
    with pytest.raises(AscconvParseError, match="deep"):
        parse_ascconv_text("s" + ".a" * MAX_ASCCONV_PATH_DEPTH + "\t = \t1")


def test_nul_byte_in_protocol_raises_ascconv_parse_error():
    """A NUL byte in the protocol raises AscconvParseError (ValueError on Python 3.10)."""
    protocol = wrap_in_ascconv_section("lA\t = \t1\x00")
    with pytest.raises(AscconvParseError, match="NUL byte"):
        _ = CsaAsciiHeader(protocol).parsed


def build_padded_lists_protocol(n_lists: int) -> str:
    """
    Build ASCCONV lines that each pad a list of their own as far as one line may.

    Parameters
    ----------
    n_lists : int
        Number of lines, and of lists

    Returns
    -------
    str
        The ASCCONV lines
    """
    return "\n".join(f"alList{i_list}[{MAX_ASCCONV_INDEX_GAP}]\t = \t1" for i_list in range(n_lists))


def test_padding_up_to_protocol_budget_parses():
    """Padding that uses exactly MAX_ASCCONV_PADDING_ENTRIES still parses."""
    parsed = parse_ascconv_text(build_padded_lists_protocol(LISTS_AT_PADDING_BUDGET))
    assert len(parsed) == LISTS_AT_PADDING_BUDGET


def test_padding_past_protocol_budget_raises():
    """The padding budget covers the whole protocol, though each list alone is within the per-line limit."""
    with pytest.raises(AscconvParseError, match="padding"):
        parse_ascconv_text(build_padded_lists_protocol(LISTS_AT_PADDING_BUDGET + 1))


#: Hex digits of the crafted huge integers. Hex literals have no digit limit,
#: but turning 3,600 hex digits (about 4,335 decimal digits) into text exceeds
#: Python's 4,300-digit limit and raises ValueError.
HUGE_HEX_DIGITS = 3_600

#: Nesting depth of the crafted index expression: shallow enough for Python's
#: parser, too deep for ast.unparse to print back as text.
NESTED_EXPRESSION_LEVELS = 1_000

#: ASCCONV lines whose error message could not be built, so read() raised
#: RecursionError or ValueError instead. The last two failed on Python 3.14
#: and later only, where an AST node prints its fields.
LINES_THAT_BROKE_ERROR_MESSAGES = {
    "deeply nested index": "sA[" + "-" * NESTED_EXPRESSION_LEVELS + "1]\t = \t1",
    "huge negative index": "sA[-0x" + "f" * HUGE_HEX_DIGITS + "]\t = \t1",
    "huge index": "sA[0x" + "f" * HUGE_HEX_DIGITS + "]\t = \t1",
    "huge number as the path": "(0x" + "f" * HUGE_HEX_DIGITS + ").lA\t = \t1",
    "huge number after a plus sign": "lA\t = \t+0x" + "f" * HUGE_HEX_DIGITS,
}


@pytest.mark.parametrize("line", LINES_THAT_BROKE_ERROR_MESSAGES.values(), ids=LINES_THAT_BROKE_ERROR_MESSAGES.keys())
def test_error_message_of_crafted_line_is_built(line: str):
    """A crafted line raises AscconvParseError, whose message never prints the crafted expression."""
    with pytest.raises(AscconvParseError):
        CsaHeader(build_protocol_header(wrap_in_ascconv_section(line))).read()
