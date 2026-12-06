# csa_header Examples

This directory contains examples demonstrating how to use csa_header in various scenarios.

## Getting Started

### Quick Start with Example Data

The easiest way to get started is using the built-in example data:

```bash
# Install with examples support
pip install csa_header[examples]

# Run the basic example
python basic_usage_example.py
```

This automatically downloads an anonymized example DICOM file from Zenodo (cached locally after first download).

## Examples

### Basic Usage (`basic_usage_example.py`)

Simple introduction to csa_header using built-in example data. Perfect for first-time users!

**Features:**
- Automatic download of example DICOM data (no need to find your own files)
- Basic CSA header parsing
- Accessing specific CSA tags
- Clear, beginner-friendly code

**Usage:**
```bash
python basic_usage_example.py
```

**Prerequisites:**
```bash
pip install csa_header[examples]
```

**Example output (shortened):**
```
======================================================================
BASIC CSA HEADER PARSING EXAMPLE
======================================================================

Available example files:
  - mprage_example_anon.dcm

Downloading example DICOM (cached after first download)...
✓ Example file cached at: /home/user/.cache/csa_header/mprage_example_anon.dcm
...
Parsed 101 tags from image header
...
Parsed 79 tags from series header
...
Selected acquisition parameters:
  AcquisitionMatrixText (VM=1): 224*224
  RealDwellTime (VM=1): 12400
...
```

### NiBabel Integration (`nibabel_integration.py`)

Comprehensive example showing how to integrate csa_header with NiBabel for neuroimaging workflows.

**Features:**
- Extract CSA headers from Siemens DICOM files
- Parse acquisition parameters (slice timing, b-values, etc.)
- Extract ASCCONV protocol parameters
- DWI-specific parameter extraction
- fMRI-specific parameter extraction
- Complete workflow combining pydicom, csa_header, and NiBabel

**Usage:**
```bash
python nibabel_integration.py path/to/siemens_dicom.dcm
```

**Prerequisites:**
```bash
pip install csa_header nibabel pydicom
```

**Example output** for the example DICOM (shortened):
```
Analyzing: /home/user/.cache/csa_header/mprage_example_anon.dcm

======================================================================
Manufacturer: SIEMENS
Model: Prisma
Sequence: MPRAGE_EnchancedContrast

======================================================================
CSA Header Information:
======================================================================
Image header contains 101 tags
Series header contains 79 tags
...
======================================================================
Acquisition Parameters:
======================================================================
...
phase_encoding_positive: 1
slice_position: [-106.14937656, -165.42824882, -54.18710204]

======================================================================
NiBabel Image Information:
======================================================================
Shape: (224, 224)
Data type: uint16
...
```

## Use Cases

The snippets below that import from `examples.nibabel_integration` run from the root of a clone of this repository: the
`examples` directory is not part of the installed package.

### Diffusion MRI (DWI/DTI)

Extract b-values, gradient directions, and diffusion scheme:

```python
from examples.nibabel_integration import extract_dwi_parameters

dwi_params = extract_dwi_parameters('dwi_scan.dcm')
print(f"B-value: {dwi_params['b_value']}")
print(f"Gradient: {dwi_params['gradient_direction']}")
```

### Functional MRI (fMRI)

Extract slice timing for slice timing correction:

```python
from examples.nibabel_integration import extract_fmri_parameters

fmri_params = extract_fmri_parameters('fmri_scan.dcm')
print(f"Slice times: {fmri_params['slice_times']}")
print(f"TR: {fmri_params['TR_ms']} ms")
```

### Protocol Parameters

Extract detailed scanner protocol:

```python
from examples.nibabel_integration import get_ascconv_protocol

protocol = get_ascconv_protocol('scan.dcm')
# Access nested protocol parameters
tr = protocol['alTR'][0]
te = protocol['alTE'][0]
```

## Integration Patterns

### With NiBabel

`nib.load()` cannot open a DICOM file, so read the image through NiBabel's DICOM wrapper:

