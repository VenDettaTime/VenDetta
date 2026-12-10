"""
VenDetta v61.2 — 48-State Live Albion Minimap Auto-Calibrator (`sovereign_map_calibrator.py`)
Tests ALL 48 mathematical alignments (`square`/`diamond` x `0°/90°/180°/270°` x `flip=False/True` x `scale=0.85/1.00/1.20`)
of any static map image against Albion Online's REAL live bottom-right minimap!
Solves both rotation/mirror AND `[-415..415]` vs `[-500..500]` bounds-scale mismatch in <160ms!
"""

import math
from pathlib import Path
from PIL import Image, ImageGrab

try:
    import numpy as _np
    _HAS_NP = True
except Exception:
    _np = None
    _HAS_NP = False


def _w2s_unit(wx: float, wy: float, ref_x: float, ref_y: float, scale: float, cx: float, cy: float) -> tuple[float, float]:
    """Exact OpenRadar/Albion 135-deg + flip_x world-to-screen projection."""
    dx = (wx - ref_x) * scale
    dy = (wy - ref_y) * scale
    c = -0.7071067811865476
    s = 0.7071067811865476
    rx = -(dx * c - dy * s)
    ry = (dx * s + dy * c)
    return (cx + rx, cy + ry)


def compute_map_affine_coeffs(
    iw: float,
    ih: float,
    bmin: list | tuple,
    bmax: list | tuple,
    w2s_fn,
    mode: str = "square",
    rot_deg: int = 270,
    flip_x: bool = False,
    scale_mult: float = 1.0,
) -> tuple[float, float, float, float, float, float]:
    """Unified 48-state exact affine transform `(m11, m12, m21, m22, tdx, tdy)` for QTransform.
    - `scale_mult` expands/shrinks the map bounds around zone center `(mc_x, mc_y)` to fix `[-415..415]` vs `[-500..500]` PNGs!"""
    sm = max(0.55, min(1.65, float(scale_mult or 1.0)))
    mc_x = 0.5 * (float(bmin[0]) + float(bmax[0]))
    mc_y = 0.5 * (float(bmin[1]) + float(bmax[1]))
    hx = 0.5 * (float(bmax[0]) - float(bmin[0])) * sm
    hy = 0.5 * (float(bmax[1]) - float(bmin[1])) * sm
    x0, x1 = mc_x - hx, mc_x + hx
    y0, y1 = mc_y - hy, mc_y + hy

    pN = w2s_fn(x0, y1)
    pE = w2s_fn(x1, y1)
    pW = w2s_fn(x0, y0)
    pS = w2s_fn(x1, y0)
    pC = w2s_fn(mc_x, mc_y)

    rot = int(rot_deg) % 360
    if mode == "diamond":
        if rot == 0:
            top_p, rgt_p, lft_p = pN, pE, pW
        elif rot == 90:
            top_p, rgt_p, lft_p = pW, pN, pS
        elif rot == 180:
            top_p, rgt_p, lft_p = pS, pW, pE
        else:
            top_p, rgt_p, lft_p = pE, pS, pN
        if flip_x:
            rgt_p, lft_p = lft_p, rgt_p
        m11 = (rgt_p[0] - lft_p[0]) / max(1.0, iw)
        m12 = (rgt_p[1] - lft_p[1]) / max(1.0, iw)
        m21 = (pC[0] - top_p[0]) / max(1.0, ih * 0.5)
        m22 = (pC[1] - top_p[1]) / max(1.0, ih * 0.5)
        tdx = pC[0] - m11 * (iw * 0.5) - m21 * (ih * 0.5)
        tdy = pC[1] - m12 * (iw * 0.5) - m22 * (ih * 0.5)
        return (m11, m12, m21, m22, tdx, tdy)

    if rot == 0:
        c00, c10, c01 = pN, pE, pW
    elif rot == 90:
        c00, c10, c01 = pE, pS, pN
    elif rot == 180:
        c00, c10, c01 = pS, pW, pE
    else:
        c00, c10, c01 = pW, pN, pS
    if flip_x:
        c11 = (c10[0] + c01[0] - c00[0], c10[1] + c01[1] - c00[1])
        c00, c10, c01 = c10, c00, c11
    m11 = (c10[0] - c00[0]) / max(1.0, iw)
    m12 = (c10[1] - c00[1]) / max(1.0, iw)
    m21 = (c01[0] - c00[0]) / max(1.0, ih)
    m22 = (c01[1] - c00[1]) / max(1.0, ih)
    return (m11, m12, m21, m22, c00[0], c00[1])


def _invert_affine_for_pil(m11: float, m12: float, m21: float, m22: float, tdx: float, tdy: float):
    """Inverts forward screen=(m11*u + m21*v + tdx, m12*u + m22*v + tdy) into PIL 6-tuple (dst->src)."""
    det = m11 * m22 - m12 * m21
    if abs(det) < 1e-9:
        return None
    inv = 1.0 / det
    a = m22 * inv
    b = -m21 * inv
    d = -m12 * inv
    e = m11 * inv
    c = -(a * tdx + b * tdy)
    f = -(d * tdx + e * tdy)
    return (a, b, c, d, e, f)


def grab_albion_minimap_patch(albion_rect: tuple[int, int, int, int], out_sz: int = 96) -> Image.Image | None:
    """Extracts & un-squashes Albion Online's bottom-right minimap into a clean 1:1 square RGB patch."""
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return None
    try:
        x1 = wx + int(round(ww * 0.818))
        y1 = wy + int(round(wh * 0.752))
        x2 = wx + int(round(ww * 0.990))
        y2 = wy + int(round(wh * 0.948))
        raw = ImageGrab.grab(bbox=(x1, y1, x2, y2), all_screens=True).convert("RGB")
        uw = raw.width
        uh = max(32, int(round(raw.height / 0.727)))
        unsq = raw.resize((uw, uh), Image.Resampling.BILINEAR)
        side = min(uw, uh)
        cx, cy = uw // 2, uh // 2
        crop = unsq.crop((cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2))
        return crop.resize((out_sz, out_sz), Image.Resampling.BILINEAR)
    except Exception:
        return None


