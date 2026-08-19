@echo off
cd /d "%~dp0\.."
title Markdown to Word - Public Service
powershell -ExecutionPolicy Bypass -NoProfile -File "%~dp0start-public.ps1"