# claude-monitor-tech

监控技术与开发活动 — Tech & Dev Activity Monitor

## 项目定位

独立于其他项目，专注于：
- 跨平台实时价差监控（Polymarket × Kalshi 等）
- 开发活动追踪与告警
- 定时任务调度与通知

## 项目结构

```
claude-monitor-tech/
├── monitors/          # 各类监控器
├── alerts/            # 告警策略
├── schedulers/        # 定时任务
├── logs/              # 运行日志
├── config.py          # 配置
└── main.py            # 主入口
```

## 快速开始

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## 相关项目

- [claude-polymarket](https://github.com/dawwl2026-lang/claude-polymarket) — Polymarket × Kalshi 套利分析（独立）
