"""Draws the pictures in the profile README, as text on old machines:

    generated/banner.svg    a home computer: my name in ASCII art with colors going
                            round, stars, "whoami" typed on its keyboard, and my
                            repositories going by on a strip below the screen
    generated/stats.svg     a printer: numbers from the GitHub API, and languages by
                            bytes of code, on paper that comes out a line at a time
    generated/contributions.svg
                            the days of the last year, on an old monitor with a beam
                            going over it
    generated/disk-NAME.svg a floppy disk for each of my main projects (DISKS), which
                            links to it in the README

    python3 stats.py        # .github/workflows/stats.yml runs this every week

Every piece of text sits on a grid of character cells, so it lines up in
whichever monospace font the reader's computer has. Forks don't count. With
GITHUB_TOKEN set (as it is in the workflow) the stats also show the
contributions of the last year, and their picture is drawn; without it, 60
requests an hour are allowed, enough to run this once.
"""

import datetime
import hashlib
import html
import json
import os
import pathlib
import random
import re
import urllib.request

USER = os.environ.get("GITHUB_REPOSITORY_OWNER") or "dzutrinh"  # GitHub sets it in the workflow, nothing does on my Mac
TOKEN = os.environ.get("GITHUB_TOKEN")
CACHE = os.environ.get("STATS_CACHE")  # a folder to keep API answers in, while working on the drawing
OUT = pathlib.Path(__file__).parent / "generated"

PROMPT = f"{USER}@mac ~ %"  # the one zsh shows in the Mac's Terminal
TYPED = len(PROMPT) + 1  # the column where a command starts

# What "whoami" prints: a tag, then the line. Edit these and run the script.
INFO = [
    ("research", "Data Mining Researcher: high-utility itemset and pattern mining"),
    ("play", "Retro Games | Text-Mode and Terminal UIs | DOS"),
    ("code", "Pascal | C | Swift | x86 Assembly"),
    ("pixels", "Color quantization, dithering, ray casting, a NES emulator in Pascal"),
    ("mac", "Small macOS utilities in Swift"),
]

# ------------------------------------------------------------------- the grid

COLS = 90  # characters across
CW, LH = 8.4, 19  # a cell, in pixels, for 14px text
PAD, TOP = 22, 44  # space at the sides, and above the first row
W = round(COLS * CW + 2 * PAD)
FONT = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', 'DejaVu Sans Mono', monospace"

# Eight hues that stay apart for color-blind readers: darker for bars, lighter for text.
MARK = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"]
TEXT = ["#6eaaf2", "#f28c5e", "#3fd09c", "#eab63e", "#ef86ae", "#58c458", "#ada3f3", "#f28585"]

STYLE = f"""
text {{ font-family: {FONT}; font-size: 14px; fill: #f0efec; }}
.dim {{ fill: #8a897f; }}
.sec {{ fill: #c3c2b7; }}
.b {{ font-weight: 700; }}
.other {{ fill: #6f6e68; stroke: #6f6e68; }}
.track {{ fill: #62625d; }}
.fill {{ stroke-width: .5; }}
{" ".join(f".h{i} {{ fill: {c}; }}" for i, c in enumerate(TEXT))}
{" ".join(f".s{i} {{ fill: {c}; stroke: {c}; }}" for i, c in enumerate(MARK))}
.t {{ animation: on .01s linear backwards; }}
@keyframes on {{ from {{ opacity: 0; }} }}
@keyframes off {{ to {{ opacity: 0; }} }}
.cur {{ fill: #f0efec; animation: blink 1s steps(1) infinite; }}
@keyframes blink {{ 50% {{ opacity: 0; }} }}
.star {{ animation: twinkle 3.2s ease-in-out infinite; }}
@keyframes twinkle {{ 0%, 100% {{ opacity: .12; }} 50% {{ opacity: .95; }} }}
.logo g {{ animation: hue 8s linear infinite; }}
.logo text {{ fill: inherit; }}
.logo .g2 {{ opacity: .67; }}
.logo .g1 {{ opacity: .4; }}
@keyframes hue {{ {" ".join(f"{i * 12.5:g}% {{ fill: {c}; }}" for i, c in enumerate(TEXT + TEXT[:1]))} }}
@media (prefers-reduced-motion: reduce) {{
* {{ animation: none !important; }}
.typing {{ display: none; }}
}}
"""


def x_of(col):
    return PAD + col * CW


def y_of(row):  # the baseline of a row
    return TOP + row * LH + 14


def text(col, row, s, cls="", delay=None, step=0.0, y=None):
    """The words of s, each in its cells. With a delay they appear one after another."""
    out, y = "", y_of(row) if y is None else y
    for m in re.finditer(r"\S+", s):
        word, style = m.group(), ""
        if delay is not None:
            style = f' style="animation-delay: {delay:.2f}s"'
            delay += step
        fit = f' textLength="{len(word) * CW:.1f}"' if len(word) > 1 else ""
        out += f'<text x="{x_of(col + m.start()):.1f}" y="{y}" class="{cls}"{fit}{style}>{html.escape(word)}</text>'
    return out + "\n"


def gauge(col, row, cells, fraction, cls):
    """A bar of block characters, to an eighth of a cell, and a shaded track up to its full length."""
    eighths = max(1, round(fraction * cells * 8))
    full = eighths // 8
    bar, out = "█" * full + " ▏▎▍▌▋▊▉"[eighths % 8].strip(), ""
    for start, s, c in ((full, "░" * (cells - full), "track"), (0, bar, f"{cls} fill")):  # the track goes on under the bar's last, partial cell
        if s:  # stretched to their cells, and a thin outline, so no gaps show between them
            out += f'<text x="{x_of(col + start):.1f}" y="{y_of(row)}" class="{c}" textLength="{len(s) * CW:.1f}" lengthAdjust="spacingAndGlyphs">{s}</text>'
    return out + "\n"


