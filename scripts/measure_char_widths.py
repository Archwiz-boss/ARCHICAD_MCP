#!/usr/bin/env python3
"""Measure how narrow and how wide a character can be drawn, for the table in tools/char_widths.py.

    uv run --extra dxf python scripts/measure_char_widths.py [--write] [--show] FONT_FOLDER [FONT_FOLDER ...]

Every TrueType, OpenType and SHX font in the folders counts, except symbol fonts. A width is the advance of the character
divided by the text height. Which height a program means differs, so both are taken: the height of a capital H (for SHX
the height in the font header) gives the widest value, the ascender, when that is larger, the narrowest. The third value
is how far the drawn sign stays off, or passes, an edge of its box; for Chinese signs one in 97 is measured for it.

--write replaces the table. The table and the output hold widths and the number of fonts, no font names; --show
prints the narrowest and widest font of a few characters to check the result. Fonts are not part of this repository."""

from __future__ import annotations

import argparse
import datetime
import logging
import math
import struct
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "src" / "archicad_study_mcp" / "tools" / "char_widths.py"
# Letters whose glyphs are symbols, blanks, line types or dimension signs: no text is written with these fonts.
SYMBOL_FONTS = ("zwadobef", "symap", "symath", "symeteo", "symusic", "syastro", "zgdt", "gdt", "amgdt", "ic-dim", "dim", "cloud",
                "ltypeshp", "special", "spec_bar", "spec_sl", "aehalf", "wingding", "webdings", "symbol", "marlett",
                "holomdl2", "segmdl2", "segoeicons", "mtextra", "outlook", "refspcl", "bssym", "sivan_m")
SINGLE = [chr(c) for c in range(32, 127)] + list("×°")
GROUPS = {"chinese": ((0x3400, 0x4DBF), (0x4E00, 0x9FFF)), "full": ((0xFF01, 0xFF5E),)}


def group_of(code: int) -> str | None:
    if chr(code) in SINGLE:
        return chr(code)
    return next((name for name, ranges in GROUPS.items() if any(a <= code <= b for a, b in ranges)), None)


VECTORS = [(1, 0), (1, .5), (1, 1), (.5, 1), (0, 1), (-.5, 1), (-1, 1), (-1, .5),
           (-1, 0), (-1, -.5), (-1, -1), (-.5, -1), (0, -1), (.5, -1), (1, -1), (1, -.5)]


def truetype(path: Path):
    """{character or group: (narrow, wide, lean)} for every face of the file."""
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib import TTCollection, TTFont
    faces = TTCollection(path, lazy=True).fonts if path.suffix.lower() == ".ttc" else [TTFont(path, lazy=True)]
    for font in faces:
        cmap, glyphs = font.getBestCmap() or {}, font.getGlyphSet()
        if ord("H") not in cmap:
            continue
        pen = BoundsPen(glyphs)
        glyphs[cmap[ord("H")]].draw(pen)
        if not pen.bounds or pen.bounds[3] <= 0:
            continue
        capital, widths = pen.bounds[3], font["hmtx"]
        tall = max(capital, font["hhea"].ascent, getattr(font.get("OS/2"), "usWinAscent", 0))
        out: dict[str, tuple] = {}
        for code, glyph in cmap.items():
            sign, width = group_of(code), widths[glyph][0]
            if sign is None or width <= 0:
                continue
            lean = 0.0
            if sign != "chinese" or code % 97 == 0:
                pen = BoundsPen(glyphs)
                glyphs[glyph].draw(pen)
                if pen.bounds:
                    lean = max(abs(pen.bounds[0]), abs(width - pen.bounds[2])) / capital
            merge(out, sign, (width / tall, width / capital, lean))
        yield out


def merge(out, sign, new):
    old = out.get(sign, new)
    out[sign] = (min(old[0], new[0]), max(old[1], new[1]), max(old[2], new[2]))


