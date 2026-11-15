@echo off
title تشغيل لوحة المسؤول - DataCore Master
cd /d "%~dp0"
start "" "%~dp0dist\DataCore.exe" --master
