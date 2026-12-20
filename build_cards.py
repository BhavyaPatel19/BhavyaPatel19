#!/usr/bin/env python3
"""Render the profile README's animated SVG cards.

    python build_cards.py            write the animated cards to cards/ (watch: preview/animated.html)
    STATIC=1 python build_cards.py   write the final frame to preview/ (screenshot: preview/static.html)

The cards are shown through <img>, so each file carries everything it needs: an inline <style> with
CSS keyframes, SMIL where CSS is awkward, and Schibsted Grotesk subset to the card's own characters.
Every entrance starts from a hidden state and ends on the normal drawing, so switching the
animations off (reduced motion, STATIC=1) simply leaves the finished card.

The hero's picture is ASCII art: your photo if assets/portrait.jpg (or .png, .webp) exists, a drawn
aircraft if not. A photo works best as a head and shoulders on a plain, light background.

Needs fonttools and pillow. Language totals come from data/languages.json, which .github/workflows/cards.yml refreshes.
"""

import base64
import json
import os
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parent
STATIC = os.environ.get("STATIC") == "1"
OUT = ROOT / "preview" / "cards" if STATIC else ROOT / "cards"
FONTS = {
    "SG": ROOT / "assets" / "fonts" / "SchibstedGrotesk.ttf",
    "SGI": ROOT / "assets" / "fonts" / "SchibstedGrotesk-Italic.ttf",
    "GM": ROOT / "assets" / "fonts" / "GeistMono.ttf",  # the ASCII art only
}
DATA = ROOT / "data" / "languages.json"

# ---------------------------------------------------------------- content: edit this part

NAME = "Bhavya Patel"
LINE = "I build AI apps and measure how well they work."

LIVE = "BillSplit is live"  # beside the pulsing dot; the hero links there

# file name, title, number, its format, what the number is, what the link does, colour.
# Link targets live in README.md. Where the numbers come from:
#   694    unit tests passed in billsplit's CI on main, run 50578771615, 2026-12-20
#   75.7K  47,723 ASRS + 27,986 NTSB reports, preflight README
#   95.3%  answers graded correct, PDF corpus, Finsight2.0 README
TILES = [
    ("tile-billsplit", "BillSplit", 694, "{:,.0f}", "automated tests passing", "Use the live app", "teal"),
    ("tile-preflight", "Preflight", 75.7, "{:.1f}K", "safety reports searched", "Replay a briefing", "blue"),
    ("tile-finsight", "FinSight", 95.3, "{:.1f}%", "answers right in its eval", "Read the eval log", "rust"),
]

PROJECTS = [
    (
        "repo-billsplit",
        "BillSplit",
        "Split bills with friends and roommates: photograph a receipt, tap who had what, settle up.",
        "TypeScript, Next.js, Hono, Postgres, AWS",
        "teal",
    ),
    (
        "repo-preflight",
        "Preflight",
        "Route-risk briefings for flight operations. Every claim cites its source, and it says what it doesn't know.",
        "Python, pgvector, ModernBERT",
        "blue",
    ),
    (
        "repo-finsight",
        "FinSight",
        "Answers questions about company filings, and checks whether management did what it said it would.",
        "Python, React, FinBERT",
        "rust",
    ),
]

# before (or None), after, format, what it is, project, colour. Every number is in that project's README:
#   preflight      unsupported-claim rate 0.50 -> 0.01; full briefing 49.5 s -> 25.4 s
#   Finsight2.0    hit@5, PDF corpus, 0.875 -> 1.000 (the Infosys set it was developed on)
#   billsplit      about $0.0004 a receipt, 30 rendered receipts all read correctly
RESULTS = [
    (50, 1, "{:.0f}%", "of AI-written claims lack support, and those get dropped", "Preflight", "blue"),
    (49.5, 25.4, "{:.1f} s", "to write a full flight briefing", "Preflight", "blue"),
    (87.5, 100, "{:.3g}%", "of evidence found in the top five results, on the development set", "FinSight", "rust"),
    (None, 0.0004, "${:.4f}", "to read a receipt, with all 30 generated test receipts correct", "BillSplit", "teal"),
]

TOOLS = [
    ("Apps", "React, Next.js, Hono, FastAPI, Android"),
    ("AI", "Claude, LangGraph, fine-tuning, retrieval, evals"),
    ("Data", "Postgres, pgvector, Redis"),
    ("Running it", "AWS, Terraform, Docker, GitHub Actions"),
]

