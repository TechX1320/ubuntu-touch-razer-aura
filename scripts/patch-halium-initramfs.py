#!/usr/bin/env python3
import gzip
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MARKER = "RP2_INITRAMFS_TRACE_V1"


def run(cmd, *, cwd=None, stdin=None, stdout=None):
    subprocess.run(cmd, cwd=cwd, stdin=stdin, stdout=stdout, check=True)


def replace_once(text: str, old: str, new: str, desc: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ERROR: expected exactly one {desc} anchor, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-halium-initramfs.py <halium-boot-ramdisk.img>")

    ramdisk = Path(sys.argv[1]).resolve()
    if not ramdisk.is_file():
        raise SystemExit(f"ERROR: ramdisk not found: {ramdisk}")

    magic = ramdisk.read_bytes()[:2]
    if magic != b"\x1f\x8b":
        raise SystemExit(f"ERROR: expected gzip-compressed ramdisk, got magic {magic.hex()}")

    with tempfile.TemporaryDirectory(prefix="rp2-initrd-") as td:
        root = Path(td) / "root"
        root.mkdir()

        # Extract the existing initramfs.
        with gzip.open(ramdisk, "rb") as gz:
            proc = subprocess.run(
                ["cpio", "-idm", "--quiet", "--no-absolute-filenames"],
                cwd=root,
                stdin=gz,
                check=False,
            )
        if proc.returncode != 0:
            raise SystemExit(f"ERROR: cpio extraction failed with code {proc.returncode}")

        halium = root / "scripts" / "halium"
        if not halium.is_file():
            raise SystemExit("ERROR: /scripts/halium missing from ramdisk")

        text = halium.read_text(encoding="utf-8")
        if MARKER in text:
            print(f"{MARKER} already present; leaving ramdisk unchanged")
            return

        # Persistent trace helper. The trace lives at the root of userdata, which
        # is /tmpmnt during initramfs and /userdata after the normal-boot move.
        helper = r'''
# RP2_INITRAMFS_TRACE_V1
RP2_TRACE_PATH=""
rp2_trace() {
    _rp2_msg="$*"
    tell_kmsg "RP2TRACE: $_rp2_msg"
    if [ -n "${RP2_TRACE_PATH:-}" ]; then
        _rp2_uptime="$(cut -d ' ' -f1 /proc/uptime 2>/dev/null)"
        printf '[%s] %s\n' "${_rp2_uptime:-?}" "$_rp2_msg" >> "$RP2_TRACE_PATH" 2>/dev/null || true
        sync
    fi
}

rp2_trace_dump() {
    if [ -z "${RP2_TRACE_PATH:-}" ]; then
        return 0
    fi
    {
        echo "----- RP2 trace dump -----"
        echo "cmdline: $(cat /proc/cmdline 2>/dev/null)"
        echo "slot_suffix: $(grep -o 'androidboot\\.slot_suffix=..' /proc/cmdline 2>/dev/null | cut -d '=' -f2)"
        echo "mounts:"
        cat /proc/mounts 2>/dev/null
        echo "system partition links:"
        ls -l /dev/disk/by-partlabel/system* 2>/dev/null || true
        echo "vendor partition links:"
        ls -l /dev/disk/by-partlabel/vendor* 2>/dev/null || true
        echo "--------------------------"
    } >> "$RP2_TRACE_PATH" 2>/dev/null || true
    sync
}

'''
        text = replace_once(
            text,
            "halium_panic() {\n",
            helper + "halium_panic() {\n",
            "halium_panic",
        )

        # Start a brand-new persistent trace immediately after userdata is mounted.
        userdata_mount = "mount -o discard,$OPTIONS $path /tmpmnt\n"
        userdata_trace = userdata_mount + r'''RP2_TRACE_PATH="/tmpmnt/rp2-initramfs.log"
: > "$RP2_TRACE_PATH" 2>/dev/null || true
rp2_trace "userdata-mounted path=$path options=discard,$OPTIONS"
rp2_trace_dump
'''
        text = replace_once(text, userdata_mount, userdata_trace, "userdata mount")

        text = replace_once(
            text,
            'tell_kmsg "Halium rootfs is $imagefile $_syspart"\n',
            'tell_kmsg "Halium rootfs is $imagefile $_syspart"\n'
            'rp2_trace "rootfs-selected imagefile=$imagefile syspart=$_syspart file_layout=$file_layout"\n',
            "rootfs selection",
        )

        # Record whether /halium-system really became mounted before image detection.
        image_mode_anchor = "# Identify image mode: either \"rootfs\" or \"system\"\n"
        image_mode_insert = r'''if grep -q ' /halium-system ' /proc/mounts 2>/dev/null; then
    rp2_trace "halium-system-mounted OK"
else
    rp2_trace "halium-system-mounted FAIL"
fi
''' + image_mode_anchor
        text = replace_once(text, image_mode_anchor, image_mode_insert, "image mode")

        text = replace_once(
            text,
            "identify_android_image\n",
            "identify_android_image\n"
            'rp2_trace "android-image-identified mode=$ANDROID_IMAGE_MODE file_layout=$file_layout"\n',
            "identify_android_image call",
        )

        # Preserve the Android image mount exit code, because adding tracing after
        # the mount would otherwise make the existing '$?' warning meaningless.
        text = text.replace(
            'mount -o loop,$MOUNT "/tmpmnt/$ANDROID_IMAGE" $MOUNT_LOCATION\n',
            'mount -o loop,$MOUNT "/tmpmnt/$ANDROID_IMAGE" $MOUNT_LOCATION\n'
            'RP2_ANDROID_MOUNT_STATUS=$?\n'
            'rp2_trace "android-image-mount source=/tmpmnt/$ANDROID_IMAGE target=$MOUNT_LOCATION mode=$MOUNT status=$RP2_ANDROID_MOUNT_STATUS"\n',
            1,
        )
        text = text.replace(
            'mount -o loop,$MOUNT "/halium-system/var/lib/lxc/android/$ANDROID_IMAGE" $MOUNT_LOCATION\n',
            'mount -o loop,$MOUNT "/halium-system/var/lib/lxc/android/$ANDROID_IMAGE" $MOUNT_LOCATION\n'
            'RP2_ANDROID_MOUNT_STATUS=$?\n'
            'rp2_trace "android-image-mount source=/halium-system/var/lib/lxc/android/$ANDROID_IMAGE target=$MOUNT_LOCATION mode=$MOUNT status=$RP2_ANDROID_MOUNT_STATUS"\n',
            1,
        )
        text = replace_once(
            text,
            '[ $? -eq 0 ] || tell_kmsg "WARNING: Failed to mount Android system.img."\n',
            '[ ${RP2_ANDROID_MOUNT_STATUS:-1} -eq 0 ] || tell_kmsg "WARNING: Failed to mount Android system.img."\n'
            'rp2_trace "android-image-mount-complete status=${RP2_ANDROID_MOUNT_STATUS:-unknown}"\n',
            "Android image mount status",
        )

        text = replace_once(
            text,
            "identify_boot_mode\n",
            "identify_boot_mode\n"
            'rp2_trace "boot-mode=$BOOT_MODE android_image_mode=$ANDROID_IMAGE_MODE"\n',
            "identify_boot_mode call",
        )

        text = replace_once(
            text,
            'tell_kmsg "Normal boot"\n',
            'tell_kmsg "Normal boot"\n'
            'rp2_trace "normal-boot-enter rootmnt=$rootmnt"\n',
            "Normal boot",
        )

        text = replace_once(
            text,
            "mount --move /halium-system ${rootmnt}\n",
            "mount --move /halium-system ${rootmnt}\n"
            'rp2_trace "moved-halium-system-to-rootmnt status=$?"\n',
            "move halium system",
        )

        text = replace_once(
            text,
            "mount --move /tmpmnt ${rootmnt}/userdata\n",
            "mount --move /tmpmnt ${rootmnt}/userdata\n"
            'RP2_USERDATA_MOVE_STATUS=$?\n'
            'if [ -e "${rootmnt}/userdata/rp2-initramfs.log" ]; then RP2_TRACE_PATH="${rootmnt}/userdata/rp2-initramfs.log"; fi\n'
            'rp2_trace "moved-userdata status=$RP2_USERDATA_MOVE_STATUS trace=$RP2_TRACE_PATH"\n',
            "move userdata",
        )

        text = replace_once(
            text,
            "mount --move /android-rootfs ${rootmnt}/var/lib/lxc/android/rootfs\n",
            "mount --move /android-rootfs ${rootmnt}/var/lib/lxc/android/rootfs\n"
            'rp2_trace "moved-android-rootfs status=$?"\n',
            "move android rootfs",
        )

        text = replace_once(
            text,
            'tell_kmsg "device is $device"\n',
            'tell_kmsg "device is $device"\n'
            'rp2_trace "device=$device"\n',
            "device identification",
        )

        text = replace_once(
            text,
            "process_bind_mounts\n",
            'rp2_trace "process-bind-mounts begin"\n'
            "process_bind_mounts\n"
            'rp2_trace "process-bind-mounts end status=$?"\n',
            "process_bind_mounts call",
        )

        text = replace_once(
            text,
            'mount_android_partitions "${rootmnt}/var/lib/lxc/android/rootfs/fstab*" ${rootmnt}/android ${rootmnt}/userdata\n',
            'rp2_trace "mount-android-partitions begin fstab=${rootmnt}/var/lib/lxc/android/rootfs/fstab*"\n'
            'mount_android_partitions "${rootmnt}/var/lib/lxc/android/rootfs/fstab*" ${rootmnt}/android ${rootmnt}/userdata\n'
            'rp2_trace "mount-android-partitions end status=$?"\n',
            "normal boot mount_android_partitions",
        )

        text = replace_once(
            text,
            'tell_kmsg "moving Android system to /android/system"\n',
            'tell_kmsg "moving Android system to /android/system"\n'
            'rp2_trace "moving-android-system begin"\n',
            "moving Android system",
        )

        text = replace_once(
            text,
            'mount --move /android-system ${rootmnt}/android/system\n',
            'mount --move /android-system ${rootmnt}/android/system\n'
            'rp2_trace "moving-android-system end status=$?"\n',
            "Android system move",
        )

        # Trace every partition selected from Android's fstab. This is especially
        # important now that vendor_a has changed from Android 15 to Android 9.
        text = replace_once(
            text,
            'tell_kmsg "mounting $path as ${mount_root}/$2"\nmount $path ${mount_root}/$2 -t $3 -o $4\n',
            'tell_kmsg "mounting $path as ${mount_root}/$2"\n'
            'rp2_trace "partition-mount begin source=$path target=${mount_root}/$2 fs=$3 opts=$4"\n'
            'mount $path ${mount_root}/$2 -t $3 -o $4\n'
            'RP2_PART_MOUNT_STATUS=$?\n'
            'rp2_trace "partition-mount end source=$path target=${mount_root}/$2 status=$RP2_PART_MOUNT_STATUS"\n',
            "partition mount",
        )

        text = replace_once(
            text,
            '[ "$quiet" != "y" ] && log_begin_msg "Running /scripts/local-bottom"\n',
            'rp2_trace "halium-mountroot-complete entering-local-bottom"\n'
            'rp2_trace_dump\n'
            '[ "$quiet" != "y" ] && log_begin_msg "Running /scripts/local-bottom"\n',
            "local-bottom",
        )

        if MARKER not in text:
            raise SystemExit("ERROR: trace marker missing after patch")
        halium.write_text(text, encoding="utf-8")

        # Repack as a deterministic gzip-compressed newc archive owned by root.
        new_ramdisk = ramdisk.with_suffix(ramdisk.suffix + ".rp2new")
        find = subprocess.Popen(["find", ".", "-print0"], cwd=root, stdout=subprocess.PIPE)
        cpio = subprocess.Popen(
            ["cpio", "--null", "-o", "-H", "newc", "--quiet", "--owner=0:0"],
            cwd=root,
            stdin=find.stdout,
            stdout=subprocess.PIPE,
        )
        assert find.stdout is not None
        find.stdout.close()
        with open(new_ramdisk, "wb") as raw:
            gzip_proc = subprocess.Popen(["gzip", "-9n"], stdin=cpio.stdout, stdout=raw)
            assert cpio.stdout is not None
            cpio.stdout.close()
            gzip_rc = gzip_proc.wait()
        cpio_rc = cpio.wait()
        find_rc = find.wait()
        if find_rc or cpio_rc or gzip_rc:
            raise SystemExit(
                f"ERROR: repack failed find={find_rc} cpio={cpio_rc} gzip={gzip_rc}"
            )

        os.replace(new_ramdisk, ramdisk)

    print(f"Patched {ramdisk} with {MARKER}")


if __name__ == "__main__":
    main()
