# Design decisions

Short records of decisions that are easy to get wrong later. Each one states
what was chosen, why, and what would make it change.

## ansible-core tracks the newest stream Red Hat ships for AAP, not the newest PyPI release

**Decision:** pin the newest ansible-core that Red Hat ships as an execution
environment stream for Ansible Automation Platform. At the time of writing
that is 2.20 (2.20.12).

**Why:** AAP only supports the ansible-core streams it ships (2.16 as the
default, 2.18, and 2.20 from AAP 2.7 onward). An image carrying an ansible-core
outside that set is not a supported configuration for the platform it is meant
to run on, however new it is. The upstream schedule is not a good guide either:

| Stream | Upstream status | Shipped by AAP |
| --- | --- | --- |
| 2.19 | End of life (Nov 2026) | No |
| 2.20 | Supported | Yes, from AAP 2.7 |
| 2.21 | Supported | No |
| 2.22 | Supported | No — also requires Python 3.13+ on the control node |

Newest is not the same as safest. 2.19 would have been the newest thing
available when this image was first sketched, and it is already out of support.

**Would change if:** Red Hat ships a newer stream (bump the pin), or AAP gains
support for a stream this image can run. ansible-core 2.22 and later need
Python 3.13 on the control node, so taking those means moving the base image to
`hi/python:3.13-builder` first. That is a base-image change, not a pin bump.

## psycopg2 is built from source against the system libpq

**Decision:** ship `psycopg2` compiled from source against the base image's
`libpq`, not the `psycopg2-binary` wheel.

**Why:** the wheel statically bundles its own libpq and OpenSSL. Libraries
bundled that way are invisible to image scanners — they are not RPMs and not
Python packages — so a CVE in the bundled copy shows up nowhere. Building
against the system library makes the dependency chain visible to the scanner
and fixes come in with the base image rather than waiting for a wheel rebuild.
The cost is a build toolchain (`gcc`, `python3.12-devel`, `libpq-devel`) in the
build stages only; it is removed before the final image is assembled.

**Would change if:** the build toolchain could not be kept out of the final
image, or a platform we target could not build psycopg2 from source.

## The base image is the `-builder` variant

**Decision:** `hi/python:3.12-builder`, pinned by digest.

**Why:** Ansible runs every task through `/bin/sh`. The runtime `hi/python`
image does not ship a shell, so an execution environment built on it fails at
the first task. The `-builder` variant provides `/bin/sh` (bash), and leaves
enough of a package manager to install the runtime dependencies this image
needs. `ansible-builder` drops to root for the build stages and the final image
is left on uid 1000, which is what AAP expects.

## No cluster CA and no hcp CLI in the image

**Decision:** neither is baked in.

**Why:** both are properties of the environment, not of the runtime. A CA
baked into the image would make it trust exactly one cluster and force a
rebuild per environment; the cluster already provides trust through
`spec.ca` / `trustedCA`. The `hcp` CLI changes on its own schedule and is
supplied at runtime, from a ConfigMap or an image of its own.

**Would change if:** a consumer needed the CA or the CLI at a point in the job
where the cluster or a mounted volume is not available yet.

## uid 1000 has an /etc/passwd entry, with /var/lib/awx as its home

**Decision:** the final image adds `trustee:x:1000:0:...:/var/lib/awx:/bin/bash`
to `/etc/passwd`, and `/var/lib/awx` is created, owned by 1000:0, and mode
0775.

**Why:** ansible-builder leaves uid 1000 with no passwd entry. The image
entrypoint then synthesises one, pointing at the workdir, and prefers the
passwd home over an injected `HOME`. The observable result was that
`HOME=/var/lib/awx`, which AWX sets for every job, was silently replaced by
`HOME=/runner`. Both directories are writable, so nothing broke loudly — but
the image did not do what the platform asked of it, and the failure mode this
project exists to remove would have stayed hidden until a runtime that does not
inject `HOME` showed up.

A missing passwd entry also costs other things that assume a valid POSIX user:
`echo ~1000`, and anything using `getent`.

**Would change if:** ansible-builder starts creating the entry itself, or the
entrypoint changes to prefer an injected `HOME` over the passwd home.

## The oc client's own Go CVEs are dated exceptions, not silent suppressions

