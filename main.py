#!/usr/bin/env python3
"""World news of Sunday 29 November 2026, drawn as one 1024x1024 image.

Pure Python standard library: no network, no installed packages, fully
deterministic (the same bytes on every run). Text is rendered with the
public-domain 8x8 bitmap font font8x8_basic, stored as hex beside this file.

Run:  MAKEFUN_OUTPUT_DIR=out python3 main.py        (default /output)
"""
import math
import os
import struct
import zlib
from pathlib import Path

W, H = 1024, 1024
OUT_NAME = "entry.png"

# --- palette: newsprint on warm paper -------------------------------------
PAPER = (247, 242, 231)
CARD = (255, 255, 255)
INK = (26, 26, 26)
GREY = (96, 93, 84)
NAVY = (16, 36, 62)
NAVY2 = (26, 50, 82)
GOLD = (201, 162, 39)
GOLD_L = (232, 184, 75)
RED = (178, 34, 22)
AMBER = (176, 112, 20)
PURPLE = (107, 63, 160)
BLUE = (37, 99, 168)
SKY = (214, 228, 240)
BORDER = (216, 210, 196)
CREAM = (238, 231, 214)
WHITE = (255, 255, 255)


class Canvas:
    """An RGB canvas backed by one flat bytearray; all drawing is clipped."""

    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))

    def fill_rect(self, x, y, w, h, c):
        x0 = max(x, 0)
        y0 = max(y, 0)
        x1 = min(x + w, self.w)
        y1 = min(y + h, self.h)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(c) * (x1 - x0)
        for yy in range(y0, y1):
            o = (yy * self.w + x0) * 3
            self.px[o:o + len(row)] = row

    def hline(self, x, y, w, c):
        self.fill_rect(x, y, w, 1, c)

    def vline(self, x, y, h, c):
        self.fill_rect(x, y, 1, h, c)

    def line(self, x0, y0, x1, y1, c):
        """Bresenham line, 1px wide."""
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            if 0 <= x0 < self.w and 0 <= y0 < self.h:
                o = (y0 * self.w + x0) * 3
                self.px[o:o + 3] = bytes(c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def disc(self, cx, cy, r, c):
        """Filled circle."""
        for dy in range(-r, r + 1):
            half = int(math.sqrt(max(r * r - dy * dy, 0)))
            self.fill_rect(cx - half, cy + dy, 2 * half + 1, 1, c)

    def ring(self, cx, cy, r, c, thick=2):
        """Circle outline, `thick` px wide."""
        for t in range(thick):
            rr = r - t
            x, y, d = 0, rr, 1 - rr
            while x <= y:
                for sx, sy in ((x, y), (y, x), (-x, y), (-y, x),
                               (x, -y), (y, -x), (-x, -y), (-y, -x)):
                    px, py = cx + sx, cy + sy
                    if 0 <= px < self.w and 0 <= py < self.h:
                        o = (py * self.w + px) * 3
                        self.px[o:o + 3] = bytes(c)
                x += 1
                if d < 0:
                    d += 2 * x + 1
                else:
                    y -= 1
                    d += 2 * (x - y) + 1

    def poly(self, pts, c):
        """Filled polygon (scanline)."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(max(min(ys), 0), min(max(ys), self.h - 1) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                xa = max(int(math.ceil(xs[i])), 0)
                xb = min(int(math.floor(xs[i + 1])), self.w - 1)
                if xb >= xa:
                    self.fill_rect(xa, y, xb - xa + 1, 1, c)


# --- bitmap font ------------------------------------------------------------
def load_font():
    """95 printable ASCII glyphs, 8 bytes each, LSB = leftmost pixel."""
    here = Path(__file__).resolve().parent
    return bytes.fromhex((here / "font8x8.hex").read_text().strip())


FONT = load_font()


def text_w(s, scale):
    return len(s) * 8 * scale


def draw_text(cv, x, y, s, scale, fg, bg):
    """Draw ASCII text; every glyph cell is painted (fg on bg)."""
    fg3, bg3 = bytes(fg), bytes(bg)
    cx = x
    for ch in s:
        code = ord(ch)
        gi = code - 32 if 32 <= code <= 126 else 0
        g = FONT[gi * 8:gi * 8 + 8]
        for row in range(8):
            bits = g[row]
            line = bytearray()
            for col in range(8):
                line += (fg3 if (bits >> col) & 1 else bg3) * scale
            for dy in range(scale):
                yy = y + row * scale + dy
                if 0 <= yy < cv.h:
                    o = (yy * cv.w + cx) * 3
                    cv.px[o:o + len(line)] = line
        cx += 8 * scale
    return cx


def draw_text_centred(cv, cx, y, s, scale, fg, bg):
    draw_text(cv, cx - text_w(s, scale) // 2, y, s, scale, fg, bg)


def wrap(s, max_chars):
    """Greedy word wrap; returns a list of lines, each <= max_chars."""
    lines, cur = [], ""
    for word in s.split(" "):
        trial = word if not cur else cur + " " + word
        if len(trial) <= max_chars:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_para(cv, x, y, s, scale, fg, bg, max_chars, leading=4):
    """Wrapped paragraph; returns the y just below the last line."""
    for line in wrap(s, max_chars):
        draw_text(cv, x, y, line, scale, fg, bg)
        y += 8 * scale + leading
    return y


# --- PNG writer (stdlib only) -----------------------------------------------
def _chunk(typ, data):
    out = struct.pack(">I", len(data)) + typ + data
    return out + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)


def write_png(cv, path):
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)  # filter: None
        raw += cv.px[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + _chunk(b"IEND", b""))
    Path(path).write_bytes(data)
    return len(data)


# --- pictograms (all drawn with code; no photographs) ------------------------
def icon_globe(cv, cx, cy, r, c):
    cv.ring(cx, cy, r, c, 3)
    cv.hline(cx - r, cy, 2 * r + 1, c)
    cv.vline(cx, cy - r, 2 * r + 1, c)
    cv.line(cx - r + 6, cy - r + 10, cx + r - 6, cy - r + 10, c)
    cv.line(cx - r + 6, cy + r - 10, cx + r - 6, cy + r - 10, c)


def icon_ballot(cv, cx, cy, s):
    """Ballot box with a paper slip going in."""
    bx, by = cx - s, cy + s // 2
    cv.fill_rect(bx, by - 22, 52, 24, BLUE)
    cv.fill_rect(bx + 4, by - 28, 44, 6, NAVY2)
    cv.hline(bx + 16, by - 28, 20, PAPER)
    cv.poly([(cx - 6, by - 52), (cx + 8, by - 52), (cx + 2, by - 28),
             (cx - 12, by - 28)], WHITE)
    cv.line(cx - 4, by - 46, cx + 2, by - 40, RED)
    cv.line(cx + 2, by - 40, cx + 8, by - 50, RED)
    cv.hline(bx, by + 2, 52, NAVY2)


def icon_swiss(cv, cx, cy, s):
    """Swiss cross on a red field, with a small ballot slip."""
    bx, by = cx - s, cy - s
    cv.fill_rect(bx, by, 2 * s, 2 * s, RED)
    cw = s // 3
    cv.fill_rect(cx - cw // 2, by + 6, cw, 2 * s - 12, WHITE)
    cv.fill_rect(bx + 6, cy - cw // 2, 2 * s - 12, cw, WHITE)
    cv.poly([(cx + 8, by - 18), (cx + 20, by - 18), (cx + 16, by + 2),
             (cx + 4, by + 2)], PAPER)
    cv.line(cx + 9, by - 12, cx + 13, by - 8, RED)
    cv.line(cx + 13, by - 8, cx + 18, by - 15, RED)


def icon_tanker(cv, cx, cy, s):
    """Oil tanker with a fireball above the deck."""
    hx, hy = cx - s - 6, cy + 6
    cv.fill_rect(hx, hy, 2 * s + 12, 12, INK)
    cv.poly([(hx + 2 * s + 12, hy), (hx + 2 * s + 18, hy + 6),
             (hx + 2 * s + 12, hy + 12)], INK)
    cv.fill_rect(hx + 10, hy - 14, 26, 14, NAVY2)
    cv.fill_rect(hx + 44, hy - 20, 10, 20, NAVY2)
    cv.fill_rect(hx + 58, hy - 10, 16, 10, AMBER)
    ox, oy = cx + 4, cy - s + 4
    for a in range(0, 360, 30):
        r0 = 7
        r1 = 18
        ar = math.radians(a)
        cv.line(int(ox + r0 * math.cos(ar)), int(oy + r0 * math.sin(ar)),
                int(ox + r1 * math.cos(ar)), int(oy + r1 * math.sin(ar)), RED)
    cv.disc(ox, oy, 6, AMBER)
    cv.disc(ox, oy, 3, RED)
    cv.hline(cx - s - 10, cy + s + 4, 2 * s + 34, BLUE)
    cv.hline(cx - s - 2, cy + s + 10, 2 * s + 18, BLUE)


def icon_radar(cv, cx, cy, s):
    """Radar dish with sweeping signal and falling debris."""
    cv.line(cx - 14, cy + 20, cx + 14, cy + 20, INK)
    cv.line(cx, cy + 20, cx, cy + 4, INK)
    cv.poly([(cx - 22, cy - 2), (cx + 22, cy - 2), (cx, cy + 14)], NAVY2)
    cv.line(cx, cy + 2, cx + 20, cy - 18, GOLD)
    cv.disc(cx + 22, cy - 20, 3, GOLD)
    cv.ring(cx, cy - 2, 26, GOLD, 2)
    for dx, dy in ((-26, 12), (-18, 22), (24, 14)):
        cv.disc(cx + dx, cy + dy, 3, AMBER)
    cv.line(cx - 26, cy + 4, cx - 18, cy + 22, AMBER)
    cv.line(cx + 24, cy + 6, cx + 18, cy + 22, AMBER)


# --- layout ------------------------------------------------------------------
MARGIN = 32


def panel(cv, x, y, w, h, accent):
    cv.fill_rect(x, y, w, h, CARD)
    cv.fill_rect(x, y, w, 5, accent)
    cv.hline(x, y + h - 1, w, BORDER)
    cv.vline(x, y, h, BORDER)
    cv.vline(x + w - 1, y, h, BORDER)


def story_panel(cv, x, y, w, h, accent, tag, headline, summary, icon):
    panel(cv, x, y, w, h, accent)
    tx = x + 18
    draw_text(cv, tx, y + 16, tag, 2, accent, CARD)
    draw_text(cv, tx, y + 42, headline, 2, INK, CARD)
    icon(cv, x + 48, y + 132, 26)
    sx = x + 92
    sw = w - 92 - 18
    draw_para(cv, sx, y + 76, summary, 2, INK, CARD, sw // 16, leading=4)


def build():
    cv = Canvas(W, H, PAPER)

    # --- masthead ---------------------------------------------------------
    cv.fill_rect(0, 0, W, 116, NAVY)
    icon_globe(cv, 74, 58, 32, GOLD_L)
    draw_text_centred(cv, W // 2 + 20, 26, "SUNDAY 29 NOVEMBER 2026", 4, WHITE, NAVY)
    draw_text_centred(cv, W // 2 + 20, 74, "THE WORLD IN ONE IMAGE", 2, GOLD_L, NAVY)
    cv.fill_rect(0, 116, W, 4, GOLD)

    # --- lead story: Spain votes --------------------------------------------
    lx, ly, lw, lh = MARGIN, 132, W - 2 * MARGIN, 208
    panel(cv, lx, ly, lw, lh, RED)
    draw_text(cv, lx + 18, ly + 16, "EUROPE  /  SPAIN", 2, RED, CARD)
    icon_ballot(cv, lx + lw - 78, ly + 58, 26)
    draw_text(cv, lx + 18, ly + 44, "SPAIN VOTES: PP SET TO WIN", 3, INK, CARD)
    draw_para(cv, lx + 18, ly + 84,
              "SPANIARDS VOTE IN A SNAP ELECTION. POLLS GIVE THE PP "
              "31.4% AND THE PSOE 29.1%; FEIJOO NEEDS VOX FOR THE "
              "176 SEATS OF A MAJORITY. SANCHEZ'S 8 YEARS ARE ON THE "
              "LINE. POLLS CLOSE 8 P.M., RESULTS TONIGHT.",
              2, INK, CARD, 52, leading=4)
    draw_text(cv, lx + 18, ly + 176,
              "VOX AT 17.9% IN FINAL POLL  /  38.7M ELIGIBLE VOTERS",
              2, AMBER, CARD)

    # --- grid: four more stories -------------------------------------------
    gw, gh = (W - 2 * MARGIN - 16) // 2, 214
    gy1, gy2 = 356, 582
    story_panel(cv, MARGIN, gy1, gw, gh, RED, "EUROPE  /  SWITZERLAND",
                "SWISS VOTE ON ARMS EXPORTS",
                "SWISS VOTE ON FOUR PROPOSALS. ARMS EXPORTS ARE A "
                "COIN TOSS: 49% YES, 46% NO. A VAT RISE FOR A 13TH "
                "PENSION TOO.",
                icon_swiss)
    story_panel(cv, MARGIN + gw + 16, gy1, gw, gh, BLUE, "ASIA  /  TAIWAN",
                "TAIWAN: KMT 11, DPP 10",
                "ALL 22 RACES COUNTED: KMT 11, DPP 10, ONE "
                "INDEPENDENT. THE DPP DOUBLED FROM 5 IN 2022. THE "
                "NUCLEAR REFERENDUM PASSED.",
                icon_ballot)
    story_panel(cv, MARGIN, gy2, gw, gh, NAVY, "MIDDLE EAST  /  HORMUZ",
                "TWO MORE TANKERS HIT MINES",
                "IRAN SAYS TWO TANKERS HIT MINES AND BURNED NEAR "
                "KHASAB. THE U.S. CALLS IT A FABRICATION. NO "
                "INDEPENDENT PROOF.",
                icon_tanker)
    story_panel(cv, MARGIN + gw + 16, gy2, gw, gh, AMBER, "MIDDLE EAST  /  KUWAIT",
                "2 ITALIANS KILLED IN KUWAIT",
                "DRONE DEBRIS KILLED TWO ITALIAN TECHNICIANS AT AN "
                "AIR-DEFENCE SITE. KUWAIT AND ITALY BLAME IRAN. "
                "TEHRAN DENIES IT.",
                icon_radar)

    # --- also today ---------------------------------------------------------
    ax, ay, aw, ah = MARGIN, 812, W - 2 * MARGIN, 112
    cv.fill_rect(ax, ay, aw, ah, NAVY2)
    draw_text(cv, ax + 18, ay + 14, "ALSO TODAY", 2, GOLD_L, NAVY2)
    also = [
        "GAZA: FUNERALS HELD FOR 2 MSF STAFF; 18 KILLED IN 48 HOURS",
        "ZELENSKY: MERKURY SEA-DRONE STRIKE HAD NO EU COORDINATION",
        "TRUMP SAYS HE ASKED PUTIN TO PULL BACK IN EUROPE",
    ]
    yy = ay + 40
    for item in also:
        cv.disc(ax + 26, yy + 7, 4, GOLD_L)
        draw_text(cv, ax + 40, yy, item, 2, WHITE, NAVY2)
        yy += 22

    # --- footer: sources -----------------------------------------------------
    fy = 944
    cv.hline(MARGIN, fy, W - 2 * MARGIN, BORDER)
    draw_text_centred(cv, W // 2, fy + 14,
                      "SOURCES: REUTERS - AP - AFP - SRF - CEC - IRNA - BBC",
                      1, GREY, PAPER)
    draw_text_centred(cv, W // 2, fy + 30,
                      "DRAWN WITH CODE. NO PHOTOGRAPHS. EVERY EVENT REPORTED ON 29 NOVEMBER 2026.",
                      1, GREY, PAPER)
    return cv


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = build()
    path = os.path.join(out_dir, OUT_NAME)
    size = write_png(cv, path)
    print(f"wrote {path} ({cv.w}x{cv.h}, {size} bytes)")


if __name__ == "__main__":
    main()
