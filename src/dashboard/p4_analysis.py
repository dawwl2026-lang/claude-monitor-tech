"""
P4 投资信号分析引擎
基于开发者活动 + TVL 数据，计算先导信号与机会评分
支持 BTC 减半周期感知的动态权重调整

理论基础（文献支持）:
- 开发者活动 → TVL 领先 4~8 周（基本面先行）
- TVL 变化 → 代币价格领先 2~4 周（资本先行）
- 综合领先周期：Dev Activity → (4-8w) → TVL → (2-4w) → Price
- BTC 减半周期提供宏观时钟：同一信号在不同阶段含义不同
"""

import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime

from src.config import DB_GITHUB, DB_TVL, DB_BTC


# ── 数据加载 ──────────────────────────────────────────────────

def load_github_history() -> pd.DataFrame:
    with sqlite3.connect(DB_GITHUB) as conn:
        df = pd.read_sql("""
            SELECT repo_name, commits_4w, commits_1w, contributors_total, ts
            FROM github_activity ORDER BY ts
        """, conn)
    df["ts"] = pd.to_datetime(df["ts"])
    return df


def load_tvl_history() -> pd.DataFrame:
    with sqlite3.connect(DB_TVL) as conn:
        df = pd.read_sql("""
            SELECT chain, tvl_usd, change_1d, change_7d, ts
            FROM chain_tvl ORDER BY ts
        """, conn)
    df["ts"] = pd.to_datetime(df["ts"])
    df["tvl_b"] = df["tvl_usd"] / 1e9
    return df


def load_protocol_history() -> pd.DataFrame:
    with sqlite3.connect(DB_TVL) as conn:
        df = pd.read_sql("""
            SELECT protocol, chain, tvl_usd, change_1d, change_7d, category, ts
            FROM protocol_tvl ORDER BY ts
        """, conn)
    df["ts"] = pd.to_datetime(df["ts"])
    df["tvl_b"] = df["tvl_usd"] / 1e9
    return df


def load_btc_price_history() -> pd.DataFrame:
    if not DB_BTC.exists():
        return pd.DataFrame(columns=["ts", "price_usd", "market_cap", "volume_24h"])
    with sqlite3.connect(DB_BTC) as conn:
        df = pd.read_sql("""
            SELECT ts, price_usd, market_cap, volume_24h
            FROM btc_price ORDER BY ts
        """, conn)
    if not df.empty:
        df["ts"] = pd.to_datetime(df["ts"])
    return df


# ── 趋势计算 ──────────────────────────────────────────────────

def calc_moving_averages(df: pd.DataFrame, value_col: str, group_col: str,
                         windows: list[int] = None) -> pd.DataFrame:
    """
    为每个实体添加移动平均列（MA4, MA12）。
    使用 min_periods=1 以便在数据不足时也能计算。
    """
    if windows is None:
        windows = [4, 12]
    df = df.sort_values(["ts"])
    for w in windows:
        col_name = f"{value_col}_ma{w}"
        df[col_name] = df.groupby(group_col)[value_col].transform(
            lambda s: s.rolling(window=w, min_periods=1).mean()
        )
    return df


