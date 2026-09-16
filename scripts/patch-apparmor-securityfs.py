#!/usr/bin/env python3
"""Adapt the UBports 4.9 AppArmor tree to Lineage's Qualcomm 4.9 APIs.

UBports' reference integration commit was made against an older 4.9 tree.
Lineage's sdm845 tree has later Qualcomm/VFS and AF_UNIX changes (notably
lookup_one_len2(), current_time(), and lockdep subclasses for nested UNIX socket
state locks). Add only the compatibility glue required by the Zesty AppArmor
backport while preserving the newer Lineage behavior.
"""
from pathlib import Path
import argparse

HEADER_MARKER = "RP2_APPARMOR_SECURITYFS_HEADER_V1"
INODE_MARKER = "RP2_APPARMOR_SECURITYFS_INODE_V1"

HEADER_DECLS = f'''/* {HEADER_MARKER} */
extern int securityfs_pin_fs(void);
extern int __securityfs_setup_d_inode(struct inode *dir, struct dentry *dentry,
                                      umode_t mode, void *data,
                                      const struct file_operations *fops,
                                      const struct inode_operations *iops);
extern struct dentry *securityfs_create_dentry(const char *name, umode_t mode,
                                                struct dentry *parent, void *data,
                                                const struct file_operations *fops,
                                                const struct inode_operations *iops);
'''

HEADER_STUBS = '''static inline int securityfs_pin_fs(void)
{
    return -ENODEV;
}

static inline int __securityfs_setup_d_inode(struct inode *dir,
                                             struct dentry *dentry,
                                             umode_t mode, void *data,
                                             const struct file_operations *fops,
                                             const struct inode_operations *iops)
{
    return -ENODEV;
}

static inline struct dentry *securityfs_create_dentry(const char *name,
                                                       umode_t mode,
                                                       struct dentry *parent,
                                                       void *data,
                                                       const struct file_operations *fops,
                                                       const struct inode_operations *iops)
{
    return ERR_PTR(-ENODEV);
}

'''

INODE_HELPERS = f'''/* {INODE_MARKER} */
int securityfs_pin_fs(void)
{{
    return simple_pin_fs(&fs_type, &mount, &mount_count);
}}

int __securityfs_setup_d_inode(struct inode *dir, struct dentry *dentry,
                               umode_t mode, void *data,
                               const struct file_operations *fops,
                               const struct inode_operations *iops)
{{
    bool is_dir = S_ISDIR(mode);
    struct inode *inode = new_inode(dir->i_sb);

    if (!inode)
        return -ENOMEM;

    inode->i_ino = get_next_ino();
    inode->i_mode = mode;
    /* Preserve the newer VFS API already used by this Lineage 4.9 tree. */
    inode->i_atime = inode->i_mtime = inode->i_ctime = current_time(inode);
    inode->i_private = data;
    if (is_dir) {{
        inode->i_op = iops ? iops : &simple_dir_inode_operations;
        inode->i_fop = &simple_dir_operations;
        inc_nlink(inode);
        inc_nlink(dir);
    }} else {{
        inode->i_fop = fops;
    }}
    d_instantiate(dentry, inode);
    dget(dentry);
    return 0;
}}
EXPORT_SYMBOL_GPL(__securityfs_setup_d_inode);

struct dentry *securityfs_create_dentry(const char *name, umode_t mode,
                                        struct dentry *parent, void *data,
                                        const struct file_operations *fops,
                                        const struct inode_operations *iops)
{{
    struct dentry *dentry;
    int is_dir = S_ISDIR(mode);
    struct inode *dir;
    int error;

    if (!is_dir) {{
        BUG_ON(!fops);
        mode = (mode & S_IALLUGO) | S_IFREG;
    }}

    error = simple_pin_fs(&fs_type, &mount, &mount_count);
    if (error)
        return ERR_PTR(error);

    if (!parent)
        parent = mount->mnt_root;

    dir = d_inode(parent);
    inode_lock(dir);

    /* Keep Qualcomm's mount-aware lookup used by the existing securityfs. */
    dentry = lookup_one_len2(name, mount, parent, strlen(name));
    if (IS_ERR(dentry))
        goto out;

    if (d_really_is_positive(dentry)) {{
        error = -EEXIST;
        goto out1;
    }}

    error = __securityfs_setup_d_inode(dir, dentry, mode, data, fops, iops);
    if (error)
        goto out1;

    inode_unlock(dir);
    return dentry;

out1:
    dput(dentry);
    dentry = ERR_PTR(error);
out:
    inode_unlock(dir);
    simple_release_fs(&mount, &mount_count);
    return dentry;
}}
EXPORT_SYMBOL_GPL(securityfs_create_dentry);

'''


