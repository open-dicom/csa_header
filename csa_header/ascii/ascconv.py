"""
Parse the "ASCCONV" meta data format found in a variety of Siemens MR files.

Many Siemens files have a private data element that includes text, sandwiched
between ``### ASCCONV`` ``BEGIN`` and ``END`` lines.

Here are some example lines from that text::

    sGroupArray.lSize	 = 	1
    sGroupArray.anMember[1]	 = 	1
    sGroupArray.sPSat.ulShape	 = 	1
    sWipMemBlock.tFree	 = 	""WIP_Identifier: WIP#919B(Fri Feb 10 09:46:48 2017)""
    sWipMemBlock.alFree.__attribute__.size	 = 	64
    sWipMemBlock.alFree[0]	 = 	2
    sDiffusion.sFreeDiffusionData.sComment.0		 = 0x41    # 'A'

Notice that the names are in Hungarian-like notation, with a lower-case prefix
giving the object type (``s`` for Struct, ``a`` for Array, ``l`` for Long).
Notice too that we can't ignore these because variables may only differ in
their prefix, as in ``tFree`` and ``alFree`` above.

Each line is blank, a ``#`` comment, or an assignment, ``path = value``, which
a ``#`` comment may follow:

* A path is a name followed by ``.member`` and ``[index]`` steps. A final
  numbered member, as in ``sComment.0`` above, is a list index too.
* A value is a decimal or hexadecimal integer or a float, each optionally
  negative, or a string. A string is quoted with the delimiter given to
  :func:`parse_ascconv_text` (doubled quotes, ``""``, in CSA headers), and may
  then span lines, or with single quotes (``"``) on one line.

Lines like ``sWipMemBlock.alFree[0] = 2`` make ``alFree`` a list, but prior
lines like ``sWipMemBlock.alFree.__attribute__.size = 64`` would make it a
struct. Assignments with an ``__attribute__`` step are therefore dropped.

The text resembles Python, and csa_header parsed it with Python's own parser
up to version 2.3. Python syntax that no protocol uses, such as ``1_000`` or
``lA = 1; lB = 2``, is now refused.
"""

from __future__ import annotations

import functools
import keyword
import re
from collections.abc import Iterator

from csa_header.ascii import messages
from csa_header.exceptions import CsaReadError

#: Text that starts an ASCCONV section's BEGIN line.
ASCCONV_BEGIN_MARKER = "### ASCCONV BEGIN"

#: Text that ends an ASCCONV section, with the line break before it.
ASCCONV_END_MARKER = "\n### ASCCONV END ###"

#: ASCCONV BEGIN line regular expression pattern: the marker, then attributes
#: that each follow whitespace and hold one ``name=value`` pair. Because each
#: attribute needs whitespace before it, a line splits into attributes one way
#: only, so matching takes linear time. The markers hold no regular expression
#: metacharacters, so they are used as they are. The line may end in CRLF, as in
#: protocols exported on Windows; :func:`_split_lines` handles CRLF after it.
ASCCONV_BEGIN_LINE_PATTERN = ASCCONV_BEGIN_MARKER + r"((?:\s+[^=\s]+=[^=\s]+)*) ###\r?\n"

#: Regular expression to match an ASCCONV BEGIN line where it starts.
ASCCONV_BEGIN_LINE_RE = re.compile(ASCCONV_BEGIN_LINE_PATTERN)

#: ASCCONV text block regular expression pattern.
ASCCONV_PATTERN = ASCCONV_BEGIN_LINE_PATTERN + r"(.*?)" + ASCCONV_END_MARKER

#: Regular expression to extract ASCCONV text block. :func:`parse_ascconv`
#: does not use it: searching text with many BEGIN lines and no END line takes
#: quadratic time, so it finds the block with string searches instead.
ASCCONV_RE = re.compile(ASCCONV_PATTERN, flags=re.M | re.S)

#: Most entries an assignment may add past the end of a list, as ``None``
#: padding. Real protocols jump at most 63 entries past a list's end (measured
#: on 8 protocols from syngo MR VB to XA60); the limit stops a crafted line such
#: as ``sA[100000000] = 1`` from allocating gigabytes.
MAX_ASCCONV_INDEX_GAP = 1024

