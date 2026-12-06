"""Tests that the scripts in examples/ extract the right values."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pydicom
import pytest

from tests.fixtures import DWI_CSA_IMAGE_HEADER_INFO, RSFMRI_CSA_SERIES_HEADER_INFO

#: Directory of the example scripts.
EXAMPLES_DIR = Path(__file__).parent.parent / "examples"

#: The NiBabel integration example script.
NIBABEL_EXAMPLE_PATH = EXAMPLES_DIR / "nibabel_integration.py"

#: The basic usage example script.
BASIC_USAGE_EXAMPLE_PATH = EXAMPLES_DIR / "basic_usage_example.py"

#: Stand-in path the example functions receive; dcmread is patched to ignore it.
FAKE_DICOM_PATH = "siemens_dwi.dcm"


def load_example_script(script_path: Path) -> ModuleType:
    """
    Import an example script as a module.

    Parameters
    ----------
    script_path : Path
        Path of the script in examples/

    Returns
    -------
    ModuleType
        The example module
    """
    spec = importlib.util.spec_from_file_location(script_path.stem, script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def siemens_dataset() -> pydicom.Dataset:
    """A Siemens dataset holding the bundled DWI image and rsfMRI series CSA headers."""
    dataset = pydicom.Dataset()
    dataset.Manufacturer = "SIEMENS"
    csa_block = dataset.private_block(0x0029, "SIEMENS CSA HEADER", create=True)
    csa_block.add_new(0x10, "OB", DWI_CSA_IMAGE_HEADER_INFO.read_bytes())
    csa_block.add_new(0x20, "OB", RSFMRI_CSA_SERIES_HEADER_INFO.read_bytes())
    return dataset


@pytest.fixture
def nibabel_example(monkeypatch: pytest.MonkeyPatch, siemens_dataset: pydicom.Dataset) -> ModuleType:
    """The NiBabel example module, reading the Siemens dataset."""
    module = load_example_script(NIBABEL_EXAMPLE_PATH)
    monkeypatch.setattr(module.pydicom, "dcmread", lambda _path: siemens_dataset)
    return module


def test_acquisition_parameters_are_values_from_the_image_header(nibabel_example: ModuleType):
    """Parameters are the tags' values (not whole tag dicts), read from the image header."""
    params = nibabel_example.get_acquisition_parameters(FAKE_DICOM_PATH)
    assert params["b_value"] == 0
    assert params["gradient_direction"] == [0.57735026, 0.57735038, 0.57735032]
    assert params["n_slices_mosaic"] == 9
    assert params["slice_times"][:3] == [0.0, 1380.0, 277.5]


def test_ascconv_protocol_comes_from_the_series_header(nibabel_example: ModuleType):
    """The protocol is the parsed ASCCONV dict of the series header's MrPhoenixProtocol."""
    protocol = nibabel_example.get_ascconv_protocol(FAKE_DICOM_PATH)
    assert protocol["alTR"] == [2000000]


def test_fmri_times_are_in_milliseconds(nibabel_example: ModuleType):
    """ASCCONV times are in microseconds; the example reports milliseconds."""
    fmri_params = nibabel_example.extract_fmri_parameters(FAKE_DICOM_PATH)
    assert fmri_params["TR_ms"] == 2000.0
    assert fmri_params["TE_ms"] == 30.0
    assert fmri_params["flip_angle"] == 82.0


def test_dwi_parameters_include_the_b_value(nibabel_example: ModuleType):
    """DWI parameters come from the image header."""
    dwi_params = nibabel_example.extract_dwi_parameters(FAKE_DICOM_PATH)
    assert dwi_params["b_value"] == 0
    assert dwi_params["diffusion_scheme"] == 1


def test_basic_usage_example_finds_every_tag_it_looks_up(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], siemens_dataset: pydicom.Dataset
):
    """The tags the basic example prints are all in the header it reads them from."""
    module = load_example_script(BASIC_USAGE_EXAMPLE_PATH)
    monkeypatch.setattr(module, "fetch_example_dicom", lambda *_args: FAKE_DICOM_PATH)
    monkeypatch.setattr(module.pydicom, "dcmread", lambda _path: siemens_dataset)
    module.inspect_specific_tags()
    output = capsys.readouterr().out
    assert "Not found" not in output
    assert "AcquisitionMatrixText (VM=1): 128p*128" in output
