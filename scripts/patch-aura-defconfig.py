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

    # Halium's panic/debug shell exposes 192.168.2.15 over RNDIS. The
    # stock aura config has ConfigFS enabled but does not enable RNDIS.
    "CONFIG_USB_CONFIGFS_RNDIS": "y",

    # The RP2 device tree already reserves 2 MiB for ramoops at 0xAF800000.
    # Enable pstore so failed bring-up boots can be inspected from Android.
    "CONFIG_PSTORE": "y",
    "CONFIG_PSTORE_CONSOLE": "y",
    "CONFIG_PSTORE_PMSG": "y",
    "CONFIG_PSTORE_RAM": "y",
}

for key, value in settings.items():
    text = re.sub(rf"^# {re.escape(key)} is not set\n", "", text, flags=re.M)
    text = re.sub(rf"^{re.escape(key)}=.*\n", "", text, flags=re.M)
    text += f"{key}={value}\n"

# Bring-up builds should retain warnings without failing the whole kernel build.
# aura_defconfig enables this explicitly even though the Kconfig default is N.
text = re.sub(r"^CONFIG_CC_WERROR=y\n", "", text, flags=re.M)
text = re.sub(r"^CONFIG_CC_WERROR=.*\n", "", text, flags=re.M)
text = re.sub(r"^# CONFIG_CC_WERROR is not set\n", "", text, flags=re.M)
text += "# CONFIG_CC_WERROR is not set\n"

path.write_text(text)
print(
    f"Patched {path} with {len(settings)} Halium bring-up settings, "
    "RNDIS/pstore diagnostics, and disabled CONFIG_CC_WERROR"
)
