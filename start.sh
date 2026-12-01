#!/usr/bin/env bash
# 启动/停止 server/ 下的 Python 后端服务（FastAPI + uvicorn，监听 0.0.0.0:8001）
# 用法: ./start.sh [start|stop|restart]
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_DIR="$ROOT_DIR/server"
PID_FILE="$SERVER_DIR/.server.pid"

# venv 里的解释器名随创建时的版本而变（python3.12 / python3.9 …），逐个探测
PYTHON=""
for cand in "$SERVER_DIR"/venv/bin/python3* "$SERVER_DIR"/venv/bin/python; do
    if [ -x "$cand" ]; then
        PYTHON="$cand"
        break
    fi
done

is_running() {
    [ -f "$PID_FILE" ] || return 1
    local pid
    pid="$(cat "$PID_FILE" 2>/dev/null || true)"
    [ -n "$pid" ] || return 1
    kill -0 "$pid" 2>/dev/null || return 1
    # 校验 cmdline，避免 PID 被系统复用后误杀无关进程
    ps -p "$pid" -o command= 2>/dev/null | grep -q "main.py" || return 1
}

stop() {
    if ! is_running; then
        echo "服务未运行"
        rm -f "$PID_FILE"
        return 0
    fi

    local pid
    pid="$(cat "$PID_FILE")"
    echo "正在停止服务 (PID $pid)…"
    kill "$pid" 2>/dev/null || true

    local i
    for i in $(seq 1 20); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.5
    done

    if kill -0 "$pid" 2>/dev/null; then
        echo "进程 10 秒内未退出，强制结束" >&2
        kill -9 "$pid" 2>/dev/null || true
    fi

    rm -f "$PID_FILE"
    echo "已停止"
}

start() {
    if is_running; then
        echo "服务已在运行 (PID $(cat "$PID_FILE"))，如需重启请执行: $0 restart" >&2
        exit 1
    fi

    if [ -z "$PYTHON" ] || [ ! -x "$PYTHON" ]; then
        echo "未找到可用的 venv 解释器: $SERVER_DIR/venv/bin/python*" >&2
        echo "请先初始化环境:" >&2
        echo "  cd \"$SERVER_DIR\" && ./setup_python.sh" >&2
        exit 1
    fi

    # main.py 用 from router import router，必须在 server/ 目录下运行
    cd "$SERVER_DIR"
    # exec 之后 PID 不变，pidfile 记录的就是服务进程本身
    echo $$ > "$PID_FILE"
    exec "$PYTHON" main.py
}

case "${1:-start}" in
    start)
        start
        ;;
    stop|kill)
        stop
        ;;
    restart)
        stop
        start
        ;;
    *)
        echo "用法: $0 [start|stop|restart]" >&2
        exit 1
        ;;
esac