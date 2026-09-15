#!/usr/bin/env python3
import pathlib
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: check-built-config.py <kernel .config>")

p = pathlib.Path(sys.argv[1])
text = p.read_text()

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
]
missing = [x for x in required if x not in text.splitlines()]

forbidden = [
    "CONFIG_MODULE_SIG_FORCE=y",
]
present_forbidden = [x for x in forbidden if x in text.splitlines()]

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

print("Required Halium/RP2 kernel settings are present; forced module signing is disabled.")
