#!/usr/bin/env bash
# Daily job for the zh-main branch of augustlies/melo:
#   1. merge upstream aarush-io/melo main into zh-main (stops on conflict, nothing is pushed)
#   2. translate only missing / changed Chinese strings (zh-sync/zh_i18n.py, Codex CLI)
#   3. run the unit tests
#   4. push zh-main; the "zh release" GitHub workflow then builds and publishes the APK
#      whenever upstream's versionName changed.
#
# Needs: git, python3, JDK 21 + Android SDK (local.properties sdk.dir), Codex CLI on PATH,
# XINGCHI_API_KEY in the environment (the caller provides it; this script never prints it),
# and an SSH key with write access to the repository (deploy key), see zh-sync/README.md.
#
# Exit codes: 0 ok / nothing to do, 2 merge conflict, 3 translation or tests failed, 4 push failed.
set -uo pipefail

REPO_DIR=${MELO_ZH_DIR:-$HOME/melo-zh-sync}
LOG_DIR=${MELO_ZH_LOGS:-$HOME/zhsync-logs}/$(date +%Y%m%d-%H%M%S)
DEPLOY_KEY=${MELO_ZH_DEPLOY_KEY:-$HOME/.ssh/melo_deploy}
mkdir -p "$LOG_DIR"
exec > >(tee -a "$LOG_DIR/sync.log") 2>&1
export GIT_SSH_COMMAND="ssh -i $DEPLOY_KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
export ZH_SYNC_LOGDIR="$LOG_DIR/translate"
GIT_ID=(-c user.name="${MELO_ZH_GIT_NAME:-Qinen Dong}" -c user.email="${MELO_ZH_GIT_EMAIL:-augustdqe@gmail.com}")

exec 9>"${REPO_DIR}.lock"
flock -n 9 || { echo "another sync is running"; exit 0; }

cd "$REPO_DIR" || exit 1
echo "== $(date -Is) zh-sync start"
git fetch -q origin zh-main && git fetch -q upstream main || { echo "fetch failed"; exit 1; }
git checkout -q zh-main && git reset -q --hard origin/zh-main && git clean -qfd -e local.properties
start=$(git rev-parse HEAD)

if [ "$(git rev-list --count HEAD..upstream/main)" -gt 0 ]; then
  if ! git "${GIT_ID[@]}" merge -q --no-edit -m "Merge upstream main into zh-main" upstream/main; then
    echo "MERGE CONFLICT with upstream main:"; git diff --name-only --diff-filter=U
    git merge --abort
    echo "Nothing pushed. Resolve by hand (see zh-sync/README.md); the GitHub watchdog opens an issue after 2 days."
    exit 2
  fi
  echo "merged upstream $(git rev-parse --short upstream/main)"
fi

python3 zh-sync/zh_i18n.py sync; trc=$?
python3 zh-sync/zh_i18n.py check > "$LOG_DIR/check.txt" || { echo "zh check failed:"; cat "$LOG_DIR/check.txt"; exit 3; }
[ $trc -eq 3 ] && echo "WARNING: some strings are still untranslated (English fallback); they are retried next run"
if [ -n "$(git status --porcelain -- app/src/main/res zh-sync)" ]; then
  git add -A app/src/main/res zh-sync
  git "${GIT_ID[@]}" commit -q -m "zh: sync translations with upstream"
fi

if [ "$(git rev-parse HEAD)" = "$start" ]; then echo "nothing new"; exit 0; fi

./gradlew --no-daemon -q :app:testPhoneDebugUnitTest > "$LOG_DIR/gradle-test.log" 2>&1 || {
  echo "unit tests failed, nothing pushed:"; tail -40 "$LOG_DIR/gradle-test.log"; exit 3; }

git push -q origin zh-main || { echo "push failed"; exit 4; }
echo "pushed zh-main $(git rev-parse --short HEAD)"
# Keep two weeks of logs.
find "$(dirname "$LOG_DIR")" -mindepth 1 -maxdepth 1 -type d -mtime +14 -exec rm -rf {} +
