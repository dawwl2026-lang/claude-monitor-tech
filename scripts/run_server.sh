#!/bin/bash
# 启动 P4 Dashboard 服务器
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"
exec "$PROJECT_DIR/.venv/bin/python" -m src.server
