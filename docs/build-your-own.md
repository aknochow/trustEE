# Build your own image on top of trustEE

This document is for teams who want to use trustEE as a base and extend it:
additional Python libraries, extra Galaxy collections, an internal CA, or an
administrative client. Both supported approaches are described, along with what
you inherit, what you do not, and how to verify and sign the result.

## Which approach?

| | **Pattern 1 — derive** | **Pattern 2 — fork the definition** |
| --- | --- | --- |
| What | A small `Containerfile`/`Dockerfile` with `FROM ghcr.io/aknochow/trustee` | Your own repo copying the build definition and its discipline |
| Owns | The added layers only | Everything, including rebuilds and re-verification |
| Right for | Adding a package, a collection or a CA on top of a healthy base | Administrative clients, internal tooling, long-lived private EEs |
| Effort | An afternoon | A first build plus ongoing maintenance |

Either way: **trustEE is built to be a base.** That is a supported use, not a
workaround.

## What you inherit, and what you do not

You inherit everything in the published image: the Red Hat supported builder,
ansible-core and ansible-runner, the pinned collection set, `uid 1000`, working
directory `/runner`, the `HOME=/var/lib/awx` behaviour for AAP job containers,
and `/bin/sh`. The verification procedure in [`verify.md`](verify.md) works on
the image you pull.

You do **not** inherit:

- **A signature for your result.** The cosign signature and SBOM attestation
  identify trustEE's exact published bytes. The moment you add a layer, you
  own producing your own signature and evidence for the new image.
- **The vulnerability exceptions.** `.trivyignore.yaml` documents accepted,
  dated exceptions for *upstream* findings. Your added layers are scanned as
  your responsibility, with your exceptions.
- **Maintenance.** Weekly rebuilds, digest bumps and CVE handling are part of
  trustEE's own pipeline. If you fork, you own that cadence.

## Pattern 1 — derive

```dockerfile
# syntax=docker/dockerfile:1
FROM ghcr.io/aknochow/trustee:0.1.0@sha256:<index-digest>

USER root
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt
COPY galaxy-requirements.yml /tmp/galaxy.yml
RUN ansible-galaxy collection install -r /tmp/galaxy.yml
USER 1000
```

This is also how you add back what trustEE deliberately does not ship:
`amazon.aws`, `community.postgresql`, `community.okd` and the clients they
need (`boto3`, `psycopg2`, `requests-oauthlib`). Pin the collections at exact
versions in `galaxy-requirements.yml`, compile your Python additions with
`uv pip compile --universal --generate-hashes --python-version 3.12 \
  --emit-build-options requirements.in -o requirements.txt`, and pin both
`FROM` by digest.

Rules that keep the result trustworthy:

- **Pin `FROM` by digest**, with the version tag for readability. The current
  digest is listed on the releases page; [`verify.md`](verify.md) shows how to
  resolve and verify it. `:latest` exists but is a moving target — reasonable
  for evaluation, wrong for production.
- **Never install from an unpinned index.** Compile your additions with
  `uv pip compile --universal --generate-hashes` and install with
  `--require-hashes`, exactly as trustEE does for its own lock. No ranges.
- **Pin collections to exact versions** in `galaxy-requirements.yml`. Galaxy
  has no checksum mechanism; the exact version is the same guarantee trustEE
  applies to it.
- **Never** `curl | sh`, unpinned `pip`/`npm`/`dnf` installs, or anything in a
  layer that was not reviewed. These are the same gates trustEE enforces on
  itself; hold your derived image to them.
- **Never bake secrets** into layers. Build arguments end up in image history.
  Runtime configuration belongs in the job: AAP credentials, Kubernetes
  secrets, or your platform's equivalent.
- **Build multi-arch** if you need arm64: `buildx build --platform
  linux/amd64,linux/arm64` (or `podman build --all-platforms`). The digest in
  `FROM` is an index; the builder selects the matching platform per
  architecture.

Then verify and sign **your** image before pushing it anywhere a job will run:

```bash
ver=0.1.0   # or your registry path
syft "ghcr.io/<you>/<image>:${ver}" -o spdx-json > sbom.spdx.json
cosign sign --yes "ghcr.io/<you>/<image>:${ver}"          # keyless, your identity
cosign attest --yes --predicate sbom.spdx.json --type spdxjson \
  "ghcr.io/<you>/<image>:${ver}"
```

Your trust chain then reads: Red Hat signs the base → trustEE is published,
signed and verified → your derived image is published, signed and verified.
Each hop is checkable with cosign; [`verify.md`](verify.md) documents the
commands to adapt.

## Pattern 2 — fork the definition

This is the pattern for organisational EEs: administrative clients, internal
CA bundles, internal mirrors. Copy, then adapt:

- `execution-environment.yml` — the builder definition; substitute your base
  if you must, but the Red Hat builder is the tested path.
- `requirements.in` / `requirements.txt` — regenerate the lock with
  `uv pip compile --universal --generate-hashes`, and wire in a lock-consistency
  check so the lock can never silently drift from the input (see
  `scripts/ee_lock_check.py`).
- `collections-requirements.yml`, `scripts/ee_smoke.py` — exact-version
  assertions on what the image actually ships.
- `scripts/ee_repo_scan.py` — the credential/hostname scan gate.
- `.github/workflows/` — weekly rebuild, verify-then-sign on publish, and a
  dependency-bump bot (see `renovate.json`) proposing changes through the same
  review gate you apply to your own code.
- `docs/design-decisions.md` — read this before deleting anything. Every
  surprising absence in trustEE (no cluster CLI, no workload-specific
  dependencies, no EOL pins held for compatibility) is a decision there.
  Delete the ones you do not adopt, keep the reasons for the ones you do.

Re-derive `.trivyignore.yaml` from the first scan of *your* image. Keep only
exceptions you can justify, each with a reason and an expiry, or delete it
entirely and fix findings as they arrive — that is the intended state.

## The release philosophy you are opting into

trustEE tracks **latest**, deliberately. There are no backports, and pins are
not held on end-of-life or vulnerable branches to protect compatibility. When a
dependency ships a fix, the image follows promptly; when something is
deliberately unsupported, it is documented, not carried.

Two honest consequences:

- **Old tags are not maintained.** They remain pullable but receive nothing,
  and a stale tag will eventually fail its own vulnerability gate for its
  consumers. If you adopt trustEE, plan to bump with releases, or pin the
  digest and bump on your own schedule.
- **Compatibility is the consumer's choice.** If your organisation needs a
  slower cadence, Pattern 2 gives you exactly that — at the cost of owning
  rebuilds and re-verification yourself.

## Verifying a derived image

Same three steps as [`verify.md`](verify.md), pointed at your repository and
your keyless identity regexp: check the signature on the image you built (or
pulled), read its SBOM attestation, and run `trivy image` to see what *your*
layers added. Do not skip the third — it is the only step that sees your code.

## FAQ

**Can I add `oc` or `kubectl`?** Yes. That is what Pattern 1 and 2 exist for.
You then own those binaries' CVEs, the re-scan cadence, and the justification
for carrying them — the same trade trustEE declined in its baseline.

**Can I point the EE at an internal mirror?** Yes, in Pattern 2, via your own
`requirements.in` sources or a build-time index URL. Do it in your fork, not
with registry rewrites that defeat signature verification.

**Can I pin trustEE longer than its releases?** Yes: pin the digest. Nothing
forces you onto `:latest`, and nothing will refresh it for you either.

**Should I use `trustee:latest` in production?** No. Pin the version tag and
the digest, and bump deliberately.
