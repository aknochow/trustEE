# Building the image

## Prerequisites

- `ansible-builder` 3.x and `podman`.
- Network access to `registry.access.redhat.com`, PyPI and Ansible Galaxy.
- `cosign` v2 if you want to verify the base image signature locally. See
  `docs/verify.md` for why it must be v2.

## Build

```bash
ansible-builder build \
  --container-runtime podman \
  --squash all \
  --tag trustee-ee:smoke \
  --context ./_context \
  --file execution-environment.yml
```

`--squash all` is required, not cosmetic: the base image is around 32 filesystem
layers and Podman with `metacopy=on` cannot mount that stack plus the layers this
build adds.

Then:

```bash
python3 scripts/ee_smoke.py --image trustee-ee:smoke
```

The smoke test reads its expectations from `requirements.in`,
`collections-requirements.yml` and `execution-environment.yml`, so it fails when
the image and the definition disagree — that is the point of it.

## What ansible-builder generates

There is no Containerfile in this repository, and that is deliberate.
`ansible-builder` writes a Containerfile into the context directory on every
build, from four stages:

| Stage | What it does |
| --- | --- |
| `base` | Pulls the pinned base, installs our runtime packages and the build toolchain, installs the hash-locked Python requirements, then strips the toolchain |
| `galaxy` | Installs the pinned collections |
| `builder` | Reinstalls the lock with the toolchain present and introspects the collections for their own Python needs |
| `final` | Starts from `base`, copies the collections in, applies the labels, creates `/var/lib/awx`, sets uid 1000 |

We contribute to `base` and `final` through `additional_build_steps`. Everything
else — collection introspection, `check_ansible`, the passwd and uid handling —
is generated, which is why maintaining a Containerfile by hand would be a step
backwards rather than a simplification.

Pass `--build-arg` to override the definition's ARGs, for example
`--build-arg TRUSTEE_VERSION=dev`.

## Checking the vulnerability gate locally

CI runs Trivy against the built image. To reproduce it:

```bash
podman save --format docker-archive -o /tmp/trustee-ee.tar trustee-ee:smoke
podman run --rm -v /tmp:/work -w /work docker.io/aquasec/trivy:latest \
  image --input /work/trustee-ee.tar \
  --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 \
  --scanners vuln --ignorefile /work/.trivyignore.yaml
```

On macOS the `podman` machine only mounts your home directory by default, so put
the archive somewhere under `$HOME` if `/tmp` is not shared — otherwise Trivy
reports the archive as missing.

## Why some dependencies are built from source

`psycopg2` is compiled against the system `libpq` rather than installed from the
`psycopg2-binary` wheel. The wheel bundles its own libpq and OpenSSL, where image
scanners cannot see them. See `docs/design-decisions.md`.
