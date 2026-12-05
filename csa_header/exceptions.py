"""
Exceptions raised by the :mod:`csa_header` library.
"""


class CsaError(Exception):
    """
    Base class of every error raised by :mod:`csa_header`.
    """


class CsaReadError(CsaError, ValueError):
    """
    A CSA header, or the ASCCONV protocol it holds, could not be parsed.

    This is raised for every kind of malformed input: a truncated header, an
    invalid item length or check bit, a value that does not match its VR, or a
    protocol line that is not valid ASCCONV. It is also a :class:`ValueError`,
    as :class:`json.JSONDecodeError` is, so code that catches ``ValueError``
    keeps working.
    """
