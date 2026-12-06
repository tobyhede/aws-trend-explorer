#!/bin/sh
# Fallback path: publish the hosted explorer to the Cloudflare Pages project by direct upload.
# The normal path is automatic: a merge to main deploys through Workers Builds (see hosted/README.md, Publish).
# Use this only while the Pages project still serves the site's address, or when the maintainer decides to
# bypass automatic deploys. Agents run it only when the maintainer asks.
#
#   PAGES_PROJECT=<cloudflare-pages-project> hosted/publish.sh
#
# Runs the deploy gate (hosted/gate.sh) in production mode, then uploads hosted/site/ and nothing else.
set -eu
cd "$(dirname "$0")/.."
: "${PAGES_PROJECT:?Set PAGES_PROJECT to the Cloudflare Pages project name}"
sh hosted/gate.sh production
npx --yes wrangler@4.169.1 pages deploy hosted/site --project-name "$PAGES_PROJECT" --branch main