def cursor(col, row):
    return f'<rect class="cur" x="{x_of(col):.1f}" y="{y_of(row) - 13}" width="{CW - 1}" height="16"/>'


# --------------------------------------------------------------- the machines

EDGE, INK = "#8f8873", "#5d5747"  # the outline of a case, and what is printed on it


def picture(h, label, css, defs, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" role="img" '
        f'aria-label="{html.escape(label, quote=True)}">\n<style>{STYLE}{css}</style>\n'
        f'<defs><linearGradient id="case" x2="0" y2="1"><stop offset="0" stop-color="#d9d2bf"/><stop offset="1" stop-color="#b5ad98"/></linearGradient>{defs}</defs>\n'
        f"{body}</svg>\n"
    )


def rect(x, y, w, h, fill, r=0, more=""):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r:g}" fill="{fill}" {more}/>'


def badge(x, y):
    return f'<text x="{x}" y="{y}" style="fill: {INK}; font-weight: 700; letter-spacing: 2px">{html.escape(USER)}</text>\n'


def shrink(scale, x, y, body):
    """The body, with the top left corner of its first row at x, y."""
    return f'<g transform="translate({x - scale * PAD:.2f} {y - scale * TOP:.2f}) scale({scale})">\n{body}</g>\n'


def tube(left, top, right, bottom, body):
    """The glass of a screen, which bulges a little on every side, and what's on it: (defs, drawing)."""
    x, y = (left + right) / 2, (top + bottom) / 2
    edge = f"M{left + 15} {top + 4} Q{x} {top - 6} {right - 15} {top + 4} Q{right - 1} {top + 5} {right} {top + 20} Q{right + 6} {y} {right} {bottom - 20} "
    edge += f"Q{right - 1} {bottom - 5} {right - 15} {bottom - 4} Q{x} {bottom + 6} {left + 15} {bottom - 4} Q{left + 1} {bottom - 5} {left} {bottom - 20} Q{left - 6} {y} {left} {top + 20} Q{left + 1} {top + 5} {left + 15} {top + 4}Z"
    defs = (
        f'<clipPath id="glass"><path d="{edge}"/></clipPath>'
        f'<linearGradient id="shine" x2=".35" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".09"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        f'<pattern id="scan" width="4" height="3" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="#000" opacity=".2"/></pattern>'
    )
    return defs, (
        f'<path d="{edge}" fill="none" stroke="#3a372f" stroke-width="12" stroke-linejoin="round"/><path d="{edge}" fill="url(#tube)"/>\n'
        f'<g clip-path="url(#glass)">\n{body}{rect(0, 0, W, bottom + 9, "url(#scan)")}{rect(0, 0, W, bottom + 9, "url(#shine)")}</g>\n'
    )


KEYS = [  # a name, and how many letters wide the key is
    [("tab", 1.5), *((c, 1) for c in "QWERTYUIOP[]"), ("\\", 1.5)],
    [("caps", 1.75), *((c, 1) for c in "ASDFGHJKL;'"), ("return", 2.25)],
    [("shift", 2.25), *((c, 1) for c in "ZXCVBNM,./"), ("shift", 2.75)],
    [("control", 2), ("option", 2), ("", 7), ("option", 2), ("control", 2)],
]


def computer(rows, body, tape, pressed, reading, label, css=""):
    """A home computer, with this many rows of text on its screen and the tape on a strip below it.
    pressed: {key: when it goes down}. reading: when the light of the drive starts and stops."""
    bottom = round(74 + rows * LH * 0.9)
    defs, screen = tube(40, 24, 760, bottom, shrink(0.9, 60, 42, body))
    y = bottom + 68  # where the keyboard starts
    out = rect(12.5, 0.5, 775, y, "url(#case)", 16, f'stroke="{EDGE}"') + "\n" + screen + badge(42, y - 26)
    out += rect(168, y - 48, 400, 32, "#2b2822", 5, f'stroke="{EDGE}"') + rect(173, y - 44, 390, 24, "#0d1512", 3)
    out += f'<g class="strip" clip-path="url(#strip)">\n{shrink(0.95, 178, y - 40.5, tape)}</g>\n'
    out += rect(596, y - 42, 130, 7, "#3a372f", 2) + rect(640, y - 46, 42, 15, "#a59d87", 2, f'stroke="{EDGE}"') + rect(742, y - 43, 14, 8, "#4a1d14", 2, 'class="drive"')
    out += f'\n<path d="M14 {y}h772l13 14v112q0 14-14 14h-770q-14 0-14-14v-112z" fill="url(#case)" stroke="{EDGE}"/><path d="M14 {y}h772l13 14h-798z" fill="#a39b85"/>\n'
    for j, line in enumerate(KEYS):
        x = 34
        for name, size in line:
            down = f' class="key" style="--at: {pressed[name]:.2f}s"' if name in pressed else ""
            out += f"<g{down}>" + rect(x, y + 24 + 26.5 * j, size * 48.8 - 4, 23, "#efe9da" if len(name) < 2 else "#cbc4b1", 4, 'stroke="#857e6a"')
            out += f'<text x="{x + 8:g}" y="{y + 39 + 26.5 * j}" style="font-size: 10px; fill: #4c4739">{html.escape(name)}</text></g>' if name else "</g>"
            x += size * 48.8
        out += "\n"
    defs += (
        f'<clipPath id="strip"><rect x="176" y="{y - 44}" width="384" height="24"/></clipPath><linearGradient id="tube"><stop stop-color="#141413"/></linearGradient>'
        f'<filter id="glow" x="-5%" y="-40%" width="110%" height="180%"><feGaussianBlur stdDeviation="2" result="blur"/>'
        f'<feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
    )
    start, stop = reading
    css += f"""
.strip text {{ fill: #62e0c3; }} .strip .dim {{ fill: #2c6f60; }} .strip .h3 {{ fill: #ffc65c; }}
.key {{ animation: press .2s ease-out var(--at); }} .key rect {{ animation: shade .2s ease-out var(--at); }}
@keyframes press {{ 0%, 55% {{ transform: translateY(2.5px); }} }}
@keyframes shade {{ 0%, 55% {{ fill: #a9a18b; }} }}
.drive {{ animation: drive .4s steps(1) {start:.2f}s {round((stop - start) / 0.4)}; }}
@keyframes drive {{ 0%, 50% {{ fill: #ff6a3d; }} 25%, 70% {{ fill: #6b2a1b; }} }}
"""
    return picture(y + 141, label, css, defs, out)


