"""Host-side regression tests; these do not replace a kernel/device boot test."""
import gzip
import importlib.util
import io
from pathlib import Path
import shutil
import struct
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


patch = load("binder_patch", ROOT / "scripts/patch-binder-secctx.py")
verify = load("boot_check", ROOT / "scripts/check-binder-boot.py")


def fake_boot(payload=None):
    if payload is None:
        payload = b"test-kernel\0" + verify.MARKER + b"\0"
    kernel = gzip.compress(payload, mtime=0) + b"appended-dtb"
    header = bytearray(4096)
    header[:8] = b"ANDROID!"
    struct.pack_into("<I", header, 8, len(kernel))
    struct.pack_into("<I", header, 36, 4096)
    struct.pack_into("<I", header, 40, 1)
    header[64:73] = b"selinux=0"
    return bytes(header) + kernel


class PatchTests(unittest.TestCase):
    def test_applies_exactly_once(self):
        original = "/* surrounding code */\n" + patch.OLD + "/* end */\n"
        changed = patch.patch_text(original)
        self.assertEqual(changed, original.replace(patch.OLD, patch.NEW))
        self.assertEqual(patch.patch_text(changed), changed)

    def test_missing_anchor_rejected(self):
        with self.assertRaises(ValueError):
            patch.patch_text("unexpected kernel layout")

    def test_multiple_anchors_rejected(self):
        with self.assertRaises(ValueError):
            patch.patch_text(patch.OLD * 2)

    def test_partial_marker_rejected(self):
        with self.assertRaises(ValueError):
            patch.patch_text("/* " + patch.MARKER + " */\n" + patch.OLD)

    def test_changed_patched_code_rejected(self):
        with self.assertRaises(ValueError):
            patch.patch_text(patch.NEW.replace("else if (ret)", "else if (0)"))

    @unittest.skipUnless(shutil.which("cc"), "host C compiler not installed")
    def test_c_branch_semantics(self):
        # Compile the exact replacement block, not a Python reimplementation.
        source = r'''
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#define BR_FAILED_REPLY 123
#define ALIGN(x, a) (((x) + (a) - 1) & ~((a) - 1))
typedef uint64_t u64;
static int wanted_ret, warnings;
static char label[] = "test-context";
static int security_secid_to_secctx(unsigned int id, char **ctx, unsigned int *size)
{
    (void)id;
    if (!wanted_ret) { *ctx = label; *size = sizeof(label); }
    return wanted_ret;
}
#define pr_warn_once(x) do { (void)(x); warnings++; } while (0)
static int transact(int error)
{
    unsigned int secid = 0, secctx_sz = 0;
    char *secctx = NULL;
    size_t added_size;
    int ret, return_error = 0, return_error_param = 0, return_error_line = 0;
    wanted_ret = error;
    warnings = 0;
''' + patch.NEW + r'''
    assert(ret == 0);
    if (error == -EOPNOTSUPP) {
        assert(secctx == NULL && secctx_sz == 0 && added_size == 0);
        assert(warnings == 1);
    } else {
        assert(error == 0 && secctx == label && secctx_sz == sizeof(label));
        assert(added_size >= sizeof(label) && warnings == 0);
    }
    return 0;
err_get_secctx_failed:
    assert(return_error == BR_FAILED_REPLY && return_error_line > 0);
    assert(return_error_param == error && warnings == 0);
    return return_error_param;
}
int main(void)
{
    assert(transact(0) == 0);
    assert(transact(-EOPNOTSUPP) == 0);
    assert(transact(-EACCES) == -EACCES);
    assert(transact(-EPERM) == -EPERM);
    assert(transact(-ENOMEM) == -ENOMEM);
    assert(transact(-EINVAL) == -EINVAL);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "test.c").write_text(source)
            subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                            str(root / "test.c"), "-o", str(root / "test")],
                           check=True, capture_output=True)
            subprocess.run([str(root / "test")], check=True)


class BootTests(unittest.TestCase):
    def test_gzip_kernel_and_appended_dtb(self):
        self.assertEqual(verify.check_boot(fake_boot())["marker"], patch.MARKER)

    def test_old_kernel_rejected(self):
        with self.assertRaisesRegex(ValueError, "STALE KERNEL"):
            verify.check_boot(fake_boot(b"old unpatched kernel"))

    def test_marker_outside_kernel_does_not_pass(self):
        with self.assertRaisesRegex(ValueError, "STALE KERNEL"):
            verify.check_boot(fake_boot(b"old") + verify.MARKER)

    def test_bad_magic_rejected(self):
        with self.assertRaises(ValueError):
            verify.check_boot(b"bad boot image")

    def test_truncated_kernel_rejected(self):
        with self.assertRaises(ValueError):
            verify.check_boot(fake_boot()[:-20])

    def test_wrong_selinux_mode_rejected(self):
        image = fake_boot().replace(b"selinux=0", b"selinux=1")
        with self.assertRaisesRegex(ValueError, "SELinux mode"):
            verify.check_boot(image)

    def test_archive_and_duplicate_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "device_aura.tar.xz"
            data = fake_boot()
            with tarfile.open(path, "w:xz") as archive:
                member = tarfile.TarInfo("./partitions/boot.img")
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
            self.assertEqual(verify.boot_from_archive(path), data)
            with tarfile.open(path, "w:xz") as archive:
                for name in ("partitions/boot.img", "./partitions/boot.img"):
                    member = tarfile.TarInfo(name)
                    member.size = len(data)
                    archive.addfile(member, io.BytesIO(data))
            with self.assertRaisesRegex(ValueError, "exactly one"):
                verify.boot_from_archive(path)


if __name__ == "__main__":
    unittest.main()
