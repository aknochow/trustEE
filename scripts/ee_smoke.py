#!/usr/bin/env python3
"""Smoke-test a built trustEE image.

The image advertises specific properties. Each one is asserted here, inside
the image, the way AAP would use it:

  * the container runs as the uid declared in the definition (1000), not root
  * /bin/sh exists (Ansible executes every task through it)
  * the working directory is the one declared in the definition (/runner)
  * HOME=/var/lib/awx exists and is writable, so Ansible can create
    ~/.ansible/tmp, and /etc/passwd is group-writable so an arbitrary
    OpenShift-assigned UID can register itself (relax_passwd_permissions)
  * ansible-core and ansible-runner are present at the pinned versions
  * every collection in collections-requirements.yml is installed at exactly
    the pinned version, with nothing installed beyond the collections those
    declare as their own dependencies
  * oc is present at the pinned version, and kubectl runs and reports a
    client version (it carries the Kubernetes version from the oc release, so
    it is not compared against the oc pin)
  * an ad-hoc Ansible task runs end to end under that HOME, which is the
    failure mode this image is meant to remove

Expected versions and runtime settings are read from the repository files
rather than duplicated here, so the image cannot drift from its own definition
without the smoke test failing. Exits non-zero if any check fails.

Usage:
    python3 scripts/ee_smoke.py --image trustee-ee:smoke
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Runs inside the image. Kept dependency-free: standard library plus the
# ansible commands the image is expected to provide.
CONTAINER_CHECK = r"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile

EXPECTED = json.loads(os.environ["EE_EXPECTED"])
failures = []


def report(ok, label, detail=""):
    detail = f"  ({detail})" if detail else ""
    print(f"  {'PASS' if ok else 'FAIL'}  {label}{detail}")
    if not ok:
        failures.append(label)


def sh(command):
    return subprocess.run(command, capture_output=True, text=True, timeout=120)


def first_line(text):
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return lines[0].strip() if lines else ""


print(f"runtime checks (as {os.uname().machine})")

# Identity: the image must not run as root.
uid = os.getuid()
report(uid == EXPECTED["uid"], f"runs as uid {EXPECTED['uid']}", f"got {uid}")

# Ansible runs every task through /bin/sh. The runtime hi/python image has no
# shell, which is why this image is built on the -builder variant.
report(os.path.exists("/bin/sh"), "/bin/sh present")

# Work directory expected by the definition.
report(
    os.getcwd() == EXPECTED["workdir"],
    f"workdir is {EXPECTED['workdir']}",
    f"got {os.getcwd()}",
)

# AWX injects HOME=/var/lib/awx. It must exist and be writable, or Ansible
# fails to create ~/.ansible/tmp and every task fails.
home = os.environ.get("HOME", "")
report(home == "/var/lib/awx", "HOME is /var/lib/awx", f"got {home}")
writable = os.path.isdir(home) and os.access(home, os.W_OK)
report(writable, f"{home or 'HOME'} is writable")

# The passwd entry must agree, otherwise the image entrypoint replaces an
# injected HOME with whatever /etc/passwd says.
result = sh(["getent", "passwd", "1000"])
entry = result.stdout.strip().split(":") if result.returncode == 0 else []
passwd_home = entry[5] if len(entry) > 5 else ""
report(
    passwd_home == home,
    "passwd home matches HOME",
    f"passwd {passwd_home or 'absent'}, HOME {home}",
)

# relax_passwd_permissions is advertised so an arbitrary OpenShift-assigned UID
# can add itself to /etc/passwd at start. Without a group-writable /etc/passwd
# that fails on a cluster that assigns its own UID.
passwd_mode = os.stat("/etc/passwd").st_mode
report(
    bool(passwd_mode & stat.S_IWGRP),
    "/etc/passwd is group-writable",
    oct(passwd_mode & 0o777),
)
if writable:
    try:
        with tempfile.TemporaryDirectory(dir=home) as tmp:
            created = os.path.isdir(tmp)
        report(created, f"can create a temporary directory in {home}")
    except OSError as exc:
        report(False, f"can create a temporary directory in {home}", str(exc))

# ansible-core, at the pinned version.
result = sh(["ansible", "--version"])
report(result.returncode == 0, "ansible is present", "" if result.returncode == 0 else first_line(result.stderr))
if result.returncode == 0:
    match = re.search(r"\[core (\d+\.\d+\.\d+[^\]]*)\]", result.stdout)
    version = match.group(1) if match else first_line(result.stdout)
    report(
        version == EXPECTED["ansible_core"],
        f"ansible-core is {EXPECTED['ansible_core']}",
        f"got {version}",
    )

# ansible-runner, at the pinned version.
result = sh(["ansible-runner", "--version"])
report(result.returncode == 0, "ansible-runner is present", first_line(result.stderr))
if result.returncode == 0:
    match = re.search(r"(\d+\.\d+\.\d+\S*)", result.stdout)
    version = match.group(1) if match else first_line(result.stdout)
    report(
        version == EXPECTED["ansible_runner"],
        f"ansible-runner is {EXPECTED['ansible_runner']}",
        f"got {version}",
    )

# Python libraries the playbooks import directly.
for module in ("ansible_runner", "kubernetes", "boto3", "psycopg2", "jmespath", "jsonpatch"):
    result = sh([sys.executable, "-c", f"import {module}"])
    report(result.returncode == 0, f"python module importable: {module}", first_line(result.stderr))

# Collections, at the pinned versions, and nothing unaccounted for.
result = sh(["ansible-galaxy", "collection", "list", "--format", "json"])
installed = {}
dependencies = set()
if result.returncode != 0:
    report(False, "ansible-galaxy collection list", first_line(result.stderr))
else:
    listing = json.loads(result.stdout)
    for path, collections in listing.items():
        for name, meta in collections.items():
            installed[name] = meta.get("version")
            # A pinned collection may legitimately pull in its own
            # dependencies; those are declared in its MANIFEST.json.
            namespace, collection = name.split(".", 1)
            manifest = os.path.join(path, namespace, collection, "MANIFEST.json")
            try:
                with open(manifest, encoding="utf-8") as handle:
                    info = json.load(handle).get("collection_info", {})
            except (OSError, ValueError):
                continue
            dependencies.update(info.get("dependencies") or {})

for name, version in sorted(EXPECTED["collections"].items()):
    found = installed.get(name)
    report(found == version, f"collection {name} {version}", f"got {found or 'not installed'}")

unexpected = sorted(set(installed) - set(EXPECTED["collections"]) - dependencies)
report(not unexpected, "no unexpected collections", ", ".join(unexpected))
extra = sorted(dependencies & set(installed))
if extra:
    print(f"        note  collections pulled in as dependencies: {', '.join(extra)}")

# oc and kubectl.
# oc. The client reports several version-ish values (clientVersion.gitVersion
# is a build string like 5.0.0-2026...; kustomizeVersion is unrelated), so the
# release version is read explicitly instead of searching the output for the
# pinned string, which could match a different field and pass for the wrong
# reason.
result = sh(["oc", "version", "--client", "-o", "json"])
report(result.returncode == 0, "oc is present", first_line(result.stderr))
if result.returncode == 0:
    try:
        payload = json.loads(result.stdout)
    except ValueError:
        payload = {}
    version = payload.get("releaseClientVersion") or payload.get(
        "clientVersion", {}
    ).get("gitVersion", "")
    report(
        version == EXPECTED["oc_version"],
        f"oc client is {EXPECTED['oc_version']}",
        f"got {version or 'unparseable'}",
    )

result = sh(["kubectl", "version", "--client", "-o", "json"])
report(result.returncode == 0, "kubectl is present", first_line(result.stderr))
if result.returncode == 0:
    # kubectl carries the Kubernetes version that ships in the oc release, not
    # the oc version (oc 5.0.4 ships kubectl 1.36.5), so it is reported rather
    # than compared against the oc pin. The tarball it comes from is pinned by
    # SHA-256, so the binary itself is already pinned; this only proves the
    # binary runs and reports a version.
    try:
        kubectl_version = json.loads(result.stdout)["clientVersion"]["gitVersion"]
    except (ValueError, KeyError, AttributeError):
        kubectl_version = ""
    report(
        bool(kubectl_version),
        "kubectl reports a client version",
        kubectl_version or "unparseable",
    )

# End to end: run an actual task the way AAP does, with HOME=/var/lib/awx.
result = sh(["ansible", "localhost", "-m", "ansible.builtin.ping"])
report(
    result.returncode == 0,
    "ad-hoc ansible task against localhost succeeds",
    first_line(result.stderr) or first_line(result.stdout),
)

print()
if failures:
    print(f"smoke: {len(failures)} check(s) failed:")
    for failure in failures:
        print(f"  - {failure}")
    sys.exit(1)
print("smoke: ok")
"""