PAPER = f"""
text {{ fill: #2b2f33; }} .sec {{ fill: #3d4247; }} .dim {{ fill: #9aa394; }} .h0 {{ fill: #1f5fa8; }} .track {{ fill: #a3b3a2; }}
.s0 {{ fill: #2a6fc4; stroke: #2a6fc4; }} .s1 {{ fill: #c94f20; stroke: #c94f20; }} .s3 {{ fill: #b87900; stroke: #b87900; }}
"""


def printer(rows, body, label):
    """A printer, and this many rows of text on the striped paper that comes out of it."""
    line = LH * 0.92
    slot = round(36 + (rows + 0.6) * line)  # how far the paper shows
    paper = rect(24, 8, 752, slot + 30, "#f7f6ee", 0, 'stroke="#c9c8bd"')
    paper += "".join(rect(24, 22 + r * line, 752, line, "#dcebdc") for r in range(1, rows + 1, 2)) + "\n"
    paper += "".join(f'<circle cx="{x}" cy="{y}" r="4.6" fill="#3b3a36" opacity=".8"/>' for x in (40, 760) for y in range(20, slot + 20, 22))
    paper += f'\n<path d="M56 8V{slot + 30}M744 8V{slot + 30}M24 8.5H776" stroke="#b7b6aa" stroke-dasharray="3 3"/>\n' + shrink(0.92, 52, 21.5, body)
    out = f'<g clip-path="url(#out)"><g class="feed">{paper}</g></g>\n'
    out += f'<path d="M14 {slot + 6}q0-8 8-8h756q8 0 8 8l13 22v36q0 12-12 12h-774q-12 0-12-12v-36z" fill="url(#case)" stroke="{EDGE}"/>' + rect(20, slot - 3, 760, 9, "#2f2c26", 4)
    out += f'<path d="M2 {slot + 28}h796" stroke="{EDGE}"/>\n' + badge(36, slot + 58)
    out += "".join(rect(x, slot + 46, 40, 14, "#cbc4b1", 4, 'stroke="#857e6a"') for x in (640, 688)) + rect(746, slot + 50, 14, 7, "#3fd09c", 2, f'class="busy" stroke="{INK}"') + "\n"
    steps = rows + 2
    css = f"""{PAPER}.feed {{ animation: feed {steps * 0.24:.2f}s steps({steps}) .4s backwards; }}
@keyframes feed {{ from {{ transform: translateY({slot - 4}px); }} }}
.busy {{ animation: busy .24s steps(1) .4s {steps}; }}
@keyframes busy {{ 50% {{ fill: #1d5c46; }} }}
"""
    return picture(slot + 77, label, css, f'<clipPath id="out"><rect width="{W}" height="{slot}"/></clipPath>', out)


def monitor(rows, body, label, css=""):
    """An old monitor, with this many rows of text on its screen."""
    bottom = y_of(rows - 1) + 26
    case = bottom + 42  # where the case ends and its foot starts
    defs, screen = tube(23, 22, W - 23, bottom, body)
    defs += '<radialGradient id="tube" cx=".5" cy=".45" r=".75"><stop offset="0" stop-color="#15241d"/><stop offset="1" stop-color="#080d0b"/></radialGradient>'
    out = f'<path d="M{W / 2 - 150} {case - 2}h300l26 17h-352z" fill="{EDGE}"/>\n' + rect(0.5, 0.5, W - 1, case - 1, "url(#case)", 16, f'stroke="{EDGE}"') + "\n" + screen + badge(34, case - 13)
    out += "".join(f'<g stroke="{EDGE}" fill="#c4bca7"><circle cx="{W - 128 + 26 * i}" cy="{case - 18}" r="8"/><path d="M{W - 128 + 26 * i} {case - 25}v6"/></g>' for i in range(3))
    out += rect(W - 50, case - 21, 16, 6, "#3fd09c", 2, f'stroke="{INK}"') + "\n"
    return picture(case + 16, label, css, defs, out)


# ----------------------------------------------------------------- the banner

