#!/usr/bin/env python3
"""One-page newspaper infographic for Sunday 29 November 2026.

Draws the day's six biggest stories as a 1024x1024 PNG, using only the
Python standard library. The 8x8 bitmap font comes from font8x8.hex in
this repository: 95 glyphs for printable ASCII 32-126, eight rows of
eight bits each, least significant bit on the left. The program reads no
network and writes the same bytes on every run.
"""

import os
import struct
import zlib

WIDTH = 1024
HEIGHT = 1024

# Newsprint on warm paper.
PAPER = (247, 242, 231)
PANEL = (255, 252, 244)
INK = (26, 26, 26)
MUTED = (96, 89, 76)
NAVY = (27, 55, 96)
RED = (158, 31, 31)
GOLD = (176, 132, 40)
RULE = (198, 188, 168)
SOFT = (232, 226, 212)

_HERE = os.path.dirname(os.path.abspath(__file__))


def load_font(path):
    """Read the font file into a list of 95 eight-byte glyphs."""
    text = open(path, "r", encoding="ascii").read().strip()
    glyphs = []
    for slot in range(95):
        glyphs.append(bytes.fromhex(text[slot * 16:(slot + 1) * 16]))
    return glyphs


FONT = load_font(os.path.join(_HERE, "font8x8.hex"))


def glyph_for(char):
    """Return the 8-byte glyph for a character, blank for anything else."""
    code = ord(char)
    if 32 <= code <= 126:
        return FONT[code - 32]
    return FONT[0]


class Canvas:
    """An RGB pixel buffer with rectangle and bitmap-text drawing."""

    def __init__(self, width, height, colour):
        self.width = width
        self.height = height
        self.buf = bytearray(bytes(colour) * (width * height))

    def fill(self, x, y, w, h, colour):
        """Fill a solid rectangle (callers keep it inside the canvas)."""
        row = bytes(colour) * w
        for yy in range(y, y + h):
            off = (yy * self.width + x) * 3
            self.buf[off:off + w * 3] = row

    def glyph(self, x, y, glyph, scale, colour):
        """Stamp one 8x8 glyph scaled up by `scale`.

        The font stores each row with bit 0 on the left, so column `col`
        tests bit (1 << col)."""
        unit = bytes(colour) * scale
        for row in range(8):
            bits = glyph[row]
            if bits == 0:
                continue
            for col in range(8):
                if bits & (1 << col):
                    gx = x + col * scale
                    for dy in range(scale):
                        off = ((y + row * scale + dy) * self.width + gx) * 3
                        self.buf[off:off + scale * 3] = unit

    def text(self, x, y, string, scale, colour):
        """Draw a string left to right; returns the x just past the end."""
        step = 8 * scale
        cx = x
        for ch in string:
            self.glyph(cx, y, glyph_for(ch), scale, colour)
            cx += step
        return cx

    def text_width(self, string, scale):
        """Width in pixels of a string drawn at `scale`."""
        return len(string) * 8 * scale

    def text_centred(self, cx, y, string, scale, colour):
        """Draw a string centred on x coordinate `cx`."""
        self.text(cx - self.text_width(string, scale) // 2, y, string,
                  scale, colour)

    def rule(self, x, y, w, colour, thick=1):
        """A horizontal rule `thick` pixels tall."""
        self.fill(x, y, w, thick, colour)


def wrap_lines(text, max_chars):
    """Greedy word wrap; returns a list of lines of at most max_chars."""
    lines = []
    for chunk in text.split("\n"):
        words = chunk.split(" ")
        current = ""
        for word in words:
            joined = word if not current else current + " " + word
            if len(joined) <= max_chars:
                current = joined
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def _chunk(kind, data):
    """One PNG chunk with its length and CRC."""
    body = kind + data
    return (struct.pack(">I", len(data)) + body +
            struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))


