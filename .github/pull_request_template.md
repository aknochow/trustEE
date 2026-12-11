## What this changes

<!-- One or two sentences. What behaviour changes, and why. -->

## Checklist

- [ ] One purpose in this pull request (a dependency bump and a workflow change are two changes)
- [ ] Commits use conventional commit subjects and are signed off (`git commit -s`)
- [ ] I read `CONTRIBUTING.md` for the dependency checklist if this changes a pin

### If this changes a dependency pin

- [ ] Changed the pin in `requirements.in`, `collections-requirements.yml`, the base digest, or a build ARG
- [ ] Regenerated `requirements.txt` if Python dependencies changed — CI fails when the lock disagrees with its input
- [ ] Rebuilt and ran the smoke test locally
- [ ] Let the vulnerability gate decide: no blanket exclusions, and any new `.trivyignore.yaml` entry has a statement, a narrow scope, and an expiry

### If this changes the image contents

- [ ] The smoke test asserts the new contents, so a regression fails CI rather than being noticed in production
- [ ] Anything added is pinned and, if downloaded, verified by SHA-256
- [ ] I considered whether it belongs in the image at all, or should be supplied at runtime

## Verification

<!-- What you ran, and what it showed. Paste the smoke test result and, for image changes, the gate result. -->

## Notes for the reviewer

<!-- Trade-offs, things you are unsure about, or follow-up work this deliberately leaves out. -->
