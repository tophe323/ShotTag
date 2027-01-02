# Third-party software and data

ShotTag is released under the GNU GPL version 3 (see `LICENSE`). The installer bundles the
software and data below. `tools/vendor.lock.json` records the exact files and their checksums.

| Component | Used for | Licence | Source |
|---|---|---|---|
| [ExifTool](https://exiftool.org) 13.65 by Phil Harvey | Reading and writing metadata | Perl Artistic License or GPL | [exiftool.org](https://exiftool.org), [SourceForge](https://sourceforge.net/projects/exiftool/files/) |
| [InsightFace](https://github.com/deepinsight/insightface) buffalo_l models (`det_10g.onnx`, `w600k_r50.onnx`) | Finding and recognising faces | **Non-commercial research use only** | [insightface releases v0.7](https://github.com/deepinsight/insightface/releases/tag/v0.7) |
| [ONNX Runtime](https://onnxruntime.ai) GPU 1.32 | Running the face models on the graphics card | MIT | [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime) |
| NVIDIA CUDA runtime and cuDNN libraries (from their PyPI packages) | GPU computing | NVIDIA's licence for redistributable libraries | [pypi.org/project/nvidia-cudnn-cu13](https://pypi.org/project/nvidia-cudnn-cu13/) |
| [GeoNames](https://www.geonames.org) cities1000, countryInfo, admin1 codes (2026-12-06); town names by language derived from alternateNamesV2 (2026-12-21) into `shottag/data/place_names.tsv` | Place names to positions, offline | CC BY 4.0 | [download.geonames.org](https://download.geonames.org/export/dump/) |
| [Natural Earth](https://www.naturalearthdata.com) 1:10m admin 0 countries (5.1.2) | Which country a position is in, offline | Public domain | [natural-earth-vector](https://github.com/nvkelso/natural-earth-vector) |
| [Babel](https://babel.pocoo.org) with Unicode CLDR data | Country names in each language, to read folder names | BSD-3-Clause; CLDR: Unicode License | [python-babel/babel](https://github.com/python-babel/babel) |
| [Qt 6 / PySide6](https://www.qt.io/qt-for-python) | The window and buttons | LGPL 3 | [PySide source](https://code.qt.io/cgit/pyside/pyside-setup.git/) |
| [FFmpeg](https://ffmpeg.org) libraries, as built and shipped by Qt Multimedia | Showing and playing videos | LGPL 2.1 or later | [Qt Multimedia](https://doc.qt.io/qt-6/qtmultimedia-index.html), [FFmpeg source](https://ffmpeg.org/download.html) |
| [pillow-heif](https://github.com/bigcat88/pillow_heif) 1.9.0, with [libheif](https://github.com/strukturag/libheif/tree/v1.23.7) 1.23.7, [libde265](https://github.com/strukturag/libde265/tree/v1.1.3) 1.1.3, [x265](https://github.com/Multicorewareinc/x265/tree/4.3) 4.3 and the MinGW-w64 runtime | Reading HEIC photos | BSD-3-Clause; its Windows package as a whole GPL 2, for x265; libheif and libde265 LGPL 3; MinGW-w64 GPL 3 with GCC exception, MIT and BSD | the links in the first column |
| [Pillow](https://python-pillow.org), [NumPy](https://numpy.org) | Images and numbers | MIT-CMU, BSD-3-Clause | [Pillow](https://github.com/python-pillow/Pillow), [NumPy](https://github.com/numpy/numpy) |
| [keyring](https://github.com/jaraco/keyring) | Keys in Windows Credential Manager | MIT | [jaraco/keyring](https://github.com/jaraco/keyring) |
| [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) | Asking Claude about your photos, when you choose Claude | MIT | [anthropic-sdk-python](https://github.com/anthropics/anthropic-sdk-python) |
| [Python](https://www.python.org) | Runs the app | PSF | [Python source](https://www.python.org/downloads/source/) |
| [PyInstaller](https://pyinstaller.org) | Packages the app | GPL 2 with bootloader exception | [PyInstaller source](https://github.com/pyinstaller/pyinstaller) |

Used only by the check, not installed: another build of [FFmpeg](https://ffmpeg.org) (GPL) to make test videos,
[Exiv2](https://exiv2.org) through [pyexiv2](https://github.com/LeoHsiao1/pyexiv2) (GPL) as the second
reader, and [Labeled Faces in the Wild](https://vis-www.cs.umass.edu/lfw/) for the face accuracy test.

The face models' licence does not allow commercial use. ShotTag is a free personal tool; if you
want to use it commercially, replace the models.

Google, Google Photos, Gemini, GoPro, DJI, NVIDIA and Anthropic are trademarks of their owners.
ShotTag is an independent project, not affiliated with or endorsed by any of them.
