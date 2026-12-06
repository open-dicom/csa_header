"""Tests for the ASCCONV grammar: what parse_ascconv_text accepts, what it refuses, and how it says so."""

from __future__ import annotations

import re
import warnings

import pytest

from csa_header.ascii import ascconv
from csa_header.ascii.ascconv import (
    MAX_ASCCONV_INDEX_GAP,
    MAX_ASCCONV_PADDING_ENTRIES,
    MAX_ASCCONV_PATH_DEPTH,
    AscconvParseError,
    parse_ascconv_text,
)

#: String delimiter of the protocols in CSA headers and XA Enhanced DICOMs.
CSA_DELIMITER = '""'

#: Longest an error message may be, whatever the length of the line it is about.
MAX_ERROR_MESSAGE_LENGTH = 400

#: Length of the crafted value in the error message length test.
LONG_VALUE_LENGTH = 100_000

#: Digits of a decimal integer too long for Python to convert without raising
#: (its default limit is 4,300 digits).
TOO_MANY_DECIMAL_DIGITS = 5_000


def parse_csa_text(text: str) -> dict:
    """
    Parse ASCCONV `text` with the string delimiter of CSA headers.

    Parameters
    ----------
    text : str
        ASCCONV lines

    Returns
    -------
    dict
        The parsed protocol
    """
    return parse_ascconv_text(text, CSA_DELIMITER)


#: Assignments in the forms real protocols write, and what each parses to.
ACCEPTED_LINES = {
    "decimal integer": ("lA\t = \t5", {"lA": 5}),
    "negative integer": ("lA\t = \t-4", {"lA": -4}),
    "hexadecimal integer": ("ulA\t = \t0x1f", {"ulA": 31}),
    "upper-case hexadecimal integer": ("ulA\t = \t0X1F", {"ulA": 31}),
    "negative hexadecimal integer": ("lA\t = \t-0x10", {"lA": -16}),
    "float": ("dA\t = \t0.917683601379", {"dA": 0.917683601379}),
    "negative float": ("dA\t = \t-20.03015269", {"dA": -20.03015269}),
    "float with an exponent": ("dA\t = \t-6.63344981149e-005", {"dA": -6.63344981149e-005}),
    "float without a fraction": ("dA\t = \t1.", {"dA": 1.0}),
    "float without a whole part": ("dA\t = \t.5", {"dA": 0.5}),
    "integer with an exponent": ("dA\t = \t1e5", {"dA": 100000.0}),
    "integer with a signed exponent": ("dA\t = \t1e+5", {"dA": 100000.0}),
    "float with a signed exponent": ("dA\t = \t2.5e+006", {"dA": 2500000.0}),
    "upper-case exponent": ("dA\t = \t1E5", {"dA": 100000.0}),
    "string": ('tA\t = \t""ep2d_bold""', {"tA": "ep2d_bold"}),
    "empty string": ('tA\t = \t""""', {"tA": ""}),
    "string holding a quote": ('tA\t = \t""a"b""', {"tA": 'a"b'}),
    "string holding backslashes": ('tA\t = \t""%SiemensSeq%\\ep2d_diff""', {"tA": "%SiemensSeq%\\ep2d_diff"}),
    "string holding a hash": ('tA\t = \t""a # b""', {"tA": "a # b"}),
    "string in single quotes": ('tA\t = \t"hello"', {"tA": "hello"}),
    "comment after the value": ("lA\t = \t0x41    # 'A'", {"lA": 0x41}),
    "comment without spaces": ("lA=1#c", {"lA": 1}),
    "spaces before the equals sign (XA)": ("sA.lB                   = 1", {"sA": {"lB": 1}}),
    "members and list items": ("sA.asB[2].lC\t = \t1", {"sA": {"asB": [None, None, {"lC": 1}]}}),
    "numbered member as a list index": ("sA.sComment.1\t = \t0x41", {"sA": {"sComment": [None, 0x41]}}),
    "soft keyword as a name": ("sA.type\t = \t1", {"sA": {"type": 1}}),
    "name starting with an underscore": ("_lA\t = \t1", {"_lA": 1}),
}


