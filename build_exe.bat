@echo off
rem 重新打包成單一 exe（修改 hsv_live_editor.py 後雙擊執行即可）
cd /d "%~dp0"
echo 正在檢查打包工具 PyInstaller...
".venv\Scripts\python.exe" -m pip install -q pyinstaller
if errorlevel 1 goto fail
echo 正在打包，約需 1 到 2 分鐘，請稍候...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --log-level WARN build.spec
if errorlevel 1 goto fail
echo.
echo 完成！程式位於 dist 資料夾：HSV影像處理工具.exe
pause
exit /b 0
:fail
echo.
echo 打包失敗，請檢查上方的錯誤訊息。
pause
exit /b 1