def detect_trend_direction(df: pd.DataFrame, value_col: str, group_col: str,
                           lookback: int = 4) -> pd.DataFrame:
    """
    添加趋势方向列 "{value_col}_trend"，值为 "rising" / "falling" / "flat"。
    基于最近 lookback 个数据点的线性回归斜率。
    阈值: |slope / mean| > 0.02 判定为方向性变化。
    """
    trend_col = f"{value_col}_trend"

    def _trend_for_group(grp):
        grp = grp.sort_values("ts")
        vals = grp[value_col].tail(lookback).values
        if len(vals) < 2:
            return pd.Series(["flat"] * len(grp), index=grp.index)

        # 对最后 lookback 个点做线性回归
        x = np.arange(len(vals), dtype=float)
        slope = np.polyfit(x, vals, 1)[0] if len(vals) >= 2 else 0
        mean_val = np.mean(np.abs(vals)) if np.mean(np.abs(vals)) > 0 else 1
        ratio = slope / mean_val

        if ratio > 0.02:
            direction = "rising"
        elif ratio < -0.02:
            direction = "falling"
        else:
            direction = "flat"

        # 整个组标记为最新趋势（简化实现）
        result = ["flat"] * len(grp)
        result[-1] = direction
        # 让最后 lookback 个点都标记为该趋势
        for i in range(max(0, len(result) - lookback), len(result)):
            result[i] = direction
        return pd.Series(result, index=grp.index)

    df[trend_col] = df.groupby(group_col, group_keys=False).apply(
        lambda g: _trend_for_group(g)
    )
    return df


def calc_weekly_delta(df: pd.DataFrame, value_col: str, group_col: str) -> pd.DataFrame:
    """计算每个实体的周度变化（绝对值 & 百分比）"""
    df = df.sort_values(["ts"])
    df["prev"] = df.groupby(group_col)[value_col].shift(1)
    df["delta_abs"] = df[value_col] - df["prev"]
    df["delta_pct"] = (df["delta_abs"] / df["prev"].abs() * 100).round(2)
    return df


def get_latest_snapshot(df: pd.DataFrame, group_col: str) -> pd.DataFrame:
    """取最新时间戳的快照"""
    latest_ts = df["ts"].max()
    return df[df["ts"] == latest_ts].copy()


# ── 机会评分引擎 ──────────────────────────────────────────────

