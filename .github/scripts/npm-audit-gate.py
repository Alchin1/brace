"""Fail on npm advisories that are not in the reviewed allowlist.

Usage: npm audit --package-lock-only --json | python npm-audit-gate.py <dir> <allowlist>

Prints every advisory found, marks each as allowed or new, writes a Markdown table to
$GITHUB_STEP_SUMMARY when set, and exits 1 if any advisory is not allowlisted for <dir>.
Also reports allowlist entries for <dir> that no longer match anything, so they can be removed.
"""

import json
import os
import sys


def load_allowlist(path, directory):
    allowed = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            ghsa, scope, *reason = line.split()
            if scope == "*" or directory in scope.split(","):
                allowed[ghsa] = " ".join(reason)
    return allowed


def advisories(report):
    found = {}
    for vuln in report.get("vulnerabilities", {}).values():
        for via in vuln.get("via", []):
            if isinstance(via, dict) and via.get("url"):
                ghsa = via["url"].rstrip("/").rsplit("/", 1)[-1]
                found[ghsa] = (via.get("name", "?"), via.get("severity", "?"), via.get("title", ""))
    return found


def main():
    directory, allowlist_path = sys.argv[1], sys.argv[2]
    report = json.load(sys.stdin)
    if "error" in report:
        print(f"npm audit failed: {report['error']}", file=sys.stderr)
        return 2
    allowed = load_allowlist(allowlist_path, directory)
    found = advisories(report)
    new = sorted(g for g in found if g not in allowed)
    stale = sorted(g for g in allowed if g not in found)
    label = f"npm audit ({directory})"

    rows = [f"### npm audit: {directory}", "", "| Advisory | Package | Severity | Status |"]
    rows.append("|---|---|---|---|")
    for ghsa in sorted(found):
        name, severity, title = found[ghsa]
        status = "accepted (see SECURITY.md)" if ghsa in allowed else "**NEW**"
        print(f"{ghsa} {name} {severity} {status}: {title}")
        link = f"[{ghsa}](https://github.com/advisories/{ghsa})"
        rows.append(f"| {link} | {name} | {severity} | {status} |")
    if not found:
        rows.append("| none | | | |")
    for ghsa in stale:
        print(f"::notice title={label}::{ghsa} is allowlisted but no longer reported")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("\n".join(rows) + "\n\n")
    for ghsa in new:
        name, severity, title = found[ghsa]
        print(f"::error title={label}::new advisory {ghsa} in {name} ({severity}): {title}")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main())
