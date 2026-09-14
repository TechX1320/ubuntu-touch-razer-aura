#!/usr/bin/env python3
import pathlib
import sys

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
]
missing = [x for x in required if x not in text]
if missing:
    print("Missing required kernel settings:")
    print("\n".join(missing))
    raise SystemExit(1)
print("Required Halium kernel settings are present.")