@pytest.mark.parametrize(("line", "expected"), ACCEPTED_LINES.values(), ids=ACCEPTED_LINES.keys())
def test_accepted_line_parses(line: str, expected: dict):
    """Each form real protocols use parses to the value Python's parser gave it."""
    parsed = parse_csa_text(line)
    assert parsed == expected
    # Equal is not enough: 1 == 1.0, so compare the types too.
    assert repr(parsed) == repr(expected)


@pytest.mark.parametrize(("line", "expected"), ACCEPTED_LINES.values(), ids=ACCEPTED_LINES.keys())
def test_fallback_parses_accepted_line_alike(line: str, expected: dict, monkeypatch: pytest.MonkeyPatch):
    """The line-by-line fallback alone gives what the whole-line expression gives."""
    never_matching_re = re.compile(r"(?!)")
    monkeypatch.setattr(ascconv, "_compile_assignment_line_re", lambda _delimiter: never_matching_re)
    assert repr(parse_csa_text(line)) == repr(expected)


def test_blank_and_comment_lines_are_skipped():
    """Blank lines, whitespace-only lines and comment lines, indented or not, add nothing."""
    text = "\n   \n# A comment\n\t# An indented comment\nlA\t = \t1\n\n"
    assert parse_csa_text(text) == {"lA": 1}


@pytest.mark.parametrize("line_break", ["\r\n", "\r"], ids=["CRLF", "CR"])
def test_carriage_returns_break_lines(line_break: str):
    """CRLF and a lone CR end a line, as they did for Python's parser."""
    text = f"lA\t = \t1{line_break}lB\t = \t2{line_break}"
    assert parse_csa_text(text) == {"lA": 1, "lB": 2}


@pytest.mark.parametrize("line_break", ["\r\n", "\r"], ids=["CRLF", "CR"])
def test_carriage_returns_count_as_one_line_break(line_break: str):
    """CRLF is one line break, not two: in a string it becomes one LF, and an error after it names the right line."""
    text = f'tA\t = \t""first{line_break}second""{line_break}'
    assert parse_csa_text(text) == {"tA": "first\nsecond"}
    with pytest.raises(AscconvParseError, match=r"^Line 3 "):
        parse_csa_text(text + "lB\t = \tnot_a_value")


def test_string_may_span_lines():
    """A delimited string may hold line breaks; the line after it is parsed as usual."""
    text = 'tA\t = \t""first\nsecond""\nlB\t = \t1'
    assert parse_csa_text(text) == {"tA": "first\nsecond", "lB": 1}


def test_string_spanning_three_lines_keeps_them_all():
    """A string that spans more than two lines keeps the lines between its first and its last."""
    assert parse_csa_text('tA\t = \t""first\nsecond\nthird""') == {"tA": "first\nsecond\nthird"}


def test_text_after_a_string_spanning_lines_is_refused():
    """Text after the close of a string that spans lines is refused, and the error names the line that holds it."""
    with pytest.raises(AscconvParseError, match=r"^Line 2 .*unexpected text after the value"):
        parse_csa_text('tA\t = \t""first\nsecond"" lB\t = \t1')


def test_line_numbers_count_the_lines_of_a_string():
    """An error after a string that spans lines names the line as counted in the protocol."""
    text = 'tA\t = \t""first\nsecond""\nlB\t = \tnot_a_value'
    with pytest.raises(AscconvParseError, match=r"^Line 3 "):
        parse_csa_text(text)


def test_default_delimiter_is_a_single_quote():
    """Without a delimiter, strings are quoted with one double quote, and may span lines."""
    assert parse_ascconv_text('tA\t = \t"x"\ntB\t = \t"y\nz"') == {"tA": "x", "tB": "y\nz"}


def test_value_starting_with_the_delimiter_is_a_delimited_string():
    """With the CSA delimiter, a value starting with "" is a delimited string, though it is not closed on its line."""
    text = 'tA\t = \t""\nlB\t = \t1""'
    assert parse_csa_text(text) == {"tA": "\nlB\t = \t1"}


