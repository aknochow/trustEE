# Verifying a published image

Every published image is signed, and its SBOM is attested. Two of those claims
can be checked without trusting this repository's word for it.

## Which cosign version

Signatures verify under both cosign v2 and v3 (checked live against v2.5.3
and v3.1.6). The SBOM attestations are published as OCI 1.1 referrers, which
cosign v2 cannot read — v2.5.3 only sees the legacy tag store. Use cosign
v3 or newer (or other referrers-aware tooling) for `verify-attestation`.

## Signature

> `0.1.0` under `ghcr.io/aknochow/trustee` is the post-rename restart of
> the version line. Pre-rename v0.1.0–v0.1.2 artifacts live under
> `ghcr.io/aknochow/trustee-ee` (until that package is removed) and must
> be verified against that name — the two `0.1.0`s are different images,
> and the signing identity alone does not tell you which one you hold.

A release signature is bound to the tag that produced it:

```bash
cosign verify \
  --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/tags/v0.1.0" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/aknochow/trustee:0.1.0
```

An image published from `main` is bound to the branch instead:

```bash
cosign verify \
  --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/heads/main" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/aknochow/trustee:main
```

The identity matters as much as the signature: it is what distinguishes an image
this pipeline built from an image someone else signed with their own workflow.

Prefer verifying a **digest** over a tag in anything automated. A tag can be
moved; a digest cannot.

## What is in the image

The SBOM is attached as attestations. The index — what a tag resolves to —
carries both per-architecture SBOMs, and each per-architecture image carries
its own:

```bash
cosign verify-attestation \
  --type spdxjson \
  --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/tags/v0.1.0" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/aknochow/trustee:0.1.0
```

The same SPDX documents are uploaded as build artifacts on every run. The
publish workflow runs this verification against the published digest *and*
against the published tag, after the tags move, so neither the attestation nor
the tag-resolution path can silently rot. The command requires cosign v3 or
newer: the attestations are OCI 1.1 referrers, which v2 cannot read.

## Both architectures are really there

A multi-arch tag is only multi-arch if both architectures made it into the index.
The check the pipeline runs is in the repository and can be run against any
image:

```bash
python3 scripts/ee_manifest_arches.py --image ghcr.io/aknochow/trustee:0.1.0
```

It fails if an expected architecture is absent, and it inspects the digest rather
than a local copy, so it reflects what the registry serves.

## Build provenance

SLSA build provenance is attested on every publish. The workflow gates the
step on the repository being public (GitHub refuses to persist attestations
for user-owned private repositories) and says so in the run summary when it
skips, so the two always agree:

```bash
gh attestation verify oci://ghcr.io/aknochow/trustee@sha256:<digest> \
  --repo aknochow/trustEE
```