# ---------------------------------------------------------------- brand: BillSplit's Ink & paper

LIGHT = {
    "paper": "#f4f1ea", "surface": "#fffdf8", "ink": "#1c1b19", "slate": "#625d55",
    "line": "#e3ddd0", "brand": "#1f5c55", "glint": "#4fb3a5", "rest": "#a39c8e",
}  # fmt: skip
DARK = {
    "paper": "#141311", "surface": "#1c1a17", "ink": "#ede8dd", "slate": "#a8a194",
    "line": "#312e29", "brand": "#6fb3a8", "glint": "#4fb3a5", "rest": "#6b655b",
}  # fmt: skip
# The same in both themes: the coloured panels and what's drawn on them.
FIXED = {
    "teal": "#1f5c55", "blue": "#3d6a96", "rust": "#9a5619", "white": "#ffffff",
    "sheet": "#fffdf8", "print": "#1c1b19", "faint": "#b9b2a5", "mark": "#f3c98b",
    "p1": "#3d6a96", "p2": "#b5651d", "p3": "#8a4f7d", "olive": "#676c23",
}  # fmt: skip

W = 840  # about the width of GitHub's README column, so sizes below are close to real pixels
PAD = 32

# When each card starts, in seconds. Cards are separate images, so this is what makes the page
# play from top to bottom.
START = {
    "hero": 0.1, "tiles": 1.1, "results": 2.0, "projects": 2.8, "stack": 4.0,
}  # fmt: skip

KEYFRAMES = """
@keyframes rise{from{opacity:0;transform:translateY(16px)}}
@keyframes fade{from{opacity:0}}
@keyframes lift{from{transform:translateY(110%)}}
@keyframes unroll{from{transform:scaleX(0)}}
@keyframes pop{0%{opacity:0;transform:scale(.2)}70%{opacity:1;transform:scale(1.25)}}
@keyframes swing{0%{opacity:0;transform:translateY(110px) scale(.6) rotate(-10deg)}
55%{opacity:1;transform:translateY(-9px) scale(1.03) rotate(2deg)}
76%{transform:translateY(3px) scale(.985) rotate(-.8deg)}}
@keyframes ring{0%{opacity:.8;transform:scale(.15)}100%{opacity:0;transform:scale(2.6)}}
@keyframes sheen{0%{transform:translateX(-200px) skewX(-18deg)}24%,100%{transform:translateX(1000px) skewX(-18deg)}}
@keyframes pulse{50%{opacity:.25}}
@keyframes nudge{50%{transform:translate(4px,-4px)}}
@keyframes drift{50%{transform:translate(5px,-7px)}}
@keyframes claim{0%{opacity:0;transform:scale(.2)}4%{opacity:1;transform:scale(1.3)}7%,90%{opacity:1;transform:none}95%,100%{opacity:0;transform:scale(.6)}}
@keyframes mark{0%{transform:scaleX(0)}10%,90%{transform:none;opacity:1}95%{transform:none;opacity:0}100%{transform:scaleX(0);opacity:0}}
@keyframes stamp{0%,9%{opacity:0;transform:scale(2)}13%,90%{opacity:1;transform:none}95%,100%{opacity:0;transform:none}}
.a{transform-box:fill-box;animation:rise .7s cubic-bezier(.2,.8,.2,1) both}
.fade{animation-name:fade;animation-duration:.35s}
.lift{animation-name:lift;animation-duration:.9s}
.unroll{animation-name:unroll;animation-duration:1.2s;transform-origin:0 50%}
.pop{animation-name:pop;animation-duration:.45s;transform-origin:50% 50%}
.swing{animation-name:swing;animation-duration:1.1s;transform-origin:50% 60%}
.pulse{animation:pulse 1.6s ease-in-out infinite}
.nudge{animation:nudge 1.8s ease-in-out infinite}
.drift{animation:drift 7s ease-in-out infinite}
.claim{animation:claim 7s ease-out infinite both;transform-origin:50% 50%}
.mark{animation:mark 7s ease-out infinite both;transform-origin:0 50%}
.stamp{animation:stamp 7s ease-in infinite both;transform-origin:50% 50%}
.ring{transform-box:fill-box;transform-origin:50% 50%;animation:ring 1.1s ease-out both}
.sheen{animation:sheen 6s ease-in-out infinite both}
.still{display:none}
@media(prefers-reduced-motion:reduce){.a{animation:none}.moving{display:none}.still{display:inline}}
"""


