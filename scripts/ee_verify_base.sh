#!/usr/bin/env bash
# Verify Red Hat's signature on the base image pinned in
# execution-environment.yml, before building anything on top of it.
#
# The key is Red Hat release key 3, published at
# https://security.access.redhat.com/data/63405576.txt and vendored here as a
# PEM public key so the check does not depend on a network fetch of the key
# itself. Anyone can confirm the vendored key is the one that signed the image
# by running this script: the signature is fetched from the registry and checked
# against this key.
#
# --insecure-ignore-tlog: Red Hat's signatures carry Rekor bundles whose log
# key is not in the public Sigstore trusted root, so cosign cannot check log
# inclusion. The signature over the digest is still checked against the key.
#
# Requires cosign v2. cosign v3 does not read the same signature location and
# reports "no matching signatures" for these images, which would make a valid
# base look unsigned. The guard below turns that into a clear message instead.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if ! command -v cosign >/dev/null 2>&1; then
  echo "cosign is required to verify the base image signature" >&2
  exit 1
fi

cosign_major="$(cosign version 2>/dev/null | sed -n 's/^GitVersion: *v\([0-9]\{1,\}\).*/\1/p' | head -1)"
if [ "${cosign_major:-}" != "2" ]; then
  echo "cosign v2 is required, found v${cosign_major:-unknown}" >&2
  echo "cosign v3 reports 'no matching signatures' for Red Hat's images." >&2
  echo "Install cosign v2 (the workflows pin it) and retry." >&2
  exit 1
fi

base="$(sed -n 's/^ *name: \(registry\.access\.redhat\.com\/[^@ ]*@sha256:[0-9a-f]\{64\}\)$/\1/p' "${root}/execution-environment.yml")"
if [ -z "${base}" ]; then
  echo "no digest-pinned registry.access.redhat.com base in execution-environment.yml" >&2
  exit 1
fi

image="${base%%:*}"
digest="${base##*@}"

cosign verify \
  --key "${root}/execution-environment-redhat-key.pem" \
  --insecure-ignore-tlog \
  "${image}@${digest}" > /dev/null

echo "verified Red Hat signature on ${base}"
