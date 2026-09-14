# Ubuntu Touch bring-up for Razer Phone 2 (aura)

Experimental Ubuntu Touch / Halium bring-up for the **Razer Phone 2 (`aura` / `cheryl2`)**.

Current baseline:
- Qualcomm SDM845
- Linux 4.9 Lineage kernel family
- Android boot image header v1
- 4096-byte boot page size
- kernel offset `0x00008000`
- ramdisk offset `0x01000000`
- tags offset `0x00000100`
- Halium 9 userspace target

The first test builds are intended for **temporary `fastboot boot boot.img` testing only**. Do not flash experimental images unless a specific test step says to do so.

The initial bring-up deliberately leaves the phone's existing DTBO/vendor layout untouched. The goal is to prove kernel + Ubuntu Touch ramdisk/rootfs boot first, then move device hardware support over incrementally.