# Capital letters in the TheDraw font "cFh hOEr", done by pC wIZARd, the way
# patorjk.com/software/taag draws them. After the last "|" of a row comes how
# bright each of its characters is: 3 is white, 2 light grey, 1 dark grey.
CFH_HOER = r"""
A
.______  |3322111
:      \ |3      1
|   .   ||2   1   1
|   :   ||1   2   1
|___|   ||11223   2
    |___||    21233
B
._______ |33221111
: __   / |3 11   1
|  |>  \ |2  11  1
|  |>   \|1  22   2
|_______/|221112233
C
._______ |33221111
:_.  ___\|322  1111
|  : |/\ |2  1 111
|    /  \|1    1  2
|. _____/|22 111233
 :/      | 21
 :       | 2
D
.______  |3322111
:_ _   \ |32 1   1
|   |   ||2   1   1
| . |   ||2 1 1   2
|. ____/ |33 11233
 :/      | 22
 :       | 2
E
._______|33221111
: .____/|3 111122
| : _/\ |2 1 111
|   /  \|1   1  2
|_.: __/|2211 233
   :/   |   12
F
._______|33221111
:_ ____/|32 11111
|   _/  |2   11
|   |   |1   2
|_. |   |111 3
  :/    |  23
  :     |  2
G
._____  |332211
:_ ___\ |32 1111
|   |___|2   1111
|   /  ||1   1  1
|. __  ||22 21  2
 :/ |. || 22 12 3
 :   :/ | 3   23
     :  |     2
H
.___.__  |3322112
:   |  \ |3   1  3
|   :   ||2   1   2
|   .   ||2   1   1
|___|   ||33221   2
    |___||    22233
I
.___ |3321
: __||2 111
| : ||1 2 1
|   ||1   1
|   ||1   2
|___||11233
J
.________ |332211111
:____.   \|321111   2
 __|  :/ || 111  12 3
|     :  ||1     2  2
 \__. __/ | 1233 111
    :/    |    22
    :     |    2
K
.____/\ |2211233
:   /  \|2   2  2
|.  ___/|11  2111
|     \ |1     1
|      \|2      1
|___\  /|33212  2
     \/ |     33
L
.___    |3322
|   |   |3   1
|   |   |2   1
|   |/\ |1   233
|   /  \|1   2  2
|______/|11111233
M
._____.___ |3321112111
:         ||3         1
|   \  /  ||2   2  2  1
|   |\/   ||1   233   1
|___| |   ||11111 2   2
      |___||      11233
N
.______  |3322112
:      \ |3      3
|       ||2       2
|   |   ||2   1   1
|___|   ||33221   2
    |___||    22233
O
._______  |33211111
: .___  \ |3 1112  1
| :   |  ||2 1   2  1
|     :  ||1     1  2
 \_. ___/ | 123 1233
   :/     |   22
   :      |   2
P
._______ |33221111
: ____  ||3 1112  1
|    :  ||2    2  2
|   |___||1   22233
|___|    |11233
Q
._______  |33211111
: .___  \ |3 1112  1
| :   |  ||2 1   2  1
|     :  ||1     1  2
 \_____. :| 1111123 3
       :/ |       23
       :  |       2
R
.______  |3322111
: __   \ |3 11   2
|  \____||2  111111
|   :  \ |1   1  2
|   |___\|2   11233
|___|    |33221
S
.________|332211111
|    ___/|3    1111
|___    \|2211    1
|       /|1       2
|__:___/ |11121233
   :     |   2
T
_____._|3221122
\__ _:||332 121
  |  :||  2  11
  |   ||  1   1
  |   ||  1   2
  |___||  11233
U
.____     |33221
|    |___ |3    1111
|    |   ||2    1   1
|    :   ||1    1   1
|        ||2        2
|. _____/ |33 211233
 :/       | 22
 :        | 1
V
.___     |3321
|   |___ |3   1211
|   |   ||2   2   1
|   :   ||1   3   1
 \      || 1      2
  \____/ |  111123
W
         ___ |         123
.___    |   ||3321    1   3
:   | /\|   ||3   1 121   2
|   |/  :   ||2   11  2   1
|   /       ||2   1       2
|______/|___||3322111111233
        :    |        2
        :    |        2
X
.___.__  |3322111
|   |  \ |3   1  1
 \_   _/ | 21   11
 /  |  \ | 1  1  3
|   |___||1   11233
|___|    |21231
Y
____   ____|3221   1123
\   \_/   /|3   111   3
 \___ ___/ | 2111 1112
   |   |   |   1   2
   |___|   |   11233
Z
.______ |3221123
\____  ||32111  3
/  ____||2  11112
\      ||1      2
 \__:__|| 1112233
    :   |    2
    ∙   |    2
"""


def letters(font):
    """{letter: its rows, each (the characters, their brightness)}"""
    out = {}
    for line in font.strip("\n").split("\n"):
        art, bar, shades = line.rpartition("|")
        if bar:
            out[letter].append((art, shades.ljust(len(art))))
        else:
            letter = line
            out[letter] = []
    return out


LETTERS = letters(CFH_HOER)
SPACE = 4  # columns between two words
PITCH = 17  # pixels from one row of a letter to the next: close enough for one "|" to meet the next


