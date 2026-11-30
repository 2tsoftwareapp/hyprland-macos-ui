#!/usr/bin/python3
"""MiniCute cursor theme generator.

Draws every cursor at 8x supersampling with rounded corners
(fill -> blur -> threshold), a dark outline (dilation) and a soft shadow,
then downsamples to each output size and packs them with xcursorgen.

Output: ~/.local/share/icons/MiniCute/cursors/* + preview sheet.
"""

import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFilter

OUT_ICONS = os.path.expanduser("~/.local/share/icons/MiniCute")
OUT_PREVIEW = os.path.expanduser("~/.config/hypr-ui/cursor/preview.png")
SIZES = (22, 24, 32, 48, 64)
SS = 8  # supersample factor

INK = (43, 35, 64, 255)        # outline: deep navy-plum
INK_SOFT = (43, 35, 64, 235)
FILL_TOP = (255, 250, 246)     # cream
FILL_BOT = (255, 214, 224)     # soft pink
ACCENT = (255, 122, 158)       # blush pink (details)
ACCENT2 = (138, 148, 255)      # periwinkle (details)


# ── geometry helpers ────────────────────────────────────────────────
def unit(size):
    """design-unit -> device-pixel factor (design space is 24x24)."""
    return size * SS / 24.0


def canvas(size):
    return Image.new("L", (size * SS, size * SS), 0)


def poly_mask(points, size, round_r):
    """Filled polygon with convex corners rounded to ~round_r design units."""
    u = unit(size)
    m = canvas(size)
    ImageDraw.Draw(m).polygon([(x * u, y * u) for x, y in points], fill=255)
    if round_r <= 0:
        return m
    r = max(1, int(round_r * u * 0.55))
    m = m.filter(ImageFilter.GaussianBlur(r))
    return m.point(lambda v: 255 if v >= 128 else 0)


def union(*masks):
    out = masks[0].copy()
    for m in masks[1:]:
        out = Image.fromarray(__import__("numpy").maximum(
            __import__("numpy").array(out), __import__("numpy").array(m)))
    return out


def rr_mask(x0, y0, x1, y1, r, size, round_r=0.0):
    """Rounded rectangle mask."""
    u = unit(size)
    m = canvas(size)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([x0 * u, y0 * u, x1 * u, y1 * u], radius=r * u, fill=255)
    if round_r:
        m = m.filter(ImageFilter.GaussianBlur(max(1, int(round_r * u * 0.55))))
        m = m.point(lambda v: 255 if v >= 128 else 0)
    return m


def circle_mask(cx, cy, rad, size):
    u = unit(size)
    m = canvas(size)
    ImageDraw.Draw(m).ellipse(
        [(cx - rad) * u, (cy - rad) * u, (cx + rad) * u, (cy + rad) * u], fill=255)
    return m


