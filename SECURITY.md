# Security policy

## Reporting a vulnerability

Open a private report through GitHub's **Report a vulnerability** button on the
Security tab of this repository. If that is unavailable, contact the maintainer
listed in `CODEOWNERS` directly rather than opening a public issue.

Please include:

- the image tag or digest, and the architecture, if the issue is in the image;
- what an attacker gains, not only what looks wrong;
- the smallest reproduction you have.

You can expect an acknowledgement within a few days and an assessment with a
fix or a documented decision. Responses are **best-effort; there is no SLA**,
and only the most recent release is expected to carry fixes (see "Supported versions" below). This
is a small project, so please allow for that rather than assuming silence is
disinterest.

## What is in scope

- **Image contents**: anything in the published image that grants more access
  than the automation needs — a writable path that should not be writable, a
  credential, a dependency with an exploitable advisory.
- **The build and release pipeline**: workflow permissions, signing identity,
  anything that would let a change publish or sign an image it should not.
- **The published artefacts**: signature or SBOM claims that do not hold.

## What is not in scope

- Vulnerabilities in AAP itself, in the base image, or in a Galaxy collection.
  Report those upstream; this project will pick up the fix when it ships.
- Findings in a dependency that the vulnerability gate already reports as
  unfixable. Those are visible in the CI output and tracked, not hidden.
- Anything requiring an already-compromised maintainer account.

## How this project handles findings

Every published image is scanned for fixable HIGH and CRITICAL findings, and a
build with one fails. Exceptions are only possible through `.trivyignore.yaml`,
where each entry needs a reason, a narrow scope, and an expiry date — so an
exception lapses rather than becoming permanent. A weekly rebuild re-scans the
unchanged definition so base image fixes surface without a commit.

## Supported versions

Only the most recent release is supported. Older tags remain pullable and
verifiable; they are not patched. Roll forward by digest, using
`docs/rollback.md` for the mechanics.