#: Most ``None`` padding entries one protocol may add to all its lists
#: together (about 0.5 MiB). Real protocols add at most 81 (measured on the
#: five bundled protocols); the budget stops many lines that each stay under
#: :data:`MAX_ASCCONV_INDEX_GAP` from adding up to hundreds of megabytes.
MAX_ASCCONV_PADDING_ENTRIES = 65_536

#: Most steps one assignment's path may take, counting its name, each
#: ``.member`` and each ``[index]``. Real paths take at most 8 (measured on the
#: five bundled protocols); the limit stops a crafted, deeply nested path
#: early.
MAX_ASCCONV_PATH_DEPTH = 64

#: Most digits a hexadecimal integer may have. Real ones have at most 7 (measured
#: on 117,768 of them in 1,317 protocols). Python converts one of any length, but
#: from 3,572 digits on it refuses to write the number as text, so printing the
#: parsed protocol or saving it as JSON would raise ValueError.
MAX_ASCCONV_HEXADECIMAL_DIGITS = 64

#: Whitespace that may separate the parts of an assignment: spaces, tabs and
#: form feeds, as Python's parser allowed.
_WHITESPACE_PATTERN = r"[ \t\f]*"

#: A name: ASCII letters, digits and underscores, not starting with a digit.
_NAME_PATTERN = r"[A-Za-z_][A-Za-z0-9_]*"

#: A list index: a decimal integer written as Python writes one, without
#: leading zeros unless it is zero.
_INDEX_PATTERN = r"(?:[1-9][0-9]*|0+)"

#: A path: a name, ``.member`` and ``[index]`` steps, and an optional final
#: numbered member, such as ``.0``.
_PATH_PATTERN = rf"{_NAME_PATTERN}(?:\.{_NAME_PATTERN}|\[{_INDEX_PATTERN}\])*(?:\.{_INDEX_PATTERN})?"

#: The start of an assignment: its path at the start of the line, then ``=``.
_ASSIGNMENT_START_PATTERN = rf"(?P<path>{_PATH_PATTERN}){_WHITESPACE_PATTERN}={_WHITESPACE_PATTERN}"

#: A number: an optional minus sign, then a hexadecimal integer, a float or a
#: decimal integer, each written as Python writes one but without underscores.
_NUMBER_PATTERN = (
    r"(?P<negative>-)?(?:"
    r"0[xX](?P<hexadecimal>[0-9a-fA-F]+)"
    r"|(?P<float>(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[0-9]+[eE][+-]?[0-9]+)"
    r"|(?P<decimal>[1-9][0-9]*|0+)"
    r")"
)

#: The quote mark of a string in single quotes.
_SINGLE_QUOTE = '"'

#: A string in single quotes: no quote inside, and no line break.
_SINGLE_QUOTED_STRING_PATTERN = r'"(?P<single_quoted>[^"]*)"'

#: What may follow a value on its line: whitespace, then an optional comment.
_LINE_END_PATTERN = rf"{_WHITESPACE_PATTERN}(?:#.*)?"

#: Regular expression to match the start of an assignment.
_ASSIGNMENT_START_RE = re.compile(_ASSIGNMENT_START_PATTERN)

#: Regular expression to match a number where a value starts.
_NUMBER_RE = re.compile(_NUMBER_PATTERN)

#: Regular expression to match what may follow a value on its line. A whole
#: line it matches is blank or a comment.
_LINE_END_RE = re.compile(_LINE_END_PATTERN)

#: Names Python reserves. Python's parser refused them as ASCCONV names, and
#: they are still refused.
_PYTHON_KEYWORDS = frozenset(keyword.kwlist)

#: Path step of the assignments that are dropped.
_ATTRIBUTE_STEP = "__attribute__"

#: Names a path step must be checked for: one is refused, the other dropped.
_NAMES_TO_CHECK = _PYTHON_KEYWORDS | {_ATTRIBUTE_STEP}

