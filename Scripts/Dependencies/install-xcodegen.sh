#!/usr/bin/env bash
set -euo pipefail
manifest="$(dirname "$0")/toolchains.json"
url="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["xcodegen"]["archive"])' "$manifest")"
sha="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["xcodegen"]["sha256"])' "$manifest")"
prefix="$(mktemp -d "${RUNNER_TEMP:?}/as-xcodegen.XXXXXX")"
curl --proto '=https' --tlsv1.2 --fail --silent --show-error --location "$url" -o "$prefix/release.zip"
printf '%s  %s\n' "$sha" "$prefix/release.zip" | shasum -a 256 -c -
unzip -q "$prefix/release.zip" -d "$prefix"
"$prefix/xcodegen/bin/xcodegen" --version
printf '%s\n' "$prefix/xcodegen/bin" >> "${GITHUB_PATH:?}"
