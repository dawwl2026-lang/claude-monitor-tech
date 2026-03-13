"""
一次性回填 BTC 价格历史数据（365天）
运行: python scripts/backfill_btc_history.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from monitors.btc_price_monitor import backfill, init_db, load_price_history

if __name__ == "__main__":
    init_db()
    count = backfill(days=365)
    df = load_price_history()
    if not df.empty:
        print(f"\n=== 回填结果 ===")
        print(f"  总记录数: {len(df)}")
        print(f"  时间范围: {df['ts'].min()} ~ {df['ts'].max()}")
        print(f"  价格范围: ${df['price_usd'].min():,.0f} ~ ${df['price_usd'].max():,.0f}")
    else:
        print("  数据库为空，请检查网络连接")
