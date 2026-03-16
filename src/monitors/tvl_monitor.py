"""
P4 — TVL 监控（Total Value Locked）
追踪各链 TVL 绝对值与变化率，捕捉资本迁移信号
数据源：DeFiLlama API（免费，无需 API Key）
"""

import json
import requests
import sqlite3
import subprocess
import time
from datetime import datetime, timezone

from src.config import DB_TVL as DB_PATH, DEFILLAMA_BASE as BASE_URL


def _curl_json(url: str, timeout: int = 20):
    """curl 回退 GET 请求，返回 JSON 或 None"""
    try:
        result = subprocess.run(["curl", "-s", "--connect-timeout", str(timeout), url],
                                capture_output=True, text=True, timeout=timeout + 5)
        if result.returncode == 0 and result.stdout.strip():
            return json.loads(result.stdout)
    except Exception:
        pass
    return None

# 重点追踪的链（DeFiLlama chain name）
TARGET_CHAINS = [
    "Ethereum", "Solana", "Arbitrum", "Base", "OP Mainnet",
    "BSC", "Tron", "Sui", "Avalanche", "Polygon", "Aptos",
]

# 展示别名（API名 → 可读名）
CHAIN_ALIAS = {
    "OP Mainnet": "Optimism",
}


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chain_tvl (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                ts        TEXT NOT NULL,
                chain     TEXT NOT NULL,
                tvl_usd   REAL,
                change_1d REAL,
                change_7d REAL,
                UNIQUE(ts, chain)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS protocol_tvl (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ts          TEXT NOT NULL,
                protocol    TEXT NOT NULL,
                chain       TEXT,
                tvl_usd     REAL,
                change_1d   REAL,
                change_7d   REAL,
                category    TEXT,
                UNIQUE(ts, protocol)
            )
        """)


def fetch_chain_tvl_with_changes(chain_name: str) -> dict:
    """
    获取单链 TVL + 1d/7d 变化率
    使用历史端点 /v2/historicalChainTvl/{chain} 计算真实变化率
    """
    url = f"{BASE_URL}/v2/historicalChainTvl/{chain_name}"
    history = None
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        history = r.json()
    except Exception:
        history = _curl_json(url, timeout=20)
    if not history:
        return {}
    try:
        current = history[-1]["tvl"]
        change_1d = None
        if len(history) >= 2:
            prev_1d = history[-2]["tvl"]
            change_1d = (current - prev_1d) / prev_1d * 100 if prev_1d else None
        change_7d = None
        if len(history) >= 8:
            prev_7d = history[-8]["tvl"]
            change_7d = (current - prev_7d) / prev_7d * 100 if prev_7d else None
        return {"tvl": current, "change_1d": change_1d, "change_7d": change_7d}
    except Exception as e:
        print(f"  [tvl] {chain_name} parse error: {e}")
        return {}


def fetch_chains() -> list[dict]:
    """获取所有链的 TVL 快照（用于 chain_map）"""
    try:
        r = requests.get(f"{BASE_URL}/v2/chains", timeout=20)
        r.raise_for_status()
        return r.json()
    except Exception:
        data = _curl_json(f"{BASE_URL}/v2/chains", timeout=20)
        return data if isinstance(data, list) else []


def fetch_top_protocols(n=30) -> list[dict]:
    """获取 TVL 前 N 的协议"""
    protocols = None
    try:
        r = requests.get(f"{BASE_URL}/protocols", timeout=20)
        r.raise_for_status()
        protocols = r.json()
    except Exception:
        protocols = _curl_json(f"{BASE_URL}/protocols", timeout=20)
    if isinstance(protocols, list):
        protocols = [p for p in protocols if isinstance(p.get("tvl"), (int, float))]
        protocols.sort(key=lambda x: x["tvl"], reverse=True)
        return protocols[:n]
    else:
        print(f"  [tvl] protocols error: no data")
        return []


def collect():
    init_db()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")

    # --- 链级别 TVL（含真实 1d/7d 变化率）---
    print("  采集链 TVL（含历史变化率）...")
    chain_results = []
    for chain_name in TARGET_CHAINS:
        display_name = CHAIN_ALIAS.get(chain_name, chain_name)
        data = fetch_chain_tvl_with_changes(chain_name)
        if not data:
            continue
        row = {
            "ts": ts,
            "chain": display_name,
            "tvl_usd": data.get("tvl"),
            "change_1d": round(data["change_1d"], 4) if data.get("change_1d") is not None else None,
            "change_7d": round(data["change_7d"], 4) if data.get("change_7d") is not None else None,
        }
        chain_results.append(row)
        time.sleep(0.3)  # 每链间隔，避免触发限流

    with sqlite3.connect(DB_PATH) as conn:
        for row in chain_results:
            conn.execute("""
                INSERT OR IGNORE INTO chain_tvl (ts, chain, tvl_usd, change_1d, change_7d)
                VALUES (:ts, :chain, :tvl_usd, :change_1d, :change_7d)
            """, row)
        conn.commit()
    print(f"  链 TVL 采集完成: {len(chain_results)} 条")

    # --- 协议级别 TVL ---
    print("  采集协议 TVL（Top 30）...")
    time.sleep(1)
    protocols = fetch_top_protocols(30)

    with sqlite3.connect(DB_PATH) as conn:
        for p in protocols:
            row = {
                "ts": ts,
                "protocol": p.get("name", ""),
                "chain": p.get("chain", ""),
                "tvl_usd": p.get("tvl"),
                "change_1d": p.get("change_1d"),
                "change_7d": p.get("change_7d"),
                "category": p.get("category", ""),
            }
            conn.execute("""
                INSERT OR IGNORE INTO protocol_tvl
                (ts, protocol, chain, tvl_usd, change_1d, change_7d, category)
                VALUES (:ts, :protocol, :chain, :tvl_usd, :change_1d, :change_7d, :category)
            """, row)

    print(f"  协议 TVL 采集完成: {len(protocols)} 条，时间戳: {ts}")
    return chain_results


def latest_chain_summary() -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("""
            SELECT chain, tvl_usd, change_1d, change_7d, ts
            FROM chain_tvl
            WHERE ts = (SELECT MAX(ts) FROM chain_tvl)
            ORDER BY tvl_usd DESC
        """).fetchall()
    return [dict(zip(["chain","tvl_usd","change_1d","change_7d","ts"], r)) for r in rows]


def latest_protocol_summary() -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("""
            SELECT protocol, chain, tvl_usd, change_1d, change_7d, category, ts
            FROM protocol_tvl
            WHERE ts = (SELECT MAX(ts) FROM protocol_tvl)
            ORDER BY tvl_usd DESC
        """).fetchall()
    return [dict(zip(["protocol","chain","tvl_usd","change_1d","change_7d","category","ts"], r)) for r in rows]


if __name__ == "__main__":
    collect()
    print("\n=== 链 TVL ===")
    for r in latest_chain_summary():
        tvl_b = (r["tvl_usd"] or 0) / 1e9
        d1 = r["change_1d"] or 0
        d7 = r["change_7d"] or 0
        print(f"  {r['chain']:12s} | TVL: ${tvl_b:8.2f}B | 1d: {d1:+.1f}% | 7d: {d7:+.1f}%")
    print("\n=== Top 10 协议 TVL ===")
    for r in latest_protocol_summary()[:10]:
        tvl_b = (r["tvl_usd"] or 0) / 1e9
        d1 = r["change_1d"] or 0
        print(f"  {r['protocol']:20s} | {r['chain']:10s} | TVL: ${tvl_b:.2f}B | 1d: {d1:+.1f}%")
