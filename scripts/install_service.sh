#!/bin/bash
# 将 server.py 注册为 macOS LaunchAgent，开机自动在后台运行
# 运行一次即可：bash scripts/install_service.sh

PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST_FILE="$PLIST_DIR/com.p4monitor.server.plist"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
WRAPPER="$ROOT_DIR/scripts/run_server.sh"
LOG_DIR="$ROOT_DIR/logs"

mkdir -p "$LOG_DIR"

cat > "$PLIST_FILE" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.p4monitor.server</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>$WRAPPER</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$ROOT_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>$LOG_DIR/server.log</string>
    <key>StandardErrorPath</key>
    <string>$LOG_DIR/server_err.log</string>
</dict>
</plist>
EOF

# 先停止旧版本（若存在）
launchctl bootout "gui/$(id -u)" "$PLIST_FILE" 2>/dev/null || launchctl unload "$PLIST_FILE" 2>/dev/null
pkill -f "server.py" 2>/dev/null || true
sleep 1

# 加载并立即启动服务
launchctl bootstrap "gui/$(id -u)" "$PLIST_FILE" 2>/dev/null || launchctl load "$PLIST_FILE"
sleep 1
launchctl kickstart -p "gui/$(id -u)/com.p4monitor.server" 2>/dev/null || true

echo "✅ P4 Monitor 后台服务已启动"
echo "   Dashboard: http://127.0.0.1:19527/p4_dashboard.html"
echo "   日志: $LOG_DIR/server.log"

# 稍等服务启动后打开浏览器
sleep 2
open "http://127.0.0.1:19527/p4_dashboard.html"
