#!/bin/sh
# Build typingCoachAT-26.1.nvda-addon from this source tree.
# A .nvda-addon file is a plain zip of the addon/ folder contents.
# Needs the zip tool (Info-ZIP). Output lands in dist/.
set -e
mkdir -p dist
cd addon
find . -name "__pycache__" -prune -o -type f -print | zip -X -q ../dist/typingCoachAT-26.1.nvda-addon -@
echo "built dist/typingCoachAT-26.1.nvda-addon"
