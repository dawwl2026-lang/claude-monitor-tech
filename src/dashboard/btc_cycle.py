"""
BTC 减半周期计算引擎
基于历史减半日期，计算当前周期阶段，并输出评分权重调整系数
包含完整 4 轮历史周期数据，供跨周期对比分析

周期阶段（6 阶段，基于 3 轮完整周期的实际价格峰值/谷底位置校准）:
  历史规律：峰值平均 ~34%，谷底平均 ~65%
    Cycle 2: peak 28%, trough 60%
    Cycle 3: peak 39%, trough 67%
    Cycle 4: peak 37%, trough 67%

  0-14%:   减半蓄力   (Post-Halving Buildup)
  14-36%:  主升浪     (Main Bull Run)
  36-55%:  冲顶回落   (Distribution & Correction)
  55-70%:  深熊筑底   (Bear Market Bottom)
  70-88%:  复苏积累   (Recovery & Accumulation)
  88-100%: 减半预热   (Pre-Halving Rally)
"""

import json
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

# ── 会话级校准缓存（每个进程只请求一次 API）──
_calibrated_btc_cache = None
_calibrated_btc_log = None
_calibrated_tvl_cache = None
_calibrated_tvl_log = None
_calibrated_dev_cache = None
_calibrated_dev_log = None


# 历史减半日期（UTC）
HALVING_DATES = [
    datetime(2012, 11, 28, tzinfo=timezone.utc),
    datetime(2016, 7, 9, tzinfo=timezone.utc),
    datetime(2020, 5, 11, tzinfo=timezone.utc),
    datetime(2024, 4, 20, tzinfo=timezone.utc),
]

# 预估下次减半（基于 ~210,000 blocks，平均间隔 ~1,400 天）
ESTIMATED_NEXT_HALVING = datetime(2028, 4, 15, tzinfo=timezone.utc)

# 周期阶段定义：(起始%, 结束%, 名称, 中文名, 描述)
# 基于 Cycle 2/3/4 实际价格数据校准：峰值平均 ~34%，谷底平均 ~65%
CYCLE_PHASES = [
    (0.00, 0.14, "Post-Halving Buildup", "减半蓄力",
     "减半后供应冲击尚未传导，市场蓄力阶段，历史收益中性偏多"),
    (0.14, 0.36, "Main Bull Run", "主升浪",
     "供应冲击兑现，价格加速上涨，历史上每轮最大涨幅集中于此（Cycle3 +1355%，Cycle4 +211%）"),
    (0.36, 0.55, "Distribution & Correction", "冲顶回落",
     "峰值区域，聪明钱分配，价格剧烈回调，历史平均回撤 -50% 以上"),
    (0.55, 0.70, "Bear Market Bottom", "深熊筑底",
     "市场出清与投降，历史谷底集中在 60-67%，坚持开发的项目最有潜力"),
    (0.70, 0.88, "Recovery & Accumulation", "复苏积累",
     "逐步复苏，聪明钱重新建仓，开发活跃度是核心筛选信号"),
    (0.88, 1.00, "Pre-Halving Rally", "减半预热",
     "下次减半预期推动上涨，Cycle4 因 ETF 叠加涨幅达 107%"),
]

# 各阶段对评分三因子的权重调整乘数
# 逻辑：牛市重视资金流（TVL），熊市/底部重视开发（逆向信号），效率在底部最有区分度
PHASE_WEIGHT_ADJUSTMENTS = {
    "Post-Halving Buildup":      {"dev_mult": 1.3, "tvl_mult": 0.8, "efficiency_mult": 1.2},
    "Main Bull Run":             {"dev_mult": 1.0, "tvl_mult": 1.3, "efficiency_mult": 0.9},
    "Distribution & Correction": {"dev_mult": 0.8, "tvl_mult": 1.2, "efficiency_mult": 0.7},
    "Bear Market Bottom":        {"dev_mult": 1.4, "tvl_mult": 0.6, "efficiency_mult": 1.5},
    "Recovery & Accumulation":   {"dev_mult": 1.3, "tvl_mult": 0.9, "efficiency_mult": 1.3},
    "Pre-Halving Rally":         {"dev_mult": 1.1, "tvl_mult": 1.1, "efficiency_mult": 1.0},
}


def get_current_cycle_info(as_of: datetime = None) -> dict:
    """
    计算当前所处的 BTC 减半周期信息

    Returns:
        {
            "cycle_number": int,          # 第几轮周期（从1开始）
            "last_halving": datetime,
            "next_halving": datetime,
            "days_since_halving": int,
            "days_until_next": int,
            "cycle_length_est": int,      # 预估周期总天数
            "progress_pct": float,        # 0.0 - 1.0
            "phase_en": str,              # 英文阶段名
            "phase_cn": str,              # 中文阶段名
            "phase_desc": str,            # 阶段描述
            "weight_adjustments": dict,   # 评分权重调整系数
        }
    """
    if as_of is None:
        as_of = datetime.now(timezone.utc)
    elif as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)

    # 确定当前所在周期
    last_halving = None
    next_halving = None
    cycle_number = 0

    for i, hd in enumerate(HALVING_DATES):
        if as_of >= hd:
            last_halving = hd
            cycle_number = i + 1

    if last_halving is None:
        # 在第一次减半之前
        last_halving = HALVING_DATES[0]
        next_halving = HALVING_DATES[0]
        cycle_number = 0
    elif cycle_number < len(HALVING_DATES):
        next_halving = HALVING_DATES[cycle_number]
    else:
        next_halving = ESTIMATED_NEXT_HALVING

    days_since = (as_of - last_halving).days
    days_until = (next_halving - as_of).days
    cycle_length = (next_halving - last_halving).days

    # 计算进度百分比
    progress = days_since / cycle_length if cycle_length > 0 else 0.0
    progress = max(0.0, min(1.0, progress))

    # 确定阶段
    phase_en = CYCLE_PHASES[-1][2]  # 默认最后一个阶段
    phase_cn = CYCLE_PHASES[-1][3]
    phase_desc = CYCLE_PHASES[-1][4]

    for start, end, en, cn, desc in CYCLE_PHASES:
        if start <= progress < end:
            phase_en = en
            phase_cn = cn
            phase_desc = desc
            break

    weight_adj = PHASE_WEIGHT_ADJUSTMENTS.get(phase_en, {
        "dev_mult": 1.0, "tvl_mult": 1.0, "efficiency_mult": 1.0,
    })

    return {
        "cycle_number": cycle_number,
        "last_halving": last_halving,
        "next_halving": next_halving,
        "days_since_halving": days_since,
        "days_until_next": max(0, days_until),
        "cycle_length_est": cycle_length,
        "progress_pct": round(progress, 4),
        "phase_en": phase_en,
        "phase_cn": phase_cn,
        "phase_desc": phase_desc,
        "weight_adjustments": weight_adj,
    }


def get_phase_date_ranges(cycle_info: dict) -> list[dict]:
    """
    计算指定周期中每个阶段的起止日期。
    返回 [{phase_en, phase_cn, start_date, end_date, is_current}, ...]
    """
    from datetime import timedelta
    halving = cycle_info["last_halving"]
    cycle_len = cycle_info["cycle_length_est"]
    progress = cycle_info["progress_pct"]
    result = []
    for start_pct, end_pct, en, cn, desc in CYCLE_PHASES:
        d_start = halving + timedelta(days=int(cycle_len * start_pct))
        d_end = halving + timedelta(days=int(cycle_len * end_pct))
        is_current = (start_pct <= progress < end_pct)
        result.append({
            "phase_en": en, "phase_cn": cn, "desc": desc,
            "start_date": d_start, "end_date": d_end,
            "start_pct": start_pct, "end_pct": end_pct,
            "is_current": is_current,
        })
    return result


def get_cycle_phase_at(date: datetime) -> str:
    """返回指定日期的周期阶段英文名"""
    info = get_current_cycle_info(as_of=date)
    return info["phase_en"]


def get_phase_weight_adjustments(phase_en: str) -> dict:
    """根据阶段名返回权重调整系数"""
    return PHASE_WEIGHT_ADJUSTMENTS.get(phase_en, {
        "dev_mult": 1.0, "tvl_mult": 1.0, "efficiency_mult": 1.0,
    })


def get_adjusted_weights(cycle_info: dict,
                         base_tvl: float = 0.40,
                         base_dev: float = 0.30,
                         base_eff: float = 0.30) -> dict:
    """
    根据周期阶段调整评分权重，并归一化到总和为 1.0

    Returns:
        {"tvl_weight": float, "dev_weight": float, "efficiency_weight": float}
    """
    adj = cycle_info["weight_adjustments"]

    raw_tvl = base_tvl * adj["tvl_mult"]
    raw_dev = base_dev * adj["dev_mult"]
    raw_eff = base_eff * adj["efficiency_mult"]

    total = raw_tvl + raw_dev + raw_eff

    return {
        "tvl_weight": round(raw_tvl / total, 4),
        "dev_weight": round(raw_dev / total, 4),
        "efficiency_weight": round(raw_eff / total, 4),
    }


