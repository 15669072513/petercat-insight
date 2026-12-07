#!/usr/bin/env bash
# 初始化 server/ 的 Python 虚拟环境（要求 Python >= 3.8）
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SERVER_DIR"

# 按优先级探测：PATH 里的版本化命令 → 常见安装路径 → 裸 python3（会被版本闸门拦下）
CANDIDATES="python3.12 python3.11 python3.10 python3.9 python3.8
/opt/miniconda3/bin/python3
/usr/local/bin/python3
python3"

PYTHON=""
for cand in $CANDIDATES; do
    command -v "$cand" >/dev/null 2>&1 || continue
    if "$cand" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 8) else 1)' 2>/dev/null; then
        PYTHON="$cand"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "未找到 Python 3.8+ 解释器。" >&2
    echo "当前 python3: $(python3 -V 2>&1 || echo '未安装')" >&2
    echo "请先安装，例如:" >&2
    echo "  dnf install -y python3.11 python3.11-devel python3.11-pip" >&2
    exit 1
fi

echo "使用解释器: $PYTHON ($("$PYTHON" -V 2>&1))"

rm -rf venv
"$PYTHON" -m venv venv
./venv/bin/python -m pip install --upgrade pip
./venv/bin/pip install --no-cache-dir -r requirements.txt

echo "环境就绪: $SERVER_DIR/venv"