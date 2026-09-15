#!/usr/bin/env python3
"""RP2/Halium 9 bring-up: retain legacy Binder IPC without an LSM label provider.

Only -EOPNOTSUPP takes the no-SID path. Permission errors, allocation failures,
and the existing security_binder_* policy checks are deliberately unchanged.
This is an experimental port compatibility change, not a production security
configuration. A runtime warning confirms whether the candidate path is hit.
"""
import argparse
from pathlib import Path

MARKER = "RP2_BINDER_SECCTX_FALLBACK_V1"
OLD = (
    "\t\tret = security_secid_to_secctx(secid, &secctx, &secctx_sz);\n"
    "\t\tif (ret) {\n"
    "\t\t\treturn_error = BR_FAILED_REPLY;\n"
    "\t\t\treturn_error_param = ret;\n"
    "\t\t\treturn_error_line = __LINE__;\n"
    "\t\t\tgoto err_get_secctx_failed;\n"
    "\t\t}\n"
    "\t\tadded_size = ALIGN(secctx_sz, sizeof(u64));\n"
)
NEW = (
    "\t\tret = security_secid_to_secctx(secid, &secctx, &secctx_sz);\n"
    "\t\tif (ret == -EOPNOTSUPP) {\n"
    "\t\t\t/*\n"
    "\t\t\t * Halium may boot with SELinux disabled and no LSM\n"
    "\t\t\t * secid_to_secctx hook. Pie hwservicemanager can request\n"
    "\t\t\t * a SID but also supports legacy transactions without it.\n"
    "\t\t\t * Do not suppress policy denials or other lookup errors.\n"
    "\t\t\t */\n"
    "\t\t\tpr_warn_once(\"RP2_BINDER_SECCTX_FALLBACK_V1: no LSM context (-EOPNOTSUPP); using legacy transaction\\n\");\n"
    "\t\t\tsecctx = NULL;\n"
    "\t\t\tsecctx_sz = 0;\n"
    "\t\t\tret = 0;\n"
    "\t\t} else if (ret) {\n"
    "\t\t\treturn_error = BR_FAILED_REPLY;\n"
    "\t\t\treturn_error_param = ret;\n"
    "\t\t\treturn_error_line = __LINE__;\n"
    "\t\t\tgoto err_get_secctx_failed;\n"
    "\t\t}\n"
    "\t\tadded_size = ALIGN(secctx_sz, sizeof(u64));\n"
)


def patch_text(text: str) -> str:
    """Fail closed on an unknown source layout; never partially rewrite it."""
    if MARKER in text:
        if text.count(NEW) != 1 or text.count(MARKER) != 1 or OLD in text:
            raise ValueError("Binder marker exists, but patch is partial/ambiguous")
        return text
    if text.count(OLD) != 1:
        raise ValueError(f"Expected one Binder secctx block; found {text.count(OLD)}")
    return text.replace(OLD, NEW, 1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binder", type=Path, help="drivers/android/binder.c")
    parser.add_argument("--check", action="store_true", help="verify, do not modify")
    args = parser.parse_args()
    try:
        source = args.binder.read_text(encoding="utf-8")
        patched = patch_text(source)
        if args.check:
            if source != patched:
                raise ValueError("Binder fallback has not been applied")
        elif source != patched:
            # Sibling rename prevents a interrupted write from truncating source.
            temporary = args.binder.with_name(args.binder.name + ".rp2-new")
            temporary.write_text(patched, encoding="utf-8")
            temporary.chmod(args.binder.stat().st_mode & 0o777)
            temporary.replace(args.binder)
        print(f"PASS: {MARKER}: {args.binder}")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")


if __name__ == "__main__":
    main()
