# Rollback

Every published image is signed, so a rollback is "run the previous digest",
not "rebuild and hope". Nothing is ever overwritten: a digest is immutable, and
a tag is only a pointer to one.

## What to record for every release

For each release, record three things (the publish workflow writes them to the
run summary):

| Value | Where it comes from |
| --- | --- |
| Release tag, e.g. `v0.2.0` | The GitHub Release |
| Manifest digest | `Publish :main manifest` / release job summary |
| Per-arch digests | Each `Publish EE (<arch>)` job summary |

The manifest digest is the one to pin. It is what a consumer pulls, and it
resolves to the per-arch digests that were signed and smoke-tested.

## Roll back

1. Pick the digest to go back to. For a previous release that is the manifest
   digest recorded for that release; the tag also works, but a digest cannot be
   moved.
2. Point the execution environment at it by digest rather than by moving tag:

   ```text
   ghcr.io/aknochow/trustee-ee@sha256:<previous-manifest-digest>
   ```

   In AAP this is the Execution Environment image field. A digest is immutable,
   so nothing can repoint it afterwards — which is the whole point of rolling
   back to a digest instead of a tag.
3. Verify the image is the one that was published, before running jobs with it:

   ```bash
   cosign verify \
     --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/heads/main" \
     --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
     ghcr.io/aknochow/trustee-ee@sha256:<digest>
   ```

   Use cosign v2; v3 reports `no matching signatures` for these images, which
   makes a correctly signed image look unsigned.
4. Run one job against the rolled-back environment before declaring it healthy.
   A signature proves provenance, not that the previous image still behaves well
   against the current cluster.

## Tested

The procedure was exercised against the `:main` manifest on 2026-12-11:

```text
ghcr.io/aknochow/trustee-ee:main      (multi-arch index)
  amd64  sha256:781b690125a2b6575a04a5daefa102ad79311ab9450762ccbeb48be706b51315
  arm64  sha256:612ec49a0aed809a6e683635895e84f7e3a603d94448261ad7773c97276cc996
```

Verifying a specific digest with cosign, and confirming the index contains both
architectures with `scripts/ee_manifest_arches.py`, are both exercised by the
publish workflow on every run. Pinning a previous digest in AAP and running a
job against it is exercised once a versioned release exists, and belongs to the
rollout work.

## What rollback does not cover

- **Registry availability.** If GHCR is unreachable, no tag or digest helps.
  Keeping a pulled copy locally is an availability decision, not a release one.
- **Base image drift.** Rolling the EE back does not roll back the cluster it
  manages.
