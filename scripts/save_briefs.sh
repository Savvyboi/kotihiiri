#!/usr/bin/env bash
# Saves the briefs a briefs.yml run has written so far (PLAN.md §20, §23): the wellbeing services
# counties' and the registry municipalities' to R2 (never git, §18.4), the six cities' as a commit
# on the branch. Run after every round and once more at the end of the job, even a cancelled one.
# Expects $SIX, $REGIONS and $TOWNS (space separated place ids) and an rclone remote "r2" when
# there are counties or municipalities.
set -uo pipefail

for c in ${REGIONS:-} ${TOWNS:-}; do
  [ -d "data/$c/briefs" ] && rclone sync "data/$c/briefs" "r2:kotihiiri-data/data/$c/briefs" \
    --checksum --s3-no-check-bucket --fast-list
done

for c in ${SIX:-}; do git add -A "data/$c/briefs" 2>/dev/null || true; done
git diff --cached --quiet && exit 0
git commit -q -m "data: AI briefs $(date -u +%F)"
for _ in 1 2 3; do
  git pull -q --rebase origin "$GITHUB_REF_NAME" && git push -q origin "HEAD:$GITHUB_REF_NAME" && exit 0
  git rebase --abort 2>/dev/null || true
  sleep 10
done
echo "::warning::could not push the briefs commit"
