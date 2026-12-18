# trustEE

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/aknochow/trustEE/badge)](https://scorecard.dev/viewer/?uri=github.com/aknochow/trustEE)

A hardened execution environment for Ansible Automation Platform, built to be
audited, signed and scanned rather than trusted on reputation.

## What it is

A minimal, non-root container image that AAP runs jobs in: ansible-core,
ansible-runner, a small pinned collection set, and the shell tooling Ansible
expects. Nothing else.

The design rules:

- **Everything is pinned.** Base image by digest, Python dependencies from a
  hash-locked lock file, collections at exact versions, workflow actions by
  commit SHA. There are no version ranges in the shipped image.
- **It contains nothing environment-specific.** No cluster CA, no credentials, no
  per-deployment binaries.
- **It is built to be verified.** Every image is signed keyless, its SBOM is
  attested, and a build fails on a fixable HIGH or CRITICAL finding.
- **It is deliberately minimal.** Tooling earns its place or is supplied at
  runtime. No cluster CLI, no cloud CLI, no workload-specific dependencies:
  `kubernetes.core` covers cluster work, and the prebuilt client binaries
  carried dependency CVEs that cannot be fixed from here. The build refuses to
  produce an image that contains one.

## Contents

| Component | Source | Pinned in |
| --- | --- | --- |
| Base image | `registry.access.redhat.com/hi/python:3.12-builder` | `execution-environment.yml` (digest) |
| ansible-core, ansible-runner, Python libraries | PyPI | `requirements.in` / `requirements.txt` (hash-locked) |
| Collections | Ansible Galaxy | `collections-requirements.yml` |

Runtime properties: uid 1000, working directory `/runner`, `/bin/sh` present
(Ansible requires it), `/var/lib/awx` owned and writable by the runtime user so
Ansible can create its temporary directory under `HOME=/var/lib/awx`.

## Security posture

| Control | What it enforces |
| --- | --- |
| Base provenance | Red Hat's signature on the digest-pinned base is verified before anything is built on it |
| Vulnerability gate | Trivy fails the build on fixable HIGH or CRITICAL findings |
| Exceptions | Only via `.trivyignore.yaml`, each with a reason, a narrow scope and an expiry |
| SBOM | syft produces SPDX, uploaded per build and attested to the image |
| Signing | cosign keyless, bound to this repository and workflow, verified in the same run |
| Repository scan | Fails on credentials, internal hostnames, home paths and private IPs |
| Lock consistency | Fails when `requirements.txt` disagrees with `requirements.in` |
| Rebuilds | Weekly, from the unchanged definition, so base image fixes surface without a commit |

Details and the reasoning behind each: [`docs/design-decisions.md`](docs/design-decisions.md).

## Release policy

trustEE tracks **latest** and says so up front. There are no backports, and
pins are not held on end-of-life or vulnerable branches in the name of
compatibility. Consumers lingering on old tags inherit their vulnerabilities;
consumers needing a slower cadence can pin the digest or fork the build
definition. Using trustEE as the base for your own image is a supported,
documented use — see
[`docs/build-your-own.md`](docs/build-your-own.md).

## Compatibility

This image is designed so that automation talks to clusters through modules:
`kubernetes.core` for objects, patches and waits, and the Python client it
drives.

Two consequences worth knowing before adopting it:

- **Playbooks that shell out to a cluster CLI will fail.** Any task invoking `oc`
  or `kubectl` exits 127 immediately. Authentication loops are worse: a retrying
  `oc login` fails after roughly thirty minutes of apparent hanging.
- **It is therefore not a drop-in replacement** for OpenShift automation that
  predates the modules; those playbooks belong in a derived image that adds
  `community.okd` and the OAuth flow they need (see
  [`docs/build-your-own.md`](docs/build-your-own.md)).
- **Workload-specific dependencies are not here.** Cloud provider clients
  (`amazon.aws`, `boto3`), database drivers (`community.postgresql`,
  `psycopg2`) and OpenShift authentication (`community.okd` and its direct
  `requests-oauthlib` pin) were removed: they served a specific consumer, not
  the general-purpose base. Add them in your own derived image — the same
  verify-and-pin discipline applies, and it is a small `Containerfile`. (The
  `requests-oauthlib` library is still installed as a transitive dependency of
  the `kubernetes` client, at the same version it was pinned at — the direct
  pin is what left.)

If a workflow genuinely needs an administrative client (`oc adm must-gather`,
`oc debug node/…`), it belongs in a private build variant rather than here. The
reasoning is in [`docs/design-decisions.md`](docs/design-decisions.md).

## Use it

```bash
# rolling — the highest non-prerelease release
podman pull ghcr.io/aknochow/trustee:latest

# pinned — the most recently published release, per GitHub's /releases/latest
# (:latest follows the HIGHEST version, so a backport can make these differ)
version="$(curl -fsSL https://api.github.com/repos/aknochow/trustEE/releases/latest \
  -H 'Accept: application/vnd.github+json' | jq -r .tag_name | sed 's/^v//')"
: "${version:?could not resolve the latest release — check network/API rate limits}"
podman pull "ghcr.io/aknochow/trustee:${version}"
```

Every tag is a multi-arch index for `linux/amd64` and `linux/arm64`. The
package is public, and pulling anonymously works. `:main` tracks the branch
tip and moves on every change to the image definition — useful for following
development, not for pinning. All tags — the per-architecture images, older
releases, and the publish pipeline's internal `pending-` staging pointers —
are listed on the [packages page](https://github.com/aknochow?tab=packages).

**Verify before you run it.** [`docs/verify.md`](docs/verify.md) has the cosign
and SBOM commands. Signatures verify under any current cosign; the SBOM
attestations are OCI 1.1 referrers and need cosign v3 or newer.

## Build it

```bash
ansible-builder build --container-runtime podman --squash all \
  --tag trustee:smoke --context ./_context --file execution-environment.yml

python3 scripts/ee_smoke.py --image trustee:smoke
```

[`docs/build.md`](docs/build.md) covers what `ansible-builder` generates and why
there is no Containerfile to edit. [`docs/troubleshooting.md`](docs/troubleshooting.md)
covers the failures people actually hit.

## Build on it

trustEE is intended as a base. Two supported ways to extend it — a small
`FROM`-based derived image, or a fork of the whole build definition — plus how
to verify and sign the result:
[`docs/build-your-own.md`](docs/build-your-own.md).

## Contribute

[`CONTRIBUTING.md`](CONTRIBUTING.md) has the commit style, the review gates, and
the checklist for changing a dependency pin. Security issues go through
[`SECURITY.md`](SECURITY.md), not a public issue.

## Licence

Apache-2.0. See [`LICENSE`](LICENSE).
