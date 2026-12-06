"""
Messages for the :mod:`~csa_header.ascii` module.
"""

AST_N_TARGETS: str = "Invalid number of AST assignment targets! Expected 1, got {n_targets}."
BAD_ASCCONV_TYPE: str = "Atom {el} has type {maker}, but expecting type {expected_type}"
UNEXPECTED_LHS: str = (
    "Line {line_number} of the ASCCONV protocol assigns to an unexpected target ({description}); "
    "ASCCONV assigns to names, members and list items."
)
UNEXPECTED_RHS: str = (
    "Line {line_number} of the ASCCONV protocol assigns an unexpected value ({description}); "
    "ASCCONV values are numbers and strings."
)
UNEXPECTED_TARGET: str = "Unexpected target {target} in {el}"
INDEX_GAP_TOO_LARGE: str = (
    "A list index is more than {max_gap} entries past the end of its list. "
    "This indicates a corrupted or crafted ASCCONV protocol."
)
INVALID_SYNTAX: str = "Line {line_number} of the ASCCONV protocol is not valid ASCCONV: {line!r}"
UNEXPECTED_INDEX: str = (
    "Line {line_number} of the ASCCONV protocol has an unexpected list index ({description}); "
    "ASCCONV list indices are non-negative integers."
)
NO_ASCCONV_SECTION: str = (
    "No ASCCONV section found: no well-formed '### ASCCONV BEGIN ###' line is followed by a '### ASCCONV END ###' line."
)
PATH_TOO_DEEP: str = (
    "Line {line_number} of the ASCCONV protocol assigns to a path more than {max_depth} steps deep. "
    "This indicates a corrupted or crafted ASCCONV protocol."
)
PADDING_BUDGET_EXCEEDED: str = (
    "The ASCCONV protocol's list indices need more than {max_entries} padding entries in all. "
    "This indicates a corrupted or crafted ASCCONV protocol."
)
UNPARSABLE_PROTOCOL: str = (
    "The ASCCONV protocol could not be parsed ({error_name}: {error}). "
    "This indicates a corrupted or crafted ASCCONV protocol."
)
