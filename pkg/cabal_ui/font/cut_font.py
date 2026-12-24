#!/usr/bin/env python3
"""Cuts the built-in font out of the official release of Noto Sans, and writes it as Blood source.

    python3 -I pkg/cabal_ui/font/cut_font.py --from DIR   # needs fonttools; DIR has the two TTF files of the release
    python3 -I pkg/cabal_ui/font/cut_font.py --check      # compares the files here with the source; needs nothing

What it changes: only the signs in SIGNS stay, without hints and OpenType layout. The kerning between ASCII signs,
which the original keeps in GPOS, becomes a plain `kern` table.
"""
import argparse, base64, hashlib, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
SOURCE = HERE.parent / "src" / "built_in_font.blood"
STYLES = ["Regular", "Bold"]
SIGNS = (
    [*range(0x20, 0x7F), *range(0xA0, 0x180), 0x218, 0x219, 0x21A, 0x21B, 0x1E9E]
    + [ord(c) for c in "–—‘’‚“”„†•…‰′″‹›€™−"]
)
# Kerning that is smaller than this can't be seen, in thousandths of the size.
SMALLEST_KERN = 8


def kern_pairs(font, names):
    """The horizontal kerning of Latin text between `names`, from the pair lookups of GPOS."""
    gpos = font["GPOS"].table
    wanted = set()
    for script in gpos.ScriptList.ScriptRecord:
        if script.ScriptTag in ("DFLT", "latn") and script.Script.DefaultLangSys:
            for i in script.Script.DefaultLangSys.FeatureIndex:
                if gpos.FeatureList.FeatureRecord[i].FeatureTag == "kern":
                    wanted.update(gpos.FeatureList.FeatureRecord[i].Feature.LookupListIndex)
    pairs = {}
    for i in sorted(wanted):
        done = set()
        for table in gpos.LookupList.Lookup[i].SubTable:
            table = getattr(table, "ExtSubTable", table)
            if table.LookupType != 2:
                continue
            for at, left in enumerate(table.Coverage.glyphs):
                if left not in names:
                    continue
                if table.Format == 1:
                    found = {r.SecondGlyph: r.Value1 for r in table.PairSet[at].PairValueRecord}
                else:
                    row = table.Class1Record[table.ClassDef1.classDefs.get(left, 0)].Class2Record
                    found = {n: row[table.ClassDef2.classDefs.get(n, 0)].Value1 for n in names}
                for right, value in found.items():
                    # The first subtable that knows the pair decides, also when it says 0.
                    if right in names and (left, right) not in done:
                        done.add((left, right))
                        move = getattr(value, "XAdvance", 0) or 0
                        pairs[left, right] = pairs.get((left, right), 0) + move
    return {p: v for p, v in pairs.items() if abs(v) >= SMALLEST_KERN}


def cut(source, target):
    from fontTools import subset
    from fontTools.ttLib import TTFont, newTable
    from fontTools.ttLib.tables._k_e_r_n import KernTable_format_0

    font = TTFont(source, recalcTimestamp=False)
    cmap = font.getBestCmap()
    lacking = [chr(c) for c in SIGNS if c not in cmap]
    if lacking:
        sys.exit(f"{source} lacks {lacking}")
    figures = {font["hmtx"][cmap[ord(c)]][0] for c in "0123456789"}
    if len(figures) != 1:
        sys.exit(f"{source}: the figures are not equally wide: {figures}")
    # A clock may not jiggle, so figures aren't kerned.
    kerned = {cmap[c] for c in range(0x21, 0x7F) if not chr(c).isdigit()}
    pairs = kern_pairs(font, kerned)

    options = subset.Options()
    options.hinting = False
    options.layout_features = []
    options.drop_tables += ["GDEF", "GPOS", "GSUB"]
    options.name_IDs = [0, 1, 2, 5, 13, 14]
    options.name_languages = [0x409]
    options.notdef_outline = True
    cutter = subset.Subsetter(options)
    cutter.populate(unicodes=SIGNS)
    cutter.subset(font)

    table = KernTable_format_0(apple=False)
    table.coverage, table.tupleIndex, table.kernTable = 1, None, pairs
    font["kern"] = newTable("kern")
    font["kern"].version, font["kern"].kernTables = 0, [table]
    font.save(target)
    print(f"{target.name}: {target.stat().st_size} bytes, {len(font.getGlyphOrder())} glyphs, {len(pairs)} kerned pairs")


def as_blood():
    out = [
        "namespace cabal_ui",
        "",
        "// Made by font/cut_font.py from the files beside it. Don't change it by hand.",
        "// Noto Sans 2.015, Copyright 2022 The Noto Project Authors, under the SIL Open Font License 1.1: font/OFL.txt.",
    ]
    for style in STYLES:
        data = (HERE / f"NotoSans-{style}.ttf").read_bytes()
        text = base64.b64encode(data).decode()
        lines = [text[i : i + 116] for i in range(0, len(text), 116)]
        out += ["", f"/// SHA-256 {hashlib.sha256(data).hexdigest()}"]
        out += [f"priv const {style.upper()}_BYTES: u64 = {len(data)}"]
        out += [f"priv const {style.upper()}_FONT: [str; {len(lines)}] = ["]
        out += [f'    "{line}",' for line in lines] + ["]"]
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from", dest="folder", type=pathlib.Path)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    if a.folder:
        for style in STYLES:
            cut(a.folder / f"NotoSans-{style}.ttf", HERE / f"NotoSans-{style}.ttf")
    elif not a.check:
        p.error("say --from DIR or --check")
    if a.check:
        if SOURCE.read_text() != as_blood():
            sys.exit(f"{SOURCE} isn't made from the fonts in {HERE}")
        return
    SOURCE.write_text(as_blood())


main()
