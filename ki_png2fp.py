#!/usr/bin/env python3
"""
Convert a 1-bit-style PNG into a KiCad footprint of exact pixel rectangles
on a chosen layer (default F.Mask).

    ki png2fp logo.png ->  logo.kicad_mod
    ki png2fp qr.png --layer F.SilkS --invert ->  qr.kicad_mod

Dark pixels (< 128) become filled rectangles; --invert selects light pixels instead.
The physical pixel size comes from
the PNG's own DPI metadata; set it in Photoshop via Image > Image Size >
Resolution. 84.667 DPI gives 0.3 mm pixels, 101.6 DPI gives 0.25 mm.

Horizontally adjacent pixels are merged into single rectangles, which keeps
the file small without changing the geometry. --courtyard adds an unfilled 0.05 mm rectangle
around the full image, including blank margins, on the graphics layer's side of the PCB.
An existing output file is kept alongside as .BAK before it is overwritten.
"""
# Written with the help of Claude Opus 5.
# Run as "ki png2fp" through the ki launcher, or directly as "python ki_png2fp.py".

from PIL import Image
import argparse
import os
import uuid

from ki_common_lib import exit_with, help_formatter, keep_backup

DEFAULT_LAYER = "F.Mask"
THRESHOLD = 128
DEFAULT_DPI = 84.666666  # 0.3 mm per pixel, used only if the PNG has no DPI


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="ki png2fp", description=__doc__,
        formatter_class=help_formatter)
    parser.add_argument("image", metavar="IMAGE.png",
        help="1-bit-style PNG; dark pixels become filled rectangles")
    parser.add_argument("-o", "--output", metavar="OUT.kicad_mod",
        help="default: the PNG name with a .kicad_mod extension")
    parser.add_argument("--layer", default=DEFAULT_LAYER, metavar="LAYER",
        help="footprint graphics layer (default: F.Mask)")
    parser.add_argument("--invert", action="store_true",
        help="select light pixels instead of dark ones")
    parser.add_argument("--courtyard", action="store_true",
        help="outline the full PNG on the matching F.CrtYd or B.CrtYd layer")
    args = parser.parse_args(argv)
    courtyard_layer = None
    if args.courtyard:
        if args.layer.startswith("F."):
            courtyard_layer = "F.CrtYd"
        elif args.layer.startswith("B."):
            courtyard_layer = "B.CrtYd"
        else:
            parser.error("--courtyard requires a front (F.*) or back (B.*) graphics layer")
    path = args.image
    img = Image.open(path).convert("L")
    w, h = img.size

    dpi = img.info.get("dpi", (DEFAULT_DPI, DEFAULT_DPI))[0] or DEFAULT_DPI
    px = 25.4 / float(dpi)

    # center the artwork on the footprint origin
    x0 = -w * px / 2.0
    y0 = -h * px / 2.0

    rects = []
    pix = img.load()

    def selected(value):
        return value >= THRESHOLD if args.invert else value < THRESHOLD

    for y in range(h):
        x = 0
        while x < w:
            if selected(pix[x, y]):
                run = x
                while run < w and selected(pix[run, y]):
                    run += 1
                rects.append((x, y, run, y + 1))
                x = run
            else:
                x += 1

    name = os.path.splitext(os.path.basename(path))[0]
    out_path = args.output or os.path.splitext(path)[0] + ".kicad_mod"

    keep_backup(out_path)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f'(footprint "{name}"\n')
        f.write("\t(version 20260206)\n")
        f.write('\t(generator "png2kicadmod")\n')
        f.write('\t(generator_version "10.0")\n')
        f.write('\t(layer "F.Cu")\n')
        f.write('\t(attr board_only exclude_from_pos_files exclude_from_bom)\n')
        f.write(f'\t(property "Reference" "G***"\n\t\t(at 0 {y0 - 1:.4f} 0)\n'
            '\t\t(layer "F.Fab")\n\t\t(hide yes)\n'
            f'\t\t(uuid "{uuid.uuid4()}")\n'
            '\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n'
            '\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)\n')
        f.write(f'\t(property "Value" "{name}"\n\t\t(at 0 {y0 + h * px + 1:.4f} 0)\n'
            '\t\t(layer "F.Fab")\n\t\t(hide yes)\n'
            f'\t\t(uuid "{uuid.uuid4()}")\n'
            '\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n'
            '\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)\n')

        if courtyard_layer:
            f.write("\t(fp_rect\n")
            f.write(f"\t\t(start {x0:.4f} {y0:.4f})\n")
            f.write(f"\t\t(end {x0 + w * px:.4f} {y0 + h * px:.4f})\n")
            f.write("\t\t(stroke\n\t\t\t(width 0.05)\n\t\t\t(type solid)\n\t\t)\n")
            f.write("\t\t(fill no)\n")
            f.write(f'\t\t(layer "{courtyard_layer}")\n')
            f.write(f'\t\t(uuid "{uuid.uuid4()}")\n')
            f.write("\t)\n")

        for (a, b, c, d) in rects:
            sx = x0 + a * px
            sy = y0 + b * px
            ex = x0 + c * px
            ey = y0 + d * px
            f.write("\t(fp_rect\n")
            f.write(f"\t\t(start {sx:.4f} {sy:.4f})\n")
            f.write(f"\t\t(end {ex:.4f} {ey:.4f})\n")
            f.write("\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type solid)\n\t\t)\n")
            f.write("\t\t(fill yes)\n")
            f.write(f'\t\t(layer "{args.layer}")\n')
            f.write(f'\t\t(uuid "{uuid.uuid4()}")\n')
            f.write("\t)\n")

        f.write(")\n")


if __name__ == "__main__":
    exit_with(main)
