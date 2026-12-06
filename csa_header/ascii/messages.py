"""
Messages for the :mod:`~csa_header.ascii` module.
"""

AST_N_TARGETS: str = "Invalid number of AST assignment targets! Expected 1, got {n_targets}."
BAD_ASCCONV_TYPE: str = "Atom {el} has type {maker}, but expecting type {expected_type}"
UNEXPECTED_LHS: str = "Unexpected LHS element: {target}"
UNEXPECTED_RHS: str = "Unexpected RHS of assignment: {value}"
UNEXPECTED_TARGET: str = "Unexpected target {target} in {el}"
INDEX_GAP_TOO_LARGE: str = (
    "Index {index} is {gap} entries past the end of its list (at most {max_gap} allowed). "
    "This indicates a corrupted or crafted ASCCONV protocol."
)
INVALID_SYNTAX: str = "Line {line_number} of the ASCCONV protocol is not valid ASCCONV: {line!r}"
UNEXPECTED_INDEX: str = "Unexpected list index {index!r}; ASCCONV list indices are non-negative integers."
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