def load_expected() -> dict:
    """Read the expected versions from the repository's own definition files."""
    try:
        import yaml
    except ImportError:
        sys.exit("PyYAML is required to read collections-requirements.yml")

    collections_file = REPO_ROOT / "collections-requirements.yml"
    collections_data = yaml.safe_load(collections_file.read_text())
    collections = {
        entry["name"]: str(entry["version"]) for entry in collections_data["collections"]
    }
    unpinned = [name for name, version in collections.items() if version in ("", "None")]
    if unpinned:
        sys.exit(f"unpinned collections: {', '.join(unpinned)}")

    requirements = (REPO_ROOT / "requirements.in").read_text()
    core = re.search(r"^ansible-core==(\S+)$", requirements, re.MULTILINE)
    runner = re.search(r"^ansible-runner==(\S+)$", requirements, re.MULTILINE)
    if not core or not runner:
        sys.exit("requirements.in must pin ansible-core and ansible-runner exactly")

    definition = (REPO_ROOT / "execution-environment.yml").read_text()
    oc_version = re.search(r"^\s*- ARG OC_VERSION=(\S+)$", definition, re.MULTILINE)
    if not oc_version:
        sys.exit("execution-environment.yml must pin OC_VERSION")

    # uid and workdir are declared in the definition; read them rather than
    # duplicating the values here.
    user = re.search(r"^\s*user:\s*[\"']?(\d+)[\"']?\s*$", definition, re.MULTILINE)
    workdir = re.search(r"^\s*workdir:\s*(\S+)\s*$", definition, re.MULTILINE)
    if not user or not workdir:
        sys.exit("execution-environment.yml must set options.user and options.workdir")

    return {
        "uid": int(user.group(1)),
        "workdir": workdir.group(1),
        "ansible_core": core.group(1),
        "ansible_runner": runner.group(1),
        "collections": collections,
        "oc_version": oc_version.group(1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", required=True, help="image reference to test")
    parser.add_argument(
        "--runtime",
        default="podman",
        help="container runtime to use (default: podman)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=900,
        help="seconds to wait for the container run (default: 900)",
    )
    args = parser.parse_args()

    expected = load_expected()
    print(f"smoke-testing {args.image}")
    print(f"  ansible-core {expected['ansible_core']}, oc {expected['oc_version']}")
    print(f"  collections: {', '.join(sorted(expected['collections']))}")

    command = [
        args.runtime,
        "run",
        "--rm",
        "--env",
        f"EE_EXPECTED={json.dumps(expected)}",
        # Emulate the environment AAP creates for a job.
        "--env",
        "HOME=/var/lib/awx",
        args.image,
        "python3",
        "-c",
        CONTAINER_CHECK,
    ]

    try:
        result = subprocess.run(command, timeout=args.timeout)
    except FileNotFoundError:
        sys.exit(f"container runtime not found: {args.runtime}")
    except subprocess.TimeoutExpired:
        sys.exit(
            f"smoke test timed out after {args.timeout}s for {args.image}; "
            "the container did not exit (a wedged runtime or a prompt)"
        )

    if result.returncode != 0:
        print(f"smoke test failed for {args.image}", file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