class Shx:
    """The advance of the characters of an SHX font: the pen position after its drawing codes."""

    def __init__(self, data: bytes):
        head = data[:40].decode("latin1").lower()
        start = data.index(b"\x1a") + 1
        self.kind = next(k for k in ("bigfont", "unifont", "shapes") if k in head)
        self.shapes: dict[int, bytes] = {}
        if self.kind == "unifont":
            at, info = start + 2, b"\0" * 4
            while at + 4 <= len(data):
                code, size = struct.unpack_from("<HH", data, at)
                record, at = data[at + 4:at + 4 + size], at + 4 + size
                if code == 0:
                    info = record
                elif b"\0" in record:
                    self.shapes[code] = self._codes(record)
        elif self.kind == "shapes":
            _, _, count = struct.unpack_from("<HHH", data, start)
            index = [struct.unpack_from("<HH", data, start + 6 + 4 * n) for n in range(count)]
            at, info = start + 6 + 4 * count, b"\0" * 4
            for code, size in index:
                if code == 0:
                    info = data[at:at + size]
                else:
                    self.shapes[code] = self._codes(data[at:at + size])
                at += size
        else:
            _, count, ranges = struct.unpack_from("<HHH", data, start)
            info = b"\0" * 4
            for n in range(count):
                code, size, at = struct.unpack_from("<HHI", data, start + 6 + 4 * ranges + 8 * n)
                if not size:
                    continue
                if code == 0:
                    info = data[at:at + size]
                else:
                    self.shapes[code] = self._codes(data[at:at + size])
        self.above = info[info.index(b"\0") + 1]

    @staticmethod
    def _codes(record: bytes) -> bytes:
        return record[record.index(b"\0") + 1:]

    def advance(self, code: int) -> float:
        self.x = self.y = 0.0
        self.down, self.inked = True, []
        self.stack: list[tuple[float, float]] = []
        self._run(code, 1.0, 0)
        return self.x

    def _run(self, code, scale, depth):
        if depth > 8 or code not in self.shapes:
            raise ValueError("bad subshape")
        d, i, first = self.shapes[code], 0, scale
        signed = lambda b: b - 256 if b > 127 else b

        def move(dx, dy):
            if not skip:
                before = self.x
                self.x, self.y = self.x + dx * scale, self.y + dy * scale
                if self.down:
                    self.inked += [before, self.x]
        skip = False
        while i < len(d) and d[i]:
            c, now, i = d[i], skip, i + 1
            if c == 14:  # the next code is for vertical text only
                skip = True
                continue
            if c in (1, 2) and not skip:
                self.down = c == 1
            elif c in (3, 4):
                if not skip:
                    scale = scale / d[i] if c == 3 else scale * d[i]
                i += 1
            elif c == 5 and not skip:
                self.stack.append((self.x, self.y))
            elif c == 6 and not skip:
                self.x, self.y = self.stack.pop()
            elif c == 7:
                if self.kind == "unifont" or (self.kind == "bigfont" and d[i] == 0):
                    extended = self.kind == "bigfont"
                    i += extended
                    sub, i = d[i] * 256 + d[i + 1], i + 2
                    if extended:  # a part drawn into a box; the pen returns
                        i += 4
                        skip = False
                        continue
                else:
                    sub, i = d[i], i + 1
                if not skip:
                    self._run(sub, scale, depth + 1)
            elif c in (8, 12):
                move(signed(d[i]), signed(d[i + 1]))
                i += 2 + (c == 12)
            elif c in (9, 13):
                while d[i] or d[i + 1]:
                    move(signed(d[i]), signed(d[i + 1]))
                    i += 2 + (c == 13)
                i += 2
            elif c in (10, 11):
                begin, end = (d[i], d[i + 1]) if c == 11 else (0, 0)
                radius = d[i] if c == 10 else d[i + 2] * 256 + d[i + 3]
                i += 2 if c == 10 else 5
                turn, spec = (-1 if d[i - 1] & 128 else 1), d[i - 1] & 127
                octants = (spec & 7) or 8
                a = (spec >> 4) * 45
                b = a + turn * 45 * (octants if not end else octants - 1 + end / 256)
                a += turn * 45 * begin / 256
                move(*(radius * (f(math.radians(b)) - f(math.radians(a))) for f in (math.cos, math.sin)))
            elif c > 15:
                move(*((c >> 4) * v for v in VECTORS[c & 15]))
            if now:
                skip = False
        return first


def shx(path: Path):
    font = Shx(path.read_bytes())
    if not font.above:
        return
    out = {}
    for code in font.shapes:
        if font.kind == "bigfont":
            sign = "chinese" if code >= 0xA440 else "full" if 0xA2AF <= code <= 0xA343 else None
        else:
            sign = group_of(code)
        if sign is None:
            continue
        try:
            width = font.advance(code) / font.above
        except (ValueError, IndexError):
            continue
        if width > 0:
            ink = [x / font.above for x in font.inked] or [0.0, width]
            merge(out, sign, (width, width, max(abs(min(ink)), abs(width - max(ink)))))
    if out:
        yield out


def measure(folders):
    """{character or group: [(narrow, wide, lean, file name), ...]} and the names of the files."""
    found, names = {}, set()
    for folder in folders:
        for path in sorted(Path(folder).rglob("*")):
            read = {".ttf": truetype, ".otf": truetype, ".ttc": truetype, ".shx": shx}.get(path.suffix.lower())
            if not read or path.name.lower() in names or path.stem.lower().startswith(SYMBOL_FONTS):
                continue
            try:
                faces = list(read(path))
            except Exception as exc:  # noqa: BLE001 - one unreadable font must not end the run
                print(f"skipped {path.name}: {type(exc).__name__}", file=sys.stderr)
                continue
            if faces:
                names.add(path.name.lower())
            for widths in faces:
                for sign, values in widths.items():
                    found.setdefault(sign, []).append((*values, path.name))
    return found, names


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()
    logging.disable(logging.WARNING)
    found, names = measure(args.folders)
    if args.show:
        for key in (*GROUPS, *"WG1i(x "):
            rows = found[key]
            print(repr(key), "narrowest", [(round(r[0], 3), r[3]) for r in sorted(rows)[:4]],
                  "widest", [(round(r[1], 3), r[3]) for r in sorted(rows, key=lambda r: -r[1])[:5]],
                  "lean", [(round(r[2], 3), r[3]) for r in sorted(rows, key=lambda r: -r[2])[:3]])
    lines = [f"    {key!r}: ({min(r[0] for r in rows):.3f}, {max(r[1] for r in rows):.3f}, {max(r[2] for r in rows):.3f}),"
             for key, rows in sorted(found.items(), key=lambda r: (r[0] not in GROUPS, r[0]))]
    counts = [sum(n.endswith(".shx") == s for n in names) for s in (False, True)]
    print(f"{counts[0]} TrueType and OpenType files, {counts[1]} SHX files, {len(lines)} characters")
    if args.write:
        text = TARGET.read_text(encoding="utf-8")
        head, rest = text.split("# --- measured ---\n")[0], text.split("# --- end ---\n")[1]
        today = datetime.date.today().isoformat()
        body = (f'MEASURED = "{today}: {counts[0]} TrueType and OpenType files, {counts[1]} SHX files"\n'
                "WIDTHS = {\n" + "\n".join(lines) + "\n}\n")
        TARGET.write_text(head + "# --- measured ---\n" + body + "# --- end ---\n" + rest, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