# ---------------------------------------------------------------- type

_font = TTFont(FONTS["SG"])
_cmap = _font.getBestCmap()
_upem = _font["head"].unitsPerEm
_glyphs = {}


def measure(text, size, weight, tracking=0.0):
    """Advance width in px. Ignores kerning, so it errs slightly wide."""
    glyphs = _glyphs.setdefault(weight, _font.getGlyphSet(location={"wght": weight}))
    units = sum(glyphs[_cmap[ord(ch)]].width for ch in text)
    return units / _upem * size + tracking * size * len(text)


def wrap(text, size, weight, width):
    lines = [""]
    for word in text.split():
        trial = f"{lines[-1]} {word}".strip()
        if lines[-1] and measure(trial, size, weight) > width:
            lines.append(word)
        else:
            lines[-1] = trial
    return lines


def font_face(face, chars):
    """Subset a font to these characters and return it as a base64 WOFF @font-face rule."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "subset.woff"
        subprocess.run(
            [
                sys.executable, "-m", "fontTools.subset", str(FONTS[face]),  # the pyftsubset command
                f"--text={''.join(sorted(chars))}", "--flavor=woff", "--layout-features=kern",
                "--no-hinting", "--desubroutinize", "--name-IDs=", f"--output-file={out}",
            ],
            check=True,
        )  # fmt: skip
        data = base64.b64encode(out.read_bytes()).decode()
    return (
        f"@font-face{{font-family:{face};font-weight:100 900;"
        f"src:url(data:font/woff;base64,{data}) format('woff')}}"
    )


# ---------------------------------------------------------------- drawing


class Card:
    def __init__(self, name, w, h, title, desc=""):
        self.name, self.w, self.h, self.title, self.desc = name, w, h, title, desc
        self.body, self.chars = [], {}

    def add(self, markup):
        self.body.append(markup)

    def text(self, s, x, y, size, weight=400, fill="ink", anchor="start", tracking=0.0, anim="", face="SG"):
        self.chars.setdefault(face, set()).update(s)
        extra = f' text-anchor="{anchor}"' if anchor != "start" else ""
        if tracking:
            extra += f' letter-spacing="{tracking * size:.2f}"'
        paint = f'fill="{fill}" class="' if fill.startswith("url") else f'class="f-{fill} '
        self.add(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:g}" font-weight="{weight}" '
            f'{paint}{face}{anim_class(anim)}"{anim_delay(anim)}{extra}>{escape(s)}</text>'
        )

    def count(self, value, form, x, y, size, weight, fill, start, begin=0, frames=22, dur=1.0):
        """A number that counts from begin to value. Nothing in SVG can change text, so each step is its
        own <text>, shown for a moment by SMIL."""
        final = form.format(value)
        if STATIC:
            return self.text(final, x, y, size, weight, fill, tracking=-0.03)
        self.add('<g class="still">')
        self.text(final, x, y, size, weight, fill, tracking=-0.03)
        self.add('</g><g class="moving">')
        steps = [form.format(value + (begin - value) * (1 - i / frames) ** 3) for i in range(frames)] + [final]
        for i, step in enumerate(steps):
            on, off = start + dur * i / frames, start + dur * (i + 1) / frames
            timing = f'<set attributeName="opacity" to="1" begin="{on:.3f}s" '
            timing += f'dur="{off - on:.3f}s"/>' if i < frames else 'fill="freeze"/>'
            self.add(f'<g opacity="0">{timing}')
            self.text(step, x, y, size, weight, fill, tracking=-0.03)
            self.add("</g>")
        self.add("</g>")

    def sheen(self, start, height, width=90):
        """A band of light that crosses the card every few seconds. Clip it to the card."""
        if not STATIC:
            self.add(
                '<linearGradient id="sh"><stop stop-color="#fff" stop-opacity="0"/><stop offset=".5" '
                'stop-color="#fff" stop-opacity=".3"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>'
                f'</linearGradient><g class="moving"><rect y="-10" width="{width}" height="{height + 20}" '
                f'fill="url(#sh)" class="sheen" style="animation-delay:{start:.2f}s"/></g>'
            )

    def panel(self, fill="surface", torn_top=False, torn_bottom=False):
        d = panel_path(self.w, self.h, torn_top, torn_bottom)
        self.add(f'<path d="{d}" class="f-{fill} s-line"/>')

    def save(self):
        def tokens(theme):
            return "".join(f"--{k}:{v};" for k, v in theme.items())

        css = "".join(font_face(face, chars) for face, chars in self.chars.items())
        css += f":root{{{tokens(LIGHT)}}}@media(prefers-color-scheme:dark){{:root{{{tokens(DARK)}}}}}"
        css += ".SG{font-family:SG,ui-sans-serif,system-ui,sans-serif}"
        css += ".SGI{font-family:SGI,ui-sans-serif,system-ui,sans-serif}.GM{font-family:GM,ui-monospace,Menlo,monospace;white-space:pre}"
        css += "".join(f".f-{k}{{fill:var(--{k})}}.s-{k}{{stroke:var(--{k})}}" for k in LIGHT)
        css += "".join(f".f-{k}{{fill:{v}}}.s-{k}{{stroke:{v}}}" for k, v in FIXED.items())
        css += ".night{display:none}@media(prefers-color-scheme:dark){.day{display:none}.night{display:inline}}"
        css += ".moving{display:none}" if STATIC else KEYFRAMES.replace("\n", "")
        desc = f"<desc>{escape(self.desc)}</desc>" if self.desc else ""
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img"><title>{escape(self.title)}</title>{desc}'
            f"<style>{css}</style>{''.join(self.body)}</svg>\n"
        )
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{self.name}.svg").write_text(svg)
        print(f"{self.name}.svg  {len(svg) / 1024:.0f} KB")


def anim_class(anim):
    """anim is (kind, delay in seconds) or empty."""
    if not anim or STATIC:
        return ""
    return " a" if anim[0] == "rise" else f" a {anim[0]}"


def anim_delay(anim):
    return f' style="animation-delay:{anim[1]:.2f}s"' if anim and not STATIC else ""


def moves(kind, delay, cls=""):
    """class and style attributes for an element that isn't text."""
    names = (cls + anim_class((kind, delay))).strip()
    return f'class="{names}"' + anim_delay((kind, delay))


