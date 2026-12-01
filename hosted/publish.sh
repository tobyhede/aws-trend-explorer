#!/bin/sh
# Publish the hosted explorer to Cloudflare Pages by direct upload. Manual by design: nothing deploys automatically.
#
#   PAGES_PROJECT=<cloudflare-pages-project> hosted/publish.sh
#
# Runs the deploy gate (hosted/gate.sh) in production mode, then uploads hosted/site/ and nothing else.
set -eu
cd "$(dirname "$0")/.."
: "${PAGES_PROJECT:?Set PAGES_PROJECT to the Cloudflare Pages project name}"
sh hosted/gate.sh production
npx --yes wrangler@4 pages deploy hosted/site --project-name "$PAGES_PROJECT" --branch main
