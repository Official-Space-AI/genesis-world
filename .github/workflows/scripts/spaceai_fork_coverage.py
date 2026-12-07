# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the test coverage of the lines the fork adds or changes.
"""
Report the share of the Python statements the fork adds or changes in 'genesis/' that the tests run.

The statements are those of a coverage JSON report (see spaceai_coveragerc, which leaves out the bodies of the
Quadrants kernels and funcs, whose lines the tracer never sees), restricted to the lines that 'git diff' marks as added
or changed between the upstream commit the fork is based on and HEAD. The report goes to the standard output and, on
GitHub Actions, to the summary of the job.

Usage: spaceai_fork_coverage.py COVERAGE_JSON UPSTREAM_BASE [--fail-under PERCENT]
"""

import argparse
import json
import os
import re
import subprocess
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("coverage_json", help="Coverage report written by 'coverage json'")
    parser.add_argument("upstream_base", help="Upstream commit the fork is based on")
    parser.add_argument("--fail-under", type=float, default=0.0, help="Smallest coverage that passes, in percent")
    args = parser.parse_args()

    diff = subprocess.run(
        ["git", "diff", "--unified=0", args.upstream_base, "HEAD", "--", "genesis/*.py"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    changed_lines = defaultdict(set)
    path = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[len("+++ b/") :] if line != "+++ /dev/null" else None
        elif line.startswith("@@") and path is not None:
            match = re.search(r"\+(\d+)(?:,(\d+))?", line)
            start, count = int(match.group(1)), int(match.group(2) or 1)
            changed_lines[path].update(range(start, start + count))

    with open(args.coverage_json) as file:
        files_report = json.load(file)["files"]
    rows = []
    for path, lines in sorted(changed_lines.items()):
        report = files_report.get(path)
        executed = set(report["executed_lines"]) if report is not None else set()
        missing = set(report["missing_lines"]) if report is not None else set()
        n_statements = len(lines & (executed | missing))
        if n_statements > 0:
            rows.append((path, len(lines & executed), n_statements))
    n_covered = sum(row[1] for row in rows)
    n_statements = sum(row[2] for row in rows)
    percent = 100.0 * n_covered / max(n_statements, 1)

    summary = [
        f"### Coverage of the lines the fork changes: {percent:.1f}% ({n_covered} / {n_statements} statements)",
        "",
        "| File | Covered | Statements | Coverage |",
        "|---|---|---|---|",
    ]
    for path, n_file_covered, n_file_statements in rows:
        summary.append(
            f"| `{path}` | {n_file_covered} | {n_file_statements} | {100.0 * n_file_covered / n_file_statements:.1f}% |"
        )
    print("\n".join(summary))
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a") as file:
            file.write("\n".join(summary) + "\n")
    if percent < args.fail_under:
        raise SystemExit(f"Coverage of the lines the fork changes {percent:.1f}% is below {args.fail_under:.1f}%.")


if __name__ == "__main__":
    main()
