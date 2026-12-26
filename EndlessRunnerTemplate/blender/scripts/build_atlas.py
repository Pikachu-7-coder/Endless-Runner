"""Generate 4K shared atlas textures for EndlessRunner_Template.

Outputs:
  blender/textures/atlas_template.png          (4096x4096 RGBA/RGB albedo)
  blender/textures/atlas_template_orm.png      (1024x1024 R=AO, G=Roughness, B=Metallic)
  blender/textures/atlas_template_emissive.png (1024x1024 RGB emissive)
  blender/textures/atlas_hero_a.png            (4096x4096 RGB cyber-neon reskin albedo)
  blender/textures/atlas_hero_a_emissive.png   (1024x1024 RGB cyber-neon emissive)
  blender/textures/atlas_uv_map.json           (exact normalized UV rects for build_template.py)
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = ROOT / "textures"
TEX_DIR.mkdir(parents=True, exist_ok=True)

SIZE = 4096
CELL = 512
ORM_SIZE = 1024
ORM_SCALE = ORM_SIZE / SIZE  # 0.25
NORM_SIZE = 2048
NORM_SCALE = NORM_SIZE / SIZE  # 0.50


def height_to_normal(height_u8: np.ndarray, strength: float = 2.6) -> Image.Image:
    """Convert a 2D grayscale height map [0..255] into an OpenGL tangent-space RGB normal map (+X right, +Y up, +Z out)."""
    h = height_u8.astype(np.float32) / 255.0
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = dy  # OpenGL +Y points UP (row index decreases upward)
    nz = np.ones_like(h)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([
        (nx * inv_len * 0.5 + 0.5) * 255.0,
        (ny * inv_len * 0.5 + 0.5) * 255.0,
        (nz * inv_len * 0.5 + 0.5) * 255.0,
    ], axis=-1)
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB")


def make_normal_height_atlas(is_hero_a: bool = False) -> Image.Image:
    """Generate a crisp 2048x2048 OpenGL tangent-space normal map aligned to atlas_uv_map.json."""
    h_img = Image.new("L", (NORM_SIZE, NORM_SIZE), 128)
    hd = ImageDraw.Draw(h_img)
    rng = np.random.default_rng(77 if is_hero_a else 33)

    def put_h(col: int, row: int, arr_or_img):
        x0, y0, _, _ = cell_rect_px(col, row)
        nx0, ny0 = int(x0 * NORM_SCALE), int(y0 * NORM_SCALE)
        if isinstance(arr_or_img, Image.Image):
            h_img.paste(arr_or_img, (nx0, ny0))
        else:
            h_img.paste(Image.fromarray(np.clip(arr_or_img, 0, 255).astype(np.uint8), mode="L"), (nx0, ny0))

    cs = int(CELL * NORM_SCALE)  # 256 px per tile in 2K normal map

    # --- Road strip (768 x 2048) ---
    rw, rh = int(1536 * NORM_SCALE), NORM_SIZE
    road_h = np.full((rh, rw), 128.0, dtype=np.float32)
    # Fine asphalt aggregate grain
    g = rng.normal(0.0, 14.0, (rh // 2, rw // 2)).astype(np.float32)
    g_img = Image.fromarray(np.clip(128 + g, 0, 255).astype(np.uint8), mode="L").resize((rw, rh), Image.Resampling.BILINEAR)
    road_h += (np.asarray(g_img, dtype=np.float32) - 128.0) * 0.85
    # Expansion joint grooves every 5m
    for y in range(0, rh, rh // 4):
        road_h[y:min(rh, y + 4), :] = 62.0
    # Drainage slots & curb block seams
    def mx(xm: float) -> int:
        return int(round((xm + 4.0) / 8.0 * rw))
    road_pil = Image.fromarray(np.clip(road_h, 0, 255).astype(np.uint8), mode="L")
    rd = ImageDraw.Draw(road_pil)
    seg_h = rh // 16
    for i in range(16):
        y0 = i * seg_h
        rd.rectangle([0, y0, mx(-3.0), y0 + 3], fill=55)
        rd.rectangle([mx(3.0), y0, rw, y0 + 3], fill=55)
        rd.rectangle([0, y0 + 4, mx(-3.0) - 2, y0 + seg_h - 4], outline=152, width=2)
        rd.rectangle([mx(3.0) + 2, y0 + 4, rw - 1, y0 + seg_h - 4], outline=152, width=2)
    # Painted lane stripe slight raised paint thickness
    for lx in (-2.88, 2.88):
        rd.rectangle([mx(lx - 0.09), 0, mx(lx + 0.09), rh], fill=142)
    dash_p = rh // 5
    for lx in (-1.0, 1.0):
        for i in range(5):
            y0 = i * dash_p + int(dash_p * 0.22)
            rd.rectangle([mx(lx - 0.075), y0, mx(lx + 0.075), y0 + int(dash_p * 0.56)], fill=142)
    # Recessed drain grates along curbs
    for y in range(0, rh, 16):
        rd.rectangle([mx(-3.0), y, mx(-2.95), y + 8], fill=50)
        rd.rectangle([mx(2.95), y, mx(3.0), y + 8], fill=50)
    h_img.paste(road_pil, (0, 0))

    # --- Column 3 structural tiles ---
    # (3,0) jump_pad raised chevrons + recessed frame
    jp = Image.new("L", (cs, cs), 112)
    jpd = ImageDraw.Draw(jp)
    jpd.rectangle([0, 0, cs - 1, cs - 1], outline=195, width=18)
    jpd.rectangle([19, 19, cs - 20, cs - 20], outline=68, width=5)
    for cy in (70, 132, 195):
        pts = [(128, cy - 38), (205, cy + 8), (185, cy + 29), (128, cy - 4), (71, cy + 29), (51, cy + 8)]
        jpd.polygon(pts, fill=218)
    put_h(3, 0, jp.filter(ImageFilter.GaussianBlur(0.9)))

    # (3,1) curb_hazard subtle raised stripe bevel
    ch = Image.new("L", (cs, cs), 120)
    chd = ImageDraw.Draw(ch)
    for off in range(-cs, cs * 2, 64):
        chd.polygon([(off, 0), (off + 32, 0), (off - cs + 32, cs), (off - cs, cs)], fill=158)
    chd.rectangle([0, 0, cs - 1, 12], fill=92)
    chd.rectangle([0, cs - 12, cs - 1, cs - 1], fill=92)
    put_h(3, 1, ch.filter(ImageFilter.GaussianBlur(0.8)))

    # (3,2) concrete_deck formwork blocks + tie holes
    cn = np.full((cs, cs), 132.0, dtype=np.float32)
    cn += rng.normal(0.0, 9.0, (cs, cs)).astype(np.float32)
    cnp = Image.fromarray(np.clip(cn, 0, 255).astype(np.uint8), mode="L")
    cnd = ImageDraw.Draw(cnp)
    for y in (64, 128, 192):
        cnd.line([(0, y), (cs, y)], fill=62, width=2)
    cnd.line([(128, 0), (128, cs)], fill=68, width=2)
    for tx in (32, 96, 160, 224):
        for ty in (32, 96, 160, 224):
            cnd.ellipse([tx - 3, ty - 3, tx + 3, ty + 3], fill=52)
    put_h(3, 2, cnp)

    # (3,3) barrier_striped corrugated metal ribs
    bs = Image.new("L", (cs, cs), 128)
    bsd = ImageDraw.Draw(bs)
    for i in range(0, cs, 64):
        bsd.rectangle([i, 0, i + 31, cs], fill=154)
    bsd.rectangle([0, 0, cs - 1, 16], fill=190)
    bsd.rectangle([0, cs - 16, cs - 1, cs - 1], fill=190)
    for rx in range(16, cs, 48):
        bsd.ellipse([rx - 3, 5, rx + 3, 11], fill=232)
        bsd.ellipse([rx - 3, cs - 11, rx + 3, cs - 5], fill=232)
    put_h(3, 3, bs.filter(ImageFilter.GaussianBlur(0.8)))

    # (3,4) metal_train_body deep corrugated stainless ribs + livery seam
    tb = Image.new("L", (cs, cs), 128)
    tbd = ImageDraw.Draw(tb)
    for y in range(20, 100, 11):
        tbd.rectangle([0, y, cs, y + 4], fill=182)
        tbd.rectangle([0, y + 5, cs, y + 8], fill=82)
    tbd.rectangle([0, 108, cs, 112], fill=68)
    tbd.rectangle([0, 156, cs, 160], fill=68)
    for y in range(170, 240, 12):
        tbd.rectangle([0, y, cs, y + 4], fill=182)
        tbd.rectangle([0, y + 5, cs, y + 8], fill=82)
    tbd.line([(0, 0), (0, cs)], fill=55, width=4)
    tbd.line([(cs - 4, 0), (cs - 4, cs)], fill=55, width=4)
    put_h(3, 4, tb.filter(ImageFilter.GaussianBlur(0.7)))

    # (3,5) metal_train_front recessed windshield + headlights + grille slats
    tf = Image.new("L", (cs, cs), 132)
    tfd = ImageDraw.Draw(tf)
    tfd.rounded_rectangle([27, 31, cs - 27, 116], radius=14, fill=88, outline=208, width=7)
    tfd.rounded_rectangle([68, 136, cs - 68, 155], radius=4, fill=104, outline=186, width=2)
    tfd.ellipse([33, 177, 77, 221], fill=176, outline=228, width=5)
    tfd.ellipse([cs - 77, 177, cs - 33, 221], fill=176, outline=228, width=5)
    for gy in range(182, 218, 8):
        tfd.rectangle([93, gy, cs - 93, gy + 3], fill=54)
    put_h(3, 5, tf.filter(ImageFilter.GaussianBlur(0.8)))

    # (3,6) metal_dark riveted armor plate
    md = np.full((cs, cs), 128.0, dtype=np.float32)
    md += rng.normal(0.0, 5.0, (cs, cs)).astype(np.float32)
    mdp = Image.fromarray(np.clip(md, 0, 255).astype(np.uint8), mode="L")
    mdd = ImageDraw.Draw(mdp)
    mdd.rectangle([8, 8, cs - 9, cs - 9], outline=186, width=3)
    mdd.rectangle([14, 14, cs - 15, cs - 15], outline=86, width=2)
    for rx in (19, cs - 19):
        for ry in (19, cs - 19):
            mdd.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=235)
    put_h(3, 6, mdp.filter(ImageFilter.GaussianBlur(0.6)))

    # (3,7) building_facade_a deeply recessed window bays
    bfa = np.full((cs, cs), 160.0, dtype=np.float32)
    bfa += rng.normal(0.0, 6.0, (cs, cs)).astype(np.float32)
    bfap = Image.fromarray(np.clip(bfa, 0, 255).astype(np.uint8), mode="L")
    bfad = ImageDraw.Draw(bfap)
    for wy in range(18, cs - 12, 46):
        for wx in range(16, cs - 12, 46):
            bfad.rectangle([wx - 2, wy - 2, wx + 32, wy + 30], fill=198)
            bfad.rectangle([wx, wy, wx + 30, wy + 28], fill=58)
            bfad.rectangle([wx - 3, wy + 28, wx + 33, wy + 32], fill=222)  # sill
    put_h(3, 7, bfap.filter(ImageFilter.GaussianBlur(0.6)))

    # --- Character Swatches: micro athletic tech-weave & panel seams! ---
    weave = np.zeros((cs, cs), dtype=np.float32)
    yy, xx = np.mgrid[0:cs, 0:cs]
    weave = 128.0 + 10.0 * np.sin(xx * (math.pi / 4.0)) * np.sin(yy * (math.pi / 4.0))
    weave_img = Image.fromarray(np.clip(weave, 0, 255).astype(np.uint8), mode="L")
    wd = ImageDraw.Draw(weave_img)
    wd.line([(0, 64), (cs, 64)], fill=72, width=2)
    wd.line([(0, 192), (cs, 192)], fill=72, width=2)
    wd.line([(128, 0), (128, cs)], fill=172, width=1)
    for col_i in range(4):
        put_h(4 + col_i, 0, weave_img)
    # Dark trim micro-carbon / rubber grip
    put_h(6, 1, weave_img)

    # Brushed steel metal_bright (6,2)
    mb = np.full((cs, cs), 128.0, dtype=np.float32)
    line_n = rng.normal(0.0, 12.0, (cs, 1)).astype(np.float32)
    mb += line_n
    put_h(6, 2, mb)

    # Train roof ribs (7,2)
    tr = Image.new("L", (cs, cs), 108)
    trd = ImageDraw.Draw(tr)
    for x in range(16, cs, 32):
        trd.rectangle([x, 10, x + 12, cs - 10], fill=198)
    put_h(7, 2, tr.filter(ImageFilter.GaussianBlur(0.8)))

    # Coin embossed radial star (4,3)
    cg = Image.new("L", (cs, cs), 118)
    cgd = ImageDraw.Draw(cg)
    cgd.ellipse([16, 16, cs - 16, cs - 16], outline=216, width=12)
    cgd.ellipse([52, 52, cs - 52, cs - 52], outline=76, width=7)
    cx, cy = cs // 2, cs // 2
    star = [(cx, cy - 48), (cx + 15, cy - 15), (cx + 48, cy), (cx + 15, cy + 15),
            (cx, cy + 48), (cx - 15, cy + 15), (cx - 48, cy), (cx - 15, cy - 15)]
    cgd.polygon(star, fill=226)
    put_h(4, 3, cg.filter(ImageFilter.GaussianBlur(0.8)))

    # Building facade B recessed windows & horizontal belt bands (4,5)
    bfb = np.full((cs, cs), 160.0, dtype=np.float32)
    bfb += rng.normal(0.0, 7.0, (cs, cs)).astype(np.float32)
    bfbp = Image.fromarray(np.clip(bfb, 0, 255).astype(np.uint8), mode="L")
    bfbd = ImageDraw.Draw(bfbp)
    for wy in range(22, cs - 12, 55):
        bfbd.rectangle([0, wy - 7, cs, wy - 2], fill=216)
        for wx in range(14, cs - 10, 60):
            bfbd.rectangle([wx, wy, wx + 42, wy + 34], fill=54)
            bfbd.rectangle([wx - 2, wy + 34, wx + 44, wy + 37], fill=220)
    put_h(4, 5, bfbp.filter(ImageFilter.GaussianBlur(0.6)))

    # Tunnel wall concrete segments (5,5)
    tw = np.full((cs, cs), 136.0, dtype=np.float32)
    tw += rng.normal(0.0, 10.0, (cs, cs)).astype(np.float32)
    twp = Image.fromarray(np.clip(tw, 0, 255).astype(np.uint8), mode="L")
    twd = ImageDraw.Draw(twp)
    for y in range(32, cs, 32):
        twd.line([(0, y), (cs, y)], fill=62, width=2)
    for x in range(64, cs, 64):
        twd.line([(x, 0), (x, cs)], fill=62, width=2)
    put_h(5, 5, twp)

    # Foliage bumpy canopy texture (4,6) & (5,6)
    for fc in (4, 5):
        lf = rng.normal(128.0, 28.0, (cs // 4, cs // 4)).astype(np.float32)
        lf_img = Image.fromarray(np.clip(lf, 0, 255).astype(np.uint8), mode="L").resize((cs, cs), Image.Resampling.BILINEAR)
        put_h(fc, 6, lf_img.filter(ImageFilter.GaussianBlur(1.2)))

    # Bark wood vertical grooves (6,6)
    bw = np.full((cs, cs), 134.0, dtype=np.float32)
    bw += rng.normal(0.0, 10.0, (cs // 4, cs // 2)).repeat(4, axis=0).repeat(2, axis=1)
    bwp = Image.fromarray(np.clip(bw, 0, 255).astype(np.uint8), mode="L")
    bwd = ImageDraw.Draw(bwp)
    for x in range(18, cs, 32):
        bwd.line([(x, 0), (x, cs)], fill=52, width=3)
    put_h(6, 6, bwp.filter(ImageFilter.GaussianBlur(0.6)))

    return height_to_normal(np.asarray(h_img), strength=2.6)


def orm_to_unity_ms(orm_img: Image.Image) -> Image.Image:
    """Convert ORM (R=AO, G=Roughness, B=Metallic) into Unity URP/Lit MetallicGlossMap (RGB=Metallic, A=Smoothness)."""
    arr = np.asarray(orm_img, dtype=np.uint8)
    metal = arr[:, :, 2]
    smooth = (255 - arr[:, :, 1]).astype(np.uint8)
    rgba = np.stack([metal, metal, metal, smooth], axis=-1)
    return Image.fromarray(rgba, mode="RGBA")


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def lerp_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def scale_rgb(c: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    return (
        max(0, min(255, int(round(c[0] * f)))),
        max(0, min(255, int(round(c[1] * f)))),
        max(0, min(255, int(round(c[2] * f)))),
    )


def make_gradient(w: int, h: int, top_rgb, bot_rgb, noise_amt: float = 0.0, seed: int = 0) -> Image.Image:
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = top_rgb[ch] * (1.0 - ys) + bot_rgb[ch] * ys
    if noise_amt > 0.0:
        rng = np.random.default_rng(seed)
        nw, nh = max(16, w // 4), max(16, h // 4)
        n = rng.normal(0.0, noise_amt, (nh, nw)).astype(np.float32)
        n_img = Image.fromarray(np.clip(128 + n * 4, 0, 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR)
        arr += ((np.asarray(n_img, dtype=np.float32) - 128.0) / 4.0)[:, :, None]
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def make_radial(w: int, h: int, inner_rgb, outer_rgb, noise_amt: float = 0.0, seed: int = 0) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = (w - 1) * 0.5, (h - 1) * 0.5
    r = np.sqrt(((xx - cx) / (w * 0.5)) ** 2 + ((yy - cy) / (h * 0.5)) ** 2)
    r = np.clip(r, 0.0, 1.0)[:, :, None]
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = inner_rgb[ch] * (1.0 - r[:, :, 0]) + outer_rgb[ch] * r[:, :, 0]
    if noise_amt > 0.0:
        rng = np.random.default_rng(seed)
        nw, nh = max(16, w // 4), max(16, h // 4)
        n = rng.normal(0.0, noise_amt, (nh, nw)).astype(np.float32)
        n_img = Image.fromarray(np.clip(128 + n * 4, 0, 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR)
        arr += ((np.asarray(n_img, dtype=np.float32) - 128.0) / 4.0)[:, :, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def cell_rect_px(col: int, row: int) -> tuple[int, int, int, int]:
    """col in 0..7, row in 0..7 (row 0 = top of image)."""
    x0 = col * CELL
    y0 = row * CELL
    return x0, y0, x0 + CELL, y0 + CELL


def px_to_uv(x0: int, y0: int, x1: int, y1: int, pad_px: int = 8) -> list[float]:
    """Convert PIL pixel rect (top-left origin) to Blender/glTF UV [u0, v0, u1, v1]."""
    u0 = (x0 + pad_px) / SIZE
    u1 = (x1 - pad_px) / SIZE
    v1 = 1.0 - (y0 + pad_px) / SIZE
    v0 = 1.0 - (y1 - pad_px) / SIZE
    return [round(u0, 6), round(v0, 6), round(u1, 6), round(v1, 6)]


def build_uv_map() -> dict[str, list[float]]:
    uv: dict[str, list[float]] = {}
    # Main 3-lane road strip: 1536 x 4096 (no bleed padding on V for exact 20m tile seam!)
    uv["road_strip"] = [0.0, 0.0, 1536 / SIZE, 1.0]

    # Column 3 (x=1536..2048): track & structural tiles
    col3_names = [
        "jump_pad",
        "curb_hazard",
        "concrete_deck",
        "barrier_striped",
        "metal_train_body",
        "metal_train_front",
        "metal_dark",
        "building_facade_a",
    ]
    for row, name in enumerate(col3_names):
        uv[name] = px_to_uv(*cell_rect_px(3, row), pad_px=10)

    # Columns 4..7 (x=2048..4096): swatches
    grid = {
        0: ["chr_primary", "chr_secondary", "chr_accent", "chr_skin_dark"],
        1: ["chr_skin", "chr_visor", "chr_dark_trim", "chr_glow"],
        2: ["hazard_orange", "hazard_red", "metal_bright", "train_roof"],
        3: ["coin_gold", "magnet_red", "magnet_blue", "jetpack_fuel"],
        4: ["multiplier_purple", "fx_sparkle", "fx_dust", "glass_sky"],
        5: ["building_facade_b", "tunnel_wall", "tunnel_arch_trim", "billboard_art"],
        6: ["foliage_green", "foliage_alt", "bark_wood", "planter_soil"],
        7: ["lamp_glow", "grass_trim", "train_window", "billboard_alt"],
    }
    for row, names in grid.items():
        for i, name in enumerate(names):
            uv[name] = px_to_uv(*cell_rect_px(4 + i, row), pad_px=10)
    return uv


def draw_road_strip(img: Image.Image, palette: dict, seed: int = 1) -> None:
    rw, rh = 1536, SIZE
    base = hex_rgb(palette["road_base"])
    base_alt = hex_rgb(palette["road_alt"])
    curb_a = hex_rgb(palette["curb_a"])
    curb_b = hex_rgb(palette["curb_b"])
    line_main = hex_rgb(palette["line_main"])
    line_edge = hex_rgb(palette["line_edge"])
    wear_tint = hex_rgb(palette["road_wear"])

    rng = np.random.default_rng(seed)
    arr = np.zeros((rh, rw, 3), dtype=np.float32)
    arr[:, :] = base

    # Subtle longitudinal painterly grain (upscaled coarse noise = clean stylized look + compact PNG)
    grain = rng.normal(0.0, 3.0, (rh // 8, rw // 8)).astype(np.float32)
    grain_img = Image.fromarray(np.clip(128 + grain * 6, 0, 255).astype(np.uint8), mode="L").resize(
        (rw, rh), Image.Resampling.BILINEAR
    )
    g = (np.asarray(grain_img, dtype=np.float32) - 128.0) / 6.0
    arr += g[:, :, None]

    # X coordinate in world meters across [-4.0, +4.0]
    xm = np.linspace(-4.0, 4.0, rw, dtype=np.float32)

    # Slight darkening near edges (curb AO) and faint lighter lane wear at x = -2, 0, +2
    for lane_x in (-2.0, 0.0, 2.0):
        dist = np.abs(xm - lane_x)
        wmask = np.exp(-(dist / 0.55) ** 2) * 0.22
        for ch in range(3):
            arr[:, :, ch] = arr[:, :, ch] * (1.0 - wmask) + wear_tint[ch] * wmask

    # Alternate subtle asphalt seam band every 5m (4096/4 = 1024 px)
    for y in range(0, rh, 1024):
        arr[y : y + 10, :, :] = arr[y : y + 10, :, :] * 0.72 + base_alt[0] * 0.08
        if y + 10 < rh:
            arr[y + 10 : y + 18, :, :] *= 1.04

    # Curb AO just inside [-3, +3]
    for curb_x in (-3.0, 3.0):
        ao = np.exp(-((np.abs(xm - curb_x)) / 0.22) ** 2) * 0.42
        arr *= (1.0 - ao)[None, :, None]

    road_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(road_img)

    # Side curb strips: X in [-4.0, -3.0] and [+3.0, +4.0]
    def mx(x_m: float) -> int:
        return int(round((x_m + 4.0) / 8.0 * rw))

    seg_h = rh // 16  # 16 alternating curb blocks per 20m (=1.25m each)
    for i in range(16):
        y0 = i * seg_h
        y1 = y0 + seg_h
        col = curb_a if (i % 2 == 0) else curb_b
        col_hi = scale_rgb(col, 1.08)
        # Left curb
        draw.rectangle([0, y0, mx(-3.0), y1], fill=col)
        draw.rectangle([mx(-3.2), y0 + 4, mx(-3.02), y1 - 4], fill=col_hi)
        draw.line([(0, y0), (mx(-3.0), y0)], fill=scale_rgb(col, 0.72), width=3)
        # Right curb
        draw.rectangle([mx(3.0), y0, rw, y1], fill=col)
        draw.rectangle([mx(3.02), y0 + 4, mx(3.2), y1 - 4], fill=col_hi)
        draw.line([(mx(3.0), y0), (rw, y0)], fill=scale_rgb(col, 0.72), width=3)

    # Solid safety lines at X = -2.88 and +2.88
    for lx in (-2.88, 2.88):
        draw.rectangle([mx(lx - 0.09), 0, mx(lx + 0.09), rh], fill=line_edge)

    # Dashed lane dividers at X = -1.0 and +1.0 (5 dashes per 20m -> periodic cleanly!)
    dash_period = rh // 5
    dash_len = int(dash_period * 0.56)
    for lx in (-1.0, 1.0):
        for i in range(5):
            y0 = i * dash_period + int(dash_period * 0.22)
            draw.rectangle([mx(lx - 0.075), y0, mx(lx + 0.075), y0 + dash_len], fill=line_main)

    # Subtle forward direction chevrons inside middle lane every 10m (pointing UP in PIL = +Y = Godot -Z forward!)
    chev_col = lerp_rgb(base, line_main, 0.22)
    for cy in (rh // 4, 3 * rh // 4):
        cx = mx(0.0)
        pts = [
            (cx, cy - 110),
            (cx + 100, cy - 10),
            (cx + 72, cy + 16),
            (cx, cy - 54),
            (cx - 72, cy + 16),
            (cx - 100, cy - 10),
        ]
        draw.polygon(pts, fill=chev_col)

    # Metallic drain edge strips right next to curbs
    drain_col = scale_rgb(base, 0.65)
    draw.rectangle([mx(-3.0), 0, mx(-2.96), rh], fill=drain_col)
    draw.rectangle([mx(2.96), 0, mx(3.0), rh], fill=drain_col)

    img.paste(road_img, (0, 0))


def draw_atlas(palette: dict, is_hero_a: bool = False) -> tuple[Image.Image, Image.Image, Image.Image]:
    img = Image.new("RGB", (SIZE, SIZE), hex_rgb(palette["concrete_hi"]))
    emissive = Image.new("RGB", (ORM_SIZE, ORM_SIZE), (0, 0, 0))
    orm = Image.new("RGB", (ORM_SIZE, ORM_SIZE), (255, 190, 0))  # default matte AO=1, rough=0.74, metal=0
    e_draw = ImageDraw.Draw(emissive)
    o_draw = ImageDraw.Draw(orm)

    def put_cell(col: int, row: int, cell_img: Image.Image, rough: float = 0.72, metal: float = 0.0, em_rgb=None):
        x0, y0, x1, y1 = cell_rect_px(col, row)
        img.paste(cell_img, (x0, y0))
        ox0, oy0 = int(x0 * ORM_SCALE), int(y0 * ORM_SCALE)
        ox1, oy1 = int(x1 * ORM_SCALE), int(y1 * ORM_SCALE)
        o_draw.rectangle([ox0, oy0, ox1 - 1, oy1 - 1], fill=(255, int(rough * 255), int(metal * 255)))
        if em_rgb is not None:
            e_draw.rectangle([ox0, oy0, ox1 - 1, oy1 - 1], fill=em_rgb)

    # Road strip: genuinely DRY, ROUGH, MATTE non-reflective asphalt (roughness 0.90..0.97, metallic 0.0!)
    draw_road_strip(img, palette, seed=11 if not is_hero_a else 42)
    rw_o, rh_o = int(1536 * ORM_SCALE), ORM_SIZE
    rng_o = np.random.default_rng(303 if is_hero_a else 101)
    # Subtle matte aggregate grain in roughness [230..248] => roughness 0.90..0.97 (zero shine/reflections!)
    gr = rng_o.uniform(0.0, 1.0, (rh_o // 4, rw_o // 4)).astype(np.float32)
    gr_f = np.asarray(Image.fromarray((gr * 255).astype(np.uint8), mode="L").resize((rw_o, rh_o), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    xm_o = np.linspace(-4.0, 4.0, rw_o, dtype=np.float32)[None, :]
    rough_road = 230.0 + gr_f * 18.0
    # Curbs are also matte concrete/painted stone (roughness ~0.86)
    curb_mask = (np.abs(xm_o) >= 3.0).astype(np.float32)
    rough_road = rough_road * (1.0 - curb_mask) + (216.0 + gr_f * 14.0) * curb_mask
    # Smooth curb crevice AO right along X = +-3.0
    ao_road = np.full((rh_o, rw_o), 255.0, dtype=np.float32)
    for cx in (-3.0, 3.0):
        ao_road *= (1.0 - np.exp(-((np.abs(xm_o - cx)) / 0.26) ** 2) * 0.44)
    for y in range(0, rh_o, rh_o // 4):
        ao_road[y:min(rh_o, y + 3), :] *= 0.78
    road_orm = np.stack([
        np.clip(ao_road, 0, 255).astype(np.uint8),
        np.clip(rough_road, 0, 255).astype(np.uint8),
        np.zeros((rh_o, rw_o), dtype=np.uint8),
    ], axis=-1)
    orm.paste(Image.fromarray(road_orm, mode="RGB"), (0, 0))

    # --- Column 3: Track & Structural ---
    # (3,0) jump_pad
    jp = make_gradient(CELL, CELL, hex_rgb(palette["jp_bg_hi"]), hex_rgb(palette["jp_bg_lo"]), 2.5, 2)
    jd = ImageDraw.Draw(jp)
    frame_c = hex_rgb(palette["metal_dark"])
    jd.rectangle([0, 0, CELL - 1, CELL - 1], outline=frame_c, width=36)
    jd.rectangle([38, 38, CELL - 39, CELL - 39], outline=hex_rgb(palette["jp_glow"]), width=10)
    jp_em = Image.new("RGB", (128, 128), (0, 0, 0))
    jped = ImageDraw.Draw(jp_em)
    for cy in (140, 265, 390):
        pts = [(256, cy - 75), (410, cy + 15), (370, cy + 58), (256, cy - 8), (142, cy + 58), (102, cy + 15)]
        jd.polygon(pts, fill=hex_rgb(palette["jp_glow"]))
        epts = [(int(px * 0.25), int(py * 0.25)) for px, py in pts]
        jped.polygon(epts, fill=scale_rgb(hex_rgb(palette["jp_glow"]), 0.95))
    jped.rectangle([9, 9, 118, 118], outline=scale_rgb(hex_rgb(palette["jp_glow"]), 0.8), width=3)
    put_cell(3, 0, jp, rough=0.32, metal=0.45)
    emissive.paste(jp_em, (int(3 * CELL * ORM_SCALE), 0))

    # (3,1) curb_hazard (diagonal stripes)
    ch_img = Image.new("RGB", (CELL, CELL), hex_rgb(palette["haz_stripe_a"]))
    cd = ImageDraw.Draw(ch_img)
    stripe_b = hex_rgb(palette["haz_stripe_b"])
    for offset in range(-CELL, CELL * 2, 128):
        poly = [(offset, 0), (offset + 64, 0), (offset - CELL + 64, CELL), (offset - CELL, CELL)]
        cd.polygon(poly, fill=stripe_b)
    cd.rectangle([0, 0, CELL - 1, 24], fill=scale_rgb(stripe_b, 0.7))
    cd.rectangle([0, CELL - 24, CELL - 1, CELL - 1], fill=scale_rgb(stripe_b, 0.7))
    put_cell(3, 1, ch_img, rough=0.55, metal=0.05)

    # (3,2) concrete_deck
    conc = make_gradient(CELL, CELL, hex_rgb(palette["concrete_hi"]), hex_rgb(palette["concrete_lo"]), 4.5, 5)
    cond = ImageDraw.Draw(conc)
    for y in (128, 256, 384):
        cond.line([(0, y), (CELL, y)], fill=scale_rgb(hex_rgb(palette["concrete_lo"]), 0.84), width=3)
    for x in (256,):
        cond.line([(x, 0), (x, CELL)], fill=scale_rgb(hex_rgb(palette["concrete_lo"]), 0.88), width=2)
    put_cell(3, 2, conc, rough=0.86, metal=0.0)

    # (3,3) barrier_striped
    bs = Image.new("RGB", (CELL, CELL), hex_rgb(palette["barrier_a"]))
    bsd = ImageDraw.Draw(bs)
    for i in range(0, CELL, 128):
        bsd.rectangle([i, 0, i + 63, CELL], fill=hex_rgb(palette["barrier_b"]))
    bsd.rectangle([0, 0, CELL - 1, 32], fill=scale_rgb(hex_rgb(palette["barrier_a"]), 0.72))
    bsd.rectangle([0, CELL - 32, CELL - 1, CELL - 1], fill=scale_rgb(hex_rgb(palette["barrier_a"]), 0.72))
    put_cell(3, 3, bs, rough=0.48, metal=0.08)

    # (3,4) metal_train_body
    tb = make_gradient(CELL, CELL, hex_rgb(palette["train_hi"]), hex_rgb(palette["train_lo"]), 2.2, 8)
    tbd = ImageDraw.Draw(tb)
    # Corrugated ribs + livery stripe
    for y in range(40, 200, 22):
        tbd.line([(0, y), (CELL, y)], fill=scale_rgb(hex_rgb(palette["train_hi"]), 0.90), width=4)
    tbd.rectangle([0, 220, CELL, 290], fill=hex_rgb(palette["train_stripe"]))
    tbd.rectangle([0, 292, CELL, 314], fill=hex_rgb(palette["train_stripe_b"]))
    for y in range(340, 480, 24):
        tbd.line([(0, y), (CELL, y)], fill=scale_rgb(hex_rgb(palette["train_lo"]), 0.85), width=4)
    tbd.line([(0, 0), (0, CELL)], fill=scale_rgb(hex_rgb(palette["train_lo"]), 0.7), width=10)
    tbd.line([(CELL - 10, 0), (CELL - 10, CELL)], fill=scale_rgb(hex_rgb(palette["train_lo"]), 0.7), width=10)
    put_cell(3, 4, tb, rough=0.35, metal=0.65)

    # (3,5) metal_train_front
    tf = make_gradient(CELL, CELL, hex_rgb(palette["train_hi"]), hex_rgb(palette["train_lo"]), 2.0, 9)
    tfd = ImageDraw.Draw(tf)
    # Windshield
    tfd.rounded_rectangle([54, 62, CELL - 54, 232], radius=28, fill=hex_rgb(palette["train_glass"]), outline=hex_rgb(palette["metal_dark"]), width=14)
    tfd.polygon([(95, 86), (185, 86), (120, 210), (76, 210)], fill=lerp_rgb(hex_rgb(palette["train_glass"]), (255, 255, 255), 0.25))
    # Stripe + destination bar
    tfd.rectangle([0, 260, CELL, 322], fill=hex_rgb(palette["train_stripe"]))
    tfd.rounded_rectangle([136, 272, CELL - 136, 310], radius=8, fill=hex_rgb(palette["train_headlight"]))
    # Headlights
    tfd.ellipse([66, 354, 154, 442], fill=hex_rgb(palette["train_headlight"]), outline=hex_rgb(palette["metal_dark"]), width=10)
    tfd.ellipse([CELL - 154, 354, CELL - 66, 442], fill=hex_rgb(palette["train_headlight"]), outline=hex_rgb(palette["metal_dark"]), width=10)
    # Grille
    for gy in range(365, 435, 16):
        tfd.line([(186, gy), (CELL - 186, gy)], fill=hex_rgb(palette["metal_dark"]), width=6)
    put_cell(3, 5, tf, rough=0.30, metal=0.60)
    # Emit headlights
    tf_em = Image.new("RGB", (128, 128), (0, 0, 0))
    tfed = ImageDraw.Draw(tf_em)
    hl_c = hex_rgb(palette["train_headlight"])
    tfed.ellipse([17, 89, 38, 110], fill=hl_c)
    tfed.ellipse([89, 89, 110, 110], fill=hl_c)
    tfed.rectangle([34, 68, 94, 77], fill=scale_rgb(hl_c, 0.7))
    emissive.paste(tf_em, (int(3 * CELL * ORM_SCALE), int(5 * CELL * ORM_SCALE)))

    # (3,6) metal_dark
    md = make_gradient(CELL, CELL, hex_rgb(palette["metal_dark_hi"]), hex_rgb(palette["metal_dark"]), 3.5, 12)
    mdd = ImageDraw.Draw(md)
    mdd.rectangle([16, 16, CELL - 17, CELL - 17], outline=scale_rgb(hex_rgb(palette["metal_dark_hi"]), 1.15), width=5)
    for rx, ry in [(38, 38), (CELL - 38, 38), (38, CELL - 38), (CELL - 38, CELL - 38)]:
        mdd.ellipse([rx - 10, ry - 10, rx + 10, ry + 10], fill=scale_rgb(hex_rgb(palette["metal_dark_hi"]), 1.25))
    put_cell(3, 6, md, rough=0.38, metal=0.82)

    # (3,7) building_facade_a
    bfa = make_gradient(CELL, CELL, hex_rgb(palette["bldg_a_hi"]), hex_rgb(palette["bldg_a_lo"]), 3.0, 15)
    bfad = ImageDraw.Draw(bfa)
    rng = np.random.default_rng(100 if not is_hero_a else 200)
    win_em = Image.new("RGB", (128, 128), (0, 0, 0))
    wed = ImageDraw.Draw(win_em)
    for wy in range(36, CELL - 24, 92):
        for wx in range(32, CELL - 24, 92):
            lit = rng.random() < (0.58 if is_hero_a else 0.30)
            wc = hex_rgb(palette["win_lit"]) if lit else hex_rgb(palette["win_dark"])
            bfad.rectangle([wx, wy, wx + 60, wy + 56], fill=wc, outline=scale_rgb(hex_rgb(palette["bldg_a_lo"]), 0.72), width=4)
            if lit:
                wed.rectangle(
                    [int(wx * 0.25), int(wy * 0.25), int((wx + 60) * 0.25), int((wy + 56) * 0.25)],
                    fill=scale_rgb(wc, 0.85 if is_hero_a else 0.38),
                )
    put_cell(3, 7, bfa, rough=0.84, metal=0.02)
    # Paint per-pixel glossy glass windows & recessed AO inside building_facade_a!
    bfa_orm = Image.new("RGB", (128, 128), (255, 214, 5))  # matte masonry rough=0.84
    bfaod = ImageDraw.Draw(bfa_orm)
    for wy in range(36, CELL - 24, 92):
        for wx in range(32, CELL - 24, 92):
            bx0, by0, bx1, by1 = int(wx * 0.25), int(wy * 0.25), int((wx + 60) * 0.25), int((wy + 56) * 0.25)
            bfaod.rectangle([bx0 - 1, by0 - 1, bx1 + 1, by1 + 1], fill=(165, 224, 4))  # frame crevice AO
            bfaod.rectangle([bx0, by0, bx1, by1], fill=(240, 42, 92))  # glossy glass rough=0.16, metal=0.36
    orm.paste(bfa_orm, (int(3 * CELL * ORM_SCALE), int(7 * CELL * ORM_SCALE)))
    emissive.paste(win_em, (int(3 * CELL * ORM_SCALE), int(7 * CELL * ORM_SCALE)))

    # --- Columns 4..7: Character, Obstacles, Pickups, Props ---
    # Row 0: Character template swatches
    for i, (key, rough, metal) in enumerate([
        ("chr_primary", 0.45, 0.12),
        ("chr_secondary", 0.42, 0.10),
        ("chr_accent", 0.36, 0.20),
        ("chr_skin_dark", 0.55, 0.15),
    ]):
        c_hi = hex_rgb(palette[f"{key}_hi"])
        c_lo = hex_rgb(palette[f"{key}_lo"])
        sw = make_gradient(CELL, CELL, c_hi, c_lo, 2.0, 20 + i)
        sd = ImageDraw.Draw(sw)
        sd.line([(0, 128), (CELL, 128)], fill=scale_rgb(c_lo, 0.9), width=3)
        sd.line([(0, 384), (CELL, 384)], fill=scale_rgb(c_hi, 1.04), width=3)
        put_cell(4 + i, 0, sw, rough=rough, metal=metal)

    # Row 1: Character skin/visor/dark/glow
    put_cell(4, 1, make_gradient(CELL, CELL, hex_rgb(palette["chr_skin_hi"]), hex_rgb(palette["chr_skin_lo"]), 1.5, 25), rough=0.58, metal=0.0)
    vis = make_gradient(CELL, CELL, hex_rgb(palette["chr_visor_hi"]), hex_rgb(palette["chr_visor_lo"]), 0.0)
    vd = ImageDraw.Draw(vis)
    vd.polygon([(0, 180), (220, 0), (310, 0), (0, 290)], fill=lerp_rgb(hex_rgb(palette["chr_visor_hi"]), (255, 255, 255), 0.35))
    put_cell(5, 1, vis, rough=0.14, metal=0.45, em_rgb=scale_rgb(hex_rgb(palette["chr_visor_hi"]), 0.35 if is_hero_a else 0.12))
    put_cell(6, 1, make_gradient(CELL, CELL, hex_rgb(palette["chr_trim_hi"]), hex_rgb(palette["chr_trim_lo"]), 2.0, 27), rough=0.48, metal=0.25)
    glow_c = hex_rgb(palette["chr_glow"])
    put_cell(7, 1, make_radial(CELL, CELL, (255, 255, 255), glow_c), rough=0.18, metal=0.0, em_rgb=glow_c)

    # Row 2: Obstacles
    put_cell(4, 2, make_gradient(CELL, CELL, hex_rgb(palette["hazard_orange_hi"]), hex_rgb(palette["hazard_orange_lo"]), 2.0, 30), rough=0.44, metal=0.05)
    put_cell(5, 2, make_gradient(CELL, CELL, hex_rgb(palette["hazard_red_hi"]), hex_rgb(palette["hazard_red_lo"]), 2.0, 31), rough=0.40, metal=0.15)
    mb = make_gradient(CELL, CELL, hex_rgb("#F0F4FA"), hex_rgb("#8D99AE"), 3.0, 32)
    mbd = ImageDraw.Draw(mb)
    for y in range(0, CELL, 32):
        mbd.line([(0, y), (CELL, y)], fill=(195, 204, 218), width=2)
    put_cell(6, 2, mb, rough=0.24, metal=0.92)
    tr = make_gradient(CELL, CELL, hex_rgb(palette["train_roof_hi"]), hex_rgb(palette["train_roof_lo"]), 3.5, 33)
    trd = ImageDraw.Draw(tr)
    for x in range(32, CELL, 64):
        trd.rectangle([x, 20, x + 24, CELL - 20], fill=scale_rgb(hex_rgb(palette["train_roof_lo"]), 0.88))
    put_cell(7, 2, tr, rough=0.58, metal=0.55)

    # Row 3: Pickups
    cg = make_radial(CELL, CELL, hex_rgb(palette["coin_hi"]), hex_rgb(palette["coin_lo"]), 1.0, 40)
    cgd = ImageDraw.Draw(cg)
    cgd.ellipse([48, 48, CELL - 48, CELL - 48], outline=scale_rgb(hex_rgb(palette["coin_hi"]), 1.08), width=18)
    cgd.ellipse([104, 104, CELL - 104, CELL - 104], outline=hex_rgb(palette["coin_lo"]), width=14)
    # Star/diamond emblem in coin center
    cx, cy = CELL // 2, CELL // 2
    star = [(cx, cy - 95), (cx + 30, cy - 30), (cx + 95, cy), (cx + 30, cy + 30), (cx, cy + 95), (cx - 30, cy + 30), (cx - 95, cy), (cx - 30, cy - 30)]
    cgd.polygon(star, fill=scale_rgb(hex_rgb(palette["coin_hi"]), 1.1))
    put_cell(4, 3, cg, rough=0.20, metal=0.90, em_rgb=scale_rgb(hex_rgb(palette["coin_hi"]), 0.25))

    put_cell(5, 3, make_gradient(CELL, CELL, hex_rgb("#FF5A6E"), hex_rgb("#B81D3A"), 1.5, 41), rough=0.28, metal=0.40)
    put_cell(6, 3, make_gradient(CELL, CELL, hex_rgb("#48A8FF"), hex_rgb("#1650B8"), 1.5, 42), rough=0.28, metal=0.40)
    put_cell(7, 3, make_gradient(CELL, CELL, hex_rgb(palette["jetpack_hi"]), hex_rgb(palette["jetpack_lo"]), 1.5, 43), rough=0.28, metal=0.25, em_rgb=scale_rgb(hex_rgb(palette["jetpack_hi"]), 0.30))

    # Row 4: Multiplier / FX / Glass
    mp = make_radial(CELL, CELL, hex_rgb(palette["mult_hi"]), hex_rgb(palette["mult_lo"]))
    mpd = ImageDraw.Draw(mp)
    mpd.ellipse([60, 60, CELL - 60, CELL - 60], outline=(255, 255, 255), width=14)
    put_cell(4, 4, mp, rough=0.26, metal=0.35, em_rgb=scale_rgb(hex_rgb(palette["mult_hi"]), 0.35))

    put_cell(5, 4, make_radial(CELL, CELL, (255, 255, 240), hex_rgb(palette["coin_hi"])), rough=0.1, metal=0.0, em_rgb=hex_rgb(palette["coin_hi"]))
    put_cell(6, 4, make_radial(CELL, CELL, (242, 236, 224), (178, 172, 162), 3.0, 46), rough=0.95, metal=0.0)
    gs = make_gradient(CELL, CELL, hex_rgb(palette["glass_hi"]), hex_rgb(palette["glass_lo"]))
    gsd = ImageDraw.Draw(gs)
    gsd.polygon([(40, CELL), (220, 0), (300, 0), (120, CELL)], fill=lerp_rgb(hex_rgb(palette["glass_hi"]), (255, 255, 255), 0.32))
    put_cell(7, 4, gs, rough=0.10, metal=0.35)

    # Row 5: Environment Architecture
    bfb = make_gradient(CELL, CELL, hex_rgb(palette["bldg_b_hi"]), hex_rgb(palette["bldg_b_lo"]), 3.5, 50)
    bfbd = ImageDraw.Draw(bfb)
    win_em_b = Image.new("RGB", (128, 128), (0, 0, 0))
    webd = ImageDraw.Draw(win_em_b)
    for wy in range(44, CELL - 24, 110):
        bfbd.rectangle([0, wy - 14, CELL, wy - 4], fill=scale_rgb(hex_rgb(palette["bldg_b_lo"]), 0.85))
        for wx in range(28, CELL - 20, 120):
            lit = rng.random() < (0.50 if is_hero_a else 0.28)
            wc = hex_rgb(palette["win_lit"]) if lit else hex_rgb(palette["win_dark"])
            bfbd.rectangle([wx, wy, wx + 84, wy + 68], fill=wc, outline=scale_rgb(hex_rgb(palette["bldg_b_lo"]), 0.72), width=4)
            if lit:
                webd.rectangle(
                    [int(wx * 0.25), int(wy * 0.25), int((wx + 84) * 0.25), int((wy + 68) * 0.25)],
                    fill=scale_rgb(wc, 0.80 if is_hero_a else 0.35),
                )
    put_cell(4, 5, bfb, rough=0.86, metal=0.02)
    # Paint per-pixel glossy glass windows & masonry ledge AO inside building_facade_b!
    bfb_orm = Image.new("RGB", (128, 128), (255, 220, 5))  # matte brick/concrete rough=0.86
    bfbod = ImageDraw.Draw(bfb_orm)
    for wy in range(44, CELL - 24, 110):
        bfbod.rectangle([0, int((wy - 14) * 0.25), 127, int((wy - 4) * 0.25)], fill=(190, 228, 4))
        for wx in range(28, CELL - 20, 120):
            bx0, by0, bx1, by1 = int(wx * 0.25), int(wy * 0.25), int((wx + 84) * 0.25), int((wy + 68) * 0.25)
            bfbod.rectangle([bx0 - 1, by0 - 1, bx1 + 1, by1 + 1], fill=(165, 224, 4))
            bfbod.rectangle([bx0, by0, bx1, by1], fill=(240, 44, 96))  # glossy glass rough=0.17, metal=0.38
    orm.paste(bfb_orm, (int(4 * CELL * ORM_SCALE), int(5 * CELL * ORM_SCALE)))
    emissive.paste(win_em_b, (int(4 * CELL * ORM_SCALE), int(5 * CELL * ORM_SCALE)))

    tw = make_gradient(CELL, CELL, hex_rgb(palette["tunnel_hi"]), hex_rgb(palette["tunnel_lo"]), 4.0, 51)
    twd = ImageDraw.Draw(tw)
    for y in range(64, CELL, 64):
        twd.line([(0, y), (CELL, y)], fill=scale_rgb(hex_rgb(palette["tunnel_lo"]), 0.82), width=3)
    for x in range(128, CELL, 128):
        twd.line([(x, 0), (x, CELL)], fill=scale_rgb(hex_rgb(palette["tunnel_lo"]), 0.86), width=3)
    put_cell(5, 5, tw, rough=0.88, metal=0.05)

    put_cell(6, 5, make_gradient(CELL, CELL, hex_rgb(palette["metal_dark_hi"]), hex_rgb(palette["metal_dark"]), 3.0, 52), rough=0.45, metal=0.72)

    bb = make_gradient(CELL, CELL, hex_rgb(palette["bb_hi"]), hex_rgb(palette["bb_lo"]))
    bbd = ImageDraw.Draw(bb)
    bbd.rectangle([18, 18, CELL - 19, CELL - 19], outline=hex_rgb(palette["bb_accent"]), width=16)
    for i in range(4):
        x0 = 40 + i * 105
        bbd.polygon([(x0, 390), (x0 + 55, 390), (x0 + 135, 120), (x0 + 80, 120)], fill=hex_rgb(palette["bb_accent"]) if i % 2 == 0 else (255, 255, 255))
    put_cell(7, 5, bb, rough=0.40, metal=0.10, em_rgb=scale_rgb(hex_rgb(palette["bb_accent"]), 0.50 if is_hero_a else 0.14))

    # Row 6: Nature & Street Props
    put_cell(4, 6, make_gradient(CELL, CELL, hex_rgb(palette["leaf_a_hi"]), hex_rgb(palette["leaf_a_lo"]), 5.0, 60), rough=0.82, metal=0.0)
    put_cell(5, 6, make_gradient(CELL, CELL, hex_rgb(palette["leaf_b_hi"]), hex_rgb(palette["leaf_b_lo"]), 5.0, 61), rough=0.80, metal=0.0)
    bw = make_gradient(CELL, CELL, hex_rgb(palette["wood_hi"]), hex_rgb(palette["wood_lo"]), 3.0, 62)
    bwd = ImageDraw.Draw(bw)
    for x in range(36, CELL, 64):
        bwd.line([(x, 0), (x, CELL)], fill=scale_rgb(hex_rgb(palette["wood_lo"]), 0.78), width=6)
    put_cell(6, 6, bw, rough=0.84, metal=0.0)
    ps = make_gradient(CELL, CELL, hex_rgb("#5A4232"), hex_rgb("#3C2B20"), 7.0, 63)
    put_cell(7, 6, ps, rough=0.95, metal=0.0)

    # Row 7: Utility & Accents
    lg_c = hex_rgb(palette["lamp_glow"])
    put_cell(4, 7, make_radial(CELL, CELL, (255, 255, 255), lg_c), rough=0.12, metal=0.0, em_rgb=lg_c)
    put_cell(5, 7, make_gradient(CELL, CELL, hex_rgb(palette["grass_hi"]), hex_rgb(palette["grass_lo"]), 6.0, 71), rough=0.90, metal=0.0)
    twi = make_gradient(CELL, CELL, hex_rgb(palette["train_glass"]), scale_rgb(hex_rgb(palette["train_glass"]), 0.65))
    twid = ImageDraw.Draw(twi)
    twid.polygon([(20, CELL), (180, 0), (260, 0), (100, CELL)], fill=lerp_rgb(hex_rgb(palette["train_glass"]), (255, 255, 255), 0.20))
    twid.rectangle([0, 0, CELL - 1, CELL - 1], outline=hex_rgb(palette["metal_dark"]), width=16)
    put_cell(6, 7, twi, rough=0.12, metal=0.45)

    bba = make_gradient(CELL, CELL, hex_rgb(palette["bb_alt_hi"]), hex_rgb(palette["bb_alt_lo"]))
    bbad = ImageDraw.Draw(bba)
    bbad.rectangle([20, 20, CELL - 21, CELL - 21], outline=(255, 255, 255), width=12)
    bbad.ellipse([116, 116, CELL - 116, CELL - 116], fill=hex_rgb(palette["bb_accent"]), outline=(255, 255, 255), width=12)
    put_cell(7, 7, bba, rough=0.40, metal=0.10, em_rgb=scale_rgb(hex_rgb(palette["bb_accent"]), 0.40 if is_hero_a else 0.10))

    return img, orm, emissive


TEMPLATE_PALETTE = {
    "road_base": "#3B4252",
    "road_alt": "#2E3440",
    "road_wear": "#505A6E",
    "curb_a": "#E5E9F0",
    "curb_b": "#D94F3D",
    "line_main": "#F8FAFC",
    "line_edge": "#F5B82E",
    "jp_bg_hi": "#1D4ED8",
    "jp_bg_lo": "#0F1E3E",
    "jp_glow": "#38F2FF",
    "haz_stripe_a": "#FBBF24",
    "haz_stripe_b": "#1F2937",
    "concrete_hi": "#CBD5E1",
    "concrete_lo": "#94A3B8",
    "barrier_a": "#EF4444",
    "barrier_b": "#F8FAFC",
    "train_hi": "#2E86AB",
    "train_lo": "#1D5A77",
    "train_stripe": "#F6AE2D",
    "train_stripe_b": "#F8FAFC",
    "train_glass": "#27374D",
    "train_headlight": "#FFF3B0",
    "train_roof_hi": "#8D99AE",
    "train_roof_lo": "#5C677D",
    "metal_dark_hi": "#5A6577",
    "metal_dark": "#2F3640",
    "bldg_a_hi": "#E8DCCB",
    "bldg_a_lo": "#C3B39D",
    "bldg_b_hi": "#D98A6C",
    "bldg_b_lo": "#A65F46",
    "win_lit": "#FFE08A",
    "win_dark": "#4B6584",
    "chr_primary_hi": "#3B82F6",
    "chr_primary_lo": "#1D4ED8",
    "chr_secondary_hi": "#F8FAFC",
    "chr_secondary_lo": "#CBD5E1",
    "chr_accent_hi": "#FF7849",
    "chr_accent_lo": "#D9481F",
    "chr_skin_dark_hi": "#475569",
    "chr_skin_dark_lo": "#1E293B",
    "chr_skin_hi": "#F3C6A5",
    "chr_skin_lo": "#D49B72",
    "chr_visor_hi": "#38BDF8",
    "chr_visor_lo": "#0369A1",
    "chr_trim_hi": "#334155",
    "chr_trim_lo": "#0F172A",
    "chr_glow": "#38F2FF",
    "hazard_orange_hi": "#FB923C",
    "hazard_orange_lo": "#EA580C",
    "hazard_red_hi": "#F87171",
    "hazard_red_lo": "#B91C1C",
    "coin_hi": "#FFE156",
    "coin_lo": "#D98A00",
    "jetpack_hi": "#4ADE80",
    "jetpack_lo": "#15803D",
    "mult_hi": "#C084FC",
    "mult_lo": "#7E22CE",
    "glass_hi": "#BAE6FD",
    "glass_lo": "#38BDF8",
    "tunnel_hi": "#9EA7B3",
    "tunnel_lo": "#5C6470",
    "bb_hi": "#1E3A8A",
    "bb_lo": "#0F172A",
    "bb_alt_hi": "#EA580C",
    "bb_alt_lo": "#9A3412",
    "bb_accent": "#FACC15",
    "leaf_a_hi": "#4CAF50",
    "leaf_a_lo": "#2E7D32",
    "leaf_b_hi": "#8BC34A",
    "leaf_b_lo": "#558B2F",
    "wood_hi": "#9E6B43",
    "wood_lo": "#6E472B",
    "lamp_glow": "#FFF0B3",
    "grass_hi": "#68B968",
    "grass_lo": "#3E8E41",
}

HERO_A_PALETTE = {
    **TEMPLATE_PALETTE,
    "road_base": "#1E1B33",
    "road_alt": "#131126",
    "road_wear": "#2D274D",
    "curb_a": "#00F0FF",
    "curb_b": "#1B1730",
    "line_main": "#7CF7FF",
    "line_edge": "#FF2E97",
    "jp_bg_hi": "#581C87",
    "jp_bg_lo": "#1E1036",
    "jp_glow": "#FF2E97",
    "haz_stripe_a": "#FF2E97",
    "haz_stripe_b": "#120F24",
    "concrete_hi": "#393556",
    "concrete_lo": "#221F38",
    "barrier_a": "#FF2E97",
    "barrier_b": "#1F1B3A",
    "train_hi": "#2E2952",
    "train_lo": "#1A1733",
    "train_stripe": "#00F0FF",
    "train_stripe_b": "#FF2E97",
    "train_headlight": "#7CF7FF",
    "bldg_a_hi": "#272347",
    "bldg_a_lo": "#161329",
    "bldg_b_hi": "#351F4B",
    "bldg_b_lo": "#1C102B",
    "win_lit": "#00F0FF",
    "win_dark": "#1A1833",
    # Hero A character: sleek slate-indigo/magenta/cyan cyber ninja-runner!
    "chr_primary_hi": "#3A3566",
    "chr_primary_lo": "#1E1B3B",
    "chr_secondary_hi": "#FF2E97",
    "chr_secondary_lo": "#A6115F",
    "chr_accent_hi": "#00F0FF",
    "chr_accent_lo": "#0099B8",
    "chr_skin_dark_hi": "#1D1B2E",
    "chr_skin_dark_lo": "#0A0914",
    "chr_skin_hi": "#3B3759",
    "chr_skin_lo": "#1E1B33",
    "chr_visor_hi": "#FF2E97",
    "chr_visor_lo": "#8A0B52",
    "chr_trim_hi": "#24213B",
    "chr_trim_lo": "#0B0917",
    "chr_glow": "#00F0FF",
    "coin_hi": "#7CF7FF",
    "coin_lo": "#00A3C4",
    "jetpack_hi": "#FF2E97",
    "jetpack_lo": "#9D174D",
    "mult_hi": "#FACC15",
    "mult_lo": "#CA8A04",
    "bb_hi": "#240B36",
    "bb_lo": "#090414",
    "bb_alt_hi": "#0E2D4C",
    "bb_alt_lo": "#061426",
    "bb_accent": "#FF2E97",
    "leaf_a_hi": "#2BD9A8",
    "leaf_a_lo": "#0F7A6A",
    "leaf_b_hi": "#7C3AED",
    "leaf_b_lo": "#4C1D95",
    "lamp_glow": "#00F0FF",
    "grass_hi": "#1E4E5F",
    "grass_lo": "#102D3A",
}


def main() -> None:
    uv_map = build_uv_map()
    (TEX_DIR / "atlas_uv_map.json").write_text(json.dumps(uv_map, indent=2), encoding="utf-8")

    # Template atlas (save crisp 256-color quantized? No, keep truecolor PNG or check size!)
    albedo, orm, emissive = draw_atlas(TEMPLATE_PALETTE, is_hero_a=False)
    albedo.save(TEX_DIR / "atlas_template.png", optimize=True)
    orm.save(TEX_DIR / "atlas_template_orm.png", optimize=True)
    emissive.save(TEX_DIR / "atlas_template_emissive.png", optimize=True)
    orm_to_unity_ms(orm).save(TEX_DIR / "atlas_template_ms.png", optimize=True)
    orm.split()[0].save(TEX_DIR / "atlas_template_ao.png", optimize=True)
    make_normal_height_atlas(is_hero_a=False).save(TEX_DIR / "atlas_template_normal.png", optimize=True)

    a_albedo, a_orm, a_emissive = draw_atlas(HERO_A_PALETTE, is_hero_a=True)
    a_albedo.save(TEX_DIR / "atlas_hero_a.png", optimize=True)
    a_emissive.save(TEX_DIR / "atlas_hero_a_emissive.png", optimize=True)
    a_orm.save(TEX_DIR / "atlas_hero_a_orm.png", optimize=True)
    orm_to_unity_ms(a_orm).save(TEX_DIR / "atlas_hero_a_ms.png", optimize=True)
    a_orm.split()[0].save(TEX_DIR / "atlas_hero_a_ao.png", optimize=True)
    make_normal_height_atlas(is_hero_a=True).save(TEX_DIR / "atlas_hero_a_normal.png", optimize=True)

    for fn in sorted(TEX_DIR.iterdir()):
        print(f"  {fn.name}: {fn.stat().st_size / 1024:.1f} KB")
    print("Atlas generation complete.")


if __name__ == "__main__":
    main()
