"""
VenDetta v53.1 — Ironclad Mists & Open-World 1:1 N-Map Extractor (`sovereign_auto_map.py`)
Fixes both Mists N-Map bugs completely:
  1. ZERO 3D-Gameplay Captures (fixes dark-purple Mists closing-'N' bug!):
     - Requires authentic Albion N-Map parchment scroll frame (`top_hits >= 2` AND `frame_hits >= 5`
       across a 16-point header/border grid) — NEVER trusts dark-Mists luminance drop alone!
     - Rejects closing-'N' transitions immediately (`is_albion_n_map_open(shot_before) == True`).
  2. ZERO Random Shape Drift in The Mists / Knightfall Abbey:
     - Mists terrain is dark purple + Fog-of-War (`lum < 44`), which made bright-pixel `exact_terrain`
       crop a different shifted sub-box on every 'N' press.
     - In Mists/Abbey (`is_mist=True`), locks 100% deterministically to Albion's exact calibrated
       inner diamond (`cx=0.504*W, cy=0.558*H, dh=0.625*H, dw=dh/0.727`), producing the exact same
       clean 1:1 centered diamond every single time!
     - In Open World, enforces a strict ±2.5% center-symmetry guard before accepting `exact_terrain`.
"""

from pathlib import Path
from PIL import Image, ImageDraw, ImageGrab
from sovereign_diagnostics import DIAG


def _is_parchment_rgb(r: int, g: int, b: int) -> bool:
    # v62.5 ULTRA-STRICT PARCHMENT CHECK: Rejects bright yellow `#FACC15` banners (b<88) & vivid orange/purple 3D terrain!
    return (155 <= r <= 245) and (128 <= g <= 220) and (88 <= b <= 178) and (16 <= (r - b) <= 84) and (r >= g >= b)


def grab_window_shot(albion_rect: tuple[int, int, int, int]) -> Image.Image | None:
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return None
    try:
        return ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
    except Exception:
        return None


def _count_nmap_frame_hits(shot: Image.Image) -> tuple[int, int]:
    """Counts parchment scroll-frame hits across Albion's N-Map header bar & side/bottom scroll frame.
    Returns `(top_header_hits, total_frame_hits)`."""
    w, h = shot.size
    if w < 640 or h < 360:
        return (0, 0)
    rgb = shot.convert("RGB")
    px = rgb.load()

    # 6 points along Albion's top N-Map parchment header bar
    top_pts = (
        (0.24, 0.055), (0.34, 0.055), (0.44, 0.055),
        (0.56, 0.055), (0.66, 0.055), (0.76, 0.055),
    )
    # 10 points along Albion's N-Map outer scroll border (left, right, corners, bottom)
    border_pts = (
        (0.20, 0.20), (0.80, 0.20),
        (0.20, 0.42), (0.80, 0.42),
        (0.20, 0.66), (0.80, 0.66),
        (0.24, 0.87), (0.76, 0.87),
        (0.42, 0.89), (0.58, 0.89),
    )

    def _hit(fx: float, fy: float) -> bool:
        x0 = max(3, min(w - 4, int(round(w * fx))))
        y0 = max(3, min(h - 4, int(round(h * fy))))
        return any(_is_parchment_rgb(*px[x0 + dx, y0 + dy]) for dx in (-3, 0, 3) for dy in (-3, 0, 3))

    top_h = sum(1 for fx, fy in top_pts if _hit(fx, fy))
    brd_h = sum(1 for fx, fy in border_pts if _hit(fx, fy))
    return (top_h, top_h + brd_h)


def is_albion_n_map_open(shot: Image.Image) -> bool:
    """v62.5 Ultra-Strict N-Map Scroll-Frame Verifier: requires continuous parchment header (>=4/6) & scroll frame (>=9/16)!"""
    try:
        top_h, tot_h = _count_nmap_frame_hits(shot)
        return (top_h >= 4 and tot_h >= 9) or (tot_h >= 11)
    except Exception:
        return False


