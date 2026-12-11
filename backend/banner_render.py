"""Draws the candidate's banner (designer test, question L1) from the layout the page saved.

The page stores pieces as [id, x, y, w, h, rotation, locked, visible, flipped] in canvas units (1600 x 670).
Everything here is untrusted input: ids must be known files, numbers are clamped, the piece count is capped.
"""
import io
import json
import os
import re

_BASE = os.path.dirname(os.path.abspath(__file__))
ASSET_DIR = os.path.join(_BASE, "..", "frontend", "design-assets")
REFERENCE = os.path.join(_BASE, "assets", "banner_reference.jpg")
CANVAS_W, CANVAS_H = 1600, 670
_ID = re.compile(r"^[a-z0-9]{1,20}$")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _num(v, lo, hi, default=0.0):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    if v != v:
        return default
    return max(lo, min(hi, v))


def parse_layout(raw):
    """-> {'bg': '#rrggbb', 'items': [dict, ...]} or None when it is not a usable layout."""
    try:
        d = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return None
    if not isinstance(d, dict) or not isinstance(d.get("items"), list):
        return None
    bg = d.get("bg") if isinstance(d.get("bg"), str) and _HEX.match(d.get("bg")) else "#ffffff"
    items = []
    for row in d["items"][:40]:
        if not isinstance(row, (list, tuple)) or len(row) < 8:
            continue
        i = str(row[0])
        if not _ID.match(i) or not os.path.isfile(os.path.join(ASSET_DIR, i + ".png")):
            continue
        items.append({
            "id": i, "x": _num(row[1], -4000, 4000), "y": _num(row[2], -4000, 4000),
            "w": _num(row[3], 4, 6000, 100), "h": _num(row[4], 4, 6000, 100), "r": _num(row[5], -360, 360),
            "lock": int(_num(row[6], 0, 1)), "vis": int(_num(row[7], 0, 1)),
            "flip": int(_num(row[8], 0, 1)) if len(row) > 8 else 0,
        })
    return {"bg": bg, "items": items}


def render_png(layout, scale=1.0):
    """The finished banner as PNG bytes (back to front, hidden pieces skipped, clipped to the canvas)."""
    from PIL import Image
    W, H = int(CANVAS_W * scale), int(CANVAS_H * scale)
    canvas = Image.new("RGBA", (W, H), layout["bg"])
    for it in layout["items"]:
        if not it["vis"]:
            continue
        w, h = max(1, int(round(it["w"] * scale))), max(1, int(round(it["h"] * scale)))
        if w * h > 25_000_000:
            continue
        im = Image.open(os.path.join(ASSET_DIR, it["id"] + ".png")).convert("RGBA").resize((w, h), Image.LANCZOS)
        if it["flip"]:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if it["r"] % 360:
            im = im.rotate(-it["r"], resample=Image.BICUBIC, expand=True)
        cx, cy = (it["x"] + it["w"] / 2) * scale, (it["y"] + it["h"] / 2) * scale
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(im, (int(round(cx - im.size[0] / 2)), int(round(cy - im.size[1] / 2))))
        canvas = Image.alpha_composite(canvas, layer)
    out = io.BytesIO()
    canvas.convert("RGB").save(out, "PNG", optimize=True)
    return out.getvalue()


def reference_png(width=900):
    """The owner's finished banner, resized for the reviewer's sheet (None if the file is missing)."""
    try:
        from PIL import Image
        im = Image.open(REFERENCE).convert("RGB")
        im = im.resize((width, int(im.size[1] * width / im.size[0])), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, "PNG")
        return out.getvalue()
    except Exception:
        return None


def add_sheet(wb, fields, name=""):
    """Adds a 'Banner' sheet: the candidate's banner and, below it, the finished one for comparison."""
    layout = parse_layout((fields or {}).get("layout"))
    if not layout:
        return False
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Font
    ws = wb.create_sheet("Banner")
    ws["A1"] = "Compose question (L1): the candidate's banner"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = ("Read it for hierarchy (what is seen first), balance, spacing, alignment, the layering of the hero and villain, "
                "and what they did with the pieces they left out or changed. Compare with the finished banner below.")
    shown = sum(1 for i in layout["items"] if i["vis"])
    ws["A3"] = f"{shown} of {len(layout['items'])} pieces used, background {layout['bg']}."
    img = XLImage(io.BytesIO(render_png(layout, 0.6)))
    img.width, img.height = 960, int(960 * CANVAS_H / CANVAS_W)
    ws.add_image(img, "A5")
    row = 5 + int(img.height / 20) + 3
    ws.cell(row, 1, "The finished banner (for comparison only)").font = Font(bold=True, size=13)
    ref = reference_png(960)
    if ref:
        im2 = XLImage(io.BytesIO(ref))
        ws.add_image(im2, f"A{row + 1}")
    ws.column_dimensions["A"].width = 150
    return True
