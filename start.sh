#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ -f ".env" ]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

export PORT="${PORT:-8768}"
if ! command -v python3 >/dev/null 2>&1; then
  echo "未检测到 Python 3。请先进入 Python安装包 目录安装对应系统的 Python 3。"
  exit 1
fi
python3 app.py
