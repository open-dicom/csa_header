"""Definition of the :class:`CsaHeader` class."""

from __future__ import annotations

import struct
from typing import TYPE_CHECKING, Any, ClassVar, Literal

from csa_header.ascii import CsaAsciiHeader
from csa_header.exceptions import CsaReadError
from csa_header.messages import (
    INVALID_CHECK_BIT,
    INVALID_ITEM_VALUE,
    NEGATIVE_ITEM_LENGTH,
    NON_BYTES_HEADER,
    NON_TEXT_PROTOCOL,
    NUMERIC_PROTOCOL,
    READ_OVERREACH,
    TAG_READ_ERROR,
    TOO_MANY_ITEMS,
    TRUNCATED_HEADER,
    TYPE_1_NOT_SUPPORTED,
)
from csa_header.tags import CsaTag
from csa_header.unpacker import Unpacker
from csa_header.utils import VR_TO_TYPE, decode_latin1, strip_to_null

if TYPE_CHECKING:
    import pydicom  # Only imported for type hints


class CsaHeader:
    """
    Represents a full CSA header data element, i.e. either
    (0029, 1010)/`"CSA Image Header Info"` or (0029, 1020)/`"CSA Series Header
    Info"`, and provides access to the header as a parsed dictionary.
    This implementation is heavily based on `dicom2nifti`_'s code
    (particularly `this module`_).

    .. _dicom2nifti:
       https://github.com/icometrix/dicom2nifti
    .. _this module:
       https://github.com/icometrix/dicom2nifti/blob/6722420a7673d36437e4358ce3cb2a7c77c91820/dicom2nifti/convert_siemens.py#L342
    """

    __slots__ = ("_csa_type", "_first_tag_n_items", "header_size", "raw")

    CSA_TYPE_1: int = 1
    CSA_TYPE_2: int = 2

    #: Byte alignment boundary for CSA item values.
    BYTE_ALIGNMENT: int = 4

    #: Used to determine whether the CSA header is of type 1 or 2.
    TYPE_2_IDENTIFIER: bytes = b"SV10"

    #: Endian format used to parse the CSA header information (little-endian).
    ENDIAN: str = "<"

    #: Format string used to unpack a single tag.
    TAG_FORMAT_STRING: str = "64si4s3i"

    #: Number of tags unpacking format characters (2 unsigned integers).
    PREFIX_FORMAT: str = "2I"

    #: Item value unpacking format characters (4 integers).
    ITEM_FORMAT: str = "4i"

    #: Valid values for the CSA element's check bit.
    VALID_CHECK_BIT_VALUES: frozenset[int] = frozenset({77, 205})

    #: ASCII header tag names.
    ASCII_HEADER_TAGS: frozenset[str] = frozenset({"MrPhoenixProtocol"})

    #: Private DICOM group that holds Siemens' CSA headers.
    CSA_PRIVATE_GROUP: int = 0x0029

    #: Private creator that reserves the CSA block within :attr:`CSA_PRIVATE_GROUP`.
    CSA_PRIVATE_CREATOR: str = "SIEMENS CSA HEADER"

    #: Private block that usually holds the CSA headers, reserved by (0029,0010).
    CSA_USUAL_BLOCK: int = 0x10

    #: Element offset of each CSA header type within its private block. In the
    #: usual block (0x10) these are (0029,1010) and (0029,1020).
    CSA_ELEMENT_OFFSETS: ClassVar[dict[str, int]] = {
        "image": 0x10,  # CSA Image Header Info
        "series": 0x20,  # CSA Series Header Info
    }

    def __init__(self, raw: bytes):
        """
        Initialize a new `CsaHeader` instance.

        Parameters
        ----------
        raw : bytes
            Raw CSA header as read by *pydicom*
        """
        self.raw = raw
        self.header_size = len(self.raw)
        # Initialize CSA type 1 length fix
        self._first_tag_n_items: int | None = None
        # Cache CSA type at initialization - it never changes for an instance
        self._csa_type = self.check_csa_type()

    def skip_prefix(self, unpacker: Unpacker) -> None:
        """
        Skip the CSA type 2 header prefix.

        See Also
        --------
        * :attr:`TYPE_2_IDENTIFIER`

        Parameters
        ----------
        unpacker : Unpacker
            Stream-like header reader
        """
        if self.is_type_2:
            prefix_length = len(self.TYPE_2_IDENTIFIER)
            unpacker.pointer = prefix_length
            unpacker.read(prefix_length)

    def validate_check_bit(self, i_tag: int, value: int) -> None:
        """
        Validates a single CSA header tag's check-bit.

        See Also
        --------
        * :attr:`VALID_CHECK_BIT_VALUES`

        Parameters
        ----------
        i_tag : int
            Index of the parsed tag
        value : int
            Check-bit value

        Raises
        ------
        CsaReadError
            Invalid check-bit value
        """
        if value not in self.VALID_CHECK_BIT_VALUES:
            message = INVALID_CHECK_BIT.format(
                i_tag=i_tag,
                check_bit=value,
                valid_values=self.VALID_CHECK_BIT_VALUES,
            )
            raise CsaReadError(message)

    def _parse_csa1_item_length(self, unpacker: Unpacker, x0: int) -> tuple[int, bool]:
        """
        Calculate item length for CSA Type 1 headers.

        Parameters
        ----------
        unpacker : Unpacker
            Stream-like header reader
        x0 : int
            First value from ITEM_FORMAT unpacking

        Returns
        -------
        tuple[int, bool]
            Item length and whether to break parsing (invalid length)
        """
        # For CSA Type 1, _first_tag_n_items is the item count of tag 1, the second
        # tag, as in nibabel. It is still None while tag 0 is parsed, so tag 0's
        # items are not read.
        if self._first_tag_n_items is None:
            return 0, True  # Invalid state, break parsing

        item_len = x0 - self._first_tag_n_items
        destination = unpacker.pointer + item_len
        negative_length = item_len < 0
        overreach = destination > self.header_size
        should_break = negative_length or overreach
        return item_len, should_break

    def _parse_csa2_item_length(self, unpacker: Unpacker, x1: int) -> int:
        """
        Calculate item length for CSA Type 2 headers.

        Parameters
        ----------
        unpacker : Unpacker
            Stream-like header reader
        x1 : int
            Second value from ITEM_FORMAT unpacking

        Returns
        -------
        int
            Item length

        Raises
        ------
        CsaReadError
            If the item length is negative, or reading would exceed header size
        """
        item_len = x1
        # A negative length would move the reader backwards, so a crafted
        # header could make it re-read the same item up to 2**31 times.
        if item_len < 0:
            message = NEGATIVE_ITEM_LENGTH.format(item_len=item_len, pointer=unpacker.pointer)
            raise CsaReadError(message)
        destination = unpacker.pointer + item_len
        if destination > self.header_size:
            message = READ_OVERREACH.format(
                destination=destination, max_length=self.header_size, pointer=unpacker.pointer
            )
            raise CsaReadError(message)
        return item_len

    def parse_items(self, unpacker: Unpacker, n_items: int, vr: str, vm: int) -> Any:
        """
        Parses a single header element's value.

        Parameters
        ----------
        unpacker : Unpacker
            Stream-like header reader
        n_items : int
            Number of items in this element's value as described in the header
            information
        vr : str
            Value representation
        vm : int
            Value multiplicity

        Returns
        -------
        Any
            CSA header element value

        Raises
        ------
        CsaReadError
            Invalid element value
        """
        n_values = vm or n_items
        converter = VR_TO_TYPE.get(vr)
        items: list[Any] = []
        # Cache frequently accessed attributes to avoid repeated lookups in loop
        csa_type = self.csa_type
        byte_alignment = self.BYTE_ALIGNMENT

        for i_item in range(n_items):
            x0, x1, _, _ = unpacker.unpack(self.ITEM_FORMAT)

            # Calculate item length based on CSA type
            if csa_type == 1:
                item_len, should_break = self._parse_csa1_item_length(unpacker, x0)
                if should_break:
                    if i_item < vm:
                        items.append("")
                    break
            else:  # CSA Type 2
                item_len = self._parse_csa2_item_length(unpacker, x1)

            if i_item >= n_values:
                if item_len != 0:
                    message = TOO_MANY_ITEMS.format(expected=n_values, vm=vm, i_item=i_item)
                    raise CsaReadError(message)
                continue

            item_raw = strip_to_null(unpacker.read(item_len))
            item_str = decode_latin1(item_raw)
            item: float | int | str

            if converter:
                # We may have fewer real items than are given in
                # n_items, but we don't know how many - assume that
                # we've reached the end when we hit an empty item
                if item_len == 0:
                    n_values = i_item
                    continue
                try:
                    item = converter(item_str)
                except ValueError as error:
                    message = INVALID_ITEM_VALUE.format(value=item_str, vr=vr)
                    raise CsaReadError(message) from error
            else:
                item = item_str
            items.append(item)

            # Align to byte boundary
            remainder = item_len % byte_alignment
            if remainder != 0:
                unpacker.pointer += byte_alignment - remainder

        if items:
            return items if len(items) > 1 else items.pop()

    def parse_tag(self, unpacker: Unpacker, i_tag: int, *, parse_protocol: bool = True) -> dict[str, Any]:
        """
        Parse the tag at the reader's position.

        Parameters
        ----------
        unpacker : Unpacker
            Stream-like header reader, positioned at the start of the tag
        i_tag : int
            Index of the tag
        parse_protocol : bool, default=True
            Whether to parse the value of an ASCII header tag, as in
            :meth:`read`

        Returns
        -------
        dict[str, Any]
            The tag's name, VR, VM and value

        Raises
        ------
        CsaReadError
            The tag's check bit or value is invalid, or its protocol is
        """
        # 4th element (SyngoDT) seems to be a numeric representation of the
        # datatype, which is already provided as the VR.
        name_raw, vm, vr_raw, _, n_items, check_bit = unpacker.unpack(self.TAG_FORMAT_STRING)
        self.validate_check_bit(i_tag, check_bit)
        name_result = strip_to_null(name_raw)
        vr_result = strip_to_null(vr_raw)
        # strip_to_null returns str when null found, bytes otherwise - ensure we have str
        name = decode_latin1(name_result)
        vr = decode_latin1(vr_result)
        tag: dict[str, Any] = {
            "name": name,
            "VR": vr,
            "VM": vm,
        }
        # CSA1-specific length modifier
        if i_tag == 1:
            self._first_tag_n_items = n_items
        try:
            tag["value"] = self.parse_items(unpacker, n_items, vr, vm)
        except CsaReadError as error:
            message = TAG_READ_ERROR.format(name=name, i_tag=i_tag, error=error)
            raise CsaReadError(message) from error
        if parse_protocol and name in self.ASCII_HEADER_TAGS:
            tag["value"] = self._parse_ascii_value(tag["value"], name, i_tag)
        return tag

    @staticmethod
    def _parse_ascii_value(value: Any, name: str, i_tag: int) -> Any:
        """
        Parse the ASCCONV protocol held by an ASCII header tag.

        Parameters
        ----------
        value : Any
            The tag's value, as returned by :meth:`parse_items`
        name : str
            The tag's name
        i_tag : int
            Index of the tag

        Returns
        -------
        dict or None
            The parsed protocol, or None if the tag has no value

        Raises
        ------
        CsaReadError
            The tag holds more than one value, or a number
        AscconvParseError
            The protocol text is not valid ASCCONV
        """
        if value is None:
            return None
        if isinstance(value, list):
            message = NON_TEXT_PROTOCOL.format(name=name, i_tag=i_tag, n_values=len(value))
            raise CsaReadError(message)
        if not isinstance(value, str):
            message = NUMERIC_PROTOCOL.format(name=name, i_tag=i_tag, value=value)
            raise CsaReadError(message)
        return CsaAsciiHeader(value).parse()

    def read(self, *, parse_protocol: bool = True) -> dict[str, CsaTag]:
        """
        Parse the CSA header and return tag information as a dictionary.

        Parameters
        ----------
        parse_protocol : bool, default=True
            Whether to parse the ASCCONV protocol that a series header holds
            in its ``MrPhoenixProtocol`` tag. If False, the tag's value is the
            protocol's text, so a protocol that cannot be parsed does not
            keep the other tags from being read. Pass the text to
            :class:`~csa_header.ascii.CsaAsciiHeader` to parse it.

        Returns
        -------
        dict[str, CsaTag]
            Dictionary mapping tag names to tag information. Keys are ordered
            by tag appearance in the CSA header (Python 3.7+ dict ordering
            guarantee). Each tag dictionary contains:

            - 'VR' : str
                Value Representation (DICOM standard)
            - 'VM' : int
                Value Multiplicity (DICOM standard)
            - 'value' : :data:`~csa_header.tags.CsaValue`
                Parsed tag value (type depends on VR)

            Each tag is a plain dict; :class:`~csa_header.tags.CsaTag`
            describes it to type checkers.

        Notes
        -----
        Tag ordering is preserved via Python's dict insertion order guarantee
        (Python 3.7+). To enumerate tags with explicit indices:

            >>> for idx, (name, tag) in enumerate(parsed.items(), 1):
            ...     print(f"Tag {idx}: {name}")

        Raises
        ------
        CsaReadError
            The header is truncated or malformed. Its ASCCONV protocol raises
            :class:`~csa_header.ascii.ascconv.AscconvParseError`, a subclass.
            If the header does not start with ``SV10``, the message adds that
            CSA type 1 headers are not supported.
        """
        unpacker = Unpacker(self.raw, endian=self.ENDIAN)
        self.skip_prefix(unpacker)
        try:
            return self._read_tags(unpacker, parse_protocol=parse_protocol)
        except CsaReadError as error:
            if self.is_type_2:
                raise
            # A header without "SV10" is read as type 1, which is not supported.
            # Only a failed read says so: a type 1 header that parses is still read.
            message = TYPE_1_NOT_SUPPORTED.format(error=error)
            # Keep the subclass, such as AscconvParseError, so code that catches it still does
            raise type(error)(message) from error

    def _read_tags(self, unpacker: Unpacker, *, parse_protocol: bool) -> dict[str, CsaTag]:
        """
        Read the number of tags, then each tag, from just after the prefix.

        Parameters
        ----------
        unpacker : Unpacker
            Stream-like header reader, positioned after the type 2 prefix
        parse_protocol : bool
            Whether to parse the ASCCONV protocol, as in :meth:`read`

        Returns
        -------
        dict[str, CsaTag]
            Dictionary mapping tag names to tag information, as :meth:`read`
            returns it

        Raises
        ------
        CsaReadError
            The header is truncated or malformed
        """
        try:
            n_tags, _ = unpacker.unpack(self.PREFIX_FORMAT)
        except struct.error as error:
            message = TRUNCATED_HEADER.format(i_tag=0, header_size=self.header_size)
            raise CsaReadError(message) from error
        result: dict[str, CsaTag] = {}
        for i_tag in range(n_tags):
            try:
                tag = self.parse_tag(unpacker, i_tag, parse_protocol=parse_protocol)
            except struct.error as error:
                # The header ended in the middle of this tag's fields or items.
                message = TRUNCATED_HEADER.format(i_tag=i_tag, header_size=self.header_size)
                raise CsaReadError(message) from error
            result[tag["name"]] = CsaTag(VR=tag["VR"], VM=tag["VM"], value=tag["value"])
        return result

    def check_csa_type(self) -> int:
        """
        Checks whether the given CSA header is of type 1 or 2.

        See Also
        --------
        * :func:`csa_type`

        Returns
        -------
        int
            CSA header type (1 or 2)
        """
        is_type_2 = self.raw[:4] == self.TYPE_2_IDENTIFIER
        return self.CSA_TYPE_2 if is_type_2 else self.CSA_TYPE_1

    @property
    def csa_type(self) -> int:
        """
        Checks whether the given CSA header is of type 1 or 2.

        See Also
        --------
        * :func:`check_csa_type`

        Returns
        -------
        int
            CSA header type (1 or 2)
        """
        return self._csa_type

    @property
    def is_type_2(self) -> bool:
        """
        Returns whether this header if CSA type 2 or not (1).

        Returns
        -------
        bool
            CSA type 2 or not
        """
        return self._csa_type == self.CSA_TYPE_2

    @classmethod
    def _extract_csa_bytes(
        cls,
        dcm_data: pydicom.Dataset,
        csa_type: str,
    ) -> bytes | None:
        """
        Extract raw CSA header bytes from a DICOM dataset.

        The CSA block is found through its private creator, so the header is
        found wherever the dataset reserved that block, not only at the usual
        (0029,10xx) position. If no element reserves a CSA block, the usual
        position is tried.

        Parameters
        ----------
        dcm_data : pydicom.Dataset
            DICOM dataset containing Siemens CSA header information
        csa_type : str
            Type of CSA header to extract ('image' or 'series'), lowercase

        Returns
        -------
        bytes or None
            Raw CSA header bytes, or None if the dataset has no CSA block or
            the block has no header of the requested type

        Raises
        ------
        CsaReadError
            The header's element does not hold bytes
        """
        try:
            csa_block = dcm_data.private_block(cls.CSA_PRIVATE_GROUP, cls.CSA_PRIVATE_CREATOR)
        except KeyError:
            return cls._extract_csa_bytes_without_creator(dcm_data, csa_type)

        element_offset = cls.CSA_ELEMENT_OFFSETS[csa_type]
        if element_offset not in csa_block:
            return None

        value = csa_block[element_offset].value
        if value is None:
            return None
        # Other types must not reach bytes(): it turns the integer 100 into 100 NUL
        # bytes, which read as a header without tags.
        if not isinstance(value, bytes):
            message = NON_BYTES_HEADER.format(csa_type=csa_type, type_name=type(value).__name__)
            raise CsaReadError(message)

        return value

    @classmethod
    def _extract_csa_bytes_without_creator(cls, dcm_data: pydicom.Dataset, csa_type: str) -> bytes | None:
        """
        Extract raw CSA header bytes from a dataset without a CSA private creator.

        Some files hold the headers without their private creator element. With
        no creator to say whose the element at the usual position is, its value
        is taken for a CSA header only if it starts as a type 2 header does.

        Parameters
        ----------
        dcm_data : pydicom.Dataset
            DICOM dataset in which no element reserves a CSA block
        csa_type : str
            Type of CSA header to extract ('image' or 'series'), lowercase

        Returns
        -------
        bytes or None
            Raw CSA header bytes, or None if another creator reserves the usual
            block, or the usual position holds no type 2 header
        """
        if (cls.CSA_PRIVATE_GROUP, cls.CSA_USUAL_BLOCK) in dcm_data:
            return None

        usual_element_number = (cls.CSA_USUAL_BLOCK << 8) + cls.CSA_ELEMENT_OFFSETS[csa_type]
        element = dcm_data.get((cls.CSA_PRIVATE_GROUP, usual_element_number))
        if element is None or not isinstance(element.value, bytes):
            return None

        return element.value if element.value.startswith(cls.TYPE_2_IDENTIFIER) else None

    @classmethod
    def from_dicom(
        cls,
        dcm_data: pydicom.Dataset,
        csa_type: Literal["image", "series"] = "image",
    ) -> CsaHeader | None:
        """
        Extract and parse CSA header directly from a DICOM dataset.

        The CSA block is located through its private creator
        (``SIEMENS CSA HEADER``), as DICOM's private tag rules intend, so the
        header is found even when the block is not at the usual (0029,10xx)
        position. If the dataset has lost its private creator element, a header
        at the usual position is still found, provided it starts with ``SV10``.
        The implementation is inspired by nibabel's
        ``get_csa_header()`` function, adapted to csa_header's API design.

        For more information on nibabel's CSA header support, see:
        https://github.com/nipy/nibabel

        Parameters
        ----------
        dcm_data : pydicom.Dataset
            DICOM dataset from a Siemens MRI scanner
        csa_type : {'image', 'series'}, default='image'
            Type of CSA header to extract:

            - ``'image'`` : CSA Image Header Info, usually (0029,1010)
            - ``'series'`` : CSA Series Header Info, usually (0029,1020)

            The value is case-insensitive.

        Returns
        -------
        CsaHeader or None
            CsaHeader instance containing the raw CSA data, or None if the
            specified CSA header is not present in the dataset. Call ``.read()``
            on the returned instance to get the parsed dictionary.

        Raises
        ------
        ValueError
            If ``csa_type`` is not 'image' or 'series'
        CsaReadError
            If the header's element does not hold bytes, as in a corrupted file

        Examples
        --------
        >>> import pydicom
        >>> from csa_header import CsaHeader
        >>>
        >>> # Load DICOM file
        >>> dcm = pydicom.dcmread('siemens_scan.dcm')
        >>>
        >>> # Extract image CSA header
        >>> csa_header = CsaHeader.from_dicom(dcm, 'image')
        >>> if csa_header:
        ...     csa_dict = csa_header.read()
        ...     print(f"Found {len(csa_dict)} CSA tags")
        >>>
        >>> # Extract series CSA header
        >>> csa_header = CsaHeader.from_dicom(dcm, 'series')
        >>> if csa_header:
        ...     csa_dict = csa_header.read()
        ...     protocol = csa_dict.get('MrPhoenixProtocol')

        Notes
        -----
        For a dataset whose CSA block is in the usual position, this is
        equivalent to:

        >>> raw_bytes = dcm[(0x0029, 0x1010)].value  # for 'image'
        >>> csa_header = CsaHeader(raw_bytes)
        >>> csa_dict = csa_header.read()

        See Also
        --------
        CsaHeader.read : Parse CSA header from raw bytes
        """
        # Validate csa_type parameter
        csa_type_lower = csa_type.lower()
        if csa_type_lower not in cls.CSA_ELEMENT_OFFSETS:
            valid_types = ", ".join(repr(t) for t in cls.CSA_ELEMENT_OFFSETS)
            msg = f"Invalid csa_type: {csa_type!r}. Must be one of: {valid_types}"
            raise ValueError(msg)

        # Extract raw CSA bytes
        raw_bytes = cls._extract_csa_bytes(dcm_data, csa_type_lower)
        if raw_bytes is None:
            return None

        # Create and return CsaHeader instance
        return cls(raw_bytes)
