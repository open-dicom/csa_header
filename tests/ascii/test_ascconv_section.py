"""Tests for parse_ascconv() finding the ASCCONV section in a longer text."""

from __future__ import annotations

import re

import pytest

from csa_header.ascii.ascconv import AscconvParseError, parse_ascconv
from tests.ascii.fixtures import TEST_ASCCONV_FILE

#: String delimiter of the protocols in CSA headers.
CSA_DELIMITER = '""'


def break_every_other_line_with_crlf(text: str) -> str:
    """Return `text` with every other line break turned into CRLF, starting with the first."""
    lines = text.split("\n")
    line_breaks = ["\r\n" if index % 2 == 0 else "\n" for index in range(len(lines) - 1)]
    return "".join(line + line_break for line, line_break in zip(lines, [*line_breaks, ""], strict=True))


#: Ways a protocol exported on Windows may reach the parser, given its text with LF line breaks.
WINDOWS_LINE_BREAKS = {
    "CRLF on every line": lambda text: text.replace("\n", "\r\n"),
    "CRLF on the BEGIN line alone": lambda text: re.sub(r"(### ASCCONV BEGIN [^\n]*)\n", r"\1\r\n", text),
    "CRLF on every other line": break_every_other_line_with_crlf,
}


@pytest.mark.parametrize("convert", WINDOWS_LINE_BREAKS.values(), ids=WINDOWS_LINE_BREAKS)
def test_windows_line_breaks_change_nothing(convert):
    """A protocol whose lines end in CRLF parses to what it parses to with LF, BEGIN attributes included."""
    text = TEST_ASCCONV_FILE.read_text()
    converted_text = convert(text)
    assert re.search(r"### ASCCONV BEGIN [^\n]*\r\n", converted_text)
    assert parse_ascconv(converted_text, CSA_DELIMITER) == parse_ascconv(text, CSA_DELIMITER)


def test_crlf_in_a_string_is_one_line_break():
    """A string that spans lines ending in CRLF holds one LF for each line break."""
    text = '### ASCCONV BEGIN ###\r\ntA\t = \t""first\r\nsecond""\r\n### ASCCONV END ###\r\n'
    assert parse_ascconv(text, CSA_DELIMITER) == ({"tA": "first\nsecond"}, {})


def test_crlf_counts_as_one_line_in_errors():
    """An error in a section whose lines end in CRLF names the line as an editor counts it."""
    text = "### ASCCONV BEGIN ###\r\nlA\t = \t1\r\nlB\t = \tnot_a_value\r\n### ASCCONV END ###\r\n"
    with pytest.raises(AscconvParseError, match=r"^Line 2 "):
        parse_ascconv(text, CSA_DELIMITER)


def test_first_of_two_sections_is_returned():
    """A text with two sections gives the first one, and nothing of the second."""
    text = (
        "### ASCCONV BEGIN object=first ###\nlA\t = \t1\n### ASCCONV END ###\n"
        "### ASCCONV BEGIN object=second ###\nlB\t = \t2\n### ASCCONV END ###\n"
    )
    assert parse_ascconv(text, CSA_DELIMITER) == ({"lA": 1}, {"object": "first"})


def test_section_ends_at_the_first_end_marker_after_its_begin_line():
    """Text between the first END marker and a later one is not part of the section."""
    text = "### ASCCONV BEGIN ###\nlA\t = \t1\n### ASCCONV END ###\nlB\t = \t2\n### ASCCONV END ###\n"
    assert parse_ascconv(text, CSA_DELIMITER) == ({"lA": 1}, {})


def test_end_marker_before_the_begin_line_is_ignored():
    """An END marker before the BEGIN line does not end the section."""
    text = "\n### ASCCONV END ###\n### ASCCONV BEGIN ###\nlA\t = \t1\n### ASCCONV END ###\n"
    assert parse_ascconv(text, CSA_DELIMITER) == ({"lA": 1}, {})


def test_malformed_begin_line_is_skipped():
    """A BEGIN marker whose line is malformed does not hide the section after it."""
    text = "### ASCCONV BEGIN without an end\n### ASCCONV BEGIN ###\nlA\t = \t1\n### ASCCONV END ###\n"
    assert parse_ascconv(text, CSA_DELIMITER) == ({"lA": 1}, {})


def test_default_delimiter_is_a_single_quote():
    """Without a delimiter, strings are quoted with one double quote, and may span lines."""
    text = '### ASCCONV BEGIN ###\ntA\t = \t"x\ny"\n### ASCCONV END ###\n'
    assert parse_ascconv(text) == ({"tA": "x\ny"}, {})
