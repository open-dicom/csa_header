"""
CSA headers are Siemens-specific private data elements that are embedded
in some DICOM headers, specifically as the (0029, 1010)/`"CSA Image Header
Info"` and (0029, 1020)/`"CSA Series Header Info"` tags. For more information
see `this
<https://nipy.org/nibabel/dicom/siemens_csa.html#siemens-format-dicom-with-csa-header>`_
`NiBabel <https://nipy.org/nibabel/index.html>`_ article.
"""

from csa_header.ascii import CsaAsciiHeader
from csa_header.exceptions import CsaError, CsaReadError
from csa_header.header import CsaHeader
from csa_header.tags import CsaTag, CsaValue

__all__ = ["CsaAsciiHeader", "CsaError", "CsaHeader", "CsaReadError", "CsaTag", "CsaValue"]
