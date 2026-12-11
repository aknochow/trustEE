# Verifying a published image

Every published image is signed, and its SBOM is attested. Two of those claims
can be checked without trusting this repository's word for it.

## Use cosign v2

All commands here assume **cosign v2**. cosign v3 does not read the signature
location these images use and reports `no matching signatures`, which makes a
correctly signed image look unsigned. If you see that error, check the version
before assuming the image is bad.

## Signature

A release signature is bound to the tag that produced it:

```bash
cosign verify \
  --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/tags/v0.1.0" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/aknochow/trustee-ee:0.1.0
```

An image published from `main` is bound to the branch instead:

```bash
cosign verify \
  --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/heads/main" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/aknochow/trustee-ee:main
```

The identity matters as much as the signature: it is what distinguishes an image
this pipeline built from an image someone else signed with their own workflow.

Prefer verifying a **digest** over a tag in anything automated. A tag can be
moved; a digest cannot.

## What is in the image

The SBOM is attached as an attestation:

```bash
cosign verify-attestation \
  --type spdxjson \
  --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/tags/v0.1.0" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/aknochow/trustee-ee:0.1.0
```

The same SPDX document is uploaded as a build artifact on every run.

## Both architectures are really there

A multi-arch tag is only multi-arch if both architectures made it into the index.
The check the pipeline runs is in the repository and can be run against any
image:

```bash
python3 scripts/ee_manifest_arches.py --image ghcr.io/aknochow/trustee-ee:0.1.0
```

It fails if an expected architecture is absent, and it inspects the digest rather
than a local copy, so it reflects what the registry serves.

## Build provenance

SLSA build provenance is attested on every publish **once this repository is
public**; GitHub refuses to persist attestations for private repositories owned
by a user account. When it is available:

```bash
gh attestation verify oci://ghcr.io/aknochow/trustee-ee@sha256:<digest> \
  --repo aknochow/trustEE
```

A private build is signed and SBOM-attested but not provenance-attested. The
publish run states which of those applied rather than leaving it to inference.
