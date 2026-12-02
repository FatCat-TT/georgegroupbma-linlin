#!/usr/bin/env bash
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
: "${RTH_API_KEY:?Set RTH_API_KEY in the deployment environment}"
command -v deno >/dev/null || { echo 'Deno 2.8 or later is required.' >&2; exit 1; }

# Publish the checked-in pages and assets only.
output=$(mktemp -d .retiehe-dist.XXXXXX)
trap 'rm -r -- "$output"' EXIT
git archive --format=tar HEAD -- '*.html' assets | tar -xf - -C "$output"
test -s "$output/index.html"
test -s "$output/index.zh.html"

deno run -A https://host.retiehe.com/cli deploy \
  --site georgegroupbma-linlin \
  --outdir "$output"