#: Characters a list index step starts with, telling it apart from a name.
_DIGITS = "0123456789"

#: Most characters of a line an error message quotes.
_MAX_QUOTED_CHARACTERS = 80

#: Marks a line an error message quotes in part.
_TRUNCATION_MARK = "..."

#: How error messages name each kind of thing a path may hold.
_KIND_NAMES: dict[type, str] = {dict: "a struct", list: "a list"}

#: How error messages name a number or string a path holds.
_VALUE_KIND_NAME = "a value"

#: One step of a path: a dict key, or a list index.
_PathStep = str | int

#: A value an assignment holds.
_AscconvValue = int | float | str


class AscconvParseError(CsaReadError):
    """
    Error parsing ascconv file.

    A subclass of :class:`~csa_header.exceptions.CsaReadError`, so one
    ``except CsaReadError`` catches every parsing error.
    """


class _PaddingBudget:
    """
    Count the ``None`` padding entries one protocol may still add to its lists.
    """

    def __init__(self) -> None:
        self.remaining = MAX_ASCCONV_PADDING_ENTRIES

    def spend(self, n_entries: int, line_number: int) -> None:
        """
        Take `n_entries` padding entries from the budget.

        Parameters
        ----------
        n_entries : int
            Padding entries one assignment adds to a list
        line_number : int
            Line of the assignment, for the error message

        Raises
        ------
        AscconvParseError
            Fewer than `n_entries` entries are left
        """
        if n_entries > self.remaining:
            message = messages.PADDING_BUDGET_EXCEEDED.format(
                line_number=line_number, max_entries=MAX_ASCCONV_PADDING_ENTRIES
            )
            raise AscconvParseError(message)
        self.remaining -= n_entries


def _quote_in_part(text: str) -> str:
    """
    Quote the start of `text` for an error message.

    Parameters
    ----------
    text : str
        Text from the protocol, of any length

    Returns
    -------
    str
        The ``repr`` of at most :data:`_MAX_QUOTED_CHARACTERS` characters of
        `text`, marked if `text` is longer
    """
    if len(text) <= _MAX_QUOTED_CHARACTERS:
        return repr(text)
    return repr(text[:_MAX_QUOTED_CHARACTERS]) + _TRUNCATION_MARK


def _invalid_line_error(line_number: int, line: str, problem: str) -> AscconvParseError:
    """
    Create the error for a line outside the ASCCONV grammar.

    Parameters
    ----------
    line_number : int
        Number of the line, from 1 at the first line of the protocol
    line : str
        The line
    problem : str
        What is wrong with it, one of the problems in :mod:`messages`

    Returns
    -------
    AscconvParseError
        The error to raise
    """
    excerpt = _quote_in_part(line)
    message = messages.INVALID_LINE.format(line_number=line_number, problem=problem, excerpt=excerpt)
    return AscconvParseError(message)


def _format_path(steps: list[_PathStep]) -> str:
    """
    Write `steps` as an ASCCONV path, for an error message.

    Parameters
    ----------
    steps : list[str | int]
        Dict keys and list indices

    Returns
    -------
    str
        Such as ``sA.asB[0]``
    """
    path = "".join(f"[{step}]" if isinstance(step, int) else f".{step}" for step in steps)
    return path.removeprefix(".")


def _kind_name(node: object) -> str:
    """
    Name the kind of thing `node` is in an error message.

    Parameters
    ----------
    node : object
        A dict, a list, or a value

    Returns
    -------
    str
        ``"a struct"``, ``"a list"`` or ``"a value"``
    """
    return _KIND_NAMES.get(type(node), _VALUE_KIND_NAME)


def _split_last_step(path: str) -> tuple[str, str]:
    """
    Split a path the grammar matched into its parent's path and its last step.

    Parameters
    ----------
    path : str
        The path, such as ``sA.asB[2]``

    Returns
    -------
    tuple[str, str]
        The parent's path (empty for a name alone) and the last step's text,
        such as ``("sA.asB", "2")``
    """
    if path[-1] == "]":
        bracket_index = path.rindex("[")
        return path[:bracket_index], path[bracket_index + 1 : -1]
    parent_path, _, last_step_text = path.rpartition(".")
    return parent_path, last_step_text