**Decision:** the twelve fixable HIGH findings inside the `oc` binary are
carried as per-CVE exceptions in `.trivyignore.yaml`, scoped to
`usr/local/bin/oc` and expiring 2027-03-31.

**Why:** `oc` is a prebuilt Go binary from Red Hat. Its Go dependencies
(`golang.org/x/net`, `x/crypto`, `moby/buildkit`, `sigstore/fulcio`,
`go-git`, `go-jose`, `distribution`, `moby/go-archive`) can only be changed by
Red Hat re-spinning the client; nothing in this repository can rebuild them.
The alternatives were worse: dropping `oc` removes the tool the automation
exists to use, and excluding Go binaries from the scanner entirely would blind
the gate to every future Go binary.

Going back to a 4.x client does not help — a rootfs scan of the clients on the
public mirror gives:

| Client | Fixable HIGH/CRITICAL |
| --- | --- |
| 5.0.4 | 12 |
| 4.22.25 | 17 |
| 4.21.45 | 51 |

Each exception is scoped to the one path, so a finding anywhere else still
fails the build, and each has an expiry: when Red Hat ships a fixed client,
the weekly rebuild picks it up and the entries should be deleted, and if they
are not, they lapse and the gate goes red rather than hiding something newer.

**Would change if:** a newer client ships with clean dependencies (delete the
entries), or the token in use stops being acceptable for the automation (then
the client, not the gate, needs replacing).

## kubectl is not installed, only oc

**Decision:** the image ships `oc` from the OpenShift mirror and not the
`kubectl` that comes in the same archive.

**Why:** `oc` covers the kubectl use cases for OpenShift automation, and the
`kubectl` bundled in the 5.0.4 archive carries twelve fixable HIGH findings in
its Go dependencies (`golang.org/x/net`, `x/crypto`, `moby/buildkit`,
`sigstore/fulcio` and others). Those cannot be updated independently of the
archive, and bumped only when Red Hat re-spins it. Shipping a convenience
binary that keeps the vulnerability gate red is worse than not shipping it:
the alternative is a dozen dated exceptions that would hide the next real
finding in the same binary.

**Would change if:** a later OpenShift client release ships a `kubectl` with
clean Go dependencies, or a consumer genuinely needs `kubectl` as a separate
binary. Either way the gate decides it, not preference.

## Lock drift is a CI failure, not a review responsibility

**Decision:** `scripts/ee_lock_check.py` runs on every pull request and fails
when `requirements.in` and `requirements.txt` disagree, when a direct pin is
not exact, or when a locked distribution has no hash.

**Why:** the image installs the lock. A change to only the input file has no
effect on what ships, so a dependency bump to `requirements.in` without a
regenerated lock looks like a merged upgrade while the image keeps the old
version. That is a silent failure with a security consequence, and it is the
first thing a dependency bot will do once Renovate is enabled. The check is
offline and compares the files as written, so it cannot drift with a resolver
or index change the way a recompile-and-diff would.

**Would change if:** the lock stops being generated from the input file, or a
build step regenerates it and verifies the result during the image build.

## Build provenance is gated on the repository being public

**Decision:** the SLSA provenance attestation and its verification run only when
`github.event.repository.visibility == 'public'`, and a notice is emitted when
they are skipped.

**Why:** not a preference. On the first real publish, `attest-build-provenance`
failed with `Feature not available for user-owned private repositories`, and
the run went red after the image had already been pushed and signed. GitHub
does not persist attestations for private repositories owned by a user
account.

The alternatives were worse: `continue-on-error` would hide a broken provenance
path forever, and removing the step would mean nobody notices it is missing.
An explicit condition plus a notice in the run summary states the actual
posture — signed and SBOM-attested, provenance missing — and turns itself on
with no code change once the repository is public.

**Would change if:** the repository moves to an organisation with GitHub
Advanced Security, or GitHub makes attestations available to private user
repositories. Then drop the condition and verify a real attestation.

## Security scanners run from the base ref, not from the change under review

**Decision:** the repository scan and the lock check execute the copy of the
script from the pull request's base commit, with `--root` pointed at the
checked-out pull request tree.

