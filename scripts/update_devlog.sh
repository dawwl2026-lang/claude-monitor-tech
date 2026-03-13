#!/bin/bash
# 每5分钟自动更新 monitor-tech 开发日志到 Claude 记忆文件

REPO="/Users/dealphalqh/github/claude-monitor-tech"
MEMORY_FILE="/Users/dealphalqh/.claude/projects/-Users-dealphalqh-github/memory/monitor-tech-dev.md"
NOW=$(date "+%Y-%m-%d %H:%M")

# 采集当前项目状态
GIT_LOG=$(git -C "$REPO" log --oneline -5 2>/dev/null || echo "（无提交记录）")
GIT_STATUS=$(git -C "$REPO" status --short 2>/dev/null || echo "（无变更）")
FILE_TREE=$(find "$REPO" -not -path '*/.git/*' -not -name '.DS_Store' | sort | sed "s|$REPO/||" | head -40)

# 构建更新块内容
UPDATE_BLOCK="<!-- AUTO_UPDATE_START -->
**最后更新：** $NOW

**最近提交：**
\`\`\`
$GIT_LOG
\`\`\`

**工作区变更：**
\`\`\`
${GIT_STATUS:-（无未提交变更）}
\`\`\`

**文件结构：**
\`\`\`
$FILE_TREE
\`\`\`
<!-- AUTO_UPDATE_END -->"

# 替换记忆文件中的自动更新块
perl -i -0pe "s|<!-- AUTO_UPDATE_START -->.*?<!-- AUTO_UPDATE_END -->|$UPDATE_BLOCK|s" "$MEMORY_FILE"
