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
   ghcr.io/aknochow/trustee@sha256:<previous-manifest-digest>
   ```

   In AAP this is the Execution Environment image field. A digest is immutable,
   so nothing can repoint it afterwards — which is the whole point of rolling
   back to a digest instead of a tag.
3. Verify the image is the one that was published, before running jobs with it:

   ```bash
   cosign verify \
     --certificate-identity "https://github.com/aknochow/trustEE/.github/workflows/ee-publish.yml@refs/tags/v0.1.0" \
     --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
     ghcr.io/aknochow/trustee@sha256:<previous-manifest-digest>
   ```

   A release digest was signed under the tag that produced it — `@refs/tags/vX.Y.Z`
   with the release's own tag — never under `@refs/heads/main`; the workflow
   builds the identity from `github.ref`, which is the tag during a release.
   Use the tag of the release you are rolling back to.

   The `@refs/heads/main` identity applies to `:main` digests only, i.e. a
   digest recorded from a main-branch publish rather than a release.
   docs/verify.md shows both identities and is the reference for the
   general case.

   Use the newest cosign available to you. Both v2 and v3 verify these
   signatures (the repository's own signing and verification runs on v3); the
   cosign v2 pin that used to appear here applied to Red Hat's base-image
   signatures, not to these images.
4. Run one job against the rolled-back environment before declaring it healthy.
   A signature proves provenance, not that the previous image still behaves well
   against the current cluster.

## Tested

`v0.1.0` (2026-12-15, tag at `88ce7186134ce4ebe9fadf2931c3dd5c52c5cba6`) is
the first release of this package. Its consumer verification commands were
run live against the published tag (run 49615534160):

```text
ghcr.io/aknochow/trustee:0.1.0       (multi-arch index)  sha256:1421811a41f5bd10ecb71a56fca195ad8c36e13580f8f3e67e7649eecf36e072
  amd64  sha256:8c1181b63111a6df70b2398a60ae0326d2c5c14dbcc8c5fe0498b2dab106a397
  arm64  sha256:a49dac2d6baa4e5cbc7598cd9917333d2d46d7107199f2b831d1d06688081a10
:latest                                same digest as :0.1.0
```

Before `v0.1.0` there is nothing to roll back to, which is worth stating plainly
rather than implying an older release exists.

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
