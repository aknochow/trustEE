#!/usr/bin/env python3
"""Scan the repository for secrets and for internal-only references.

The repository is public-facing. Two classes of mistake are easy to make and
expensive to undo once a commit is public:

  * credential-shaped strings (tokens, keys, private key material), and
  * references that only make sense inside one organisation: internal
    hostnames, absolute home directories, private IP addresses.

This is a lint, not a scanner replacement. It reads tracked files only, skips
binaries, and exits non-zero on any match. Patterns are written so that this
file does not match itself.

Allowlist entries are intentionally explicit and must carry a reason; an
allowlist that is easy to add quietly is worse than none.

Usage:
    python3 scripts/ee_repo_scan.py
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Hostnames that are legitimate in a public repository. Anything ending in a
# Red Hat domain that is not listed here is treated as internal.
PUBLIC_HOSTS = {
    "access.redhat.com",
    "catalog.redhat.com",
    "console.redhat.com",
    "docs.redhat.com",
    "registry.access.redhat.com",
    "registry.redhat.io",
    "security.access.redhat.com",
    "www.redhat.com",
}

# Rules are (name, compiled pattern, description). Written so this file does
# not match its own patterns.
RULES = [
    (
        "private-key",
        re.compile(r"-{5}BEGIN [A-Z ]{0,20}PRIVATE KEY-{5}"),
        "private key material",
    ),
    (
        "aws-access-key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "AWS access key id",
    ),
    (
        "github-token",
        re.compile(r"\b(?:gh[pousr]|github_pat)_[A-Za-z0-9_]{20,}\b"),
        "GitHub token",
    ),
    (
        "slack-token",
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
        "Slack token",
    ),
    (
        "google-api-key",
        re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),
        "Google API key",
    ),
    (
        "home-directory",
        re.compile(r"(?:/Users|/home)/[A-Za-z0-9][A-Za-z0-9._-]+"),
        "absolute home directory path",
    ),
    (
        "private-ip",
        re.compile(
            r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
            r"|192\.168\.\d{1,3}\.\d{1,3}"
            r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
        ),
        "private IP address",
    ),
    (
        "internal-host",
        re.compile(r"\b[a-z0-9][a-z0-9.-]*\.(?:corp|internal|intranet|lan|local)\b"),
        "internal-only hostname",
    ),
]

# Organisational domains whose any-host is internal unless it is a known
# public entry point.
ORG_DOMAIN = re.compile(r"\b([a-z0-9][a-z0-9.-]*\.redhat\.com)\b")

# (rule, path, reason). Keep this empty unless a match is genuinely intended.
ALLOWLIST: dict[tuple[str, str], str] = {}


def tracked_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        ).stdout
    except subprocess.TimeoutExpired:
        sys.exit("git ls-files did not return within 60s; is the index locked?")
    return [root / name for name in out.split("\0") if name]


def is_binary(path: Path) -> bool:
    try:
        return b"\0" in path.read_bytes()[:8000]
    except OSError:
        return True


def scan_file(path: Path) -> list[tuple[str, int, str, str]]:
    findings = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return findings

    for number, line in enumerate(text.splitlines(), 1):
        for name, pattern, description in RULES:
            if pattern.search(line):
                findings.append((name, number, description, line.strip()))

        for match in ORG_DOMAIN.finditer(line):
            host = match.group(1)
            if host in PUBLIC_HOSTS:
                continue
            findings.append(
                ("internal-host", number, f"organisation host {host}", line.strip())
            )
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root",
        type=Path,
        default=REPO_ROOT,
        help="tree to scan (default: the repository this script lives in)",
    )
    args = parser.parse_args()
    root = args.root.resolve()

    failures = 0
    for path in tracked_files(root):
        display = path.relative_to(root).as_posix()
        if is_binary(path):
            continue
        for rule, number, description, line in scan_file(path):
            if (rule, display) in ALLOWLIST:
                continue
            failures += 1
            print(f"{display}:{number}: {rule}: {description}")
            print(f"    {line[:160]}")
    print()
    if failures:
        print(f"repo scan: {failures} finding(s)")
        return 1
    print("repo scan: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
