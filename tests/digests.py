"""Digests of parse results, to check a whole result against what an earlier release returned."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def describe_parsed(node: Any) -> Any:
    """
    Describe a parse result as JSON-ready data that keeps every type.

    ``1 == 1.0`` and JSON has a single number type, so each scalar is described
    by its type name and its ``repr``.

    Parameters
    ----------
    node : Any
        A parsed protocol or header, or any part of one

    Returns
    -------
    Any
        Nested lists, strings and None that tell apart every two results that
        compare unequal
    """
    if isinstance(node, dict):
        return ["dict", [[key, describe_parsed(value)] for key, value in node.items()]]
    if isinstance(node, list):
        return ["list", [describe_parsed(item) for item in node]]
    if node is None:
        return None
    return [type(node).__name__, repr(node)]


def digest_parsed(parsed: dict) -> str:
    """
    Return the SHA-256 of a parse result's description.

    Parameters
    ----------
    parsed : dict
        A parsed protocol or header

    Returns
    -------
    str
        The hexadecimal digest
    """
    description = json.dumps(describe_parsed(parsed), ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(description.encode("ascii")).hexdigest()
