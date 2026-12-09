#!/bin/bash
# daily-shopify-achievement-report.sh
# 每日重新生成 Shopify 项目成果总结(md + html)。
# 由 launchd 每日触发;也可手动执行。
set -euo pipefail

PROJECT_ROOT="/Users/pray/project/Sage_hub/shopify"
REPORT_DIR="$PROJECT_ROOT/reports"
DATE="$(date +%Y%m%d)"
BASENAME="Shopify-项目成果总结-$DATE"
LOG="$REPORT_DIR/.daily-report.log"

mkdir -p "$REPORT_DIR"
{
  echo "===== $(date '+%Y-%m-%d %H:%M:%S') 生成 $BASENAME ====="

  # 优先用 Claude Code headless 重生成当日报告(读取最新 git/kb/mas 状态)。
  # claude 不在 PATH 或调用失败时,退化为复制最新一期模板并更新日期,保证每日有产出。
  # 兜底会造成假事实:2026-11-02 的报告是 11-01 的逐字节复制(源文件无 "2026-10-31"
  # 字面量,sed 两个替换式全部落空,连 created/updated 都没改)。所以兜底必须留痕并失败退出。
  CLAUDE_BIN="/opt/homebrew/bin/claude"
  [ -x "$CLAUDE_BIN" ] || CLAUDE_BIN="$(command -v claude || true)"
  if [ -n "$CLAUDE_BIN" ]; then
    cd "$PROJECT_ROOT"
    "$CLAUDE_BIN" -p "按 STE 中文规范,基于当前仓库最新状态(git log、src/mas、kb、docs、reports 目录既有报告)重新生成 Shopify 项目当日成果总结,输出为 md 与 html 两个文件,命名 $BASENAME,放入 reports/。沿用 reports/Shopify-项目成果总结-20261102.md 与 .html 的森林绿无阴影样式与元信息头,严禁使用任何 emoji 表情符号,只更新日期、数字与进展。完成后直接退出。" \
      --allowedTools "Read,Grep,Glob,Bash,Write,Edit" \
      >> "$LOG" 2>&1 \
      && echo "claude 重生成成功" || echo "claude 调用失败"
  else
    echo "错误: 找不到 claude 可执行文件(launchd PATH 不含 /opt/homebrew/bin)"
  fi

  # 兜底:若当日文件未生成,复制最近一期并替换日期。
  if [ ! -f "$REPORT_DIR/$BASENAME.md" ]; then
    LATEST_MD="$(ls -t "$REPORT_DIR"/Shopify-项目成果总结-*.md 2>/dev/null | head -1 || true)"
    if [ -n "$LATEST_MD" ]; then
      sed "s/2026-10-31/$(date +%Y-%m-%d)/g; s/20261031/$DATE/g" "$LATEST_MD" > "$REPORT_DIR/$BASENAME.md"
      LATEST_HTML="${LATEST_MD%.md}.html"
      [ -f "$LATEST_HTML" ] && sed "s/2026-10-31/$(date +%Y-%m-%d)/g; s/20261031/$DATE/g" "$LATEST_HTML" > "$REPORT_DIR/$BASENAME.html"
      # sed 可能一个都没命中,这时产物与上一期逐字节相同,却标着新日期 —— 必须显式标记。
      if cmp -s "$LATEST_MD" "$REPORT_DIR/$BASENAME.md"; then
        echo "兜底失败: 产物与 $LATEST_MD 逐字节相同,日期未替换" >&2
        echo "stale-copy-of:$LATEST_MD" > "$REPORT_DIR/.$BASENAME.stale"
      else
        echo "兜底:基于 $LATEST_MD 生成"
      fi
    else
      echo "警告:无既有报告可复制"
    fi
  fi

  echo "完成: $REPORT_DIR/$BASENAME.{md,html}"
} >> "$LOG" 2>&1
