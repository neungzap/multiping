#!/bin/bash
# ──────────────────────────────────────────────────────────────────
# build_mac.sh — Build MultiPing.app for macOS
# Author : Sittichai Taykum  |  CCIE #67220
# Usage  : chmod +x build_mac.sh && ./build_mac.sh
# ──────────────────────────────────────────────────────────────────

set -e

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  MultiPing macOS App Builder"
echo "  Sittichai Taykum  ·  CCIE #67220"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# 1. Install / upgrade dependencies
echo ""
echo "▸ Installing dependencies..."
pip install --upgrade customtkinter openpyxl pyinstaller

# 2. Locate customtkinter package path (needed for --add-data)
CTK_PATH=$(python3 -c "import customtkinter, os; print(os.path.dirname(customtkinter.__file__))")
echo "▸ customtkinter path: $CTK_PATH"

# 3. Build
echo ""
echo "▸ Building MultiPing.app ..."
pyinstaller \
    --name "MultiPing" \
    --windowed \
    --onefile \
    --noconfirm \
    --add-data "$CTK_PATH:customtkinter" \
    --hidden-import "customtkinter" \
    --hidden-import "openpyxl" \
    --hidden-import "tkinter" \
    --osx-bundle-identifier "com.sittichaitaykum.multiping" \
    multiping.py

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  ✓ Done!  App is at:  dist/MultiPing.app"
echo "  Drag it to /Applications to install."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
