@echo off
rem For developers: creates .venv and downloads ExifTool, FFmpeg, place names and the face model.
rem Needs Python 3.12. People who only want to use ShotTag should download the installer instead.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv || exit /b 1
.venv\Scripts\python.exe -m pip install --quiet --upgrade pip || exit /b 1
.venv\Scripts\python.exe -m pip install --quiet -r requirements.txt || exit /b 1
.venv\Scripts\python.exe tools\fetch_vendor.py || exit /b 1
echo Ready. Copy a few of your own photos or videos into tests\real_samples\, then run check.bat
