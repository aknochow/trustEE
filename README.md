# trustEE

A hardened execution environment for AAP automation: HyperShift, OpenShift,
and Ansible Automation Platform itself.

## What it is

A minimal, non-root container image that Ansible Automation Platform can run
jobs in. It contains ansible-core, ansible-runner, a small pinned collection
set, the `oc` CLI, and nothing else.

The design rules:

- **Everything is pinned.** The base image is referenced by digest, Python
  dependencies come from a hash-locked lock file, and collections are pinned to
  exact versions. There are no version ranges in the image.
- **Nothing is baked in that belongs to an environment.** No cluster CA, no
  environment-specific values, no credentials.
- **It is built to be scanned.** Dependencies are installed so that the
  libraries they link against are visible to image scanners; see
  `requirements.in` for why `psycopg2` is built from source.

## Contents

| Component | Source | Pinned in |
| --- | --- | --- |
| Base image | `registry.access.redhat.com/hi/python:3.12-builder` | `execution-environment.yml` (digest) |
| ansible-core, ansible-runner, Python libraries | PyPI | `requirements.in` / `requirements.txt` (hash-locked) |
| Collections | Ansible Galaxy | `collections-requirements.yml` |
| `oc`, `kubectl` | OpenShift mirror | `execution-environment.yml` (version + SHA-256) |

Runtime properties: runs as uid 1000, working directory `/runner`, `/bin/sh`
present (Ansible requires it), and `/var/lib/awx` owned and writable by the
runtime user so Ansible can create its temporary directory under
`HOME=/var/lib/awx`.

## What it does not include

- **No cluster CA.** Trust comes from the cluster being managed (`spec.ca` /
  `trustedCA`). A baked-in CA would pin the image to one environment.
- **No `hcp` CLI.** It varies per environment and is supplied at runtime, from
  a ConfigMap or an image of its own.

## Build

Requires `ansible-builder` 3.x and `podman`:

```bash
ansible-builder build --container-runtime podman --squash all \
  --tag trustee-ee:smoke --context ./_context --file execution-environment.yml
```

`--squash all` is required. The base image is about 32 filesystem layers and
Podman with `metacopy=on` cannot mount that stack plus the layers this build
adds.

## Smoke test

```bash
python3 scripts/ee_smoke.py --image trustee-ee:smoke
```

The smoke test runs inside the image and asserts the properties above: uid
1000, `/bin/sh`, `/runner` as the working directory, `/var/lib/awx` writable
under `HOME=/var/lib/awx`, ansible-core and ansible-runner at their pinned
versions, every collection in `collections-requirements.yml` at its exact
pinned version, `oc` and `kubectl` present, and an ad-hoc Ansible task running
end to end. Expected versions are read from the repository files, so the image
cannot drift from its definition without the test failing.

CI builds the image and runs this test on every pull request that touches the
definition, the lock files, or the test itself.

## Updating a pin

1. Change the version in `requirements.in` or `collections-requirements.yml`.
2. Regenerate the lock if Python dependencies changed:

   ```bash
   uv pip compile --universal --generate-hashes --python-version 3.12 \
     --no-binary psycopg2 --emit-build-options requirements.in -o requirements.txt
   ```

3. Rebuild and run the smoke test. The smoke test fails if the image and the
   definition disagree, so the pin and the image cannot drift apart silently.
