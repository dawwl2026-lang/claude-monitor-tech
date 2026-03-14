"""
统一配置管理 — 所有可配置项集中于此
环境变量优先，硬编码为默认值
"""

import os
from pathlib import Path

# 项目根目录
ROOT = Path(__file__).parent.parent

# 数据目录（自动创建）
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

# 输出目录（自动创建）
DIST_DIR = ROOT / "dist"
DIST_DIR.mkdir(exist_ok=True)

# 数据库路径
DB_BTC = DATA_DIR / "p4_btc.db"
DB_GITHUB = DATA_DIR / "p4_github.db"
DB_TVL = DATA_DIR / "p4_tvl.db"

# 快照文件
SNAPSHOT_FILE = DATA_DIR / "p4_snapshot.json"
SCHEDULE_FILE = DATA_DIR / "p4_schedule.json"

# 服务器配置
SERVER_PORT = int(os.getenv("P4_PORT", "19527"))

# 部署模式: 1=静态部署（去掉刷新按钮等本地服务器依赖）
STATIC_DEPLOY = os.getenv("STATIC_DEPLOY", "0") == "1"

# GitHub API Token（可选，提升 rate limit 从 60→5000 次/小时）
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")

# API 基础 URL
COINGECKO_BASE = "https://api.coingecko.com/api/v3"
DEFILLAMA_BASE = "https://api.llama.fi"
BINANCE_BASE = "https://api.binance.com/api/v3"