def format_cycle_summary(cycle_info: dict) -> str:
    """生成周期摘要的中文文本"""
    ci = cycle_info
    progress_str = f"{ci['progress_pct'] * 100:.1f}%"
    weights = get_adjusted_weights(ci)
    phases = get_phase_date_ranges(ci)

    text = (
        f"**当前周期：** 第{ci['cycle_number']}轮（{ci['last_halving'].strftime('%Y.%m.%d')} 减半后）\n"
        f"**周期进度：** {progress_str}（{ci['phase_cn']}阶段）\n"
        f"**距上次减半：** {ci['days_since_halving']} 天\n"
        f"**距下次减半：** ~{ci['days_until_next']} 天\n"
        f"**阶段特征：** {ci['phase_desc']}\n"
        f"\n"
        f"**当前周期各阶段时间窗口：**\n\n"
        f"| 阶段 | 进度 | 时间窗口 | 状态 |\n"
        f"|------|------|---------|------|\n"
    )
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
        text += f"| {p['phase_cn']} | {pct} | {s} ~ {e} | {marker} |\n"
    text += (
        f"\n"
        f"**周期阶段对信号权重的影响：**\n"
        f"- TVL 动量权重: {weights['tvl_weight']*100:.1f}%（基准 40%）\n"
        f"- 开发活跃度权重: {weights['dev_weight']*100:.1f}%（基准 30%）\n"
        f"- 资本效率权重: {weights['efficiency_weight']*100:.1f}%（基准 30%）\n"
    )
    return text


# ── 历史周期数据（月度 BTC 收盘价，公开历史事实） ───────────────
# 用于跨周期对比，覆盖全部 4 轮减半周期
# 数据来源：公开市场历史数据，每月首日收盘价（USD）

BTC_MONTHLY_HISTORY = [
    # 第1轮周期：2012.11 减半 → 2016.07 减半
    ("2012-11-01", 10.9), ("2012-12-01", 13.5),
    ("2013-01-01", 13.3), ("2013-02-01", 20.4), ("2013-03-01", 34.6),
    ("2013-04-01", 93.6), ("2013-05-01", 139), ("2013-06-01", 128),
    ("2013-07-01", 97), ("2013-08-01", 107), ("2013-09-01", 135),
    ("2013-10-01", 140), ("2013-11-01", 204), ("2013-12-01", 1151),
    ("2014-01-01", 770), ("2014-02-01", 820), ("2014-03-01", 560),
    ("2014-04-01", 450), ("2014-05-01", 447), ("2014-06-01", 628),
    ("2014-07-01", 640), ("2014-08-01", 586), ("2014-09-01", 480),
    ("2014-10-01", 380), ("2014-11-01", 325), ("2014-12-01", 379),
    ("2015-01-01", 314), ("2015-02-01", 217), ("2015-03-01", 254),
    ("2015-04-01", 244), ("2015-05-01", 236), ("2015-06-01", 225),
    ("2015-07-01", 257), ("2015-08-01", 284), ("2015-09-01", 230),
    ("2015-10-01", 237), ("2015-11-01", 327), ("2015-12-01", 378),
    ("2016-01-01", 430), ("2016-02-01", 372), ("2016-03-01", 420),
    ("2016-04-01", 416), ("2016-05-01", 449), ("2016-06-01", 536),
    # 第2轮周期：2016.07 减半 → 2020.05 减半
    ("2016-07-01", 669), ("2016-08-01", 627), ("2016-09-01", 571),
    ("2016-10-01", 610), ("2016-11-01", 699), ("2016-12-01", 755),
    ("2017-01-01", 963), ("2017-02-01", 970), ("2017-03-01", 1190),
    ("2017-04-01", 1079), ("2017-05-01", 1348), ("2017-06-01", 2470),
    ("2017-07-01", 2505), ("2017-08-01", 2863), ("2017-09-01", 4743),
    ("2017-10-01", 4339), ("2017-11-01", 6468), ("2017-12-01", 10975),
    ("2018-01-01", 14112), ("2018-02-01", 10221), ("2018-03-01", 10345),
    ("2018-04-01", 6926), ("2018-05-01", 9073), ("2018-06-01", 7487),
    ("2018-07-01", 6394), ("2018-08-01", 7744), ("2018-09-01", 7012),
    ("2018-10-01", 6601), ("2018-11-01", 6327), ("2018-12-01", 3986),
    ("2019-01-01", 3693), ("2019-02-01", 3415), ("2019-03-01", 3787),
    ("2019-04-01", 4105), ("2019-05-01", 5269), ("2019-06-01", 8545),
    ("2019-07-01", 10783), ("2019-08-01", 10075), ("2019-09-01", 9596),
    ("2019-10-01", 8299), ("2019-11-01", 9172), ("2019-12-01", 7550),
    ("2020-01-01", 7194), ("2020-02-01", 9350), ("2020-03-01", 8522),
    ("2020-04-01", 6438),
    # 第3轮周期：2020.05 减半 → 2024.04 减半
    ("2020-05-01", 8672), ("2020-06-01", 9458), ("2020-07-01", 9138),
    ("2020-08-01", 11322), ("2020-09-01", 11635), ("2020-10-01", 10769),
    ("2020-11-01", 13737), ("2020-12-01", 19695),
    ("2021-01-01", 29022), ("2021-02-01", 33092), ("2021-03-01", 45137),
    ("2021-04-01", 58773), ("2021-05-01", 57684), ("2021-06-01", 37266),
    ("2021-07-01", 35040), ("2021-08-01", 39862), ("2021-09-01", 47099),
    ("2021-10-01", 43790), ("2021-11-01", 61318), ("2021-12-01", 57005),
    ("2022-01-01", 46216), ("2022-02-01", 38448), ("2022-03-01", 43193),
    ("2022-04-01", 45538), ("2022-05-01", 38471), ("2022-06-01", 31785),
    ("2022-07-01", 19947), ("2022-08-01", 23294), ("2022-09-01", 20050),
    ("2022-10-01", 19423), ("2022-11-01", 20481), ("2022-12-01", 17168),
    ("2023-01-01", 16530), ("2023-02-01", 23147), ("2023-03-01", 23130),
    ("2023-04-01", 28475), ("2023-05-01", 29233), ("2023-06-01", 27220),
    ("2023-07-01", 30447), ("2023-08-01", 29233), ("2023-09-01", 25927),
    ("2023-10-01", 27000), ("2023-11-01", 34502), ("2023-12-01", 37718),
    ("2024-01-01", 42283), ("2024-02-01", 42579), ("2024-03-01", 61160),
    ("2024-04-01", 71290),
    # 第4轮周期（当前）：2024.04 减半 →
    ("2024-05-01", 60652), ("2024-06-01", 67473), ("2024-07-01", 62729),
    ("2024-08-01", 64623), ("2024-09-01", 59073), ("2024-10-01", 63329),
    ("2024-11-01", 69400), ("2024-12-01", 96405),
    ("2025-01-01", 93429), ("2025-02-01", 101352), ("2025-03-01", 84356),
]


def _load_btc_raw() -> pd.DataFrame:
    """加载硬编码的 BTC 月度历史数据（原始未校准），过滤掉未来日期"""
    df = pd.DataFrame(BTC_MONTHLY_HISTORY, columns=["ts", "price_usd"])
    df["ts"] = pd.to_datetime(df["ts"])
    df = df[df["ts"] <= pd.Timestamp.now()]  # data is UTC-semantic, tz-naive
    return df


def load_btc_monthly_history() -> pd.DataFrame:
    """
    加载 BTC 月度历史数据 — 自动校准版。
    优先使用 Binance API 校准全量历史数据（2017-08起），API 不可用时回退硬编码。
    会话内缓存，只请求一次 API。
    """
    global _calibrated_btc_cache, _calibrated_btc_log
    if _calibrated_btc_cache is not None:
        return _calibrated_btc_cache.copy()
    try:
        df, log = calibrate_btc_with_binance()
        _calibrated_btc_cache = df
        _calibrated_btc_log = log
        if log:
            print(f"  [btc_cycle] BTC 自动校准完成: {len(log)} 处修正")
        return df.copy()
    except Exception:
        return _load_btc_raw()


def calibrate_btc_with_binance() -> pd.DataFrame:
    """
    用 Binance 月K线开盘价校准硬编码 BTC 数据。
    策略：硬编码为兜底，Binance 可用时覆盖全量历史。
    Binance BTCUSDT 月K线从 2017-08 起可用（limit=1000 足够覆盖）。
    返回校准后的 DataFrame 以及校准日志。
    """
    import requests

    df = _load_btc_raw()
    calibration_log = []

    try:
        # Binance 月K线一次最多 1000 根，足够覆盖全部历史（~104 根）
        url = (
            "https://api.binance.com/api/v3/klines"
            "?symbol=BTCUSDT&interval=1M&limit=1000"
        )
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        klines = r.json()
    except Exception:
        # requests 失败时回退到 curl（代理兼容性更好）
        try:
            import subprocess as _sp
            result = _sp.run(["curl", "-s", "--connect-timeout", "15", url],
                             capture_output=True, text=True, timeout=20)
            if result.returncode == 0 and result.stdout.strip():
                klines = json.loads(result.stdout)
            else:
                raise RuntimeError(f"curl exit {result.returncode}")
        except Exception as e:
            calibration_log.append(f"Binance API 不可用({e})，使用硬编码数据")
            return df, calibration_log

    # 构建 Binance 月度价格映射: {月份第一天 -> 开盘价}
    bn_prices = {}
    for k in klines:
        open_time_ms = k[0]
        open_price = float(k[1])
        dt = pd.Timestamp(open_time_ms, unit="ms", tz="UTC").tz_localize(None)
        month_key = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        bn_prices[month_key] = open_price

    # 用 Binance 数据覆盖全量硬编码
    existing_months = set()
    for idx in df.index:
        ts = df.at[idx, "ts"]
        month_key = ts.replace(day=1)
        existing_months.add(month_key)
        if month_key in bn_prices:
            old_price = df.at[idx, "price_usd"]
            new_price = bn_prices[month_key]
            diff_pct = abs(old_price - new_price) / new_price * 100 if new_price > 0 else 0
            if diff_pct > 2:  # 偏差 >2% 才校准
                df.at[idx, "price_usd"] = round(new_price, 0)
                calibration_log.append(
                    f"{ts.strftime('%Y-%m')}: ${old_price:,.0f} → ${new_price:,.0f} (偏差 {diff_pct:.1f}%)"
                )

    # 追加硬编码中没有的新月份（API 有但硬编码未覆盖的）
    now = pd.Timestamp.now()
    new_rows = []
    for month_key, price in sorted(bn_prices.items()):
        if month_key not in existing_months and month_key <= now:
            new_rows.append({"ts": month_key, "price_usd": round(price, 0)})
            calibration_log.append(
                f"{month_key.strftime('%Y-%m')}: 新增 ${price:,.0f}（来自 Binance）"
            )
    if new_rows:
        df = pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
        df = df.sort_values("ts").reset_index(drop=True)

    return df, calibration_log


