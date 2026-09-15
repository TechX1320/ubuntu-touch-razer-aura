# Ubuntu Touch bring-up for Razer Phone 2 (aura)

Experimental Ubuntu Touch 24.04 / Halium 9 port for Razer Phone 2
(`aura` / `cheryl2`, SDM845). This is not yet a working or security-complete port.

## Current test layout

- Slot A: custom Lineage 22.2-family Linux 4.9 kernel, Ubuntu Touch system image,
  and official Razer Android 9 vendor (VNDK 28).
- Slot B: working rooted Android safety slot. Never overwrite it during bring-up.
- Boot image: header v1, page size 4096, kernel offset 0x8000,
  ramdisk offset 0x01000000, tags offset 0x100.
- This phone rejected temporary `fastboot boot`; use only the specifically
  verified boot-only artifact and explicitly target `boot_a` for an agreed test.
- Do not flash vendor, system, DTBO, vbmeta, shared firmware, or userdata just
  to test a kernel-only change. Keep the previous working boot-A image locally.

## Binder security-context candidate (September 15, 2026)

The clean capture reaches Ubuntu/systemd and starts Android. Mir selects
`ubports:android2` at priority 272 but cannot obtain HWC. Several unrelated HALs
report `FAILED_TRANSACTION`; repeated healthd registration failures culminate
in the critical-process shutdown at about 28 seconds. The property-area loop
comes later, at about 31 seconds.

`patch-binder-secctx.py` tests a specific kernel compatibility hypothesis:
Pie hwservicemanager requests transaction SIDs, while this bring-up boot uses
`selinux=0`. With no LSM secid-to-context hook, the kernel returns
`-EOPNOTSUPP`, which unpatched Binder treats as a failed transaction. The patch
allows only that unsupported-context case to use the legacy no-SID path.
Other errors and Binder security policy checks remain unchanged. This is NOT
proof that the hypothesis is the device's only blocker.

Runtime evidence to look for:

```
RP2_BINDER_SECCTX_FALLBACK_V1: no LSM context (-EOPNOTSUPP); using legacy transaction
```

Host tests validate the source transform, C branch behavior, and packaged-boot
marker checker. They do not replace an ARM kernel build or physical boot test.
`build.sh` also checks the kernel inside the exact device archive, rejecting
stale cached images without the compiled marker.

The optional initramfs tracer is no longer invoked: its source anchor failed
in run 19, and persistent Ubuntu logs are already available. The script is
retained only for reference, not as a working build dependency.

## Logs and next acceptance criteria

From rooted Android B, Ubuntu's writable logs are under
`/data/system-data/var/log`, not the lower `system_a` filesystem. Collect the
journal and LightDM logs there, plus fresh pstore/pmsg with capture metadata.
Do not reinstate the early v0.3 tracer dependency; it caused a systemd cycle.

The next boot should be checked for the runtime marker, HAL registration,
healthd survival, Android-container uptime beyond 30 seconds, and HWC access.
A lit display alone is not full port validation. Device-specific udev rules,
graphics configuration, and AppArmor still need audit and completion.

## References

- https://docs.ubports.com/en/latest/porting/configure_test_fix/index.html
- https://docs.ubports.com/en/latest/porting/configure_test_fix/Lomiri.html
- https://android.googlesource.com/platform/system/hwservicemanager/+/2aefd64c7371cb52ea654ada5d511cc7c36f42f6/service.cpp
- https://android.googlesource.com/platform/system/hwservicemanager/+/2aefd64c7371cb52ea654ada5d511cc7c36f42f6/ServiceManager.cpp
- https://github.com/LineageOS/android_kernel_razer_sdm845/blob/lineage-22.2/drivers/android/binder.c