def _split_path(path: str, line: str, line_number: int) -> list[_PathStep] | None:
    """
    Split a path the grammar matched into dict keys and list indices.

    Parameters
    ----------
    path : str
        The path, such as ``sA.asB[2].lC``
    line : str
        The line, for error messages
    line_number : int
        Number of the line, for error messages

    Returns
    -------
    list[str | int] or None
        The steps, such as ``['sA', 'asB', 2, 'lC']``, or None if the
        assignment is dropped because a step is ``__attribute__``

    Raises
    ------
    AscconvParseError
        The path uses a Python keyword as a name, or has an index too long to
        convert
    """
    step_texts = path.replace("]", "").replace("[", ".").split(".")
    if not _PYTHON_KEYWORDS.isdisjoint(step_texts):
        raise _invalid_line_error(line_number, line, messages.KEYWORD_AS_NAME)
    if _ATTRIBUTE_STEP in step_texts:
        return None
    return [_parse_step(step_text, line, line_number) for step_text in step_texts]


def _parse_step(step_text: str, line: str, line_number: int) -> _PathStep:
    """
    Turn the text of one path step into a dict key or a list index.

    Parameters
    ----------
    step_text : str
        A name, or the digits of an index
    line : str
        The line, for error messages
    line_number : int
        Number of the line, for error messages

    Returns
    -------
    str or int
        The name, or the index

    Raises
    ------
    AscconvParseError
        The index has too many digits to convert
    """
    if step_text[0] not in _DIGITS:
        return step_text
    try:
        return int(step_text)
    except ValueError as error:
        # Python refuses to convert a decimal integer of more than 4,300 digits.
        raise _invalid_line_error(line_number, line, messages.TOO_MANY_DIGITS) from error


def _conflict_error(path: str, used_as: str, existing_node: object, line_number: int) -> AscconvParseError:
    """
    Create the error for a path used as another kind of thing than before.

    Parameters
    ----------
    path : str
        The path, up to the step in conflict
    used_as : str
        What the line uses it as: ``"a struct"``, ``"a list"`` or ``"a value"``
    existing_node : object
        What an earlier line made it
    line_number : int
        Line of the assignment

    Returns
    -------
    AscconvParseError
        The error to raise
    """
    message = messages.PATH_CONFLICT.format(
        line_number=line_number,
        path=_quote_in_part(path),
        used_as=used_as,
        made=_kind_name(existing_node),
    )
    return AscconvParseError(message)