def dilate(mask, px):
    """Grow the mask by px device pixels (approximate, square kernel)."""
    k = int(round(px)) * 2 + 1
    k = max(3, k if k % 2 else k + 1)
    if k > 9:  # MaxFilter gets slow/blurry on big kernels: iterate
        step, out = 4, mask
        for _ in range(int(round(px)) // step):
            out = out.filter(ImageFilter.MaxFilter(9))
        rest = int(round(px)) - step * (int(round(px)) // step)
        if rest > 0:
            kk = max(3, rest * 2 + 1)
            out = out.filter(ImageFilter.MaxFilter(kk if kk % 2 else kk + 1))
        return out
    return mask.filter(ImageFilter.MaxFilter(k))


def gradient(size):
    """Diagonal cream -> pink fill."""
    w = size * SS
    g = Image.new("RGB", (w, w))
    px = g.load()
    for y in range(w):
        for x in range(w):
            t = (x / w * 0.45 + y / w * 0.55)
            px[x, y] = tuple(int(FILL_TOP[i] + (FILL_BOT[i] - FILL_TOP[i]) * t) for i in range(3))
    return g


def compose(mask, size, outline=0.075, shadow=True, tint=None):
    """mask -> RGBA sprite: shadow + dark outline + gradient/tint fill."""
    w = size * SS
    k = unit(size)          # 1 design unit in device px
    out = Image.new("RGBA", (w, w), (0, 0, 0, 0))

    if shadow:
        sh = Image.new("RGBA", (w, w), (0, 0, 0, 0))
        sh.paste((18, 14, 28, 110), (0, 0), dilate(mask, 0.055 * k))
        sh = sh.filter(ImageFilter.GaussianBlur(0.055 * k))
        out = Image.alpha_composite(out, sh.transform(
            (w, w), Image.AFFINE, (1, 0, -0.02 * k, 0, 1, -0.05 * k)))

    body = dilate(mask, outline * k)
    lay = Image.new("RGBA", (w, w), INK)
    out.paste(lay, (0, 0), body)

    fill_src = gradient(size) if tint is None else Image.new("RGB", (w, w), tint[:3])
    fill = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    fill.paste(fill_src.convert("RGBA"), (0, 0), mask)
    out = Image.alpha_composite(out, fill)

    # top-left gloss
    gloss = mask.filter(ImageFilter.GaussianBlur(0.07 * k))
    gloss = gloss.point(lambda v: int(v * 0.30))
    gl = Image.new("RGBA", (w, w), (255, 255, 255, 255))
    gmask = Image.new("L", (w, w), 0)
    gmask.paste(gloss, (0, int(0.03 * k)))
    gmask = Image.composite(gloss, Image.new("L", (w, w), 0), gloss)
    _ = gl
    out.paste(Image.new("RGBA", (w, w), (255, 255, 255, 70)), (0, 0), gmask)
    return out


def sprite(mask, size, **kw):
    return compose(mask, size, **kw).resize((size, size), Image.LANCZOS)


# ── cursor shapes (24x24 design space) ──────────────────────────────
def arrow_pts(scale=1.0, dx=0.0, dy=0.0):
    pts = [(4.0, 2.6), (4.0, 18.4), (7.9, 14.4), (10.2, 20.2),
           (12.9, 19.0), (10.6, 13.4), (15.4, 13.4)]
    return [((x - 4.0) * scale + 4.0 + dx, (y - 2.6) * scale + 2.6 + dy) for x, y in pts]


def shape_arrow(size, scale=1.0, dx=0.0, dy=0.0):
    return poly_mask(arrow_pts(scale, dx, dy), size, 1.5)


def shape_text(size):
    bar = rr_mask(11.0, 4.6, 13.0, 19.4, 1.0, size, 0.5)
    top = rr_mask(8.2, 3.4, 15.8, 5.4, 1.0, size, 0.5)
    bot = rr_mask(8.2, 18.6, 15.8, 20.6, 1.0, size, 0.5)
    return union(bar, top, bot)


def shape_hand(size):
    idx = rr_mask(8.6, 3.4, 11.4, 15.0, 1.4, size, 0.5)
    mid = rr_mask(11.6, 5.2, 14.0, 15.0, 1.2, size, 0.5)
    rng = rr_mask(14.2, 7.0, 16.4, 15.0, 1.1, size, 0.5)
    pnk = rr_mask(16.6, 9.0, 18.4, 15.0, 0.9, size, 0.5)
    palm = rr_mask(8.0, 12.6, 18.8, 21.4, 3.4, size, 0.8)
    thb = rr_mask(5.8, 12.8, 9.2, 17.2, 1.7, size, 0.6)
    return union(idx, mid, rng, pnk, palm, thb)


def shape_cross(size):
    h = rr_mask(4.0, 11.0, 20.0, 13.0, 1.0, size, 0.4)
    v = rr_mask(11.0, 4.0, 13.0, 20.0, 1.0, size, 0.4)
    return union(h, v)


def shape_ew(size):
    left = poly_mask([(2.6, 12.0), (8.4, 6.6), (8.4, 10.2), (15.6, 10.2),
                      (15.6, 6.6), (21.4, 12.0), (15.6, 17.4), (15.6, 13.8),
                      (8.4, 13.8), (8.4, 17.4)], size, 1.0)
    return left


def rotate_mask(mask, size, angle):
    """Rotate about the canvas centre, padding first so wide shapes don't clip."""
    w = size * SS
    pad = int(w * 0.45)
    big = Image.new("L", (w + pad * 2, w + pad * 2), 0)
    big.paste(mask, (pad, pad))
    big = big.rotate(angle, resample=Image.BICUBIC)
    off = pad + (pad // 2 if pad % 2 else pad // 2)
    return big.crop((off - pad // 2, off - pad // 2,
                     off - pad // 2 + w, off - pad // 2 + w)).point(
        lambda v: 255 if v >= 128 else 0)


def shape_ns(size):
    return rotate_mask(shape_ew(size), size, 90)


def shape_move(size):
    return union(shape_ew(size), shape_ns(size))


def shape_notallowed(size):
    ring = union(circle_mask(12, 12, 8.6, size), )
    hole = circle_mask(12, 12, 5.4, size)
    import numpy as np
    r = Image.fromarray((np.array(ring) > 128) & ~(np.array(hole) > 128))
    r = Image.fromarray((np.array(r) * 255).astype("uint8"))
    slash = poly_mask([(6.4, 9.6), (9.4, 6.6), (17.6, 14.4),
                       (14.6, 17.4)], size, 0.8)
    return union(r, slash)


def shape_wait(size):
    ring = Image.fromarray((__import__("numpy").array(circle_mask(12, 12, 8.2, size)) > 128)
                           & ~(__import__("numpy").array(circle_mask(12, 12, 6.0, size)) > 128))
    ring = Image.fromarray((__import__("numpy").array(ring) * 255).astype("uint8"))
    hand1 = poly_mask([(11.4, 7.6), (12.6, 7.6), (12.6, 12.4), (11.4, 12.4)], size, 0.4)
    hand2 = poly_mask([(11.6, 11.4), (16.0, 13.0), (15.6, 14.0), (11.6, 12.6)], size, 0.4)
    return union(ring, hand1, hand2)


def shape_help(size):
    return union(shape_arrow(size, scale=0.72, dx=7.0, dy=6.0),
                 circle_mask(17.4, 6.6, 3.4, size))


# ── build ───────────────────────────────────────────────────────────
SHAPES = {
    "arrow": (lambda size: shape_arrow(size, scale=0.84, dx=1.8, dy=1.6),
              (2.6, 2.4), None),
    "text": (shape_text, (12.0, 11.0), None),
    "hand": (shape_hand, (10.0, 3.6), None),
    "cross": (shape_cross, (12.0, 12.0), None),
    "ew": (shape_ew, (12.0, 12.0), None),
    "ns": (shape_ns, (12.0, 12.0), None),
    "move": (shape_move, (12.0, 12.0), None),
    "notallowed": (shape_notallowed, (12.0, 12.0), (236, 106, 118)),
    "wait": (shape_wait, (12.0, 12.0), (150, 158, 255)),
    "help": (shape_help, (7.0, 7.0), None),
    "link": (shape_arrow, (2.6, 2.4), None),
}

X11 = {
    "arrow": ["left_ptr", "default", "arrow", "top_left_arrow", "context-menu"],
    "text": ["xterm", "text", "ibeam", "vertical-text"],
    "hand": ["hand1", "hand2", "pointer", "pointing_hand", "openhand",
             "grab", "grabbing", "9d800788f1b08800ae810202380a0822",
             "e29285e634086352946a0e7090d73106"],
    "cross": ["crosshair", "cross", "tcross", "cell", "plus"],
    "ew": ["sb_h_double_arrow", "ew-resize", "h_double_arrow", "col-resize", "size_hor"],
    "ns": ["sb_v_double_arrow", "ns-resize", "v_double_arrow", "row-resize", "size_ver"],
    "move": ["fleur", "move", "all-scroll", "size_all"],
    "notallowed": ["not-allowed", "crossed_circle", "forbidden", "no-drop"],
    "wait": ["wait", "watch", "progress", "left_ptr_watch", "half-busy"],
    "help": ["help", "question_arrow", "whats_this"],
}
RESIZE_ALIAS = {
    "nwse": ["nwse-resize", "size_fdiag", "bd_double_arrow", "top_left_corner",
             "bottom_right_corner"],
    "nesw": ["nesw-resize", "size_bdiag", "fd_double_arrow", "top_right_corner",
             "bottom_left_corner"],
}


def write_theme():
    cur_dir = os.path.join(OUT_ICONS, "cursors")
    os.makedirs(cur_dir, exist_ok=True)
    with open(os.path.join(OUT_ICONS, "index.theme"), "w") as fh:
        fh.write("[Icon Theme]\nName=MiniCute\nComment=Mini cute macOS-style cursor\n"
                 "Inherits=WhiteSur-dark\nDirectories=cursors\n\n[cursors]\nSize=24\n")

    tmp = os.path.expanduser("~/.config/hypr-ui/cursor/tmp")
    os.makedirs(tmp, exist_ok=True)

    for name, (fn, (hx, hy), tint) in SHAPES.items():
        masks = {}
        for size in SIZES:
            masks[size] = fn(size)
        # xcursorgen config: "<size> <xhot> <yhot> <file> [<ms>]"
        lines = []
        for size in SIZES:
            img = sprite(masks[size], size, tint=tint)
            p = os.path.join(tmp, f"{name}-{size}.png")
            img.save(p)
            lines.append(f"{size} {int(hx / 24 * size)} {int(hy / 24 * size)} {p}")
        cfg = os.path.join(tmp, f"{name}.conf")
        with open(cfg, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        subprocess.run(["xcursorgen", cfg, os.path.join(cur_dir, name)], check=True)

    # diagonal resizes reuse the diagonal-arrow look built from ew rotated 45
    for name, aliases in RESIZE_ALIAS.items():
        lines = []
        for size in SIZES:
            small = shape_ew(size).resize(
                (int(size * SS * 0.94), int(size * SS * 0.60)), Image.LANCZOS)
            canvas_m = Image.new("L", (size * SS, size * SS), 0)
            canvas_m.paste(small, ((size * SS - small.width) // 2,
                                   (size * SS - small.height) // 2))
            base = rotate_mask(canvas_m, size, 45 if name == "nesw" else -45)
            img = sprite(base, size)
            p = os.path.join(tmp, f"{name}-{size}.png")
            img.save(p)
            lines.append(f"{size} {int(12 / 24 * size)} {int(12 / 24 * size)} {p}")
        cfg = os.path.join(tmp, f"{name}.conf")
        with open(cfg, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        subprocess.run(["xcursorgen", cfg, os.path.join(cur_dir, name)], check=True)

    # aliases as symlinks
    for name, aliases in X11.items():
        for a in aliases:
            if a == name:
                continue
            dst = os.path.join(cur_dir, a)
            if os.path.lexists(dst):
                os.remove(dst)
            os.symlink(name, dst)
    for name, aliases in RESIZE_ALIAS.items():
        for a in aliases:
            if a == name:
                continue
            dst = os.path.join(cur_dir, a)
            if os.path.lexists(dst):
                os.remove(dst)
            os.symlink(name, dst)

    return cur_dir


HEURISTIC = [
    (("text", "ibeam", "i_beam"), "text"),
    (("pointer", "hand", "grab", "pointing"), "hand"),
    (("wait", "progress", "busy", "watch"), "wait"),
    (("cross", "cell", "tcross", "plus", "draft"), "cross"),
    (("not-allowed", "no-drop", "forbidden", "crossed", "dnd-no-drop"), "notallowed"),
    (("nwse", "fdiag", "top_left", "bottom_right", "nw-resize", "se-resize"), "nwse"),
    (("nesw", "bdiag", "top_right", "bottom_left", "ne-resize", "sw-resize"), "nesw"),
    (("help", "question", "whats"), "help"),
    (("move", "fleur", "all-scroll", "size_all", "dnd-move", "grabbing"), "move"),
    (("ew", "_hor", "h_double", "col-resize", "left_side", "right_side",
      "e-resize", "w-resize", "sb_h"), "ew"),
    (("ns", "_ver", "v_double", "row-resize", "top_side", "bottom_side",
      "n-resize", "s-resize", "sb_v"), "ns"),
]


def fill_missing(cur_dir):
    """Alias every cursor name the system themes provide, so nothing falls back
    to Adwaita's white arrow."""
    have = {n for n in os.listdir(cur_dir) if os.path.lexists(os.path.join(cur_dir, n))}
    wanted = set()
    for theme in ("Adwaita", "Yaru", "DMZ-Black", "WhiteSur", "WhiteSur-dark"):
        for base in (os.path.expanduser("~/.local/share/icons"), "/usr/share/icons"):
            d = os.path.join(base, theme, "cursors")
            if os.path.isdir(d):
                wanted.update(os.listdir(d))
    added = []
    for name in sorted(wanted - have):
        low = name.lower()
        target = "arrow"
        for keys, shape in HEURISTIC:
            if any(k in low for k in keys):
                target = shape
                break
        os.symlink(target, os.path.join(cur_dir, name))
        added.append(name)
    return added


def write_preview(cur_dir):
    names = ["arrow", "text", "hand", "cross", "ew", "ns", "move",
             "notallowed", "wait", "help", "nwse", "nesw"]
    cell, pad = 64, 10
    sheet = Image.new("RGBA", (cell * len(names) + pad * 2, cell + pad * 2 + 18),
                      (32, 33, 39, 255))
    small = Image.new("RGBA", (cell * len(names) + pad * 2, 40), (32, 33, 39, 255))
    d = ImageDraw.Draw(sheet)
    for i, n in enumerate(names):
        path = os.path.join(cur_dir, n)
        cfg_dir = os.path.expanduser("~/.config/hypr-ui/cursor/tmp")
        big = os.path.join(cfg_dir, f"{n}-64.png")
        sm = os.path.join(cfg_dir, f"{n}-24.png")
        if os.path.exists(big):
            im = Image.open(big).convert("RGBA")
            sheet.alpha_composite(im, (pad + i * cell + 8, pad + 4))
            d.text((pad + i * cell + 8, pad + 68), n, fill=(200, 200, 210, 255))
        if os.path.exists(sm):
            im = Image.open(sm).convert("RGBA")
            small.alpha_composite(im, (pad + i * cell + 20, 8))
    out = Image.new("RGBA", (sheet.width, sheet.height + small.height), (32, 33, 39, 255))
    out.alpha_composite(sheet, (0, 0))
    out.alpha_composite(small, (0, sheet.height))
    out = out.resize((out.width * 2, out.height * 2), Image.LANCZOS)
    os.makedirs(os.path.dirname(OUT_PREVIEW), exist_ok=True)
    out.save(OUT_PREVIEW)
    return OUT_PREVIEW


if __name__ == "__main__":
    try:
        import numpy  # noqa: F401
    except ImportError:
        sys.exit("numpy is required")
    cur = write_theme()
    added = fill_missing(cur)
    p = write_preview(cur)
    print("cursors ->", cur)
    print("aliases added ->", len(added))
    print("preview ->", p)
