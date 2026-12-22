@echo off
cd /d "%~dp0"
py -m pip install pywebview pyinstaller psutil || goto :fail
py -m PyInstaller --clean --noconfirm --onedir --noconsole --uac-admin --name ZapretVisuals --add-data "ui.html;." --distpath dist app.py || goto :fail
echo Done: dist\ZapretVisuals\ZapretVisuals.exe
echo Keep the entire ZapretVisuals folder together when moving the app.
pause
exit /b
:fail
echo Build failed, see the messages above.
pause
