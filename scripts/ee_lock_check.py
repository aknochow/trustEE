#!/usr/bin/env python3
"""Check that the Python lock agrees with the pins it was compiled from.

requirements.txt is a hash lock generated from requirements.in. The image
installs the lock, so a change to only requirements.in has no effect on the
image — the build silently keeps shipping the old version. That is exactly what
happens when a dependency bot bumps the input file and does not regenerate the
lock, so it is checked here rather than left to review.

Four things are enforced:

  * every requirement in requirements.in is an exact pin (`==`), because a range
    in the input file would resolve to whatever is newest at compile time;
  * every pin in requirements.in appears in the lock at the same version;
  * every distribution in the lock carries at least one hash;
  * every distribution in the lock is reachable from the direct pins through
    the `# via` provenance comments the lock itself carries.

The last one is the reverse direction of the second: a lock that has drifted
from its input can be stale in both directions. A distribution appended to the
lock without being required by anything would ship in the image (the image
installs the lock verbatim) while no pin mentions it; a pin removed from the
input file would keep shipping for the same reason. The `# via` comments name
each locked distribution's parents, so walking that graph from the direct pins
must reach every distribution in the file.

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


def parse_via(path: Path) -> dict[str, set[str]]:
    """Map distribution -> parents named in its '# via' comment block.

    uv writes provenance comments below each pin: `# via parent` on one line,
    or `# via` followed by `#   parent` lines when there are several. A pin
    that comes directly from the input file is recorded as
    `# via -r requirements.in`; that is a file reference, not a distribution,
    so any token starting with `-` is ignored rather than treated as a parent.
    """
    parents: dict[str, set[str]] = {}
    current: str | None = None
    in_via = False
    for line in path.read_text().splitlines():
        stripped = line.strip()
        match = REQUIREMENT.match(stripped) if stripped and not stripped.startswith(("#", "-")) else None
        if match and match.group("op") == "==":
            current = normalise(match.group("name"))
            parents.setdefault(current, set())
            in_via = False
            continue
        if stripped.startswith("# via"):
            in_via = True
            record_parent(parents, current, stripped[len("# via"):].strip())
            continue
        if in_via and stripped.startswith("#"):
            record_parent(parents, current, stripped.lstrip("# ").strip())
        elif stripped and not stripped.startswith("#"):
            in_via = False
    return parents


def record_parent(parents: dict[str, set[str]], current: str | None, token: str) -> None:
    """Add one named parent to the current distribution, ignoring noise."""
    if current is None or not token or token.startswith("-"):
        return
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", token):
        return
    parents[current].add(normalise(token))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root",
        type=Path,
        default=REPO_ROOT,
        help="tree to check (default: the repository this script lives in)",
    )
    parser.add_argument(
        "--requirements-in",
        type=Path,
        default=None,
        help="input file with direct pins (default: <root>/requirements.in)",
    )
    parser.add_argument(
        "--lock",
        type=Path,
        default=None,
        help="hash-locked output file (default: <root>/requirements.txt)",
    )
    args = parser.parse_args()

    root = args.root.resolve()
    if args.requirements_in is None:
        args.requirements_in = root / "requirements.in"
    if args.lock is None:
        args.lock = root / "requirements.txt"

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

    # Reverse direction: every locked distribution must be required by the
    # input pins, through the lock's own `# via` provenance graph. Anything
    # unreachable is either a hand-appended distribution or the leftover of a
    # removed pin whose lock was never regenerated.
    parents = parse_via(args.lock)
    reachable = set(input_pins)
    changed = True
    while changed:
        changed = False
        for child, child_parents in parents.items():
            if child not in reachable and child_parents & reachable:
                reachable.add(child)
                changed = True
    orphans = sorted(set(lock_versions) - reachable)
    for name in orphans:
        problems.append(
            f"{args.lock.name}: {name} is present in the lock but not reachable "
            f"from the pins in {args.requirements_in.name}; regenerate the lock"
        )

    if problems:
        print(f"lock check: {len(problems)} problem(s)")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print(f"lock check: {len(input_pins)} direct pins all match the lock ({len(lock_versions)} distributions, all hashed, all reachable from the pins)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
