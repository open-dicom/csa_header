"""Tests for the names other projects may import, which the README lists under "Public API"."""

from __future__ import annotations

import importlib
from pathlib import Path
from unittest import TestCase

import csa_header
from csa_header.__about__ import __version__ as declared_version

README_PATH = Path(__file__).parent.parent / "README.md"

#: Heading of the README section that lists the public names.
PUBLIC_API_HEADING = "## Public API\n"

#: The public names of each module. Removing one breaks the projects that import it, so it
#: needs a new major version.
PUBLIC_NAMES = {
    "csa_header": {
        "AscconvParseError",
        "CsaAsciiHeader",
        "CsaError",
        "CsaHeader",
        "CsaReadError",
        "CsaTag",
        "CsaValue",
        "__version__",
        "read_protocol",
    },
    "csa_header.ascii": {"AscconvParseError", "CsaAsciiHeader", "parse_ascconv", "parse_ascconv_text"},
}


class PublicApiTestCase(TestCase):
    """Tests for the names csa_header and csa_header.ascii export."""

    def test_all_lists_the_public_names(self):
        """Test that each module's __all__ lists exactly its public names."""
        for module_name, public_names in PUBLIC_NAMES.items():
            with self.subTest(module=module_name):
                module = importlib.import_module(module_name)
                self.assertEqual(sorted(module.__all__), sorted(public_names))

    def test_public_names_can_be_imported(self):
        """Test that every public name exists in its module."""
        for module_name, public_names in PUBLIC_NAMES.items():
            module = importlib.import_module(module_name)
            for name in public_names:
                with self.subTest(module=module_name, name=name):
                    self.assertTrue(hasattr(module, name))

    def test_version_is_the_declared_version(self):
        """Test that __version__ is the version the package is built with."""
        self.assertEqual(csa_header.__version__, declared_version)

    def test_parse_error_is_one_class_everywhere(self):
        """Test that each import path gives the class the parser raises, so an except clause catches it."""
        with self.assertRaises(csa_header.AscconvParseError) as caught:
            csa_header.ascii.parse_ascconv_text("not an assignment")
        self.assertIs(type(caught.exception), csa_header.ascii.AscconvParseError)

    def test_readme_names_every_public_name(self):
        """Test that the README's "Public API" section names everything __all__ lists."""
        _, _, after_heading = README_PATH.read_text(encoding="utf-8").partition(PUBLIC_API_HEADING)
        section = after_heading.partition("\n## ")[0]
        for module_name, public_names in PUBLIC_NAMES.items():
            for name in public_names:
                with self.subTest(module=module_name, name=name):
                    self.assertIn(f"`{name}`", section)
