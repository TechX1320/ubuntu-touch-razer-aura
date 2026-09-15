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

python3 -m unittest discover -s tests -p 'test_*.py' -v

if [[ ! -d build ]]; then
    git clone -b main --depth 1 \
      https://gitlab.com/ubports/porting/community-ports/halium-generic-adaptation-build-tools.git build
fi

# Fetch dependencies before applying port-specific source changes.
./build/build.sh -b "$BUILD_DIR" -o "$OUT_DIR" -c

KERNEL_DIR="$BUILD_DIR/downloads/android_kernel_razer_sdm845"
DEFCONFIG="$KERNEL_DIR/arch/arm64/configs/aura_defconfig"
python3 scripts/patch-aura-defconfig.py "$DEFCONFIG"
python3 scripts/patch-binder-secctx.py "$KERNEL_DIR/drivers/android/binder.c"

# Do not invoke patch-halium-initramfs.py here. Its source-layout anchor failed
# in run 19. We now have persistent logs in /data/system-data/var/log and do not
# need to change the known-booting ramdisk for the Binder compatibility test.
# The old diagnostic script is retained for reference only.

./build/build.sh -b "$BUILD_DIR" -o "$OUT_DIR"

# Check source survived the build helper and verify the *packaged* kernel below;
# a source marker alone would not detect a stale incremental-cache artifact.
python3 scripts/patch-binder-secctx.py "$KERNEL_DIR/drivers/android/binder.c" --check
CONFIG="$BUILD_DIR/downloads/KERNEL_OBJ/.config"
if [[ ! -f "$CONFIG" ]]; then
    echo "ERROR: built kernel .config not found at $CONFIG" >&2
    exit 1
fi
python3 scripts/check-built-config.py "$CONFIG"
python3 scripts/check-binder-boot.py "$OUT_DIR/device_aura.tar.xz"
