#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the weekly compatibility check of the fork, for cron.
#
# Checks the fork as pushed (origin/spaceai/v1.0) against the latest Genesis release and Genesis main (see
# spaceai_upstream_compat.sh), one run at a time, and appends one line per target to weekly.log. A run while another
# holds the GPUs of the check waits for it.
#
# Usage: spaceai_weekly_compat.sh
# Environment: SPACEAI_GPU_WORK (default: ~/.cache/spaceai-gpu)
set -uo pipefail

SCRIPTS="$(cd "$(dirname "$0")" && pwd)"
WORK="${SPACEAI_GPU_WORK:-$HOME/.cache/spaceai-gpu}"
LOG="$WORK/compat/weekly.log"
mkdir -p "$WORK/compat"
cd "$SCRIPTS"
exec 9> "$WORK/compat/weekly.lock"
flock 9

git fetch --quiet origin spaceai/v1.0
for target in "" main; do
    report="$("$SCRIPTS/spaceai_upstream_compat.sh" -b origin/spaceai/v1.0 ${target:+-t "$target"} 2>&1)"
    status=$?
    title="$(printf '%s\n' "$report" | head -1)"
    result="$(printf '%s\n' "$report" | grep -E '^- (result|tests):' | tr '\n' ' ')"
    echo "$(date '+%F %T') exit=$status ${title#\# } ${result}" >> "$LOG"
done
