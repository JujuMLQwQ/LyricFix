@echo off
setlocal
set "ROOT=%~dp0.."
if exist "%ROOT%\dist\lyricfix.pyz" (
  pythonw "%ROOT%\dist\lyricfix.pyz" gui %*
) else (
  pythonw -m lyricfix.gui %*
)
if errorlevel 1 (
  echo.
  echo LyricFix GUI failed to start.
  pause
)
endlocal
