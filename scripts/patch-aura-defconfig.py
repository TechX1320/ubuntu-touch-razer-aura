#!/usr/bin/env python3
import pathlib
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: patch-aura-defconfig.py <aura_defconfig>")

path = pathlib.Path(sys.argv[1])
text = path.read_text()

settings = {
    "CONFIG_DEVTMPFS": "y",
    "CONFIG_DEVTMPFS_MOUNT": "y",
    "CONFIG_FHANDLE": "y",
    "CONFIG_SYSVIPC": "y",
    "CONFIG_POSIX_MQUEUE": "y",
    "CONFIG_IPC_NS": "y",
    "CONFIG_NET_NS": "y",
    "CONFIG_PID_NS": "y",
    "CONFIG_USER_NS": "y",
    "CONFIG_UTS_NS": "y",
    "CONFIG_VT": "y",
    "CONFIG_VT_CONSOLE": "y",
    "CONFIG_CGROUP_DEVICE": "y",
    "CONFIG_VETH": "y",
    "CONFIG_SERIAL_MSM_GENI_CONSOLE": "y",
    "CONFIG_FANOTIFY": "y",
    "CONFIG_FANOTIFY_ACCESS_PERMISSIONS": "y",
    "CONFIG_EXT4_FS_POSIX_ACL": "y",
    "CONFIG_SQUASHFS": "y",
    "CONFIG_SQUASHFS_XZ": "y",
    "CONFIG_SECURITY_SELINUX_BOOTPARAM": "y",
    "CONFIG_SECURITY_SELINUX_BOOTPARAM_VALUE": "0",
    "CONFIG_SECURITY_SELINUX_DISABLE": "y",

    # Ubuntu Touch userspace (click/media-hub in particular) expects AppArmor.
    # Keep Android SELinux compiled for the vendor/container ABI, but make
    # AppArmor the host kernel's active/default LSM while selinux=0 remains on
    # the Halium command line. AppArmor in this 4.9 tree does not provide the
    # secid_to_secctx hook used by Binder, so the existing narrow
    # -EOPNOTSUPP Binder fallback remains applicable to the Android container.
    "CONFIG_SECURITY_APPARMOR": "y",
    "CONFIG_SECURITY_APPARMOR_BOOTPARAM_VALUE": "1",
    "CONFIG_SECURITY_APPARMOR_HASH": "y",
    "CONFIG_SECURITY_APPARMOR_HASH_DEFAULT": "y",
    "CONFIG_DEFAULT_SECURITY_APPARMOR": "y",

    # Halium's panic/debug shell exposes 192.168.2.15 over RNDIS. The
    # stock aura config has ConfigFS enabled but does not enable RNDIS.
    "CONFIG_USB_CONFIGFS_RNDIS": "y",

    # Ubuntu Touch bluebinder bridges Android's Bluetooth HIDL service into
    # BlueZ through /dev/vhci. aura_defconfig has Bluetooth enabled but omits
    # the virtual HCI driver, leaving bluebinder in a restart loop.
    "CONFIG_BT_HCIVHCI": "y",

    # The RP2 device tree already reserves 2 MiB for ramoops at 0xAF800000.
    # Enable pstore so failed bring-up boots can be inspected from Android.
    "CONFIG_PSTORE": "y",
    "CONFIG_PSTORE_CONSOLE": "y",
    "CONFIG_PSTORE_PMSG": "y",
    "CONFIG_PSTORE_RAM": "y",
}

# Kconfig's default-security choice is mutually exclusive. Remove any explicit
# choice inherited from a source defconfig before selecting AppArmor below.
for key in (
    "CONFIG_DEFAULT_SECURITY_SELINUX",
    "CONFIG_DEFAULT_SECURITY_SMACK",
    "CONFIG_DEFAULT_SECURITY_TOMOYO",
    "CONFIG_DEFAULT_SECURITY_DAC",
):
    text = re.sub(rf"^# {re.escape(key)} is not set\n", "", text, flags=re.M)
    text = re.sub(rf"^{re.escape(key)}=.*\n", "", text, flags=re.M)

for key, value in settings.items():
    text = re.sub(rf"^# {re.escape(key)} is not set\n", "", text, flags=re.M)
    text = re.sub(rf"^{re.escape(key)}=.*\n", "", text, flags=re.M)
    text += f"{key}={value}\n"

# Razer's Android 9 vendor loads qca_cld3_wlan.ko (and may load other vendor
# modules) from /vendor. The Lineage aura defconfig enforces its own module
# signing key, so the stock Razer module previously failed finit_module() with
# -ENOKEY / "Required key not available" before ABI compatibility could even be
# tested. Keep signature support, but do not *force* it during bring-up. The
# stock Pie WLAN/audio modules are still rejected by CONFIG_MODVERSIONS when
# their ABI does not match this kernel; do not disable that protection.
text = re.sub(r"^CONFIG_MODULE_SIG_FORCE=y\n", "", text, flags=re.M)
text = re.sub(r"^CONFIG_MODULE_SIG_FORCE=.*\n", "", text, flags=re.M)
text = re.sub(r"^# CONFIG_MODULE_SIG_FORCE is not set\n", "", text, flags=re.M)
text += "# CONFIG_MODULE_SIG_FORCE is not set\n"

# Bring-up builds should retain warnings without failing the whole kernel build.
# aura_defconfig enables this explicitly even though the Kconfig default is N.
text = re.sub(r"^CONFIG_CC_WERROR=y\n", "", text, flags=re.M)
text = re.sub(r"^CONFIG_CC_WERROR=.*\n", "", text, flags=re.M)
text = re.sub(r"^# CONFIG_CC_WERROR is not set\n", "", text, flags=re.M)
text += "# CONFIG_CC_WERROR is not set\n"

path.write_text(text)
print(
    f"Patched {path} with {len(settings)} Halium bring-up settings, "
    "AppArmor/VHCI/RNDIS/pstore support, relaxed forced vendor-module signing, "
    "and disabled CONFIG_CC_WERROR"
)