def compute_opportunity_scores(gh_snap: pd.DataFrame, tvl_snap: pd.DataFrame,
                               cycle_info: dict = None) -> pd.DataFrame:
    """
    综合机会评分（0-100分）
    基准权重：TVL动量40% + 开发活跃度30% + 资本效率30%
    当提供 cycle_info 时，根据 BTC 减半周期阶段动态调整权重

    链名标准化：Arbitrum→Arbitrum, Optimism→Optimism 等
    """
    # TVL 数据
    tvl = tvl_snap[["chain", "tvl_b", "change_1d", "change_7d"]].copy()
    tvl = tvl.rename(columns={"chain": "name"})

    # GitHub 数据（repo_name 作为标签）
    gh = gh_snap[["repo_name", "commits_4w", "commits_1w", "contributors_total"]].copy()
    gh = gh.rename(columns={"repo_name": "name"})

    # 合并（链名映射：GitHub repo_name → TVL chain name）
    # TVL 侧链名已经标准化（tvl_monitor 中 CHAIN_ALIAS 处理过）
    # GitHub 侧 repo_name 与 TVL chain name 大部分一致，不一致的需要映射
    gh_to_tvl_map = {
        "Ethereum": "Ethereum", "Solana": "Solana",
        "Arbitrum": "Arbitrum", "Optimism": "Optimism",
        "Base": "Base", "Sui": "Sui",
        "BSC": "BSC", "Tron": "Tron",
        "Avalanche": "Avalanche", "Polygon": "Polygon",
        # Bitcoin/Aptos 在 GitHub 中有但 TVL 中没有，保留以展示开发数据
        "Bitcoin": "Bitcoin", "Aptos": "Aptos",
    }
    gh["chain_key"] = gh["name"].map(gh_to_tvl_map)
    tvl["chain_key"] = tvl["name"]
    # outer merge: 保留所有 TVL 链（即使没有 GitHub 数据）和所有 GitHub 链（即使没有 TVL）
    merged = pd.merge(tvl, gh[["chain_key","commits_4w","commits_1w","contributors_total"]],
                      on="chain_key", how="outer")
    # 对 outer merge 产生的缺失 name 列，用 chain_key 填充
    merged["name"] = merged["name"].fillna(merged["chain_key"])

    # --- 归一化各维度到0-100 ---
    def norm(s):
        mn, mx = s.min(), s.max()
        if mx == mn:
            return pd.Series([50.0] * len(s), index=s.index)
        return (s - mn) / (mx - mn) * 100

    merged["commits_4w"] = merged["commits_4w"].fillna(0)
    merged["commits_1w"] = merged["commits_1w"].fillna(0)
    merged["change_7d"]  = merged["change_7d"].fillna(0)
    merged["change_1d"]  = merged["change_1d"].fillna(0)
    merged["contributors_total"] = merged["contributors_total"].fillna(0)
    merged["tvl_b"]      = merged["tvl_b"].fillna(0)

    # TVL动量分（40%）
    merged["tvl_momentum"]  = norm(merged["change_7d"]) * 0.6 + norm(merged["change_1d"]) * 0.4

    # 开发活跃度分（30%）
    merged["dev_score"] = norm(merged["commits_4w"]) * 0.7 + norm(merged["commits_1w"]) * 0.3

    # 资本效率分（30%）: 开发投入相对TVL规模 — 高dev/TVL比 = 基本面被低估
    merged["dev_per_tvl"] = merged["commits_4w"] / (merged["tvl_b"].clip(lower=0.01))
    merged["efficiency_score"] = norm(merged["dev_per_tvl"])

    # 综合得分（支持周期感知权重）
    if cycle_info is not None:
        from src.dashboard.btc_cycle import get_adjusted_weights
        w = get_adjusted_weights(cycle_info)
        w_tvl = w["tvl_weight"]
        w_dev = w["dev_weight"]
        w_eff = w["efficiency_weight"]
    else:
        w_tvl, w_dev, w_eff = 0.40, 0.30, 0.30

    merged["opportunity_score"] = (
        merged["tvl_momentum"]    * w_tvl +
        merged["dev_score"]       * w_dev +
        merged["efficiency_score"]* w_eff
    ).round(1)

    # 象限分类
    tvl_med = merged["change_7d"].median()
    dev_med = merged["commits_4w"].median()

    def classify(row):
        hi_tvl = row["change_7d"] >= tvl_med
        hi_dev = row["commits_4w"] >= dev_med
        if hi_tvl and hi_dev:
            return "🟢 强势增长"
        elif hi_tvl and not hi_dev:
            return "🟡 资本驱动"
        elif not hi_tvl and hi_dev:
            return "🔵 价值洼地"
        else:
            return "🔴 观望区间"

    merged["quadrant"] = merged.apply(classify, axis=1)
    return merged.sort_values("opportunity_score", ascending=False)


# ── 文字分析报告 ──────────────────────────────────────────────

