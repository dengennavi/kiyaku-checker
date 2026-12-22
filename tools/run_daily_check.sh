#!/bin/bash
# 毎日の規約チェック（Windows のタスクスケジューラから呼ぶ）
# 結果（check/status.json）と、最後に動いた日時（check/heartbeat.txt）を毎回 GitHub に送る。
# - 「変更あり」が入っていれば GitHub Actions が失敗し、メールで知らせる（status.json が変わったときだけ動く）
# - heartbeat.txt は結果が変わらない日も毎回送る。毎朝の報告がこれを読み、48 時間より古ければ
#   「規約チェックが止まっている」と知らせる（hq/reports/routines/static-sites-morning.md）
cd /var/www/html/kiyaku-checker || exit 1
LOG=check/last-run.log
mkdir -p check
{
  date
  git pull -q --rebase
  CHROME="/mnt/c/Program Files/Google/Chrome/Application/chrome.exe" python3 tools/check_services.py
  if ! git diff --quiet -- check/status.json check/report.md || [ -n "$(git ls-files --others -- check/status.json)" ]; then
    MSG="規約チェックの結果が変わった（$(date +%F)）"
  else
    MSG="規約チェックが動いた（$(date +%F)、結果は変わらず）"
    echo "no change"
  fi
  git add check/status.json check/report.md check/heartbeat.txt
  if git diff --cached --quiet; then
    echo "nothing to commit（heartbeat が書かれていない＝チェックが最後まで動いていない）"
  else
    git commit -q -m "$MSG" -- check/status.json check/report.md check/heartbeat.txt
    git push -q && echo "pushed"
  fi
} > "$LOG" 2>&1
