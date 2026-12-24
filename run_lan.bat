@echo off
chcp 65001 >nul
title Chinese Vocab Studio - Che do chia se Wi-Fi (LAN)
cd /d "%~dp0"
set LAN_MODE=1
echo Dang khoi dong app cho ca may tinh & dien thoai cung Wi-Fi...
py app.py
pause
