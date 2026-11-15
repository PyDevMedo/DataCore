@echo off
title استعادة إعدادات الويندوز الافتراضية
cd /d "%~dp0"
"%~dp0dist\DataCore.exe" --restore-system
pause
