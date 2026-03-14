"""
P4 本地 Dashboard 服务器
支持"立即采集"按钮触发分析 + 结构化 JSON API

启动方式：
  .venv/bin/python server.py

访问地址：
  http://127.0.0.1:19527/p4_dashboard.html

API 端点：
  GET /api/signals    — 全量结构化信号（供 Agent 消费）
  POST /refresh       — 触发采集 + 重新生成
"""

import http.server
import json
import subprocess
import sys
import traceback
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from src.config import ROOT, DIST_DIR, SERVER_PORT

DASH    = DIST_DIR
PORT    = SERVER_PORT


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASH), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/signals":
            self._handle_api_signals()
        else:
            super().do_GET()

    def do_OPTIONS(self):
        """处理 CORS preflight 请求"""
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/refresh":
            self._handle_refresh()
        else:
            self.send_error(404)

    def _handle_refresh(self):
        print("[server] 收到刷新请求，开始采集...")
        try:
            # 先采集数据
            r1 = subprocess.run(
                [sys.executable, "-m", "src.schedulers.p4_collect"],
                capture_output=True, text=True, timeout=300, cwd=str(ROOT),
            )
            # 再生成 Dashboard
            r2 = subprocess.run(
                [sys.executable, "-m", "src.dashboard.p4_dashboard"],
                capture_output=True, text=True, timeout=60, cwd=str(ROOT),
            )
            ok  = (r1.returncode == 0 and r2.returncode == 0)
            msg = (r1.stdout + r2.stdout).strip() or "完成"
            if not ok:
                msg = (r1.stderr + r2.stderr).strip() or "未知错误"
            print(f"[server] 采集{'成功' if ok else '失败'}: {msg[:200]}")
        except subprocess.TimeoutExpired:
            ok, msg = False, "超时（>5分钟）"
        except Exception as e:
            ok, msg = False, str(e)

        body = json.dumps({"status": "ok" if ok else "error", "message": msg},
                          ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_api_signals(self):
        """返回全量结构化信号 JSON — 供 Agent 消费"""
        print("[server] /api/signals 请求")
        try:
            from src.signals import build_signals_json
            output = build_signals_json()
            body = json.dumps(output, ensure_ascii=False, indent=2).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            print(f"[server] /api/signals 返回 {len(body)} bytes")

        except Exception as e:
            traceback.print_exc()
            err = json.dumps({"error": str(e)}, ensure_ascii=False).encode()
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(err)))
            self.end_headers()
            self.wfile.write(err)

    def log_message(self, fmt, *args):
        # 过滤静态文件日志，保留 API 调用
        if args and "/refresh" not in str(args[0]) and "/api/" not in str(args[0]):
            return
        super().log_message(fmt, *args)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--open-browser", action="store_true",
                        help="启动后自动打开浏览器")
    args = parser.parse_args()

    addr = ("127.0.0.1", PORT)
    url  = f"http://localhost:{PORT}/p4_dashboard.html"
    with http.server.HTTPServer(addr, Handler) as httpd:
        print(f"Dashboard 服务器已启动: {url}")
        print("按 Ctrl+C 停止")
        if args.open_browser:
            import webbrowser
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n服务器已停止")