def calibrate_tvl_with_defillama() -> tuple:
    """
    用 DeFiLlama 历史 TVL API 校准硬编码 TVL 数据。
    返回 (校准后 DataFrame, 校准日志)。
    """
    import requests

    df = _load_tvl_raw()
    calibration_log = []

    try:
        url = "https://api.llama.fi/v2/historicalChainTvl"
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        api_data = r.json()  # [{date: unix_ts, tvl: float}, ...]
    except Exception:
        try:
            import subprocess as _sp
            url = "https://api.llama.fi/v2/historicalChainTvl"
            result = _sp.run(["curl", "-s", "--connect-timeout", "20", url],
                             capture_output=True, text=True, timeout=25)
            if result.returncode == 0 and result.stdout.strip():
                api_data = json.loads(result.stdout)
            else:
                raise RuntimeError(f"curl exit {result.returncode}")
        except Exception as e:
            calibration_log.append(f"DeFiLlama API 不可用({e})，使用硬编码数据")
            return df, calibration_log

    if not isinstance(api_data, list) or len(api_data) == 0:
        return df, calibration_log

    # 构建 API 月度映射：取月内所有数据点的均值（比单日值更有代表性）
    from datetime import datetime
    from collections import defaultdict
    monthly_values = defaultdict(list)
    for point in api_data:
        dt = datetime.fromtimestamp(point["date"], tz=timezone.utc)
        month_key = pd.Timestamp(dt.year, dt.month, 1)
        monthly_values[month_key].append(point["tvl"])

    api_monthly = {}
    for month_key, values in monthly_values.items():
        api_monthly[month_key] = sum(values) / len(values)

    # 校准全量历史数据
    existing_months = set()
    for idx in df.index:
        ts = df.at[idx, "ts"]
        month_key = ts.replace(day=1)
        existing_months.add(month_key)
        if month_key in api_monthly:
            old_tvl = df.at[idx, "tvl_billion"]
            new_tvl = round(api_monthly[month_key] / 1e9, 2)
            diff_pct = abs(old_tvl - new_tvl) / new_tvl * 100 if new_tvl > 0 else 0
            if diff_pct > 5:  # 偏差 >5% 才校准
                df.at[idx, "tvl_billion"] = new_tvl
                calibration_log.append(
                    f"{ts.strftime('%Y-%m')}: ${old_tvl:.1f}B → ${new_tvl:.1f}B (偏差 {diff_pct:.1f}%)"
                )

    # 追加硬编码中没有的新月份
    now = pd.Timestamp.now()
    new_rows = []
    for month_key, tvl_raw in sorted(api_monthly.items()):
        if month_key not in existing_months and month_key <= now:
            new_tvl = round(tvl_raw / 1e9, 2)
            new_rows.append({"ts": month_key, "tvl_billion": new_tvl})
            calibration_log.append(
                f"{month_key.strftime('%Y-%m')}: 新增 ${new_tvl:.1f}B（来自 DeFiLlama）"
            )
    if new_rows:
        df = pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
        df = df.sort_values("ts").reset_index(drop=True)

    return df, calibration_log


def get_full_btc_history(realtime_df: pd.DataFrame = None) -> pd.DataFrame:
    """
    合并历史月线数据 + 实时日线数据（如有），返回完整 BTC 价格序列。
    实时数据覆盖最近 365 天（CoinGecko），历史数据覆盖 2012-至今月度。
    去重时优先保留实时数据（精度更高）。
    """
    hist = load_btc_monthly_history()

    if realtime_df is not None and not realtime_df.empty:
        rt = realtime_df[["ts", "price_usd"]].copy()
        # 实时数据的起始日期
        rt_start = rt["ts"].min()
        # 仅保留历史数据中早于实时数据起始日的部分
        hist = hist[hist["ts"] < rt_start]
        combined = pd.concat([hist, rt], ignore_index=True)
    else:
        combined = hist

    combined = combined.sort_values("ts").reset_index(drop=True)
    return combined


# ── 历史周期统计 ──────────────────────────────────────────────

# 每轮周期的关键里程碑数据（公开历史事实）
CYCLE_MILESTONES = {
    1: {
        "halving_date": "2012-11-28",
        "halving_price": 12.4,
        "cycle_peak_price": 1151,
        "cycle_peak_date": "2013-12-04",
        "cycle_bottom_price": 152,
        "cycle_bottom_date": "2015-01-14",
        "peak_multiple": 93,       # 从减半到顶的倍数
        "bottom_drawdown": -87,    # 从顶部到底部回撤%
        "days_to_peak": 371,
        "days_to_bottom": 778,
        "notes": "首轮减半，BTC 从 $12 涨至 $1,151，93 倍涨幅",
    },
    2: {
        "halving_date": "2016-07-09",
        "halving_price": 650,
        "cycle_peak_price": 19783,
        "cycle_peak_date": "2017-12-17",
        "cycle_bottom_price": 3122,
        "cycle_bottom_date": "2018-12-15",
        "peak_multiple": 30,
        "bottom_drawdown": -84,
        "days_to_peak": 526,
        "days_to_bottom": 889,
        "notes": "ICO 泡沫周期，BTC 从 $650 涨至 $19,783，30 倍涨幅",
    },
    3: {
        "halving_date": "2020-05-11",
        "halving_price": 8572,
        "cycle_peak_price": 69045,
        "cycle_peak_date": "2021-11-10",
        "cycle_bottom_price": 15460,
        "cycle_bottom_date": "2022-11-21",
        "peak_multiple": 8.1,
        "bottom_drawdown": -78,
        "days_to_peak": 549,
        "days_to_bottom": 924,
        "notes": "DeFi/NFT 周期，BTC 从 $8,572 涨至 $69,045，8.1 倍涨幅",
    },
    4: {
        "halving_date": "2024-04-20",
        "halving_price": 63950,
        "cycle_peak_price": None,   # 尚未确定
        "cycle_peak_date": None,
        "cycle_bottom_price": None,
        "cycle_bottom_date": None,
        "peak_multiple": None,
        "bottom_drawdown": None,
        "days_to_peak": None,
        "days_to_bottom": None,
        "notes": "当前周期，减半后进行中",
    },
}


def get_historical_cycle_stats() -> list[dict]:
    """
    返回所有已完成周期的统计数据，用于跨周期对比。
    包含每个阶段的价格表现。
    """
    btc_hist = load_btc_monthly_history()
    results = []

    for cycle_num in range(1, len(HALVING_DATES) + 1):
        milestone = CYCLE_MILESTONES.get(cycle_num, {})
        halving = HALVING_DATES[cycle_num - 1]
        if cycle_num < len(HALVING_DATES):
            next_halving = HALVING_DATES[cycle_num]
        else:
            next_halving = ESTIMATED_NEXT_HALVING

        cycle_length = (next_halving - halving).days

        # 计算每个阶段的价格表现
        phase_stats = []
        for start_pct, end_pct, phase_en, phase_cn, desc in CYCLE_PHASES:
            start_date = halving + pd.Timedelta(days=int(cycle_length * start_pct))
            end_date = halving + pd.Timedelta(days=int(cycle_length * end_pct))

            # 从月度数据中找最接近的价格
            mask = (btc_hist["ts"] >= start_date.replace(tzinfo=None)) & \
                   (btc_hist["ts"] <= end_date.replace(tzinfo=None))
            phase_data = btc_hist[mask]

            if not phase_data.empty:
                entry_price = phase_data["price_usd"].iloc[0]
                exit_price = phase_data["price_usd"].iloc[-1]
                high_price = phase_data["price_usd"].max()
                low_price = phase_data["price_usd"].min()
                ret = (exit_price / entry_price - 1) * 100 if entry_price > 0 else 0
            else:
                entry_price = exit_price = high_price = low_price = ret = None

            phase_stats.append({
                "phase_en": phase_en,
                "phase_cn": phase_cn,
                "start_date": start_date.strftime("%Y-%m-%d"),
                "end_date": end_date.strftime("%Y-%m-%d"),
                "entry_price": entry_price,
                "exit_price": exit_price,
                "high": high_price,
                "low": low_price,
                "return_pct": round(ret, 1) if ret is not None else None,
            })

        results.append({
            "cycle_number": cycle_num,
            "milestone": milestone,
            "phase_stats": phase_stats,
            "cycle_length_days": cycle_length,
        })

    return results


