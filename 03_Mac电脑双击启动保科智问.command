#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "未检测到 Python 3。"
  echo "请先进入本文件夹的 Python安装包 目录，双击 Python-3.13.13-macOS-universal2.pkg 安装。"
  echo "安装完成后，再重新双击本文件。"
  read -r -p "按回车退出..."
  exit 1
fi

export PORT="${PORT:-8768}"

(sleep 2; open "http://127.0.0.1:${PORT}/") &

python3 app.py
