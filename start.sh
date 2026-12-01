#!/usr/bin/env bash
# 启动/停止 server/ 下的 Python 后端服务（FastAPI + uvicorn，监听 0.0.0.0:8001）
# 用法: ./start.sh [start|stop|restart]
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_DIR="$ROOT_DIR/server"
PID_FILE="$SERVER_DIR/.server.pid"
LOG_FILE="$SERVER_DIR/server.log"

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
    # 检查进程是否存在
    kill -0 "$pid" 2>/dev/null || return 1
    # 校验 cmdline，避免 PID 被系统复用后误杀无关进程
    # 注意：后台运行时 ps 输出可能略有不同，这里保留原有逻辑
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

    echo "正在后台启动服务..."
    echo "日志文件: $LOG_FILE"

    # 使用 nohup 和 & 将进程放入后台
    # 将标准输出和错误输出都重定向到 LOG_FILE
    # $! 获取最后一个后台进程的 PID
    nohup "$PYTHON" main.py > "$LOG_FILE" 2>&1 &

    local new_pid=$!
    echo "$new_pid" > "$PID_FILE"

    # 等待一小会儿确认进程没有立即崩溃
    sleep 1
    if kill -0 "$new_pid" 2>/dev/null; then
        echo "服务已启动，PID: $new_pid"
        echo "可以使用 'tail -f $LOG_FILE' 查看实时日志"
    else
        echo "服务启动失败，请检查日志: $LOG_FILE" >&2
        rm -f "$PID_FILE"
        exit 1
    fi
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