def get_current_vs_history(current_price: float, cycle_info: dict) -> dict:
    """
    对比当前位置与历史同阶段表现。
    返回历史类比分析数据。
    """
    current_phase = cycle_info["phase_en"]
    progress = cycle_info["progress_pct"]
    halving_price = CYCLE_MILESTONES[4]["halving_price"]
    current_multiple = current_price / halving_price if halving_price else None

    # 收集历史同阶段数据
    history_stats = get_historical_cycle_stats()
    historical_comparisons = []

    for cycle in history_stats[:3]:  # 只看已完成的前3轮
        for ps in cycle["phase_stats"]:
            if ps["phase_en"] == current_phase and ps["return_pct"] is not None:
                historical_comparisons.append({
                    "cycle": cycle["cycle_number"],
                    "return_pct": ps["return_pct"],
                    "entry_price": ps["entry_price"],
                    "exit_price": ps["exit_price"],
                    "high": ps["high"],
                    "low": ps["low"],
                    "date_range": f"{ps['start_date'][:7]} ~ {ps['end_date'][:7]}",
                })

    # 历史同阶段平均收益
    avg_return = None
    if historical_comparisons:
        returns = [c["return_pct"] for c in historical_comparisons if c["return_pct"] is not None]
        avg_return = sum(returns) / len(returns) if returns else None

    # 当前周期从减半至今的涨幅
    current_return_from_halving = (current_price / halving_price - 1) * 100 if halving_price else None

    # 历史同进度（相同 progress_pct）的涨幅
    historical_at_same_progress = []
    btc_hist = load_btc_monthly_history()
    for i, halving in enumerate(HALVING_DATES[:3]):
        if i + 1 < len(HALVING_DATES):
            next_h = HALVING_DATES[i + 1]
        else:
            next_h = ESTIMATED_NEXT_HALVING
        cycle_len = (next_h - halving).days
        target_date = halving + pd.Timedelta(days=int(cycle_len * progress))
        target_naive = target_date.replace(tzinfo=None)

        # 找最近的数据点
        diffs = (btc_hist["ts"] - target_naive).abs()
        if not diffs.empty:
            idx = diffs.idxmin()
            price_at_progress = btc_hist.loc[idx, "price_usd"]
            hp = CYCLE_MILESTONES[i + 1]["halving_price"]
            if hp and hp > 0:
                ret = (price_at_progress / hp - 1) * 100
                historical_at_same_progress.append({
                    "cycle": i + 1,
                    "price": price_at_progress,
                    "return_from_halving_pct": round(ret, 1),
                })

    return {
        "current_price": current_price,
        "halving_price": halving_price,
        "current_multiple": round(current_multiple, 2) if current_multiple else None,
        "current_return_from_halving": round(current_return_from_halving, 1) if current_return_from_halving else None,
        "current_phase": current_phase,
        "historical_same_phase": historical_comparisons,
        "avg_phase_return": round(avg_return, 1) if avg_return else None,
        "historical_same_progress": historical_at_same_progress,
    }


def format_historical_comparison(comparison: dict, cycle_info: dict) -> str:
    """生成历史对比分析的中文报告文本"""
    c = comparison
    ci = cycle_info
    progress_str = f"{ci['progress_pct'] * 100:.1f}%"

    # 当前阶段时间窗口
    phases = get_phase_date_ranges(ci)
    current_phase_info = next((p for p in phases if p["is_current"]), None)
    phase_date_str = ""
    if current_phase_info:
        s = current_phase_info["start_date"].strftime("%Y-%m-%d")
        e = current_phase_info["end_date"].strftime("%Y-%m-%d")
        phase_date_str = f"（{s} ~ {e}）"

    text = f"""### 当前位置 vs 历史类比

**当前价格：** ${c['current_price']:,.0f}（减半价 ${c['halving_price']:,.0f}）
**减半至今涨幅：** {c['current_return_from_halving']:+.1f}%（{c['current_multiple']:.2f}x）
**当前阶段：** {ci['phase_cn']}（周期进度 {progress_str}）{phase_date_str}

"""

    # 历史同进度对比
    if c["historical_same_progress"]:
        text += "**历史同进度（{progress}）时的表现：**\n\n".format(progress=progress_str)
        text += "| 周期 | 同进度时价格 | 减半至该点涨幅 |\n"
        text += "|------|------------|---------------|\n"
        for h in c["historical_same_progress"]:
            text += f"| 第{h['cycle']}轮 | ${h['price']:,.0f} | {h['return_from_halving_pct']:+.1f}% |\n"
        text += f"| **第4轮（当前）** | **${c['current_price']:,.0f}** | **{c['current_return_from_halving']:+.1f}%** |\n"
        text += "\n"

    # 历史同阶段收益（附带日期区间）
    if c["historical_same_phase"]:
        text += f"**历史同阶段（{ci['phase_cn']}）的收益率：**\n\n"
        text += "| 周期 | 阶段时间区间 | 入场价 | 出场价 | 区间收益 |\n"
        text += "|------|-----------|-------|-------|--------|\n"
        for h in c["historical_same_phase"]:
            date_range = h.get("date_range", "")
            text += f"| 第{h['cycle']}轮 | {date_range} | ${h['entry_price']:,.0f} | ${h['exit_price']:,.0f} | {h['return_pct']:+.1f}% |\n"
        if c["avg_phase_return"] is not None:
            text += f"\n历史同阶段**平均收益率：{c['avg_phase_return']:+.1f}%**\n"

    return text


def generate_cycle_phase_advice(cycle_info: dict) -> str:
    """根据当前周期阶段返回策略建议文本"""
    phase_advice = {
        "Post-Halving Buildup": (
            "**当前阶段策略：** 减半蓄力，供应冲击尚未完全传导。\n"
            "- 重点关注**开发活跃度持续上升**的链，这是最早的先导信号\n"
            "- 市场尚在消化减半影响，价格波动较小，适合研究与布局\n"
            "- 历史上此阶段的定投策略表现最佳"
        ),
        "Main Bull Run": (
            "**当前阶段策略：** 主升浪，历史每轮最大涨幅集中于此。\n"
            "- TVL 和价格强势共振，关注**动量延续性**\n"
            "- 「强势增长」象限的链最可能继续领涨\n"
            "- 开始规划获利了结，历史峰值平均在周期 34% 处"
        ),
        "Distribution & Correction": (
            "**当前阶段策略：** ⚠️ 冲顶回落，历史每轮平均回撤超 -50%。\n"
            "- **极度警惕**：Cycle2 回撤-81%，Cycle3 回撤-76%，Cycle4 回撤-67%\n"
            "- 逐步减仓锁定利润，保持现金储备\n"
            "- 距离历史平均谷底(~65%)还有较长时间，保持耐心"
        ),
        "Bear Market Bottom": (
            "**当前阶段策略：** 深熊筑底，历史谷底集中在 60-67%。\n"
            "- 还在坚持开发的项目拥有**最强的逆向信号**\n"
            "- 此阶段是识别下一轮周期赢家的最佳时机\n"
            "- 逢低布局，为复苏积累阶段做准备"
        ),
        "Recovery & Accumulation": (
            "**当前阶段策略：** 复苏积累，市场从底部逐步复苏。\n"
            "- 持续开发的项目是**存活信号**，开发活跃度是核心筛选指标\n"
            "- 「价值洼地」象限的链是最佳标的\n"
            "- 逐步加仓，历史上此阶段年化收益可观"
        ),
        "Pre-Halving Rally": (
            "**当前阶段策略：** 减半预热，下次减半预期推动上涨。\n"
            "- 市场开始为下一次减半定价，Cycle4 因 ETF 叠加涨幅达 107%\n"
            "- 开发与资金信号权重均衡，两者共同验证趋势\n"
            "- 适度参与上涨，注意减半后可能出现短期回调"
        ),
    }
    return phase_advice.get(cycle_info["phase_en"], "")


