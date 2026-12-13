#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
cd "$root/web"
npm ci
npm run build
rm -rf "$root/deploy/dist"
mkdir -p "$root/deploy/dist"
cp -R out/. "$root/deploy/dist/"
