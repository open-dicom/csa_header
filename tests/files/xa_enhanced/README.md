# XA Enhanced test fixtures

These two files test reading the Siemens XProtocol from XA Enhanced DICOMs (issue
[#31](https://github.com/open-dicom/csa_header/issues/31)). Both are trimmed copies of files from Chris Rorden's
DICOM validation datasets. They are redistributed under those datasets' BSD 2-Clause licences, which are reproduced
below.

| Fixture | Scanner and software | Source file |
| --- | --- | --- |
| `xa30_sample.dcm` | MAGNETOM Prisma Fit, syngo MR XA30 | [neurolabusc/dcm_qa_xa30](https://github.com/neurolabusc/dcm_qa_xa30) at `371ab30`: `In/5_anat-T1w_acq-tfl/0001_1.3.12.2.1107.5.2.43.67093.2022071112080825794102791.dcm` |
| `xa60_sample.dcm` | MAGNETOM Terra.X, syngo MR XA60 | [neurolabusc/dcm_qa_xa60](https://github.com/neurolabusc/dcm_qa_xa60) at `5c3a8ea`: `In/XA60/DICOM/24100413/39280000/75739321` |

## How they were trimmed

`make_trimmed_fixtures.py`, in this directory, wrote each fixture from its source file. Each fixture keeps:

- the SOP class and the modality;
- the scanner's make, model and software version;
- the XProtocol element, `SharedFunctionalGroupsSequence[0] → (0021,10FE)[0] → (0021,1019)`, byte for byte, with
  the private creators that reserve it.

Everything else is dropped: the pixel data, and every patient, institution, station, date and serial attribute. Each
fixture gets a new SOP Instance UID. The XProtocol text is unchanged, so it still holds the reference-image UIDs that
the scanner wrote, as the public source files do.

To regenerate a fixture, download its source file and run:

```bash
python make_trimmed_fixtures.py SOURCE_DICOM xa30_sample.dcm
```

## Licences

### dcm_qa_xa30

```text
BSD 2-Clause License

Copyright (c) 2022, Chris Rorden
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### dcm_qa_xa60

```text
BSD 2-Clause License

Copyright (c) 2024, Chris Rorden

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
