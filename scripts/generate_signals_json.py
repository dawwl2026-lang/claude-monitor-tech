"""
生成 signals.json 静态文件 — 供 Netlify 部署使用
逻辑提取自 server.py._handle_api_signals()，保持输出格式完全一致
"""

import json
import sys
from pathlib import Path

# 确保项目根目录在 sys.path
ROOT = Path(__file__).parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import DIST_DIR
from src.signals import build_signals_json


def main():
    output = build_signals_json()
    out_path = DIST_DIR / "signals.json"
    out_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[signals] 已生成 {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
