#!/bin/sh
# Builds deploy/huggingface/out/ with the 3 files to upload to the Space:
# Dockerfile, README.md, app.tar.gz
set -e
cd "$(dirname "$0")"
ROOT="$(cd ../.. && pwd)"
rm -rf out && mkdir out
cp Dockerfile README.md out/
git -C "$ROOT" archive --format=tar.gz -o "$PWD/out/app.tar.gz" HEAD -- app.py engine web
echo "Upload these from $PWD/out:"; ls -la out