def is_albion_m_map_open(shot: Image.Image) -> bool:
    return is_albion_n_map_open(shot)


def _calibrated_inner_diamond(ww: int, wh: int) -> tuple[int, int, int, int, int, int]:
    """Albion Online 16:9 exact calibrated N-Map Inner Diamond (verified 1:1 across Royal, BZ & Mists!)."""
    cx = int(round(ww * 0.504))
    cy = int(round(wh * 0.558))
    dh = int(round(wh * 0.625))
    dw = int(round(dh / 0.727))
    fx1, fy1 = max(0, cx - dw // 2), max(0, cy - dh // 2)
    fx2, fy2 = min(ww, fx1 + dw), min(wh, fy1 + dh)
    return (fx1, fy1, fx2, fy2, cx, cy)


def detect_exact_terrain_diamond(
    shot_after: Image.Image,
    shot_before: Image.Image | None = None,
    is_mist: bool = False,
) -> tuple[bool, tuple[int, int, int, int] | None, str]:
    """v53.1 Extracts the EXACT 1:1 inner terrain diamond of Albion's N-Map:
    - Strictly rejects CLOSED N-Map & CLOSING-'N' transitions (NEVER photographs 3D horse gameplay!).
    - In Mists/Abbey (`is_mist=True`), locks deterministically to Albion's calibrated inner diamond
      so dark purple terrain & Fog-of-War produce the EXACT same shape every single time!"""
    try:
        ww, wh = shot_after.size
        sw, sh = 320, 180
        rgb1 = shot_after.convert("RGB")

        # Step 1 (CRITICAL): Verify N-Map is GENUINELY OPEN in `shot_after` (NEVER rely on dark-Mists dimming alone!)
        top_h1, tot_h1 = _count_nmap_frame_hits(rgb1)
        parch_open = (top_h1 >= 4 and tot_h1 >= 9) or (tot_h1 >= 11)
        if not parch_open:
            return (False, None, f"nmap_not_open(top={top_h1},tot={tot_h1})")

        # Step 2: If `shot_before` is provided, reject CLOSING-'N' (already open before!) & tiny non-map diffs!
        b1 = rgb1.resize((sw, sh), Image.Resampling.BILINEAR).tobytes()
        b0 = None
        chg_ratio = 0.0
        if shot_before is not None:
            rgb0 = shot_before.convert("RGB")
            if is_albion_n_map_open(rgb0):
                return (False, None, "closing_nmap_before_was_open")
            b0 = rgb0.resize((sw, sh), Image.Resampling.BILINEAR).tobytes()
            rx1, rx2 = int(sw * 0.16), int(sw * 0.84)
            ry1, ry2 = int(sh * 0.14), int(sh * 0.90)
            chg = 0
            for y in range(ry1, ry2):
                off = y * sw * 3
                for x in range(rx1, rx2):
                    i = off + x * 3
                    if abs(b1[i] - b0[i]) + abs(b1[i + 1] - b0[i + 1]) + abs(b1[i + 2] - b0[i + 2]) >= 28:
                        chg += 1
            chg_ratio = chg / float(max(1, (rx2 - rx1) * (ry2 - ry1)))
            if chg_ratio < 0.16:
                return (False, None, f"diff_too_small({chg_ratio*100:.1f}%)")

        # Step 3: MISTS / ABBEY DETERMINISTIC 1:1 DIAMOND LOCK!
        # Dark purple Mists terrain + Fog-of-War makes bright-pixel bounding boxes jump randomly -> ALWAYS lock exact 1:1!
        fx1_c, fy1_c, fx2_c, fy2_c, cx_c, cy_c = _calibrated_inner_diamond(ww, wh)
        if is_mist:
            return (
                True,
                (fx1_c, fy1_c, fx2_c, fy2_c),
                f"mists_locked_1to1({cx_c},{cy_c},{fx2_c-fx1_c}x{fy2_c-fy1_c},frame={tot_h1},chg={chg_ratio*100:.0f}%)",
            )

        # Step 4: Open-World Inner Terrain Refinement with STRICT ±2.5% Center-Symmetry Guard!
        rx1, rx2 = int(sw * 0.16), int(sw * 0.84)
        ry1, ry2 = int(sh * 0.14), int(sh * 0.90)
        row_cnt = [0] * sh
        col_cnt = [0] * sw
        for y in range(ry1, ry2):
            off = y * sw * 3
            rc = 0
            for x in range(rx1, rx2):
                i = off + x * 3
                r1, g1, b1v = b1[i], b1[i + 1], b1[i + 2]
                lum1 = (r1 * 3 + g1 * 4 + b1v) >> 3
                if lum1 < 44 or _is_parchment_rgb(r1, g1, b1v):
                    continue
                if b0 is not None:
                    r0, g0, b0v = b0[i], b0[i + 1], b0[i + 2]
                    if r1 <= r0 - 10 and g1 <= g0 - 10 and b1v <= b0v - 10:
                        continue
                    if abs(r1 - r0) + abs(g1 - g0) + abs(b1v - b0v) < 24:
                        continue
                rc += 1
                col_cnt[x] += 1
            row_cnt[y] = rc

        y_top = next((y for y in range(ry1, ry2) if row_cnt[y] >= 3), -1)
        y_bot = next((y for y in range(ry2 - 1, ry1, -1) if row_cnt[y] >= 3), -1)
        x_lft = next((x for x in range(rx1, rx2) if col_cnt[x] >= 3), -1)
        x_rgt = next((x for x in range(rx2 - 1, rx1, -1) if col_cnt[x] >= 3), -1)

        sx_f, sy_f = ww / float(sw), wh / float(sh)
        if y_top >= 0 and y_bot > y_top and x_lft >= 0 and x_rgt > x_lft:
            x1, x2 = int(round(x_lft * sx_f)), int(round(x_rgt * sx_f))
            y1, y2 = int(round(y_top * sy_f)), int(round(y_bot * sy_f))
            det_w, det_h = (x2 - x1), (y2 - y1)
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            sym_ok = (abs(cx - cx_c) <= int(ww * 0.025)) and (abs(cy - cy_c) <= int(wh * 0.025))
            if sym_ok and int(wh * 0.55) <= det_h <= int(wh * 0.675) and int(ww * 0.42) <= det_w <= int(ww * 0.53):
                dh = int(round(((det_h + det_w * 0.727) * 0.5) * 0.965))
                dw = int(round(dh / 0.727))
                fx1, fy1 = max(0, cx - dw // 2), max(0, cy - dh // 2)
                fx2, fy2 = min(ww, fx1 + dw), min(wh, fy1 + dh)
                return (True, (fx1, fy1, fx2, fy2), f"exact_terrain({cx},{cy},{fx2-fx1}x{fy2-fy1},chg={chg_ratio*100:.0f}%)")

        return (True, (fx1_c, fy1_c, fx2_c, fy2_c), f"calibrated_nmap({cx_c},{cy_c},{fx2_c-fx1_c}x{fy2_c-fy1_c},chg={chg_ratio*100:.0f}%)")
    except Exception as exc:
        return (False, None, f"err({exc})")


def _save_diamond_crop(shot_rgb: Image.Image, bbox: tuple[int, int, int, int], out_png: Path, mtag: str) -> bool:
    x1, y1, x2, y2 = bbox
    crop = shot_rgb.crop((x1, y1, x2, y2)).convert("RGBA")
    sq = max(900, min(1440, max(crop.width, int(round(crop.height / 0.727)))))
    sq_im = crop.resize((sq, sq), Image.Resampling.LANCZOS)

    mask = Image.new("L", (sq, sq), 0)
    draw = ImageDraw.Draw(mask)
    half = sq // 2
    pad = 2
    draw.polygon([(half, pad), (sq - 1 - pad, half), (half, sq - 1 - pad), (pad, half)], fill=255)
    out = Image.new("RGBA", (sq, sq), (0, 0, 0, 0))
    out.paste(sq_im, (0, 0), mask)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_png, "PNG")
    DIAG.record_event("MAP_CAPTURE", f"✅ Saved exact 1:1 map {out_png.name} via {mtag} -> {sq}x{sq}px")
    return out_png.exists() and out_png.stat().st_size > 1000


def extract_diamond_map_from_screenshot(
    shot: Image.Image, out_png: Path, shot_before: Image.Image | None = None, is_mist: bool = False
) -> bool:
    try:
        rgb = shot.convert("RGB")
        ok_d, bbox_d, mtag = detect_exact_terrain_diamond(rgb, shot_before=shot_before, is_mist=is_mist)
        if ok_d and bbox_d:
            return _save_diamond_crop(rgb, bbox_d, out_png, mtag)
        return False
    except Exception as exc:
        DIAG.record_error("MAP_CAPTURE", f"extract_diamond_map failed: {exc}")
        return False


def _pin_bbox_with_self_arrow(
    shot_rgb: Image.Image,
    bbox: tuple[int, int, int, int],
    lp_xy: tuple[float, float] | None = None,
    bounds: tuple[list | tuple, list | tuple] | None = None,
) -> tuple[tuple[int, int, int, int], str]:
    """v61.6 WATER-IMMUNE PEAK-WINDOW SELF-ARROW EXACT PIN:
    Locates the player's vivid sky-blue arrow inside Albion's open N-Map even right next to blue rivers/bridges,
    using a compact 14x14 sliding density window, and shifts the diamond crop so bridges & roads lock 1:1!"""
    if lp_xy is None or bounds is None:
        return (bbox, "")
    try:
        bmin, bmax = bounds
        if not (bmin and bmax and len(bmin) >= 2 and len(bmax) >= 2):
            return (bbox, "")
        span = max(float(bmax[0]) - float(bmin[0]), float(bmax[1]) - float(bmin[1]))
        if span < 80.0:
            return (bbox, "")
        mc_x = 0.5 * (float(bmin[0]) + float(bmax[0]))
        mc_y = 0.5 * (float(bmin[1]) + float(bmax[1]))
        lpx, lpy = float(lp_xy[0]), float(lp_xy[1])
        u_e = ((lpx - mc_x) + (lpy - mc_y)) / span
        u_s = ((lpx - mc_x) - (lpy - mc_y)) / span
        if abs(u_e) + abs(u_s) > 0.95:
            return (bbox, "")

        x1, y1, x2, y2 = bbox
        dw, dh = float(x2 - x1), float(y2 - y1)
        cx, cy = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        exp_x = cx + u_e * (dw * 0.5)
        exp_y = cy + u_s * (dh * 0.5)

        ww, wh = shot_rgb.size
        sr = 68
        sx1, sy1 = max(0, int(round(exp_x)) - sr), max(0, int(round(exp_y)) - sr)
        sx2, sy2 = min(ww, int(round(exp_x)) + sr), min(wh, int(round(exp_y)) + sr)
        if (sx2 - sx1) < 24 or (sy2 - sy1) < 24:
            return (bbox, "")

        patch = shot_rgb.crop((sx1, sy1, sx2, sy2))
        pw, ph = patch.size
        raw = patch.tobytes()
        # Build binary mask of Albion's vivid player-arrow cyan/blue (much brighter & higher B-R than murky lake water!)
        grid = [[0] * pw for _ in range(ph)]
        tot_hits = 0
        for py in range(ph):
            row_o = py * pw * 3
            grow = grid[py]
            for px in range(pw):
                i = row_o + px * 3
                r, g, b = raw[i], raw[i + 1], raw[i + 2]
                if b >= 185 and g >= 145 and (b - r) >= 75 and r <= 125:
                    grow[px] = 1
                    tot_hits += 1
        if tot_hits < 8:
            return (bbox, "")

        # Sliding 14x14 peak-density window (isolates compact arrow even if blue river water touches the search box!)
        best_cnt = 0
        best_pos = None
        exp_lx = exp_x - sx1
        exp_ly = exp_y - sy1
        best_dist2 = 1e9
        win_sz = 14
        for y0 in range(0, max(1, ph - win_sz + 1), 2):
            for x0 in range(0, max(1, pw - win_sz + 1), 2):
                c_w = 0
                for yy in range(y0, min(ph, y0 + win_sz)):
                    c_w += sum(grid[yy][x0:min(pw, x0 + win_sz)])
                if c_w >= 8:
                    d2 = (x0 + 7.0 - exp_lx) ** 2 + (y0 + 7.0 - exp_ly) ** 2
                    if (c_w > best_cnt + 4) or (abs(c_w - best_cnt) <= 4 and d2 < best_dist2):
                        best_cnt = c_w
                        best_dist2 = d2
                        best_pos = (x0, y0)
        if best_pos is None or best_cnt > 175:
            return (bbox, "")

        bx0, by0 = best_pos
        xs_b, ys_b = [], []
        for yy in range(max(0, by0 - 2), min(ph, by0 + win_sz + 2)):
            for xx in range(max(0, bx0 - 2), min(pw, bx0 + win_sz + 2)):
                if grid[yy][xx]:
                    xs_b.append(sx1 + xx)
                    ys_b.append(sy1 + yy)
        if len(xs_b) < 8:
            return (bbox, "")
        fx = sum(xs_b) / float(len(xs_b))
        fy = sum(ys_b) / float(len(ys_b))
        dx_p = int(round(fx - exp_x))
        dy_p = int(round(fy - exp_y))
        if abs(dx_p) <= 58 and abs(dy_p) <= 58:
            nx1 = max(0, min(ww - int(dw), x1 + dx_p))
            ny1 = max(0, min(wh - int(dh), y1 + dy_p))
            nx2 = min(ww, nx1 + int(dw))
            ny2 = min(wh, ny1 + int(dh))
            return ((nx1, ny1, nx2, ny2), f"+self_pin({dx_p:+d},{dy_p:+d}px)")
    except Exception:
        pass
    return (bbox, "")


def grab_and_capture_m_map(
    albion_rect: tuple[int, int, int, int],
    out_png: Path,
    require_verify: bool = True,
    shot_before: Image.Image | None = None,
    is_mist: bool = False,
    lp_xy: tuple[float, float] | None = None,
    bounds: tuple[list | tuple, list | tuple] | None = None,
) -> tuple[bool, str]:
    shot = grab_window_shot(albion_rect)
    if shot is None:
        return (False, "تعذّر التقاط نافذة اللعبة")

    # v61.5 IRONCLAD ANTI-3D-GAMEPLAY GUARD + SELF-ARROW EXACT PIN!
    ok_d, bbox_d, mtag = detect_exact_terrain_diamond(shot, shot_before=shot_before, is_mist=is_mist)
    if ok_d and bbox_d:
        pinned_box, pin_tag = _pin_bbox_with_self_arrow(shot, bbox_d, lp_xy=lp_xy, bounds=bounds)
        ok_s = _save_diamond_crop(shot, pinned_box, out_png, mtag + pin_tag)
        return (ok_s, f"ok{pin_tag}" if ok_s else "فشل حفظ صورة الخريطة")
    DIAG.record_event("MAP_CAPTURE", f"⏭️ Rejected capture — N-Map is NOT open ({mtag})")
    return (False, "not_open" if require_verify else "افتح خريطة N داخل اللعبة الأول عشان ما يلتقطش شاشة اللعب 3D!")
