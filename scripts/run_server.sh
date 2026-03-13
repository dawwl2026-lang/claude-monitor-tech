#!/bin/bash
# LaunchAgent wrapper - 保证环境变量正确
cd /Users/dealphalqh/github/claude-monitor-tech
exec /Users/dealphalqh/github/claude-monitor-tech/.venv/bin/python \
     /Users/dealphalqh/github/claude-monitor-tech/server.py
