#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the test suite of a commit on every NVIDIA GPU of a machine.
#
# Runs the tests of a commit on the CUDA backend from a git worktree of its own, so that editing the checkout during
# the run changes nothing in it. The test workers spread over every visible GPU (see 'pytest_configure' in
# tests/conftest.py). Each commit keeps its own compile cache, which concurrent runs would otherwise corrupt.
#
# Usage: spaceai_gpu_suite.sh [-r REF] [-p fork|full] [-n WORKERS] [-o OUT_DIR] [-d]
#   -r REF      commit, branch or tag to test (default: HEAD)
#   -p PROFILE  'fork': the suites the fork changes, its examples and its validations (default)
#               'full': every test of the default selection
#   -n WORKERS  number of test workers (default: 'auto', the most tests/conftest.py allows on the machine)
#   -o OUT_DIR  where the logs, the JUnit reports and SUMMARY.md go (default: under $SPACEAI_GPU_WORK/runs)
#   -d          run the tests a second time in debug mode ('--dev')
# Environment: PYTHON (default: .venv/bin/python of the checkout), SPACEAI_GPU_WORK (default: ~/.cache/spaceai-gpu)
set -euo pipefail

REF=HEAD
PROFILE=fork
WORKERS=auto
OUT=""
IS_DEV=0
while getopts "r:p:n:o:d" opt; do
    case "$opt" in
        r) REF="$OPTARG" ;;
        p) PROFILE="$OPTARG" ;;
        n) WORKERS="$OPTARG" ;;
        o) OUT="$OPTARG" ;;
        d) IS_DEV=1 ;;
        *) sed -n '5,17p' "$0"; exit 2 ;;
    esac
done
case "$PROFILE" in
    fork) TESTS=(tests/sensors tests/deformable tests/coupling tests/particles tests/grad tests/core/test_recorders.py) ;;
    full) TESTS=(tests) ;;
    *) echo "unknown profile: $PROFILE" >&2; exit 2 ;;
esac

REPO="$(git rev-parse --show-toplevel)"
PYTHON="${PYTHON:-$REPO/.venv/bin/python}"
WORK="${SPACEAI_GPU_WORK:-$HOME/.cache/spaceai-gpu}"
COMMIT="$(git -C "$REPO" rev-parse --short=8 "$REF^{commit}")"
WORKTREE="$WORK/worktrees/$COMMIT"
OUT="${OUT:-$WORK/runs/${COMMIT}_${PROFILE}_$(date +%Y%m%dT%H%M%S)}"
mkdir -p "$OUT" "$WORK/worktrees"
# A rerun into the same directory starts a fresh summary
rm -f "$OUT/durations.txt" "$OUT"/*.xml

if [ ! -d "$WORKTREE" ]; then
    git -C "$REPO" worktree add --detach "$WORKTREE" "$COMMIT" > /dev/null
fi
export QD_OFFLINE_CACHE_FILE_PATH="$WORK/cache/$COMMIT/quadrants"
export GS_CACHE_FILE_PATH="$WORK/cache/$COMMIT/genesis"
# The package is installed in editable mode from the checkout, so the worktree comes first on the path
export PYTHONPATH="$WORKTREE"
cd "$WORKTREE"

{
    echo "commit: $COMMIT ($(git log -1 --format=%s))"
    echo "profile: $PROFILE, workers: $WORKERS, debug pass: $IS_DEV"
    echo "python: $("$PYTHON" -c 'import sys, torch; print(sys.version.split()[0], "torch", torch.__version__)')"
    echo "genesis imported from: $("$PYTHON" -c 'import genesis, os; print(os.path.dirname(genesis.__file__))')"
    nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv,noheader
} > "$OUT/environment.txt"
grep -q "^genesis imported from: $WORKTREE/genesis$" "$OUT/environment.txt" || {
    echo "the tests would import another engine than the worktree" >&2
    exit 1
}

run_pass() {
    local name="$1"
    local workers="$2"
    shift 2
    local start=$SECONDS
    "$PYTHON" -m pytest --backend gpu -n "$workers" -p no:cacheprovider --junitxml="$OUT/$name.xml" "$@" \
        > "$OUT/$name.log" 2>&1 || true
    echo "$name $((SECONDS - start))" >> "$OUT/durations.txt"
}

# The node ids of the failed tests of a pass, from its JUnit report
failed_ids() {
    "$PYTHON" -c '
import sys
import xml.etree.ElementTree as ET

for case in ET.parse(sys.argv[1]).iter("testcase"):
    if case.find("failure") is not None or case.find("error") is not None:
        print(case.get("classname").replace(".", "/") + ".py::" + case.get("name"))
' "$1"
}

# Each pass with its extra options. The failures of a pass then run again on 2 workers: a test that fails among many
# workers and passes on 2 fails under load (GPU memory, OpenGL contexts), which the summary tells apart.
PASSES=("gpu|")
if [ "$IS_DEV" -eq 1 ]; then
    PASSES+=("gpu_dev|--dev")
fi
for entry in "${PASSES[@]}"; do
    read -r -a opts <<< "${entry#*|}"
    run_pass "${entry%%|*}" "$WORKERS" "${opts[@]}" "${TESTS[@]}"
done
if [ "$PROFILE" = fork ]; then
    PASSES+=("examples|-m examples")
    run_pass examples "$WORKERS" -m examples tests/test_examples.py -k "hyperelastic_materials or grasp_data_franka"
fi
for entry in "${PASSES[@]}"; do
    name="${entry%%|*}"
    read -r -a opts <<< "${entry#*|}"
    [ -f "$OUT/$name.xml" ] || continue
    mapfile -t ids < <(failed_ids "$OUT/$name.xml")
    if [ "${#ids[@]}" -gt 0 ]; then
        run_pass "${name}_rerun" 2 "${opts[@]}" "${ids[@]}"
    fi
done

STATUS=0
"$PYTHON" - "$OUT" > "$OUT/SUMMARY.md" << 'EOF' || STATUS=1
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

out = Path(sys.argv[1])
print(f"# GPU test run\n\n```\n{(out / 'environment.txt').read_text()}```\n")
durations = dict(line.split() for line in (out / "durations.txt").read_text().splitlines())
print("| pass | tests | passed | failed | errors | skipped | wall time (s) |")
print("|---|---|---|---|---|---|---|")
failures, missing = {}, []
for name in durations:
    report = out / f"{name}.xml"
    if not report.exists():
        print(f"| {name} | did not run, see {name}.log | | | | | {durations[name]} |")
        missing.append(name)
        continue
    suite = ET.parse(report).getroot()
    suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
    n, f, e, s = (int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped"))
    print(f"| {name} | {n} | {n - f - e - s} | {f} | {e} | {s} | {durations[name]} |")
    failures[name] = {
        f"{case.get('classname')}::{case.get('name')}"
        for case in suite.iter("testcase")
        if case.find("failure") is not None or case.find("error") is not None
    }
real, under_load = [], []
for name, ids in failures.items():
    if name.endswith("_rerun"):
        continue
    for test in sorted(ids):
        is_real = f"{name}_rerun" not in failures or test in failures[f"{name}_rerun"]
        (real if is_real else under_load).append(f"{name}: {test}")
print("\n## Failures\n")
print("\n".join(f"- {t}" for t in real + [f"{m}: the pass did not run" for m in missing]) or "None")
print("\n## Failed under load only (passed again on 2 workers)\n")
print("\n".join(f"- {t}" for t in under_load) or "None")
sys.exit(1 if real or missing else 0)
EOF
cat "$OUT/SUMMARY.md"
echo "results: $OUT"
exit $STATUS