def panel_path(w, h, torn_top=False, torn_bottom=False, r=14, tooth=10, x0=0.5, y0=0.5):
    """A rounded panel; a torn edge is a receipt's zigzag instead of rounded corners."""
    x1, y1, depth = x0 + w - 1, y0 + h - 1, 5
    n = round((x1 - x0) / tooth)
    step = (x1 - x0) / n
    if torn_top:
        d = f"M{x0},{y0 + depth}"
        for i in range(n):
            d += f"L{x0 + (i + 0.5) * step:.2f},{y0}L{x0 + (i + 1) * step:.2f},{y0 + depth}"
    else:
        d = f"M{x0},{y0 + r}Q{x0},{y0} {x0 + r},{y0}H{x1 - r}Q{x1},{y0} {x1},{y0 + r}"
    if torn_bottom:
        d += f"V{y1 - depth}"
        for i in range(n, 0, -1):
            d += f"L{x0 + (i - 0.5) * step:.2f},{y1}L{x0 + (i - 1) * step:.2f},{y1 - depth}"
    else:
        d += f"V{y1 - r}Q{x1},{y1} {x1 - r},{y1}H{x0 + r}Q{x0},{y1} {x0},{y1 - r}"
    return d + "Z"


# ---------------------------------------------------------------- cards


RAMP = " .:-=+*#%@"
ART_COLS, ART_ROWS, ART_SIZE = 100, 60, 6.0  # Geist Mono is 0.6 em wide, so 360 x 360 px


def aircraft():
    """A jet from above, as a darkness map."""
    k = 3
    im = Image.new("L", (400 * k, 400 * k), 0)
    draw = ImageDraw.Draw(im)

    def poly(points, shade):
        for side in (1, -1):
            draw.polygon([((200 + side * x) * k, y * k) for x, y in points], fill=shade)

    poly([(10, 142), (186, 262), (190, 284), (178, 282), (64, 226), (10, 226)], 120)
    poly([(10, 142), (186, 262), (187, 270), (10, 156)], 235)
    poly([(60, 220), (178, 276), (178, 282), (64, 228)], 190)
    poly([(8, 330), (70, 372), (72, 388), (8, 368)], 150)
    poly([(8, 330), (70, 372), (71, 377), (8, 338)], 235)
    for side in (1, -1):
        x = 200 + side * 68
        draw.rounded_rectangle([(x - 12) * k, 154 * k, (x + 12) * k, 206 * k], 9 * k, fill=245)
        draw.ellipse([(x - 8) * k, 152 * k, (x + 8) * k, 160 * k], fill=90)
    # The fuselage is a tube: lightest just left of centre, darkest at the right edge.
    for i in range(22):
        left, right = 178 + i * 0.75, 222 - i * 1.15
        shade = round(250 - 190 * (i / 21) ** 0.7)
        draw.rounded_rectangle([left * k, (12 + i * 0.9) * k, right * k, (392 - i * 1.4) * k], 21 * k, fill=shade)
    draw.polygon([(186 * k, 34 * k), (214 * k, 34 * k), (209 * k, 24 * k), (191 * k, 24 * k)], fill=255)
    draw.rectangle([198 * k, 322 * k, 203 * k, 392 * k], fill=255)
    return im.rotate(-38, resample=Image.Resampling.BICUBIC)


