#!/usr/bin/env bash
# 初始化 server/ 的 Python 虚拟环境
# 优先使用 3.10+，找不到则回退到系统 python3
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SERVER_DIR"

PYTHON=""
for cand in python3.12 python3.11 python3.10 python3; do
    if command -v "$cand" >/dev/null 2>&1; then
        PYTHON="$cand"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "未找到任何 python3，请先安装 Python" >&2
    exit 1
fi

VER="$("$PYTHON" -c 'import sys;print("%d.%d" % sys.version_info[:2])')"
echo "使用解释器: $PYTHON ($VER)"

# uvicorn 与 fastapi 的新版本要求 Python >= 3.7/3.8
if [ "${VER%%.*}" -lt 3 ] || [ "${VER#*.}" -lt 8 ]; then
    echo "警告: Python $VER 过低，fastapi/uvicorn 新版本无法安装，建议升级到 3.9+" >&2
fi

rm -rf venv
"$PYTHON" -m venv venv
./venv/bin/python -m pip install --upgrade pip
./venv/bin/pip install --no-cache-dir -r requirements.txt

echo "环境就绪: $SERVER_DIR/venv"