def logo(name):
    """The name in these letters, as big as fits in rows 1 to 6. Each letter is a
    step further round the colors, and the greys of the font are how strong its color is."""
    chars = [c for c in name.upper() if c in LETTERS or c == " "]
    cols = sum(SPACE if c == " " else len(LETTERS[c][0][0]) for c in chars)
    rows = max((len(LETTERS[c]) for c in chars if c != " "), default=1)
    wide, tall = max(cols, 1) * CW, (rows - 1) * PITCH + 14
    scale = min(COLS * CW / wide, 6 * LH / tall)
    x0, y0 = PAD + (COLS * CW - wide * scale) / 2, y_of(1) - 13 + (6 * LH - tall * scale) / 2
    out = f'<g class="logo" filter="url(#glow)" transform="translate({x0:.1f} {y0:.1f}) scale({scale:.3f})">'
    col = n = 0
    for c in chars:
        if c == " ":
            col += SPACE
            continue
        out += f'\n<g class="h{n % len(TEXT)}" style="animation-delay: {-n:g}s">'  # a step further round the colors: a wave; the class is for when nothing moves
        for j, (art, shades) in enumerate(LETTERS[c]):
            for m in re.finditer(r"([123])\1*", shades):  # the characters next to each other of one brightness
                run = art[m.start() : m.end()]
                fit = f' textLength="{len(run) * CW:.1f}"' if len(run) > 1 else ""
                out += f'<text class="g{m.group(1)}" x="{(col + m.start()) * CW:.1f}" y="{11 + j * PITCH}"{fit}>{html.escape(run)}</text>'
        out += "</g>"
        col, n = col + len(LETTERS[c][0][0]), n + 1
    return out + "\n</g>\n"


