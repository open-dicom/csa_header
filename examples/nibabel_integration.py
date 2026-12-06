"""
NiBabel Integration Example
============================

This example demonstrates how to use csa_header with NiBabel to extract
CSA header information from Siemens MRI DICOM files and integrate it
with neuroimaging workflows.

Prerequisites
-------------
pip install csa_header nibabel pydicom

"""

import pydicom

from csa_header import CsaHeader

# Optional: NiBabel reads the image data of a DICOM through its DICOM wrappers
try:
    from nibabel.nicom import dicomwrappers

    NIBABEL_AVAILABLE = True
except ImportError:
    NIBABEL_AVAILABLE = False
    print("NiBabel not available. Install with: pip install nibabel")


#: ASCCONV protocols give times in microseconds.
MICROSECONDS_PER_MILLISECOND = 1000

#: Acquisition parameters read from the image CSA header, by the tag they come from.
IMAGE_HEADER_PARAMETERS = {
    "slice_times": "MosaicRefAcqTimes",  # Crucial for fMRI slice timing correction
    "n_slices_mosaic": "NumberOfImagesInMosaic",
    "phase_encoding_positive": "PhaseEncodingDirectionPositive",
    "b_value": "B_value",  # Diffusion weighting
    "gradient_direction": "DiffusionGradientDirection",
    "slice_position": "SlicePosition_PCS",
}


def get_tag_value(csa_header_info, tag_name):
    """
    Return the value of one tag of a parsed CSA header.

    Parameters
    ----------
    csa_header_info : dict or None
        Parsed CSA header, as returned by ``CsaHeader.read()``
    tag_name : str
        Name of the tag, such as ``'B_value'``

    Returns
    -------
    Any
        The tag's value, or None if the header or the tag is missing
    """
    if not csa_header_info or tag_name not in csa_header_info:
        return None
    return csa_header_info[tag_name]["value"]


def extract_csa_from_dicom(dicom_path):
    """
    Extract the CSA headers from a Siemens DICOM file.

    Parameters
    ----------
    dicom_path : str
        Path to Siemens DICOM file

    Returns
    -------
    dict
        The parsed image header, usually (0029,1010), as ``'image_header'``,
        and the parsed series header, usually (0029,1020), as
        ``'series_header'``. Either is None if the file has no such header.
    """
    # Load DICOM file
    dcm = pydicom.dcmread(dicom_path)

    # Check if it's a Siemens file with CSA headers
    if not hasattr(dcm, "Manufacturer"):
        raise ValueError("No manufacturer information found")

    if "SIEMENS" not in dcm.Manufacturer.upper():
        raise ValueError(f"Not a Siemens file (manufacturer: {dcm.Manufacturer})")

    # from_dicom() finds each header through its private creator
    csa_headers = {}
    for csa_type in ("image", "series"):
        csa_header = CsaHeader.from_dicom(dcm, csa_type)
        csa_header_info = csa_header.read() if csa_header else None
        if csa_header_info:
            print(f"{csa_type.capitalize()} header contains {len(csa_header_info)} tags")
        csa_headers[f"{csa_type}_header"] = csa_header_info
    return csa_headers


def get_acquisition_parameters(dicom_path):
    """
    Extract common MRI acquisition parameters from the image CSA header.

    Parameters
    ----------
    dicom_path : str
        Path to Siemens DICOM file

    Returns
    -------
    dict
        Common acquisition parameters, for the tags the header holds
    """
    image_header = extract_csa_from_dicom(dicom_path)["image_header"]
    params = {}
    for param_name, tag_name in IMAGE_HEADER_PARAMETERS.items():
        value = get_tag_value(image_header, tag_name)
        if value is not None:
            params[param_name] = value
    return params


def get_ascconv_protocol(dicom_path):
    """
    Extract the ASCCONV protocol parameters from the series CSA header.

    The ASCCONV section contains detailed scanner protocol parameters
    in a structured format. csa_header parses it into a nested dictionary.

    Parameters
    ----------
    dicom_path : str
        Path to Siemens DICOM file

    Returns
    -------
    dict or None
        ASCCONV protocol dictionary, or None if the file has none
    """
    series_header = extract_csa_from_dicom(dicom_path)["series_header"]
    return get_tag_value(series_header, "MrPhoenixProtocol")


def extract_dwi_parameters(dicom_path):
    """
    Extract diffusion-weighted imaging (DWI) specific parameters.

    Parameters
    ----------
    dicom_path : str
        Path to Siemens DWI DICOM file

    Returns
    -------
    dict
        DWI-specific parameters
    """
    params = get_acquisition_parameters(dicom_path)
    protocol = get_ascconv_protocol(dicom_path)

    dwi_params = {key: params[key] for key in ("b_value", "gradient_direction") if key in params}

    # Additional DWI parameters from protocol
    diffusion = protocol.get("sDiffusion", {}) if protocol else {}
    if "lDiffDirections" in diffusion:
        dwi_params["n_directions"] = diffusion["lDiffDirections"]
    if "dsScheme" in diffusion:
        dwi_params["diffusion_scheme"] = diffusion["dsScheme"]

    return dwi_params


