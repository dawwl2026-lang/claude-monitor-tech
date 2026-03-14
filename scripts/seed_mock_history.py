"""
注入模拟历史数据（用于测试趋势图），模拟过去4周的数据
仅开发测试用，生产环境依赖真实采集数据
"""
import sqlite3
import random
from pathlib import Path
from datetime import datetime, timedelta

ROOT = Path(__file__).parent.parent

def seed_github():
    conn = sqlite3.connect(ROOT / "data" / "p4_github.db")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS github_activity (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            ts          TEXT NOT NULL,
            repo_name   TEXT NOT NULL,
            repo_slug   TEXT NOT NULL,
            commits_4w  INTEGER,
            commits_1w  INTEGER,
            contributors_total INTEGER,
            UNIQUE(ts, repo_slug)
        )
    """)
    repos = [
        ("Ethereum","ethereum/go-ethereum"),
        ("Solana","anza-xyz/agave"),
        ("Bitcoin","bitcoin/bitcoin"),
        ("Arbitrum","OffchainLabs/nitro"),
        ("Optimism","ethereum-optimism/optimism"),
        ("Base","base-org/node"),
        ("Sui","MystenLabs/sui"),
        ("Aptos","aptos-labs/aptos-core"),
    ]
    base_commits = {
        "Ethereum":89, "Solana":5, "Bitcoin":253, "Arbitrum":434,
        "Optimism":130, "Base":10, "Sui":232, "Aptos":201,
    }
    base_contribs = {
        "Ethereum":1219,"Solana":540,"Bitcoin":1294,"Arbitrum":145,
        "Optimism":740,"Base":80,"Sui":492,"Aptos":678,
    }
    base_ts = datetime(2026, 3, 9, 7, 35)
    for weeks_ago in range(4, 0, -1):
        ts = (base_ts - timedelta(weeks=weeks_ago)).strftime("%Y-%m-%dT%H:%M")
        for name, slug in repos:
            noise = random.uniform(0.75, 1.25)
            row = {
                "ts": ts,
                "repo_name": name,
                "repo_slug": slug,
                "commits_4w": int(base_commits.get(name, 50) * noise),
                "commits_1w": int(base_commits.get(name, 50) * noise / 4),
                "contributors_total": base_contribs.get(name, 100) + random.randint(-5, 10),
            }
            conn.execute("""
                INSERT OR IGNORE INTO github_activity
                (ts, repo_name, repo_slug, commits_4w, commits_1w, contributors_total)
                VALUES (:ts, :repo_name, :repo_slug, :commits_4w, :commits_1w, :contributors_total)
            """, row)
    conn.commit()
    conn.close()
    print("GitHub 模拟历史数据注入完成")

def seed_tvl():
    conn = sqlite3.connect(ROOT / "data" / "p4_tvl.db")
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
            UNIQUE(ts, protocol, chain)
        )
    """)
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
    chains = ["Ethereum","Solana","BSC","Tron","Base","Arbitrum","Polygon","Avalanche","Sui","Optimism"]
    base_tvl = {
        "Ethereum":55.54,"Solana":6.60,"BSC":6.04,"Tron":4.06,
        "Base":4.01,"Arbitrum":2.01,"Polygon":1.15,"Avalanche":0.79,"Sui":0.57,"Optimism":0.20,
    }
    base_ts = datetime(2026, 3, 9, 7, 35)
    for weeks_ago in range(4, 0, -1):
        ts = (base_ts - timedelta(weeks=weeks_ago)).strftime("%Y-%m-%dT%H:%M")
        for chain in chains:
            trend = random.uniform(-0.08, 0.12)
            tvl = base_tvl.get(chain, 1.0) * (1 + trend * weeks_ago / 4)
            conn.execute("""
                INSERT OR IGNORE INTO chain_tvl (ts, chain, tvl_usd, change_1d, change_7d)
                VALUES (?, ?, ?, ?, ?)
            """, (ts, chain, tvl * 1e9,
                  round(random.uniform(-3, 5), 2),
                  round(trend * 100, 2)))
    conn.commit()
    conn.close()
    print("TVL 模拟历史数据注入完成")

def seed_btc():
    conn = sqlite3.connect(ROOT / "data" / "p4_btc.db")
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
    base_ts = datetime(2026, 3, 9, 7, 35)
    base_price = 82000
    for weeks_ago in range(4, 0, -1):
        ts = (base_ts - timedelta(weeks=weeks_ago)).strftime("%Y-%m-%dT%H:%M")
        noise = random.uniform(-0.05, 0.05)
        price = base_price * (1 + noise)
        conn.execute("""
            INSERT OR IGNORE INTO btc_price (ts, price_usd, market_cap, volume_24h)
            VALUES (?, ?, ?, ?)
        """, (ts, round(price, 2), round(price * 19.8e6, 2), round(random.uniform(20e9, 40e9), 2)))
    conn.commit()
    conn.close()
    print("BTC 模拟历史数据注入完成")

if __name__ == "__main__":
    seed_github()
    seed_tvl()
    seed_btc()
    print("完成，可运行 python -m src.dashboard.p4_dashboard 查看趋势图")