def banner(name, repos):
    body = logo(name)

    rng = random.Random(1985)  # the same sky every time
    shapes = ".+*.'"  # out here because Python before 3.12 allows no backslash inside an f-string's {}
    taken = set()
    for _ in range(40):
        c, r = rng.randrange(COLS), rng.choice([0, 7])
        if (c, r) not in taken:
            taken |= {(c - 1, r), (c, r), (c + 1, r)}
            body += (
                f'<text class="star h{rng.choice([0, 0, 3, 4, 6])}" x="{x_of(c):.1f}" y="{y_of(r)}" '
                f'style="animation-delay: {-rng.uniform(0, 3.2):.2f}s">{rng.choice(shapes)}</text>\n'
            )

    # whoami, typed at the prompt, and what it prints, a word at a time.
    row, t, command = 8, 0.9, "whoami"
    body += text(0, row, PROMPT, "h2 b")
    for i, ch in enumerate(command):
        body += text(TYPED + i, row, ch, "t", t + 0.11 * i)
    typed = t + 0.11 * len(command)
    body += (
        f'<g class="typing" style="animation: off .01s linear {typed + 0.45:.2f}s forwards">'
        f'<g style="animation: type {typed - t:.2f}s steps({len(command)}) {t:.2f}s forwards">{cursor(TYPED, row)}</g></g>\n'
    )
    t = typed + 0.55
    for i, (tag, line) in enumerate(INFO):
        row += 1
        body += text(2, row, f"[{tag}]", f"t b h{(i * 3 + 1) % 8}", t)
        t += 0.05
        for m in re.finditer(r"\S+", line):
            body += text(14 + m.start(), row, m.group(), "t dim" if m.group() == "|" else "t", t)
            t += 0.035
        t += 0.1
    row, done = row + 1, t
    body += f'<g class="t" style="animation-delay: {t + 0.2:.2f}s">' + text(0, row, PROMPT, "h2 b") + cursor(TYPED, row) + "</g>\n"

    # The repositories with the most stars, going by on the strip.
    names = " +++ ".join(f"{r['name']} *{r['stargazers_count']}" for r in repos[:10]) + " +++ "
    tape = '<g style="animation: tape %ds linear infinite">\n' % round(len(names) / 3.2)
    for k in range(-(-COLS // len(names)) + 1):
        for m in re.finditer(r"\S+", names):
            cls = "dim" if m.group() == "+++" else "h3 b" if m.group().startswith("*") else "sec"
            tape += text(k * len(names) + m.start(), 0, m.group(), cls)
    tape += "</g>\n"

    css = (
        f"@keyframes type {{ to {{ transform: translateX({len(command) * CW:.1f}px); }} }}\n"
        f"@keyframes tape {{ to {{ transform: translateX({-len(names) * CW:.1f}px); }} }}\n"
    )
    label = f"{name}. " + ". ".join(line for _, line in INFO) + "."
    pressed = {ch.upper(): 0.88 + 0.11 * i for i, ch in enumerate(command)}
    return computer(row + 1, body, tape, {**pressed, "return": typed + 0.36}, (typed + 0.4, done), label, css)


# ------------------------------------------------------------------ the stats


def stats(name, rows, shares, slots):
    """rows: (label, number). shares: (language, fraction) from the largest, "Other" last."""
    body = text(2, 0, name, "b") + text(38, 0, "PROFILE STATS") + text(82, 0, "PAGE 1")
    body += text(2, 2, "-- overview --", "h0 b") + text(44, 2, "-- languages, by bytes of code --", "h0 b")
    for i, (label, value) in enumerate(rows):  # a label, dots, and its number at the right
        number = f"{value:,}"
        dots = "." * (38 - len(label) - len(number) - 2)
        body += text(2, 3 + i, label, "sec") + text(2 + len(label) + 1, 3 + i, dots, "dim")
        body += text(40 - len(number), 3 + i, number, "b")
    longest = max(share for _, share in shares)
    for i, (lang, share) in enumerate(shares):  # a gauge, to the scale of the longest
        percent = f"{share:.1%}" if share >= 0.001 else "<0.1%"
        body += text(44, 3 + i, lang[:13], "sec") + gauge(58, 3 + i, 23, share / longest, slots[lang])
        body += text(88 - len(percent), 3 + i, percent, "b")
    label = "; ".join(f"{label}: {value:,}" for label, value in rows) + ". Languages: " + "; ".join(f"{lang} {share:.1%}" for lang, share in shares)
    return printer(3 + max(len(rows), len(shares)), body, label)


# ---------------------------------------------------------- the contributions

WEEK, DAY = 12.6, 1.25  # pixels from one week to the next; how many times wider than a character a day is
WEEKS = 53  # what fits, and all that GitHub gives
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
SHADES = "░▒▓██"  # a day of each level

# Each day climbs the shades to its own; then, every 8 seconds, a beam crosses the year in 4.
MONITOR = f"""
.phosphor {{ fill: #8fb5a4; }}
{" ".join(f".l{i} {{ --c: {c}; --lit: {lit}; fill: var(--c); }}" for i, (c, lit) in enumerate([("#4d5f57", "#b4d6c7"), ("#238a64", "#d8fff0"), ("#2aa277", "#d8fff0"), ("#32b988", "#d8fff0"), ("#4fe3ad", "#f2fffa")]))}
.day {{ animation: on .01s linear calc(var(--at) + var(--k) * .1s) backwards, lit 8s linear calc(3s + var(--beam)) infinite; }}
.climb {{ opacity: 0; animation: climb .1s linear calc(var(--at) + var(--k) * .1s); }}
@keyframes climb {{ 0%, 99% {{ opacity: 1; }} }}
@keyframes lit {{ 0%, 14%, 100% {{ fill: var(--c); }} 1% {{ fill: var(--lit); }} }}
.beam {{ opacity: 0; animation: beam 8s linear 3s infinite; }}
@keyframes beam {{ 0% {{ opacity: 1; transform: none; }} 54% {{ opacity: 1; }} 54.01%, 100% {{ opacity: 0; }} 54%, 100% {{ transform: translateX({WEEKS * WEEK * 1.08:.1f}px); }} }}
"""


def days(cells, cls, k):
    """Days of one kind in a week: their rows, all with the character of shade k."""
    if not cells:
        return ""
    week, rows = cells[0][0], [row for _, row in cells]
    x = " ".join([f"{week * WEEK / DAY:.1f}"] * len(rows))
    return f'<text class="l{k} {cls}" style="--k: {k}" x="{x}" y="{" ".join(str(y_of(row)) for row in rows)}">{SHADES[k] * len(rows)}</text>'


def contributions(calendar):
    """The calendar of the GraphQL API: a column for each week, Sunday at the top."""
    weeks = [week["contributionDays"] for week in calendar["weeks"]][-WEEKS:]
    left = x_of(7)
    body, month = "", None
    for w, week in enumerate(weeks[:-1]):  # a month's name over the first week that starts in it
        first = datetime.date.fromisoformat(week[0]["date"])
        if first.month != month and (w or first.day < 15):
            body += f'<text class="phosphor" x="{left + w * WEEK:.1f}" y="{y_of(0)}">{first:%b}</text>'
        month = first.month
    for row, name in ((2, "Mon"), (4, "Wed"), (6, "Fri")):
        body += text(3, row, name, "phosphor")
    body += f'\n<g transform="translate({left:.1f} 0) scale({DAY} 1)">\n'
    for w, week in enumerate(weeks):
        level = {(w, 1 + day["weekday"]): LEVELS[day["contributionLevel"]] for day in week}
        body += f'<g style="--at: {0.3 + 0.035 * w:.2f}s; --beam: {4 * w / WEEKS:.2f}s">'
        for k in range(len(SHADES)):
            body += days([c for c in level if level[c] > k], "climb", k) + days([c for c in level if level[c] == k], "day", k)
        body += "</g>\n"
    top, tall = y_of(1) - 15, 7 * LH
    body += (
        f'</g>\n<defs><linearGradient id="beam"><stop offset="0" stop-color="#4fe3ad" stop-opacity="0"/><stop offset="1" stop-color="#d8fff0" stop-opacity=".5"/></linearGradient>'
        f'<clipPath id="year"><rect x="{left - 1:.1f}" y="{top}" width="{WEEKS * WEEK:.1f}" height="{tall}"/></clipPath></defs>'
        f'<g clip-path="url(#year)"><rect class="beam" x="{left - 53.5:.1f}" y="{top}" width="53.5" height="{tall}" fill="url(#beam)"/></g>\n'
    )
    total = calendar["totalContributions"]
    busy = sum(day["contributionCount"] > 0 for week in weeks for day in week)
    body += text(7, 9, f"{total:,}", "l4 b") + text(8 + len(f"{total:,}"), 9, f"contributions in the last year, on {busy} days", "phosphor")
    body += text(70, 9, "less", "phosphor") + text(81, 9, "more", "phosphor")
    body += "".join(f'<text class="l{k}" x="{x_of(75 + k):.1f}" y="{y_of(9)}">{c}</text>' for k, c in enumerate(SHADES)) + "\n"
    return monitor(10, body, f"{total:,} contributions in the last year, on {busy} days", MONITOR)


# ------------------------------------------------------------------ the disks

PEN = "#33312b"  # what the labels are written with


def robot(color):
    """Walks to and fro."""
    top = ["....#...", "..#####.", "..#.#.#.", "..#####.", "...###.."]
    steps = ""
    for i, legs in enumerate(["..#...#.", "...#.#.."]):
        steps += f'<g class="step{i}">' + "".join(rect(2.8 * x, 2.8 * y, 2.9, 2.9, color) for y, row in enumerate(top + [legs]) for x, c in enumerate(row) if c == "#") + "</g>"
    return f'<g class="walk">{steps}</g><path d="M0 19h108" stroke="{color}" stroke-dasharray="5 3"/>', """
.walk { animation: walk 8s steps(17) infinite alternate; } @keyframes walk { to { transform: translateX(85px); } }
.step0 { animation: step .5s steps(1) infinite; } .step1 { opacity: 0; animation: step .5s steps(1) -.25s infinite; }
@keyframes step { 0% { opacity: 1; } 50% { opacity: 0; } }"""


def shades(color):
    """The shaded blocks of text mode, rolling by."""
    blocks, cell = "░▒▓█▓▒", 7.2
    line = f'<text class="roll" y="16" textLength="{5 * len(blocks) * cell:.0f}" lengthAdjust="spacingAndGlyphs" style="font-size: 14px; fill: {color}">{blocks * 5}</text>'
    return f'<g clip-path="url(#art)">{line}</g>', f"""
.roll {{ animation: roll 3s steps({len(blocks)}) infinite; }} @keyframes roll {{ to {{ transform: translateX({-len(blocks) * cell:.1f}px); }} }}"""


def tiles(color):
    """2, 0, 4 and 8 pop, one after another."""
    out = ""
    for i, (digit, fill) in enumerate(zip("2048", ["#efe0b8", "#eec98a", "#e6a95c", "#d98a35"])):
        x = 23 + 21 * i
        out += f'<g class="tile" style="transform-origin: {x}px 10px; animation-delay: {i / 4}s">{rect(x - 9, 1, 18, 18, fill, 3)}'
        out += f'<text x="{x}" y="14.5" text-anchor="middle" style="font-size: 12px; font-weight: 700; fill: #4a3a1a">{digit}</text></g>'
    return out, "\n.tile { animation: pop 4s ease-out infinite; } @keyframes pop { 0%, 10%, 100% { transform: none; } 4% { transform: scale(1.18); } }"


def rainbow(color):
    """Many colors, then only six."""
    hue = lambda i: f"hsl({12.5 * i} 62% 58%)"
    many = "".join(rect(4.5 * i, 2, 4.6, 16, hue(i)) for i in range(24))
    few = "".join(rect(18 * i, 2, 18.1 if i < 5 else 18, 16, hue(4 * i + 2)) for i in range(6))
    return f'{many}<g class="few">{few}</g>', "\n.few { animation: few 5s steps(1) infinite; } @keyframes few { 0% { opacity: 0; } 45%, 100% { opacity: 1; } }"


def bars(color):
    """Out of order, then sorted."""
    places = list(range(12))
    random.Random(4).shuffle(places)
    out = css = ""
    for i, place in enumerate(places):
        tall, away = 3 + 1.4 * i, f"transform: translateX({9 * (place - i)}px);"
        out += rect(9 * i, 19 - tall, 7, tall, color, 0, f'class="b{i}"')
        css += f"\n.b{i} {{ animation: b{i} 6s ease-in-out infinite; }} @keyframes b{i} {{ 0%, {8 + 2 * i}%, 100% {{ {away} }} {24 + 3 * i}%, 92% {{ transform: none; }} }}"
    return out, css


# A repository, two lines about it (up to 18 characters each), the color of its
# disk, the stripe on its label, and what moves there. Edit these, run the
# script, and give a new one its link in the README.
DISKS = [
    ("EMUFAMI", ("NES emulator,", "all in Pascal"), "#8a3f35", "#e66767", robot),
    ("TMGDL", ("text-mode game", "library"), "#2f5d62", "#3fd09c", shades),
    ("2048", ("the game, for", "three Pascals"), "#a9792b", "#eab63e", tiles),
    ("Color-Reduction", ("24-bit pictures", "to 8, very fast"), "#5a4a86", "#ada3f3", rainbow),
    ("Sort-CLI", ("sorting, made", "visible"), "#37507a", "#6eaaf2", bars),
]


def floppy(n, repo, lines, color, stripe, art):
    """The n-th disk: its shutter slides open now and then, and shows the disk turning."""
    name = repo["name"]
    out = f'<path d="M9 5h132l14 14v140q0 5-5 5h-141q-5 0-5-5v-149q0-5 5-5z" fill="{color}" stroke="#000" stroke-opacity=".35"/>\n'
    out += rect(34, 5, 92, 50, "#000", 2, 'opacity=".28"') + rect(76, 12, 18, 37, "#17171a", 2)
    out += '<g clip-path="url(#slot)"><g class="spin"><circle cx="85" cy="78" r="66" fill="#2a2523"/><path d="M85 12V144M38 32L132 124M132 32L38 124" stroke="#85786f" stroke-width="5"/></g></g>\n'
    out += f'<g class="shutter"><path d="M40 5h62v47q0 2-2 2h-58q-2 0-2-2zM48 12v37h18v-37z" fill="url(#metal)" fill-rule="evenodd" stroke="#85888d"/></g>'
    out += "".join(rect(x, 150, 5, 8, "#000", 1, 'opacity=".5"') for x in (10, 145)) + "\n"

    def write(x, y, s, size, more=""):
        return f'<text x="{x}" y="{y}" style="font-size: {size:g}px; fill: {PEN}; {more}">{html.escape(s)}</text>'

    out += rect(17, 66, 126, 92, "#f4efe0", 3) + f'<path d="M17 69q0-3 3-3h120q3 0 3 3v6h-126z" fill="{stripe}"/><path d="M22 93h116M22 106h116M22 118h116" stroke="#d8cfb6"/>\n'
    out += write(22, 89.5, name, min(12.5, round(190 / len(name), 1)), "font-weight: 700") + "".join(write(22, 102.5 + 12.5 * i, line, 10.5) for i, line in enumerate(lines))
    moving, css = art(color)
    stars = repo["stargazers_count"]
    out += f'\n<g transform="translate(26 121)">{moving}</g>\n' + write(22, 153, repo["language"] or "", 9.5, "opacity: .75") + write(138, 153, f"{stars:,} ★", 9.5, "opacity: .75; text-anchor: end") + "\n"
    label = f"{name}: {' '.join(lines)}. {repo['language'] or 'No code'}, {stars:,} star{'' if stars == 1 else 's'}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="168" viewBox="0 0 160 168" role="img" aria-label="{html.escape(label, quote=True)}">\n'
        f"<style>\ntext {{ font-family: {FONT}; }}{css}\n"
        f".shutter {{ animation: shutter 10s ease-in-out {1 + n / 2:g}s infinite; }} @keyframes shutter {{ 0%, 34%, 100% {{ transform: none; }} 5%, 28% {{ transform: translateX(28px); }} }}\n"
        f".spin {{ transform-origin: 85px 78px; animation: spin 1.6s linear infinite; }} @keyframes spin {{ to {{ transform: rotate(360deg); }} }}\n"
        f"@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}\n</style>\n"
        f'<defs><clipPath id="art"><rect width="108" height="20"/></clipPath><clipPath id="slot"><rect x="76" y="12" width="18" height="37" rx="2"/></clipPath>'
        f'<linearGradient id="metal"><stop offset="0" stop-color="#b9bcc0"/><stop offset=".5" stop-color="#e6e8ea"/><stop offset="1" stop-color="#a5a8ad"/></linearGradient></defs>\n{out}</svg>\n'
    )


# ------------------------------------------------------------------- the data


def api(path, query=None):
    """GET https://api.github.com/PATH, or POST a GraphQL query."""
    key = hashlib.sha1((path + (query or "")).encode()).hexdigest()[:16]
    cached = pathlib.Path(CACHE) / f"{key}.json" if CACHE else None
    if cached and cached.exists():
        return json.loads(cached.read_text())
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps({"query": query}).encode() if query else None
    with urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/{path}", data, headers)) as r:
        answer = json.load(r)
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(answer))
    return answer