def extract_fmri_parameters(dicom_path):
    """
    Extract functional MRI specific parameters.

    Parameters
    ----------
    dicom_path : str
        Path to Siemens fMRI DICOM file

    Returns
    -------
    dict
        fMRI-specific parameters
    """
    params = get_acquisition_parameters(dicom_path)
    protocol = get_ascconv_protocol(dicom_path)

    fmri_params = {}

    # Slice timing (critical for slice timing correction)
    if "slice_times" in params:
        fmri_params["slice_times"] = params["slice_times"]

    # Mosaic information
    if "n_slices_mosaic" in params:
        fmri_params["n_slices"] = params["n_slices_mosaic"]

    # Phase encoding direction (needed for distortion correction)
    if "phase_encoding_positive" in params:
        fmri_params["phase_encoding_positive"] = params["phase_encoding_positive"]

    # Additional fMRI parameters from protocol
    if protocol:
        # TR and TE (Repetition and Echo Time) are in microseconds
        if protocol.get("alTR"):
            fmri_params["TR_ms"] = protocol["alTR"][0] / MICROSECONDS_PER_MILLISECOND
        if protocol.get("alTE"):
            fmri_params["TE_ms"] = protocol["alTE"][0] / MICROSECONDS_PER_MILLISECOND

        # Flip angle
        if protocol.get("adFlipAngleDegree"):
            fmri_params["flip_angle"] = protocol["adFlipAngleDegree"][0]

    return fmri_params


def nibabel_workflow_example(dicom_path):
    """
    Complete workflow example combining csa_header and NiBabel.

    This demonstrates how to:
    1. Extract CSA header information
    2. Read the image data with NiBabel
    3. Combine standard DICOM and CSA information

    Parameters
    ----------
    dicom_path : str
        Path to Siemens DICOM file
    """
    if not NIBABEL_AVAILABLE:
        print("This example requires NiBabel. Install with: pip install nibabel")
        return

    print(f"\nAnalyzing: {dicom_path}\n")
    print("=" * 70)

    # 1. Load with pydicom for CSA extraction
    dcm = pydicom.dcmread(dicom_path)
    print(f"Manufacturer: {dcm.Manufacturer}")
    print(f"Model: {dcm.ManufacturerModelName}")
    print(f"Sequence: {dcm.SeriesDescription if hasattr(dcm, 'SeriesDescription') else 'N/A'}")

    # 2. Extract CSA headers
    print("\n" + "=" * 70)
    print("CSA Header Information:")
    print("=" * 70)
    csa_info = extract_csa_from_dicom(dicom_path)

    if csa_info["series_header"]:
        print(f"\nSeries header tags: {list(csa_info['series_header'].keys())[:10]}...")

    if csa_info["image_header"]:
        print(f"Image header tags: {list(csa_info['image_header'].keys())[:10]}...")

    # 3. Extract acquisition parameters
    print("\n" + "=" * 70)
    print("Acquisition Parameters:")
    print("=" * 70)
    params = get_acquisition_parameters(dicom_path)
    for key, value in params.items():
        if isinstance(value, (list, tuple)) and len(value) > 5:
            print(f"{key}: [{value[0]}, {value[1]}, ..., {value[-1]}] (length: {len(value)})")
        else:
            print(f"{key}: {value}")

    # 4. Read the image with NiBabel. nib.load() cannot open a DICOM file, but
    # NiBabel's DICOM wrapper reads the pydicom dataset loaded above.
    try:
        print("\n" + "=" * 70)
        print("NiBabel Image Information:")
        print("=" * 70)
        dicom_wrapper = dicomwrappers.wrapper_from_data(dcm)
        image_data = dicom_wrapper.get_data()
        print(f"Shape: {image_data.shape}")
        print(f"Data type: {image_data.dtype}")
        print(f"Affine:\n{dicom_wrapper.affine}")
    except Exception as e:
        print(f"Could not load with NiBabel: {e}")

    # 5. Protocol parameters
    print("\n" + "=" * 70)
    print("Protocol Parameters (ASCCONV):")
    print("=" * 70)
    protocol = get_ascconv_protocol(dicom_path)
    if protocol:
        # Print first few protocol parameters
        count = 0
        for key in list(protocol.keys())[:5]:
            print(f"{key}: {protocol[key]}")
            count += 1
        if len(protocol) > 5:
            print(f"... and {len(protocol) - 5} more parameters")
    else:
        print("No ASCCONV protocol found")


def main():
    """
    Main example function.

    Usage:
        python nibabel_integration.py path/to/siemens_dicom.dcm
    """
    import sys

    if len(sys.argv) < 2:
        print(__doc__)
        print("\nUsage:")
        print("  python nibabel_integration.py <path_to_siemens_dicom>")
        print("\nExample:")
        print("  python nibabel_integration.py /path/to/MRI_scan.dcm")
        return

    dicom_path = sys.argv[1]

    try:
        nibabel_workflow_example(dicom_path)
    except FileNotFoundError:
        print(f"Error: File not found: {dicom_path}")
    except ValueError as e:
        print(f"Error: {e}")
    except Exception as e:
        print(f"Unexpected error: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
