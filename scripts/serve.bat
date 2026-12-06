@echo off
cd /d "%~dp0.."
if "%~1"=="" (python board.py 8100) else (python board.py %~1)
