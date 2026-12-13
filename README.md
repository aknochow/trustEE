# trustEE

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
  runtime. No cluster CLI, no cloud CLI: `kubernetes.core` and `community.okd`
  cover cluster work, and the prebuilt client binaries carried dependency CVEs
  that cannot be fixed from here. The build refuses to produce an image that
  contains one.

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

## Compatibility

This image is designed so that automation talks to clusters through modules:
`kubernetes.core` for objects, patches and waits, and `community.okd`'s
`openshift_auth` for authentication — which matters because OpenShift's
`kubeadmin` cannot authenticate with HTTP Basic, only through the OAuth flow.

Two consequences worth knowing before adopting it:

- **Playbooks that shell out to a cluster CLI will fail.** Any task invoking `oc`
  or `kubectl` exits 127 immediately. Authentication loops are worse: a retrying
  `oc login` fails after roughly thirty minutes of apparent hanging.
- **It is therefore not a drop-in replacement** for OpenShift automation that
  predates the modules. Moving those playbooks to `openshift_auth` plus a
  rendered kubeconfig is the migration, and it happens outside this repository.

If a workflow genuinely needs an administrative client (`oc adm must-gather`,
`oc debug node/…`), it belongs in a private build variant rather than here. The
reasoning is in [`docs/design-decisions.md`](docs/design-decisions.md).

## Use it

```bash
podman pull ghcr.io/aknochow/trustee-ee:latest
```

| Tag | What it is |
| --- | --- |
| `:latest` | The highest non-prerelease release |
| `:X.Y.Z` | A specific release |
| `:main` | The current main branch, rebuilt on every change to the definition |
| `:<tag>-amd64`, `:<tag>-arm64` | The per-architecture images the index points at |

Each tag is a multi-arch index for `linux/amd64` and `linux/arm64`. The package is
private, so pulling requires credentials.

**Verify before you run it.** [`docs/verify.md`](docs/verify.md) has the cosign
and SBOM commands; use cosign v2, since v3 reports `no matching signatures` for
these images even when they are correctly signed.

## Build it

```bash
ansible-builder build --container-runtime podman --squash all \
  --tag trustee-ee:smoke --context ./_context --file execution-environment.yml

python3 scripts/ee_smoke.py --image trustee-ee:smoke
```

[`docs/build.md`](docs/build.md) covers what `ansible-builder` generates and why
there is no Containerfile to edit. [`docs/troubleshooting.md`](docs/troubleshooting.md)
covers the failures people actually hit.

## Contribute

[`CONTRIBUTING.md`](CONTRIBUTING.md) has the commit style, the review gates, and
the checklist for changing a dependency pin. Security issues go through
[`SECURITY.md`](SECURITY.md), not a public issue.

## Licence

Apache-2.0. See [`LICENSE`](LICENSE).

This line exists to test the repository scan gate: ghp_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA
