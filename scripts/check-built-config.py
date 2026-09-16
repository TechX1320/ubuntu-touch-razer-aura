#!/usr/bin/env python3
import pathlib
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: check-built-config.py <kernel .config>")

p = pathlib.Path(sys.argv[1])
text = p.read_text()
lines = text.splitlines()

required = [
    "CONFIG_DEVTMPFS=y",
    "CONFIG_FHANDLE=y",
    "CONFIG_SYSVIPC=y",
    "CONFIG_IPC_NS=y",
    "CONFIG_NET_NS=y",
    "CONFIG_PID_NS=y",
    "CONFIG_USER_NS=y",
    "CONFIG_UTS_NS=y",
    "CONFIG_VT=y",
    "CONFIG_BT=y",
    "CONFIG_BT_HCIVHCI=y",
    "CONFIG_MODULES=y",
    "CONFIG_MODULE_SIG=y",
    "CONFIG_SECURITY_APPARMOR=y",
    "CONFIG_SECURITY_APPARMOR_BOOTPARAM_VALUE=1",
    "CONFIG_SECURITY_APPARMOR_HASH=y",
    "CONFIG_SECURITYFS=y",
    "CONFIG_SECURITY_PATH=y",
    "CONFIG_SECURITY_NETWORK=y",
    "CONFIG_DEFAULT_SECURITY_APPARMOR=y",
    'CONFIG_DEFAULT_SECURITY="apparmor"',
]
missing = [x for x in required if x not in lines]

forbidden = [
    "CONFIG_MODULE_SIG_FORCE=y",
    "CONFIG_DEFAULT_SECURITY_SELINUX=y",
    "CONFIG_DEFAULT_SECURITY_SMACK=y",
    "CONFIG_DEFAULT_SECURITY_TOMOYO=y",
    "CONFIG_DEFAULT_SECURITY_DAC=y",
]
present_forbidden = [x for x in forbidden if x in lines]

if missing:
    print("Missing required kernel settings:")
    print("\n".join(missing))
if present_forbidden:
    print("Forbidden bring-up kernel settings are enabled:")
    print("\n".join(present_forbidden))
if missing or present_forbidden:
    raise SystemExit(1)

if not re.search(r"^# CONFIG_MODULE_SIG_FORCE is not set$", text, re.M):
    print("Missing explicit '# CONFIG_MODULE_SIG_FORCE is not set' verification")
    raise SystemExit(1)

print(
    "Required Halium/RP2 kernel settings are present; AppArmor is the default "
    "LSM and forced module signing is disabled."
)
