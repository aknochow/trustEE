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
| `oc` | OpenShift mirror | `execution-environment.yml` (version + SHA-256) |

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
pinned version, `oc` present, and an ad-hoc Ansible task running
end to end. Expected versions are read from the repository files, so the image
cannot drift from its definition without the test failing.

CI builds the image and runs this test on every pull request that touches the
definition, the lock files, or the test itself.

## Security gates

Every build has to clear these before anything is published:

| Gate | What it enforces |
| --- | --- |
| Base signature | `scripts/ee_verify_base.sh` checks Red Hat's signature on the digest-pinned base against a vendored key before the image is built |
| Smoke test | The image's advertised properties, asserted inside the image |
| Vulnerability gate | Trivy, failing on fixable HIGH or CRITICAL findings |
| Repository scan | `scripts/ee_repo_scan.py` fails on credential-shaped strings, internal-only hostnames, home directory paths, and private IPs |
| Lock consistency | `scripts/ee_lock_check.py` fails if `requirements.txt` disagrees with `requirements.in`, or if a direct pin is not exact |
| SBOM | syft produces an SPDX document, uploaded per build and attested to the image |
| Build provenance | `actions/attest-build-provenance` attests how the published image was built, stored with GitHub and pushed to the registry. Runs once the repository is public: GitHub does not persist attestations for user-owned private repositories |

Exceptions to the vulnerability gate live in `.trivyignore.yaml`. Each one
needs a reason, a narrow scope, and an `expired_at` date, so an exception stops
applying on its own instead of quietly becoming permanent.

A weekly scheduled build re-runs the image gates against the unchanged
definition, so base image fixes surface even when nothing in the repository
changed.

The repository scan runs on every pull request and every push to `main`, with
no path filter, because a credential can land in any file. The image gates run
when something that affects the image changes.

## Publishing

`main` publishes to `ghcr.io/aknochow/trustee-ee`:

| Tag | What it is |
| --- | --- |
| `:main` | Multi-arch index for `linux/amd64` and `linux/arm64`, assembled from the two per-arch digests |
| `:<version>` | The same shape for a release, e.g. `:0.2.0` |
| `:latest` | Follows the newest release, never a `main` build and never a pre-release |
| `:<tag>-amd64`, `:<tag>-arm64` | The per-architecture images the index points at, kept because they are useful when debugging one architecture |

The index is created only after both architectures have published, so a
multi-arch tag cannot exist with one architecture missing. Every image is signed
keyless with the workflow's GitHub Actions identity, has its SBOM attested, and
is smoke-tested *after* being pushed — the published artifact is what gets
tested, not just the local build. Signatures are verified again in the same run,
and the index is verified to contain both architectures.

## Releases

Tag `vX.Y.Z` and publish a GitHub Release; the tag is what backs the version.
The tag must be `vX.Y.Z` or `vX.Y.Z-<prerelease>` — the workflow rejects anything
else, which also makes `vmain` and `vlatest` unusable, since either would
otherwise overwrite a production tag. A release does what a `main` push does — build, gate, smoke-test the published
image, sign, attest, assemble and verify the index — and additionally:

- publishes `:X.Y.Z`, and moves `:latest` to that digest only when the release is
  a pre-release-free *and* the highest version — a backport published after a
  newer release does not move `:latest` backwards;
- generates a changelog from conventional commits with `git-cliff` and appends it
  to the release body. It is not committed to the repository, so a release never
  rewrites `main` outside a pull request;
- binds the signature to the release ref, so a consumer can verify against the
  tag rather than against a moving branch.

A release signature is verified with the tag as the identity:

```bash
cosign verify \
  --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/tags/v0.2.0" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/aknochow/trustee-ee:0.2.0
```

See [`docs/rollback.md`](docs/rollback.md) for what to record and how to roll
back to a previous digest.

Verify a published image before trusting it:

```bash
cosign verify \
  --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/heads/main" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/aknochow/trustee-ee@sha256:<digest>
```

Verify the build provenance as well, which binds the digest to the workflow,
repository and commit that produced it. This is available once the repository is
public; GitHub refuses to persist attestations for user-owned private
repositories, so a private build is signed and SBOM-attested but not
provenance-attested:

```bash
gh attestation verify oci://ghcr.io/aknochow/trustee-ee@sha256:<digest> \
  --repo aknochow/trustEE
```

Use cosign v2. cosign v3 does not read the signature location Red Hat and GHCR
use for these images and reports `no matching signatures`, which makes a
correctly signed image look unsigned.

## Updating a pin

1. Change the version in `requirements.in` or `collections-requirements.yml`.
2. Regenerate the lock if Python dependencies changed:

   ```bash
   uv pip compile --universal --generate-hashes --python-version 3.12 \
     --no-binary psycopg2 --emit-build-options requirements.in -o requirements.txt
   ```

3. Rebuild and run the smoke test. The smoke test fails if the image and the
   definition disagree, so the pin and the image cannot drift apart silently.

`oc` is bumped by hand: the version and the per-architecture SHA-256 values are
build arguments in `execution-environment.yml` and must be updated together,
which the build enforces by checking the published checksum before installing.

`renovate.json` covers the base image digest, collection versions, Python pins,
and the scanner versions. Renovate only acts once its app is installed on the
repository; until then those pins are bumped by hand. A Renovate PR that bumps
`requirements.in` without regenerating `requirements.txt` fails CI: the image
installs the lock, not the input file, so the two are checked against each
other on every pull request.
