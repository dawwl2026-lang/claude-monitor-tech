"""
P4 — BTC 价格监控
追踪 BTC/USD 价格、市值、交易量，为减半周期分析提供数据基础
数据源：CoinGecko API（免费，无需 API Key）
采集频率：每日 08:00 UTC
"""

import requests
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DB_PATH = Path(__file__).parent.parent / "data" / "p4_btc.db"

COINGECKO_BASE = "https://api.coingecko.com/api/v3"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS btc_price (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            ts         TEXT NOT NULL,
            price_usd  REAL NOT NULL,
            market_cap REAL,
            volume_24h REAL,
            UNIQUE(ts)
        )
    """)
    conn.commit()
    conn.close()


def fetch_current_price() -> dict:
    """获取当前 BTC 价格、市值、24h 交易量"""
    try:
        url = f"{COINGECKO_BASE}/simple/price"
        params = {
            "ids": "bitcoin",
            "vs_currencies": "usd",
            "include_market_cap": "true",
            "include_24hr_vol": "true",
        }
        r = requests.get(url, params=params, timeout=20)
        r.raise_for_status()
        data = r.json().get("bitcoin", {})
        return {
            "price_usd": data.get("usd"),
            "market_cap": data.get("usd_market_cap"),
            "volume_24h": data.get("usd_24h_vol"),
        }
    except Exception as e:
        print(f"  [btc] fetch_current_price error: {e}")
        return {}


def fetch_historical(days: int = 365) -> list[dict]:
    """
    获取历史日线数据（用于一次性回填）
    CoinGecko 免费版 days<=365 返回日线粒度
    """
    try:
        url = f"{COINGECKO_BASE}/coins/bitcoin/market_chart"
        params = {
            "vs_currency": "usd",
            "days": str(days),
            "interval": "daily",
        }
        r = requests.get(url, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()

        prices = data.get("prices", [])
        market_caps = data.get("market_caps", [])
        volumes = data.get("total_volumes", [])

        # 构建 {unix_ms: {price, mcap, vol}} 的映射
        mcap_map = {int(item[0]): item[1] for item in market_caps}
        vol_map = {int(item[0]): item[1] for item in volumes}

        results = []
        for ts_ms, price in prices:
            ts_ms = int(ts_ms)
            dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
            ts_str = dt.strftime("%Y-%m-%dT%H:%M")
            results.append({
                "ts": ts_str,
                "price_usd": price,
                "market_cap": mcap_map.get(ts_ms),
                "volume_24h": vol_map.get(ts_ms),
            })
        return results
    except Exception as e:
        print(f"  [btc] fetch_historical error: {e}")
        return []


def collect():
    """每日采集 — 写入当前 BTC 价格"""
    init_db()
    # 使用日期级别的 ts（精确到天），避免同日重复
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00")
    data = fetch_current_price()
    if not data or not data.get("price_usd"):
        print("  [btc] 采集失败：无法获取价格数据")
        return None

    conn = sqlite3.connect(DB_PATH)
    row = {
        "ts": ts,
        "price_usd": data["price_usd"],
        "market_cap": data.get("market_cap"),
        "volume_24h": data.get("volume_24h"),
    }
    conn.execute("""
        INSERT OR REPLACE INTO btc_price (ts, price_usd, market_cap, volume_24h)
        VALUES (:ts, :price_usd, :market_cap, :volume_24h)
    """, row)
    conn.commit()
    conn.close()
    print(f"  BTC 价格采集完成: ${data['price_usd']:,.0f} @ {ts}")
    return row


def backfill(days: int = 365):
    """一次性回填历史数据"""
    init_db()
    print(f"  [btc] 正在回填 {days} 天历史数据...")
    records = fetch_historical(days)
    if not records:
        print("  [btc] 回填失败：无数据返回")
        return 0

    conn = sqlite3.connect(DB_PATH)
    count = 0
    for rec in records:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO btc_price (ts, price_usd, market_cap, volume_24h)
                VALUES (:ts, :price_usd, :market_cap, :volume_24h)
            """, rec)
            count += 1
        except Exception:
            pass
    conn.commit()
    conn.close()
    print(f"  [btc] 回填完成: {count}/{len(records)} 条记录")
    return count


def load_price_history() -> pd.DataFrame:
    """加载全部 BTC 价格历史为 DataFrame"""
    init_db()
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql("""
        SELECT ts, price_usd, market_cap, volume_24h
        FROM btc_price ORDER BY ts
    """, conn)
    conn.close()
    if not df.empty:
        df["ts"] = pd.to_datetime(df["ts"])
    return df


def latest_price() -> dict:
    """获取数据库中最新一条 BTC 价格"""
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("""
        SELECT ts, price_usd, market_cap, volume_24h
        FROM btc_price ORDER BY ts DESC LIMIT 1
    """).fetchone()
    conn.close()
    if row:
        return dict(zip(["ts", "price_usd", "market_cap", "volume_24h"], row))
    return {}


if __name__ == "__main__":
    collect()
    info = latest_price()
    if info:
        print(f"\n=== BTC 最新价格 ===")
        print(f"  价格: ${info['price_usd']:,.0f}")
        print(f"  市值: ${(info['market_cap'] or 0) / 1e9:,.1f}B")
        print(f"  24h量: ${(info['volume_24h'] or 0) / 1e9:,.1f}B")
        print(f"  时间: {info['ts']}")
