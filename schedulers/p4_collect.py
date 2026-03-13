"""
P4 每周数据采集调度器
每周一 08:00 运行，采集 GitHub + TVL 数据
系统 crontab: 0 8 * * 1 cd /path && .venv/bin/python schedulers/p4_collect.py
"""

import sys
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from monitors.github_monitor import collect as collect_github
from monitors.tvl_monitor import collect as collect_tvl
from monitors.btc_price_monitor import collect as collect_btc

SCHEDULE_FILE = ROOT / "data" / "p4_schedule.json"


def get_schedule_info():
    """返回上次/下次更新时间"""
    now = datetime.now()
    # 下个周一 08:00
    days_until_monday = (7 - now.weekday()) % 7
    if days_until_monday == 0 and now.hour >= 8:
        days_until_monday = 7
    next_monday = (now + timedelta(days=days_until_monday)).replace(
        hour=8, minute=0, second=0, microsecond=0
    )

    if SCHEDULE_FILE.exists():
        info = json.loads(SCHEDULE_FILE.read_text())
    else:
        info = {"last_run": None}

    info["next_run"] = next_monday.strftime("%Y-%m-%d %H:%M")
    return info


def save_schedule():
    SCHEDULE_FILE.parent.mkdir(exist_ok=True)
    now = datetime.now()
    days_until_monday = (7 - now.weekday()) % 7 or 7
    next_monday = (now + timedelta(days=days_until_monday)).replace(
        hour=8, minute=0, second=0, microsecond=0
    )
    info = {
        "last_run": now.strftime("%Y-%m-%d %H:%M"),
        "next_run": next_monday.strftime("%Y-%m-%d %H:%M"),
    }
    SCHEDULE_FILE.write_text(json.dumps(info, ensure_ascii=False, indent=2))
    return info


def run():
    print(f"[P4采集] 开始 @ {datetime.now().strftime('%Y-%m-%d %H:%M')}")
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
