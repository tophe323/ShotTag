@echo off
rem Builds dist\ShotTag-Setup.exe
cd /d "%~dp0"
.venv\Scripts\python.exe -m PyInstaller --noconfirm --windowed --name ShotTag ^
  --add-data "vendor\exiftool\exiftool.exe;vendor\exiftool" ^
  --add-data "vendor\exiftool\exiftool_files;vendor\exiftool\exiftool_files" ^
  --add-data "vendor\faces\det_10g.onnx;vendor\faces" ^
  --add-data "vendor\faces\w600k_r50.onnx;vendor\faces" ^
  --add-data "vendor\geonames\cities1000.txt;vendor\geonames" ^
  --add-data "vendor\geonames\countryInfo.txt;vendor\geonames" ^
  --add-data "vendor\geonames\admin1CodesASCII.txt;vendor\geonames" ^
  --add-data "vendor\borders\ne_10m_admin_0_countries.geojson;vendor\borders" ^
  --add-data "vendor\tags\vision_model_fp16.onnx;vendor\tags" --add-data "vendor\tags\text_model_fp16.onnx;vendor\tags" ^
  --add-data "vendor\tags\tokenizer.json;vendor\tags" --add-data "vendor\tags\preprocessor_config.json;vendor\tags" ^
  --collect-all tokenizers --collect-submodules winrt --add-data "shottag\data\place_names.tsv;shottag\data" --add-data "shottag\data\exiftool.config;shottag\data" ^
  --add-data "shottag\data\arrow.png;shottag\data" --add-data "shottag\data\check.png;shottag\data" ^
  --collect-all onnxruntime --collect-binaries nvidia --collect-data babel ^
  --icon "assets\shottag.ico" --add-data "assets\shottag.ico;assets" --add-data "LICENSE;." --add-data "THIRD_PARTY_NOTICES.md;." ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module pytest ^
  app.py || exit /b 1
rem PyInstaller takes Microsoft's C++ runtime from wherever this computer has one, sometimes older than what ONNX
rem Runtime was built with. Always use the one PySide6 brings: the same on every computer.
for %%f in (msvcp140.dll vcruntime140.dll vcruntime140_1.dll) do (
  copy /y ".venv\Lib\site-packages\PySide6\%%f" "dist\ShotTag\_internal\%%f" >nul || exit /b 1
)
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" /Q installer\shottag.iss || exit /b 1
echo Built dist\ShotTag-Setup.exe