def generate_text_report(scores: pd.DataFrame, tvl_hist: pd.DataFrame, gh_hist: pd.DataFrame,
                         cycle_info: dict = None) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    top3 = scores.head(3)
    bottom2 = scores.tail(2)

    # TVL 市场份额变化
    latest_ts = tvl_hist["ts"].max()
    latest_tvl = tvl_hist[tvl_hist["ts"] == latest_ts]
    total_tvl = latest_tvl["tvl_b"].sum()
    eth_share = latest_tvl[latest_tvl["chain"]=="Ethereum"]["tvl_b"].sum() / total_tvl * 100 if total_tvl > 0 else 0

    # ── 第一章：机会评分排名（最可操作的信息优先） ──
    sec = 1
    report = f"""# P4 先导信号分析报告
**生成时间：** {now}

---

## {_cn(sec)}、机会评分排名

| 排名 | 链/协议 | 综合评分 | TVL动量 | 开发活跃度 | 象限 |
|------|---------|---------|---------|-----------|------|"""

    for i, (_, row) in enumerate(scores.iterrows(), 1):
        tvl_str = f"{row['change_7d']:+.1f}%" if pd.notna(row.get('change_7d')) else "N/A"
        dev_str = f"{int(row['commits_4w'])}次/4w" if row['commits_4w'] > 0 else "N/A"
        report += f"\n| {i} | **{row['name']}** | {row['opportunity_score']:.0f}/100 | {tvl_str} | {dev_str} | {row['quadrant']} |"

    # ── 第二章：重点信号解读 ──
    sec += 1
    report += f"""

---

## {_cn(sec)}、重点信号解读

### 🟢 高优先级关注（Top 3）
"""
    for _, row in top3.iterrows():
        dev_val = int(row['commits_4w']) if row['commits_4w'] > 0 else 0
        tvl_val = row['change_7d'] if pd.notna(row.get('change_7d')) else 0

        if row['quadrant'] == '🔵 价值洼地':
            signal = f"开发活跃（{dev_val}次/4w）但TVL增速({tvl_val:+.1f}%)相对温和，存在**基本面被低估**迹象，历史上此类背离通常在4~8周内收敛。"
        elif row['quadrant'] == '🟢 强势增长':
            signal = f"开发与TVL双向强劲（提交{dev_val}次/4w，TVL 7日{tvl_val:+.1f}%），**动量延续概率高**，短中期均有布局空间。"
        elif row['quadrant'] == '🟡 资本驱动':
            signal = f"TVL增速{tvl_val:+.1f}%领先开发投入（{dev_val}次/4w），资本流入快于基本面，注意**回调风险**，需等待开发活动跟进确认。"
        else:
            signal = f"当前处于观望区间，评分靠前主要由资本效率驱动。"

        report += f"- **{row['name']}**（{row['opportunity_score']:.0f}分）：{signal}\n"

    report += """
### 🔴 当前规避信号
"""
    for _, row in bottom2.iterrows():
        report += f"- **{row['name']}**（{row['opportunity_score']:.0f}分）：{row['quadrant']}，短期信号偏弱\n"

    # ── 第三章：市场结构观察 ──
    sec += 1
    report += f"""
---

## {_cn(sec)}、市场结构观察

- **ETH 链 TVL 集中度：** {eth_share:.1f}%（监控链总计）
- **TVL 总量（监控范围）：** ${total_tvl:.1f}B

若某链 7d TVL 增速显著超越 ETH，且该链有较强开发支撑，通常预示该链原生代币在 2~4 周内存在相对强势机会。
"""

    # ── 第四章：BTC 周期定位（整合所有周期内容，去重） ──
    if cycle_info is not None:
        sec += 1
        from src.dashboard.btc_cycle import (
            get_adjusted_weights, get_phase_date_ranges,
            get_current_vs_history, format_historical_comparison,
            generate_cycle_phase_advice,
            analyze_current_phase_quantitatively, format_quantitative_analysis,
        )
        ci = cycle_info
        weights = get_adjusted_weights(ci)
        progress_str = f"{ci['progress_pct'] * 100:.1f}%"

        report += f"""
---

## {_cn(sec)}、BTC 周期定位

**当前周期：** 第{ci['cycle_number']}轮（{ci['last_halving'].strftime('%Y.%m.%d')} 减半后）
**周期进度：** {progress_str}（{ci['phase_cn']}阶段）
**距上次减半：** {ci['days_since_halving']} 天 | **距下次减半：** ~{ci['days_until_next']} 天
**阶段特征：** {ci['phase_desc']}

### 当前周期时间线

| 阶段 | 进度 | 时间窗口 | 状态 |
|------|------|---------|------|"""

        phases = get_phase_date_ranges(ci)
        current_progress = ci["progress_pct"]
        for p in phases:
            s = p["start_date"].strftime("%Y-%m-%d")
            e = p["end_date"].strftime("%Y-%m-%d")
            pct = f"{p['start_pct']*100:.0f}-{p['end_pct']*100:.0f}%"
            if p["is_current"]:
                marker = "← **当前**"
            elif p["end_pct"] <= current_progress:
                marker = "已过"
            else:
                marker = "待进入"
            report += f"\n| {p['phase_cn']} | {pct} | {s} ~ {e} | {marker} |"

        # 历史同进度/同阶段对比
        btc_price_hist = load_btc_price_history()
        current_btc_price = None
        if not btc_price_hist.empty:
            current_btc_price = btc_price_hist["price_usd"].iloc[-1]
        else:
            from src.dashboard.btc_cycle import load_btc_monthly_history
            monthly = load_btc_monthly_history()
            if not monthly.empty:
                current_btc_price = monthly["price_usd"].iloc[-1]

        dev_snapshot = None
        current_dev_commits = None
        current_tvl_b = None
        if not scores.empty:
            total_commits = scores["commits_4w"].sum()
            active_chains = int((scores["commits_4w"] > 0).sum())
            avg_commits = scores["commits_4w"].mean()
            dev_snapshot = {
                "total_commits_4w": int(total_commits),
                "active_chains": active_chains,
                "avg_commits_per_chain": avg_commits,
            }
            current_dev_commits = total_commits
        latest_ts2 = tvl_hist["ts"].max()
        latest_tvl2 = tvl_hist[tvl_hist["ts"] == latest_ts2]
        current_tvl_b = latest_tvl2["tvl_b"].sum() if not latest_tvl2.empty else None

        if current_btc_price:
            comparison = get_current_vs_history(current_btc_price, ci)

            report += f"""

### 历史同期对比

**当前价格：** ${comparison['current_price']:,.0f}（减半价 ${comparison['halving_price']:,.0f}）
**减半至今涨幅：** {comparison['current_return_from_halving']:+.1f}%（{comparison['current_multiple']:.2f}x）
"""
            if comparison["historical_same_progress"]:
                report += f"\n**历史同进度（{progress_str}）表现：**\n\n"
                report += "| 周期 | 同进度时价格 | 减半至该点涨幅 |\n"
                report += "|------|------------|---------------|\n"
                for h in comparison["historical_same_progress"]:
                    report += f"| 第{h['cycle']}轮 | ${h['price']:,.0f} | {h['return_from_halving_pct']:+.1f}% |\n"
                report += f"| **第4轮（当前）** | **${comparison['current_price']:,.0f}** | **{comparison['current_return_from_halving']:+.1f}%** |\n"

            if comparison["historical_same_phase"]:
                report += f"\n**历史同阶段（{ci['phase_cn']}）收益率：**\n\n"
                report += "| 周期 | 时间区间 | 入场价 | 出场价 | 区间收益 |\n"
                report += "|------|---------|-------|-------|--------|\n"
                for h in comparison["historical_same_phase"]:
                    date_range = h.get("date_range", "")
                    report += f"| 第{h['cycle']}轮 | {date_range} | ${h['entry_price']:,.0f} | ${h['exit_price']:,.0f} | {h['return_pct']:+.1f}% |\n"
                if comparison["avg_phase_return"] is not None:
                    report += f"\n历史同阶段**平均收益率：{comparison['avg_phase_return']:+.1f}%**\n"

        # 开发活跃度评估
        if dev_snapshot:
            avg_commits = dev_snapshot["avg_commits_per_chain"]
            if avg_commits > 200:
                dev_level, dev_color = "极高", "🟢"
            elif avg_commits > 100:
                dev_level, dev_color = "高", "🟢"
            elif avg_commits > 50:
                dev_level, dev_color = "中等", "🟡"
            elif avg_commits > 20:
                dev_level, dev_color = "低", "🟠"
            else:
                dev_level, dev_color = "极低", "🔴"

            report += f"""
### 开发活跃度评估

{dev_color} **水平：{dev_level}** — 监控链4周总提交 **{dev_snapshot['total_commits_4w']}** 次，活跃 **{dev_snapshot['active_chains']}**/8 条，均值 **{avg_commits:.0f}** 次/4周
"""
        # 权重调整
        report += f"""
### 信号权重调整

当前阶段（{ci['phase_cn']}）权重：TVL动量 **{weights['tvl_weight']*100:.1f}%** | 开发活跃度 **{weights['dev_weight']*100:.1f}%** | 资本效率 **{weights['efficiency_weight']*100:.1f}%**（基准 40/30/30）
"""

    # ── 第五章：周期定量分析（仅在有周期数据时） ──
    if cycle_info is not None and current_btc_price:
        sec += 1
        quant_analysis = analyze_current_phase_quantitatively(
            cycle_info,
            current_dev_commits=current_dev_commits,
            current_tvl_b=current_tvl_b,
        )
        quant_text = format_quantitative_analysis(
            quant_analysis, cycle_info,
            current_dev_commits=current_dev_commits,
            current_tvl_b=current_tvl_b,
        )
        report += f"""
---

## {_cn(sec)}、周期定量分析

{quant_text}
"""

    # ── 第六章：策略建议 ──
    sec += 1
    report += f"""
---

## {_cn(sec)}、策略建议
"""
    if cycle_info is not None:
        advice = generate_cycle_phase_advice(cycle_info)
        if advice:
            report += f"\n{advice}\n"

    report += """
**日常使用：**
1. 每周追踪各链象限迁移方向
2. **价值洼地（🔵）**：重点追踪 TVL 是否在 4~8 周内跟进
3. **资本驱动（🟡）**：短期可交易，需设止损；等待开发活动确认
4. 本报告不构成投资建议，仅作为策略辅助信号参考

---
*数据来源：GitHub Commits List API、DeFiLlama、CoinGecko、Electric Capital | 框架：信息论 + BTC 四年周期 + Dev/TVL 定量验证*
"""

    return report


