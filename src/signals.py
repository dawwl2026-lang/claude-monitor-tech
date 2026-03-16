"""
结构化信号 JSON 生成 — 共享逻辑
供 server.py 和 scripts/generate_signals_json.py 共用
"""

import math
from datetime import datetime, timezone


def _safe_float(v, default=0.0):
    """NaN/None 安全的 float 转换"""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return default
    return float(v)


def build_signals_json() -> dict:
    """生成完整的结构化信号数据，返回可 JSON 序列化的 dict"""
    from src.dashboard.p4_analysis import run_analysis
    from src.dashboard.btc_cycle import (
        get_current_cycle_info, get_phase_date_ranges,
        get_current_vs_history,
        load_btc_monthly_history, load_dev_monthly_history,
    )
    from src.dashboard.data_verify import run_verification
    from src.dashboard.signal_evaluation import evaluate_signals
    from src.dashboard.change_tracker import compute_changes, save_snapshot

    data = run_analysis()
    ci = data["cycle_info"]
    scores = data["scores"]
    gh_snap = data["gh_snap"]
    tvl_snap = data["tvl_snap"]

    # 1. 链级信号
    chain_signals = []
    for _, row in scores.iterrows():
        chain_signals.append({
            "name": row.get("name", ""),
            "opportunity_score": round(_safe_float(row.get("opportunity_score", 0)), 1),
            "quadrant": row.get("quadrant", ""),
            "tvl_b": round(_safe_float(row.get("tvl_b", 0)), 3),
            "tvl_change_7d_pct": round(_safe_float(row.get("change_7d", 0)), 2),
            "tvl_change_1d_pct": round(_safe_float(row.get("change_1d", 0)), 2),
            "commits_4w": int(_safe_float(row.get("commits_4w", 0))),
            "commits_1w": int(_safe_float(row.get("commits_1w", 0))),
            "contributors_total": int(_safe_float(row.get("contributors_total", 0))),
            "tvl_momentum": round(_safe_float(row.get("tvl_momentum", 0)), 1),
            "dev_score": round(_safe_float(row.get("dev_score", 0)), 1),
            "efficiency_score": round(_safe_float(row.get("efficiency_score", 0)), 1),
        })

    # 2. BTC 周期信号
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
    # 优先使用数据库中最新采集的实时价格，回退到月度历史最后一行
    latest_btc = 0.0
    try:
        from src.dashboard.p4_analysis import load_btc_price_history
        btc_db = load_btc_price_history()
        if not btc_db.empty:
            latest_btc = float(btc_db.iloc[-1]["price_usd"])
    except Exception:
        pass
    if latest_btc == 0.0 and not btc_hist.empty:
        latest_btc = float(btc_hist.iloc[-1]["price_usd"])
    comparison = get_current_vs_history(latest_btc, ci) if latest_btc > 0 else {}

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

    # 3. 开发者全生态信号
    dev_hist = load_dev_monthly_history()
    dev_latest = int(dev_hist.iloc[-1]["monthly_active_devs"]) if not dev_hist.empty else None
    dev_prev = int(dev_hist.iloc[-2]["monthly_active_devs"]) if len(dev_hist) >= 2 else None

    # 最近24个月的月度历史（供前端图表使用）
    from src.dashboard.btc_cycle import load_tvl_monthly_history
    tvl_hist = load_tvl_monthly_history()
    recent_dev = dev_hist.tail(24) if not dev_hist.empty else dev_hist
    recent_tvl = tvl_hist.tail(24) if not tvl_hist.empty else tvl_hist
    dev_monthly = [
        {"month": r["ts"].strftime("%Y-%m"), "devs": int(r["monthly_active_devs"])}
        for _, r in recent_dev.iterrows()
    ]
    tvl_monthly = [
        {"month": r["ts"].strftime("%Y-%m"), "tvl_b": round(float(r["tvl_billion"]), 1)}
        for _, r in recent_tvl.iterrows()
    ]

    dev_signal = {
        "source": "Electric Capital Open Dev Data",
        "latest_month": dev_hist.iloc[-1]["ts"].strftime("%Y-%m") if not dev_hist.empty else None,
        "monthly_active_devs": dev_latest,
        "mom_change_pct": round((dev_latest / dev_prev - 1) * 100, 1) if dev_latest and dev_prev and dev_prev > 0 else None,
        "data_points": len(dev_hist),
        "dev_monthly_history": dev_monthly,
        "tvl_monthly_history": tvl_monthly,
        "data_coverage": {
            "per_chain": "GitHub API (commits, contributors)",
            "ecosystem": "Electric Capital Open Dev Data (monthly active devs, CC BY 4.0)",
            "cross_validation": "Santiment GraphQL API (free tier)",
            "note": "当前监控的12条链主要代码仓库均托管于 GitHub，暂无需 GitLab 采集",
        },
    }

    # 4. 数据质量信号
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

    # 5. 信号质量评估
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

    # 6. 变化追踪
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

    # 7. 组装完整输出
    return {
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
