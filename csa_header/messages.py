"""
Messages for the :mod:`csa_header` library.
"""

INVALID_CHECK_BIT: str = (
    "CSA element #{i_tag} has an invalid check bit value: {check_bit}!\n"
    "Valid values are {valid_values}\n"
    "This may indicate a corrupted or invalid CSA header."
)

READ_OVERREACH: str = (
    "Invalid item length! Destination {destination} is beyond the maximal length ({max_length}).\n"
    "This indicates a corrupted CSA header or parsing error at byte position {pointer}."
)

TOO_MANY_ITEMS: str = (
    "Too many items in CSA header element.\n"
    "Expected {expected} items (VM={vm}) but found more non-empty items at index {i_item}.\n"
    "This may indicate a malformed CSA header."
)

NEGATIVE_ITEM_LENGTH: str = (
    "Invalid item length! Item length {item_len} at byte position {pointer} is negative.\n"
    "This indicates a corrupted or crafted CSA header."
)

TRUNCATED_HEADER: str = (
    "The CSA header ends before tag #{i_tag} is complete ({header_size} bytes).\n"
    "This indicates a truncated or corrupted CSA header."
)

NO_TYPE_2_IDENTIFIER: str = (
    "{error}\n"
    "The data does not start with 'SV10', so it was read as a CSA type 1 header, but it may not be a CSA header at all."
)

NON_BYTES_HEADER: str = (
    "The {csa_type} CSA header element holds a value of type {type_name}, but a CSA header is bytes.\n"
    "This indicates a corrupted or crafted file."
)

INVALID_ITEM_VALUE: str = "Item value {value!r} is not a valid {vr} value."

TAG_READ_ERROR: str = "Could not read CSA tag {name!r} (#{i_tag}): {error}"

NON_TEXT_PROTOCOL: str = (
    "CSA tag {name!r} (#{i_tag}) holds {n_values} values, but an ASCCONV protocol is one text value."
)

NUMERIC_PROTOCOL: str = (
    "CSA tag {name!r} (#{i_tag}) holds the number {value}, but an ASCCONV protocol is one text value."
)

NON_TEXT_PROTOCOL_VALUE: str = (
    "CSA tag {name!r} holds a value of type {type_name}, but an ASCCONV protocol is one text value."
)