#: Lines Python's parser accepted, though no ASCCONV protocol writes them.
#: Each now raises an AscconvParseError naming its line.
REFUSED_LINES = {
    "underscored integer": "lA\t = \t1_000",
    "underscored hexadecimal integer": "lA\t = \t0x_1f",
    "two assignments joined by a semicolon": "lA\t = \t1;lB\t = \t2",
    "trailing semicolon": "lA\t = \t1;",
    "bare name": "lA",
    "bare number": "1",
    "bare string": '""text""',
    "call": "print(1)",
    "augmented assignment": "lA\t += \t1",
    "annotated assignment": "lA: int\t = \t1",
    "chained assignment": "lA\t = \tlB\t = \t1",
    "tuple assignment": "lA, lB\t = \t1, 2",
    "parenthesised value": "lA\t = \t(1)",
    "parenthesised path": "(lA)\t = \t1",
    "space after the minus sign": "lA\t = \t- 1",
    "string in apostrophes": "tA\t = \t'x'",
    "string prefix": 'tA\t = \tr""x""',
    "adjacent strings": 'tA\t = \t""a"" ""b""',
    "space before an index": "sA [0]\t = \t1",
    "spaces inside an index": "sA[ 0 ]\t = \t1",
    "spaces around a member dot": "sA . lB\t = \t1",
    "hexadecimal index": "sA[0x1]\t = \t1",
    "non-ASCII name": "sÄ\t = \t1",
    "octal integer": "lA\t = \t0o17",
    "binary integer": "lA\t = \t0b1",
}

#: Lines Python's parser refused too. They must still raise AscconvParseError.
STILL_REFUSED_LINES = {
    "plus sign": "lA\t = \t+1",
    "two minus signs": "lA\t = \t--1",
    "complex number": "lA\t = \t1j",
    "leading zeros": "lA\t = \t007",
    "leading zeros in an index": "sA[007]\t = \t1",
    "name as the value": "lA\t = \tlB",
    "None as the value": "lA\t = \tNone",
    "indented assignment": "  lA\t = \t1",
    "keyword as a name": "if\t = \t1",
    "keyword before the last step": "if.lA\t = \t1",
    "two values": "lA\t = \t1 2",
    "unterminated string": 'tA\t = \t""x',
    "unterminated single-quote string": 'tA\t = \t"x',
    "text after a string": 'tA\t = \t""x""y',
    "text after a single-quote string": 'tA\t = \t"x"y',
    "missing value": "lA\t = \t",
    "incomplete exponent": "dA\t = \t1e",
    "hexadecimal prefix alone": "lA\t = \t0x",
}


@pytest.mark.parametrize(
    "line",
    [*REFUSED_LINES.values(), *STILL_REFUSED_LINES.values()],
    ids=[*REFUSED_LINES.keys(), *STILL_REFUSED_LINES.keys()],
)
def test_refused_line_raises_naming_it(line: str):
    """A line outside the ASCCONV grammar raises AscconvParseError, which names the line."""
    with pytest.raises(AscconvParseError, match=r"^Line 2 of the ASCCONV protocol"):
        parse_csa_text(f"lFirst\t = \t1\n{line}\nlLast\t = \t1")


#: Malformed lines, and the problem each error message names.
LINE_PROBLEMS = {
    "lA\t += \t1": "expected an assignment",
    "sA.if\t = \t1": "Python keyword",
    "lA\t = \tlB": "expected a number or a string",
    'tA\t = \t""x': "string is not closed",
    'tA\t = \t"x': "string is not closed",
    "lA\t = \t1;": "unexpected text after the value",
    "lA\t = \t" + "9" * TOO_MANY_DECIMAL_DIGITS: "too many digits",
}


@pytest.mark.parametrize(("line", "problem"), LINE_PROBLEMS.items())
def test_error_message_names_the_problem(line: str, problem: str):
    """Each kind of malformed line raises an error that says what is wrong with it."""
    with pytest.raises(AscconvParseError, match=problem):
        parse_csa_text(line)


def test_error_message_quotes_a_long_line_in_part():
    """An error message quotes the start of a long line, never the whole of it."""
    line = "lA\t = \t" + "x" * LONG_VALUE_LENGTH
    with pytest.raises(AscconvParseError) as caught:
        parse_csa_text(line)
    message = str(caught.value)
    assert len(message) < MAX_ERROR_MESSAGE_LENGTH
    assert "lA" in message


def test_malformed_protocol_writes_nothing_to_stderr(capfd: pytest.CaptureFixture[str]):
    """A malformed number is refused silently (Python's parser printed a SyntaxWarning on 3.12+)."""
    with warnings.catch_warnings(record=True) as caught_warnings:
        warnings.simplefilter("always")
        with pytest.raises(AscconvParseError):
            parse_csa_text("lA\t = \t1if")
    assert caught_warnings == []
    assert capfd.readouterr().err == ""


