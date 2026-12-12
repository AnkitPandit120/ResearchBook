@echo off
rem ResearchBook - khoi dong (lan dau se tu cai dat thu vien va build giao dien)
rem Tuy chon: start.bat --no-browser | --rebuild | --setup-only
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "PYLAUNCH="
where py >nul 2>nul && set "PYLAUNCH=py -3"
if not defined PYLAUNCH (
    where python >nul 2>nul && set "PYLAUNCH=python"
)
if not defined PYLAUNCH (
    echo [ResearchBook] Khong tim thay Python. Hay cai Python 3.10+ tu https://www.python.org
    pause
    exit /b 1
)

set "RB_ARGS=%*"
:run
%PYLAUNCH% "%~dp0scripts\launcher.py" %RB_ARGS%
set "CODE=%ERRORLEVEL%"
rem Ma 75 = nut "Cap nhat" tren giao dien: chay lai de dung ban moi
if "%CODE%"=="75" (
    set "RB_ARGS=%* --restarted"
    goto run
)
if not "%CODE%"=="0" pause
exit /b %CODE%