def photo():
    """assets/portrait.* as a square greyscale image, or None."""
    for ext in ("jpg", "jpeg", "png", "webp"):
        path = ROOT / "assets" / f"portrait.{ext}"
        if path.exists():
            im = ImageOps.exif_transpose(Image.open(path)).convert("RGBA")
            flat = Image.new("RGBA", im.size, "white")
            flat.alpha_composite(im)
            return ImageOps.autocontrast(ImageOps.fit(flat.convert("L"), (800, 800), centering=(0.5, 0.35)), cutoff=2)
    return None


def ascii_rows(darkness):
    """Rows of characters, denser where the map is darker."""
    small = darkness.resize((ART_COLS, ART_ROWS), Image.Resampling.BOX)
    values = list(small.tobytes())
    return [
        "".join(RAMP[min(v * len(RAMP) // 256, len(RAMP) - 1)] for v in values[i : i + ART_COLS])
        for i in range(0, len(values), ART_COLS)
    ]


def art(c, rows, x, y, start, cls=""):
    """Print the rows one after another, like a slow terminal."""
    c.add(f'<g class="{cls}">')
    for i, row in enumerate(rows):
        text = row.strip()
        if text:
            # Spaces inside a row would collapse without xml:space.
            c.add('<g xml:space="preserve">')
            c.text(
                text, x + (len(row) - len(row.lstrip())) * ART_SIZE * 0.6, y + (i + 1) * ART_SIZE, ART_SIZE, 500,
                anim=("fade", start + i * 0.028), face="GM",
            )  # fmt: skip
            c.add("</g>")
    c.add("</g>")


def hero():
    t = START["hero"]
    c = Card("hero", W, 424, NAME, f"{LINE} {LIVE}.")
    c.panel("paper", torn_top=True)

    first, _, last = NAME.partition(" ")
    room, track = 396, -0.035
    size = min(118, *(100 * room / measure(part, 100, 800, track) for part in (first, last or first)))
    y, lead = 44 + size * 0.76, size * 0.96
    x = PAD - size * 0.04
    # A band of teal crosses the surname. SMIL drives the gradient, so it has a plain twin for reduced motion.
    c.add(
        '<linearGradient id="shine" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="460" y2="0" gradientTransform="translate(-460 0)">'
        '<stop offset=".38" style="stop-color:var(--ink)"/><stop offset=".5" style="stop-color:var(--glint)"/>'
        '<stop offset=".62" style="stop-color:var(--ink)"/><animateTransform attributeName="gradientTransform" '
        'type="translate" values="-460 0;460 0;460 0" keyTimes="0;.4;1" dur="6s" begin="1.4s" '
        'repeatCount="indefinite"/></linearGradient>'
    )
    for i, (word, face) in enumerate([(first, "SG"), (last, "SGI")]):
        base = y + i * lead
        c.add(f'<clipPath id="r{i}"><path d="M0,{base - size * 0.95:.1f}h{W}v{size * 1.2:.1f}h-{W}z"/></clipPath>')
        c.add(f'<g clip-path="url(#r{i})"><g {moves("lift", t + i * 0.16)}>')
        if i == 0 or STATIC:
            c.text(word, x, base, round(size, 1), 800, tracking=track, face=face)
        else:
            for cls, fill in (("still", "ink"), ("moving", "url(#shine)")):
                c.add(f'<g class="{cls}">')
                c.text(word, x, base, round(size, 1), 800, fill, tracking=track, face=face)
                c.add("</g>")
        c.add("</g></g>")
    y += lead + 62
    for row in wrap(LINE, 24, 500, room):
        c.text(row, PAD, y, 24, 500, "slate", anim=("rise", t + 0.55))
        y += 32

    y = c.h - 40
    c.add(f'<g {moves("rise", t + 0.8)}><circle cx="{PAD + 6}" cy="{y - 6}" r="6" {moves("pulse", t + 1.5, "f-brand")}/>')
    c.text(LIVE, PAD + 22, y, 19, 600)
    arrow(c, PAD + 22 + measure(LIVE, 19, 600) + 12, y - 12, 11, "ink", t + 1.5)
    c.add("</g>")

    portrait = photo()
    c.add(f'<g {moves("drift", t + 3)}>' if not portrait else "<g>")
    if portrait:
        # On dark paper the characters are light, so they have to follow the photo's light areas.
        art(c, ascii_rows(ImageOps.invert(portrait)), 452, 32, t + 0.3, "day")
        art(c, ascii_rows(portrait), 452, 32, t + 0.3, "night")
    else:
        art(c, ascii_rows(aircraft()), 452, 32, t + 0.3)
    c.add("</g>")
    c.save()


def arrow(c, x, y, size, colour, start):
    """An up-right arrow that keeps nudging. x, y is its top left."""
    c.add(
        f'<path d="M{x:.1f},{y + size:.1f}l{size},-{size}m-{size * 0.85:.1f},0h{size * 0.85:.1f}v{size * 0.85:.1f}" '
        f'fill="none" stroke-width="{size / 5.2:.1f}" stroke-linecap="round" stroke-linejoin="round" '
        f'{moves("nudge", start, f"s-{colour}")}/>'
    )


def tiles():
    for i, (name, title, number, form, caption, action, colour) in enumerate(TILES):
        t = START["tiles"] + i * 0.16
        c = Card(name, 272, 204, title, f"{form.format(number)} {caption}. {action}.")
        c.add('<clipPath id="c"><rect width="272" height="204" rx="14"/></clipPath>')
        c.add(f'<g {moves("swing", t)}><g clip-path="url(#c)"><rect width="272" height="204" class="f-{colour}"/>')
        if not STATIC:
            c.add(
                f'<g class="moving"><circle cx="236" cy="170" r="62" fill="none" stroke-width="2.5" '
                f'class="s-white ring" style="animation-delay:{t + 0.6:.2f}s"/></g>'
            )
        c.sheen(t + 2, 204)
        c.add("</g>")
        c.text(title, 22, 42, 21, 700, "white", anim=("rise", t + 0.35))
        arrow(c, 234, 26, 15, "white", t + 1.2)
        c.count(number, form, 20, 112, 60, 800, "white", t + 0.45)
        c.text(caption, 22, 140, 17.5, 500, "white", anim=("rise", t + 0.6))
        c.text(action, 22, 180, 17.5, 700, "white", anim=("rise", t + 0.75))
        c.add("</g>")
        c.save()


def results():
    t = START["results"]
    c = Card(
        "results", W, 396, "Measured results",
        ". ".join(
            f"{who}: {form.format(after)} {what}" + (f", was {form.format(before)}" if before else "")
            for before, after, form, what, who, _ in RESULTS
        ) + ".",
    )  # fmt: skip
    c.panel()
    c.text("Measured results", PAD, 56, 26, 800, tracking=-0.015, anim=("rise", t))
    c.add(f'<path d="M{W / 2},88V364M{PAD},226.5H{W - PAD}" class="s-line" stroke-width="1"/>')
    for i, (before, after, form, what, who, colour) in enumerate(RESULTS):
        x, y = PAD + (i % 2) * (W / 2 - 4), 88 + (i // 2) * 152
        at = t + 0.25 + i * 0.22
        c.add(f'<circle cx="{x + 6}" cy="{y + 12}" r="6" {moves("pop", at, f"f-{colour}")}/>')
        c.text(who, x + 20, y + 18, 17, 600, "slate", anim=("rise", at))
        c.add(f"<g {moves('rise', at)}>")
        c.count(after, form, x - 2, y + 70, 50, 800, "ink", at + 0.35, begin=before or 0, dur=1.3)
        c.add("</g>")
        if before:
            c.text(
                f"was {form.format(before)}", x + measure(form.format(after), 50, 800, -0.03) + 14, y + 70,
                20, 500, "slate", anim=("rise", at + 1.3),
            )  # fmt: skip
        for k, row in enumerate(wrap(what, 17, 400, W / 2 - PAD - 28)):
            c.text(row, x, y + 97 + k * 22, 17, 400, anim=("rise", at + 0.15))
    c.save()


# Each drawing fills a 232 x 144 box at 0,0, on the project's colour, and replays every few seconds.


def draw_billsplit(c, t):
    """A receipt whose lines get claimed by different people."""
    c.add(f'<g transform="translate(46 0)"><path d="{panel_path(140, 144, True, True)}" class="f-sheet"/>')
    owners = [("p1",), ("p2", "p3"), ("p1", "p2", "p3"), ("p3",)]
    for i, (width, people) in enumerate(zip((52, 38, 46, 30), owners)):
        y = 30 + i * 28
        c.add(f'<rect x="18" y="{y - 3}" width="{width}" height="6" rx="3" class="f-faint"/>')
        for k, person in enumerate(people):
            c.add(
                f'<circle cx="{118 - k * 15}" cy="{y}" r="8.5" stroke-width="2" '
                f'{moves("claim", t + 0.3 + i * 0.35 + k * 0.12, f"f-{person} s-sheet")}/>'
            )
    c.add("</g>")


def draw_preflight(c, t):
    """A route with hazards on it, flown again and again."""
    route = "M18,108C70,10 162,10 214,108"
    c.add(f'<path d="{route}" fill="none" stroke-width="2.5" stroke-dasharray="1 7" stroke-linecap="round" class="s-white"/>')
    for i, (x, y) in enumerate(((66, 53), (148, 43))):
        c.add(
            f'<path d="M{x},{y - 12}l12,20h-24z" stroke-width="3" stroke-linejoin="round" '
            f'{moves("pulse", t + 0.8 + i * 0.5, "f-mark s-blue")}/>'
        )
    for x in (18, 214):
        c.add(f'<circle cx="{x}" cy="108" r="5.5" class="f-white"/>')
    c.text("KSFO", 18, 138, 17, 700, "white", "middle")
    c.text("KJFK", 214, 138, 17, 700, "white", "middle")
    plane = '<path d="M17,0L-11,-11L-5,0L-11,11Z" class="f-white s-blue" stroke-width="2"/>'
    parked = f'<g transform="translate(107 34.8) rotate(-1.5)">{plane}</g>'
    if STATIC:
        c.add(parked)
        return
    # CSS media queries can't stop SMIL, so under reduced motion a parked twin replaces this one.
    timing = f'begin="{t + 0.3:.2f}s" dur="5s" repeatCount="indefinite"'
    c.add(
        f'<g class="moving"><g opacity="0">{plane}'
        f'<animateMotion path="{route}" rotate="auto" {timing} calcMode="spline" keyTimes="0;.8;1" '
        f'keyPoints="0;1;1" keySplines=".4 0 .4 1;0 0 1 1"/>'
        f'<animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.05;.74;.82;1" {timing}/>'
        f'</g></g><g class="still">{parked}</g>'
    )


def draw_finsight(c, t):
    """A promise highlighted in a transcript, then graded."""
    c.add(f'<g transform="translate(20 0)"><path d="{panel_path(150, 144)}" class="f-sheet"/>')
    c.add(f'<rect x="13" y="47" width="118" height="35" rx="5" {moves("mark", t + 0.3, "f-mark")}/>')
    for i, width in enumerate((104, 88, 108, 70, 96, 62)):
        fill = "print" if i in (2, 3) else "faint"
        c.add(f'<rect x="20" y="{20 + i * 18 - 1}" width="{width}" height="5" rx="2.5" class="f-{fill}"/>')
    c.add("</g>")
    c.add(f'<g transform="rotate(-8 178 104)"><g {moves("stamp", t + 0.7)}>')
    c.add('<rect x="132" y="80" width="92" height="48" rx="8" class="f-sheet s-teal" stroke-width="3.5"/>')
    c.text("MET", 178, 114, 28, 800, "teal", "middle", tracking=0.02)
    c.add("</g></g>")


DRAWINGS = {"repo-billsplit": draw_billsplit, "repo-preflight": draw_preflight, "repo-finsight": draw_finsight}


def projects():
    for i, (name, title, about, stack, colour) in enumerate(PROJECTS):
        t = START["projects"] + i * 0.35
        c = Card(name, W, 208, title, f"{about} {stack}.")
        c.panel()
        c.text(title, PAD, 62, 34, 800, tracking=-0.02, anim=("rise", t))
        for k, row in enumerate(wrap(about, 19, 400, 490)):
            c.text(row, PAD, 98 + k * 27, 19, 400, "ink", anim=("rise", t + 0.1))
        c.text(stack, PAD, 177, 17, 500, "slate", anim=("rise", t + 0.2))
        c.add(f'<clipPath id="c"><path d="{panel_path(W, 208)}"/></clipPath><g clip-path="url(#c)">')
        c.add(f'<rect x="568" width="272" height="208" class="f-{colour}"/></g>')
        c.add('<g transform="translate(588 32)">')
        DRAWINGS[name](c, t + 0.2)
        c.add("</g>")
        c.save()


def stack():
    """Languages as shares of all the code in my public repos, then the tools."""
    t = START["stack"]
    sizes = sorted(json.loads(DATA.read_text()).items(), key=lambda kv: -kv[1])
    total = sum(size for _, size in sizes)
    # Colours belong to languages, so a change in ranking never repaints them.
    colours = {"TypeScript": "blue", "Python": "teal", "JavaScript": "rust", "Kotlin": "p3", "Java": "olive", "C++": "olive"}
    shown = [(name, size, colours[name]) for name, size in sizes if name in colours and size / total >= 0.02]
    rest = total - sum(size for _, size, _ in shown)
    if rest:
        shown.append(("Other", rest, "rest"))
    share = [(name, size / total, colour) for name, size, colour in shown]

    c = Card(
        "stack", W, 356, "What I build with",
        ", ".join(f"{name} {part:.0%}" for name, part, _ in share) + ". "
        + ". ".join(f"{group}: {tools}" for group, tools in TOOLS) + ".",
    )  # fmt: skip
    c.panel(torn_bottom=True)
    c.text("What I build with", PAD, 56, 26, 800, tracking=-0.015, anim=("rise", t))

    width, gap, top = W - 2 * PAD, 2, 84
    c.add(f'<clipPath id="bar"><rect x="{PAD}" y="{top}" width="{width}" height="28" rx="6"/></clipPath>')
    c.add(f'<g clip-path="url(#bar)"><g {moves("unroll", t + 0.2)}>')
    x, room = PAD, width - gap * (len(share) - 1)
    for _, part, colour in share:
        c.add(f'<rect x="{x:.1f}" y="{top}" width="{part * room:.1f}" height="28" class="f-{colour}"/>')
        x += part * room + gap
    c.add("</g>")
    c.sheen(t + 2, top + 28)
    c.add("</g>")

    x = PAD
    for i, (name, part, colour) in enumerate(share):
        at, label = t + 0.7 + i * 0.1, f"{part:.0%}"
        c.add(f'<circle cx="{x + 6:.1f}" cy="{top + 52}" r="6" {moves("pop", at, f"f-{colour}")}/>')
        c.text(name, x + 18, top + 58, 17, 500, anim=("rise", at))
        x += 18 + measure(name, 17, 500) + 6
        c.text(label, x, top + 58, 17, 700, anim=("rise", at))
        x += measure(label, 17, 700) + 24

    for i, (group, tools) in enumerate(TOOLS):
        y, at = 190 + i * 37, t + 1.1 + i * 0.12
        c.text(group, PAD, y, 18, 700, anim=("rise", at))
        c.text(tools, PAD + 120, y, 18, 400, anim=("rise", at + 0.06))
        if i:
            c.add(f'<path d="M{PAD},{y - 24.5}H{W - PAD}" class="s-line" stroke-width="1"/>')
    c.save()


def preview_page():
    """README.md's own markup at GitHub's column width, with either set of cards."""
    page = (
        '<!doctype html><meta charset="utf-8"><title>README preview</title>'
        "<style>:root{color-scheme:light dark}body{background:light-dark(#fff,#0d1117);"
        "font:16px/1.5 system-ui;max-width:846px;margin:32px auto;padding:0 16px}"
        "p{margin:0 0 16px}img{max-width:100%;vertical-align:middle}</style>"
    )
    readme = (ROOT / "README.md").read_text()
    out = ROOT / "preview" / ("static.html" if STATIC else "animated.html")
    out.parent.mkdir(exist_ok=True)
    out.write_text(page + (readme if STATIC else readme.replace('src="cards/', 'src="../cards/')))
    print(f"Open preview/{out.name} in a browser.")


def main():
    hero()
    tiles()
    results()
    projects()
    stack()
    preview_page()


if __name__ == "__main__":
    main()
