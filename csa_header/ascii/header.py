"""
Definition of the :class:`CsaAsciiHeader`.
"""

from __future__ import annotations

import struct
from typing import TYPE_CHECKING, Any

from pydicom.sequence import Sequence
from pydicom.values import convert_SQ

from csa_header.ascii import messages
from csa_header.ascii.ascconv import parse_ascconv
from csa_header.exceptions import CsaReadError

if TYPE_CHECKING:
    import pydicom

#: What pydicom raises for bytes that are not a valid sequence: truncated items,
#: an unusable character set, or sequences nested past Python's recursion limit.
_SEQUENCE_DECODING_ERRORS = (OSError, struct.error, ValueError, RecursionError)


class CsaAsciiHeader:
    """
    Represents and handles the parsing of
    `CSA header <https://nipy.org/nibabel/dicom/siemens_csa.html>`_ values
    returned by `pydicom <https://github.com/pydicom/pydicom>`_ as bytes.
    """

    __slots__ = ("_header", "_parsed")

    #: The header's ASCII-based character encoding.
    ENCODING = "ISO-8859-1"

    #: Private DICOM group of the Siemens XA "SDS" elements.
    XA_PRIVATE_GROUP: int = 0x0021

    #: Private creator that reserves the SDS block within :attr:`XA_PRIVATE_GROUP`.
    XA_PRIVATE_CREATOR: str = "SIEMENS MR SDS 01"

    #: Element offset of the MR protocol sequence within the SDS block of the
    #: shared functional group, usually (0021,10FE).
    XA_PROTOCOL_SEQUENCE_OFFSET: int = 0xFE

    #: Element offset of the XProtocol text within the SDS block of the MR
    #: protocol sequence's item, usually (0021,1019).
    XA_PROTOCOL_OFFSET: int = 0x19

    def __init__(self, header: str | bytes):
        """
        Decodes the header and sets empty property caches to be overriden on
        request.

        Parameters
        ----------
        header : Union[str, bytes]
            String or bytes containing ASCCONV header information.
        """
        if isinstance(header, bytes):
            header = header.decode(self.ENCODING)
        self._header = header

        # Property cache
        self._parsed: dict[str, Any] = {}

    @classmethod
    def from_dicom(cls, dcm_data: pydicom.Dataset) -> CsaAsciiHeader | None:
        """
        Read the MR protocol of a Siemens XA Enhanced DICOM dataset.

        XA Enhanced DICOMs (syngo MR XA30, XA60 and later) have no binary CSA
        headers. They store the MR protocol as XProtocol text in a private
        element of the shared functional groups:
        ``SharedFunctionalGroupsSequence[0] → (0021,10FE)[0] → (0021,1019)``.
        Both private elements are found through their private creator,
        ``SIEMENS MR SDS 01``.

        For Siemens DICOMs with binary CSA headers (the V-series), the same
        protocol, already parsed, is the value of the series header's
        ``MrPhoenixProtocol`` tag:
        ``CsaHeader.from_dicom(dcm, 'series').read()['MrPhoenixProtocol']['value']``.
        :func:`csa_header.read_protocol` reads the protocol of both formats, and
        of classic XA DICOMs, for which this method returns None.

        Parameters
        ----------
        dcm_data : pydicom.Dataset
            DICOM dataset from a Siemens XA scanner, exported as Enhanced DICOM

        Returns
        -------
        CsaAsciiHeader or None
            A header for the protocol, or None if the dataset holds no XA
            Enhanced protocol. Use :attr:`parsed` to get the parsed dictionary.

        Raises
        ------
        CsaReadError
            The private elements that should hold the protocol are corrupted:
            their sequence cannot be decoded, or the protocol is not text

        Examples
        --------
        >>> import pydicom
        >>> from csa_header import CsaAsciiHeader
        >>>
        >>> dcm = pydicom.dcmread('xa_enhanced.dcm')
        >>> protocol_header = CsaAsciiHeader.from_dicom(dcm)
        >>> if protocol_header:
        ...     n_slices = protocol_header.parsed['sSliceArray']['lSize']
        """
        protocol = cls._find_xa_enhanced_protocol(dcm_data)
        return None if protocol is None else cls(protocol)

    @classmethod
    def _find_xa_enhanced_protocol(cls, dcm_data: pydicom.Dataset) -> str | bytes | None:
        """
        Return the protocol text of a Siemens XA Enhanced DICOM dataset.

        Parameters
        ----------
        dcm_data : pydicom.Dataset
            DICOM dataset that may hold an XA Enhanced protocol

        Returns
        -------
        str, bytes or None
            The text, which may be empty, or None if the dataset holds no XA
            Enhanced protocol

        Raises
        ------
        CsaReadError
            The protocol's sequence cannot be decoded, or the protocol is not text
        """
        shared_groups = dcm_data.get("SharedFunctionalGroupsSequence")
        if not shared_groups:
            return None

        protocol_sequence = cls._get_xa_private_value(shared_groups[0], cls.XA_PROTOCOL_SEQUENCE_OFFSET)
        if isinstance(protocol_sequence, bytes):
            # pydicom has no dictionary entry for this private sequence, so it
            # keeps it as UN bytes when the file is implicit VR or the sequence
            # was stored as UN. Both are encoded as implicit VR little endian.
            try:
                protocol_sequence = convert_SQ(protocol_sequence, True, True)
            except _SEQUENCE_DECODING_ERRORS as error:
                message = messages.UNDECODABLE_PROTOCOL_SEQUENCE.format(error=error)
                raise CsaReadError(message) from error
        if not isinstance(protocol_sequence, Sequence) or not protocol_sequence:
            return None

        return cls._find_xa_protocol_text(protocol_sequence[0])

    @classmethod
    def _find_xa_protocol_text(cls, dataset: pydicom.Dataset) -> str | bytes | None:
        """
        Return the protocol text in a dataset's own Siemens XA SDS block.

        Parameters
        ----------
        dataset : pydicom.Dataset
            A classic XA dataset, or the item of an XA Enhanced dataset's MR
            protocol sequence

        Returns
        -------
        str, bytes or None
            The text, which may be empty, or None if the dataset has no SDS
            block or the block has no protocol

        Raises
        ------
        CsaReadError
            The protocol is not text
        """
        protocol = cls._get_xa_private_value(dataset, cls.XA_PROTOCOL_OFFSET)
        if protocol is None or isinstance(protocol, (str, bytes)):
            return protocol

        message = messages.NON_TEXT_PROTOCOL.format(type_name=type(protocol).__name__)
        raise CsaReadError(message)

    @classmethod
    def _get_xa_private_value(cls, dataset: pydicom.Dataset, element_offset: int) -> Any:
        """
        Return the value of an element in a dataset's Siemens XA SDS block.

        Parameters
        ----------
        dataset : pydicom.Dataset
            Dataset or sequence item that may hold an SDS block
        element_offset : int
            Element offset within the block, e.g. 0x19 for (0021,1019)

        Returns
        -------
        Any
            The element's value, or None if the dataset has no SDS block or
            the block has no such element
        """
        try:
            sds_block = dataset.private_block(cls.XA_PRIVATE_GROUP, cls.XA_PRIVATE_CREATOR)
        except KeyError:
            # No element reserves an SDS block in this dataset.
            return None

        if element_offset not in sds_block:
            return None

        return sds_block[element_offset].value

    def parse(self) -> dict[str, Any]:
        """
        Parses the ``ASCCONV`` protocol into nested dicts, lists and scalars.

        Returns
        -------
        dict
            Header information as a dictionary
        """
        return parse_ascconv(self._header, '""')[0]

    @property
    def parsed(self) -> dict[str, Any]:
        """
        Caches the parsed dictionary as a private attribute.

        Returns
        -------
        dict
            Header information as dictionary
        """
        if not self._parsed:
            self._parsed = self.parse()
        return self._parsed

    @property
    def n_slices(self) -> int:
        """
        Returns the number of slices (tiles) in a mosaic.

        Returns
        -------
        int
            Number of slices encoded as a 2D mosaic
        """
        return self.parsed["sSliceArray"]["lSize"]  # type: ignore[no-any-return]
