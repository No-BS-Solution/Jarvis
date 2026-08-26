"""
Generate the JARVIS app icon (arc-reactor emblem) with Pillow.

Matches the brand in public/favicon.svg — dark navy disc, cyan→blue gradient
rings, glowing core — enriched into a full app icon: rounded-square backdrop,
radiating reactor segments, and a soft bloom. Rendered supersampled for clean
antialiasing, then exported as a multi-size .ico (Windows) and .png.

Run:  python make_icon.py     (writes icon.ico + icon.png next to this file)
"""

from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))

# Brand palette (from favicon.svg).
CORE_HI = (120, 240, 255)   # bright center
CYAN = (0, 212, 255)        # #00d4ff
BLUE = (0, 90, 255)         # deep blue outer
NAVY = (10, 10, 26)         # #0a0a1a background
NAVY_HI = (22, 22, 52)      # lighter navy for depth

WORK = 2048                 # supersample canvas; downscaled to final sizes
C = WORK / 2                # center


def radial_gradient(size: int, inner, outer) -> Image.Image:
    """Radial gradient RGBA (inner colour at centre → outer at edge) built from
    concentric filled ellipses (no numpy needed)."""
    img = Image.new("RGBA", (size, size), outer + (255,))
    d = ImageDraw.Draw(img)
    steps = size // 2
    for i in range(steps, 0, -1):
        t = i / steps
        col = tuple(int(outer[k] + (inner[k] - outer[k]) * (1 - t)) for k in range(3))
        r = t * (size / 2)
        d.ellipse([C - r, C - r, C + r, C + r], fill=col + (255,))
    return img


def ring_mask(r_out: float, r_in: float) -> Image.Image:
    """White annulus on black (an L mask)."""
    m = Image.new("L", (WORK, WORK), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([C - r_out, C - r_out, C + r_out, C + r_out], fill=255)
    d.ellipse([C - r_in, C - r_in, C + r_in, C + r_in], fill=0)
    return m


def segments_mask(r_out: float, r_in: float, n: int, gap_deg: float) -> Image.Image:
    """White trapezoidal reactor coils around a ring."""
    m = Image.new("L", (WORK, WORK), 0)
    d = ImageDraw.Draw(m)
    step = 360 / n
    for i in range(n):
        a0 = math.radians(i * step + gap_deg / 2)
        a1 = math.radians((i + 1) * step - gap_deg / 2)
        pts = [
            (C + r_in * math.cos(a0), C + r_in * math.sin(a0)),
            (C + r_out * math.cos(a0), C + r_out * math.sin(a0)),
            (C + r_out * math.cos(a1), C + r_out * math.sin(a1)),
            (C + r_in * math.cos(a1), C + r_in * math.sin(a1)),
        ]
        d.polygon(pts, fill=255)
    return m


def build() -> Image.Image:
    # ── background: rounded-square dark disc with depth ──
    icon = Image.new("RGBA", (WORK, WORK), (0, 0, 0, 0))
    bg = radial_gradient(WORK, NAVY_HI, NAVY)
    corner = int(WORK * 0.18)
    rr = Image.new("L", (WORK, WORK), 0)
    ImageDraw.Draw(rr).rounded_rectangle([0, 0, WORK - 1, WORK - 1], radius=corner, fill=255)
    icon.paste(bg, (0, 0), rr)

    grad = radial_gradient(WORK, CYAN, BLUE)

    # ── soft bloom behind the reactor ──
    glow = Image.new("RGBA", (WORK, WORK), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gr = WORK * 0.30
    gd.ellipse([C - gr, C - gr, C + gr, C + gr], fill=CYAN + (120,))
    glow = glow.filter(ImageFilter.GaussianBlur(WORK * 0.06))
    icon = Image.alpha_composite(icon, glow)

    # ── outer ring ──
    icon = Image.composite(grad, icon, ring_mask(WORK * 0.375, WORK * 0.345))
    # ── reactor coil segments ──
    icon = Image.composite(grad, icon, segments_mask(WORK * 0.325, WORK * 0.235, 12, 10))
    # ── inner ring ──
    icon = Image.composite(grad, icon, ring_mask(WORK * 0.205, WORK * 0.185))

    # ── glowing core ──
    core_glow = Image.new("RGBA", (WORK, WORK), (0, 0, 0, 0))
    cg = ImageDraw.Draw(core_glow)
    cr = WORK * 0.115
    cg.ellipse([C - cr, C - cr, C + cr, C + cr], fill=CYAN + (180,))
    core_glow = core_glow.filter(ImageFilter.GaussianBlur(WORK * 0.02))
    icon = Image.alpha_composite(icon, core_glow)

    core = radial_gradient(WORK, CORE_HI, BLUE)
    cm = Image.new("L", (WORK, WORK), 0)
    ccr = WORK * 0.088
    ImageDraw.Draw(cm).ellipse([C - ccr, C - ccr, C + ccr, C + ccr], fill=255)
    icon = Image.composite(core, icon, cm)

    # subtle bright rim on the outer edge for a premium feel
    rim = Image.new("RGBA", (WORK, WORK), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        [2, 2, WORK - 3, WORK - 3], radius=corner, outline=CYAN + (60,), width=int(WORK * 0.004)
    )
    icon = Image.alpha_composite(icon, rim)
    return icon


def main():
    icon = build()
    # Downscale to a crisp master.
    master = icon.resize((1024, 1024), Image.LANCZOS)
    png_path = os.path.join(HERE, "icon.png")
    master.save(png_path)

    # Multi-resolution .ico (Windows exe + installer + taskbar).
    ico_path = os.path.join(HERE, "icon.ico")
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    master.save(ico_path, format="ICO", sizes=sizes)
    print(f"Wrote {png_path} (1024x1024)")
    print(f"Wrote {ico_path} {[s[0] for s in sizes]}")


if __name__ == "__main__":
    main()
