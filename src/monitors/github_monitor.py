"""
P4 — GitHub 开发者活动监控
追踪主流 Crypto 协议的 GitHub 提交频率、活跃贡献者数
数据源：GitHub Commits List API（精确日期计数，可复现验证）
"""

import json
import requests
import sqlite3
import subprocess
import time
from datetime import datetime, timedelta, timezone

from src.config import DB_GITHUB as DB_PATH, GITHUB_TOKEN


def _curl_get(url: str, headers: dict = None, timeout: int = 15):
    """curl 回退请求，返回 (status_code, json_data, resp_headers)"""
    cmd = ["curl", "-s", "-w", "\n%{http_code}", "--connect-timeout", str(timeout), url]
    if headers:
        for k, v in headers.items():
            cmd.extend(["-H", f"{k}: {v}"])
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 5)
    if result.returncode != 0:
        return None, None, {}
    lines = result.stdout.rsplit("\n", 1)
    body = lines[0] if len(lines) > 1 else result.stdout
    status = int(lines[1]) if len(lines) > 1 else 200
    try:
        data = json.loads(body)
    except Exception:
        data = None
    return status, data, {}


# 监控的核心协议仓库
REPOS = {
    "Ethereum":  "ethereum/go-ethereum",
    "Solana":    "anza-xyz/agave",       # Solana 主仓库已迁移至此
    "Bitcoin":   "bitcoin/bitcoin",
    "Arbitrum":  "OffchainLabs/nitro",
    "Optimism":  "ethereum-optimism/optimism",
    "Base":      "base-org/node",
    "Sui":       "MystenLabs/sui",
    "Aptos":     "aptos-labs/aptos-core",
    "BSC":       "bnb-chain/bsc",
    "Tron":      "tronprotocol/java-tron",
    "Avalanche": "ava-labs/avalanchego",
    "Polygon":   "0xPolygon/cdk",
}

HEADERS = {"Accept": "application/vnd.github+json"}
if GITHUB_TOKEN:
    HEADERS["Authorization"] = f"Bearer {GITHUB_TOKEN}"


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS github_activity (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ts          TEXT NOT NULL,
                repo_name   TEXT NOT NULL,
                repo_slug   TEXT NOT NULL,
                commits_4w  INTEGER,   -- 最近4周提交总数
                commits_1w  INTEGER,   -- 最近1周提交数
                contributors_total INTEGER,
                UNIQUE(ts, repo_slug)
            )
        """)


def fetch_commit_counts(repo_slug: str) -> dict:
    """
    获取最近 4 周和 1 周的精确提交计数。
    使用 Commits List API 一次获取 4 周数据，本地筛选出 1 周子集。
    这样每个 repo 最多 ~5 次分页请求（而非 4w+1w 各自分页）。
    """
    now = datetime.now(timezone.utc)
    since_4w = (now - timedelta(weeks=4)).strftime("%Y-%m-%dT00:00:00Z")
    since_1w = now - timedelta(weeks=1)

    try:
        all_dates = []
        for page in range(1, 11):
            url = (f"https://api.github.com/repos/{repo_slug}/commits"
                   f"?since={since_4w}&per_page=100&page={page}")
            # 先尝试 requests，失败用 curl
            try:
                r = requests.get(url, headers=HEADERS, timeout=15)
                status, commits = r.status_code, r.json() if r.status_code == 200 else None
            except Exception:
                status, commits, _ = _curl_get(url, headers=HEADERS, timeout=15)

            if status == 403:
                print(f"    [rate-limit] {repo_slug} API 限流")
                break
            if status != 200 or not isinstance(commits, list) or not commits:
                break
            for c in commits:
                date_str = c.get("commit", {}).get("committer", {}).get("date", "")
                if date_str:
                    all_dates.append(date_str)
            if len(commits) < 100:
                break
            time.sleep(0.3)

        commits_4w = len(all_dates)
        commits_1w = sum(1 for d in all_dates
                         if datetime.fromisoformat(d.replace("Z", "+00:00")) >= since_1w)

        return {
            "commits_4w": commits_4w,
            "commits_1w": commits_1w,
        }
    except Exception as e:
        print(f"  [github] {repo_slug} commits error: {e}")
        return {}


def fetch_contributors_count(repo_slug: str):
    """获取历史贡献者总数（通过 Link header 判断页数）"""
    import re
    url = f"https://api.github.com/repos/{repo_slug}/contributors?per_page=1&anon=true"
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if "Link" in r.headers:
            link = r.headers["Link"]
            m = re.search(r'[?&]page=(\d+)[^>]*>\s*;\s*rel="last"', link)
            if m:
                return int(m.group(1))
        return len(r.json()) if r.status_code == 200 else None
    except Exception:
        pass
    # curl 回退（需要从 -D 获取 Link header）
    try:
        cmd = ["curl", "-s", "-D", "-", "--connect-timeout", "15", url]
        for k, v in HEADERS.items():
            cmd.extend(["-H", f"{k}: {v}"])
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if result.returncode == 0:
            m = re.search(r'[?&]page=(\d+)[^>]*>\s*;\s*rel="last"', result.stdout)
            if m:
                return int(m.group(1))
    except Exception as e:
        print(f"  [github] {repo_slug} contributors error: {e}")
    return None


def collect():
    init_db()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    results = []

    with sqlite3.connect(DB_PATH) as conn:
        for name, slug in REPOS.items():
            print(f"  采集 {name} ({slug}) ...")
            counts = fetch_commit_counts(slug)
            contribs = fetch_contributors_count(slug)
            row = {
                "ts": ts,
                "repo_name": name,
                "repo_slug": slug,
                "commits_4w": counts.get("commits_4w"),
                "commits_1w": counts.get("commits_1w"),
                "contributors_total": contribs,
            }
            results.append(row)
            try:
                conn.execute("""
                    INSERT OR IGNORE INTO github_activity
                    (ts, repo_name, repo_slug, commits_4w, commits_1w, contributors_total)
                    VALUES (:ts, :repo_name, :repo_slug, :commits_4w, :commits_1w, :contributors_total)
                """, row)
                conn.commit()
            except Exception as e:
                print(f"  [db] insert error: {e}")
            time.sleep(1.2)  # 避免触发限流

    print(f"[github] 采集完成，共 {len(results)} 个协议，时间戳: {ts}")
    return results


def latest_summary() -> list[dict]:
    """读取最新一次采集结果"""
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("""
            SELECT repo_name, repo_slug, commits_4w, commits_1w, contributors_total, ts
            FROM github_activity
            WHERE ts = (SELECT MAX(ts) FROM github_activity)
            ORDER BY commits_4w DESC
        """).fetchall()
    return [
        dict(zip(["name","slug","commits_4w","commits_1w","contributors","ts"], r))
        for r in rows
    ]


if __name__ == "__main__":
    collect()
    for row in latest_summary():
        print(f"  {row['name']:12s} | 近4周:{row['commits_4w']:>5} | 近1周:{row['commits_1w']:>4} | 贡献者:{row['contributors']}")