class _ProtocolBuilder:
    """
    Build a parsed protocol's nested dicts and lists, one assignment at a time.
    """

    def __init__(self) -> None:
        self.protocol: dict = {}
        self._padding_budget = _PaddingBudget()
        # The struct or list each parent path seen so far leads to. A struct or
        # list stays where it is once created, so lines assigning to the
        # members of one struct walk its path only once.
        self._containers: dict[str, dict | list] = {"": self.protocol}

    def assign(self, path: str, value: _AscconvValue, line: str, line_number: int) -> None:
        """
        Assign `value` to `path`, creating the structs and lists on the way.

        A value assigned again replaces the earlier value, and a list item
        that is ``None`` padding may be assigned later. Assignments with an
        ``__attribute__`` step are dropped.

        Parameters
        ----------
        path : str
            A path the grammar matched, such as ``sA.asB[2].lC``
        value : int or float or str
            The value
        line : str
            The line, for error messages
        line_number : int
            Number of the line, for error messages

        Raises
        ------
        AscconvParseError
            The path is more than :data:`MAX_ASCCONV_PATH_DEPTH` steps deep,
            uses a Python keyword as a name, uses a struct, list or value as
            another kind of thing, or has an index more than
            :data:`MAX_ASCCONV_INDEX_GAP` entries past the end of its list, or
            the protocol's padding exceeds :data:`MAX_ASCCONV_PADDING_ENTRIES`
            entries
        """
        parent_path, last_step_text = _split_last_step(path)
        container = self._containers.get(parent_path)
        if container is None or last_step_text in _NAMES_TO_CHECK:
            new_parent = self._find_new_parent(path, parent_path, line, line_number)
            if new_parent is None:
                return
            container, last_step = new_parent
        elif last_step_text[0] in _DIGITS:
            # The parent was checked when it was found first, and it was at most
            # MAX_ASCCONV_PATH_DEPTH - 1 steps deep, so only the last step is new.
            last_step = _parse_step(last_step_text, line, line_number)
        else:
            last_step = last_step_text
        self._set_value(container, last_step, value, path=path, parent_path=parent_path, line_number=line_number)

    def _find_new_parent(
        self, path: str, parent_path: str, line: str, line_number: int
    ) -> tuple[dict | list, _PathStep] | None:
        """
        Check a path whose parent is not known yet, and find or create the parent.

        Parameters
        ----------
        path : str
            A path the grammar matched
        parent_path : str
            The path without its last step
        line : str
            The line, for error messages
        line_number : int
            Number of the line, for error messages

        Returns
        -------
        tuple[dict or list, str or int] or None
            The struct or list the last step is in, and the last step; None if
            the assignment is dropped because a step is ``__attribute__``

        Raises
        ------
        AscconvParseError
            The path is more than :data:`MAX_ASCCONV_PATH_DEPTH` steps deep or
            uses a Python keyword as a name, or walking it fails
        """
        depth = 1 + path.count(".") + path.count("[")
        if depth > MAX_ASCCONV_PATH_DEPTH:
            message = messages.PATH_TOO_DEEP.format(line_number=line_number, max_depth=MAX_ASCCONV_PATH_DEPTH)
            raise AscconvParseError(message)
        steps = _split_path(path, line, line_number)
        if steps is None:
            return None
        container = self._walk_to_parent(steps, line_number)
        self._containers[parent_path] = container
        return container, steps[-1]

    def _walk_to_parent(self, steps: list[_PathStep], line_number: int) -> dict | list:
        """
        Return the struct or list a path's last step is in, creating what is missing.

        Parameters
        ----------
        steps : list[str | int]
            The path: dict keys and list indices, starting with a dict key
        line_number : int
            Line of the assignment, for error messages

        Returns
        -------
        dict or list
            The struct (for a named last step) or list (for an index)

        Raises
        ------
        AscconvParseError
            A step holds another kind of thing than the path needs there, an
            index is too far past the end of its list, or the padding budget
            runs out
        """
        container: dict | list = self.protocol
        for step_index in range(len(steps) - 1):
            step = steps[step_index]
            child_type = list if type(steps[step_index + 1]) is int else dict
            if type(container) is dict:
                child = container.get(step)
                if child is None:
                    child = container[step] = child_type()
            elif step < len(container):  # type: ignore[operator]
                child = container[step]  # type: ignore[index]
                if child is None:  # None padding, assigned at last
                    child = container[step] = child_type()  # type: ignore[index]
            else:
                child = child_type()
                self._append(container, step, child, line_number)  # type: ignore[arg-type]
            if type(child) is not child_type:
                walked_path = _format_path(steps[: step_index + 1])
                raise _conflict_error(walked_path, _kind_name(child_type()), child, line_number)
            container = child
        return container

    def _set_value(
        self,
        container: dict | list,
        last_step: _PathStep,
        value: _AscconvValue,
        *,
        path: str,
        parent_path: str,
        line_number: int,
    ) -> None:
        """
        Set the last step of a path to `value`.

        Parameters
        ----------
        container : dict or list
            The struct or list the last step is in
        last_step : str or int
            The last step: a dict key, or a list index
        value : int or float or str
            The value
        path : str
            The whole path, for error messages
        parent_path : str
            The path of `container`, for error messages
        line_number : int
            Line of the assignment, for error messages

        Raises
        ------
        AscconvParseError
            `container` is not the kind of thing `last_step` needs, or a struct
            or list is already at `last_step`
        """
        if type(last_step) is int:
            if type(container) is not list:
                raise _conflict_error(parent_path, _kind_name([]), container, line_number)
            if last_step >= len(container):
                self._append(container, last_step, value, line_number)
                return
            previous = container[last_step]
        else:
            if type(container) is not dict:
                raise _conflict_error(parent_path, _kind_name({}), container, line_number)
            previous = container.get(last_step)
        if type(previous) is dict or type(previous) is list:
            raise _conflict_error(path, _VALUE_KIND_NAME, previous, line_number)
        container[last_step] = value  # type: ignore[index]

    def _append(self, container: list, index: int, item: object, line_number: int) -> None:
        """
        Put `item` at `index`, past the end of `container`, padding with ``None``.

        Parameters
        ----------
        container : list
            The list
        index : int
            Index of the new item, at least ``len(container)``
        item : object
            The new item
        line_number : int
            Line of the assignment, for error messages

        Raises
        ------
        AscconvParseError
            `index` is more than :data:`MAX_ASCCONV_INDEX_GAP` entries past the
            end of `container`, or the padding budget has too few entries left
        """
        gap = index - len(container)
        if gap > MAX_ASCCONV_INDEX_GAP:
            # The message leaves out the index: a crafted one can be too long
            # to turn into text.
            message = messages.INDEX_GAP_TOO_LARGE.format(line_number=line_number, max_gap=MAX_ASCCONV_INDEX_GAP)
            raise AscconvParseError(message)
        self._padding_budget.spend(gap, line_number)
        container.extend([None] * gap)
        container.append(item)


