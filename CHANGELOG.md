# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.6.0] - 2026-12-07

### Added
- **`csa_header.read_protocol(dcm)`** returns the parsed MR protocol of a Siemens DICOM, or `None` if there is none. It
  looks in the series header, then where XA Enhanced files keep the protocol, then where classic XA files do, so you don't
  need to know which format a file has.
- **Classic XA files are supported**, through `read_protocol()`. These are XA files that were not exported as Enhanced.
  They have no CSA headers and no shared functional groups, so both `from_dicom()` methods still return `None` for them.
- **`read_protocol()` also reads the `MrProtocol` tag**, where syngo MR VA and early VB versions keep the protocol in the
  series header. `CsaHeader.read()` still returns that tag's value as text.
- **CSA type 1 headers are read.** These are the headers of older scanners, without the `SV10` prefix. csa_header took an
  item's length from the wrong field, so it failed on the one real type 1 file we know of, from a Sonata scanner with
  software version VA15A. It now reads all 21 tags of that file's image header and all 37 of its series header. The rule
  comes from [nipy/nibabel#1548](https://github.com/nipy/nibabel/pull/1548), and both projects return the same values. One
  file is little evidence, so please report any type 1 header that fails. Results for type 2 headers are unchanged.

### Changed
- **csa_header no longer refuses pydicom 4.0 and later.** The requirement is now `pydicom>=2.2.0`, without an upper bound.
  Nothing breaks today, but projects that test against pydicom's development version could not have installed csa_header
  once that version became 4.0. Our own tests now run against it every week, to find a breaking change before its release.
- The error for data that does not start with `SV10` no longer says that type 1 headers are not supported. It says that the
  data may not be a CSA header, as in Siemens CT files, which keep something else in that element.

### Fixed
- Calling `read()` twice on one type 1 header could give two different results.

## [2.5.0] - 2026-12-07

### Added
- **`CsaHeader.read(parse_protocol=False)`** leaves the `MrPhoenixProtocol` tag's value as text. One protocol line that
  cannot be parsed makes `read()` fail for the whole series header; with this argument the other tags are returned. What
  `read()` returns by default is unchanged.
- **`csa_header.__version__`**, which tools that check for a minimum version look for. NiBabel's optional-package
  helper reported csa_header as missing when asked for one.
- `AscconvParseError` can be imported from `csa_header`, and the protocol parsers `parse_ascconv` and
  `parse_ascconv_text` from `csa_header.ascii`.
- The README's new "Public API" section lists the names that stay stable until the next major version. Everything else
  may change in a minor release.
- The package is marked `Typing :: Typed` on PyPI. It has shipped its type hints since 2.2.0.

### Fixed
- **Corrupted DICOM elements raise `CsaReadError` from both `from_dicom()` methods**, so a batch job that catches it no
  longer stops on them.
  - `CsaHeader.from_dicom()` raised `TypeError` or `ValueError` for a header element that does not hold bytes. An
    integer of 8 or more was read as a header without tags, with no error.
  - `CsaAsciiHeader.from_dicom()` raised `OSError`, `struct.error`, `ValueError` or `RecursionError` for a private
    sequence that cannot be decoded. A protocol element that is not text raised `AttributeError` once it was parsed.
- **A hexadecimal number of more than 64 digits in a protocol raises `AscconvParseError`**
  (`MAX_ASCCONV_HEXADECIMAL_DIGITS`). From 3,572 digits on, the header was read, but printing the result or writing it as
  JSON raised `ValueError`. Real protocols use at most 7 digits.
- **`CsaHeader.from_dicom()` finds a header whose private creator element, (0029,0010), is missing.** It returned `None`
  for such files. It now looks at the usual tag, (0029,1010) or (0029,1020), and accepts a value that starts with `SV10`,
  unless another private creator reserves that block.
- **Protocol text with Windows line endings is parsed.** `parse_ascconv()` and `CsaAsciiHeader` raised "No ASCCONV section
  found" when the section's BEGIN line ended in CRLF, as in protocols exported to `.pro` files and decoded from bytes.
  Protocols inside DICOM files use LF and were not affected.

## [2.4.0] - 2026-12-06

### Changed
- **ASCCONV protocols are parsed about 4 to 6 times faster.** csa_header parsed them by rewriting them as Python
  source for Python's own parser, which took nearly all of a series header's `read()` time. A parser of the ASCCONV
  grammar now reads the bundled headers and protocols 3.9 to 5.9 times faster (13.3 ms down to 2.6 ms for the VE11
  series header) and returns exactly what 2.3.1 returned for them.
- **Python syntax that no protocol uses now raises `AscconvParseError`**, naming the line: underscored numbers
  (`1_000`), two statements on one line (`lA = 1; lB = 2`), lines that assign nothing (Python's parser skipped them
  silently), parentheses, string prefixes (`r""x""`), adjacent strings, octal and binary numbers, strings in
  apostrophes, whitespace inside a path, and names with non-ASCII letters. The values of the `__attribute__` lines that
  are dropped must now be numbers or strings too.
- **A value assigned twice keeps the later value**, whatever its type: a string or float assigned twice raised an
  unreadable error. A list item padded with `None` can now be assigned by a later line, which also raised.
- Protocol errors name the line, say what is wrong and quote at most 80 characters of the line, for example "Line 2 of
  the ASCCONV protocol uses 'sA' as a value, but an earlier line made it a struct."
- Removed `assign_to_atoms` and `obj_from_atoms`, undocumented helpers that took Python syntax-tree nodes, with
  `TERMINAL_DIGIT_PATTERN`, `TERMINAL_DIGIT_RE`, `LITERAL_VALUE_TYPES`, `NUMERIC_VALUE_TYPES` and `NoValue`.
- When a header that does not start with `SV10` fails to read, the `CsaReadError` now says that CSA type 1 headers
  are not supported. Such headers are still read as before, and the error keeps its class.

### Fixed
- **The NiBabel examples.** The README, `examples/README.md` and `examples/nibabel_integration.py` loaded the DICOM
  with `nib.load()`, which cannot open a DICOM file. They now read the image through NiBabel's DICOM wrapper.
- **`examples/README.md`** swapped the image (0029,1010) and series (0029,1020) headers in its tag lists, and three of
  its snippets used whole tag dicts instead of their values. Its sample outputs are now real output.
- **`examples/basic_usage_example.py`** looked up image-header tags in the series header, so it printed "Not found"
  for all of them.
- The Zenodo and `CITATION.cff` descriptions no longer claim support for type 1 CSA headers, and `SECURITY.md` no
  longer names numpy as a dependency or claims strict mypy.
- **Python 3.10 no longer crashes on a deeply nested protocol.** This closes the known limit of 2.3.1: the 260 KB
  header that crashed the Python 3.10 interpreter now raises `AscconvParseError`, as on every other version.
- A malformed number no longer prints a `SyntaxWarning` on Python 3.12 and later, and a NUL byte in a protocol is
  reported with its line number instead of "Line None".
- A string in a protocol that holds a number and an equals sign, such as `1.5 = `, is returned as it is. 2.3.1 silently
  rewrote it as `1[5] = `.

## [2.3.1] - 2026-12-06

### Security
- **Crafted ASCCONV protocols can no longer hang `CsaHeader.read()`.** 2.2.0 claimed this, but the pattern that found
  the protocol section could still backtrack exponentially: a 292-byte header kept `read()` busy indefinitely. A
  protocol with many `### ASCCONV BEGIN` lines and no END line took time that grew with the square of its size, about
  4 minutes for 1 MiB. The section is now found in linear time.
- **The ASCCONV memory limit now covers the whole protocol, not each line.** Lines that each stayed under the
  1024-entry limit could add up: a 255 KiB protocol built a 169 MiB list. A protocol may now pad its lists with at most
  65,536 entries in all (`MAX_ASCCONV_PADDING_ENTRIES`). Real protocols use at most 81.
- **Known limit on Python 3.10.** A crafted protocol with one assignment nested about 130,000 levels deep (about
  260 KB) still crashes the Python 3.10 interpreter with a segmentation fault, which no `except` can catch. Python's own
  parser overflows the stack before csa_header sees the result. Python 3.11 and later raise `AscconvParseError`
  instead, so read untrusted files on Python 3.11 or later.

### Changed
- An ASCCONV BEGIN line must put whitespace before each of its `name=value` attributes, as every real protocol does
  (`### ASCCONV BEGIN object=… version=… ###`). `ASCCONV_PATTERN` and `ASCCONV_RE` changed to match.
- Protocol error messages name the line and the kind of expression, such as "unexpected list index (str literal)",
  instead of printing the expression. A list index too far past the end of its list is no longer quoted.

### Fixed
- **More malformed protocols raise `AscconvParseError`, as 2.2.0 promised.**
  - A BEGIN-line attribute such as `a=bb=c` raised `ValueError`.
  - A path or value nested thousands of levels deep raised `RecursionError` or `MemoryError`, and a NUL byte in the
    protocol raised `ValueError` on Python 3.10.
  - A list index nested a few hundred levels deep raised `RecursionError`, and an integer of more than 4,300 digits
    raised `ValueError` while the error message was being built.
  - An assignment path may now be at most 64 steps deep (`MAX_ASCCONV_PATH_DEPTH`) on every Python version. Real
    protocols use at most 8.
- A `MrPhoenixProtocol` tag that holds a number instead of text raises `CsaReadError` instead of `TypeError`.

## [2.3.0] - 2026-12-05

### Added
- `CsaError` and `CsaReadError` can be imported from `csa_header`, as well as from `csa_header.exceptions`. The README
  shows how to skip files with a malformed CSA header.

## [2.2.0] - 2026-12-05

### Added
- Releases are published to PyPI from GitHub Actions through trusted publishing, with PEP 740 attestations. The
  wheel and sdist attached to each GitHub release carry build provenance, which `gh attestation verify` checks.
- **Type hints for parsed results.** `CsaHeader.read()` is annotated as returning `dict[str, CsaTag]`, where `CsaTag`
  is a `TypedDict` with the keys `VR`, `VM` and `value` (and `CsaValue` describes the value). Both are importable from
  `csa_header`. The results are still plain dicts. csa_header now ships a `py.typed` marker, so mypy and other type
  checkers use its annotations instead of ignoring them.

### Changed
- **numpy is no longer installed with csa_header.** csa_header never imported it; pydicom is now its only
  dependency.
- Python 3.15 is now tested in CI and listed in the package classifiers.
- **Every parsing error is now a `CsaReadError`.** A truncated or malformed header used to raise `struct.error`,
  `ValueError`, `SyntaxError`, `AttributeError` or `TypeError`, depending on where it broke. Now `CsaHeader.read()`
  raises `CsaReadError`, naming the tag, and an invalid ASCCONV protocol raises `AscconvParseError`, naming the line.
  `AscconvParseError` is now a `CsaReadError` subclass, and `CsaReadError` is also a `ValueError`, so code that catches
  `ValueError` or `AscconvParseError` keeps working. Code that catches `struct.error` should catch `CsaReadError`.

### Fixed
- A `MrPhoenixProtocol` tag without items now reads as `None`, like any other empty tag, instead of raising
  `TypeError`.
- `csa_header.examples.get_example_info()` returned a malformed download URL.
- **README examples that gave wrong answers.** The diffusion and fMRI examples swapped the image (0029,1010) and series
  (0029,1020) headers, so the diffusion example printed no b-value. The ASCCONV example raised `KeyError`, and it
  reported TR and TE in microseconds labelled as milliseconds. The examples now use `from_dicom()`, and the tests run
  them as written.
- **`examples/nibabel_integration.py`** read the wrong header for each tag and returned whole tag dicts instead of
  their values, so it found no diffusion parameters and no protocol. It also reports TR and TE in milliseconds now.
- The README no longer claims support for type 1 CSA headers, which csa_header has never read correctly.

### Security
- **Crafted CSA headers can no longer hang `CsaHeader.read()`.** An item with a negative length moved the reader
  backwards, so a 116-byte header could make `read()` re-read one item up to 2³¹ times. Negative item lengths now raise
  `CsaReadError`.
- **Crafted ASCCONV protocols can no longer exhaust memory.** A line such as `sA[100000000] = 1` padded a list with
  100 million `None` entries (about 800 MB). An index more than 1024 entries past the end of its list now raises
  `AscconvParseError`. Real protocols jump at most 63 entries past a list's end.

## [2.1.0] - 2026-12-03

### Added
- **`CsaHeader.from_dicom()`**: read the image or series CSA header straight from a pydicom dataset, without knowing
  its tag numbers. It finds the CSA block from its private creator (`SIEMENS CSA HEADER`), as nibabel's
  `get_csa_header()` does, and returns `None` when the dataset has no such header. Suggested by
  [@matthew-brett](https://github.com/matthew-brett) in [#16](https://github.com/open-dicom/csa_header/issues/16).
- **`CsaAsciiHeader.from_dicom()`**: read the MR protocol of Siemens XA Enhanced DICOMs (syngo MR XA30, XA60 and
  later). These have no binary CSA headers: the protocol is XProtocol text in `SharedFunctionalGroupsSequence`.
  Reported by [@bpinsard](https://github.com/bpinsard) in [#31](https://github.com/open-dicom/csa_header/issues/31).
  The test fixtures are trimmed from Chris Rorden's
  [dcm_qa_xa30](https://github.com/neurolabusc/dcm_qa_xa30) and [dcm_qa_xa60](https://github.com/neurolabusc/dcm_qa_xa60)
  datasets.
- `CsaAsciiHeader` can now be imported from `csa_header` directly.

### Changed
- **Python 3.10 or newer is now required.** Python 3.9 reached end of life in October 2025, and GitHub's current
  runners no longer provide it. Installs on Python 3.9 keep resolving to csa_header 2.0.1.

## [2.0.1] - 2026-12-03

### Fixed
- **Python 3.14 compatibility**: parsing an ASCCONV protocol (such as `MrPhoenixProtocol` in a series CSA header)
  no longer fails with `AttributeError: module 'ast' has no attribute 'Num'`. Python 3.14 removed the `ast.Num` and
  `ast.Str` aliases, so literal values are now read from `ast.Constant`. The fix follows Julia's
  ([@juliam98](https://github.com/juliam98)) fix for the same code in dicom_parser
  ([open-dicom/dicom_parser#127](https://github.com/open-dicom/dicom_parser/pull/127)).

### Changed
- Python 3.14 is now tested in CI and listed in the package classifiers.

## [2.0.0] - 2025-11-01

### 🔥 Breaking Changes

#### Removed redundant 'index' field from parsed CSA tags

**What changed:**
- The `'index'` field has been removed from each tag dictionary returned by `CsaHeader.read()`
- Tags now contain only: `'VR'` (Value Representation), `'VM'` (Value Multiplicity), and `'value'`

**Why:**
- The `'index'` field was redundant with Python's guaranteed dict ordering (Python 3.7+)
- Since the minimum supported Python version is 3.9, dict insertion order is guaranteed by the language
- This simplifies the API and follows the DRY (Don't Repeat Yourself) principle
- Resolves issue #15

**Migration guide:**

Before (v1.x):
```python
parsed = CsaHeader(raw_csa).read()
for tag_name, tag_data in parsed.items():
    idx = tag_data['index']  # Direct access to index field
    print(f"Tag {idx}: {tag_name}")
```

After (v2.0):
```python
parsed = CsaHeader(raw_csa).read()
for idx, (tag_name, tag_data) in enumerate(parsed.items(), 1):
    print(f"Tag {idx}: {tag_name}")
```

**Note:** Tag ordering is preserved via Python's dict insertion order (guaranteed since Python 3.7). Tags appear in the same sequential order as they do in the CSA header.

### Added
- Comprehensive docstring for `CsaHeader.read()` method explaining dict ordering guarantees
- Migration examples in CHANGELOG showing how to enumerate tags if explicit indices are needed

### Changed
- Simplified tag structure from `{'index': int, 'VR': str, 'VM': int, 'value': Any}` to `{'VR': str, 'VM': int, 'value': Any}`
- Updated README examples to reflect new tag structure without 'index' field
- Updated test suite to verify tags no longer contain 'index' field

## [1.0.2] - 2025-10-29

### Added
- `CITATION.cff` and `.zenodo.json`, which give GitHub and Zenodo the citation metadata. The package code is the same
  as in 1.0.1.

## [1.0.1] - 2025-10-28

### Fixed
- **Python 3.9 compatibility**: Added `from __future__ import annotations` to ensure compatibility with Python 3.9
- **Linting violations**: Resolved 11 ruff violations from pre-commit.ci
  - Removed unused imports (`Iterable`, `pytest`)
  - Fixed unused variable assignments (F841, B007)
  - Replaced inefficient list slicing with `next(iter())` (RUF015)
  - Replaced blind exception catching with specific exception types (B017)
- **Code style**: Auto-fixed quote style consistency (Q000) and `__slots__` sorting (RUF023)

### Changed
- **Performance**: Added `__slots__` to classes for memory efficiency and faster attribute access
- **Code quality**: Comprehensive refactoring to improve maintainability
  - Better error handling with specific exception types
  - More Pythonic iteration patterns
  - Cleaner variable naming conventions
- **Code of conduct**: Replaced Contributor Covenant v2.1 with a community-focused code of conduct inspired by the NIPY community standards
- **Examples**: Added per-file-ignores for `examples/**/*` to allow simpler, more readable code patterns

## [1.0.0] - 2025-10-28

### 🎉 First Stable Release

This is the first production-ready release of `csa_header`. The package has undergone a comprehensive modernization and now provides a robust, well-tested foundation for parsing Siemens CSA headers in medical imaging workflows.

### Added

#### Testing
- **Comprehensive test suite**: 161 tests covering all core functionality
- **96% test coverage**: All critical parsing code at 100% coverage
  - `header.py`: 25% → 100% (75 new tests)
  - `unpacker.py`: 23% → 100% (63 new tests)
  - `utils.py`: 40% → 100%
- **Real DICOM data tests**: Integration tests with actual CSA headers
- **All VR types tested**: IS, DS, FL, FD, SS, US, SL, UL, UN, string types
- **Error handling tests**: Comprehensive edge case and malformed data testing

#### Documentation
- **CONTRIBUTING.md**: Complete contributor guide with development setup, code style, testing requirements, and PR process
- **CODE_OF_CONDUCT.md**: Contributor Covenant v2.1 for community standards
- **GitHub issue templates**: Bug report, feature request, and question templates
- **Pull request template**: Comprehensive PR checklist for quality assurance
- **Enhanced README**: Advanced usage examples, NiBabel integration guide, feature highlights
- **Examples directory**: Complete NiBabel integration examples with runnable scripts

#### Community Infrastructure
- GitHub Actions CI/CD with Python 3.9-3.13 testing
- Pre-commit hooks with automatic code formatting and linting
- Codecov integration for coverage tracking
- Issue and PR templates for structured contributions

#### Type Safety
- **Complete type hints**: All public APIs now have comprehensive type annotations
- **Modern type syntax**: Uses Python 3.10+ union syntax (`X | Y`)
- **Zero mypy errors**: Full type checking compliance

#### Python Support
- **Python 3.12 support**: Added to test matrix
- **Python 3.13 support**: Added to test matrix
- **Dropped Python 3.7-3.8**: Minimum version is now Python 3.9

### Changed

#### Code Quality
- **Modernized type annotations**: Replaced `Union[X, Y]` with `X | Y`, `Optional[X]` with `X | None`
- **Improved code organization**: Better separation of concerns in test suite
- **Enhanced error messages**: More descriptive error reporting

#### Tooling
- **Updated pre-commit hooks**:
  - pre-commit-hooks: v4.4.0 → v6.0.0
  - black: 23.3.0 → 25.9.0 (moved to mirror repo)
  - ruff: v0.0.272 → v0.14.2 (moved to astral-sh org)
- **Modernized ruff configuration**: Migrated to new `[tool.ruff.lint]` structure
- **Fixed ruff command syntax**: Updated to `ruff check` from deprecated `ruff`
- **GitHub Actions updates**: checkout@v4, setup-python@v5, codecov@v4

#### Testing Infrastructure
- **Test organization**: Better structured test classes with clear naming
- **Fixture improvements**: More efficient test data loading
- **Coverage reporting**: Enhanced coverage reports with branch coverage

### Removed
- **Python 3.8 compatibility code**: Removed dead code branches for ast.Constant handling
- **Python 3.7-3.8 support**: No longer tested or officially supported
- **Deprecated imports**: Cleaned up unused `Union` and `Optional` imports

### Fixed
- **Type errors**: Resolved all 7 mypy errors in codebase
- **AST parsing**: Fixed subscript handling for Python 3.9+
- **Ruff deprecation warnings**: Updated configuration to eliminate warnings

### Security
- No known security issues
- All dependencies up to date
- Pre-commit hooks include security checks (detect-private-key)

## 0.0.1 - 2023-06-XX

### Initial Beta Release
- Basic CSA header parsing functionality
- Support for CSA Type 1 and Type 2 headers
- ASCCONV protocol parsing
- Integration with pydicom
- Initial test coverage (~59%)

---

## Release Notes

### 1.0.0 Migration Guide

#### No Breaking Changes
Version 1.0.0 maintains full backward compatibility with 0.0.1. All existing code will continue to work without modifications.

#### Recommended Updates

1. **Update Python version**: Minimum is now Python 3.9
   ```bash
   # Verify your Python version
   python --version  # Should be 3.9+
   ```

2. **Update type hints** (if you're using them):
   ```python
   # Old style
   from typing import Union, Optional
   def func(x: Optional[int]) -> Union[str, int]:
       pass

   # New style (Python 3.10+)
   def func(x: int | None) -> str | int:
       pass
   ```

3. **Leverage new examples**:
   ```bash
   # Check out the NiBabel integration example
   python examples/nibabel_integration.py your_dicom.dcm
   ```

### For Contributors

If you're contributing to the project, note the new requirements:
- **Test coverage**: Maintain 90%+ coverage for new code
- **Type hints**: All public APIs must have complete type annotations
- **Commit messages**: Follow Conventional Commits specification
- **Pre-commit hooks**: Must pass all checks before committing

See [CONTRIBUTING.md](CONTRIBUTING.md) for complete guidelines.

### Acknowledgments

This release represents a complete modernization of the package. Special thanks to:
- The NiBabel team for their excellent CSA header documentation
- The PyDICOM community for DICOM parsing infrastructure
- All contributors who filed issues and provided feedback

### What's Next (Future Releases)

Potential features for future releases:
- CSA header writing support (currently read-only)
- Support for additional Siemens private tags
- Performance optimizations for large batch processing
- Extended ASCCONV parameter documentation
- Additional integration examples (MONAI, SimpleITK, dcmstack)

---

[Unreleased]: https://github.com/open-dicom/csa_header/compare/v2.6.0...HEAD
[2.6.0]: https://github.com/open-dicom/csa_header/compare/v2.5.0...v2.6.0
[2.5.0]: https://github.com/open-dicom/csa_header/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/open-dicom/csa_header/compare/v2.3.1...v2.4.0
[2.3.1]: https://github.com/open-dicom/csa_header/compare/v2.3.0...v2.3.1
[2.3.0]: https://github.com/open-dicom/csa_header/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/open-dicom/csa_header/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/open-dicom/csa_header/compare/v2.0.1...v2.1.0
[2.0.1]: https://github.com/open-dicom/csa_header/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/open-dicom/csa_header/compare/v1.0.2...v2.0.0
[1.0.2]: https://github.com/open-dicom/csa_header/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/open-dicom/csa_header/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/open-dicom/csa_header/releases/tag/v1.0.0
