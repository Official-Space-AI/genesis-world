#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the type check of the modules the fork adds.
#
# Type-checks the modules of the fork and fails on any error missing from the baseline, the errors the patterns shared
# with the rest of Genesis raise (Quadrants annotations, the fields of the sensor metadata set at build time). Line
# numbers are left out of the comparison, so that an edit elsewhere in a file keeps its errors matched.
#
# Usage: spaceai_mypy.sh [--update-baseline]
set -euo pipefail

FILES=(
    genesis/engine/sensors/deformable_contact.py
    genesis/engine/materials/FEM/hyperelastic.py
    genesis/recorders/file_writers.py
    genesis/options/recorders.py
)
BASELINE="$(dirname "$0")/spaceai_mypy_baseline.txt"
PYTHON="${PYTHON:-python}"

ERRORS="$("$PYTHON" -m mypy --ignore-missing-imports --follow-imports=silent --no-error-summary "${FILES[@]}" \
    | grep ': error: ' | sed -E 's/^([^:]+):[0-9]+: /\1: /' | sort || true)"
if [ "${1:-}" = --update-baseline ]; then
    printf '%s\n' "$ERRORS" > "$BASELINE"
    echo "baseline: $(grep -c . "$BASELINE") errors"
    exit 0
fi
NEW="$(comm -23 <(printf '%s\n' "$ERRORS") <(sort "$BASELINE"))"
if [ -n "$NEW" ]; then
    echo "new type errors:"
    echo "$NEW"
    exit 1
fi
echo "no new type error ($(printf '%s\n' "$ERRORS" | grep -c .) in the baseline)"