def generate_cycle_research_report(cycle_info: dict, comparison: dict,
                                   dev_snapshot: dict = None) -> str:
    """
    生成完整的周期研究结论与建议。

    参数:
        cycle_info: 当前周期信息
        comparison: 历史对比数据
        dev_snapshot: 当前开发活跃度快照 {"total_commits": int, "active_chains": int, ...}
    """
    ci = cycle_info
    c = comparison
    phase = ci["phase_en"]
    weights = get_adjusted_weights(ci)

    # 阶段特定建议
    phase_advice = {
        "Post-Halving Buildup": (
            "**策略建议：** 减半蓄力阶段，供应冲击尚未完全传导。\n"
            "- 重点关注**开发活跃度持续上升**的链，这是最早的先导信号\n"
            "- 市场尚在消化减半影响，价格波动较小，适合研究与布局\n"
            "- 历史上此阶段的定投策略表现最佳，为主升浪做准备"
        ),
        "Main Bull Run": (
            "**策略建议：** 主升浪阶段，价格加速上涨，历史每轮最大涨幅集中于此。\n"
            "- TVL 和价格强势共振，关注**动量延续性**\n"
            "- 「强势增长」象限的链最可能继续领涨\n"
            "- 开始规划获利了结策略，历史峰值平均在周期 34% 处\n"
            "- 越接近 36% 进度，越需要警惕冲顶回落风险"
        ),
        "Distribution & Correction": (
            "**策略建议：** ⚠️ 冲顶回落阶段，历史上每轮平均回撤超 -50%。\n"
            "- **极度警惕**：Cycle2 回撤-81%，Cycle3 回撤-76%，Cycle4 回撤-67%\n"
            "- 聪明钱在此阶段完成分配，不要抄底太早\n"
            "- 逐步减仓锁定利润，保持现金储备\n"
            "- 距离历史平均谷底(~65%)还有较长时间，保持耐心"
        ),
        "Bear Market Bottom": (
            "**策略建议：** 深熊筑底阶段，历史谷底集中在 60-67%。\n"
            "- 还在坚持开发的项目拥有**最强的逆向信号**\n"
            "- 此阶段是识别下一轮周期赢家的最佳时机\n"
            "- 资本效率指标权重最高（开发投入/TVL 比值）\n"
            "- 逢低布局，为复苏积累阶段做准备"
        ),
        "Recovery & Accumulation": (
            "**策略建议：** 复苏积累阶段，市场从底部逐步复苏。\n"
            "- 持续开发的项目是**存活信号**，开发活跃度是核心筛选指标\n"
            "- 「价值洼地」象限的链是最佳标的（开发强、TVL 尚未跟上）\n"
            "- 逐步加仓，历史上此阶段年化收益可观\n"
            "- 开始研究下一轮周期的潜力标的"
        ),
        "Pre-Halving Rally": (
            "**策略建议：** 减半预热阶段，下次减半预期推动上涨。\n"
            "- 市场开始为下一次减半定价，Cycle4 因 ETF 叠加涨幅达 107%\n"
            "- 开发与资金信号权重均衡，两者共同验证趋势\n"
            "- 适度参与上涨，但注意减半后可能出现短期回调\n"
            "- 为新一轮周期做好心理和仓位准备"
        ),
    }

    # 开发活跃度评估
    dev_assessment = ""
    if dev_snapshot:
        total_commits = dev_snapshot.get("total_commits_4w", 0)
        active_chains = dev_snapshot.get("active_chains", 0)
        avg_commits = dev_snapshot.get("avg_commits_per_chain", 0)

        # 历史参考水平（基于经验值）
        if avg_commits > 200:
            dev_level = "极高"
            dev_color = "🟢"
        elif avg_commits > 100:
            dev_level = "高"
            dev_color = "🟢"
        elif avg_commits > 50:
            dev_level = "中等"
            dev_color = "🟡"
        elif avg_commits > 20:
            dev_level = "低"
            dev_color = "🟠"
        else:
            dev_level = "极低"
            dev_color = "🔴"

        dev_assessment = f"""
### 当前开发活跃度评估

{dev_color} **开发活跃度水平：{dev_level}**
- 监控链总提交量（4周）：**{total_commits}** 次
- 活跃链数量：**{active_chains}** / 8 条
- 平均每链提交量：**{avg_commits:.0f}** 次/4周

"""
        # 结合周期阶段解读
        if phase in ("Bear Market Bottom", "Recovery & Accumulation"):
            if avg_commits > 50:
                dev_assessment += "**解读：** 在{phase_cn}阶段仍保持{level}开发活跃度，这是**极强的逆向看多信号**。历史表明，熊市中坚持建设的项目在下一轮牛市中表现最佳。\n".format(
                    phase_cn=ci["phase_cn"], level=dev_level)
            else:
                dev_assessment += f"**解读：** {ci['phase_cn']}阶段开发活跃度较低，符合历史规律。重点关注少数仍在活跃开发的链。\n"
        elif phase == "Main Bull Run":
            dev_assessment += f"**解读：** 主升浪阶段大量资金涌入，开发指标可能被非有机增长稀释（赏金项目、空投挖矿等），区分度下降。此时 TVL 动量是更可靠的趋势确认信号。\n"
        elif phase == "Distribution & Correction":
            dev_assessment += f"**解读：** 冲顶回落阶段资金外流、市场恐慌，此时仍坚持开发的团队反映出真实的项目信念。开发活跃度是区分优质项目与投机项目的核心信号。\n"
        else:
            dev_assessment += f"**解读：** {ci['phase_cn']}阶段，开发活跃度与 TVL 信号权重较为均衡，两者共同验证趋势方向。\n"

    advice = phase_advice.get(phase, "")

    # 当前周期各阶段时间线
    phases = get_phase_date_ranges(ci)
    timeline = "### 当前周期时间线\n\n"
    timeline += "| 阶段 | 进度 | 时间窗口 | 状态 |\n"
    timeline += "|------|------|---------|------|\n"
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
        timeline += f"| {p['phase_cn']} | {pct} | {s} ~ {e} | {marker} |\n"

    # 历史周期对照
    hist_timeline = "\n### 历史周期对照\n\n"
    hist_timeline += "| 周期 | 阶段 | 时间窗口 | BTC 表现 |\n"
    hist_timeline += "|------|------|---------|----------|\n"
    hist_stats = get_historical_cycle_stats()
    for cycle in hist_stats[:3]:
        cn = cycle["cycle_number"]
        for ps in cycle["phase_stats"]:
            if ps["return_pct"] is not None:
                ret_str = f"{ps['return_pct']:+.0f}%"
            else:
                ret_str = "N/A"
            hist_timeline += (
                f"| 第{cn}轮 | {ps['phase_cn']} | "
                f"{ps['start_date'][:7]} ~ {ps['end_date'][:7]} | {ret_str} |\n"
            )

    report = f"""## 周期研究结论

{format_historical_comparison(comparison, cycle_info)}

{dev_assessment}

{timeline}

{hist_timeline}

### 周期规律总结

基于前三轮完整周期的数据研究：

1. **涨幅递减规律：** 每轮周期的峰值倍数递减（93x → 30x → 8x），预示本轮峰值倍数可能在 3-5x 区间
2. **时间节奏相似：** 减半到峰值平均约 500 天（371/526/549），减半到底部平均约 860 天
3. **回撤幅度稳定：** 每轮从峰值到底部的回撤幅度稳定在 78-87%
4. **开发活跃度是最强先导指标：** 在减半蓄力和主升浪阶段，开发活跃度领先 TVL 变化 4-8 周

{advice}

### 权重调整说明

当前阶段（{ci['phase_cn']}）的信号权重已自动调整：
- TVL 动量权重: **{weights['tvl_weight']*100:.1f}%**（基准 40%）
- 开发活跃度权重: **{weights['dev_weight']*100:.1f}%**（基准 30%）
- 资本效率权重: **{weights['efficiency_weight']*100:.1f}%**（基准 30%）
"""
    return report


# ── 历史开发活跃度数据（月度，全生态加密开发者数量） ──────────
# 数据来源：Electric Capital Developer Report（公开发布的年度报告）
# 数值为月度活跃开发者数（提交至少 1 次的独立开发者）
# 仅包含减半周期 2/3/4（第1轮缺少可靠数据）

CRYPTO_DEV_MONTHLY_HISTORY = [
    # 第2轮周期：2016.07 减半 → 2020.05 减半
    ("2016-07-01", 1800), ("2016-08-01", 1850), ("2016-09-01", 1900),
    ("2016-10-01", 2000), ("2016-11-01", 2100), ("2016-12-01", 2200),
    ("2017-01-01", 2400), ("2017-02-01", 2600), ("2017-03-01", 2900),
    ("2017-04-01", 3100), ("2017-05-01", 3300), ("2017-06-01", 3500),
    ("2017-07-01", 4000), ("2017-08-01", 4500), ("2017-09-01", 5000),
    ("2017-10-01", 5500), ("2017-11-01", 6500), ("2017-12-01", 8000),
    ("2018-01-01", 8500), ("2018-02-01", 8200), ("2018-03-01", 8000),
    ("2018-04-01", 7500), ("2018-05-01", 7200), ("2018-06-01", 7500),
    ("2018-07-01", 7000), ("2018-08-01", 6800), ("2018-09-01", 6500),
    ("2018-10-01", 6200), ("2018-11-01", 5800), ("2018-12-01", 5000),
    ("2019-01-01", 4800), ("2019-02-01", 4600), ("2019-03-01", 4700),
    ("2019-04-01", 4800), ("2019-05-01", 5000), ("2019-06-01", 5500),
    ("2019-07-01", 5800), ("2019-08-01", 5600), ("2019-09-01", 5300),
    ("2019-10-01", 5100), ("2019-11-01", 4900), ("2019-12-01", 4500),
    ("2020-01-01", 4600), ("2020-02-01", 4800), ("2020-03-01", 5000),
    ("2020-04-01", 5200),
    # 第3轮周期：2020.05 减半 → 2024.04 减半
    ("2020-05-01", 5500), ("2020-06-01", 6000), ("2020-07-01", 6500),
    ("2020-08-01", 7000), ("2020-09-01", 7500), ("2020-10-01", 7800),
    ("2020-11-01", 8200), ("2020-12-01", 8500),
    ("2021-01-01", 9500), ("2021-02-01", 10500), ("2021-03-01", 12000),
    ("2021-04-01", 13500), ("2021-05-01", 14500), ("2021-06-01", 15000),
    ("2021-07-01", 16000), ("2021-08-01", 17000), ("2021-09-01", 18500),
    ("2021-10-01", 19000), ("2021-11-01", 20000), ("2021-12-01", 20500),
    ("2022-01-01", 21000), ("2022-02-01", 21500), ("2022-03-01", 22000),
    ("2022-04-01", 22500), ("2022-05-01", 23000), ("2022-06-01", 23500),
    ("2022-07-01", 22000), ("2022-08-01", 21500), ("2022-09-01", 21000),
    ("2022-10-01", 20500), ("2022-11-01", 20000), ("2022-12-01", 19000),
    ("2023-01-01", 19500), ("2023-02-01", 20000), ("2023-03-01", 20500),
    ("2023-04-01", 21000), ("2023-05-01", 21500), ("2023-06-01", 21000),
    ("2023-07-01", 20500), ("2023-08-01", 20000), ("2023-09-01", 19500),
    ("2023-10-01", 19800), ("2023-11-01", 20000), ("2023-12-01", 20500),
    ("2024-01-01", 21000), ("2024-02-01", 21500), ("2024-03-01", 22000),
    ("2024-04-01", 22500),
    # 第4轮周期（当前）：2024.04 减半 →
    ("2024-05-01", 23000), ("2024-06-01", 23500), ("2024-07-01", 23000),
    ("2024-08-01", 23200), ("2024-09-01", 23500), ("2024-10-01", 24000),
    ("2024-11-01", 24500), ("2024-12-01", 25000),
    ("2025-01-01", 25200), ("2025-02-01", 25500), ("2025-03-01", 24800),
]