def _cn(n: int) -> str:
    """数字转中文序号"""
    return {1: "一", 2: "二", 3: "三", 4: "四", 5: "五",
            6: "六", 7: "七", 8: "八", 9: "九", 10: "十"}.get(n, str(n))


# ── 导出入口 ──────────────────────────────────────────────────

def run_analysis():
    gh_hist  = load_github_history()
    tvl_hist = load_tvl_history()
    pro_hist = load_protocol_history()
    btc_hist = load_btc_price_history()

    gh_snap  = get_latest_snapshot(gh_hist,  "repo_name")
    tvl_snap = get_latest_snapshot(tvl_hist, "chain")

    gh_hist  = calc_weekly_delta(gh_hist,  "commits_4w", "repo_name")
    tvl_hist = calc_weekly_delta(tvl_hist, "tvl_b",      "chain")

    # 移动平均 & 趋势方向
    tvl_hist = calc_moving_averages(tvl_hist, "tvl_b", "chain", [4, 12])
    gh_hist  = calc_moving_averages(gh_hist, "commits_4w", "repo_name", [4, 12])
    tvl_hist = detect_trend_direction(tvl_hist, "tvl_b", "chain")
    gh_hist  = detect_trend_direction(gh_hist, "commits_4w", "repo_name")

    # BTC 减半周期
    from src.dashboard.btc_cycle import get_current_cycle_info
    cycle_info = get_current_cycle_info()

    scores   = compute_opportunity_scores(gh_snap, tvl_snap, cycle_info=cycle_info)
    report   = generate_text_report(scores, tvl_hist, gh_hist, cycle_info=cycle_info)

    return {
        "gh_hist":  gh_hist,
        "tvl_hist": tvl_hist,
        "pro_hist": pro_hist,
        "btc_hist": btc_hist,
        "gh_snap":  gh_snap,
        "tvl_snap": tvl_snap,
        "scores":   scores,
        "report":   report,
        "cycle_info": cycle_info,
    }


if __name__ == "__main__":
    data = run_analysis()
    print(data["report"])
    print("\n=== 机会评分 ===")
    print(data["scores"][["name","opportunity_score","quadrant","change_7d","commits_4w"]].to_string(index=False))
