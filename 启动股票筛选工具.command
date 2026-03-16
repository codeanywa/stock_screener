#!/bin/bash
# ============================================
#  📈 全市场股票筛选工具 - 一键启动
# ============================================
# 双击此文件即可启动，关闭终端窗口自动停止后端

APP_DIR="$(cd "$(dirname "$0")/stock_screener_web" && pwd)"
PORT=5678
URL="http://localhost:$PORT"

# 终端窗口标题
echo -ne "\033]0;📈 股票筛选工具 - 运行中\007"

# 清屏 + 欢迎信息
clear
echo ""
echo "  ╔══════════════════════════════════════════════╗"
echo "  ║   📈  全市场股票筛选工具                      ║"
echo "  ║   🌐  地址: $URL                  ║"
echo "  ║   ❌  关闭此窗口即可停止服务                  ║"
echo "  ╚══════════════════════════════════════════════╝"
echo ""

# ===== 自动查找 Python =====
PYTHON=""
# 优先级: anaconda3 > miniconda3 > python3 > python
for candidate in \
    "/opt/anaconda3/bin/python3" \
    "$HOME/anaconda3/bin/python3" \
    "$HOME/miniconda3/bin/python3" \
    "$HOME/opt/anaconda3/bin/python3" \
    "/usr/local/bin/python3" \
    "/opt/homebrew/bin/python3" \
    "$(which python3 2>/dev/null)" \
    "$(which python 2>/dev/null)"; do
    if [ -n "$candidate" ] && [ -x "$candidate" ]; then
        PYTHON="$candidate"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "  ❌ 未找到 Python，请先安装 Python 3.9+"
    echo "     推荐: brew install python3"
    echo ""
    read -p "  按回车键退出..." _
    exit 1
fi
echo "  ✅ Python: $PYTHON"

# ===== 自动安装依赖 =====
echo "  ⏳ 检查依赖..."
MISSING=""
"$PYTHON" -c "import pandas" 2>/dev/null   || MISSING="$MISSING pandas"
"$PYTHON" -c "import flask" 2>/dev/null    || MISSING="$MISSING flask"
"$PYTHON" -c "import openpyxl" 2>/dev/null || MISSING="$MISSING openpyxl"
"$PYTHON" -c "import numpy" 2>/dev/null    || MISSING="$MISSING numpy"

if [ -n "$MISSING" ]; then
    echo "  📦 正在安装缺失依赖:$MISSING"
    "$PYTHON" -m pip install $MISSING -q
    if [ $? -ne 0 ]; then
        echo "  ❌ 依赖安装失败，请手动运行:"
        echo "     $PYTHON -m pip install$MISSING"
        echo ""
        read -p "  按回车键退出..." _
        exit 1
    fi
    echo "  ✅ 依赖安装完成"
else
    echo "  ✅ 所有依赖已就绪"
fi
echo ""

# 检查端口是否被占用，如果占用则先关闭
if lsof -i :$PORT -sTCP:LISTEN >/dev/null 2>&1; then
    echo "  ⚠️  端口 $PORT 已被占用，正在释放..."
    kill $(lsof -t -i :$PORT) 2>/dev/null
    sleep 1
fi

# 确保退出时清理后台进程
cleanup() {
    echo ""
    echo "  🛑 正在停止服务..."
    kill $SERVER_PID 2>/dev/null
    wait $SERVER_PID 2>/dev/null
    echo "  ✅ 服务已停止，再见！"
    exit 0
}
trap cleanup EXIT INT TERM HUP

# 启动 Flask 后端（后台运行）
cd "$APP_DIR"
"$PYTHON" -c "
from app import app
app.run(host='127.0.0.1', port=$PORT, debug=False, use_reloader=False)
" &
SERVER_PID=$!

# 等待服务器启动
echo "  ⏳ 正在启动服务器..."
for i in $(seq 1 20); do
    if curl -s "$URL" >/dev/null 2>&1; then
        break
    fi
    sleep 0.3
done

# 自动打开浏览器
echo "  🚀 正在打开浏览器..."
open "$URL"

echo "  ✅ 服务已启动！"
echo ""
echo "  ────────────────────────────────────"
echo "  💡 提示: 关闭此终端窗口即可停止服务"
echo "  ────────────────────────────────────"
echo ""

# 等待后台进程结束（即保持脚本运行，直到窗口关闭）
wait $SERVER_PID