def patch_header(path: Path) -> None:
    text = path.read_text()
    if HEADER_MARKER in text:
        if text.count(HEADER_MARKER) != 1:
            raise ValueError("security.h AppArmor integration marker is ambiguous")
        return

    enabled_anchor = "#ifdef CONFIG_SECURITYFS\n"
    disabled_anchor = "#else /* CONFIG_SECURITYFS */\n"
    if text.count(enabled_anchor) != 1 or text.count(disabled_anchor) != 1:
        raise ValueError("security.h securityfs anchors changed")

    text = text.replace(enabled_anchor, enabled_anchor + HEADER_DECLS, 1)
    text = text.replace(disabled_anchor, disabled_anchor + HEADER_STUBS, 1)
    path.write_text(text)


def patch_inode(path: Path) -> None:
    text = path.read_text()
    if INODE_MARKER in text:
        if text.count(INODE_MARKER) != 1:
            raise ValueError("security/inode.c AppArmor integration marker is ambiguous")
        return

    anchor = '''static struct file_system_type fs_type = {
\t.owner =\tTHIS_MODULE,
\t.name =\t\t"securityfs",
\t.mount =\tget_sb,
\t.kill_sb =\tkill_litter_super,
};

'''
    if text.count(anchor) != 1:
        raise ValueError("security/inode.c fs_type anchor changed")
    text = text.replace(anchor, anchor + INODE_HELPERS, 1)
    path.write_text(text)


def patch_af_unix(path: Path) -> None:
    """Use the lockdep subclass required by Lineage's newer AF_UNIX API."""
    text = path.read_text()
    replacements = (
        ("unix_state_lock_nested(sk2);",
         "unix_state_lock_nested(sk2, U_LOCK_SECOND);"),
        ("unix_state_lock_nested(sk1);",
         "unix_state_lock_nested(sk1, U_LOCK_SECOND);"),
    )

    new_counts = [text.count(new) for _, new in replacements]
    if new_counts == [1, 1]:
        return
    if any(new_counts):
        raise ValueError("AppArmor af_unix nested-lock adaptation is partial")

    for old, _ in replacements:
        if text.count(old) != 1:
            raise ValueError(f"AppArmor af_unix nested-lock anchor changed: {old}")

    for old, new in replacements:
        text = text.replace(old, new, 1)
    path.write_text(text)


def verify(root: Path) -> None:
    header = (root / "include/linux/security.h").read_text()
    inode = (root / "security/inode.c").read_text()
    apparmorfs = (root / "security/apparmor/apparmorfs.c").read_text()
    af_unix = (root / "security/apparmor/af_unix.c").read_text()
    kconfig = (root / "security/apparmor/Kconfig").read_text()

    checks = {
        HEADER_MARKER: header,
        INODE_MARKER: inode,
        "static ssize_t query_label": apparmorfs,
        "config SECURITY_APPARMOR_UNCONFINED_INIT": kconfig,
        "lookup_one_len2(name, mount, parent": inode,
        "current_time(inode)": inode,
        "unix_state_lock_nested(sk2, U_LOCK_SECOND);": af_unix,
        "unix_state_lock_nested(sk1, U_LOCK_SECOND);": af_unix,
    }
    missing = [needle for needle, haystack in checks.items() if needle not in haystack]
    if missing:
        raise ValueError("missing AppArmor integration markers: " + ", ".join(missing))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kernel", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = args.kernel.resolve()

    if not args.check:
        patch_header(root / "include/linux/security.h")
        patch_inode(root / "security/inode.c")
        patch_af_unix(root / "security/apparmor/af_unix.c")
    verify(root)
    print("PASS: RP2 AppArmor/Lineage 4.9 compatibility integration is present")


if __name__ == "__main__":
    main()
