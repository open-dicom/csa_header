"""Read the MR protocol of a Siemens DICOM, wherever the file keeps it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from csa_header.ascii import CsaAsciiHeader
from csa_header.exceptions import CsaReadError
from csa_header.header import CsaHeader
from csa_header.messages import NON_TEXT_PROTOCOL_VALUE

if TYPE_CHECKING:
    import pydicom

#: Series header tags that hold the protocol, in the order they are tried. Files
#: from syngo MR VA and early VB versions only have the second.
SERIES_HEADER_PROTOCOL_TAGS: tuple[str, ...] = ("MrPhoenixProtocol", "MrProtocol")


def read_protocol(dcm_data: pydicom.Dataset) -> dict[str, Any] | None:
    """
    Read the MR protocol of a Siemens DICOM dataset.

    Siemens scanners keep the protocol in one of several places, depending on
    their software version and on how the file was exported. These are tried in
    order, and the first one that holds a protocol is used:

    1. The CSA series header (syngo MR V-series): its ``MrPhoenixProtocol`` tag,
       or the older ``MrProtocol`` tag.
    2. The shared functional groups of an XA Enhanced DICOM, as in
       :meth:`CsaAsciiHeader.from_dicom`.
    3. The top level of a classic XA DICOM, i.e. one that was not exported as
       Enhanced, usually (0021,1019).

    Parameters
    ----------
    dcm_data : pydicom.Dataset
        DICOM dataset from a Siemens MRI scanner

    Returns
    -------
    dict or None
        The protocol as nested dicts, lists and scalars, or None if the dataset
        holds no protocol in any of these places

    Raises
    ------
    CsaReadError
        The series header, or an element that should hold the protocol, is
        corrupted. A protocol that is not valid ASCCONV raises
        :class:`~csa_header.ascii.ascconv.AscconvParseError`, a subclass.
        The places after the corrupted one are not tried

    Examples
    --------
    >>> import pydicom
    >>> from csa_header import read_protocol
    >>>
    >>> protocol = read_protocol(pydicom.dcmread('siemens_scan.dcm'))
    >>> if protocol is not None:
    ...     n_slices = protocol['sSliceArray']['lSize']
    """
    protocol_text = (
        _find_series_header_protocol(dcm_data)
        or CsaAsciiHeader._find_xa_enhanced_protocol(dcm_data)
        or CsaAsciiHeader._find_xa_protocol_text(dcm_data)
    )
    return CsaAsciiHeader(protocol_text).parse() if protocol_text else None


def _find_series_header_protocol(dcm_data: pydicom.Dataset) -> str | None:
    """
    Return the protocol text of a dataset's CSA series header.

    Parameters
    ----------
    dcm_data : pydicom.Dataset
        DICOM dataset that may hold a series header

    Returns
    -------
    str or None
        The text of the first tag in :data:`SERIES_HEADER_PROTOCOL_TAGS` that
        is not empty, or None if there is no such tag or no series header

    Raises
    ------
    CsaReadError
        The series header is corrupted, or a protocol tag does not hold text
    """
    series_header = CsaHeader.from_dicom(dcm_data, "series")
    if series_header is None:
        return None

    tags = series_header.read(parse_protocol=False)
    for tag_name in SERIES_HEADER_PROTOCOL_TAGS:
        value = tags[tag_name]["value"] if tag_name in tags else None
        # An empty tag has no items, or one empty item.
        if value is None or value == "":
            continue
        if not isinstance(value, str):
            message = NON_TEXT_PROTOCOL_VALUE.format(name=tag_name, type_name=type(value).__name__)
            raise CsaReadError(message)
        return value
    return None
