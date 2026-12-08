@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 第一次运行，正在准备环境 / First run: setting up...
  py -3 -m venv .venv || python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo 安装失败，请确认已安装 Python 3.11 或更新版本 / Install failed: Python 3.11+ is required
    pause
    exit /b 1
  )
)
start "" ".venv\Scripts\pythonw.exe" "%~dp0workspace.py"
