# Troubleshooting

Failures that actually occurred while building this image, rather than a list of
things that might one day go wrong.

## `unauthorized: Access to the requested resource is not authorized`

From `registry.access.redhat.com`, on either the signature lookup or a base image
blob during build. The digest and the definition are fine: Red Hat's registry
intermittently answers anonymous requests with 401.

Both the signature check and the build retry once for this reason. If you hit it
manually, retry. If it persists across retries, it is a real authorisation
problem, not a flake.

## `HOME` is not `/var/lib/awx`, or Ansible cannot create `~/.ansible/tmp`

AWX injects `HOME=/var/lib/awx` into job containers. The image creates that
directory, owns it by uid 1000 with mode 0775, and gives uid 1000 an `/etc/passwd`
entry with the same home.

The passwd entry is not incidental. `ansible-builder` leaves uid 1000 out of
`/etc/passwd`, and the image entrypoint then synthesises one pointing at the
workdir, which it prefers over an injected `HOME`. Without the entry,
`HOME=/var/lib/awx` is silently replaced by `/runner`.

The smoke test asserts the entry and `HOME` agree, so this should fail in CI
rather than in a job.

## `error: externally-managed-environment` when installing a package

The base is a RHEL-family image, so the system Python refuses `pip install`
outside a virtualenv. Builds are not affected — `ansible-builder` sets
`PIP_BREAK_SYSTEM_PACKAGES=1` in its stages — but a manual `pip install` in a
container will need `--break-system-packages` or a virtualenv.

## A signature verifies in CI but not locally

Check the cosign major version. cosign v3 reports `no matching signatures` for
these images even when the signature is present and valid; v2 verifies them.
`docs/verify.md` has the commands.

## Provenance attestation is skipped

Expected while this repository is private. GitHub does not persist attestations
for private repositories owned by a user account, so the publish job gated that
step on visibility and emits a notice. It starts running when the repository is
public, with no code change.

## The image has no `oc` and no `kubectl`

By design. Cluster work goes through `kubernetes.core` and the Python client.
Automation that needs a cluster binary should supply it at runtime; see
`docs/design-decisions.md` for the reasoning.

## The vulnerability gate fails on a finding that is not actionable

Add a dated entry to `.trivyignore.yaml`: an `id`, a statement explaining why it
does not apply or cannot be fixed yet, a narrow scope (`paths` or `purls`), and an
`expired_at` date. Do not add a blanket exclusion — the entry exists so the next
person can judge the reasoning, and the expiry exists so it lapses when the
reasoning stops being true.

## `podman` reports the image archive missing when running Trivy on macOS

The `podman` machine shares your home directory, not `/tmp`. Put the archive under
`$HOME` and mount that path instead.