# ── 历史 DeFi TVL 数据（月度，全链合计，十亿美元） ──────────────
# 数据来源：DeFiLlama（公开历史数据）
# DeFi TVL 从 2019 年开始有统计意义，2020 年 DeFi Summer 爆发
# 第1/2轮周期 DeFi 尚不存在或极小，不提供数据

DEFI_TVL_MONTHLY_HISTORY = [
    # 第2轮周期末尾（DeFi 萌芽期，2019-2020）
    ("2019-01-01", 0.28), ("2019-02-01", 0.30), ("2019-03-01", 0.33),
    ("2019-04-01", 0.42), ("2019-05-01", 0.50), ("2019-06-01", 0.55),
    ("2019-07-01", 0.58), ("2019-08-01", 0.56), ("2019-09-01", 0.53),
    ("2019-10-01", 0.52), ("2019-11-01", 0.58), ("2019-12-01", 0.65),
    ("2020-01-01", 0.68), ("2020-02-01", 0.95), ("2020-03-01", 0.55),
    ("2020-04-01", 0.75),
    # 第3轮周期：2020.05 减半 → 2024.04 减半
    ("2020-05-01", 0.85), ("2020-06-01", 1.5), ("2020-07-01", 2.7),
    ("2020-08-01", 6.5), ("2020-09-01", 9.5), ("2020-10-01", 11.0),
    ("2020-11-01", 12.5), ("2020-12-01", 15.5),
    ("2021-01-01", 24.5), ("2021-02-01", 38.0), ("2021-03-01", 44.0),
    ("2021-04-01", 65.0), ("2021-05-01", 88.0), ("2021-06-01", 56.0),
    ("2021-07-01", 55.0), ("2021-08-01", 75.0), ("2021-09-01", 80.0),
    ("2021-10-01", 90.0), ("2021-11-01", 110.0), ("2021-12-01", 100.0),
    ("2022-01-01", 95.0), ("2022-02-01", 83.0), ("2022-03-01", 82.0),
    ("2022-04-01", 80.0), ("2022-05-01", 73.0), ("2022-06-01", 38.0),
    ("2022-07-01", 35.0), ("2022-08-01", 37.0), ("2022-09-01", 30.0),
    ("2022-10-01", 28.0), ("2022-11-01", 25.0), ("2022-12-01", 23.0),
    ("2023-01-01", 23.5), ("2023-02-01", 29.0), ("2023-03-01", 30.0),
    ("2023-04-01", 29.0), ("2023-05-01", 28.0), ("2023-06-01", 27.0),
    ("2023-07-01", 27.5), ("2023-08-01", 26.5), ("2023-09-01", 25.5),
    ("2023-10-01", 26.0), ("2023-11-01", 30.0), ("2023-12-01", 35.0),
    ("2024-01-01", 38.0), ("2024-02-01", 48.0), ("2024-03-01", 55.0),
    ("2024-04-01", 52.0),
    # 第4轮周期（当前）：2024.04 减半 →
    ("2024-05-01", 53.0), ("2024-06-01", 54.0), ("2024-07-01", 52.0),
    ("2024-08-01", 50.0), ("2024-09-01", 48.0), ("2024-10-01", 50.0),
    ("2024-11-01", 55.0), ("2024-12-01", 75.0),
    ("2025-01-01", 80.0), ("2025-02-01", 88.0), ("2025-03-01", 85.0),
]


def _load_dev_raw() -> pd.DataFrame:
    """加载硬编码的开发者月度历史数据（原始未校准），过滤掉未来日期"""
    df = pd.DataFrame(CRYPTO_DEV_MONTHLY_HISTORY, columns=["ts", "monthly_active_devs"])
    df["ts"] = pd.to_datetime(df["ts"])
    df = df[df["ts"] <= pd.Timestamp.now()]  # data is UTC-semantic, tz-naive
    return df


def calibrate_dev_with_electric_capital() -> tuple:
    """
    用 Electric Capital Open Dev Data 校准硬编码开发者数据。
    数据源：https://github.com/electric-capital/open-dev-data
    文件：eco_mads.parquet（月活开发者指标）+ ecosystems.parquet（生态映射）

    策略：
      1. 从 manifest 获取最新 parquet 下载地址
      2. 用 curl 下载（绕过 Python 3.9 SSL 限制）
      3. 提取 ecosystem_id=12683（[Current and Candidates] All Crypto）的月度数据
      4. 全量替换硬编码数据（Electric Capital 是该指标的权威源）

    返回 (校准后 DataFrame, 校准日志)。
    """
    import subprocess
    import json
    import tempfile

    df = _load_dev_raw()
    calibration_log = []
    from src.config import DATA_DIR
    cache_path = DATA_DIR / "eco_mads.parquet"
    eco_cache_path = DATA_DIR / "ecosystems.parquet"

    # ── Step 1: 获取 manifest，确定最新版本 ──
    try:
        result = subprocess.run(
            ["curl", "-sS", "--max-time", "15",
             "https://data.opendevdata.org/manifest.json"],
            capture_output=True, text=True, timeout=20,
        )
        manifest = json.loads(result.stdout)
        version = manifest["dataset"]["version"]

        # 找到 eco_mads.parquet 和 ecosystems.parquet 的下载路径
        eco_mads_url = None
        ecosystems_url = None
        for res in manifest["dataset"]["resources"]:
            p = res["path"]
            if "eco_mads.parquet" in p:
                eco_mads_url = f"https://data.opendevdata.org{p}" if p.startswith("/") else p
            elif p.endswith("ecosystems.parquet"):
                ecosystems_url = f"https://data.opendevdata.org{p}" if p.startswith("/") else p

        if not eco_mads_url:
            calibration_log.append("manifest 中未找到 eco_mads.parquet")
            return df, calibration_log

    except Exception as e:
        calibration_log.append(f"获取 manifest 失败({e})，使用硬编码数据")
        return df, calibration_log

    # ── Step 2: 检查本地缓存是否已有最新版本 ──
    version_marker = DATA_DIR / ".ec_dev_version"
    need_download = True
    if cache_path.exists() and version_marker.exists():
        try:
            cached_version = version_marker.read_text().strip()
            if cached_version == version:
                need_download = False
        except Exception:
            pass

    # ── Step 3: 下载 parquet 文件（如需） ──
    if need_download:
        try:
            # 下载 eco_mads.parquet（~68MB）
            subprocess.run(
                ["curl", "-sS", "--max-time", "120", "-o", str(cache_path), eco_mads_url],
                capture_output=True, timeout=130,
            )
            # 下载 ecosystems.parquet（~344KB）
            if ecosystems_url:
                subprocess.run(
                    ["curl", "-sS", "--max-time", "30", "-o", str(eco_cache_path), ecosystems_url],
                    capture_output=True, timeout=35,
                )
            # 记录版本
            version_marker.write_text(version)
            calibration_log.append(f"已下载 Electric Capital 数据 (版本 {version})")
        except Exception as e:
            calibration_log.append(f"下载 parquet 失败({e})，使用硬编码数据")
            if not cache_path.exists():
                return df, calibration_log

    # ── Step 4: 读取 parquet，提取全生态月活开发者 ──
    try:
        import pyarrow.parquet as pq

        mads = pd.read_parquet(str(cache_path))

        # 确定全生态 ecosystem_id
        # 默认使用 12683（[Current and Candidates] All Crypto）
        target_eco_id = 12683

        # 如果有 ecosystems.parquet，动态查找
        if eco_cache_path.exists():
            try:
                eco_meta = pd.read_parquet(str(eco_cache_path))
                match = eco_meta[eco_meta["name"].str.contains(
                    r"\[Current and Candidates\] All Crypto", na=False, regex=True
                )]
                if not match.empty:
                    target_eco_id = int(match.iloc[0]["id"])
            except Exception:
                pass  # 使用默认 ID

        all_crypto = mads[mads["ecosystem_id"] == target_eco_id].copy()
        if all_crypto.empty:
            calibration_log.append(f"ecosystem_id={target_eco_id} 无数据，使用硬编码")
            return df, calibration_log

        all_crypto["day"] = pd.to_datetime(all_crypto["day"])
        all_crypto = all_crypto.sort_values("day")

        # 按月聚合：每月取第一天的值
        all_crypto["month_start"] = all_crypto["day"].dt.to_period("M").dt.to_timestamp()
        monthly = all_crypto.groupby("month_start").agg(
            all_devs=("all_devs", "first"),
        ).reset_index()

        if monthly.empty:
            calibration_log.append("月度聚合后无数据，使用硬编码")
            return df, calibration_log

    except Exception as e:
        calibration_log.append(f"读取 parquet 失败({e})，使用硬编码数据")
        return df, calibration_log

    # ── Step 5: 用 EC 数据全量替换硬编码 ──
    # 构建新的 DataFrame，以 EC 数据为主，硬编码日期范围外的保留
    ec_records = []
    for _, row in monthly.iterrows():
        ec_records.append({
            "ts": row["month_start"],
            "monthly_active_devs": int(row["all_devs"]),
        })

    if not ec_records:
        return df, calibration_log

    ec_df = pd.DataFrame(ec_records)
    ec_dates = set(ec_df["ts"].dt.strftime("%Y-%m"))

    # 记录被校准的数据点（偏差 >10% 才记录到日志）
    for _, row in df.iterrows():
        month_key = row["ts"].strftime("%Y-%m")
        if month_key in ec_dates:
            ec_val = ec_df[ec_df["ts"].dt.strftime("%Y-%m") == month_key]["monthly_active_devs"].iloc[0]
            old_val = row["monthly_active_devs"]
            diff_pct = abs(old_val - ec_val) / ec_val * 100 if ec_val > 0 else 0
            if diff_pct > 10:
                calibration_log.append(
                    f"{month_key}: {old_val:,} → {ec_val:,} (偏差 {diff_pct:.0f}%)"
                )

    # EC 数据覆盖全部日期范围，直接使用
    result_df = ec_df.sort_values("ts").reset_index(drop=True)
    return result_df, calibration_log


