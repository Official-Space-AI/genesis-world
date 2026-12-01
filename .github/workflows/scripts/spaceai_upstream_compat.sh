#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the compatibility of the fork with the latest Genesis.
#
# Replays the commits of the fork onto a newer Genesis, the latest release by default, in a git worktree of its own,
# then runs the GPU test suite of the fork on the result (see spaceai_gpu_suite.sh). The replayed commits stay local.
#
# Usage: spaceai_upstream_compat.sh [-t TARGET] [-b FORK_BRANCH] [-p fork|full]
#   -t TARGET       upstream tag such as v1.6.0, or 'main' (default: the latest release tag)
#   -b FORK_BRANCH  branch holding the commits of the fork (default: spaceai/v1.0)
#   -p PROFILE      profile of the test suite (default: fork)
# Environment: SPACEAI_GPU_WORK (default: ~/.cache/spaceai-gpu)
set -euo pipefail

UPSTREAM_URL=https://github.com/Genesis-Embodied-AI/genesis-world.git
# The upstream release the fork is based on
FORK_BASE=4a8ee4bb
TARGET=""
FORK_BRANCH=spaceai/v1.0
PROFILE=fork
while getopts "t:b:p:" opt; do
    case "$opt" in
        t) TARGET="$OPTARG" ;;
        b) FORK_BRANCH="$OPTARG" ;;
        p) PROFILE="$OPTARG" ;;
        *) sed -n '5,13p' "$0"; exit 2 ;;
    esac
done

REPO="$(git rev-parse --show-toplevel)"
SCRIPTS="$(cd "$(dirname "$0")" && pwd)"
WORK="${SPACEAI_GPU_WORK:-$HOME/.cache/spaceai-gpu}"
mkdir -p "$WORK/compat"

git -C "$REPO" fetch --quiet --no-tags "$UPSTREAM_URL" "+refs/tags/v*:refs/tags/upstream/v*" "+main:refs/remotes/upstream/main"
if [ -z "$TARGET" ]; then
    TARGET="$(git -C "$REPO" tag -l 'upstream/v*' --sort=-v:refname | grep -E '^upstream/v[0-9]+\.[0-9]+\.[0-9]+$' | head -1)"
    TARGET="${TARGET#upstream/}"
fi
if [ "$TARGET" = main ]; then
    TARGET_REF=refs/remotes/upstream/main
else
    TARGET_REF="refs/tags/upstream/$TARGET"
fi
TARGET_COMMIT="$(git -C "$REPO" rev-parse --short=8 "$TARGET_REF^{commit}")"
REPORT="$WORK/compat/${TARGET}_${TARGET_COMMIT}_$(date +%Y%m%dT%H%M%S).md"
COMMITS=($(git -C "$REPO" rev-list --reverse "$FORK_BASE..$FORK_BRANCH"))

{
    echo "# Compatibility of $FORK_BRANCH with Genesis $TARGET ($TARGET_COMMIT)"
    echo
    echo "- fork base: $FORK_BASE, fork commits: ${#COMMITS[@]}"
    echo "- upstream commits since the fork base: $(git -C "$REPO" rev-list --count "$FORK_BASE..$TARGET_COMMIT")"
} > "$REPORT"

if git -C "$REPO" merge-base --is-ancestor "$TARGET_COMMIT" "$FORK_BASE"; then
    echo "- result: the fork is based on this release or a later one, nothing to replay" >> "$REPORT"
    cat "$REPORT"
    exit 0
fi

WORKTREE="$WORK/compat/worktree_${TARGET}"
git -C "$REPO" worktree remove --force "$WORKTREE" 2> /dev/null || true
git -C "$REPO" worktree add --quiet --detach "$WORKTREE" "$TARGET_COMMIT"
# A conflict between the notice of a modified file (the first line, see Apache-2.0 section 4) and an upstream change
# next to it resolves to the notice of the replayed commit followed by the upstream code. Any other conflict stops.
resolve_notices() {
    local path
    for path in $(git -C "$WORKTREE" diff --name-only --diff-filter=U); do
        python3 - "$WORKTREE/$path" << 'EOF' || return 1
import re
import sys

path = sys.argv[1]
text = open(path).read()


def resolve(match):
    ours, theirs = match.group(1).splitlines(True), match.group(2).splitlines(True)
    notices = [line for line in theirs if line.startswith("# Modified by SpaceAI")]
    if len(notices) != 1 or len(theirs) != 1:
        raise SystemExit(1)
    return notices[0] + "".join(line for line in ours if not line.startswith("# Modified by SpaceAI"))


text = re.sub(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", resolve, text, flags=re.S)
open(path, "w").write(text)
EOF
        git -C "$WORKTREE" add "$path"
    done
    GIT_EDITOR=true git -C "$WORKTREE" cherry-pick --continue > /dev/null
}

N_NOTICES=0
for commit in "${COMMITS[@]}"; do
    if git -C "$WORKTREE" cherry-pick --allow-empty "$commit" > /dev/null 2>&1; then
        continue
    fi
    if resolve_notices; then
        N_NOTICES=$((N_NOTICES + 1))
    else
        {
            echo "- result: conflict when replaying $(git -C "$REPO" log -1 --format='%h %s' "$commit")"
            echo "- conflicting files:"
            git -C "$WORKTREE" diff --name-only --diff-filter=U | sed 's/^/  - /'
        } >> "$REPORT"
        git -C "$WORKTREE" cherry-pick --abort
        cat "$REPORT"
        exit 1
    fi
done
REPLAYED="$(git -C "$WORKTREE" rev-parse --short=8 HEAD)"
echo "- replayed every commit: $REPLAYED, $N_NOTICES of them after resolving notice conflicts" >> "$REPORT"

STATUS=0
OUT="$WORK/compat/${TARGET}_${REPLAYED}_tests"
(cd "$REPO" && "$SCRIPTS/spaceai_gpu_suite.sh" -r "$REPLAYED" -p "$PROFILE" -o "$OUT") > /dev/null 2>&1 || STATUS=1
{
    echo "- tests: $([ "$STATUS" -eq 0 ] && echo passed || echo FAILED), see $OUT/SUMMARY.md"
    echo
    cat "$OUT/SUMMARY.md"
} >> "$REPORT"
cat "$REPORT"
exit $STATUS
