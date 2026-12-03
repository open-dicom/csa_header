"""
Write a trimmed copy of an XA Enhanced DICOM for the test suite.

The copy keeps only what csa_header's XA tests read: the SOP class, the
scanner's make, model and software version, and the XProtocol element in the
shared functional groups. Pixel data and every patient, institution, station,
date and serial attribute are dropped.

Requires pydicom 3.

Usage::

    python make_trimmed_fixtures.py SOURCE_DICOM OUTPUT_DICOM

See README.md in this directory for where the source files come from.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

#: Top-level attributes copied from the source dataset.
KEPT_KEYWORDS = ("SOPClassUID", "Modality", "Manufacturer", "ManufacturerModelName", "SoftwareVersions")

#: Siemens' private group and creator for the XA "SDS" elements.
SDS_GROUP = 0x0021
SDS_CREATOR = "SIEMENS MR SDS 01"

#: Element offsets, within the SDS block, of the MR protocol sequence and of its XProtocol text.
PROTOCOL_SEQUENCE_OFFSET = 0xFE
XPROTOCOL_OFFSET = 0x19

#: Command-line arguments: the source path and the output path.
EXPECTED_ARGUMENT_COUNT = 2


def read_xprotocol(source: Dataset, source_name: str) -> bytes:
    """
    Return the XProtocol bytes stored in the source's shared functional groups.

    Parameters
    ----------
    source : Dataset
        An XA Enhanced DICOM dataset.
    source_name : str
        The source's file name, for the error message.

    Returns
    -------
    bytes
        The value of the XProtocol element, usually (0021,1019).

    Raises
    ------
    SystemExit
        If the source has no XA Enhanced protocol.
    """
    try:
        shared_group = source.SharedFunctionalGroupsSequence[0]
        protocol_sequence = shared_group.private_block(SDS_GROUP, SDS_CREATOR)[PROTOCOL_SEQUENCE_OFFSET].value
        protocol_item = protocol_sequence[0]
        return bytes(protocol_item.private_block(SDS_GROUP, SDS_CREATOR)[XPROTOCOL_OFFSET].value)
    except (AttributeError, IndexError, KeyError) as error:
        message = f"{source_name}: no XA Enhanced protocol found ({error!r})"
        raise SystemExit(message) from error


def build_trimmed_dataset(source: Dataset, source_name: str) -> Dataset:
    """
    Return a dataset that holds only the kept attributes and the XProtocol element.

    Parameters
    ----------
    source : Dataset
        An XA Enhanced DICOM dataset.
    source_name : str
        The source's file name, from which the new instance UID is derived.

    Returns
    -------
    Dataset
        The trimmed dataset, with file meta information for writing.
    """
    # Deriving the UID from the file name keeps the output reproducible.
    instance_uid = generate_uid(entropy_srcs=[source_name])

    protocol_item = Dataset()
    protocol_block = protocol_item.private_block(SDS_GROUP, SDS_CREATOR, create=True)
    protocol_block.add_new(XPROTOCOL_OFFSET, "OB", read_xprotocol(source, source_name))

    shared_group = Dataset()
    shared_block = shared_group.private_block(SDS_GROUP, SDS_CREATOR, create=True)
    shared_block.add_new(PROTOCOL_SEQUENCE_OFFSET, "SQ", Sequence([protocol_item]))

    trimmed = Dataset()
    for keyword in KEPT_KEYWORDS:
        setattr(trimmed, keyword, source.data_element(keyword).value)
    trimmed.SOPInstanceUID = instance_uid
    trimmed.SharedFunctionalGroupsSequence = Sequence([shared_group])

    trimmed.file_meta = FileMetaDataset()
    trimmed.file_meta.MediaStorageSOPClassUID = source.SOPClassUID
    trimmed.file_meta.MediaStorageSOPInstanceUID = instance_uid
    trimmed.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    return trimmed


def main(arguments: list[str]) -> None:
    """Trim the source DICOM named in ``arguments`` and write it to the output path."""
    if len(arguments) != EXPECTED_ARGUMENT_COUNT:
        raise SystemExit(__doc__)
    source_path, output_path = (Path(argument) for argument in arguments)
    source = pydicom.dcmread(source_path)
    trimmed = build_trimmed_dataset(source, source_path.name)
    trimmed.save_as(output_path, enforce_file_format=True)
    print(f"Wrote {output_path} ({output_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main(sys.argv[1:])
