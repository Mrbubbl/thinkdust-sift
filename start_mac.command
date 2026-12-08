#!/bin/bash
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "第一次运行，正在准备环境 / First run: setting up..."
  python3 -m venv .venv && .venv/bin/python -m pip install --upgrade pip >/dev/null && .venv/bin/python -m pip install -r requirements.txt || {
    echo "安装失败，请确认已安装 Python 3.11 或更新版本 / Install failed: Python 3.11+ is required"; read -r; exit 1; }
fi
.venv/bin/python workspace.py
