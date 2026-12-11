#!/usr/bin/env python3
"""Assert that a published image index really contains the expected platforms.

A multi-arch manifest is only multi-arch if both architectures made it into the
index. `podman manifest create` will happily produce an index with one entry if
one `add` silently resolved to the same digest, and a consumer pulling the other
architecture then gets a confusing "no match for platform" error at pull time
rather than a failed release.

This checks the index after it is pushed, so the claim is verified against what
the registry actually serves rather than against the intent of the script that
published it.

Usage:
    python3 scripts/ee_manifest_arches.py --image ghcr.io/owner/image:main
    python3 scripts/ee_manifest_arches.py --image ref --expect amd64,arm64,s390x
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys


def inspect_index(runtime: str, image: str) -> dict:
    result = subprocess.run(
        [runtime, "manifest", "inspect", image],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if result.returncode != 0:
        sys.exit(f"could not inspect {image}: {result.stderr.strip()}")
    try:
        return json.loads(result.stdout)
    except ValueError:
        sys.exit(f"unparseable manifest for {image}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", required=True, help="image reference to inspect")
    parser.add_argument(
        "--expect",
        default="amd64,arm64",
        help="comma-separated architectures that must be present (default: amd64,arm64)",
    )
    parser.add_argument("--runtime", default="podman", help="container runtime to use")
    args = parser.parse_args()

    expected = [item.strip() for item in args.expect.split(",") if item.strip()]
    data = inspect_index(args.runtime, args.image)

    entries = data.get("manifests") or []
    if not entries:
        sys.exit(
            f"{args.image} is not an image index (no manifests list). "
            "A single-architecture image cannot serve both platforms."
        )

    archs: dict[str, str] = {}
    for entry in entries:
        platform = entry.get("platform") or {}
        arch = platform.get("architecture")
        digest = entry.get("digest")
        if arch and digest:
            archs[arch] = digest

    if not archs:
        sys.exit(f"{args.image} index has no platform information")

    missing = [arch for arch in expected if arch not in archs]
    if missing:
        print(f"{args.image} is missing: {', '.join(missing)}", file=sys.stderr)
        print(f"  present: {', '.join(sorted(archs))}", file=sys.stderr)
        return 1

    print(f"{args.image} index contains {', '.join(sorted(archs))}")
    for arch in expected:
        print(f"  {arch}: {archs[arch]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
