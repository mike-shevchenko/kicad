#!/usr/bin/env python3
"""Swap files recorded by a ki command with their .BAK backups."""
# Written with the help of Kimi.
# Run as "ki undo" through the ki launcher, or directly as "python ki_undo.py".

import argparse
import os

from ki_common_lib import MODIFICATION_LOG, die, exit_with, help_formatter, shown

DESCRIPTION = "Swap files recorded in ki_modified.txt with their .BAK backups."

EPILOG = """\
Run this in the project directory where a modifying ki command created ki_modified.txt. Every
listed file is exchanged with its .BAK through a temporary third name. The log is kept, so a
second ki undo swaps the files back. All files and backups are checked before any are swapped.
"""

TEMPORARY_SUFFIX = ".ki-undo"


def modified_paths():
    if not os.path.isfile(MODIFICATION_LOG):
        die("no %s here; run from the project directory after a modifying command" %
            MODIFICATION_LOG)
    with open(MODIFICATION_LOG, encoding="utf-8") as handle:
        paths = [line for line in handle.read().splitlines() if line]
    if not paths:
        die("%s lists no files" % MODIFICATION_LOG)
    return paths


def preflight(paths):
    for path in paths:
        if not os.path.isfile(path):
            die("modified file is missing: %s" % shown(path))
        backup = path + ".BAK"
        if not os.path.isfile(backup):
            die("backup file is missing: %s" % shown(backup))
        if os.path.lexists(path + TEMPORARY_SUFFIX):
            die("temporary path already exists: %s" % shown(path + TEMPORARY_SUFFIX))


def swap(path):
    backup = path + ".BAK"
    temporary = path + TEMPORARY_SUFFIX
    os.rename(path, temporary)
    try:
        os.rename(backup, path)
        os.rename(temporary, backup)
    except OSError:
        if os.path.isfile(path) and not os.path.exists(backup):
            os.rename(path, backup)
        if os.path.exists(temporary) and not os.path.exists(path):
            os.rename(temporary, path)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ki undo", description=DESCRIPTION, epilog=EPILOG,
        formatter_class=help_formatter)
    parser.parse_args(argv)
    paths = modified_paths()
    preflight(paths)
    for path in paths:
        swap(path)
        print("Swapped: %s" % shown(path))
    return 0


if __name__ == "__main__":
    exit_with(main)
