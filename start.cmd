@echo off
start "Hunt Scout API" cmd /k call "%~dp0dev.cmd" api
start "Hunt Scout Web" cmd /k call "%~dp0dev.cmd" web
echo Wait for both windows to say they are ready, then open http://127.0.0.1:3100