def _value_from_match(value_match: re.Match[str], line: str, line_number: int) -> _AscconvValue:
    """
    Convert the value a pattern matched: a number, or a string's text.

    Parameters
    ----------
    value_match : re.Match
        A match whose last group to match is the value, named for its kind
        (``delimited``, ``single_quoted``, ``hexadecimal``, ``float`` or
        ``decimal``), and that may have matched a ``negative`` sign
    line : str
        The line, for error messages
    line_number : int
        Number of the line, for error messages

    Returns
    -------
    int or float or str
        The value

    Raises
    ------
    AscconvParseError
        A decimal integer has too many digits to convert, or a hexadecimal
        integer more than :data:`MAX_ASCCONV_HEXADECIMAL_DIGITS`
    """
    value_kind = value_match.lastgroup
    value_text = value_match[value_kind]  # type: ignore[index]
    number: int | float
    if value_kind == "decimal":
        try:
            number = int(value_text)
        except ValueError as error:
            # Python refuses to convert a decimal integer of more than 4,300 digits.
            raise _invalid_line_error(line_number, line, messages.TOO_MANY_DIGITS) from error
    elif value_kind == "float":
        number = float(value_text)
    elif value_kind == "hexadecimal":
        if len(value_text) > MAX_ASCCONV_HEXADECIMAL_DIGITS:
            raise _invalid_line_error(line_number, line, messages.TOO_MANY_DIGITS)
        number = int(value_text, 16)
    else:
        return value_text
    return -number if value_match["negative"] else number


@functools.lru_cache(maxsize=8)
def _compile_assignment_line_re(delimiter: str) -> re.Pattern[str]:
    """
    Compile the regular expression of a whole assignment line on its own.

    It covers every assignment but one whose string spans lines.

    Parameters
    ----------
    delimiter : str
        String delimiter

    Returns
    -------
    re.Pattern
        Pattern to match a whole line with
    """
    quoted_delimiter = re.escape(delimiter)
    first_character = re.escape(delimiter[0])
    # Text without the delimiter: characters other than its first, or its first
    # where the delimiter doesn't start.
    delimited_text = rf"[^{first_character}]*(?:(?!{quoted_delimiter}){first_character}[^{first_character}]*)*"
    delimited_string = rf"{quoted_delimiter}(?P<delimited>{delimited_text}){quoted_delimiter}"
    single_quoted_string = rf"(?!{quoted_delimiter}){_SINGLE_QUOTED_STRING_PATTERN}"
    value = rf"(?:{delimited_string}|{single_quoted_string}|{_NUMBER_PATTERN})"
    return re.compile(_ASSIGNMENT_START_PATTERN + value + _LINE_END_PATTERN)


