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

## No environment-specific content

**Decision:** the image contains no cluster CA, no credentials, and no tooling
that exists to serve one particular deployment.

**Why:** each of those turns a general-purpose image into one that has to be
rebuilt per environment, and each one ages differently from the image around it.
Trust belongs to the cluster, which already publishes it (`spec.ca` /
`trustedCA`); credentials belong to the platform; per-deployment binaries belong
to whoever knows the deployment's version.

**Would change if:** a consumer could not get the trust or the binary at runtime
— for example a job that runs before any volume is mounted.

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

## No cluster CLI in the image

**Decision:** the image ships no `oc` and no `kubectl`. Cluster work goes
through `kubernetes.core` and the Python client.

**Why:** both binaries duplicate what the collection already does, and both are
prebuilt Go binaries whose dependency CVEs cannot be rebuilt from this
repository. `oc` alone accounted for twelve dated exceptions in the
vulnerability gate; `kubectl` for another twelve from the same archive. Neither
earned its place: the modules cover cluster objects, patches and waits, and the
only things that genuinely need a binary are administrative verbs
(`oc adm must-gather`, `oc debug node/…`) and playbooks that predate the
modules. No playbook in scope does that.

An execution environment is also the wrong place to pin a client that must
match a cluster version. Supplying it at runtime keeps the image
version-agnostic and moves the skew decision to whoever knows the cluster.

**Would change if:** automation needs an administrative verb with no module
equivalent. Then it belongs in a build variant with its own vulnerability
scope, not in the baseline.

## Two cosign versions: v3 signs, v2 verifies Red Hat's base

**Decision:** sign and attest this repository's images with cosign v3 (v3.1.6
at the time of the decision); verify the Red Hat base image with a separate
cosign v2.5.3, installed as `BASE_COSIGN` alongside it.

**Why:** the two consumers have incompatible requirements, and coupling them
under one version (the previous state) was its own finding. For this
repository's own artifacts, v2 and v3 verify signatures identically (checked
live 2026-12-14 against v2.5.3 and v3.1.6), so signing on v3 costs nothing and
follows the project standard of running current tooling. For the base image,
Red Hat publishes v2-format simple-signing signatures, and cosign v3 cannot
verify them against a pinned public key — verified live against v3.1.6: every
registry-referrers mode (`legacy`, `oci-1-1`) and every tlog/sct flag
combination reports `no matching signatures exist` for a correctly signed
base. v3 `download signature` can still fetch them, so this is a verification
semantics gap, not a storage lookup one.

**Not a pin out of inertia:** re-test on every base-image digest bump and
every cosign major release, and drop the second install the moment Red Hat's
signature format becomes v3-verifiable. Until then a single version forces a
choice between trusting the base check and being able to sign with current
tooling.

`scripts/ee_verify_base.sh` refuses to run its check on anything other than
v2 and says why, so a misconfigured job fails with a clear message rather
than a confusing "unsigned" verdict.

**Would change if:** cosign v3 gains support for verifying Red Hat's
v2-format signatures against a pinned key. Then drop the `BASE_COSIGN_VERSION`
install and the version guard in `ee_verify_base.sh`, and re-verify both the
base image and a published image before merging.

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

## kubernetes.core 7.0.0: the breaking removals are accepted

**Decision:** the image ships `kubernetes.core` 7.0.0. The breaking changes
relative to 6.6.0 — removal of the `helm` `wait_timeout` parameter (use
`timeout`), removal of the `k8s_exec` `return_code` return value (use
`rc`), and removal of `k8s_service` `merge_type=json` support — are
accepted. They will not be back-ported, shimmed, or held below the major to
preserve compatibility.

**Why:** this execution environment is built for a known set of projects,
and none of them use the removed interfaces. Carrying backwards-compatibility
support for parameters no in-scope workload calls would add maintenance cost
without protecting any consumer. The `requires_ansible` floor for 7.0.0 is
`>=2.16.0` (checked against Galaxy), unchanged from 6.6.0 and satisfied by
the pinned `ansible-core` 2.20.12, and the collection installs cleanly on
both architectures with the version asserted exactly by `ee_smoke.py`.

**Would change if:** an in-scope playbook or job template requires one of
the removed interfaces — then either migrate that consumer, or pin the
collection below 7.0.0 as a deliberate, separately reviewed change, never
silently — or the Red Hat-certified collection stream required by the AAP
version in use constrains the major. If so, the pin follows that stream,
the same policy applied to `ansible-core`.
