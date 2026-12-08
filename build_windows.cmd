@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/4] 准备环境 / Preparing Python environment
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || python -m venv .venv
)
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller || goto :fail

echo [2/4] 打包 FFmpeg / Bundling FFmpeg
if not exist "build\ffmpeg" mkdir "build\ffmpeg"
set "FF="
for /f "delims=" %%i in ('where ffmpeg 2^>nul') do if not defined FF set "FF=%%~dpi"
if not defined FF if exist "ffmpeg\bin\ffmpeg.exe" set "FF=%~dp0ffmpeg\bin\"
if not defined FF for /r "%~dp0.." %%i in (ffmpeg.exe) do if not defined FF if exist "%%~dpiffprobe.exe" set "FF=%%~dpi"
if defined FF (
  copy /y "%FF%ffmpeg.exe" "build\ffmpeg\" >nul
  copy /y "%FF%ffprobe.exe" "build\ffmpeg\" >nul
  echo     FFmpeg: %FF%
) else (
  echo     没找到 FFmpeg，打包后的程序会改用电脑上安装的 FFmpeg / FFmpeg not found; the app will use the one installed on the PC
)

echo [3/4] 生成 Sift.exe / Building Sift.exe
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean sift.spec || goto :fail

echo [4/4] 创建桌面快捷方式 / Creating desktop shortcut
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Sift.lnk');$s.TargetPath='%~dp0dist\Sift\Sift.exe';$s.WorkingDirectory='%~dp0dist\Sift';$s.IconLocation='%~dp0dist\Sift\Sift.exe';$s.Save()"
echo.
echo 完成！双击桌面上的 Sift 即可使用。程序在 dist\Sift 文件夹，可以整个复制到别的电脑。
echo Done. Double-click Sift on your desktop. The app lives in dist\Sift and can be copied to other PCs.
explorer "%~dp0dist\Sift"
pause
exit /b 0

:fail
echo 打包失败，请把上面的错误发给开发者 / Build failed; please share the messages above
pause
exit /b 1