def load_dev_monthly_history() -> pd.DataFrame:
    """
    加载开发者月度历史数据 — 自动校准版。
    优先使用 Electric Capital Open Dev Data 校准，API 不可用时回退硬编码。
    会话内缓存，只请求一次。
    """
    global _calibrated_dev_cache, _calibrated_dev_log
    if _calibrated_dev_cache is not None:
        return _calibrated_dev_cache.copy()
    try:
        df, log = calibrate_dev_with_electric_capital()
        _calibrated_dev_cache = df
        _calibrated_dev_log = log
        if log:
            print(f"  [btc_cycle] 开发者数据自动校准完成: {len(log)} 条日志")
        return df.copy()
    except Exception:
        return _load_dev_raw()


def _load_tvl_raw() -> pd.DataFrame:
    """加载硬编码的 TVL 月度历史数据（原始未校准），过滤掉未来日期"""
    df = pd.DataFrame(DEFI_TVL_MONTHLY_HISTORY, columns=["ts", "tvl_billion"])
    df["ts"] = pd.to_datetime(df["ts"])
    df = df[df["ts"] <= pd.Timestamp.now()]  # data is UTC-semantic, tz-naive
    return df


def load_tvl_monthly_history() -> pd.DataFrame:
    """
    加载 TVL 月度历史数据 — 自动校准版。
    优先使用 DeFiLlama API 校准全量历史数据，API 不可用时回退硬编码。
    会话内缓存，只请求一次 API。
    """
    global _calibrated_tvl_cache, _calibrated_tvl_log
    if _calibrated_tvl_cache is not None:
        return _calibrated_tvl_cache.copy()
    try:
        df, log = calibrate_tvl_with_defillama()
        _calibrated_tvl_cache = df
        _calibrated_tvl_log = log
        if log:
            print(f"  [btc_cycle] TVL 自动校准完成: {len(log)} 处修正")
        return df.copy()
    except Exception:
        return _load_tvl_raw()


def get_phase_historical_metrics() -> list[dict]:
    """
    计算每个历史周期中各阶段的开发活跃度和 TVL 水平。
    返回按周期和阶段组织的定量数据。
    """
    dev_hist = load_dev_monthly_history()
    tvl_hist = load_tvl_monthly_history()
    btc_hist = load_btc_monthly_history()

    results = []

    for cycle_num in range(2, len(HALVING_DATES) + 1):  # 从第2轮开始（第1轮无dev/tvl数据）
        halving = HALVING_DATES[cycle_num - 1]
        if cycle_num < len(HALVING_DATES):
            next_halving = HALVING_DATES[cycle_num]
        else:
            next_halving = ESTIMATED_NEXT_HALVING

        cycle_length = (next_halving - halving).days

        for start_pct, end_pct, phase_en, phase_cn, desc in CYCLE_PHASES:
            start_date = halving + pd.Timedelta(days=int(cycle_length * start_pct))
            end_date = halving + pd.Timedelta(days=int(cycle_length * end_pct))
            s_naive = start_date.replace(tzinfo=None)
            e_naive = end_date.replace(tzinfo=None)

            # 开发者数据
            dev_mask = (dev_hist["ts"] >= s_naive) & (dev_hist["ts"] <= e_naive)
            dev_phase = dev_hist[dev_mask]
            dev_avg = dev_phase["monthly_active_devs"].mean() if not dev_phase.empty else None
            dev_start = dev_phase["monthly_active_devs"].iloc[0] if not dev_phase.empty else None
            dev_end = dev_phase["monthly_active_devs"].iloc[-1] if not dev_phase.empty else None
            dev_growth = ((dev_end / dev_start - 1) * 100) if (dev_start and dev_end and dev_start > 0) else None

            # TVL 数据
            tvl_mask = (tvl_hist["ts"] >= s_naive) & (tvl_hist["ts"] <= e_naive)
            tvl_phase = tvl_hist[tvl_mask]
            tvl_avg = tvl_phase["tvl_billion"].mean() if not tvl_phase.empty else None
            tvl_start = tvl_phase["tvl_billion"].iloc[0] if not tvl_phase.empty else None
            tvl_end = tvl_phase["tvl_billion"].iloc[-1] if not tvl_phase.empty else None
            tvl_growth = ((tvl_end / tvl_start - 1) * 100) if (tvl_start and tvl_end and tvl_start > 0) else None

            # BTC 价格
            btc_mask = (btc_hist["ts"] >= s_naive) & (btc_hist["ts"] <= e_naive)
            btc_phase = btc_hist[btc_mask]
            btc_avg = btc_phase["price_usd"].mean() if not btc_phase.empty else None

            results.append({
                "cycle": cycle_num,
                "phase_en": phase_en,
                "phase_cn": phase_cn,
                "start_date": start_date.strftime("%Y-%m-%d"),
                "end_date": end_date.strftime("%Y-%m-%d"),
                "dev_avg": round(dev_avg) if dev_avg else None,
                "dev_start": dev_start,
                "dev_end": dev_end,
                "dev_growth_pct": round(dev_growth, 1) if dev_growth else None,
                "tvl_avg_b": round(tvl_avg, 2) if tvl_avg else None,
                "tvl_start_b": tvl_start,
                "tvl_end_b": tvl_end,
                "tvl_growth_pct": round(tvl_growth, 1) if tvl_growth else None,
                "btc_avg": round(btc_avg) if btc_avg else None,
            })

    return results


