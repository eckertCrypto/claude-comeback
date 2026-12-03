#!/usr/bin/env python3
"""Renders the images in docs/ from the HTML next to this file.

Needs wk (a headless WebKit) and Pillow. Each image is captured on black and on
white: where the two differ, the image is transparent.
"""
import pathlib, subprocess, sys, tempfile
from PIL import Image, ImageChops, ImageMath

SRC = pathlib.Path(__file__).parent
IMAGES = {  # name: (page, width, height)
    "icon": ("icon.html", 512, 512),
    "hero": ("scenes.html?hero", 900, 560),
    "before": ("scenes.html?before", 420, 300),
    "after": ("scenes.html?after", 420, 300),
    "social": ("scenes.html?social", 640, 320),
}

def shot(page, w, h, colour, tmp):
    out = f"{tmp}/{colour}.png"
    paint = f"document.documentElement.style.background = '#{colour}'; document.body.style.background = '#{colour}'; return 1"
    subprocess.run(["wk", "size", f"{w}x{h}", "dark", "open", f"file://{SRC}/{page}", "wait", "400", "js", paint, "wait", "200", "shot", out],
                   check=True, capture_output=True)
    return Image.open(out).convert("RGB")

def unmultiply(_):
    return _["convert"](_["min"](_["c"] * 255 / _["max"](_["a"], 1), 255), "L")

for name in sys.argv[1:] or IMAGES:
    page, w, h = IMAGES[name]
    with tempfile.TemporaryDirectory() as tmp:
        black, white = shot(page, w, h, "000", tmp), shot(page, w, h, "fff", tmp)
    # white = colour * a + 255 * (1 - a) and black = colour * a, so a = 1 - (white - black) / 255.
    alpha = ImageChops.invert(ImageChops.subtract(white, black).convert("L"))
    bands = [ImageMath.lambda_eval(unmultiply, c=c, a=alpha) for c in black.split()]
    Image.merge("RGBA", (*bands, alpha)).save(SRC.parent / f"{name}.png", optimize=True)
    print(name, f"{w * 2}x{h * 2}")
