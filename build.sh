#!/usr/bin/env bash
set -euo pipefail

BUILD_DIR="workdir"
OUT_DIR="out"
while [[ $# -gt 0 ]]; do
    case "$1" in
        -b) BUILD_DIR="$2"; shift 2 ;;
        -o) OUT_DIR="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 2 ;;
    esac
done

if [[ ! -d build ]]; then
    git clone -b main --depth 1 \
      https://gitlab.com/ubports/porting/community-ports/halium-generic-adaptation-build-tools.git build
fi

# Fetch dependencies only first, then patch aura_defconfig before compilation.
./build/build.sh -b "$BUILD_DIR" -o "$OUT_DIR" -c

KERNEL_DIR="$BUILD_DIR/downloads/android_kernel_razer_sdm845"
DEFCONFIG="$KERNEL_DIR/arch/arm64/configs/aura_defconfig"
python3 scripts/patch-aura-defconfig.py "$DEFCONFIG"

./build/build.sh -b "$BUILD_DIR" -o "$OUT_DIR"

CONFIG="$BUILD_DIR/downloads/KERNEL_OBJ/.config"
if [[ -f "$CONFIG" ]]; then
    python3 scripts/check-built-config.py "$CONFIG"
else
    echo "WARNING: built kernel .config not found at $CONFIG; skipping post-build config check"
fi
