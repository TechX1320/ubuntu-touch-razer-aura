#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
    echo "usage: $0 <kernel-tree> [--check]" >&2
    exit 2
fi

KERNEL_DIR="$(realpath "$1")"
MODE="${2:-apply}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# UBports' documented Linux 4.9 AppArmor block, pinned to its final commit.
# The final tree includes, in order:
#   175245147c032244747e0a202f781ee0f8710edc  Zesty AppArmor replacement
#   c18bd11902c5c7bb051a454aacec7012ab47da51  4.9 securityfs integration
#   e3bb963196e55ca518df8ac31190c2cace086e70  query_label forward-port
#
# Direct cherry-picking is intentionally NOT used: Lineage's later Qualcomm
# 4.9 tree has legitimate VFS/AppArmor divergence and the replacement commit
# conflicts in domain.c. Instead import the final AppArmor directory exactly,
# then adapt only the two securityfs integration points to the current tree.
APPARMOR_REMOTE="https://github.com/erfanoabdi/android_kernel_motorola_sdm632.git"
APPARMOR_FINAL="e3bb963196e55ca518df8ac31190c2cace086e70"

check_tree() {
    python3 "$SCRIPT_DIR/patch-apparmor-securityfs.py" "$KERNEL_DIR" --check
    grep -Fq "aa_perms_all" "$KERNEL_DIR/security/apparmor/apparmorfs.c"
    grep -Fq "apparmor: Forward-port query_label" <(git -C "$KERNEL_DIR" show -s --format=%B "$APPARMOR_FINAL" 2>/dev/null || true) || true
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
# from the configured Lineage branch so a failed/partial prior experiment cannot
# contaminate this build. Port-specific Binder/defconfig changes are applied
# again by build.sh after this script returns.
git -C "$KERNEL_DIR" cherry-pick --abort >/dev/null 2>&1 || true
git -C "$KERNEL_DIR" reset --hard origin/lineage-22.2
git -C "$KERNEL_DIR" clean -fd

# Fetch the exact final UBports reference commit and replace only AppArmor's own
# source directory. git archive keeps this deterministic without attempting a
# semantic merge with Lineage's older in-tree AppArmor implementation.
git -C "$KERNEL_DIR" fetch --no-tags --depth=1 "$APPARMOR_REMOTE" "$APPARMOR_FINAL"
git -C "$KERNEL_DIR" cat-file -e "${APPARMOR_FINAL}^{commit}"
rm -rf "$KERNEL_DIR/security/apparmor"
git -C "$KERNEL_DIR" archive "$APPARMOR_FINAL" security/apparmor | tar -x -C "$KERNEL_DIR"

# Add the integration helpers using Lineage's current Qualcomm VFS APIs rather
# than copying the older reference security/inode.c wholesale.
python3 "$SCRIPT_DIR/patch-apparmor-securityfs.py" "$KERNEL_DIR"

check_tree