**Why:** a gate that runs the pull request's own copy of itself can be turned
off by the pull request it is meant to check — add a credential, and edit the
scanner to skip that pattern. The script is the policy, so the policy has to
come from somewhere the change cannot alter. Scanning the pull request tree
with a trusted scanner keeps the check honest.

This does not extend to the smoke test: that gate is testing the image built
from the change, so running it from the change is the point.

One consequence: the change that first introduces a scanner has no trusted
copy to run, because the base commit cannot contain a script it has never seen.
For that one pull request the workflow falls back to the copy under review and
emits a `::warning::` annotation so it is visible rather than quiet. From the
next commit on the base copy exists and the fallback never triggers.

**Would change if:** GitHub provides first-class support for running a
repository-hosted check from the base ref, or these checks are replaced by a
third-party action pinned by digest.

## Publishing is its own workflow, so pull requests never hold write tokens

**Decision:** `ee.yml` builds and gates with `contents: read` only; a separate
`ee-publish.yml` does the same build on `main` and additionally pushes, signs,
attests and verifies, with `packages: write` and `id-token: write`.

**Why:** guarding the publish steps with `if:` narrows which steps run, not
which token the job holds. Every action in a job shares the job token, so a
compromised or careless action in a pull request run would inherit write
permissions it never uses. Permissions that only exist on a run allowed to
publish cannot be abused by a run that is not.

The two files repeat the build steps. A reusable workflow would remove the
duplication, and handing the built image from one job to another would cost a
multi-hundred-megabyte artifact per architecture against a small private-repo
storage quota.

What the duplication costs, stated honestly: a change to a shared input fails
loudly in both, but a gate added to `ee.yml` alone is **not** detected by
`ee-publish.yml`, which would publish without it. Both files must be edited
together, and a change touching only one is a review defect rather than
something CI catches. The gate that would catch it — comparing the shared steps
in the two files — is tracked with the posture-monitoring work.

**Would change if:** GitHub supports per-step credentials, or the build becomes
cheap enough to factor into a reusable workflow without hiding the trust
boundary.

## cosign stays on v2, because v3 cannot see Red Hat's signatures

**Decision:** pin cosign v2.5.3 for base verification and for signing and
verifying the published image.

**Why:** this is not a preference, it is an observed behaviour. Against the
same digest of the same base image, cosign v2.5.3 reports the signatures and
verifies them against Red Hat's key, while cosign v3.1.6 reports
`no matching signatures exist`. A v3 verifier therefore makes a correctly
signed base look unsigned, and the obvious response — turn the check off — is
the wrong one.

`scripts/ee_verify_base.sh` refuses to run on anything other than v2 and says
why, so the failure mode is a clear message rather than a confusing "unsigned
base" error. The same command in the README verifies a published image, so
consumers hit the same behaviour.

**Would change if:** cosign v3 gains support for the signature location these
images use. Then bump the pin in the workflow, drop the version guard, and
re-verify both the base and a published image before merging.

## aiobotocore is deliberately not installed

**Decision:** `amazon.aws` declares `aiobotocore` in its execution environment
requirements, and this image does not install it.

**Why:** only two files in `amazon.aws` import it, both EDA event-source plugins
(`aws_sqs_queue`, `aws_cloudtrail`). No module or action plugin imports it, so
nothing in a job template needs it. It also cannot coexist with current
`boto3`: `aiobotocore` pins `botocore<1.43.118`, while current `boto3` requires
`botocore` 1.44.x, so including it would mean holding `boto3` back a minor
release for a dependency that job templates never load.

**Would change if:** trustEE is used as an EDA decision environment rather than
an execution environment. That means pinning `boto3`, `botocore`, and
`aiobotocore` together at a mutually compatible set and dropping the exclusion
in `execution-environment.yml`.

## The Python lock is universal, not per-architecture

**Decision:** one `requirements.txt`, compiled with `uv pip compile
--universal`, covering both `linux/amd64` and `linux/arm64`.

**Why:** two lock files would drift. A universal lock resolves once and carries
hashes for every platform's artifacts, so the same file is installable on both
architectures and a multi-arch build needs no special case. It has been
verified by installing the lock with `--require-hashes` against both
`x86_64-unknown-linux-gnu` and `aarch64-unknown-linux-gnu` targets.

**Would change if:** a dependency could not be resolved universally, or a
platform-specific pin became unavoidable.
