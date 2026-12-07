"""
Type-checked by mypy in CI (not run by pytest) to keep the public types honest.

If :meth:`CsaHeader.read` stopped returning ``dict[str, CsaTag]``, or
:func:`read_protocol` a dict or None, mypy would report these functions' return
values as incompatible.
"""

from __future__ import annotations

from typing import Any

import pydicom

from csa_header import CsaHeader, CsaTag, CsaValue, read_protocol


def read_one_tag(header: CsaHeader, name: str) -> CsaTag:
    """Return one parsed tag."""
    return header.read()[name]


def read_value_representation(header: CsaHeader, name: str) -> str:
    """Return one tag's VR."""
    return header.read()[name]["VR"]


def read_value_multiplicity(header: CsaHeader, name: str) -> int:
    """Return one tag's VM."""
    return header.read()[name]["VM"]


def read_value(header: CsaHeader, name: str) -> CsaValue:
    """Return one tag's value."""
    return header.read()[name]["value"]


def read_protocol_or_empty(dataset: pydicom.Dataset) -> dict[str, Any]:
    """Return a dataset's protocol, or an empty one."""
    protocol: dict[str, Any] | None = read_protocol(dataset)
    return protocol or {}
