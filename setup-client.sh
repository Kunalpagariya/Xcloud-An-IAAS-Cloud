#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ ! -e novnc ] || exit 0
tmp=$(mktemp -d ./client.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL https://codeload.github.com/novnc/noVNC/tar.gz/refs/tags/v1.6.0 -o "$tmp/client.tar.gz"
echo "5066103959ef4e9b10f37e5a148627360dd8414e4cf8a7db92bdbd022e728aaa  $tmp/client.tar.gz" | sha256sum -c -
tar xzf "$tmp/client.tar.gz" -C "$tmp"
mv "$tmp/noVNC-1.6.0" novnc
