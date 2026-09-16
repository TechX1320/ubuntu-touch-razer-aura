#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
    echo "usage: $0 <kernel-tree> [--check]" >&2
    exit 2
fi

KERNEL_DIR="$(realpath "$1")"
MODE="${2:-apply}"

# UBports' documented Linux 4.9 AppArmor block (all three commits from the
# latest same-date block in their porting guide). Pin exact SHAs so this port's
# build does not change if the reference repository moves.
APPARMOR_REMOTE="https://github.com/erfanoabdi/android_kernel_motorola_sdm632.git"
APPARMOR_REPLACE="175245147c032244747e0a202f781ee0f8710edc"
APPARMOR_INTEGRATE="c18bd11902c5c7bb051a454aacec7012ab47da51"
APPARMOR_QUERY="e3bb963196e55ca518df8ac31190c2cace086e70"

check_tree() {
    grep -Fq "int securityfs_pin_fs(void)" "$KERNEL_DIR/security/inode.c"
    grep -Fq "static ssize_t query_label" "$KERNEL_DIR/security/apparmor/apparmorfs.c"
    grep -Fq "CONFIG_SECURITY_APPARMOR_UNCONFINED_INIT" "$KERNEL_DIR/security/apparmor/Kconfig"
    echo "PASS: UBports Linux 4.9 AppArmor backport markers are present"
}

if [[ "$MODE" == "--check" ]]; then
    check_tree
    exit 0
elif [[ "$MODE" != "apply" ]]; then
    echo "unknown mode: $MODE" >&2
    exit 2
fi

# The Actions cache can preserve the kernel checkout between runs. Always begin
# from the configured Lineage branch so a failed/partial prior cherry-pick or a
# previous bring-up source edit cannot contaminate this build. Port-specific
# Binder/defconfig patches are applied again after this script.
git -C "$KERNEL_DIR" cherry-pick --abort >/dev/null 2>&1 || true
git -C "$KERNEL_DIR" reset --hard origin/lineage-22.2
git -C "$KERNEL_DIR" clean -fd

# Fetch the tip of the three-commit patch block plus enough ancestry to address
# the two preceding commits by their pinned object IDs.
git -C "$KERNEL_DIR" fetch --no-tags --depth=4 "$APPARMOR_REMOTE" "$APPARMOR_QUERY"
for commit in "$APPARMOR_REPLACE" "$APPARMOR_INTEGRATE" "$APPARMOR_QUERY"; do
    git -C "$KERNEL_DIR" cat-file -e "${commit}^{commit}"
done

# Apply into the build checkout without creating local commits (and therefore
# without depending on CI git author identity). Any merge conflict is a hard
# failure; do not silently take one side of a security backport.
git -C "$KERNEL_DIR" cherry-pick --no-commit \
    "$APPARMOR_REPLACE" \
    "$APPARMOR_INTEGRATE" \
    "$APPARMOR_QUERY"

check_tree
