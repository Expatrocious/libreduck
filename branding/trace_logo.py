"""Trace the user's two-tone duck logo into a clean SVG (grey body layer + black line layer)."""
import sys, numpy as np, potrace
from PIL import Image, ImageFilter

src, out_svg, mode = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "normal")
img = Image.open(src).convert("RGB")
W, H = img.size
SCALE = 2  # trace at 2x for smoother curves
big = img.resize((W * SCALE, H * SCALE), Image.LANCZOS)
a = np.asarray(big).astype(np.float32)
L = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]

lines = L < 110
body = L < 238
if mode == "bold":  # thicker lines for tiny icon sizes
    m = Image.fromarray((lines * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9))
    lines = np.asarray(m) > 127

# sample the real colours from the original
grey_px = a[(L > 150) & (L < 235)]
dark_px = a[L < 70]
grey = "#%02x%02x%02x" % tuple(int(v) for v in np.median(grey_px, axis=0))
dark = "#%02x%02x%02x" % tuple(int(v) for v in np.median(dark_px, axis=0))

def trace(mask):
    bm = potrace.Bitmap(~mask)  # potracer: True = background
    plist = bm.trace(turdsize=40, turnpolicy=potrace.POTRACE_TURNPOLICY_MINORITY, alphamax=1.0, opticurve=True, opttolerance=0.2)
    parts = []
    for curve in plist:
        sx, sy = curve.start_point.x, curve.start_point.y
        d = [f"M{sx / SCALE:.2f},{sy / SCALE:.2f}"]
        for seg in curve.segments:
            if seg.is_corner:
                c, e = seg.c, seg.end_point
                d.append(f"L{c.x / SCALE:.2f},{c.y / SCALE:.2f}L{e.x / SCALE:.2f},{e.y / SCALE:.2f}")
            else:
                c1, c2, e = seg.c1, seg.c2, seg.end_point
                d.append(f"C{c1.x / SCALE:.2f},{c1.y / SCALE:.2f} {c2.x / SCALE:.2f},{c2.y / SCALE:.2f} {e.x / SCALE:.2f},{e.y / SCALE:.2f}")
        d.append("Z")
        parts.append("".join(d))
    return "".join(parts)

body_d = trace(body)
lines_d = trace(lines)

# square viewBox around the duck with a small margin
ys, xs = np.nonzero(body)
x0, x1, y0, y1 = xs.min() / SCALE, xs.max() / SCALE, ys.min() / SCALE, ys.max() / SCALE
size = max(x1 - x0, y1 - y0) * 1.06
cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
vb = f"{cx - size / 2:.1f} {cy - size / 2:.1f} {size:.1f} {size:.1f}"
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}">
  <title>LibreDuck</title>
  <path fill="{grey}" fill-rule="evenodd" d="{body_d}"/>
  <path fill="{dark}" fill-rule="evenodd" d="{lines_d}"/>
</svg>
'''
open(out_svg, "w").write(svg)
print("grey", grey, "dark", dark, "viewBox", vb, "bytes", len(svg))
