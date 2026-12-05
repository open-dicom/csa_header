"""Tests for the types that describe parsed CSA tags."""

from __future__ import annotations

from pathlib import Path
from typing import get_type_hints

import csa_header
from csa_header import CsaHeader, CsaTag
from tests.fixtures import DWI_CSA_IMAGE_HEADER_INFO, E11_CSA_SERIES_HEADER_INFO

#: Keys of every parsed tag, in order. bidscoin and other callers index these.
TAG_KEYS = ["VR", "VM", "value"]


def test_read_returns_plain_dicts_with_the_same_keys():
    """Typing the results must not change them: each tag stays a plain dict of VR, VM and value."""
    for path in (DWI_CSA_IMAGE_HEADER_INFO, E11_CSA_SERIES_HEADER_INFO):
        parsed = CsaHeader(path.read_bytes()).read()
        assert type(parsed) is dict
        for tag in parsed.values():
            assert type(tag) is dict
            assert list(tag) == TAG_KEYS


def test_read_is_annotated_with_csa_tag():
    """read() tells type checkers that it returns CsaTag dicts."""
    assert get_type_hints(CsaHeader.read)["return"] == dict[str, CsaTag]


def test_csa_tag_describes_the_tag_keys():
    """CsaTag's keys are exactly the keys of a parsed tag."""
    assert list(get_type_hints(CsaTag)) == TAG_KEYS


def test_package_is_marked_as_typed():
    """The py.typed marker makes type checkers use csa_header's own annotations (PEP 561)."""
    package_dir = Path(csa_header.__file__).parent
    assert (package_dir / "py.typed").is_file()
