#!/usr/bin/env bash
# For the owner, once: lets GitHub publish to the channel `testing` by itself (.github/workflows/release.yml). Needs `gh`, logged in as the owner.
# Makes two new keys and puts them into the repository's secrets; no copy stays here. Your own signing key is not touched.
#   bash tools/setup_releases.sh
# Off again: gh variable set RELEASES --body off --repo doopydoop364/Arch84
set -euo pipefail
R=doopydoop364/Arch84; SITE=doopydoop364/doopydoop364.github.io
cd "$(dirname "$0")/.."
gh auth status >/dev/null
umask 077; T=$(mktemp -d); trap 'rm -rf -- "${T:?}"' EXIT
echo "1/4 the environment 'release', only for the branch main"
gh api -X PUT "repos/$R/environments/release" --input - >/dev/null <<<'{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}'
gh api "repos/$R/environments/release/deployment-branch-policies" -q '.branch_policies[].name' | grep -qx main ||
  gh api -X POST "repos/$R/environments/release/deployment-branch-policies" -f name=main >/dev/null
echo "2/4 a signing key for testing"
ssh-keygen -q -t ed25519 -N "" -C arch84-testing -f "$T/sign"
gh secret set SIGNING_KEY --repo "$R" --env release < "$T/sign"
echo "3/4 a key that can write to the web site"
ssh-keygen -q -t ed25519 -N "" -C arch84-releases -f "$T/site"
gh repo deploy-key add "$T/site.pub" --repo "$SITE" --title "Arch84 releases to testing" --allow-write
gh secret set SITE_KEY --repo "$R" --env release < "$T/site"
echo "4/4 on"
(umask 022; cat "$T/sign.pub" > repo/arch84-testing.pub)
gh variable set RELEASES --repo "$R" --body on
echo "Done. Left for Claude: commit repo/arch84-testing.pub (it is public). Until then nothing is published."
