#!/bin/bash
# 1日1回: 直近の公開投稿から新作を足して push する。変化がなければ何もしない。
# 途中で失敗したら commit せず作業ツリーを戻すので、公開済みページはそのまま残る。
set -euo pipefail
cd "$(dirname "$0")"
exec 9>.git/update.lock
flock -n 9 || { echo "別の更新が実行中"; exit 1; }
PK=9be0be987e28ff62d7cadbd0696b47a87d33c7de3fee4092adafa1b9d683d918
ev=$(mktemp)
cleanup() { rc=$?; rm -f "$ev"; if [ $rc -ne 0 ]; then git reset -q --hard HEAD; git clean -fdq docs; rm -rf build-*; echo "失敗: 公開済みページは変更なし"; fi; }
trap cleanup EXIT
since=$(date -d '7 days ago' +%s)
for r in wss://yabu.me wss://r.kojira.io; do
  timeout 90 nak req -k 1 -a $PK --since "$since" -l 5000 --paginate "$r" >>"$ev" 2>/dev/null </dev/null || echo "取得が不完全: $r"
done
[ -s "$ev" ] || { echo "どのリレーからも取得できない"; exit 1; }
python3 build.py "$ev"
git add -A docs works.json
if git diff --cached --quiet; then
  echo "新作なし"
else
  git commit -qm "漫画を更新 $(TZ=Asia/Tokyo date +%F)"
fi
# 前回pushに失敗した分もここで送る
if [ "$(git rev-parse HEAD)" != "$(git ls-remote origin refs/heads/main | cut -f1)" ]; then
  git push -q origin main && echo "公開した: $(git rev-parse --short HEAD)"
fi
