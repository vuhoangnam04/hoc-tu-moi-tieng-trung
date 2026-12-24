@echo off
chcp 65001 >nul
title Phat hanh ban cap nhat moi - Chinese Vocab Studio
cd /d "%~dp0"
echo ================================================================
echo   PHAT HANH BAN CAP NHAT MOI CHO APP HOC TIENG TRUNG
echo ================================================================
echo.
set /p BUMP="Loai cap nhat (patch = sua nho/them tu, minor = them tinh nang) [patch]: "
if "%BUMP%"=="" set BUMP=patch
set /p NOTE="Noi dung cap nhat (ngan cach bang dau ; neu nhieu y): "
if "%NOTE%"=="" set NOTE=Cap nhat tinh nang va tu vung moi
echo.
py build_standalone.py --bump %BUMP% --note "%NOTE%"
echo.
echo [BUOC TIEP THEO]
echo  Keo tha toan bo thu muc  dist\web_pwa\  len Netlify Drop / GitHub Pages
echo  (cung mot duong link cu) -> Tat ca ban be se tu nhan thong bao
echo  "Da co phien ban moi!" va chi can bam "Cap nhat ngay"!
echo.
pause
