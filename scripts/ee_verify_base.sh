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
# Requires cosign v2 for this check, on purpose. Red Hat publishes v2-format
# simple-signing signatures, and cosign v3 cannot verify them against a pinned
# public key: verified live against v3.1.6 on 2026-12-14 (every
# registry-referrers mode, and every tlog/sct flag combination, reports "no
# matching signatures exist" for a correctly signed base). The workflows
# install v2 separately as BASE_COSIGN and pass it in BASE_COSIGN below; the
# signing and attestation of THIS repository's own images uses cosign v3.
# This is not a pin out of inertia: re-test on every base-image digest bump
# and on every cosign major release, and drop this once Red Hat's signature
# format becomes v3-verifiable.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

base_cosign="${BASE_COSIGN:-cosign}"

if ! command -v "${base_cosign}" >/dev/null 2>&1; then
  echo "cosign v2 not found at '${base_cosign}'." >&2
  echo "Set BASE_COSIGN to the v2 binary; the workflows install it at \${RUNNER_TEMP}/cosign-v2/cosign." >&2
  exit 1
fi

cosign_major="$("${base_cosign}" version 2>/dev/null | sed -n 's/^GitVersion: *v\([0-9]\{1,\}\).*/\1/p' | head -1)"
if [ "${cosign_major:-}" != "2" ]; then
  echo "cosign v2 is required for the base-image check, found v${cosign_major:-unknown}" >&2
  echo "cosign v3 cannot verify Red Hat's v2-format signatures against a pinned key" >&2
  echo "(verified live against v3.1.6; see docs/design-decisions.md)." >&2
  exit 1
fi

base="$(sed -n 's/^ *name: \(registry\.access\.redhat\.com\/[^@ ]*@sha256:[0-9a-f]\{64\}\)$/\1/p' "${root}/execution-environment.yml")"
if [ -z "${base}" ]; then
  echo "no digest-pinned registry.access.redhat.com base in execution-environment.yml" >&2
  exit 1
fi

image="${base%%:*}"
digest="${base##*@}"

# Red Hat's registry occasionally answers a signature lookup with UNAUTHORIZED
# for anonymous pulls, which looks exactly like an unsigned image. It is not:
# the same digest verifies moments later, sometimes in a sibling job of the same
# run. A gate that goes red on a registry hiccup teaches people to ignore it, so
# retry a bounded number of times and report the real error if it persists.
attempt=1
max_attempts=3
err="$(mktemp)"
trap 'rm -f "${err}"' EXIT
while :; do
  if "${base_cosign}" verify \
      --key "${root}/execution-environment-redhat-key.pem" \
      --insecure-ignore-tlog \
      "${image}@${digest}" > /dev/null 2>"${err}"; then
    break
  fi
  # Only transport and auth failures are retried. A verification failure is a
  # real answer — wrong key, or an unsigned image — and retrying it just delays
  # the report.
  if ! grep -qiE 'unauthorized|denied|timeout|connection reset|i/o|50[234]' "${err}"; then
    echo "signature verification failed for ${base}:" >&2
    sed 's/^/  /' "${err}" >&2
    exit 1
  fi
  if [ "${attempt}" -ge "${max_attempts}" ]; then
    echo "could not reach the registry to verify ${base} after ${max_attempts} attempts:" >&2
    sed 's/^/  /' "${err}" >&2
    exit 1
  fi
  echo "verification attempt ${attempt} failed, retrying:" >&2
  sed 's/^/  /' "${err}" >&2
  attempt=$((attempt + 1))
  sleep 5
done

echo "verified Red Hat signature on ${base}"