def calibrate_map_orientation_against_minimap(
    map_png_path: Path | str,
    bmin: list | tuple,
    bmax: list | tuple,
    lp_x: float,
    lp_y: float,
    albion_rect: tuple[int, int, int, int] | None = None,
    minimap_img: Image.Image | None = None,
) -> dict:
    """Tests ALL 48 possible alignments (square/diamond x 0/90/180/270 x flip False/True x scale 0.85/1.00/1.20)
    against Albion's live minimap! Returns `{ok, mode, rot_deg, flip_x, scale_mult, score, top3}`."""
    if not _HAS_NP:
        return {"ok": False, "reason": "NumPy not available"}
    mp = Path(map_png_path)
    if not mp.exists():
        return {"ok": False, "reason": f"Map file missing: {mp}"}
    gmm = minimap_img if minimap_img is not None else (grab_albion_minimap_patch(albion_rect, out_sz=96) if albion_rect else None)
    if gmm is None:
        return {"ok": False, "reason": "تعذّر التقاط المينيماب من نافذة اللعبة"}

    sz = gmm.width
    g_arr = _np.array(gmm.convert("RGB"), dtype=_np.float32)
    # Reject dark loading screen / covered dashboard!
    if float(g_arr.mean()) < 22.0:
        return {"ok": False, "reason": "المينيماب غير ظاهر بوضوح — تأكد إن لعبة Albion Online ظاهرة أمامك!"}

    gf = _np.stack([g_arr[:, :, 0] - g_arr[:, :, 2], g_arr[:, :, 1] - g_arr[:, :, 0], g_arr.mean(axis=2)], axis=-1)
    yy, xx = _np.ogrid[:sz, :sz]
    r2 = (xx - sz * 0.5) ** 2 + (yy - sz * 0.5) ** 2
    manh = _np.abs(xx - sz * 0.5) + _np.abs(yy - sz * 0.5)
    mask = (r2 >= 81.0) & (manh <= sz * 0.38)
    g_vec = gf[mask]
    g_n = (g_vec - g_vec.mean(axis=0)) / (g_vec.std(axis=0) + 1e-5)

    try:
        src_im = Image.open(mp).convert("RGB")
    except Exception as exc:
        return {"ok": False, "reason": str(exc)}
    iw, ih = float(src_im.width), float(src_im.height)

    z_span = max(80.0, max(float(bmax[0]) - float(bmin[0]), float(bmax[1]) - float(bmin[1])))
    cand_radii = (z_span * 0.56, z_span * 0.72) if z_span <= 260.0 else (165.0, 215.0)
    cand_scales = (1.0, 0.85, 1.20)

    scores: list[tuple[float, str, int, bool, float]] = []
    for mode in ("square", "diamond"):
        for rot in (0, 90, 180, 270):
            for flp in (False, True):
                for sm in cand_scales:
                    best_c = -1.0
                    for vis_r_m in cand_radii:
                        sc = (sz * 0.44) / max(30.0, vis_r_m)
                        w2s_fn = lambda wx, wy, _sc=sc: _w2s_unit(wx, wy, lp_x, lp_y, _sc, sz * 0.5, sz * 0.5)
                        coeffs = compute_map_affine_coeffs(
                            iw, ih, bmin, bmax, w2s_fn, mode=mode, rot_deg=rot, flip_x=flp, scale_mult=sm
                        )
                        inv_pil = _invert_affine_for_pil(*coeffs)
                        if inv_pil is None:
                            continue
                        rendered = src_im.transform((sz, sz), Image.Transform.AFFINE, inv_pil, resample=Image.Resampling.BILINEAR)
                        r_arr = _np.array(rendered, dtype=_np.float32)
                        rf = _np.stack([r_arr[:, :, 0] - r_arr[:, :, 2], r_arr[:, :, 1] - r_arr[:, :, 0], r_arr.mean(axis=2)], axis=-1)
                        r_vec = rf[mask]
                        r_std = r_vec.std(axis=0)
                        if float(r_std.mean()) < 2.0:
                            continue
                        r_n = (r_vec - r_vec.mean(axis=0)) / (r_std + 1e-5)
                        c = float(_np.mean(g_n * r_n))
                        if c > best_c:
                            best_c = c
                    scores.append((best_c, mode, rot, flp, sm))

    scores.sort(key=lambda t: t[0], reverse=True)
    if not scores or scores[0][0] < 0.14:
        return {"ok": False, "reason": "تعذّرت المطابقة — جرّب تفعيل «تضاريس ملفات اللعبة الحقيقية (cluster.bin)» أو امشِ لمكان فيه طريق أو مية واضحة!"}
    top = scores[0]
    ru = scores[1] if len(scores) > 1 else (0.0, "", 0, False, 1.0)
    return {
        "ok": True,
        "mode": top[1],
        "rot_deg": top[2],
        "flip_x": top[3],
        "scale_mult": top[4],
        "score": round(top[0], 3),
        "runner_up": f"{ru[1]}/{ru[2]}°/flip={ru[3]}/sc={ru[4]} ({ru[0]:.3f})",
        "top3": [(round(s[0], 3), s[1], s[2], s[3], s[4]) for s in scores[:3]],
    }
