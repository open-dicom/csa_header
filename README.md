# CSA Header

Parse CSA header information from Siemens MRI acquisitions with Python.

### Package & Distribution
[![PyPI - Version](https://img.shields.io/pypi/v/csa_header.svg)](https://pypi.org/project/csa_header)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/csa_header.svg)](https://pypi.org/project/csa_header)
[![PyPI - Downloads](https://img.shields.io/pypi/dm/csa_header.svg)](https://pypi.org/project/csa_header)

### Build & Quality Assurance
[![Tests](https://github.com/open-dicom/csa_header/actions/workflows/tests.yml/badge.svg)](https://github.com/open-dicom/csa_header/actions/workflows/tests.yml)
[![codecov](https://codecov.io/gh/open-dicom/csa_header/branch/main/graph/badge.svg)](https://codecov.io/gh/open-dicom/csa_header)
[![pre-commit.ci status](https://results.pre-commit.ci/badge/github/open-dicom/csa_header/main.svg)](https://results.pre-commit.ci/latest/github/open-dicom/csa_header/main)

### Code Quality & Style
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Mypy checked](https://img.shields.io/badge/types-Checked%20with%20mypy-blue.svg)](http://mypy-lang.org/)

### Citation & License
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17474447.svg)](https://doi.org/10.5281/zenodo.17474447)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

Some Siemens MRI scans may include CSA headers that provide valuable information about the acquisition and storage of the data. These headers are stored as [private data elements](https://dicom.nema.org/medical/dicom/current/output/html/part05.html#sect_7.8), usually looking something like:

```
(0029,0010) Private Creator                     LO: 'SIEMENS CSA HEADER'
(0029,1008) [CSA Image Header Type]             CS: 'IMAGE NUM 4'
(0029,1009) [CSA Image Header Version]          LO: '20100114'
(0029,1010) [CSA Image Header Info]             OB: Array of 11560 elements
(0029,1018) [CSA Series Header Type]            CS: 'MR'
(0029,1019) [CSA Series Header Version]         LO: '20100114'
(0029,1020) [CSA Series Header Info]            OB: Array of 80248 elements
```

The _CSA Image Header Info_ and _CSA Series Header Info_ elements contain encoded information which is crucial for the correct interpretation of the associated acquisition data.

> For a detailed explanation on the CSA encoding scheme, please see [this](https://nipy.org/nibabel/dicom/siemens_csa.html) excellent article from [NiBabel](https://github.com/nipy/nibabel)'s documentation site.

## Features

- **Fast and Lightweight**: A single dependency (pydicom)
- **Comprehensive Parsing**: Reads CSA type 2 headers (the `SV10` format) and the older type 1 format. Type 1 support
  rests on one real file, so please [report](https://github.com/open-dicom/csa_header/issues) any that fails
- **XA Support**: Reads the MR protocol of syngo MR XA DICOMs, both Enhanced and classic
- **One Call for the Protocol**: `read_protocol()` finds the MR protocol in every supported format
- **ASCCONV Support**: Automatic parsing of embedded ASCCONV protocol parameters
- **Typed**: Ships its type hints (`py.typed`), and `read()` returns `dict[str, CsaTag]`
- **Well-Tested**: Tested on Linux, macOS and Windows with every supported Python version
- **Python 3.10+**: Modern Python with support through Python 3.15
- **NiBabel Compatible**: Integrates seamlessly with neuroimaging workflows

### Supported DICOM Formats

`read_protocol()` reads the MR protocol of all of these:

- **Siemens V-series DICOMs** (such as syngo MR E11): binary CSA headers, usually in `(0029,1010)` and `(0029,1020)`.
  Read their tags with `CsaHeader`.
- **Siemens XA Enhanced DICOMs** (syngo MR XA30, XA60 and later): no CSA headers. The MR protocol is XProtocol text
  in `SharedFunctionalGroupsSequence`.
- **Siemens classic XA DICOMs** (XA files that were not exported as Enhanced, such as syngo MR XA30 and XA51): no CSA
  headers. The MR protocol is XProtocol text at the top level of the file, usually in `(0021,1019)`.

**Table of Contents**

- [Features](#features)
- [Installation](#installation)
- [Quickstart](#quickstart)
- [Advanced Usage](#advanced-usage)
  - [Extracting ASCCONV Protocol](#extracting-ascconv-protocol)
  - [Diffusion MRI (DWI) Parameters](#diffusion-mri-dwi-parameters)
  - [Functional MRI (fMRI) Parameters](#functional-mri-fmri-parameters)
  - [Handling Malformed Headers](#handling-malformed-headers)
  - [Reading a Header Without Parsing Its Protocol](#reading-a-header-without-parsing-its-protocol)
- [Public API](#public-api)
- [Integration with NiBabel](#integration-with-nibabel)
- [Examples](#examples)
- [Tests](#tests)
- [Contributing](#contributing)
- [Citation](#citation)
- [License](#license)

## Installation

```console
pip install csa_header
```

### Optional Dependencies

For working with the provided examples and automatic example data downloading:

```console
pip install csa_header[examples]
```

This installs:
- `nibabel` for NiBabel integration examples
- `pooch` for automatic downloading of example DICOM files

For development (includes pre-commit hooks and IPython):

```console
pip install csa_header[dev]
```

## Quickstart

### Option 1: Using Example Data (Easiest!)

The quickest way to get started is using the built-in example data:

```python
>>> # Install with examples support
>>> # pip install csa_header[examples]
>>>
>>> from csa_header.examples import fetch_example_dicom
>>> from csa_header import CsaHeader
>>> import pydicom
>>>
>>> # Fetch example DICOM (downloads once, then cached)
>>> dicom_path = fetch_example_dicom()
>>> dcm = pydicom.dcmread(dicom_path)
>>>
>>> # Method 1: Let from_dicom() find the header
>>> csa_header = CsaHeader.from_dicom(dcm, 'series')
>>> parsed_csa = csa_header.read()
>>> len(parsed_csa)
79
>>>
>>> # Method 2: Read the element yourself
>>> raw_csa = dcm[(0x29, 0x1020)].value
>>> parsed_csa = CsaHeader(raw_csa).read()
>>> len(parsed_csa)
79
```

**New in version 2.1.0**: `from_dicom()` finds the CSA header through its private creator, so you don't need its DICOM tag number. If a file has lost its private creator element, `from_dicom()` looks at the usual tag instead, and accepts what it finds there if it starts with `SV10`.

The example file is an anonymized Siemens MPRAGE scan hosted on Zenodo: [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17482132.svg)](https://doi.org/10.5281/zenodo.17482132)

### Option 2: Using Your Own DICOM Files

Use [`pydicom`](https://github.com/pydicom/pydicom) to read a DICOM header:

```python
>>> import pydicom
>>> from csa_header import CsaHeader
>>> dcm = pydicom.dcmread("/path/to/file.dcm")
```

**Recommended approach**: let `from_dicom()` find the header.

```python
>>> # Extract CSA Series Header (or use 'image' for Image Header)
>>> csa_header = CsaHeader.from_dicom(dcm, 'series')
>>> if csa_header:
...     parsed_csa = csa_header.read()
...     print(f"Found {len(parsed_csa)} CSA tags")
Found 79 CSA tags
```

**Alternative approach**: read the element yourself, if you know its tag.

```python
>>> # For CSA Series Header Info: (0x0029, 0x1020)
>>> # For CSA Image Header Info:  (0x0029, 0x1010)
>>> data_element = dcm.get((0x29, 0x1020))
>>> if data_element:
...     raw_csa = data_element.value
...     parsed_csa = CsaHeader(raw_csa).read()
```

Example parsed CSA header structure:

```python
>>> parsed_csa
{
    'NumberOfPrescans': {'VR': 'IS', 'VM': 1, 'value': 0},
    'TransmitterCalibration': {'VR': 'DS', 'VM': 1, 'value': 247.102},
    'PhaseGradientAmplitude': {'VR': 'DS', 'VM': 1, 'value': 0.0},
    'ReadoutGradientAmplitude': {'VR': 'DS', 'VM': 1, 'value': 0.0},
    'SelectionGradientAmplitude': {'VR': 'DS', 'VM': 1, 'value': 0.0},
    'GradientDelayTime': {'VR': 'DS',
    'VM': 3,
    'value': [36.0, 35.0, 31.0]},
    'RfWatchdogMask': {'VR': 'IS', 'VM': 1, 'value': 0},
    'RfPowerErrorIndicator': {'VR': 'DS', 'VM': 1, 'value': None},
    'SarWholeBody': {'VR': 'DS', 'VM': 3, 'value': None},
    'Sed': {'VR': 'DS',
    'VM': 3,
    'value': [1000000.0, 324.74800987, 324.74800832]}
    ...
}
```

Each tag is a plain dict. For type checkers and editors, `read()` returns `dict[str, CsaTag]`: `CsaTag` is a
`TypedDict` with the keys `VR`, `VM` and `value`, importable from `csa_header`.

### Reading the MR Protocol

Siemens files keep the MR protocol in different places, depending on the scanner's software version and on how the file
was exported. `read_protocol()` looks in each of them and returns the parsed protocol:

```python
>>> from csa_header import read_protocol
>>>
>>> protocol = read_protocol(dcm)
>>> protocol['tProtocolName']
'localizer'
>>> protocol['sSliceArray']['lSize']
13
```

It returns `None` if the file holds no protocol in those places, and raises `CsaReadError` if the protocol, or the
series header that should hold it, is corrupted.

**New in version 2.6.0.** Earlier versions need a different call for V-series and XA Enhanced files, and cannot find the
protocol of classic XA files.

### Working with XA Enhanced DICOMs

XA Enhanced DICOMs (syngo MR XA30, XA60 and later) have no binary CSA headers, so `CsaHeader.from_dicom()` returns
`None` for them. They store the MR protocol as XProtocol text in a private element of `SharedFunctionalGroupsSequence`,
which `CsaAsciiHeader.from_dicom()` reads:

```python
>>> import pydicom
>>> from csa_header import CsaAsciiHeader
>>>
>>> dcm = pydicom.dcmread("xa_enhanced.dcm")
>>> protocol_header = CsaAsciiHeader.from_dicom(dcm)
>>> protocol = protocol_header.parsed
>>> protocol['tProtocolName']
'localizer'
>>> protocol['sSliceArray']['lSize']
13
```

The protocol is parsed the same way as the `MrPhoenixProtocol` value of a V-series series header. If your files come in
more than one format, use [`read_protocol()`](#reading-the-mr-protocol) instead.

## Advanced Usage

The outputs below come from other scans than the Quickstart's example file: the protocol values from the series header
of a resting-state fMRI scan, and the diffusion and slice timing values from the image header of a diffusion scan stored
as mosaics. The Quickstart's file is an MPRAGE scan, so its diffusion and slice timing tags are empty (`None`).

### Extracting ASCCONV Protocol

CSA headers often contain the complete scanner protocol in ASCCONV format under the `MrPhoenixProtocol` tag. This is automatically parsed into a nested dictionary:

```python
>>> series_header = CsaHeader.from_dicom(dcm, 'series').read()
>>> protocol = series_header['MrPhoenixProtocol']['value']
>>> # ASCCONV gives times in microseconds
>>> tr = protocol['alTR'][0] / 1000  # Repetition time
>>> te = protocol['alTE'][0] / 1000  # Echo time
>>> print(f"TR: {tr} ms, TE: {te} ms")
TR: 2000.0 ms, TE: 30.0 ms
```

### Diffusion MRI (DWI) Parameters

Extract diffusion-specific parameters for DTI/DWI analysis:

```python
>>> # From the image header, usually (0x0029, 0x1010)
>>> image_header = CsaHeader.from_dicom(dcm, 'image').read()
>>> b_value = image_header['B_value']['value']
>>> gradient = image_header['DiffusionGradientDirection']['value']
>>> print(f"B-value: {b_value}, Gradient: {gradient}")
B-value: 0, Gradient: [0.57735026, 0.57735038, 0.57735032]
```

### Functional MRI (fMRI) Parameters

Extract slice timing for slice timing correction:

```python
>>> # Also from the image header, usually (0x0029, 0x1010)
>>> image_header = CsaHeader.from_dicom(dcm, 'image').read()
>>> slice_times = image_header['MosaicRefAcqTimes']['value']
>>> n_slices = image_header['NumberOfImagesInMosaic']['value']
>>> print(f"Slice times: {slice_times[:3]}... ({n_slices} slices)")
Slice times: [0.0, 1380.0, 277.5]... (9 slices)
```

### Handling Malformed Headers

`read()` raises `CsaReadError` for any truncated or corrupted CSA header, and `AscconvParseError`, a subclass, for an
invalid ASCCONV protocol. Both can be imported from `csa_header`. One `except CsaReadError` lets a batch job skip such files:

```python
>>> from csa_header import CsaHeader, CsaReadError
>>> truncated = dcm[0x0029, 0x1010].value[:100]
>>> try:
...     image_header = CsaHeader(truncated).read()
... except CsaReadError:
...     image_header = None  # Skip this file
>>> print(image_header)
None
```

`CsaReadError` is also a `ValueError`, so existing `except ValueError` handlers catch it too.

### Reading a Header Without Parsing Its Protocol

A series header's `read()` fails as a whole when its ASCCONV protocol cannot be parsed. To keep the other tags, leave
the protocol as text with `parse_protocol=False`, then parse it on its own:

```python
>>> from csa_header import CsaAsciiHeader, CsaHeader, CsaReadError
>>> series_header = CsaHeader.from_dicom(dcm, 'series').read(parse_protocol=False)
>>> protocol_text = series_header['MrPhoenixProtocol']['value']
>>> try:
...     protocol = CsaAsciiHeader(protocol_text).parsed
... except CsaReadError:
...     protocol = None  # The other tags are still in series_header
>>> print(f"{len(series_header)} tags, protocol parsed: {protocol is not None}")
79 tags, protocol parsed: True
```

## Public API

Other projects can rely on the names below. None of them will be removed, renamed or changed in a way that breaks
working code before the next major version (3.0).

From `csa_header`:

- `CsaHeader`: create it from a header's bytes or with `from_dicom()`, then call `read()`, or
  `read(parse_protocol=False)` to leave a series header's protocol as text. The result stays a plain dict that maps each
  tag's name to a dict with the keys `VR`, `VM` and `value`.
- `CsaAsciiHeader`: create it from protocol text or with `from_dicom()`, then use `parsed`, `parse()` or `n_slices`.
- `read_protocol`: takes a pydicom dataset and returns its parsed MR protocol as a plain dict, or `None` if it finds
  none. A minor release may teach it to look in more places, so a file that gives `None` today may give a protocol later.
- `CsaTag` and `CsaValue`: the types of `read()`'s result, for type checkers.
- `CsaError`, `CsaReadError` and `AscconvParseError`: each is a subclass of the one before it, and `CsaReadError` stays
  a `ValueError`.
- `__version__`: the installed version, as a string.

From `csa_header.ascii`, for protocol text that does not come from a DICOM file:

- `parse_ascconv`: finds the ASCCONV section in a longer text, and returns the parsed protocol and the attributes of
  the section's BEGIN line.
- `parse_ascconv_text`: parses the lines of a section, without its BEGIN and END lines.
- `AscconvParseError` and `CsaAsciiHeader`: the same classes as in `csa_header`.

From `csa_header.examples`: `fetch_example_dicom()`, `list_example_files()` and `get_example_info()`.

Everything else may change in a minor release. That includes other modules, methods and constants, the text of error
messages, and which malformed headers are refused.

## Integration with NiBabel

`csa_header` works seamlessly with [NiBabel](https://nipy.org/nibabel/) for comprehensive neuroimaging workflows. The `from_dicom()` method provides a nibabel-style API for extracting CSA headers.

`nib.load()` cannot open a DICOM file. NiBabel reads one through its DICOM wrapper, which takes the same pydicom
dataset as `from_dicom()`:

```python
import pydicom
from nibabel.nicom import dicomwrappers
from csa_header import CsaHeader

dcm = pydicom.dcmread('scan.dcm')

# Use NiBabel for the image data and its orientation
dicom_wrapper = dicomwrappers.wrapper_from_data(dcm)
data = dicom_wrapper.get_data()
affine = dicom_wrapper.affine

# Use csa_header for the CSA metadata
csa_header = CsaHeader.from_dicom(dcm, 'image')
if csa_header:
    csa_info = csa_header.read()
    slice_times = csa_info.get('MosaicRefAcqTimes', {}).get('value') or []

    print(f"Image shape: {data.shape}")
    print(f"Slice timing from CSA: {len(slice_times)} time points")
```

### Use Cases with NiBabel

- **Slice Timing Correction**: Extract `MosaicRefAcqTimes` for accurate fMRI preprocessing
- **Diffusion Imaging**: Get b-values and gradient directions for DTI analysis
- **Protocol Verification**: Confirm acquisition parameters match expected values
- **Quality Assurance**: Extract technical parameters for QA pipelines
- **BIDS Conversion**: Generate complete metadata for BIDS-compliant datasets

See [examples/nibabel_integration.py](https://github.com/open-dicom/csa_header/blob/main/examples/nibabel_integration.py) for complete integration examples.

## Related Projects

### NiBabel

[NiBabel](https://nipy.org/nibabel/) is a comprehensive neuroimaging file format library that pioneered CSA header parsing in Python. The `csa_header` package focuses specifically on CSA header parsing with a lightweight, dependency-minimal approach, while NiBabel provides broader neuroimaging format support.

The `from_dicom()` method was inspired by nibabel's `get_csa_header()` function, adapted to fit `csa_header`'s focused API design.

**When to use each:**
- **Use `csa_header`** when you need fast, lightweight CSA parsing with minimal dependencies
- **Use NiBabel** when you need comprehensive neuroimaging format support (NIfTI, DICOM, MINC, etc.)
- **Use both together** for complete neuroimaging workflows (see [Integration with NiBabel](#integration-with-nibabel))

For more on NiBabel's CSA header support, see: https://nipy.org/nibabel/dicom/siemens_csa.html

### PyDICOM

Our DICOM integration is powered by the excellent [PyDICOM](https://github.com/pydicom/pydicom) library, which provides comprehensive DICOM file parsing capabilities. `csa_header` extends PyDICOM by providing specialized parsing for Siemens' proprietary CSA header format.

## Examples

The [examples/](https://github.com/open-dicom/csa_header/tree/main/examples) directory contains comprehensive usage examples:

- **[basic_usage_example.py](https://github.com/open-dicom/csa_header/blob/main/examples/basic_usage_example.py)**: Beginner-friendly introduction using example data
  - Automatic download of example DICOM files
  - Basic CSA header parsing
  - Accessing specific CSA tags
  - Perfect for first-time users!

- **[nibabel_integration.py](https://github.com/open-dicom/csa_header/blob/main/examples/nibabel_integration.py)**: Complete workflow combining csa_header with NiBabel
  - Extract DWI parameters (b-values, gradients)
  - Extract fMRI parameters (slice timing, TR/TE)
  - Parse ASCCONV protocol parameters
  - Functions to reuse for batch processing (see [examples/README.md](https://github.com/open-dicom/csa_header/blob/main/examples/README.md#batch-processing))

Run examples:
```bash
# Basic example with automatic data download
python examples/basic_usage_example.py

# NiBabel integration with your own DICOM
python examples/nibabel_integration.py path/to/siemens_dicom.dcm
```

## Tests

This package uses [`hatch`](https://hatch.pypa.io/) to manage development and packaging. To run the tests, simply run:

```
hatch run test:test
```

### Coverage

To run the tests with [`coverage`](https://coverage.readthedocs.io/), run:

```
hatch run test:cov
```

Or, to automatically generate an HTML report and open it in your default browser:

```
hatch run test:cov-show
```

## Contributing

Contributions are welcome! This project is community-maintained and aims to be a reliable tool for the medical imaging community.

### How to Contribute

1. **Report Issues**: Found a bug or have a feature request? [Open an issue](https://github.com/open-dicom/csa_header/issues/new/choose)
2. **Submit Pull Requests**: See [CONTRIBUTING.md](https://github.com/open-dicom/csa_header/blob/main/CONTRIBUTING.md) for detailed guidelines
3. **Improve Documentation**: Help make the docs better
4. **Share Examples**: Contribute integration examples or use cases

### Development Setup

```bash
# Clone the repository
git clone https://github.com/open-dicom/csa_header.git
cd csa_header

# Install hatch
pip install hatch

# Run tests
hatch run test:test

# Run linting
hatch run lint:all

# Install pre-commit hooks
hatch run pre-commit install
```

See [CONTRIBUTING.md](https://github.com/open-dicom/csa_header/blob/main/CONTRIBUTING.md) for complete development guidelines including:
- Code style requirements
- Testing and coverage requirements
- Commit message conventions
- Pull request process

## Citation

If you use `csa_header` in your research, please cite it using the following:

**BibTeX:**
```bibtex
@software{baratz_2026_csa_header,
  author       = {Baratz, Zvi and Brett, Matthew},
  title        = {csa_header: Parse CSA header information from Siemens MRI acquisitions},
  year         = 2026,
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.17474447},
  url          = {https://doi.org/10.5281/zenodo.17474447}
}
```

**APA:**
```
Baratz, Z., & Brett, M. (2026). csa_header: Parse CSA header information from Siemens MRI acquisitions. Zenodo. https://doi.org/10.5281/zenodo.17474447
```

This DOI covers all versions and always resolves to the latest release. To cite the specific version you used, find its own DOI on the [Zenodo record](https://doi.org/10.5281/zenodo.17474447).

Alternatively, you can use the [CITATION.cff](https://github.com/open-dicom/csa_header/blob/main/CITATION.cff) file in this repository, which is automatically recognized by GitHub and can be imported into reference managers.

## License

`csa_header` is distributed under the terms of the [MIT](https://spdx.org/licenses/MIT.html) license.
