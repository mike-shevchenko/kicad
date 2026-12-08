# kicad

Helper scripts and useful stuff for KiCad.

## Installation

Every tool runs through one launcher, as `ki VERB [ARGUMENTS]`; `ki --help` lists the verbs.
Install its wrappers into any directory already on PATH, so `ki` works from any of cmd.exe,
git-bash and MSYS2:

  python ki.py install C:/programs

That writes `ki.cmd` and `ki`, containing the absolute path of `ki.py`, so re-run it after
moving the scripts.

The tools can also be run directly, as `python ki_VERB.py ...` - the launcher is optional.

NOTE: Some tools need some dependencies - they report if any of them is missing.

## Renaming a project: `ki rename-project`

Run `ki rename-project NEW-NAME` in a directory containing exactly one `.kicad_pro` file. It renames the project file and the project's standard `.kicad_prl`, `.kicad_sch`, `.kicad_pcb`, `.kicad_dru`, `.kicad_wks` and `.kicad_sym` companions, plus its `.pretty` footprint library directory. It updates library IDs, exact project names, project filenames and `.pretty` paths throughout the KiCad files in the directory tree, including `fp-lib-table` and `sym-lib-table`. After renaming and updating references, it lists all other files whose names still contain the old project name, then case-insensitively shows every remaining content match with its file, line number and text; binary matches are reported without their contents. Other text and non-KiCad files are left unchanged, and an existing destination stops the command before anything changes.

## Murom component library

`murom.kicad_sym` and `murom.pretty/` hold symbols and footprints shared by the Agat projects. Project-local footprint libraries retain only project-specific components such as QR codes. The projects reference this library as `${KIPRJMOD}/../kicad/murom.kicad_sym` and `${KIPRJMOD}/../kicad/murom.pretty`.

## Images at natural size

Every image and PDF page that `ki release` and `ki diff` draw is at exactly 400 dpi of the
board itself, and the PNG files record it. That is close to a phone screen's density, so a
board viewed at 100% appears at about its real size, and small silkscreen can be judged as it
will read on the board. A PDF page is the board with a small margin, not the drawing sheet, so
it prints at the board's own size.

## Tests

The tests need Python 3 and Pillow. Run them from the repository root:

```
python -m unittest discover tests
```

## Comparing boards: `ki diff`

`ki diff OLD.kicad_pcb NEW.kicad_pcb` writes a PDF with one page per layer that differs, at the
board's natural size: what only the old version had in red, what only the new one has in
cyan, the rest faint, and the drill holes compared the same way on every page. A summary page
at the end names the layers that changed. A diff of one small change takes a couple of
seconds, since a layer whose plots are identical is settled without rendering anything.

It also serves as git's diff driver for boards; the setup is two lines:

  echo *.kicad_pcb diff=kicad_diff >> .gitattributes
  git config --local diff.kicad_diff.command "C:/programs/ki.cmd diff --git-diff"

And as an external diff tool in Fork, under Preferences, Integration, Diff Tools:

  Title:      KiCad PCB
  Path:       C:\programs\ki.cmd
  Arguments:  diff $REMOTE $LOCAL

Fork hands the old version over as `$REMOTE`, hence the order. Run `ki diff --help` for the
rest: where the PDFs go, `--all-layers`, and `--clean`.
