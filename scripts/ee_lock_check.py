#!/usr/bin/env python3
"""Check that the Python lock agrees with the pins it was compiled from.

requirements.txt is a hash lock generated from requirements.in. The image
installs the lock, so a change to only requirements.in has no effect on the
image — the build silently keeps shipping the old version. That is exactly what
happens when a dependency bot bumps the input file and does not regenerate the
lock, so it is checked here rather than left to review.

Three things are enforced:

  * every requirement in requirements.in is an exact pin (`==`), because a range
    in the input file would resolve to whatever is newest at compile time;
  * every pin in requirements.in appears in the lock at the same version;
  * every distribution in the lock carries at least one hash.

The check is offline and deterministic: it compares the two files as written
rather than recompiling, so it cannot drift with resolver or index changes.

Usage:
    python3 scripts/ee_lock_check.py
    python3 scripts/ee_lock_check.py --requirements-in req.in --lock req.txt
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

REQUIREMENT = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(?P<op>==|>=|~=|<=|>|<)?(?P<version>[^;\\\s]*)")
HASH = re.compile(r"--hash=sha256:[0-9a-f]{64}")


def normalise(name: str) -> str:
    """PEP 503 normalisation, so Jinja2 and jinja2 are the same distribution."""
    return re.sub(r"[-_.]+", "-", name).lower()


def read_pins(path: Path) -> dict[str, str]:
    """Exact pins declared in a requirements input file."""
    pins: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        match = REQUIREMENT.match(line)
        if match:
            pins[normalise(match.group("name"))] = f"{match.group('op') or ''}{match.group('version')}"
    return pins


def parse_input(path: Path) -> tuple[dict[str, str], list[str]]:
    """Return (exact pins, problems) for requirements.in."""
    pins: dict[str, str] = {}
    problems: list[str] = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("-"):
            continue
        match = REQUIREMENT.match(stripped)
        if not match:
            problems.append(f"{path.name}:{number}: unparseable requirement: {stripped}")
            continue
        if match.group("op") != "==" or not match.group("version"):
            problems.append(
                f"{path.name}:{number}: not an exact pin: {stripped} "
                "(use name==version; ranges resolve at compile time)"
            )
            continue
        pins[normalise(match.group("name"))] = match.group("version")
    return pins, problems


def parse_lock(path: Path) -> tuple[dict[str, str], dict[str, int]]:
    """Return (pinned versions, hash counts) for requirements.txt."""
    versions: dict[str, str] = {}
    hashes: dict[str, int] = {}
    current: str | None = None
    for line in path.read_text().splitlines():
        stripped = line.strip()
        match = REQUIREMENT.match(stripped) if stripped and not stripped.startswith(("#", "-")) else None
        if match and match.group("op") == "==":
            current = normalise(match.group("name"))
            versions[current] = match.group("version")
            hashes.setdefault(current, 0)
            continue
        if current and HASH.search(stripped):
            hashes[current] += 1
    return versions, hashes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--requirements-in",
        type=Path,
        default=REPO_ROOT / "requirements.in",
        help="input file with direct pins",
    )
    parser.add_argument(
        "--lock",
        type=Path,
        default=REPO_ROOT / "requirements.txt",
        help="hash-locked output file",
    )
    args = parser.parse_args()

    for path in (args.requirements_in, args.lock):
        if not path.is_file():
            sys.exit(f"missing {path}")

    input_pins, problems = parse_input(args.requirements_in)
    lock_versions, lock_hashes = parse_lock(args.lock)

    for name, version in sorted(input_pins.items()):
        locked = lock_versions.get(name)
        if locked is None:
            problems.append(
                f"{args.requirements_in.name} pins {name}=={version} but the lock does not "
                f"contain it; regenerate {args.lock.name}"
            )
        elif locked != version:
            problems.append(
                f"{name}: {args.requirements_in.name} pins {version} but the lock has {locked}; "
                f"regenerate {args.lock.name}"
            )

    for name, count in sorted(lock_hashes.items()):
        if count == 0:
            problems.append(f"{args.lock.name}: {name} has no hash; the lock is not hash-locked")

    if problems:
        print(f"lock check: {len(problems)} problem(s)")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print(f"lock check: {len(input_pins)} direct pins all match the lock ({len(lock_versions)} distributions, all hashed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