def test_nul_byte_error_names_its_line():
    """A NUL byte is refused with the number of the line that holds it."""
    with pytest.raises(AscconvParseError, match=r"^Line 2 .*NUL"):
        parse_csa_text("lA\t = \t1\nlB\t = \t2\x00\nlC\t = \t3")


def test_nul_byte_inside_a_string_is_refused():
    """A NUL byte is refused inside a string too, as Python's parser refused it."""
    with pytest.raises(AscconvParseError, match="NUL"):
        parse_csa_text('tA\t = \t""a\x00b""')


def test_too_long_decimal_integer_raises_ascconv_parse_error():
    """A decimal integer too long for Python to convert raises AscconvParseError, not ValueError."""
    with pytest.raises(AscconvParseError, match=r"^Line 1 "):
        parse_csa_text("lA\t = \t" + "9" * TOO_MANY_DECIMAL_DIGITS)


def test_longest_accepted_hexadecimal_integer_can_be_printed():
    """A hexadecimal integer of 64 digits still parses, to a number Python can write as text."""
    parsed = parse_csa_text("ulA\t = \t0x" + "f" * 64)
    assert parsed == {"ulA": 16**64 - 1}
    assert str(16**64 - 1) in repr(parsed)


def test_too_long_hexadecimal_integer_raises_ascconv_parse_error():
    """A longer hexadecimal integer is refused: from 3,572 digits on, printing the result raised ValueError."""
    for n_digits in (65, 3_572):
        for sign in ("", "-"):
            with pytest.raises(AscconvParseError, match=r"Line 1 .*too many digits"):
                parse_csa_text(f"lA\t = \t{sign}0x" + "f" * n_digits)


def test_too_long_decimal_index_raises_ascconv_parse_error():
    """A list index too long for Python to convert raises AscconvParseError, not ValueError."""
    with pytest.raises(AscconvParseError, match=r"^Line 1 "):
        parse_csa_text("sA[" + "9" * TOO_MANY_DECIMAL_DIGITS + "]\t = \t1")


@pytest.mark.parametrize("delimiter", ["", '"\n', "\r"], ids=["empty", "holds LF", "is CR"])
def test_invalid_delimiter_raises_ascconv_parse_error(delimiter: str):
    """A delimiter that is empty or holds a line break can't delimit anything."""
    with pytest.raises(AscconvParseError, match="delimiter"):
        parse_ascconv_text("lA\t = \t1", delimiter)


#: Values assigned twice to the same path, and the value each path keeps.
REPEATED_ASSIGNMENTS = {
    "integer then integer": ("lA\t = \t1\nlA\t = \t2", {"lA": 2}),
    "string then string": ('tA\t = \t""x""\ntA\t = \t""y""', {"tA": "y"}),
    "float then float": ("dA\t = \t1.5\ndA\t = \t2.5", {"dA": 2.5}),
    "integer then string": ('lA\t = \t1\nlA\t = \t""x""', {"lA": "x"}),
    "list item": ("alA[0]\t = \t1.5\nalA[0]\t = \t2", {"alA": [2]}),
}


@pytest.mark.parametrize(("text", "expected"), REPEATED_ASSIGNMENTS.values(), ids=REPEATED_ASSIGNMENTS.keys())
def test_later_assignment_of_a_value_wins(text: str, expected: dict):
    """A path assigned a value twice keeps the later value, whatever the types."""
    parsed = parse_csa_text(text)
    assert repr(parsed) == repr(expected)


def test_repeated_assignment_keeps_the_first_position():
    """A key assigned again keeps its place in the dictionary's order."""
    parsed = parse_csa_text("lA\t = \t1\nlB\t = \t2\nlA\t = \t3")
    assert list(parsed.items()) == [("lA", 3), ("lB", 2)]


def test_list_padding_can_be_assigned_later():
    """A list item padded with None by a later index can be assigned afterwards."""
    parsed = parse_csa_text("alA[2]\t = \t1\nalA[0]\t = \t5")
    assert parsed == {"alA": [5, None, 1]}


