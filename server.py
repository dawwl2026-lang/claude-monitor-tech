"""
P4 本地 Dashboard 服务器
支持"立即采集"按钮触发分析 + 结构化 JSON API

启动方式：
  .venv/bin/python server.py

访问地址：
  http://127.0.0.1:19527/p4_dashboard.html

API 端点：
  GET /api/signals    — 全量结构化信号（供 Agent 消费）
  GET /refresh        — 触发采集 + 重新生成
"""

import http.server
import json
import subprocess
import sys
import traceback
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

ROOT    = Path(__file__).parent
DASH    = ROOT / "dashboard"
PORT    = 19527  # 使用高位端口，避免代理拦截


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASH), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/refresh":
            self._handle_refresh()
        elif parsed.path == "/api/signals":
            self._handle_api_signals()
        else:
            super().do_GET()

    def _handle_refresh(self):
        print("[server] 收到刷新请求，开始采集...")
        try:
            # 先采集数据
            r1 = subprocess.run(
                [sys.executable, str(ROOT / "schedulers" / "p4_collect.py")],
                capture_output=True, text=True, timeout=300, cwd=str(ROOT),
            )
            # 再生成 Dashboard
            r2 = subprocess.run(
                [sys.executable, str(ROOT / "dashboard" / "p4_dashboard.py")],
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
            # 将项目根目录加入 sys.path 以便 import
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))

            from dashboard.p4_analysis import run_analysis
            from dashboard.btc_cycle import (
                get_current_cycle_info, get_phase_date_ranges,
                get_current_vs_history, get_historical_cycle_stats,
                load_btc_monthly_history, load_dev_monthly_history,
                CYCLE_PHASES,
            )
            from dashboard.data_verify import run_verification
            from dashboard.signal_evaluation import evaluate_signals
            from dashboard.change_tracker import compute_changes, save_snapshot

            data = run_analysis()
            ci = data["cycle_info"]
            scores = data["scores"]
            gh_snap = data["gh_snap"]
            tvl_snap = data["tvl_snap"]

            # ── 1. 链级信号 ──
            chain_signals = []
            for _, row in scores.iterrows():
                chain_signals.append({
                    "name": row.get("name", ""),
                    "opportunity_score": round(float(row.get("opportunity_score", 0)), 1),
                    "quadrant": row.get("quadrant", ""),
                    "tvl_b": round(float(row.get("tvl_b", 0)), 3),
                    "tvl_change_7d_pct": round(float(row.get("change_7d", 0)), 2),
                    "tvl_change_1d_pct": round(float(row.get("change_1d", 0)), 2),
                    "commits_4w": int(row.get("commits_4w", 0)),
                    "commits_1w": int(row.get("commits_1w", 0)),
                    "tvl_momentum": round(float(row.get("tvl_momentum", 0)), 1),
                    "dev_score": round(float(row.get("dev_score", 0)), 1),
                    "efficiency_score": round(float(row.get("efficiency_score", 0)), 1),
                })

            # ── 2. BTC 周期信号 ──
            phases = get_phase_date_ranges(ci)
            phase_timeline = []
            for p in phases:
                phase_timeline.append({
                    "phase_en": p["phase_en"],
                    "phase_cn": p["phase_cn"],
                    "start_date": p["start_date"].strftime("%Y-%m-%d"),
                    "end_date": p["end_date"].strftime("%Y-%m-%d"),
                    "progress_range": f"{p['start_pct']*100:.0f}-{p['end_pct']*100:.0f}%",
                    "is_current": p["is_current"],
                    "description": p["desc"],
                })

            btc_hist = load_btc_monthly_history()
            latest_btc = float(btc_hist.iloc[-1]["price_usd"])
            comparison = get_current_vs_history(latest_btc, ci)

            cycle_signal = {
                "cycle_number": ci["cycle_number"],
                "halving_date": ci["last_halving"].strftime("%Y-%m-%d"),
                "next_halving_date": ci["next_halving"].strftime("%Y-%m-%d"),
                "days_since_halving": ci["days_since_halving"],
                "days_until_next": ci["days_until_next"],
                "progress_pct": round(ci["progress_pct"] * 100, 1),
                "current_phase_en": ci["phase_en"],
                "current_phase_cn": ci["phase_cn"],
                "phase_description": ci["phase_desc"],
                "weight_adjustments": ci["weight_adjustments"],
                "btc_latest_price": latest_btc,
                "btc_return_from_halving_pct": comparison.get("current_return_from_halving"),
                "historical_same_phase_avg_return": comparison.get("avg_phase_return"),
                "phase_timeline": phase_timeline,
            }

            # ── 3. 开发者全生态信号 ──
            dev_hist = load_dev_monthly_history()
            dev_latest = int(dev_hist.iloc[-1]["monthly_active_devs"]) if not dev_hist.empty else None
            dev_prev = int(dev_hist.iloc[-2]["monthly_active_devs"]) if len(dev_hist) >= 2 else None
            dev_signal = {
                "source": "Electric Capital Open Dev Data",
                "latest_month": dev_hist.iloc[-1]["ts"].strftime("%Y-%m") if not dev_hist.empty else None,
                "monthly_active_devs": dev_latest,
                "mom_change_pct": round((dev_latest / dev_prev - 1) * 100, 1) if dev_latest and dev_prev else None,
                "data_points": len(dev_hist),
            }

            # ── 4. 数据质量信号 ──
            verify_system_data = {}
            if tvl_snap is not None and not tvl_snap.empty:
                verify_system_data["tvl_latest"] = round(tvl_snap["tvl_usd"].sum() / 1e9, 2)
            if gh_snap is not None and not gh_snap.empty:
                verify_system_data["github_snap"] = gh_snap.to_dict("records")
            verify = run_verification(verify_system_data)
            quality_signal = {
                "verify_time": verify.get("verify_time"),
                "conclusions": [
                    {"item": c[0], "status": c[1], "detail": c[2]}
                    for c in verify.get("conclusions", [])
                ],
            }

            # ── 5. 信号质量评估 ──
            sig_eval = evaluate_signals(scores, ci)
            signal_evaluation = {
                "overall_confidence": sig_eval["overall_confidence"],
                "effective_independent_signals": sig_eval["effective_independent_signals"],
                "current_phase_note": sig_eval["current_phase_note"],
                "per_signal": {
                    k: {
                        "confidence": v["confidence"],
                        "data_quality": v["data_quality"],
                        "discrimination": v["discrimination"],
                        "phase_relevance": v["phase_relevance"],
                        "temporal": v["temporal"],
                        "note": v["phase_note"],
                    }
                    for k, v in sig_eval.get("per_signal", {}).items()
                },
            }

            # ── 6. 变化追踪 ──
            change_data = compute_changes(scores, ci)
            change_tracking = None
            if change_data is not None:
                change_tracking = {
                    "previous_update": change_data.get("prev_time"),
                    "total_tvl_change": change_data.get("total_tvl_change"),
                    "score_changes": change_data.get("score_changes", []),
                    "quadrant_migrations": change_data.get("quadrant_migrations", []),
                    "ranking_changes": change_data.get("ranking_changes", []),
                    "cycle_change": change_data.get("cycle_change"),
                }
            save_snapshot(scores, ci)

            # ── 7. 组装完整输出 ──
            output = {
                "schema_version": "1.2.0",
                "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "dashboard": "p4_crypto_signals",
                "description": "Crypto 先导信号监控面板 — 结构化数据接口",
                "signals": {
                    "chain_scores": chain_signals,
                    "btc_cycle": cycle_signal,
                    "dev_ecosystem": dev_signal,
                    "data_quality": quality_signal,
                    "signal_evaluation": signal_evaluation,
                    "change_tracking": change_tracking,
                },
                "caveats": [
                    "评分为相对排名(min-max归一化)，非绝对信号",
                    "BTC周期分析基于N=3历史样本，统计显著性不足",
                    "数据源包含硬编码回退值，API不可用时可能非实时",
                    "本接口不构成投资建议",
                ],
                "api_endpoints": {
                    "signals": "/api/signals",
                    "refresh": "/refresh",
                    "dashboard": "/p4_dashboard.html",
                },
            }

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
            subprocess.run(["open", url])
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n服务器已停止")
