# Contributing

## Before you start

- Build and test locally before opening a pull request:
  `docs/build.md` has the commands, `docs/troubleshooting.md` covers the failures
  people actually hit.
- One purpose per pull request. A dependency bump and a workflow change are two
  changes, and they review differently.

## Commits

Conventional commits, because they generate the changelog:

```
<type>(<scope>): <summary>

<body — why, not what>

Signed-off-by: Your Name <you@example.com>
```

Types in use: `feat`, `fix`, `refactor`, `docs`, `ci`, `build`, `test`, `chore`.
The scope is usually the area touched (`ee`, `ci`, `release`).

**Sign-off is required** (`git commit -s`). It is a DCO assertion that you wrote
the change or have the right to contribute it; the repository does not use a
CLA.

## AI attribution

Attribution is the contributor's choice. This project does not require a
specific trailer, does not forbid one, and reviewers will not ask for it either
way. Several contributors' employers have policies on this; follow yours.

## Branching and review

Branch from `main` and open a pull request against it. Nothing lands on `main`
directly — including documentation and dependency bumps.

A pull request is expected to pass before merge:

| Check | What it proves |
| --- | --- |
| `Execution environment` | The image builds, passes its smoke test, and clears the vulnerability gate on both architectures |
| `Repository scan` | No credentials, internal hostnames, home paths or private IPs in the tree, and the Python lock agrees with its input pins |

Review is by a maintainer (see `CODEOWNERS`). Say what you want reviewed if it
is a draft; do not merge your own change without a review unless it is a
one-line fix to something already approved.

## Changing a dependency

This is the checklist reviewers will hold you to. It is also in the pull
request template.

1. Change the pin — `requirements.in`, `collections-requirements.yml`, the base
   digest, or a build ARG in `execution-environment.yml`.
2. If Python dependencies changed, regenerate the lock:

   ```bash
   uv pip compile --universal --generate-hashes --python-version 3.12 \
     --no-binary psycopg2 --emit-build-options requirements.in -o requirements.txt
   ```

   CI fails if `requirements.txt` disagrees with `requirements.in`, because the
   image installs the lock and would otherwise keep shipping the old version.
3. Rebuild and run the smoke test.
4. Let the vulnerability gate decide, not preference. If a finding is genuinely
   not actionable, add a dated entry to `.trivyignore.yaml` with a statement and
   an expiry — not a blanket exclusion.

## Releases

Maintainers release by tagging `vX.Y.Z` and publishing a GitHub Release; the
workflow publishes `:X.Y.Z`, moves `:latest` only when the tag is the highest
release, signs and attests the image, and appends the generated changelog to the
release body. `docs/rollback.md` covers what to record and how to roll back.

## Security

Do not open a public issue for a vulnerability. `SECURITY.md` has the reporting
route.