```python
from nibabel.nicom import dicomwrappers
from csa_header import CsaHeader
import pydicom

# Load DICOM
dcm = pydicom.dcmread('scan.dcm')
dicom_wrapper = dicomwrappers.wrapper_from_data(dcm)

# Extract the image CSA header
csa_header = CsaHeader.from_dicom(dcm, 'image')
csa_info = csa_header.read() if csa_header else {}

# Use both standard DICOM and CSA info
print(f"Shape: {dicom_wrapper.image_shape}")
print(f"Slice times from CSA: {csa_info.get('MosaicRefAcqTimes', {}).get('value')}")
```

### With dcm2niix

Extract CSA information to complement dcm2niix conversions:

```python
# After running dcm2niix, extract additional CSA parameters
from examples.nibabel_integration import get_acquisition_parameters

params = get_acquisition_parameters('original.dcm')
# Use params to create BIDS-compatible JSON sidecar
```

### Batch Processing

Process multiple DICOM series:

```python
from pathlib import Path
from pydicom.errors import InvalidDicomError
from examples.nibabel_integration import extract_csa_from_dicom

dicom_dir = Path('/path/to/dicom/series')
for dcm_file in dicom_dir.glob('*.dcm'):
    try:
        csa_info = extract_csa_from_dicom(str(dcm_file))
        # Process CSA information
    except (InvalidDicomError, ValueError) as e:  # Not a DICOM file, not Siemens, or a corrupted CSA header
        print(f"Skipping {dcm_file}: {e}")
```

## Common CSA Header Tags

### Image Header Tags (0x0029, 0x1010)

- `MosaicRefAcqTimes`: Slice acquisition times (ms)
- `NumberOfImagesInMosaic`: Number of slices in mosaic image
- `PhaseEncodingDirectionPositive`: Phase encoding direction
- `B_value`: Diffusion b-value (s/mm²)
- `DiffusionGradientDirection`: Gradient direction vector
- `SlicePosition_PCS`: Slice position in patient coordinate system
- `ImaAbsTablePosition`: Absolute table position
- `ImaRelTablePosition`: Relative table position

### Series Header Tags (0x0029, 0x1020)

- `MrPhoenixProtocol`: Complete scanner protocol (ASCCONV format), including the slice positions (`sSliceArray`)
- `TransmitterCalibration`: Transmitter reference amplitude (V)
- `CoilString`: Receive coils used
- `PATModeText`: Parallel imaging mode and factor, such as `p2`

## Tips and Best Practices

1. **Always check manufacturer**: Verify the DICOM is from Siemens before parsing CSA headers
   ```python
   if 'SIEMENS' not in dcm.Manufacturer.upper():
       raise ValueError("Not a Siemens file")
   ```

2. **Handle missing tags gracefully**: Not all Siemens files have all CSA tags, and a tag can be present with no value
   ```python
   b_value = csa_info.get('B_value', {}).get('value')
   if b_value is None:
       print("No b-value found (not a DWI scan)")
   ```

3. **Check CSA header type**: CSA headers come in type 1 and type 2 formats. csa_header reads type 2 only
   ```python
   csa = CsaHeader(data)
   print(f"CSA Type: {csa.csa_type}")
   ```

4. **Parse ASCCONV carefully**: The protocol dictionary is deeply nested
   ```python
   if 'sDiffusion' in protocol:
       if 'lDiffDirections' in protocol['sDiffusion']:
           n_dirs = protocol['sDiffusion']['lDiffDirections']
   ```

5. **Validate extracted values**: CSA headers can contain unexpected data
   ```python
   slice_times = csa_info.get('MosaicRefAcqTimes', {}).get('value') or []
   if not isinstance(slice_times, list):
       slice_times = [slice_times]
   ```

## Contributing Examples

Have a useful integration pattern? Consider contributing!

See [CONTRIBUTING.md](../CONTRIBUTING.md) for guidelines.

Examples should:
- Be well-documented with docstrings
- Include error handling
- Show realistic use cases
- Be runnable with minimal setup
- Include example output

## Additional Resources

- [NiBabel Documentation](https://nipy.org/nibabel/)
- [PyDICOM Documentation](https://pydicom.github.io/)
- [DICOM Standard](https://www.dicomstandard.org/)
- [Siemens CSA Header Format](https://nipy.org/nibabel/dicom/siemens_csa.html)
