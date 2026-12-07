"""
CSA headers are Siemens-specific private data elements that are embedded
in some DICOM headers, specifically as the (0029, 1010)/`"CSA Image Header
Info"` and (0029, 1020)/`"CSA Series Header Info"` tags. For more information
see `this
<https://nipy.org/nibabel/dicom/siemens_csa.html#siemens-format-dicom-with-csa-header>`_
`NiBabel <https://nipy.org/nibabel/index.html>`_ article.
"""

from csa_header.__about__ import __version__
from csa_header.ascii import AscconvParseError, CsaAsciiHeader
from csa_header.exceptions import CsaError, CsaReadError
from csa_header.header import CsaHeader
from csa_header.protocol import read_protocol
from csa_header.tags import CsaTag, CsaValue

# The README's "Public API" section promises these names until the next major version.
__all__ = [
    "AscconvParseError",
    "CsaAsciiHeader",
    "CsaError",
    "CsaHeader",
    "CsaReadError",
    "CsaTag",
    "CsaValue",
    "__version__",
    "read_protocol",
]
