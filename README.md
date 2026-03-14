# claude-monitor-tech

Crypto 先导信号监控面板 — P4 Dashboard

## 项目定位

多因子先导信号监控系统，追踪主流 Crypto 协议的：
- **开发活动** — GitHub 提交频率、活跃贡献者（数据源：GitHub API + Electric Capital）
- **TVL 动量** — 链上锁仓量变化趋势（数据源：DeFiLlama）
- **BTC 减半周期** — 6 阶段周期定位 + 动态权重调整（数据源：Binance）
- **综合评分** — 三因子加权（TVL 动量 40% + 开发活动 30% + 资本效率 30%，周期感知）

## 项目结构

```
claude-monitor-tech/
├── pyproject.toml              # 依赖管理
├── .env.example                # 配置模板
├── netlify.toml                # Netlify 部署配置
├── src/
│   ├── config.py               # 统一配置管理
│   ├── signals.py              # 结构化信号 JSON 生成
│   ├── server.py               # 本地开发服务器
│   ├── monitors/               # 数据采集器
│   │   ├── btc_price_monitor.py
│   │   ├── github_monitor.py
│   │   └── tvl_monitor.py
│   ├── dashboard/              # 分析引擎 + Dashboard 生成
│   │   ├── p4_analysis.py      # 多因子分析
│   │   ├── p4_dashboard.py     # 静态 HTML 生成
│   │   ├── btc_cycle.py        # BTC 周期引擎
│   │   ├── data_verify.py      # 多源交叉验证
│   │   ├── signal_evaluation.py
│   │   └── change_tracker.py
│   └── schedulers/
│       └── p4_collect.py       # 定时采集调度
├── scripts/
│   ├── generate_signals_json.py  # 生成静态 signals.json
│   ├── backfill_btc_history.py
│   └── seed_mock_history.py
├── dist/                       # 构建输出 (git-ignored)
├── data/                       # SQLite 数据库 (git-ignored)
└── .github/workflows/
    └── daily-deploy.yml        # CI/CD: 每日采集 + 部署
```

## 快速开始

### 安装

```bash
python -m venv .venv

# macOS/Linux
source .venv/bin/activate

# Windows
.venv\Scripts\activate

pip install -e .
```

### 配置（可选）

```bash
cp .env.example .env
# 编辑 .env，设置 GITHUB_TOKEN 以提升 API 限额（60 → 5000 次/小时）
```

### 数据采集 + 生成 Dashboard

```bash
# 采集数据（调用 CoinGecko, GitHub, DeFiLlama API）
python -m src.schedulers.p4_collect

# 生成 Dashboard HTML
python -m src.dashboard.p4_dashboard

# 生成 signals.json
python scripts/generate_signals_json.py
```

### 本地开发服务器

```bash
python -m src.server
# 访问 http://127.0.0.1:19527/p4_dashboard.html
```

## API 端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/signals` | GET | 全量结构化信号 JSON |
| `/refresh` | POST | 触发数据采集 + Dashboard 重新生成 |
| `/p4_dashboard.html` | GET | Dashboard 页面 |

## 部署架构

```
GitHub Actions (每日 08:00 UTC)     Netlify (静态托管)
┌─────────────────────────┐        ┌──────────────────┐
│ 1. 恢复 SQLite 数据库    │ deploy │ CDN + HTTPS      │
│ 2. 数据采集 (5 min)      │──────→│ p4_dashboard.html│
│ 3. 生成 Dashboard        │       │ signals.json     │
│ 4. 生成 signals.json     │       │ Cloudflare Access│
│ 5. 持久化 SQLite         │       └──────────────────┘
└─────────────────────────┘
```

### 部署所需 Secrets

在 GitHub 仓库 Settings > Secrets 中配置：
- `GH_API_TOKEN` — GitHub Personal Access Token
- `NETLIFY_AUTH_TOKEN` — Netlify API Token
- `NETLIFY_SITE_ID` — Netlify Site ID

## 相关项目

- [claude-polymarket](https://github.com/dawwl2026-lang/claude-polymarket) — Polymarket x Kalshi 套利分析
