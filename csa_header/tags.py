"""
Types of the parsed tags that :meth:`~csa_header.header.CsaHeader.read` returns.

These only describe the results for type checkers and editors: at runtime every
tag is a plain :class:`dict` with the keys ``'VR'``, ``'VM'`` and ``'value'``.
"""

from __future__ import annotations

from typing import Any, TypeAlias, TypedDict

#: The value of a parsed CSA tag. Numeric VRs (such as ``IS``, ``DS`` and
#: ``FD``) give an int or a float, other VRs give a str, and a tag with several
#: values gives a list of them. The ASCCONV protocol of a ``MrPhoenixProtocol``
#: tag is a nested dict. A tag without values gives None.
CsaValue: TypeAlias = int | float | str | list[int] | list[float] | list[str] | dict[str, Any] | None


class CsaTag(TypedDict):
    """
    One tag of a parsed CSA header.
    """

    #: Value Representation (DICOM standard), such as ``'IS'`` or ``'DS'``.
    VR: str

    #: Value Multiplicity (DICOM standard); 0 means "as many as there are".
    VM: int

    #: The parsed value; see :data:`CsaValue`.
    value: CsaValue
