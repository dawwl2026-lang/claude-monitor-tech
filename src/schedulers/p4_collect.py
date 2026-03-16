"""
P4 每日数据采集调度器
每日 08:00 UTC 运行，采集 GitHub + TVL + BTC 数据
GitHub Actions: .github/workflows/daily-deploy.yml
本地 crontab: 0 8 * * * cd /path && .venv/bin/python -m src.schedulers.p4_collect
"""

import json
from datetime import datetime, timedelta, timezone

from src.config import SCHEDULE_FILE
from src.monitors.github_monitor import collect as collect_github
from src.monitors.tvl_monitor import collect as collect_tvl
from src.monitors.btc_price_monitor import collect as collect_btc


def get_schedule_info():
    """返回上次/下次更新时间（每日 08:00 UTC）"""
    now = datetime.now(timezone.utc)
    next_run = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if now.hour >= 8:
        next_run += timedelta(days=1)

    if SCHEDULE_FILE.exists():
        info = json.loads(SCHEDULE_FILE.read_text())
    else:
        info = {"last_run": None}

    info["next_run"] = next_run.strftime("%Y-%m-%d %H:%M UTC")
    return info


def save_schedule():
    SCHEDULE_FILE.parent.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc)
    next_run = now.replace(hour=8, minute=0, second=0, microsecond=0) + timedelta(days=1)
    info = {
        "last_run": now.strftime("%Y-%m-%d %H:%M UTC"),
        "next_run": next_run.strftime("%Y-%m-%d %H:%M UTC"),
    }
    SCHEDULE_FILE.write_text(json.dumps(info, ensure_ascii=False, indent=2))
    return info


def run():
    print(f"[P4采集] 开始 @ {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("  → GitHub 开发者活动...")
    collect_github()
    print("  → DeFiLlama TVL...")
    collect_tvl()
    print("  → BTC 价格...")
    collect_btc()
    info = save_schedule()
    print(f"[P4采集] 完成。下次更新: {info['next_run']}")
    return info


if __name__ == "__main__":
    run()
