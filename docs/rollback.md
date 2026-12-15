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
   back to a digest instead of a tag. Until the first release under
   `ghcr.io/aknochow/trustee` is live, every `<previous-manifest-digest>` is
   an old-package digest: use the `ghcr.io/aknochow/trustee-ee` name in the
   reference below, and in the cosign verify (see the note under Tested).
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

> The rename to `ghcr.io/aknochow/trustee` restarts the version line at
> v0.1.0: when that release is published, it is a different image from
> the pre-rename v0.1.0 recorded below. Until the old
> `ghcr.io/aknochow/trustee-ee` package is removed — which happens once
> the first release under the new name is live and verified — the digest
> blocks below remain valid, pullable rollback targets under the old
> name. After the removal they are the historical record only, and
> usable rollback targets begin with the first release published as
> `ghcr.io/aknochow/trustee`.

`v0.1.0` (2026-12-15, tag at `88ce7186134ce4ebe9fadf2931c3dd5c52c5cba6`) is
that first release: the version-line restart under the new name, with the
same image definition the pre-rename releases carried. Its consumer
verification commands were run live against the published tag (run
49615534160):

```text
ghcr.io/aknochow/trustee:0.1.0       (multi-arch index)  sha256:1421811a41f5bd10ecb71a56fca195ad8c36e13580f8f3e67e7649eecf36e072
  amd64  sha256:8c1181b63111a6df70b2398a60ae0326d2c5c14dbcc8c5fe0498b2dab106a397
  arm64  sha256:a49dac2d6baa4e5cbc7598cd9917333d2d46d7107199f2b831d1d06688081a10
:latest                                same digest as :0.1.0
```

The procedure was first exercised on the **pre-rename** release line,
published under `ghcr.io/aknochow/trustee-ee` — a `v0.1.0` that is a
different image from the restart recorded above, cut 2026-12-11 and
re-cut 2026-12-14 as a correction: the original build predated the
security-remediation merges (#9, #10, #11) and its tag had fallen behind main.
This is a correction, not a re-release — the version number is unchanged and
the current release is the record every future release follows. The tag points
at commit `e29fd3146b8fe0d3f4d610af2273f51d3f3054c9` (main at re-cut time):

```text
ghcr.io/aknochow/trustee-ee:0.1.0     (multi-arch index)  sha256:080adc489d1b35370d484afb606bc2784825744552bf724a634e430a8baf6bbe
  amd64  sha256:027d60a25a3d2cf37f25c5ba795974c7f2070b4aec2c1cee7c82427bf2992bf6
  arm64  sha256:4c82154728ab108d3485f576ff98ceaae55ea7764e7a690fae14ae756aa791a9
:latest                                same digest as :0.1.0
```

`v0.1.1` (2026-12-14, tag at `55a558fb6c4a9976553b3896007b0e00edd72b6d`) changed no
image inputs — it is the same build definition after the CI hardening of #14, so
its digests differ from v0.1.0's only through floating RPM resolution. It is also
the release that exercised the ancestry check and `:latest` promotion live for
the first time:

```text
ghcr.io/aknochow/trustee-ee:0.1.1     (multi-arch index)  sha256:5b66e47cce86bea9aa0dedb595cf033f4fedecec73078ca48adefe09a7c02068
  amd64  sha256:1d03e8987c467f8a3d1d3d5424d592f095f5507b5c17b1e3110f4e275a027652
  arm64  sha256:e173bce030933fd97bd590487e48b00be59e5a20a62ef7491103f5e2b87da31d
:latest                                same digest as :0.1.1
```

`v0.1.2` (2026-12-15, tag at `72337fb73b0350ededf56abbc3640aeb8b41cbc4`) also changed
no image inputs — it versions the signing-stack modernisation of #16 (OCI 1.1
referrer attestations on the index, publish reordered so tags move only after
signing, immutable release tags). First release published through the new
pipeline; the consumer commands in docs/verify.md were verified live against
this tag:

```text
ghcr.io/aknochow/trustee-ee:0.1.2     (multi-arch index)  sha256:5ff865cacc63ca984415a7d703e9c7b1c675b01b45cfadcc1c796b49b5d0316a
  amd64  sha256:699ab9f378511255325c978851911bd2018b8d2ac078de9d0aeed99160425c13
  arm64  sha256:5622395815d83cf4e71b660a2502e85da8e653d798136b1ef977266c893d6336
:latest                                same digest as :0.1.2
```

Before `v0.1.0` there is nothing to roll back to, which is worth stating plainly
rather than implying an older release exists. The superseded 2026-12-11 build's
digests remain pullable by digest (a digest is immutable) but no tag points at
them; they are recorded on the remediation board rather than here, to keep this
document a record of what is published, not of what was replaced.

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