def _read_string_spanning_lines(
    first_line: str,
    text_start: int,
    delimiter: str,
    numbered_lines: Iterator[tuple[int, str]],
    line_number: int,
) -> tuple[str, str, int, int]:
    """
    Read a delimited string from where its text starts to its closing delimiter.

    Parameters
    ----------
    first_line : str
        The line the string starts on
    text_start : int
        Where the string's text starts in `first_line`, after the delimiter
    delimiter : str
        String delimiter
    numbered_lines : Iterator[tuple[int, str]]
        The protocol's numbered lines after `first_line`; the string's
        further lines are taken from it
    line_number : int
        Number of `first_line`

    Returns
    -------
    tuple[str, str, int, int]
        The string, the line it ends on, where that line goes on after the
        closing delimiter, and that line's number

    Raises
    ------
    AscconvParseError
        The string is not closed before the protocol ends
    """
    text_parts = []
    line, search_start, end_line_number = first_line, text_start, line_number
    close_index = line.find(delimiter, search_start)
    while close_index == -1:
        text_parts.append(line[search_start:])
        next_numbered_line = next(numbered_lines, None)
        if next_numbered_line is None:
            raise _invalid_line_error(line_number, first_line, messages.UNCLOSED_STRING)
        end_line_number, line = next_numbered_line
        search_start = 0
        close_index = line.find(delimiter)
    text_parts.append(line[search_start:close_index])
    return "\n".join(text_parts), line, close_index + len(delimiter), end_line_number


def _read_unmatched_assignment(
    line: str,
    line_number: int,
    delimiter: str,
    numbered_lines: Iterator[tuple[int, str]],
) -> tuple[str, _AscconvValue]:
    """
    Read an assignment line the whole-line expression did not match.

    That is an assignment whose string spans lines, or a line outside the
    grammar, for which this finds the problem to report.

    Parameters
    ----------
    line : str
        The line
    line_number : int
        Number of the line
    delimiter : str
        String delimiter
    numbered_lines : Iterator[tuple[int, str]]
        The protocol's numbered lines after `line`, for a string that spans
        lines

    Returns
    -------
    tuple[str, int or float or str]
        The assignment's path and value

    Raises
    ------
    AscconvParseError
        The line is not an assignment, its value is not a number or a string,
        a string is not closed, or text follows the value
    """
    assignment_start = _ASSIGNMENT_START_RE.match(line)
    if assignment_start is None:
        raise _invalid_line_error(line_number, line, messages.NOT_AN_ASSIGNMENT)
    value_start = assignment_start.end()
    value: _AscconvValue
    end_line, end_line_number = line, line_number
    if line.startswith(delimiter, value_start):
        text_start = value_start + len(delimiter)
        value, end_line, value_end, end_line_number = _read_string_spanning_lines(
            line, text_start, delimiter, numbered_lines, line_number
        )
    elif line.startswith(_SINGLE_QUOTE, value_start):
        close_index = line.find(_SINGLE_QUOTE, value_start + 1)
        if close_index == -1:
            raise _invalid_line_error(line_number, line, messages.UNCLOSED_STRING)
        value, value_end = line[value_start + 1 : close_index], close_index + 1
    else:
        number_match = _NUMBER_RE.match(line, value_start)
        if number_match is None:
            raise _invalid_line_error(line_number, line, messages.UNEXPECTED_VALUE)
        value, value_end = _value_from_match(number_match, line, line_number), number_match.end()
    if _LINE_END_RE.fullmatch(end_line, value_end) is None:
        raise _invalid_line_error(end_line_number, end_line, messages.TEXT_AFTER_VALUE)
    return assignment_start["path"], value