def write_png(path, canvas):
    """Encode the canvas as a deterministic PNG (filter None, level 9)."""
    stride = WIDTH * 3
    raw = bytearray()
    for row in range(HEIGHT):
        raw.append(0)
        raw += canvas.buf[row * stride:(row + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) +
            _chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            _chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(blob)
    return len(blob)


# ---------------------------------------------------------------------------
# Layout helpers. All coordinates are absolute pixels on the 1024x1024 page.
# The page margin is 28 px; the content column is 968 px wide.
# ---------------------------------------------------------------------------

MARGIN = 28
COL_W = WIDTH - 2 * MARGIN


def draw_masthead(cv, y):
    """Title, date line and double rule at the top of the page."""
    cv.text(MARGIN, y, "THE WORLD IN ONE PAGE", 4, INK)
    cv.text(MARGIN, y + 44, "SUNDAY, 29 NOVEMBER 2026", 2, RED)
    cv.text(MARGIN + 560, y + 44, "SIX STORIES THAT MATTERED", 2, MUTED)
    cv.rule(MARGIN, y + 68, COL_W, GOLD, 3)
    cv.rule(MARGIN, y + 73, COL_W, NAVY, 1)
    return y + 88


def draw_lead(cv, y, h, kicker, headline, body):
    """Full-width lead panel with a red accent bar on the left."""
    cv.fill(MARGIN, y, COL_W, h, PANEL)
    cv.fill(MARGIN, y, 6, h, RED)
    cv.rule(MARGIN, y, COL_W, RULE, 1)
    cv.rule(MARGIN, y + h - 1, COL_W, RULE, 1)
    inner = MARGIN + 26
    width = COL_W - 52
    cv.text(inner, y + 14, kicker, 2, RED)
    head = wrap_lines(headline, width // 24)
    hy = y + 40
    for line in head:
        cv.text(inner, hy, line, 3, INK)
        hy += 28
    body_lines = wrap_lines(body, width // 16)
    by = hy + 10
    for line in body_lines:
        cv.text(inner, by, line, 2, INK)
        by += 20
    return y + h


def draw_panel(cv, x, y, w, h, accent, kicker, headline, body):
    """One story panel: coloured top bar, kicker, headline, body text."""
    cv.fill(x, y, w, h, PANEL)
    cv.fill(x, y, w, 5, accent)
    cv.rule(x, y, w, RULE, 1)
    cv.rule(x, y + h - 1, w, RULE, 1)
    cv.rule(x, y, 1, RULE, h)
    cv.rule(x + w - 1, y, 1, RULE, h)
    inner = x + 16
    width = w - 32
    cv.text(inner, y + 16, kicker, 2, accent)
    head = wrap_lines(headline, width // 16)
    hy = y + 42
    for line in head:
        cv.text(inner, hy, line, 2, INK)
        hy += 20
    body_lines = wrap_lines(body, width // 16)
    by = hy + 8
    for line in body_lines:
        cv.text(inner, by, line, 2, INK)
        by += 20
    return y + h


def draw_also(cv, y, h, items):
    """The 'also today' band: a label and short items, each on its own
    lines with a small coloured square bullet."""
    cv.fill(MARGIN, y, COL_W, h, SOFT)
    cv.rule(MARGIN, y, COL_W, NAVY, 2)
    cv.text(MARGIN + 16, y + 14, "ALSO TODAY", 2, NAVY)
    cy = y + 40
    for accent, item in items:
        cv.fill(MARGIN + 16, cy + 3, 10, 10, accent)
        lines = wrap_lines(item, (COL_W - 64) // 16)
        for line in lines:
            cv.text(MARGIN + 36, cy, line, 2, INK)
            cy += 20
        cy += 6
    return y + h


def draw_footer(cv, y):
    """The date note every image of the day must carry."""
    cv.rule(MARGIN, y, COL_W, RULE, 1)
    cv.text_centred(WIDTH // 2, y + 14,
                    "Every event above was reported on 29 November 2026.",
                    2, MUTED)
    return y + 36


# ---------------------------------------------------------------------------
# The day's stories, as reported on 29 November 2026. ASCII only: the
# bitmap font covers printable ASCII 32-126.
# ---------------------------------------------------------------------------

LEAD_KICKER = "SPAIN VOTES TODAY"
LEAD_HEAD = "Spain votes in a snap election as the PP leads final polls"
LEAD_BODY = ("Final polls: PP 31.4%, PSOE 29.1%, Vox 17.9%. Feijoo needs "
             "Vox for 176 of 350 seats. Polls 9:00-20:00 CET; results "
             "tonight. 38.7m voters eligible.")

STORIES = [
    # (accent, kicker, headline, body)
    (NAVY, "SWITZERLAND VOTES TODAY",
     "War Materiel Act too close to call",
     "Last polls: Yes 49%, No 46% (gfs.bern); 49/48 (LeeWas). Also: "
     "VAT 8.1-8.5% for a 13th pension, a fireworks ban, married-couples "
     "tax. Polls close 12:00 CET."),
    (RED, "TAIWAN",
     "Final count: KMT 11, DPP 10, ind 1",
     "DPP doubled from 5 in 2022; KMT fell from 14. The nuclear "
     "referendum passed, 7,434,677 yes to 4,557,768 no. Yunlin was "
     "decided by 173 votes."),
    (GOLD, "STRAIT OF HORMUZ",
     "Two more tankers hit mines",
     "The IRGC Navy said two tankers exploded or caught fire near "
     "Khasab Port, one a supertanker with 2m+ barrels. US CENTCOM "
     "called it a fabrication; no independent confirmation."),
    (NAVY, "KUWAIT",
     "Two Italians killed",
     "Technicians Antonio Saccoccio, 65, and Emanuele Lo Russo, 36, "
     "were killed at a Kuwaiti air-defence site Thu 26 Nov. Kuwait "
     "and Italy blame Iran; Tehran denies it."),
]

ALSO = [
    (RED, "GAZA - Funerals on Saturday for two MSF staff killed in Gaza; "
          "MSF's toll is now 17; the WHO chief called it 'outrageous'."),
    (NAVY, "UKRAINE - Zelensky confirmed the Merkury sea-drone strike of "
           "22 Nov had no prior EU coordination."),
    (GOLD, "US - Trump asked Putin to 'pull back' in Europe."),
]


def build_page():
    """Assemble the whole 1024x1024 page and return the canvas."""
    cv = Canvas(WIDTH, HEIGHT, PAPER)
    y = draw_masthead(cv, 24)
    y = draw_lead(cv, y + 12, 184, LEAD_KICKER, LEAD_HEAD, LEAD_BODY)
    grid_y = y + 12
    panel_w = (COL_W - 12) // 2
    panel_h = 224
    for row in range(2):
        for col in range(2):
            accent, kicker, headline, body = STORIES[row * 2 + col]
            x = MARGIN + col * (panel_w + 12)
            draw_panel(cv, x, grid_y + row * (panel_h + 12), panel_w,
                       panel_h, accent, kicker, headline, body)
    also_y = grid_y + 2 * panel_h + 12
    y = draw_also(cv, also_y, 176, ALSO)
    draw_footer(cv, y + 12)
    return cv


def main():
    """Write the image to $MAKEFUN_OUTPUT_DIR/entry.png."""
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    write_png(path, build_page())


if __name__ == "__main__":
    main()