def test_list_padding_can_hold_a_struct_later():
    """A padded list item can become a struct afterwards."""
    parsed = parse_csa_text("asA[2].lB\t = \t1\nasA[0].lB\t = \t5")
    assert parsed == {"asA": [{"lB": 5}, None, {"lB": 1}]}


#: Paths used as two different kinds of thing, and the kinds the error names.
CONFLICTING_ASSIGNMENTS = {
    "value over a struct": ("sA.lB\t = \t1\nsA\t = \t2", "a value", "a struct"),
    "struct over a value": ("sA\t = \t1\nsA.lB\t = \t2", "a struct", "a value"),
    "struct over a list": ("sA[0]\t = \t1\nsA.lB\t = \t2", "a struct", "a list"),
    "list over a struct": ("sA.lB\t = \t1\nsA[0]\t = \t2", "a list", "a struct"),
    "list over a value": ("sA\t = \t1\nsA[0]\t = \t2", "a list", "a value"),
    "value over a list": ("alA[0]\t = \t1\nalA\t = \t2", "a value", "a list"),
    "struct over a value, two steps up": ("sA\t = \t1\nsA.sB.lC\t = \t2", "a struct", "a value"),
    "list over a struct, two steps up": ("sA.lB\t = \t1\nsA[0].lC\t = \t2", "a list", "a struct"),
    "value over a struct in a list": ("asA[0].lB\t = \t1\nasA[0]\t = \t2", "a value", "a struct"),
}


@pytest.mark.parametrize(
    ("text", "used_as", "made"), CONFLICTING_ASSIGNMENTS.values(), ids=CONFLICTING_ASSIGNMENTS.keys()
)
def test_conflicting_use_of_a_path_raises_a_readable_error(text: str, used_as: str, made: str):
    """Using a path as a different kind of thing raises an error naming the line and both kinds."""
    with pytest.raises(AscconvParseError) as caught:
        parse_csa_text(text)
    message = str(caught.value)
    assert message.startswith("Line 2 of the ASCCONV protocol")
    assert f"as {used_as}" in message
    assert f"made it {made}" in message
    assert not re.search(r"object at 0x|<class ", message)


def test_limits_keep_their_values():
    """The limits keep the values the changelog gives; the other tests check each limit's boundary, not its value."""
    assert MAX_ASCCONV_INDEX_GAP == 1_024
    assert MAX_ASCCONV_PADDING_ENTRIES == 65_536
    assert MAX_ASCCONV_PATH_DEPTH == 64


def test_list_indices_count_toward_the_path_depth():
    """Each [index] is a step: 63 of them after the name reach the limit, and one more is refused."""
    parse_csa_text("s" + "[0]" * 63 + "\t = \t1")
    with pytest.raises(AscconvParseError, match="deep"):
        parse_csa_text("s" + "[0]" * 64 + "\t = \t1")


def test_index_gap_error_names_the_line():
    """The index gap error names the line that jumps too far."""
    gap_past_limit = MAX_ASCCONV_INDEX_GAP + 1
    with pytest.raises(AscconvParseError, match=r"^Line 2 .*past the end"):
        parse_csa_text(f"lA\t = \t1\nsA[{gap_past_limit}]\t = \t1")


def test_padding_budget_error_names_the_line():
    """The padding budget error names the line that exceeds the budget."""
    n_lines = MAX_ASCCONV_PADDING_ENTRIES // MAX_ASCCONV_INDEX_GAP + 1
    text = "\n".join(f"alList{i_list}[{MAX_ASCCONV_INDEX_GAP}]\t = \t1" for i_list in range(n_lines))
    with pytest.raises(AscconvParseError, match=f"^Line {n_lines} .*padding"):
        parse_csa_text(text)


def test_path_depth_is_checked_before_attribute_lines_are_dropped():
    """An __attribute__ line deeper than the limit is refused, not silently dropped."""
    line = "sA.__attribute__" + ".a" * MAX_ASCCONV_PATH_DEPTH + "\t = \t1"
    with pytest.raises(AscconvParseError, match="deep"):
        parse_csa_text(line)


def test_attribute_lines_are_dropped():
    """Assignments with an __attribute__ step add nothing, wherever the step is."""
    text = "sA.__attribute__.size\t = \t64\n__attribute__\t = \t1\nsB.__attribute__\t = \t2\nsA.alB[0]\t = \t1"
    assert parse_csa_text(text) == {"sA": {"alB": [1]}}