def _split_lines(content: str) -> list[str]:
    """
    Split `content` into lines, ending lines at LF, CRLF and CR as Python's parser did.

    Parameters
    ----------
    content : str
        ASCCONV text

    Returns
    -------
    list[str]
        The lines, without line breaks

    Raises
    ------
    AscconvParseError
        `content` holds a NUL byte
    """
    if "\r" in content:
        content = content.replace("\r\n", "\n").replace("\r", "\n")
    nul_index = content.find("\x00")
    if nul_index != -1:
        line_number = content.count("\n", 0, nul_index) + 1
        raise AscconvParseError(messages.NUL_BYTE.format(line_number=line_number))
    return content.split("\n")


def parse_ascconv_text(content: str, delimiter: str = '"') -> dict:
    """
    Parse ASCCONV text format from `content` string.

    Parameters
    ----------
    content : str
        The string we are parsing
    delimiter : str
        String delimiter, typically '"' or '""'

    Returns
    -------
    prot_dict : dict
        Meta data pulled from the ASCCONV section

    Raises
    ------
    AscconvParseError
        `delimiter` is empty or holds a line break, a line of the ASCCONV
        section is outside the grammar, a path is more than
        :data:`MAX_ASCCONV_PATH_DEPTH` steps deep or uses a struct, list or
        value as another kind of thing, or the lists need more padding than
        the limits allow
    """
    if not delimiter or "\n" in delimiter or "\r" in delimiter:
        raise AscconvParseError(messages.INVALID_DELIMITER)
    assignment_line_re = _compile_assignment_line_re(delimiter)
    builder = _ProtocolBuilder()
    numbered_lines = enumerate(_split_lines(content), start=1)
    for line_number, line in numbered_lines:
        line_match = assignment_line_re.fullmatch(line)
        if line_match is not None:
            path = line_match["path"]
            value = _value_from_match(line_match, line, line_number)
        elif _LINE_END_RE.fullmatch(line):
            continue
        else:
            path, value = _read_unmatched_assignment(line, line_number, delimiter, numbered_lines)
        builder.assign(path, value, line, line_number)
    return builder.protocol


def parse_ascconv(ascconv_str: str, delimiter: str = '"') -> tuple[dict, dict[str, str]]:
    """
    Extract and parse the ASCCONV format from `ascconv_str`.

    Parameters
    ----------
    ascconv_str : str
        The string we are parsing
    delimiter : str, optional
        String delimiter.  Typically '"' or '""'

    Returns
    -------
    prot_dict : dict
        Meta data pulled from the ASCCONV section
    attrs : dict
        Any attributes stored in the 'ASCCONV BEGIN' line

    Raises
    ------
    AscconvParseError
        No ASCCONV section was found, or a line of it could not be parsed
    """
    section = _find_ascconv_section(ascconv_str)
    if section is None:
        raise AscconvParseError(messages.NO_ASCCONV_SECTION)
    attributes_text, content = section
    attrs: dict[str, str] = {}
    for attribute in attributes_text.split():
        name, _, value = attribute.partition("=")
        attrs[name] = value
    return parse_ascconv_text(content, delimiter), attrs


def _find_ascconv_section(ascconv_str: str) -> tuple[str, str] | None:
    """
    Find the first ASCCONV section in `ascconv_str`, in linear time.

    Finds what :data:`ASCCONV_RE` matches, without its quadratic search through
    many BEGIN lines that have no END line after them.

    Parameters
    ----------
    ascconv_str : str
        The string we are searching

    Returns
    -------
    tuple[str, str] or None
        The attributes text of the BEGIN line and the section's content, or
        None if no BEGIN line is followed by an END line
    """
    begin_index = ascconv_str.find(ASCCONV_BEGIN_MARKER)
    while begin_index != -1:
        begin_line = ASCCONV_BEGIN_LINE_RE.match(ascconv_str, begin_index)
        if begin_line is not None:
            end_index = ascconv_str.find(ASCCONV_END_MARKER, begin_line.end())
            if end_index == -1:
                # Any later BEGIN line would need an END line later still.
                return None
            return begin_line.group(1), ascconv_str[begin_line.end() : end_index]
        begin_index = ascconv_str.find(ASCCONV_BEGIN_MARKER, begin_index + 1)
    return None
