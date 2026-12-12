#!/usr/bin/env bash
# Run only on a trusted signing workstation, after independently reviewing the exact release.
set -euo pipefail
umask 077
[[ $# == 3 ]] || { echo "Usage: $0 PRIVATE_PEM {Server|Sync|Addon} COMMIT_OR_RELEASE_TAG"; exit 2; }
key=$(realpath "$1"); component=$2; tag=$3
repo="Motrish/Guildwatch_$component"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
case "$component" in
 Server)
  [[ "$tag" =~ ^[0-9a-f]{40}$ ]] || exit 2
  sha=$tag
  tag="approved-$sha"
  printf 'Guildwatch_Server\n%s\n' "$sha" > "$tmp/server.manifest"
  openssl dgst -sha256 -sign "$key" -out "$tmp/server.sig" "$tmp/server.manifest"
  gh release create "$tag" "$tmp/server.sig" --repo "$repo" --target "$sha" --title "Approved server commit $sha" --notes "Detached signature for reviewed commit" --latest=false
  ;;
 Sync|Addon)
  [[ "$tag" =~ ^auto-[1-9][0-9]{0,17}-[0-9a-f]{40}$ ]] || exit 2
  if [[ "$component" == Sync ]]; then asset=Guildsync.exe; else asset=Guildsync.zip; fi
  gh release download "$tag" --repo "$repo" --pattern "$asset" --dir "$tmp"
  hash=$(sha256sum "$tmp/$asset" | cut -d' ' -f1 | tr '[:lower:]' '[:upper:]')
  printf 'Guildwatch_%s\n%s\n%s\n%s\n' "$component" "$tag" "$asset" "$hash" > "$tmp/asset.manifest"
  openssl dgst -sha256 -sign "$key" -out "$tmp/$asset.sig" "$tmp/asset.manifest"
  gh release upload "$tag" "$tmp/$asset.sig" --repo "$repo"
  ;;
 *) exit 2;;
esac
