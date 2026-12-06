"""
Messages for the :mod:`~csa_header.ascii` module.

Messages name the line of the protocol they are about and quote at most the
start of it: a crafted line can be long enough to make a message unreadable.
"""

INVALID_LINE: str = "Line {line_number} of the ASCCONV protocol is not valid ASCCONV ({problem}): {excerpt}"

#: Problems an :data:`INVALID_LINE` message can name.
NOT_AN_ASSIGNMENT: str = "expected an assignment such as 'sA.alB[0] = 1'"
KEYWORD_AS_NAME: str = "a name in the path is a Python keyword"
UNEXPECTED_VALUE: str = "expected a number or a string after '='"
UNCLOSED_STRING: str = "a string is not closed"
TEXT_AFTER_VALUE: str = "unexpected text after the value"
TOO_MANY_DIGITS: str = "a number has too many digits"

NUL_BYTE: str = (
    "Line {line_number} of the ASCCONV protocol holds a NUL byte. "
    "This indicates a corrupted or crafted ASCCONV protocol."
)
PATH_CONFLICT: str = (
    "Line {line_number} of the ASCCONV protocol uses {path} as {used_as}, but an earlier line made it {made}."
)
INDEX_GAP_TOO_LARGE: str = (
    "Line {line_number} of the ASCCONV protocol has a list index more than {max_gap} entries past the end of its "
    "list. This indicates a corrupted or crafted ASCCONV protocol."
)
INVALID_DELIMITER: str = "The ASCCONV string delimiter must be non-empty text without line breaks."
NO_ASCCONV_SECTION: str = (
    "No ASCCONV section found: no well-formed '### ASCCONV BEGIN ###' line is followed by a '### ASCCONV END ###' line."
)
PATH_TOO_DEEP: str = (
    "Line {line_number} of the ASCCONV protocol assigns to a path more than {max_depth} steps deep. "
    "This indicates a corrupted or crafted ASCCONV protocol."
)
PADDING_BUDGET_EXCEEDED: str = (
    "Line {line_number} of the ASCCONV protocol takes the protocol's list padding past {max_entries} entries in "
    "all. This indicates a corrupted or crafted ASCCONV protocol."
)

UNDECODABLE_PROTOCOL_SEQUENCE: str = (
    "The MR protocol sequence of the XA Enhanced DICOM could not be decoded ({error}). "
    "This indicates a corrupted or crafted file."
)
NON_TEXT_PROTOCOL: str = (
    "The MR protocol element of the XA Enhanced DICOM holds a value of type {type_name}, but a protocol is text. "
    "This indicates a corrupted or crafted file."
)