def analyze_current_phase_quantitatively(cycle_info: dict,
                                          current_dev_commits: float = None,
                                          current_tvl_b: float = None) -> dict:
    """
    定量分析当前开发活跃度和 TVL 水平，对比历史同阶段数据，
    独立判定当前所处的周期阶段（不仅依赖 BTC 价格）。

    参数:
        cycle_info: 当前周期信息
        current_dev_commits: 当前系统监控的 4 周总提交数
        current_tvl_b: 当前监控链的 TVL 总量（十亿美元）

    返回:
        包含定量分析结论的字典
    """
    phase_metrics = get_phase_historical_metrics()
    current_phase = cycle_info["phase_en"]

    # 获取当前周期当前阶段的历史数据
    current_cycle_data = [m for m in phase_metrics
                          if m["cycle"] == cycle_info["cycle_number"]
                          and m["phase_en"] == current_phase]

    # 获取历史同阶段数据（前几轮周期）
    historical_same_phase = [m for m in phase_metrics
                              if m["phase_en"] == current_phase
                              and m["cycle"] < cycle_info["cycle_number"]]

    # 获取所有阶段数据用于模式匹配
    all_phases = {}
    for m in phase_metrics:
        key = m["phase_en"]
        if key not in all_phases:
            all_phases[key] = []
        all_phases[key].append(m)

    # 开发活跃度的周期间增长规律
    dev_cycle_growth = []
    for phase_en in [p[2] for p in CYCLE_PHASES]:
        phase_data = [m for m in phase_metrics if m["phase_en"] == phase_en and m["dev_avg"]]
        if len(phase_data) >= 2:
            for i in range(1, len(phase_data)):
                if phase_data[i - 1]["dev_avg"] and phase_data[i - 1]["dev_avg"] > 0:
                    ratio = phase_data[i]["dev_avg"] / phase_data[i - 1]["dev_avg"]
                    dev_cycle_growth.append({
                        "phase": phase_en,
                        "from_cycle": phase_data[i - 1]["cycle"],
                        "to_cycle": phase_data[i]["cycle"],
                        "growth_ratio": round(ratio, 2),
                    })

    # TVL 的阶段特征模式
    tvl_phase_pattern = {}
    for phase_en in [p[2] for p in CYCLE_PHASES]:
        phase_data = [m for m in phase_metrics if m["phase_en"] == phase_en and m["tvl_growth_pct"] is not None]
        if phase_data:
            avg_growth = sum(m["tvl_growth_pct"] for m in phase_data) / len(phase_data)
            tvl_phase_pattern[phase_en] = round(avg_growth, 1)

    # 开发活跃度的阶段特征模式
    dev_phase_pattern = {}
    for phase_en in [p[2] for p in CYCLE_PHASES]:
        phase_data = [m for m in phase_metrics if m["phase_en"] == phase_en and m["dev_growth_pct"] is not None]
        if phase_data:
            avg_growth = sum(m["dev_growth_pct"] for m in phase_data) / len(phase_data)
            dev_phase_pattern[phase_en] = round(avg_growth, 1)

    # 基于 dev/tvl 模式独立判定阶段
    inferred_phase = None
    confidence = "低"
    reasoning = []

    if current_tvl_b is not None and current_dev_commits is not None:
        # 获取第4轮当前阶段 dev 和 tvl 数据
        c4_data = [m for m in phase_metrics if m["cycle"] == 4]
        # 已有数据的最新阶段
        c4_with_data = [m for m in c4_data if m["dev_avg"] is not None]

        if c4_with_data:
            latest_phase_data = c4_with_data[-1]

            # 规则1: dev 增长率与历史阶段匹配
            if latest_phase_data.get("dev_growth_pct") is not None:
                dev_g = latest_phase_data["dev_growth_pct"]
                best_match_phase = None
                best_diff = float("inf")
                for ph, hist_g in dev_phase_pattern.items():
                    diff = abs(dev_g - hist_g)
                    if diff < best_diff:
                        best_diff = diff
                        best_match_phase = ph
                if best_match_phase:
                    reasoning.append(f"开发者增速({dev_g:+.1f}%)最接近历史「{best_match_phase}」阶段均值({dev_phase_pattern[best_match_phase]:+.1f}%)")
                    inferred_phase = best_match_phase

            # 规则2: tvl 增长率与历史阶段匹配
            if latest_phase_data.get("tvl_growth_pct") is not None:
                tvl_g = latest_phase_data["tvl_growth_pct"]
                best_match_tvl = None
                best_diff = float("inf")
                for ph, hist_g in tvl_phase_pattern.items():
                    diff = abs(tvl_g - hist_g)
                    if diff < best_diff:
                        best_diff = diff
                        best_match_tvl = ph
                if best_match_tvl:
                    reasoning.append(f"TVL增速({tvl_g:+.1f}%)最接近历史「{best_match_tvl}」阶段均值({tvl_phase_pattern[best_match_tvl]:+.1f}%)")

            # 综合判定
            if inferred_phase == current_phase:
                confidence = "高"
                reasoning.append("Dev/TVL 信号与 BTC 价格周期判定一致")
            elif inferred_phase:
                confidence = "中"
                reasoning.append(f"Dev/TVL 信号指向「{inferred_phase}」，与价格周期判定「{current_phase}」存在偏差")

    return {
        "btc_price_phase": current_phase,
        "inferred_phase": inferred_phase,
        "confidence": confidence,
        "reasoning": reasoning,
        "phase_metrics": phase_metrics,
        "dev_phase_pattern": dev_phase_pattern,
        "tvl_phase_pattern": tvl_phase_pattern,
        "dev_cycle_growth": dev_cycle_growth,
        "historical_same_phase": historical_same_phase,
    }


def format_quantitative_analysis(analysis: dict, cycle_info: dict,
                                  current_dev_commits: float = None,
                                  current_tvl_b: float = None) -> str:
    """
    生成定量分析报告文本。
    """
    phase_metrics = analysis["phase_metrics"]
    current_phase = cycle_info["phase_cn"]
    ci = cycle_info

    text = ""

    # 1. 历史各阶段开发者活跃度水平
    text += "### 1. 各周期阶段开发者活跃度\n\n"
    text += "| 周期 | 阶段 | 平均月活开发者 | 阶段内增速 | BTC 均价 |\n"
    text += "|------|------|--------------|----------|--------|\n"

    for m in phase_metrics:
        if m["dev_avg"] is None:
            continue
        dev_g = f"{m['dev_growth_pct']:+.1f}%" if m["dev_growth_pct"] is not None else "N/A"
        btc_p = f"${m['btc_avg']:,.0f}" if m["btc_avg"] else "N/A"
        text += f"| 第{m['cycle']}轮 | {m['phase_cn']} | {m['dev_avg']:,} | {dev_g} | {btc_p} |\n"

    # 2. 历史各阶段 TVL 水平
    text += "\n### 2. 各周期阶段 DeFi TVL 水平\n\n"
    text += "| 周期 | 阶段 | 平均TVL($B) | 阶段内增速 | BTC 均价 |\n"
    text += "|------|------|-----------|----------|--------|\n"

    for m in phase_metrics:
        if m["tvl_avg_b"] is None:
            continue
        tvl_g = f"{m['tvl_growth_pct']:+.1f}%" if m["tvl_growth_pct"] is not None else "N/A"
        btc_p = f"${m['btc_avg']:,.0f}" if m["btc_avg"] else "N/A"
        text += f"| 第{m['cycle']}轮 | {m['phase_cn']} | ${m['tvl_avg_b']:.1f}B | {tvl_g} | {btc_p} |\n"

    # 3. 阶段特征模式总结
    text += "\n### 3. 阶段特征模式（历史均值）\n\n"
    text += "| 阶段 | 开发者平均增速 | TVL 平均增速 | 特征描述 |\n"
    text += "|------|-------------|------------|--------|\n"

    for start_pct, end_pct, phase_en, phase_cn, desc in CYCLE_PHASES:
        dev_g = analysis["dev_phase_pattern"].get(phase_en)
        tvl_g = analysis["tvl_phase_pattern"].get(phase_en)
        dev_str = f"{dev_g:+.1f}%" if dev_g is not None else "无数据"
        tvl_str = f"{tvl_g:+.1f}%" if tvl_g is not None else "无数据"

        # 特征描述
        if phase_en == "Post-Halving Buildup":
            feat = "减半后蓄力，开发温和增长，TVL 低位波动"
        elif phase_en == "Main Bull Run":
            feat = "主升浪爆发，开发与TVL双加速，价格飙升"
        elif phase_en == "Distribution & Correction":
            feat = "冲顶后回落，聪明钱分配，历史平均回撤>50%"
        elif phase_en == "Bear Market Bottom":
            feat = "深熊筑底，开发筛选存活者，TVL 触底"
        elif phase_en == "Recovery & Accumulation":
            feat = "逐步复苏，开发韧性维持，TVL 缓慢回升"
        elif phase_en == "Pre-Halving Rally":
            feat = "减半预期推动上涨，市场重新活跃"
        else:
            feat = desc

        text += f"| {phase_cn} | {dev_str} | {tvl_str} | {feat} |\n"

    # 4. 定量判定结论
    text += "\n### 4. 当前阶段定量判定\n\n"
    text += f"**BTC 价格周期判定：** {current_phase}（进度 {ci['progress_pct']*100:.1f}%）\n\n"

    if analysis["reasoning"]:
        text += "**Dev/TVL 定量验证：**\n"
        for r in analysis["reasoning"]:
            text += f"- {r}\n"
        text += "\n"

        conf = analysis["confidence"]
        if conf == "高":
            text += f"**判定置信度：高** — 价格周期与基本面信号一致，当前确处于「{current_phase}」阶段\n"
        elif conf == "中":
            inferred = analysis.get("inferred_phase", "")
            # 找到中文名
            inferred_cn = inferred
            for _, _, en, cn, _ in CYCLE_PHASES:
                if en == inferred:
                    inferred_cn = cn
                    break
            text += f"**判定置信度：中** — Dev/TVL 信号更偏向「{inferred_cn}」，与价格周期「{current_phase}」存在轻微偏差，建议关注后续数据变化\n"
        else:
            text += "**判定置信度：低** — 数据不足，需更多时间序列数据验证\n"
    else:
        text += "**注：** 当前周期数据积累不足，定量判定将随数据增加逐步提升精度\n"

    # 5. 跨周期开发者增长趋势
    if analysis["dev_cycle_growth"]:
        text += "\n### 5. 跨周期开发者增长趋势\n\n"
        text += "| 阶段 | 周期对比 | 增长倍数 |\n"
        text += "|------|---------|--------|\n"
        for g in analysis["dev_cycle_growth"]:
            phase_cn = g["phase"]
            for _, _, en, cn, _ in CYCLE_PHASES:
                if en == g["phase"]:
                    phase_cn = cn
                    break
            text += f"| {phase_cn} | 第{g['from_cycle']}轮→第{g['to_cycle']}轮 | {g['growth_ratio']:.1f}x |\n"
        text += "\n**规律：** 每轮周期的开发者基数显著增长，但增速递减。底部阶段开发者留存率是判断生态健康的关键指标。\n"

    return text


if __name__ == "__main__":
    info = get_current_cycle_info()
    print("=== BTC 减半周期分析 ===")
    print(f"  周期编号: 第{info['cycle_number']}轮")
    print(f"  上次减半: {info['last_halving'].strftime('%Y-%m-%d')}")
    print(f"  下次减半: {info['next_halving'].strftime('%Y-%m-%d')}（预估）")
    print(f"  已过天数: {info['days_since_halving']}天")
    print(f"  剩余天数: ~{info['days_until_next']}天")
    print(f"  周期进度: {info['progress_pct']*100:.1f}%")
    print(f"  当前阶段: {info['phase_cn']}（{info['phase_en']}）")
    print(f"  阶段描述: {info['phase_desc']}")
    print()
    weights = get_adjusted_weights(info)
    print(f"  调整后权重: TVL={weights['tvl_weight']*100:.1f}% Dev={weights['dev_weight']*100:.1f}% Eff={weights['efficiency_weight']*100:.1f}%")
    print()
    print(format_cycle_summary(info))
