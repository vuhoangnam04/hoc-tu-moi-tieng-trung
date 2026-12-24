@echo off
chcp 65001 >nul
title Dong goi file Windows .exe
cd /d "%~dp0"
echo [1/2] Kiem tra & cai dat PyInstaller...
py -m pip install pyinstaller
echo [2/2] Dang tao file dist\HocTuMoiTiengTrung.exe ...
py -m PyInstaller --noconfirm --onefile --name HocTuMoiTiengTrung ^
  --icon "static\icons\app.ico" ^
  --add-data "static;static" ^
  --add-data "data\seed_hsk1.json;data" ^
  app.py
echo.
echo [XONG] File EXE nam tai: dist\HocTuMoiTiengTrung.exe
pause