def main():
    user = api(f"users/{USER}")
    repos, page = [], 1
    while True:
        batch = api(f"users/{USER}/repos?type=owner&per_page=100&page={page}")
        repos += [r for r in batch if not r["fork"]]
        if len(batch) < 100:
            break
        page += 1
    repos.sort(key=lambda r: (-r["stargazers_count"], r["name"].lower()))

    rows = [
        ("Stars earned", sum(r["stargazers_count"] for r in repos)),
        ("Forks of my repositories", sum(r["forks_count"] for r in repos)),
        ("Public repositories", len(repos)),
        ("Followers", user["followers"]),
    ]
    calendar = None
    if TOKEN:
        try:
            q = "totalContributions weeks { contributionDays { date weekday contributionCount contributionLevel } }"
            q = '{ user(login: "%s") { contributionsCollection { contributionCalendar { %s } } } }' % (USER, q)
            calendar = api("graphql", q)["data"]["user"]["contributionsCollection"]["contributionCalendar"]
            rows.append(("Contributions in the last year", calendar["totalContributions"]))
        except Exception as e:  # the other pictures are still worth drawing without it
            print("no contributions:", e)

    size = {}
    for r in repos:
        for lang, n in api(f"repos/{r['full_name']}/languages").items():
            size[lang] = size.get(lang, 0) + n
    total = sum(size.values()) or 1
    ranked = sorted(size.items(), key=lambda kv: -kv[1])

    OUT.mkdir(exist_ok=True)
    memory = OUT / "languages.json"  # which color each language has, so it doesn't change from week to week
    slots = json.loads(memory.read_text()) if memory.exists() else {}
    slots = {lang: s for lang, s in slots.items() if lang in size}
    shown = []
    for lang, n in ranked:
        free = [f"s{i}" for i in range(len(MARK)) if f"s{i}" not in slots.values()]
        if len(shown) < 7 and n / total >= 0.005 and (lang in slots or free):
            slots.setdefault(lang, free[0] if free else None)
            shown.append((lang, n / total))
    slots = {lang: slots[lang] for lang, _ in shown}
    rest = 1 - sum(share for _, share in shown)
    if rest > 0.0005:
        shown.append(("Other", rest))

    memory.write_text(json.dumps(slots, indent=1) + "\n")
    (OUT / "banner.svg").write_text(banner(user.get("name") or USER, [r for r in repos if r["stargazers_count"]]), encoding="utf-8")
    (OUT / "stats.svg").write_text(stats(USER, rows, shown, {**slots, "Other": "other"}), encoding="utf-8")
    if calendar:
        (OUT / "contributions.svg").write_text(contributions(calendar), encoding="utf-8")
    found = {r["name"]: r for r in repos}
    for n, (name, *disk) in enumerate(DISKS):
        if name in found:
            (OUT / f"disk-{name}.svg").write_text(floppy(n, found[name], *disk), encoding="utf-8")
        else:  # renamed or gone: the last picture of it stays
            print("no repository for the disk:", name)
    for label, value in rows:
        print(f"{value:>8,}  {label}")
    for lang, share in shown:
        print(f"{share:>8.1%}  {lang}")


if __name__ == "__main__":
    main()
