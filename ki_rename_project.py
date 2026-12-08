#!/usr/bin/env python3
"""Rename the KiCad project in the current directory. See --help."""
# Written with the help of Kimi.
# Run as "ki rename-project" through the ki launcher, or directly as a Python script.

import os
import sys

from ki_common_lib import TextParser, die, exit_with, help_formatter

DESCRIPTION = "Rename the KiCad project in the current directory."

EPILOG = """\
The current directory must contain exactly one .kicad_pro file. Its base name is the old
project name, and every standard project file with that base name is renamed:

  .kicad_pro  .kicad_prl  .kicad_sch  .kicad_pcb  .kicad_dru  .kicad_wks  .kicad_sym

The project's .pretty footprint library directory is renamed too. Library IDs beginning with
OLD:, exact project names, project filenames and .pretty paths are updated in every KiCad file
below the current directory, and in fp-lib-table and sym-lib-table. This includes schematic
symbol instances, board and symbol footprint references, and footprint sheetfile references.
Other text and non-KiCad files are left unchanged.

After renaming and updating references, the command lists other files whose names still contain
the old project name, recursively, then greps every file case-insensitively and shows all remaining
matches. Binary files are reported when they match, without printing their contents.

The run is refused before changing anything if any destination already exists.

Examples

  ki rename-project controller-v2
  ki rename-project 'controller v2'
"""

SUFFIXES = (".kicad_pro", ".kicad_prl", ".kicad_sch", ".kicad_pcb", ".kicad_dru",
    ".kicad_wks", ".kicad_sym")
REFERENCE_SUFFIXES = SUFFIXES + (".kicad_mod",)
LIBRARY_TABLES = ("fp-lib-table", "sym-lib-table")


def project_name():
    projects = sorted(name for name in os.listdir(".")
        if name.endswith(".kicad_pro") and os.path.isfile(name))
    if not projects:
        die("no .kicad_pro file in the current directory")
    if len(projects) > 1:
        die("more than one .kicad_pro file in the current directory: %s" %
            ", ".join(projects))
    return projects[0][:-len(".kicad_pro")]


def valid_name(name):
    return (name not in ("", ".", "..") and not name.endswith((" ", "."))
        and not any(char in name for char in '/\\<>:"|?*')
        and not any(ord(char) < 32 for char in name))


def same_path(first, second):
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))


def project_files(old_name):
    return [old_name + suffix for suffix in SUFFIXES if os.path.isfile(old_name + suffix)]


def project_paths(old_name):
    paths = project_files(old_name)
    if os.path.isdir(old_name + ".pretty"):
        paths.append(old_name + ".pretty")
    return paths


def report_matches(old_name, known_files):
    named = []
    grepped = []
    old_bytes = old_name.encode("utf-8").lower()
    old_folded = old_name.casefold()
    for root, directories, files in os.walk("."):
        directories.sort()
        for filename in sorted(files):
            path = os.path.relpath(os.path.join(root, filename), ".")
            display = path.replace("\\", "/")
            if old_name in filename and path not in known_files:
                named.append(display)
            with open(path, "rb") as handle:
                data = handle.read()
            if b"\0" in data:
                if old_bytes in data.lower():
                    grepped.append("Binary file %s matches" % display)
                continue
            text = data.decode("utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), 1):
                if old_folded in line.casefold():
                    grepped.append("%s:%d:%s" % (display, number, line))

    print("Other files with %r in their names:" % old_name)
    for line in named or ["(none)"]:
        print("  " + line)
    print("Occurrences of %r:" % old_name)
    for line in grepped or ["(none)"]:
        print("  " + line)


def rename_paths(old_name, new_name):
    sources = project_paths(old_name)
    destinations = [new_name + source[len(old_name):] for source in sources]
    for source, destination in zip(sources, destinations):
        if not same_path(source, destination) and os.path.exists(destination):
            suffix = "/" if os.path.isdir(destination) else ""
            die("destination already exists: %s%s" % (destination, suffix))

    for source, destination in zip(sources, destinations):
        directory = os.path.isdir(source)
        os.rename(source, destination)
        suffix = "/" if directory else ""
        print("%s%s -> %s%s" % (source, suffix, destination, suffix))


def reference_files():
    found = []
    for root, directories, files in os.walk("."):
        directories.sort()
        for filename in sorted(files):
            if filename in LIBRARY_TABLES or filename.endswith(REFERENCE_SUFFIXES):
                found.append(os.path.relpath(os.path.join(root, filename), "."))
    return found


def update_references(old_name, new_name):
    replacements = [(old_name + suffix, new_name + suffix) for suffix in SUFFIXES]
    replacements += [
        (old_name + ".pretty", new_name + ".pretty"),
        (old_name + ":", new_name + ":"),
        ('"' + old_name + '"', '"' + new_name + '"'),
    ]
    for path in reference_files():
        with open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        updated = text
        for old, new in replacements:
            updated = updated.replace(old, new)
        if updated == text:
            continue
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(updated)


def main(argv=None):
    parser = TextParser(
        prog="ki rename-project",
        description=DESCRIPTION, epilog=EPILOG,
        formatter_class=help_formatter)
    parser.add_argument("new_name", metavar="NEW-NAME", help="the new project base name")
    if argv is None and len(sys.argv) == 1:
        parser.print_help()
        return
    args = parser.parse_args(argv)
    if not valid_name(args.new_name):
        die("invalid project name: %r" % args.new_name)

    old_name = project_name()
    if not old_name:
        die("the project has an empty base name")
    known_files = project_files(old_name)
    if args.new_name == old_name:
        print("The project is already named %s." % old_name)
        report_matches(old_name, known_files)
        return
    rename_paths(old_name, args.new_name)
    update_references(old_name, args.new_name)
    report_matches(old_name, known_files)


if __name__ == "__main__":
    exit_with(main)
