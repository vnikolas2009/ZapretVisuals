@echo off
cd /d "%~dp0"
py -m pip install pywebview pyinstaller psutil || goto :fail
py -m PyInstaller --onefile --noconsole --uac-admin --name ZapretVisuals --add-data "ui.html;." --distpath . app.py || goto :fail
echo Done: ZapretVisuals.exe
pause
exit /b
:fail
echo Build failed, see the messages above.
pause
