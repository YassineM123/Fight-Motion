@echo off
rem Opens a console in the Fight Motion folder with the system check and the command list.
cd /d "%~dp0"
title Fight Motion
call fm.bat doctor
echo.
echo   fm make NAME --prompt "jab, cross, lead hook" --duration 20 --preset quality
echo   fm make NAME --prompt "..." --format 16:9 --duration 10 --preset fast
echo   fm make NAME --motion-video path\to\reference.mp4 --duration 10
echo   fm regen NAME s02 --seed 123        fm rebrand NAME --title "NEW TITLE"
echo   fm batch examples\batch_example.json
echo   fm list                             (techniques, presets, projects)
echo.
cmd /k
