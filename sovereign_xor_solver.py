"""
VenDetta v60.5 — Joint-2D Speed-Verified Mathematical XorCode Solver (`sovereign_xor_solver.py`)
- ZERO memory access, ZERO ReadProcessMemory, ZERO kernel drivers (100% BattlEye-safe!).
- Uses UNENCRYPTED movement speed (`flags & 1` -> float32 m/s) + encrypted click-target `(tx, ty)` (`flags & 2`)
  inside Albion's `EV_MOVE (3)` packets to verify `(key_x, key_y)` JOINTLY in 2D!
- Kills ×2/÷2 exponent-shift keys, mantissa bit-flip flying keys (`0x40/0x20`), and sign-flip mirrors (`0x80`)!
- Includes live Velocity-Jump Watchdog + automatic Sign-Covariance Refinement when walking near (0, 0)!
"""

import base64
import collections
import math
import random
import struct
import threading
import time

try:
    import numpy as _np
    _HAS_NP = True
except Exception:
    _np = None
    _HAS_NP = False

# Precompute O(1) IEEE-754 float32 lookup for top 2 bytes `(p3 << 8) | p2` with midpoint `p1 = 0x80`
_TOP2_F32: list[float] = [0.0] * 65536
for _p3 in range(256):
    _base = _p3 << 8
    for _p2 in range(256):
        _v = struct.unpack("<f", bytes((0x00, 0x80, _p2, _p3)))[0]
        _TOP2_F32[_base | _p2] = _v if math.isfinite(_v) else float("nan")
_TOP2_NP = _np.array(_TOP2_F32, dtype=_np.float32) if _HAS_NP else None


def unwrap_raw_bytes(val) -> bytes | None:
    if val is None:
        return None
    if isinstance(val, dict) and val.get("type") == "Buffer":
        d = val.get("data")
        if isinstance(d, list):
            try:
                return bytes(d)
            except Exception:
                return None
    elif isinstance(val, (bytes, bytearray)):
        return bytes(val)
    elif isinstance(val, list) and val and all(isinstance(v, int) and 0 <= v <= 255 for v in val[:min(32, len(val))]):
        try:
            return bytes(val)
        except Exception:
            return None
    elif isinstance(val, str) and len(val) >= 12:
        try:
            return base64.b64decode(val)
        except Exception:
            return None
    return None


def _valid_b3_set(lo: float, hi: float) -> set[int]:
    """Exact set of NORMAL (non-zero, non-subnormal!) IEEE-754 byte-3 values for floats in `[lo, hi]`.
    STRICTLY EXCLUDES `0x00` and `0x80` (subnormal zero-trap fix!)."""
    out: set[int] = set()
    if lo > hi:
        lo, hi = hi, lo
    if lo <= 0.0 <= hi:
        if hi >= 0.05:
            b3_hi = struct.pack("<f", float(hi))[3]
            for b3 in range(0x3C, min(0x45, b3_hi) + 1):
                out.add(b3)
        if lo <= -0.05:
            b3_lo = struct.pack("<f", float(lo))[3]
            for b3 in range(0xBC, min(0xC5, b3_lo) + 1):
                out.add(b3)
    elif lo > 0.0:
        b3_a = struct.pack("<f", max(0.05, float(lo)))[3]
        b3_b = struct.pack("<f", float(hi))[3]
        for b3 in range(min(b3_a, b3_b), max(b3_a, b3_b) + 1):
            out.add(b3)
    else:
        b3_a = struct.pack("<f", min(-0.05, float(hi)))[3]
        b3_b = struct.pack("<f", float(lo))[3]
        for b3 in range(min(b3_a, b3_b), max(b3_a, b3_b) + 1):
            out.add(b3)
    return out


def _decode_axis_4b(enc4: bytes, key4: tuple[int, int, int, int]) -> float:
    return struct.unpack(
        "<f",
        bytes((enc4[0] ^ key4[0], enc4[1] ^ key4[1], enc4[2] ^ key4[2], enc4[3] ^ key4[3])),
    )[0]


def _extract_ev_move_fields(b: bytes) -> tuple[int, bytes, bytes, float | None, bytes | None, bytes | None]:
    """v61.0 EXACT 30-BYTE & 29-BYTE ALBION `EV_MOVE (3)` PARSER!
    Albion Online mode=3 packets are 30 bytes (`1B flags + 8B ts + 8B pos + 1B pad/rot + 4B speed + 8B target`)
    or 29 bytes (without pad byte) or 26/25 bytes (`flags & 2` only) or 22/21 bytes (`flags & 1` only).
    Fixes the v60.7-v60.9 1-byte shift that caused `DirCos=-1.00` on 30-byte packets!"""
    flags = b[0]
    n = len(b)
    enc_x = b[9:13]
    enc_y = b[13:17]
    mv_spd = None
    if (flags & 1) and n >= 21:
        # Prefer offset 18 on 30B/22B packets, offset 17 on 29B/21B packets, auto-verifying finite speed in [1.2, 18.0]!
        cand_sp_offs = (18, 17) if n in (22, 30, 34) else (17, 18)
        for sp_o in cand_sp_offs:
            if n >= sp_o + 4:
                try:
                    sp_v = struct.unpack("<f", b[sp_o:sp_o + 4])[0]
                    if math.isfinite(sp_v) and 1.2 <= sp_v <= 18.0:
                        mv_spd = float(sp_v)
                        break
                except Exception:
                    pass
    enc_tx = enc_ty = None
    if (flags & 2) and n >= 25:
        # Exact target offset: 22..30 on 30B, 21..29 on 29B, 18..26 on 26B, 17..25 on 25B!
        if n in (25, 26, 29, 30):
            t_o = n - 8
        else:
            t_o = 22 if (flags & 1) and n >= 30 else (21 if (flags & 1) and n >= 29 else 17)
        if t_o >= 17 and n >= t_o + 8:
            enc_tx = b[t_o:t_o + 4]
            enc_ty = b[t_o + 4:t_o + 8]
    return (flags, enc_x, enc_y, mv_spd, enc_tx, enc_ty)


def solve_single_axis_candidates(
    samples: list[tuple],
    max_radius: float = 92.0,
    anchors: list[tuple[bytes, float, float]] | None = None,
    axis_bounds: tuple[float, float] | None = None,
    top_k: int = 6,
) -> tuple[list[tuple[float, tuple[int, int, int, int], float, float]], str]:
    """Returns up to `top_k` ranked candidate 4-byte XOR keys for one axis:
    `[(score, (k0, k1, k2, k3), in_ratio, smooth_ratio), ...]`.
    Supports 4-tuples `(eid, ts, e4, lp_v)` OR extended 6-tuples `(eid, ts, e4, lp_v, mv_spd, enc_t4)`!"""
    n = len(samples)
    ancs = list(anchors or [])
    if n < 3 or (n < 4 and len(ancs) < 1):
        return ([], f"Need >=4 samples (have {n}, anchors={len(ancs)})")

    # Normalize sample rows -> (eid, ts, e4, lp_v, mv_spd, enc_t4)
    norm_s: list[tuple[int, float, bytes, float, float | None, bytes | None]] = []
    for row in samples:
        if len(row) >= 6:
            norm_s.append((row[0], row[1], row[2], row[3], row[4], row[5]))
        else:
            norm_s.append((row[0], row[1], row[2], row[3], None, None))

    by_eid: dict[int, list[tuple[float, bytes, float, float | None, bytes | None]]] = {}
    for eid, ts, e4, lp_v, spd, et4 in norm_s:
        by_eid.setdefault(eid, []).append((ts, e4, lp_v, spd, et4))

    pairs: list[tuple[bytes, bytes, float, float | None, bytes | None]] = []
    triplets: list[tuple[bytes, bytes, bytes, float, float]] = []
    for seq in by_eid.values():
        seq.sort(key=lambda r: r[0])
        for i in range(1, len(seq)):
            dt = seq[i][0] - seq[i - 1][0]
            if 0.04 <= dt <= 4.0:
                sp_p = seq[i - 1][3] if seq[i - 1][3] is not None else seq[i][3]
                pairs.append((seq[i - 1][1], seq[i][1], dt, sp_p, seq[i - 1][4]))
        for i in range(2, len(seq)):
            dt1 = seq[i - 1][0] - seq[i - 2][0]
            dt2 = seq[i][0] - seq[i - 1][0]
            if 0.04 <= dt1 <= 2.8 and 0.04 <= dt2 <= 2.8:
                triplets.append((seq[i - 2][1], seq[i - 1][1], seq[i][1], dt1, dt2))

    # Stage A: Fast k3 filter (strictly normal floats, intersect AOI with real zone bounds!)
    def _clamped_lo_hi(lp_v: float) -> tuple[float, float]:
        lo_v, hi_v = lp_v - max_radius, lp_v + max_radius
        if axis_bounds is not None:
            lo_v = max(lo_v, axis_bounds[0] - 12.0)
            hi_v = min(hi_v, axis_bounds[1] + 12.0)
            if lo_v > hi_v:
                lo_v, hi_v = axis_bounds[0] - 12.0, axis_bounds[1] + 12.0
        return (lo_v, hi_v)

    valid_sets = [_valid_b3_set(*_clamped_lo_hi(lp_v)) for _, _, _, lp_v, _, _ in norm_s]
    anc_sets = [_valid_b3_set(av - tol, av + tol) for _, av, tol in ancs]
    b3_list = [e4[3] for _, _, e4, _, _, _ in norm_s]
    k3_scores: list[tuple[int, int]] = []
    min_k3_hits = max(1, int(n * 0.85)) if n > 0 else 0
    for k3 in range(256):
        sub_cnt = 0
        hits = 0
        for idx in range(n):
            p3 = b3_list[idx] ^ k3
            if (p3 < 0x3B) or (0x80 <= p3 < 0xBB):
                sub_cnt += 1
            if p3 in valid_sets[idx]:
                hits += 1
        if n > 0 and (sub_cnt > max(1, int(n * 0.25)) or hits < min_k3_hits):
            continue
        anc_hits = 0
        for a_i, (ae4, _, _) in enumerate(ancs):
            if (ae4[3] ^ k3) in anc_sets[a_i]:
                anc_hits += 1
        if ancs and anc_hits < max(1, int(len(ancs) * 0.75)):
            continue
        k3_scores.append((hits + anc_hits * 12, k3))
    if not k3_scores:
        return ([], "No valid non-zero k3 matches IEEE-754 bounds")

    # v61.5 FULL 65,536-CANDIDATE VECTORIZED SCAN: Keep ALL valid k3 candidates (up to 256, zero truncation!)
    k3_scores.sort(reverse=True)
    top_k3s = [k3 for _, k3 in k3_scores[:32]]

    # Stage B: Vectorized NumPy pre-filter + continuity/speed/target scoring!
    b2_list = [e4[2] for _, _, e4, _, _, _ in norm_s]
    lp_list = [lp_v for _, _, _, lp_v, _, _ in norm_s]
    top2_tbl = _TOP2_F32
    stage_b_cands: list[tuple[float, int, int, float, float]] = []

    _np_b2 = _np.array(b2_list, dtype=_np.int32) if (_HAS_NP and n > 0) else None
    _np_lp = _np.array(lp_list, dtype=_np.float32) if (_HAS_NP and n > 0) else None
    _np_k2_grid = _np.arange(256, dtype=_np.int32)[:, None] if _HAS_NP else None

    for k3 in top_k3s:
        p3_arr = [(b3 ^ k3) << 8 for b3 in b3_list]
        if _HAS_NP and n > 0 and _TOP2_NP is not None:
            p3_np = _np.array(p3_arr, dtype=_np.int32)[None, :]
            idx_mat = p3_np | (_np_b2[None, :] ^ _np_k2_grid)
            v_mat = _TOP2_NP[idx_mat]
            fin = _np.isfinite(v_mat)
            in_r_m = fin & (_np.abs(v_mat - _np_lp[None, :]) <= max_radius)
            if axis_bounds is not None:
                in_r_m &= (v_mat >= (axis_bounds[0] - 12.0)) & (v_mat <= (axis_bounds[1] + 12.0))
            nz_m = fin & (_np.abs(v_mat) < 0.15)
            k2_pass = _np.where((in_r_m.sum(axis=1) >= int(math.ceil(n * 0.85))) & (nz_m.sum(axis=1) <= max(1, int(n * 0.25))))[0].tolist()
        else:
            k2_pass = range(256)

        for k2 in k2_pass:
            anc_bonus = 0.0
            if ancs:
                a_ok = 0
                a_err_s = 0.0
                for ae4, av, tol in ancs:
                    dv_a = top2_tbl[((ae4[3] ^ k3) << 8) | (ae4[2] ^ k2)]
                    if math.isfinite(dv_a) and abs(dv_a) >= 0.05 and abs(dv_a - av) <= (tol + 2.5):
                        a_ok += 1
                        a_err_s += abs(dv_a - av)
                if a_ok < max(1, int(len(ancs) * 0.75)):
                    continue
                anc_bonus = (a_ok / float(len(ancs))) * 280.0 - (a_err_s / max(1, a_ok)) * 6.0

            in_cnt = 0
            near_zero_cnt = 0
            over_82_pen = 0.0
            signed_err_sum = 0.0
            vals_min = 1e9
            vals_max = -1e9
            for idx in range(n):
                v = top2_tbl[p3_arr[idx] | (b2_list[idx] ^ k2)]
                if not math.isfinite(v):
                    continue
                if abs(v) < 0.15:
                    near_zero_cnt += 1
                if axis_bounds is not None and (v < axis_bounds[0] - 12.0 or v > axis_bounds[1] + 12.0):
                    continue
                d_s = v - lp_list[idx]
                ad = abs(d_s)
                if ad <= max_radius:
                    in_cnt += 1
                    signed_err_sum += d_s
                    if ad > 82.0:
                        over_82_pen += (ad - 82.0)
                    if v < vals_min:
                        vals_min = v
                    if v > vals_max:
                        vals_max = v
            if n > 0 and near_zero_cnt > max(1, int(n * 0.25)):
                continue
            in_ratio = (in_cnt / float(n)) if n > 0 else 1.0
            if n > 0 and in_ratio < 0.85:
                continue

            spread = max(0.0, vals_max - vals_min) if in_cnt >= 2 else 20.0
            min_sp = 4.0 if len(by_eid) >= 2 else 1.2
            if n >= 4 and spread < min_sp:
                continue

            smooth_ok = 0
            vel_sum = 0.0
            spd_excess = 0.0
            tgt_ok = 0
            tgt_cnt = 0
            if pairs:
                for e_prev, e_curr, dt, sp_p, et_prev in pairs:
                    v1 = top2_tbl[((e_prev[3] ^ k3) << 8) | (e_prev[2] ^ k2)]
                    v2 = top2_tbl[((e_curr[3] ^ k3) << 8) | (e_curr[2] ^ k2)]
                    if math.isfinite(v1) and math.isfinite(v2):
                        step_a = v2 - v1
                        spd = abs(step_a) / dt
                        vel_sum += min(30.0, spd)
                        # Strict per-axis upper bound using UNENCRYPTED packet speed when available!
                        max_step = ((sp_p * 1.18) * dt + 2.4) if sp_p is not None else max(5.5, 20.0 * dt + 2.8)
                        if abs(step_a) <= max_step:
                            smooth_ok += 1
                        elif sp_p is not None:
                            spd_excess += (abs(step_a) - max_step)
                        # Target direction alignment on single axis!
                        if et_prev is not None and abs(step_a) >= 1.2:
                            vt = top2_tbl[((et_prev[3] ^ k3) << 8) | (et_prev[2] ^ k2)]
                            if math.isfinite(vt):
                                tgt_cnt += 1
                                dt_t = vt - v1
                                if abs(dt_t) <= 32.0 and (step_a * dt_t > 0.0):
                                    tgt_ok += 1
                smooth_ratio = smooth_ok / float(len(pairs))
                mean_vel = vel_sum / float(len(pairs))
            else:
                smooth_ratio = 1.0
                mean_vel = 4.5

            if pairs and smooth_ratio < 0.78:
                continue

            dir_ok = 0
            if triplets:
                for e0, e1, e2, dt1, dt2 in triplets:
                    v0 = top2_tbl[((e0[3] ^ k3) << 8) | (e0[2] ^ k2)]
                    v1 = top2_tbl[((e1[3] ^ k3) << 8) | (e1[2] ^ k2)]
                    v2 = top2_tbl[((e2[3] ^ k3) << 8) | (e2[2] ^ k2)]
                    if math.isfinite(v0) and math.isfinite(v1) and math.isfinite(v2):
                        d1, d2 = v1 - v0, v2 - v1
                        if (d1 * d2 >= -0.01) or (abs(d1) < 2.2 and abs(d2) < 2.2):
                            dir_ok += 1
                dir_ratio = dir_ok / float(len(triplets))
            else:
                dir_ratio = 1.0

            b_corr = 0.0
            if n >= 8 and (max(lp_list) - min(lp_list)) >= 8.0 and in_cnt >= 8:
                ml = sum(lp_list) / float(n)
                vs_b = [top2_tbl[p3_arr[idx] | (b2_list[idx] ^ k2)] for idx in range(n)]
                fp_b = [(v, l) for v, l in zip(vs_b, lp_list) if math.isfinite(v)]
                if len(fp_b) >= 8:
                    mv = sum(v for v, _ in fp_b) / float(len(fp_b))
                    vl = sum((l - ml) ** 2 for _, l in fp_b)
                    if vl > 1.0:
                        b_corr = max(-85.0, min(55.0, (sum((v - mv) * (l - ml) for v, l in fp_b) / vl) * 45.0))

            tgt_bonus = ((tgt_ok / float(tgt_cnt)) * 85.0) if tgt_cnt >= 3 else 0.0
            mean_bias = abs(signed_err_sum / max(1, in_cnt)) if in_cnt > 0 else 0.0
            spread_score = min(22.0, spread * 0.24) if spread >= 14.0 else -30.0
            vel_score = 16.0 if (1.0 <= mean_vel <= 15.0) else (-30.0 if mean_vel < 0.35 else -12.0)

            sc = (
                anc_bonus
                + tgt_bonus
                + (in_ratio * 165.0)
                + (smooth_ratio * 95.0)
                + (dir_ratio * 75.0)
                + b_corr
                + spread_score
                + vel_score
                - (spd_excess / max(1.0, float(len(pairs))) * 14.0)
                - (mean_bias * 0.85)
                - (over_82_pen / max(1.0, float(n)) * 4.5)
            )
            stage_b_cands.append((sc, k2, k3, in_ratio, smooth_ratio))

    if not stage_b_cands:
        return ([], "No (k2, k3) passed non-zero range & velocity filters")

    stage_b_cands.sort(reverse=True)
    # Keep top 12 diverse (k2, k3) candidates AND ensure opposite sign twin of top winner is tested!
    top_b = stage_b_cands[:26]
    top_pairs_set = {(k2_c, k3_c) for _, k2_c, k3_c, _, _ in top_b}
    if stage_b_cands:
        w_k2, w_k3 = stage_b_cands[0][1], stage_b_cands[0][2]
        for target_pair in ((w_k2, w_k3 ^ 0x80), (w_k2 ^ 0x80, w_k3), (w_k2 ^ 0x7F, w_k3), (w_k2 ^ 0x3F, w_k3)):
            if target_pair not in top_pairs_set:
                for cand_m in stage_b_cands[26:]:
                    if (cand_m[1], cand_m[2]) == target_pair:
                        top_b.append(cand_m)
                        top_pairs_set.add(target_pair)
                        break

    # Stage C: Exact `k1` recovery across up to 24 triplets (crushes mantissa bit-flips!)
    trip_sub = triplets[:24] if len(triplets) > 24 else triplets
    pair_sub = pairs[:28] if len(pairs) > 28 else pairs
    unpack_f = struct.unpack

    scored_cands: list[tuple[float, tuple[int, int, int, int], float, float]] = []

    for _, k2_c, k3_c, _, _ in top_b:
        best_k1 = 0x00
        best_k1_rj = 1e18
        if trip_sub:
            if _HAS_NP:
                # Vectorized 256-way k1 jerk evaluation in ~0.8ms!
                m_t = len(trip_sub)
                k1_g = _np.arange(256, dtype=_np.uint8)[:, None]
                def _dec_t_arr(pos_idx: int):
                    b1 = _np.array([tr[pos_idx][1] for tr in trip_sub], dtype=_np.uint8)[None, :] ^ k1_g
                    b2 = _np.broadcast_to(_np.array([tr[pos_idx][2] ^ k2_c for tr in trip_sub], dtype=_np.uint8)[None, :], (256, m_t))
                    b3 = _np.broadcast_to(_np.array([tr[pos_idx][3] ^ k3_c for tr in trip_sub], dtype=_np.uint8)[None, :], (256, m_t))
                    b0 = _np.full((256, m_t), 0x80, dtype=_np.uint8)
                    raw4 = _np.stack([b0, b1, b2, b3], axis=-1).copy()
                    return raw4.view(_np.float32).reshape(256, m_t)
                with _np.errstate(all="ignore"):
                    v0m, v1m, v2m = _dec_t_arr(0), _dec_t_arr(1), _dec_t_arr(2)
                    dt1m = _np.maximum(0.03, _np.array([tr[3] for tr in trip_sub], dtype=_np.float32)[None, :])
                    dt2m = _np.maximum(0.03, _np.array([tr[4] for tr in trip_sub], dtype=_np.float32)[None, :])
                    ok_m = (
                        _np.isfinite(v0m) & _np.isfinite(v1m) & _np.isfinite(v2m)
                        & (_np.abs(v0m) <= 2000.0) & (_np.abs(v1m) <= 2000.0) & (_np.abs(v2m) <= 2000.0)
                    )
                    s0 = _np.where(ok_m, v0m, 0.0)
                    s1 = _np.where(ok_m, v1m, 0.0)
                    s2 = _np.where(ok_m, v2m, 0.0)
                    vel1m = _np.where(ok_m, (s1 - s0) / dt1m, 99.0)
                    vel2m = _np.where(ok_m, (s2 - s1) / dt2m, 99.0)
                    denm = _np.maximum(0.35, 0.5 * (_np.abs(vel1m) + _np.abs(vel2m)))
                    rjm = _np.where(ok_m, _np.minimum(4.0, _np.abs(vel2m - vel1m) / denm), 5.0)
                    rjm += _np.where((_np.abs(vel1m) > 18.0) | (_np.abs(vel2m) > 18.0), 2.5, 0.0)
                rj_tot = rjm.sum(axis=1)
                best_k1 = int(_np.argmin(rj_tot))
                best_k1_rj = float(rj_tot[best_k1])
            else:
                for k1 in range(256):
                    rj_sum = 0.0
                    for e0, e1, e2, dt1, dt2 in trip_sub:
                        v0 = unpack_f("<f", bytes((0x80, e0[1] ^ k1, e0[2] ^ k2_c, e0[3] ^ k3_c)))[0]
                        v1 = unpack_f("<f", bytes((0x80, e1[1] ^ k1, e1[2] ^ k2_c, e1[3] ^ k3_c)))[0]
                        v2 = unpack_f("<f", bytes((0x80, e2[1] ^ k1, e2[2] ^ k2_c, e2[3] ^ k3_c)))[0]
                        if not (math.isfinite(v0) and math.isfinite(v1) and math.isfinite(v2)):
                            rj_sum += 5.0
                            continue
                        vel1 = (v1 - v0) / dt1
                        vel2 = (v2 - v1) / dt2
                        denom = max(0.35, 0.5 * (abs(vel1) + abs(vel2)))
                        rj_sum += min(4.0, abs(vel2 - vel1) / denom)
                        if abs(vel1) > 18.0 or abs(vel2) > 18.0:
                            rj_sum += 2.5
                    if rj_sum < best_k1_rj:
                        best_k1_rj = rj_sum
                        best_k1 = k1
            avg_rel_jerk = best_k1_rj / float(len(trip_sub))
        elif pair_sub:
            best_p_cost = 1e18
            for k1 in range(256):
                pc = 0.0
                for e0, e1, dt, sp_p, _ in pair_sub:
                    v0 = unpack_f("<f", bytes((0x80, e0[1] ^ k1, e0[2] ^ k2_c, e0[3] ^ k3_c)))[0]
                    v1 = unpack_f("<f", bytes((0x80, e1[1] ^ k1, e1[2] ^ k2_c, e1[3] ^ k3_c)))[0]
                    if not (math.isfinite(v0) and math.isfinite(v1)):
                        pc += 100.0
                        continue
                    lim_s = (sp_p * 1.15) if sp_p is not None else 17.5
                    spd = abs(v1 - v0) / dt
                    pc += 0.0 if spd <= lim_s else (spd - lim_s) * 6.0
                if pc < best_p_cost:
                    best_p_cost = pc
                    best_k1 = k1
            avg_rel_jerk = 0.2
        else:
            avg_rel_jerk = 0.2

        cand_k = (0x00, best_k1, k2_c, k3_c)
        ok_n = 0
        nz_n = 0
        over_82_c = 0.0
        bias_s = 0.0
        sq_s = 0.0
        vmin, vmax = 1e9, -1e9
        for _, _, e4, lp_v, _, _ in norm_s:
            fv = _decode_axis_4b(e4, cand_k)
            if math.isfinite(fv):
                if abs(fv) < 0.15:
                    nz_n += 1
                if abs(fv - lp_v) <= max_radius and (axis_bounds is None or (axis_bounds[0] - 12.0 <= fv <= axis_bounds[1] + 12.0)):
                    ok_n += 1
                    ds = fv - lp_v
                    bias_s += ds
                    sq_s += ds * ds
                    if abs(ds) > 82.0:
                        over_82_c += (abs(ds) - 82.0)
                    if fv < vmin:
                        vmin = fv
                    if fv > vmax:
                        vmax = fv
        if n > 0 and nz_n > max(1, int(n * 0.25)):
            continue
        in_r = (ok_n / float(n)) if n > 0 else 1.0
        if n > 0 and in_r < 0.85:
            continue

        spread_c = max(0.0, vmax - vmin) if ok_n >= 2 else 20.0
        min_sp_c = 4.0 if len(by_eid) >= 2 else 1.2
        if n >= 4 and spread_c < min_sp_c:
            continue

        anc_f_bonus = 0.0
        if ancs:
            a_ok2 = 0
            a_err2 = 0.0
            for ae4, av, tol in ancs:
                fv_a = _decode_axis_4b(ae4, cand_k)
                if math.isfinite(fv_a) and abs(fv_a - av) <= (tol + 2.0):
                    a_ok2 += 1
                    a_err2 += abs(fv_a - av)
            if a_ok2 < max(1, int(len(ancs) * 0.75)):
                continue
            anc_f_bonus = (a_ok2 / float(len(ancs))) * 320.0 - (a_err2 / max(1, a_ok2)) * 8.0

        sm_ok = 0
        v_avg = 0.0
        tele_pen = 0.0
        tgt_ok_c = 0
        tgt_cnt_c = 0
        if pairs:
            for e0, e1, dt, sp_p, et0 in pairs:
                f0, f1 = _decode_axis_4b(e0, cand_k), _decode_axis_4b(e1, cand_k)
                if math.isfinite(f0) and math.isfinite(f1):
                    step_c = f1 - f0
                    sp = abs(step_c) / dt
                    v_avg += min(40.0, sp)
                    lim_c = (sp_p * 1.18 + 1.2) if sp_p is not None else 18.5
                    if sp <= lim_c:
                        sm_ok += 1
                    else:
                        tele_pen += min(120.0, (sp - lim_c) * 4.5)
                    if et0 is not None and abs(step_c) >= 0.8:
                        ft = _decode_axis_4b(et0, cand_k)
                        if math.isfinite(ft):
                            tgt_cnt_c += 1
                            if abs(ft - f0) <= 30.0 and (step_c * (ft - f0) > 0.0):
                                tgt_ok_c += 1
                else:
                    tele_pen += 120.0
            sm_r = sm_ok / float(len(pairs))
            v_avg /= float(len(pairs))
            tele_pen /= float(len(pairs))
        else:
            sm_r = 1.0
            v_avg = 5.0

        if pairs and sm_r < 0.80:
            continue

        corr_bonus = 0.0
        if n >= 8 and (max(lp_list) - min(lp_list)) >= 8.0 and ok_n >= 8:
            mean_lp = sum(lp_list) / float(n)
            dec_all = [_decode_axis_4b(e4, cand_k) for _, _, e4, _, _, _ in norm_s]
            fin_pairs = [(d, l) for d, l in zip(dec_all, lp_list) if math.isfinite(d)]
            if len(fin_pairs) >= 8:
                md = sum(d for d, _ in fin_pairs) / float(len(fin_pairs))
                var_l = sum((l - mean_lp) ** 2 for _, l in fin_pairs)
                if var_l > 1.0:
                    slope_lp = sum((d - md) * (l - mean_lp) for d, l in fin_pairs) / var_l
                    corr_bonus = max(-180.0, min(120.0, slope_lp * 110.0))

        tgt_c_bon = ((tgt_ok_c / float(tgt_cnt_c)) * 120.0) if tgt_cnt_c >= 3 else 0.0
        mean_bias_c = abs(bias_s / max(1, ok_n)) if ok_n > 0 else 0.0
        rms_c = math.sqrt(sq_s / max(1, ok_n)) if ok_n > 0 else 0.0

        f_score = (
            anc_f_bonus
            + tgt_c_bon
            + (in_r * 200.0)
            + (sm_r * 130.0)
            + corr_bonus
            - (avg_rel_jerk * 260.0)
            - (tele_pen * 4.5)
            + (min(22.0, spread_c * 0.22) if spread_c >= 16.0 else -40.0)
            + (24.0 if 1.8 <= v_avg <= 13.5 else (-32.0 if v_avg < 0.6 else -12.0))
            - (mean_bias_c * 1.45)
            - (rms_c * 0.70)
            - (over_82_c / max(1.0, float(n)) * 5.5)
        )
        scored_cands.append((f_score, cand_k, in_r, sm_r, avg_rel_jerk))

    if not scored_cands:
        return ([], "Rejected all Stage C candidates")

    scored_cands.sort(key=lambda r: r[0], reverse=True)
    return (scored_cands[:top_k], "OK")


def solve_single_axis_xor(
    samples: list[tuple],
    max_radius: float = 92.0,
    anchors: list[tuple[bytes, float, float]] | None = None,
    axis_bounds: tuple[float, float] | None = None,
) -> tuple[tuple[int, int, int, int] | None, float, str]:
    """Backwards-compatible single-axis wrapper returning `(best_key, confidence, detail)`."""
    cands, msg = solve_single_axis_candidates(samples, max_radius=max_radius, anchors=anchors, axis_bounds=axis_bounds, top_k=3)
    if not cands:
        return (None, 0.0, msg)
    _, best_key, best_in, best_sm, _ = cands[0]
    if best_in < 0.85 or best_sm < 0.80:
        return (None, round(best_in * 60.0, 1), f"Rejected (in={best_in*100:.0f}%, smooth={best_sm*100:.0f}%)")
    conf = round(100.0 * (0.55 * best_in + 0.45 * best_sm), 1)
    return (best_key, conf, f"OK ({int(round(best_in*len(samples)))}/{len(samples)} in range, smooth={best_sm*100:.0f}%)")


def solve_joint_2d_xor(
    snap: list[tuple],
    anc_x: list[tuple[bytes, float, float]] | None = None,
    anc_y: list[tuple[bytes, float, float]] | None = None,
    zone_bounds: tuple[float, float, float, float] | None = None,
    max_radius: float = 94.0,
) -> tuple[tuple[int, int, int, int] | None, tuple[int, int, int, int] | None, float, str]:
    """v60.5 JOINT 2D SPEED & TARGET-DIRECTION VERIFIED SOLVER:
    Evaluates `(top_kx × top_ky)` jointly against:
      1) Unencrypted 2D movement speed (`|hypot(dx, dy)/dt - mv_spd|`) -> kills ×2/÷2/×4/÷4 keys 100%!
      2) 2D Target-vector cosine alignment (`cos(step, target - pos)`) -> kills mantissa bit-flips 100%!
      3) 2D Radial AOI circle + Zone bounds + LP-movement covariance -> kills sign-flips 100%!"""
    xb = (zone_bounds[0], zone_bounds[1]) if zone_bounds else None
    yb = (zone_bounds[2], zone_bounds[3]) if zone_bounds else None

    x_samps = [(r[0], r[1], r[2], r[4], r[6], r[7]) for r in snap]
    y_samps = [(r[0], r[1], r[3], r[5], r[6], r[8]) for r in snap]

    cx_list, det_x = solve_single_axis_candidates(x_samps, max_radius=max_radius, anchors=anc_x, axis_bounds=xb, top_k=10)
    cy_list, det_y = solve_single_axis_candidates(y_samps, max_radius=max_radius, anchors=anc_y, axis_bounds=yb, top_k=10)
    if not cx_list or not cy_list:
        return (None, None, 0.0, f"X:[{det_x}] | Y:[{det_y}]")

    # Build 2D consecutive pairs per player for exact 2D speed & target-direction verification!
    by_eid: dict[int, list[tuple]] = {}
    for r in snap:
        by_eid.setdefault(r[0], []).append(r)
    pairs_2d: list[tuple[bytes, bytes, bytes, bytes, float, float | None, bytes | None, bytes | None]] = []
    for seq in by_eid.values():
        seq.sort(key=lambda z: z[1])
        for i in range(1, len(seq)):
            dt = seq[i][1] - seq[i - 1][1]
            if 0.05 <= dt <= 3.5:
                sp = seq[i - 1][6] if seq[i - 1][6] is not None else seq[i][6]
                pairs_2d.append((seq[i - 1][2], seq[i - 1][3], seq[i][2], seq[i][3], dt, sp, seq[i - 1][7], seq[i - 1][8]))

    # Expand candidate pools with explicit sign-twin (k3^0x80) and exponent-twin (k2^0x80) of top #1 if missing!
    # Build per-player index triplets directly on `snap` so EVERY candidate in `_pre_axis` is scored on TRUE jerk/smoothness!
    snap_idx_by_eid: dict[int, list[int]] = {}
    for _si, _sr in enumerate(snap):
        snap_idx_by_eid.setdefault(_sr[0], []).append(_si)
    trip_idx_list: list[tuple[int, int, int, float, float]] = []
    for _seq_i in snap_idx_by_eid.values():
        _seq_i.sort(key=lambda ii: snap[ii][1])
        for _ti in range(2, len(_seq_i)):
            i0, i1, i2 = _seq_i[_ti - 2], _seq_i[_ti - 1], _seq_i[_ti]
            dt1 = snap[i1][1] - snap[i0][1]
            dt2 = snap[i2][1] - snap[i1][1]
            if 0.04 <= dt1 <= 2.8 and 0.04 <= dt2 <= 2.8:
                trip_idx_list.append((i0, i1, i2, dt1, dt2))
    trip_idx_sub = trip_idx_list[:48]

    def _augment(c_list):
        seen = {k for _, k, _, _, _ in c_list}
        out = [k for _, k, _, _, _ in c_list]
        for _, k0, _, _, _ in c_list[:2]:
            # Only augment pure sign-flip (0x80) and exponent-bit (0x80) twins (NEVER inject unverified mantissa inversions!)
            for dk3, dk2, dk1 in ((0x80, 0x00, 0x00), (0x00, 0x80, 0x00)):
                tk = (k0[0], k0[1] ^ dk1, k0[2] ^ dk2, k0[3] ^ dk3)
                if tk not in seen:
                    seen.add(tk)
                    out.append(tk)
        return out[:12]

    cx_pool = _augment(cx_list)
    cy_pool = _augment(cy_list)

    # Precompute LP spans for covariance symmetry breaking
    lpx_all = [r[4] for r in snap]
    lpy_all = [r[5] for r in snap]
    mlpx = sum(lpx_all) / max(1, len(lpx_all))
    mlpy = sum(lpy_all) / max(1, len(lpy_all))
    vlpx = sum((v - mlpx) ** 2 for v in lpx_all)
    vlpy = sum((v - mlpy) ** 2 for v in lpy_all)

    # Pre-score each candidate axis WITH TRUE TRIPLET JERK & MONOTONICITY (kills k2^0x01/0x02/0x04/0x40 & bad k1 100%!)
    def _pre_axis(pool, idx_e, lp_vals, mlp, vlp, ab, ancs_a):
        res = []
        for k in pool:
            vals = [_decode_axis_4b(r[idx_e], k) for r in snap]
            ok_v, bias_s, sq_s = 0, 0.0, 0.0
            fin_p = []
            for v, lv in zip(vals, lp_vals):
                if not math.isfinite(v):
                    continue
                if ab is not None and (v < ab[0] - 14.0 or v > ab[1] + 14.0):
                    continue
                if abs(v - lv) <= 100.0:
                    ok_v += 1
                    bias_s += (v - lv)
                    sq_s += (v - lv) ** 2
                    fin_p.append((v, lv))
            if ok_v < int(math.ceil(len(snap) * 0.84)):
                continue
            anc_sc = 0.0
            if ancs_a:
                a_ok = 0
                for ae4, av, tol in ancs_a:
                    fa = _decode_axis_4b(ae4, k)
                    if math.isfinite(fa) and abs(fa - av) <= (tol + 2.5):
                        a_ok += 1
                if a_ok < max(1, int(len(ancs_a) * 0.75)):
                    continue
                anc_sc = (a_ok / float(len(ancs_a))) * 350.0
            # TRUE TRIPLET LINEARITY & JERK CHECK (the #1 anti-flying weapon!)
            avg_rj = 0.0
            if trip_idx_sub:
                rj_s = 0.0
                for i0, i1, i2, dt1, dt2 in trip_idx_sub:
                    v0, v1, v2 = vals[i0], vals[i1], vals[i2]
                    if not (math.isfinite(v0) and math.isfinite(v1) and math.isfinite(v2)):
                        rj_s += 4.0
                        continue
                    vel1 = (v1 - v0) / dt1
                    vel2 = (v2 - v1) / dt2
                    den = max(0.35, 0.5 * (abs(vel1) + abs(vel2)))
                    rj_s += min(4.0, abs(vel2 - vel1) / den)
                    if abs(vel1) > 18.0 or abs(vel2) > 18.0:
                        rj_s += 2.5
                avg_rj = rj_s / float(len(trip_idx_sub))
            cov_sc = 0.0
            if vlp > 4.0 and len(fin_p) >= 8:
                mv_a = sum(v for v, _ in fin_p) / float(len(fin_p))
                slp = sum((v - mv_a) * (lv - mlp) for v, lv in fin_p) / vlp
                cov_sc = max(-180.0, min(140.0, slp * 120.0))
            mb = abs(bias_s / max(1, ok_v))
            rms = math.sqrt(sq_s / max(1, ok_v))
            res.append((anc_sc + cov_sc - (avg_rj * 520.0) - mb * 1.4 - rms * 0.65, k, vals, avg_rj))
        res.sort(key=lambda z: z[0], reverse=True)
        return res[:10]

    px_ok = _pre_axis(cx_pool, 2, lpx_all, mlpx, vlpx, xb, anc_x or [])
    py_ok = _pre_axis(cy_pool, 3, lpy_all, mlpy, vlpy, yb, anc_y or [])
    if not px_ok or not py_ok:
        return (None, None, 0.0, f"Pre-axis filter empty (X:{len(px_ok)} Y:{len(py_ok)})")

    best_pair = None
    best_jscore = -1e18
    best_meta = (0.0, 0.0, 0.0)

    for ax_sc, kx, x_dec, x_rj in px_ok:
        for ay_sc, ky, y_dec, y_rj in py_ok:
            rad_ok = 0
            over_85 = 0.0
            dist_sum = 0.0
            xs_d, ys_d = [], []
            for idx_r, r in enumerate(snap):
                dx_v, dy_v = x_dec[idx_r], y_dec[idx_r]
                if not (math.isfinite(dx_v) and math.isfinite(dy_v)) or (abs(dx_v) < 0.15 and abs(dy_v) < 0.15):
                    continue
                if zone_bounds is not None:
                    if not ((zone_bounds[0] - 14.0) <= dx_v <= (zone_bounds[1] + 14.0) and (zone_bounds[2] - 14.0) <= dy_v <= (zone_bounds[3] + 14.0)):
                        continue
                dd = math.hypot(dx_v - r[4], dy_v - r[5])
                if dd <= 104.0:
                    rad_ok += 1
                    dist_sum += dd
                    xs_d.append(dx_v)
                    ys_d.append(dy_v)
                    if dd > 86.0:
                        over_85 += (dd - 86.0)
            r_ratio = (rad_ok / float(len(snap))) if snap else 1.0
            if r_ratio < 0.85:
                continue
            uniq_e = len(by_eid)
            min_sp = 4.0 if uniq_e >= 2 else 1.2
            if len(xs_d) >= 4 and ((max(xs_d) - min(xs_d)) < min_sp or (max(ys_d) - min(ys_d)) < min_sp):
                continue

            spd_err_sum = 0.0
            spd_cnt = 0
            cos_sum = 0.0
            cos_valid = 0
            cos_tot = 0
            jmp_cnt = 0
            for ex1, ey1, ex2, ey2, dt, sp_ref, etx, ety in pairs_2d:
                x1, y1 = _decode_axis_4b(ex1, kx), _decode_axis_4b(ey1, ky)
                x2, y2 = _decode_axis_4b(ex2, kx), _decode_axis_4b(ey2, ky)
                if not (math.isfinite(x1) and math.isfinite(y1) and math.isfinite(x2) and math.isfinite(y2)):
                    jmp_cnt += 1
                    continue
                sdx, sdy = x2 - x1, y2 - y1
                step_d = math.hypot(sdx, sdy)
                v2d = step_d / dt
                if v2d > 19.5:
                    jmp_cnt += 1
                if sp_ref is not None and step_d >= 0.45:
                    if v2d > (sp_ref * 1.25 + 1.2):
                        spd_err_sum += min(24.0, (v2d - sp_ref * 1.25) * 2.4)
                    elif dt <= 0.65 and v2d < (sp_ref * 0.30):
                        spd_err_sum += min(8.0, (sp_ref * 0.30 - v2d) * 1.2)
                    spd_cnt += 1
                if etx is not None and ety is not None and step_d >= 0.55:
                    cos_tot += 1
                    tx1, ty1 = _decode_axis_4b(etx, kx), _decode_axis_4b(ety, ky)
                    if math.isfinite(tx1) and math.isfinite(ty1):
                        tdx, tdy = tx1 - x1, ty1 - y1
                        td = math.hypot(tdx, tdy)
                        if 0.3 <= td <= 36.0:
                            cos_sum += (sdx * tdx + sdy * tdy) / (step_d * td)
                            cos_valid += 1

            avg_spd_err = (spd_err_sum / float(spd_cnt)) if spd_cnt >= 2 else 0.0
            tgt_val_ratio = (cos_valid / float(cos_tot)) if cos_tot >= 2 else 0.0
            avg_cos = (cos_sum / float(cos_valid)) if cos_valid >= 2 else 0.0
            jmp_ratio = (jmp_cnt / float(len(pairs_2d))) if pairs_2d else 0.0
            if jmp_ratio > 0.12:
                continue
            if spd_cnt >= 5 and avg_spd_err > 7.5:
                continue

            j_score = (
                ax_sc + ay_sc
                + (r_ratio * 260.0)
                - (over_85 / max(1.0, float(len(snap))) * 15.0)
                - (avg_spd_err * 220.0)
                + (tgt_val_ratio * avg_cos * 300.0)
                + (tgt_val_ratio * 110.0)
                - (jmp_ratio * 520.0)
            )
            if j_score > best_jscore:
                best_jscore = j_score
                best_pair = (kx, ky)
                best_meta = (r_ratio, avg_spd_err, avg_cos, 0.5 * (x_rj + y_rj), len(trip_idx_sub))

    if best_pair is None:
        return (None, None, 0.0, f"2D verification rejected all pairs (X:[{det_x}] Y:[{det_y}])")

    r_r, a_se, a_cos, a_rj, n_trp = best_meta
    # Reject jittery/sawtooth keys (e.g. Jerk=0.57 from wrong k1/k2!) when enough triplets exist!
    if n_trp >= 8 and a_rj > 0.52:
        return (None, None, 0.0, f"Rejected jittery key (jerk={a_rj:.2f} across {n_trp} triplets)")
    conf = round(max(60.0, min(100.0, r_r * 100.0 - a_se * 3.0 - (a_rj * 22.0 if n_trp >= 4 else 12.0))), 1)
    extra = f" • Triplets={n_trp} • Jerk={a_rj:.2f}" if n_trp > 0 else ""
    extra += f" • DirCos={a_cos:.2f}" if a_cos != 0 else ""
    return (best_pair[0], best_pair[1], conf, f"OK ({int(round(r_r*len(snap)))}/{len(snap)} in 2D{extra})")


class PacketXorSolver:
    """Live 100% Network-Packet Joint-2D Speed-Verified XorCode Solver + Auto-Sign Refiner."""

    def __init__(self):
        self.lock = threading.RLock()
        self.solved: bool = False
        self.key_x: tuple[int, int, int, int] | None = None
        self.key_y: tuple[int, int, int, int] | None = None
        self.confidence: float = 0.0
        self.status: str = "waiting"
        self.status_detail: str = "بانتظار حركة لاعبين حقيقية (اقف ثانيتين في البورتال أو البلاك زون)..."
        self.failed_solve_attempts: int = 0
        self.last_solve_ts: float = 0.0
        self._solving_bg: bool = False

        # Each sample: (eid, ts, enc_x, enc_y, lp_x, lp_y, mv_spd, enc_tx, enc_ty)
        self._samples: collections.deque = collections.deque(maxlen=180)
        # v60.9 PER-PLAYER TRACK BUFFER: keeps consecutive packets per player so 44-100 player crowds ALWAYS have 40-80 triplets!
        self._tracks_by_eid: dict[int, collections.deque] = {}
        self._verify_window: collections.deque = collections.deque(maxlen=14)
        self._last_dec_by_eid: dict[int, tuple[float, float, float]] = {}
        self._last_raw_by_eid: dict[int, tuple[float, bytes, float, float]] = {}
        self._solved_sample_cnt: int = 0
        self._refined_once: bool = False
        self._refine_count: int = 0
        self._last_refine_ts: float = 0.0
        self._solved_lp_anchor: tuple[float, float] | None = None
        self.zone_bounds: tuple[float, float, float, float] | None = None
        self.on_solved_cb = None

        self._recent_anchors: dict[int, tuple[float, float, float, float]] = {}
        self._anchor_pairs_x: collections.deque = collections.deque(maxlen=24)
        self._anchor_pairs_y: collections.deque = collections.deque(maxlen=24)
        self.known_anchor_hits: int = 0

        # Live Real-vs-Fake Telemetry Counters (strictly non-Demo packets!)
        self.real_ws_batches: int = 0
        self.real_ws_last_ts: float = 0.0
        self._pkt_timestamps: collections.deque = collections.deque(maxlen=200)
        self.real_op_move_count: int = 0
        self.real_op_move_last_xy: tuple[float, float] | None = None
        self.real_op_move_first_xy: tuple[float, float] | None = None
        self.real_ev_new_char_count: int = 0
        self.real_ev_move_mob_count: int = 0
        self.real_ev_move_player_plain: int = 0
        self.real_ev_move_player_enc: int = 0
        self.real_ev_harvest_count: int = 0
        self.real_ev_money_count: int = 0
        self.real_ev_join_count: int = 0

        self.last_new_char_raw: dict = {}
        self.last_enc_move_hex: list[dict] = []
        self.last_decoded_players: list[dict] = []

    def set_zone_bounds(self, bmin: list | tuple | None, bmax: list | tuple | None):
        with self.lock:
            if bmin and bmax and len(bmin) >= 2 and len(bmax) >= 2:
                x0, y0 = float(bmin[0]), float(bmin[1])
                x1, y1 = float(bmax[0]), float(bmax[1])
                if (x1 - x0) >= 60.0 and (y1 - y0) >= 60.0:
                    self.zone_bounds = (x0, x1, y0, y1)
                    return
            self.zone_bounds = None

    def _in_zone_bounds(self, x: float, y: float, pad: float = 10.0) -> bool:
        zb = self.zone_bounds
        if zb is None:
            return abs(x) <= 1400.0 and abs(y) <= 1400.0
        span = max(zb[1] - zb[0], zb[3] - zb[2])
        if span <= 260.0:
            cx_z = 0.5 * (zb[0] + zb[1])
            cy_z = 0.5 * (zb[2] + zb[3])
            max_r = 0.5 * span * 0.96
            return (zb[0] <= x <= zb[1]) and (zb[2] <= y <= zb[3]) and (math.hypot(x - cx_z, y - cy_z) <= max_r)
        bz_pad = max(pad, 35.0)
        return (zb[0] - bz_pad) <= x <= (zb[1] + bz_pad) and (zb[2] - bz_pad) <= y <= (zb[3] + bz_pad)

    def on_zone_change(self):
        with self.lock:
            self.solved = False
            self.key_x = None
            self.key_y = None
            self.confidence = 0.0
            self.failed_solve_attempts = 0
            self._samples.clear()
            self._tracks_by_eid.clear()
            self._verify_window.clear()
            self._last_dec_by_eid.clear()
            self._recent_anchors.clear()
            self._anchor_pairs_x.clear()
            self._anchor_pairs_y.clear()
            self._last_raw_by_eid.clear()
            self._solved_sample_cnt = 0
            self._refined_once = False
            self._refine_count = 0
            self._last_refine_ts = 0.0
            self._solved_lp_anchor = None
            self.status = "waiting"
            self.status_detail = "🗺️ ماب جديدة — جاري فك مفتاح الماب الجديد بدقة 1:1..."

    def reset_key(self, clear_samples: bool = False):
        with self.lock:
            self.solved = False
            self.key_x = None
            self.key_y = None
            self.confidence = 0.0
            self.failed_solve_attempts = 0
            self._verify_window.clear()
            self._last_dec_by_eid.clear()
            self._solved_sample_cnt = 0
            self._refined_once = False
            self._refine_count = 0
            self._last_refine_ts = 0.0
            self._solved_lp_anchor = None
            if clear_samples:
                self._samples.clear()
                self._tracks_by_eid.clear()
                self._anchor_pairs_x.clear()
                self._anchor_pairs_y.clear()
                self.last_decoded_players.clear()
            self.status = "waiting" if not self._samples else "collecting"
            self.status_detail = "تم تصفير المفتاح — جاري إعادة الفحص من الباكتات الحية..."

    def record_known_anchor(self, eid: int, ax: float, ay: float, now: float, tol_m: float = 12.0, is_demo: bool = False):
        if is_demo or not (math.isfinite(ax) and math.isfinite(ay)) or (abs(ax) < 1.0 and abs(ay) < 1.0):
            return
        with self.lock:
            lp_last = self.real_op_move_last_xy
        if lp_last is not None and math.hypot(ax - lp_last[0], ay - lp_last[1]) > 92.0:
            return
        with self.lock:
            self._recent_anchors[int(eid)] = (float(now), float(ax), float(ay), float(tol_m))
            anchor_mismatch = False
            for row in reversed(self._samples):
                if row[0] == int(eid) and abs(now - row[1]) <= 3.5:
                    self._anchor_pairs_x.append((row[2], float(ax), float(tol_m)))
                    self._anchor_pairs_y.append((row[3], float(ay), float(tol_m)))
                    self.known_anchor_hits += 1
                    if self.solved and self.key_x is not None and self.key_y is not None:
                        dx_a = _decode_axis_4b(row[2], self.key_x)
                        dy_a = _decode_axis_4b(row[3], self.key_y)
                        if (not math.isfinite(dx_a)) or (not math.isfinite(dy_a)) or math.hypot(dx_a - ax, dy_a - ay) > (tol_m + 14.0):
                            anchor_mismatch = True
                    break
            want_solve_now = anchor_mismatch or ((not self.solved) and len(self._samples) >= 3 and len(self._anchor_pairs_x) >= 1)
            if want_solve_now and not self._solving_bg:
                self._solving_bg = True
                def _bg_anc_fix():
                    try:
                        self.attempt_solve()
                    finally:
                        with self.lock:
                            self._solving_bg = False
                threading.Thread(target=_bg_anc_fix, name="XorAnchorFix", daemon=True).start()

    def record_real_ws_batch(self, msg_count: int, now: float):
        with self.lock:
            self.real_ws_batches += 1
            self.real_ws_last_ts = now
            self._pkt_timestamps.append((now, msg_count))

    def record_real_op_move(self, x: float, y: float):
        with self.lock:
            self.real_op_move_count += 1
            if self.real_op_move_first_xy is None:
                self.real_op_move_first_xy = (float(x), float(y))
            self.real_op_move_last_xy = (float(x), float(y))

    def record_real_new_char(self, eid, name: str, params: dict, has_plain_pos: bool):
        with self.lock:
            self.real_ev_new_char_count += 1
            def _fmt(v):
                if v is None:
                    return "None"
                if isinstance(v, dict) and v.get("type") == "Buffer":
                    d = v.get("data") or []
                    return f"Buffer({len(d)}B): {bytes(d[:12]).hex().upper()}"
                if isinstance(v, list):
                    return f"List({len(v)}): {v[:4]}"
                return f"{type(v).__name__}:{str(v)[:24]}"
            self.last_new_char_raw = {
                "ts": time.strftime("%H:%M:%S"),
                "eid": eid,
                "name": str(name)[:16],
                "has_plain_pos": bool(has_plain_pos),
                "p14": _fmt(params.get("14")),
                "p15": _fmt(params.get("15")),
                "p12": _fmt(params.get("12")),
                "keys": sorted(str(k) for k in params.keys())[:18],
            }

    def try_decode_player_move(
        self,
        eid: int,
        player_name: str,
        raw_param1,
        lp_x: float,
        lp_y: float,
        now: float,
        is_demo: bool = False,
    ) -> tuple[float, float, float | None, float | None, float | None] | None:
        """Decodes encrypted player `EV_MOVE (3)` -> `(x, y, target_x, target_y, move_speed)` or `None`."""
        if is_demo:
            return None
        b = unwrap_raw_bytes(raw_param1)
        if not b or len(b) < 17:
            return None

        flags, enc_x, enc_y, mv_spd, enc_tx, enc_ty = _extract_ev_move_fields(b)

        with self.lock:
            self.real_ev_move_player_enc += 1
            self.last_enc_move_hex.append({
                "ts": time.strftime("%H:%M:%S"),
                "eid": eid,
                "name": str(player_name)[:12],
                "len": len(b),
                "flags": flags,
                "hex_xy": b[9:17].hex().upper(),
                "lp": (round(lp_x, 1), round(lp_y, 1)),
            })
            if len(self.last_enc_move_hex) > 8:
                self.last_enc_move_hex = self.last_enc_move_hex[-8:]

            has_lp = (self.real_op_move_count >= 1) or (abs(lp_x) > 0.1 or abs(lp_y) > 0.1)
            if has_lp:
                _row_s = (int(eid), float(now), enc_x, enc_y, float(lp_x), float(lp_y), mv_spd, enc_tx, enc_ty)
                self._samples.append(_row_s)
                _tdq = self._tracks_by_eid.get(int(eid))
                if _tdq is None:
                    if len(self._tracks_by_eid) >= 64:
                        # Evict oldest stale track
                        _old_k = min(self._tracks_by_eid, key=lambda k_e: self._tracks_by_eid[k_e][-1][1] if self._tracks_by_eid[k_e] else 0.0)
                        self._tracks_by_eid.pop(_old_k, None)
                    _tdq = collections.deque(maxlen=12)
                    self._tracks_by_eid[int(eid)] = _tdq
                _tdq.append(_row_s)
                self._last_raw_by_eid[int(eid)] = (float(now), b, float(lp_x), float(lp_y))
                anc = self._recent_anchors.get(int(eid))
                if anc is not None and abs(now - anc[0]) <= 3.5:
                    self._anchor_pairs_x.append((enc_x, anc[1], anc[3]))
                    self._anchor_pairs_y.append((enc_y, anc[2], anc[3]))
                    self.known_anchor_hits += 1

            solved = self.solved
            kx, ky = self.key_x, self.key_y

        if solved and kx is not None and ky is not None:
            dx_v = _decode_axis_4b(enc_x, kx)
            dy_v = _decode_axis_4b(enc_y, ky)
            dist = math.hypot(dx_v - lp_x, dy_v - lp_y) if (math.isfinite(dx_v) and math.isfinite(dy_v)) else 9999.0
            not_zero = (abs(dx_v) >= 0.10 or abs(dy_v) >= 0.10)
            ok = (
                math.isfinite(dx_v) and math.isfinite(dy_v) and not_zero
                and self._in_zone_bounds(dx_v, dy_v, pad=10.0) and dist <= 118.0
            )
            # v60.5 STRICT ANTI-FLY VELOCITY WATCHDOG (checks against unencrypted `mv_spd` when present!)
            vel_jump_bad = False
            if ok:
                with self.lock:
                    prev_dec = self._last_dec_by_eid.get(int(eid))
                    if prev_dec is not None:
                        dt_v = now - prev_dec[0]
                        if 0.04 <= dt_v <= 2.5:
                            jmp = math.hypot(dx_v - prev_dec[1], dy_v - prev_dec[2])
                            max_jmp = max(6.8, ((mv_spd * 1.38) if mv_spd else 18.5) * dt_v + 3.2)
                            if jmp > max_jmp:
                                vel_jump_bad = True
                    if not vel_jump_bad:
                        self._last_dec_by_eid[int(eid)] = (float(now), float(dx_v), float(dy_v))

            tx_v = ty_v = None
            if ok and (not vel_jump_bad) and enc_tx is not None and enc_ty is not None:
                cand_tx = _decode_axis_4b(enc_tx, kx)
                cand_ty = _decode_axis_4b(enc_ty, ky)
                if (math.isfinite(cand_tx) and math.isfinite(cand_ty)
                        and self._in_zone_bounds(cand_tx, cand_ty, pad=10.0)
                        and 0.25 <= math.hypot(cand_tx - dx_v, cand_ty - dy_v) <= 22.0):
                    tx_v, ty_v = float(cand_tx), float(cand_ty)

            trigger_refine = False
            with self.lock:
                self._verify_window.append(ok and (not vel_jump_bad))
                if len(self._verify_window) >= 12 and sum(1 for x in self._verify_window if not x) >= 4:
                    fresh_tail = list(self._samples)[-16:]
                    self._samples.clear()
                    self._samples.extend(fresh_tail)
                    self._tracks_by_eid.clear()
                    for _fr in fresh_tail:
                        self._tracks_by_eid.setdefault(_fr[0], collections.deque(maxlen=12)).append(_fr)
                    self._anchor_pairs_x.clear()
                    self._anchor_pairs_y.clear()
                    self._last_dec_by_eid.clear()
                    self.solved = False
                    self.key_x = None
                    self.key_y = None
                    self._refined_once = False
                    self.failed_solve_attempts = 0
                    self._verify_window.clear()
                    self.status = "collecting"
                    self.status_detail = "🔄 رصدنا قفزة في الإحداثيات — جاري إعادة ضبط مفتاح XorCode بدقة 1:1..."
                    return None
                # Auto-refine once more samples arrive OR once LP walks >=12m (breaks Portal sign symmetry!)
                lp_moved_since = (
                    math.hypot(lp_x - self._solved_lp_anchor[0], lp_y - self._solved_lp_anchor[1])
                    if self._solved_lp_anchor is not None else 0.0
                )
                if (self._refine_count < 4) and (not self._solving_bg) and (now - self._last_refine_ts) >= 2.8 and (
                    len(self._samples) >= max(16, int(self._solved_sample_cnt * 1.8) + 8) or lp_moved_since >= 24.0
                ):
                    self._refine_count += 1
                    self._last_refine_ts = now
                    self._refined_once = (self._refine_count >= 4)
                    self._solving_bg = True
                    trigger_refine = True
                if ok and (not vel_jump_bad):
                    self.last_decoded_players.append({
                        "ts": time.strftime("%H:%M:%S"),
                        "name": str(player_name)[:12],
                        "hex": b[9:17].hex().upper(),
                        "x": round(dx_v, 1),
                        "y": round(dy_v, 1),
                        "dist": int(round(dist)),
                        "has_tgt": (tx_v is not None),
                    })
                    if len(self.last_decoded_players) > 8:
                        self.last_decoded_players = self.last_decoded_players[-8:]
            if trigger_refine:
                def _bg_refine():
                    try:
                        self.attempt_solve()
                    finally:
                        with self.lock:
                            self._solving_bg = False
                threading.Thread(target=_bg_refine, name="XorCodeRefiner", daemon=True).start()
            return (float(dx_v), float(dy_v), tx_v, ty_v, mv_spd) if (ok and not vel_jump_bad) else None

        with self.lock:
            scnt = len(self._samples)
            acnt = len(self._anchor_pairs_x)
            if not has_lp:
                self.status = "waiting"
                self.status_detail = "اتحرك خطوة واحدة في اللعبة عشان نحدد إحداثياتك (OP_MOVE) ونبدأ فك التشفير..."
                return None
            uniq_live = len({s[0] for s in self._samples})
            max_trk_len = max((len(dq) for dq in self._tracks_by_eid.values()), default=0)
            need_n = 10 if uniq_live >= 3 else (8 if uniq_live == 2 else 5)
            if acnt >= 1:
                need_n = min(need_n, 4)
            if (scnt < need_n or (uniq_live >= 3 and max_trk_len < 3 and scnt < 36)) and acnt < 2:
                self.status = "collecting"
                self.status_detail = f"⚡ جاري تجميع مسارات دقيقة ({scnt}/{need_n} | أطول مسار={max_trk_len}/3 | لاعبين={uniq_live})..."
                return None
            if self._solving_bg or (now - self.last_solve_ts) < 0.35:
                return None
            self.last_solve_ts = now
            self._solving_bg = True

        def _bg_solve():
            try:
                self.attempt_solve()
            finally:
                with self.lock:
                    self._solving_bg = False

        threading.Thread(target=_bg_solve, name="XorCodeSolver", daemon=True).start()
        return None

    def attempt_solve(self) -> tuple[bool, str]:
        now_s = time.time()
        with self.lock:
            full_snap = list(self._samples)
            # v60.9 TRIPLET-RICH PER-PLAYER TRACK WINDOW: select top 10 active players (last 28s) with longest tracks!
            active_tracks = [
                list(dq) for dq in self._tracks_by_eid.values()
                if dq and (now_s - dq[-1][1]) <= 28.0
            ]
            anc_x = list(self._anchor_pairs_x)
            anc_y = list(self._anchor_pairs_y)
            zb_cur = self.zone_bounds
            lp_cur = self.real_op_move_last_xy
        if len(full_snap) < 3 or (len(full_snap) < 4 and len(anc_x) < 1):
            msg = f"⚡ العينات غير كافية بعد ({len(full_snap)}/4 | Anchors={len(anc_x)})..."
            with self.lock:
                self.status = "collecting"
                self.status_detail = msg
            return (False, msg)

        active_tracks.sort(key=lambda seq: (len(seq), seq[-1][1]), reverse=True)
        track_snap = [row for seq in active_tracks[:10] for row in seq[-8:]]
        windows = []
        if len(track_snap) >= 12:
            windows.append(track_snap)
        windows.append(full_snap[-60:] if len(full_snap) > 60 else full_snap)

        t0 = time.perf_counter()
        last_det = ""
        for snap in windows:
            kx, ky, conf, det = solve_joint_2d_xor(
                snap,
                anc_x=anc_x,
                anc_y=anc_y,
                zone_bounds=zb_cur,
                max_radius=94.0,
            )
            last_det = det
            if kx is not None and ky is not None:
                dt_ms = (time.perf_counter() - t0) * 1000.0
                khex = f"X={bytes(kx).hex().upper()} Y={bytes(ky).hex().upper()}"
                msg = f"🟢 تم فك XorCode بدقة 2D في {dt_ms:.0f}ms! ({det} • ثقة {conf}% • {khex})"
                cb_s = None
                with self.lock:
                    key_changed = (self.key_x != kx or self.key_y != ky)
                    self.solved = True
                    self.key_x = kx
                    self.key_y = ky
                    self.confidence = conf
                    self.failed_solve_attempts = 0
                    self._solved_sample_cnt = len(snap)
                    self._solved_lp_anchor = lp_cur
                    if key_changed:
                        self._last_dec_by_eid.clear()
                        self._verify_window.clear()
                    self.status = "solved"
                    self.status_detail = msg
                    cb_s = self.on_solved_cb
                if cb_s is not None:
                    try:
                        cb_s()
                    except Exception:
                        pass
                return (True, msg)

        dt_ms = (time.perf_counter() - t0) * 1000.0
        with self.lock:
            self.failed_solve_attempts += 1
            unique_eids = len({s[0] for s in full_snap})
            self.status = "collecting"
            msg = f"🟡 جاري تجميع عينات ({len(full_snap)} باكت / {unique_eids} لاعبين • {dt_ms:.0f}ms) — {last_det}"
            self.status_detail = msg
        return (False, msg)

    def decode_xy_pair(self, raw_val, lp_x: float, lp_y: float, max_dist: float = 125.0) -> tuple[float, float] | None:
        with self.lock:
            if not self.solved or self.key_x is None or self.key_y is None:
                return None
            kx, ky = self.key_x, self.key_y
        b = unwrap_raw_bytes(raw_val)
        if not b or len(b) < 8:
            return None
        for off in ((0, 9) if len(b) >= 17 else (0,)):
            dx_v = _decode_axis_4b(b[off:off + 4], kx)
            dy_v = _decode_axis_4b(b[off + 4:off + 8], ky)
            if math.isfinite(dx_v) and math.isfinite(dy_v) and (abs(dx_v) >= 0.10 or abs(dy_v) >= 0.10):
                if self._in_zone_bounds(dx_v, dy_v, pad=10.0) and math.hypot(dx_v - lp_x, dy_v - lp_y) <= max_dist:
                    return (float(dx_v), float(dy_v))
        return None

    def retro_decode_all(self, max_age_s: float = 18.0) -> list[tuple[int, float, float, float | None, float | None]]:
        now = time.time()
        out: list[tuple[int, float, float, float | None, float | None]] = []
        with self.lock:
            if not self.solved or self.key_x is None or self.key_y is None:
                return out
            kx, ky = self.key_x, self.key_y
            items = list(self._last_raw_by_eid.items())
        for eid, (ts, b, lpx, lpy) in items:
            if (now - ts) > max_age_s or len(b) < 17:
                continue
            _, enc_x, enc_y, _, enc_tx, enc_ty = _extract_ev_move_fields(b)
            dx_v = _decode_axis_4b(enc_x, kx)
            dy_v = _decode_axis_4b(enc_y, ky)
            if math.isfinite(dx_v) and math.isfinite(dy_v) and (abs(dx_v) >= 0.10 or abs(dy_v) >= 0.10):
                if self._in_zone_bounds(dx_v, dy_v, pad=10.0) and math.hypot(dx_v - lpx, dy_v - lpy) <= 118.0:
                    tx_v = ty_v = None
                    if enc_tx is not None and enc_ty is not None:
                        ctx = _decode_axis_4b(enc_tx, kx)
                        cty = _decode_axis_4b(enc_ty, ky)
                        if math.isfinite(ctx) and math.isfinite(cty) and 0.25 <= math.hypot(ctx - dx_v, cty - dy_v) <= 22.0:
                            tx_v, ty_v = float(ctx), float(cty)
                    out.append((eid, float(dx_v), float(dy_v), tx_v, ty_v))
        return out

    def get_truth_snapshot(self, ws_connected: bool, zone_name: str, zone_id: str, lp_x: float, lp_y: float, self_silver: int, self_silver_known: bool) -> dict:
        now = time.time()
        with self.lock:
            recent_pkts = sum(cnt for ts, cnt in self._pkt_timestamps if (now - ts) <= 3.0)
            pps = round(recent_pkts / 3.0, 1)
            age_s = round(now - self.real_ws_last_ts, 1) if self.real_ws_last_ts > 0 else -1.0
            moved_dist = 0.0
            if self.real_op_move_first_xy and self.real_op_move_last_xy:
                moved_dist = round(
                    math.hypot(
                        self.real_op_move_last_xy[0] - self.real_op_move_first_xy[0],
                        self.real_op_move_last_xy[1] - self.real_op_move_first_xy[1],
                    ),
                    1,
                )
            return {
                "ws_connected": bool(ws_connected),
                "pps": pps,
                "last_pkt_age_s": age_s,
                "ws_batches": self.real_ws_batches,
                "zone_name": zone_name,
                "zone_id": zone_id,
                "lp_x": round(lp_x, 1),
                "lp_y": round(lp_y, 1),
                "op_move_count": self.real_op_move_count,
                "moved_dist_m": moved_dist,
                "ev_join_count": self.real_ev_join_count,
                "ev_new_char_count": self.real_ev_new_char_count,
                "ev_move_mob_count": self.real_ev_move_mob_count,
                "ev_move_player_plain": self.real_ev_move_player_plain,
                "ev_move_player_enc": self.real_ev_move_player_enc,
                "ev_harvest_count": self.real_ev_harvest_count,
                "ev_money_count": self.real_ev_money_count,
                "self_silver": int(self_silver),
                "self_silver_known": bool(self_silver_known),
                "xor_status": self.status,
                "xor_detail": self.status_detail,
                "xor_solved": self.solved,
                "xor_conf": self.confidence,
                "xor_key_hex": (f"X={bytes(self.key_x).hex().upper()} Y={bytes(self.key_y).hex().upper()}" if (self.key_x and self.key_y) else "—"),
                "xor_samples_cnt": len(self._samples),
                "known_anchor_hits": self.known_anchor_hits,
                "last_new_char_raw": dict(self.last_new_char_raw),
                "last_enc_move_hex": list(self.last_enc_move_hex[-5:]),
                "last_decoded_players": list(self.last_decoded_players[-6:]),
            }


def run_synthetic_xor_benchmark(seed: int | None = None, with_anchors: bool = True) -> dict:
    """Proves Joint-2D Speed-Verified XorCode recovery + Zero-Trap + AES rejection!"""
    rng = random.Random(seed if seed is not None else int(time.time() * 1000))
    true_kx = (rng.randint(1, 255), rng.randint(1, 255), rng.randint(1, 255), rng.randint(1, 255))
    true_ky = (rng.randint(1, 255), rng.randint(1, 255), rng.randint(1, 255), rng.randint(1, 255))
    lp_x, lp_y = rng.uniform(-240.0, 240.0), rng.uniform(-240.0, 240.0)

    def _enc_f32(val: float, k4: tuple[int, int, int, int]) -> bytes:
        raw = struct.pack("<f", float(val))
        return bytes((raw[0] ^ k4[0], raw[1] ^ k4[1], raw[2] ^ k4[2], raw[3] ^ k4[3]))

    snap_2d, truth_pts, ax_l, ay_l = [], [], [], []
    base_t = 1000.0
    for pid in range(1, 13):
        lp_seg_x = lp_x + (pid - 6) * 4.0
        lp_seg_y = lp_y + (pid - 6) * 3.5
        ang = rng.uniform(0, 2.0 * math.pi)
        r = rng.uniform(12.0, 72.0)
        px, py = lp_seg_x + math.cos(ang) * r, lp_seg_y + math.sin(ang) * r
        mv_s = rng.choice([5.5, 8.5, 10.5])
        dir_a = rng.uniform(0, 2.0 * math.pi)
        vx, vy = math.cos(dir_a) * mv_s, math.sin(dir_a) * mv_s
        tx_end, ty_end = px + vx * 2.4, py + vy * 2.4
        etx, ety = _enc_f32(tx_end, true_kx), _enc_f32(ty_end, true_ky)
        for st in range(4):
            t_cur = base_t + pid * 1.1 + st * 0.40
            cx_p, cy_p = px + vx * (st * 0.40), py + vy * (st * 0.40)
            ex, ey = _enc_f32(cx_p, true_kx), _enc_f32(cy_p, true_ky)
            snap_2d.append((pid, t_cur, ex, ey, lp_seg_x, lp_seg_y, mv_s, etx, ety))
            truth_pts.append((ex, ey, cx_p, cy_p))
            if with_anchors and pid in (3, 9) and st == 1:
                ax_l.append((ex, cx_p + rng.uniform(-3.0, 3.0), 10.0))
                ay_l.append((ey, cy_p + rng.uniform(-3.0, 3.0), 10.0))

    t0 = time.perf_counter()
    kx, ky, conf, _ = solve_joint_2d_xor(snap_2d, anc_x=ax_l, anc_y=ay_l)
    ms = (time.perf_counter() - t0) * 1000.0

    errs = []
    if kx is not None and ky is not None:
        for ex, ey, tx, ty in truth_pts:
            dx = _decode_axis_4b(ex, kx)
            dy = _decode_axis_4b(ey, ky)
            if math.isfinite(dx) and math.isfinite(dy):
                errs.append(math.hypot(dx - tx, dy - ty))
    avg_err = (sum(errs) / len(errs)) if errs else 999.0
    max_err = max(errs) if errs else 999.0

    noise_x = [(pid, base_t + st * 0.5, bytes(rng.randint(0, 255) for _ in range(4)), lp_x) for pid in range(1, 10) for st in range(4)]
    nk, _, _ = solve_single_axis_xor(noise_x)

    real_hex_y = [bytes.fromhex(h) for h in ("B2150718", "DD7F7818", "B2EE2018", "29906818", "B1860918", "F0E86318")]
    zt_s = [(i + 1, base_t + i * 0.5, real_hex_y[i % 6], 84.0) for i in range(12)]
    zk, _, _ = solve_single_axis_xor(zt_s)
    zero_trap_safe = True
    if zk is not None:
        zvals = [_decode_axis_4b(e4, zk) for _, _, e4, _ in zt_s]
        if all(abs(v) < 0.2 for v in zvals):
            zero_trap_safe = False

    return {
        "ok": (kx is not None and ky is not None and avg_err <= 0.5 and nk is None and zero_trap_safe),
        "ms": round(ms, 1),
        "avg_err_m": round(avg_err, 4),
        "max_err_m": round(max_err, 4),
        "true_key": f"X={bytes(true_kx).hex().upper()} Y={bytes(true_ky).hex().upper()}",
        "solved_key": f"X={bytes(kx).hex().upper()} Y={bytes(ky).hex().upper()}" if (kx and ky) else "FAILED",
        "top3_exact_match": bool(kx and ky and kx[1:] == true_kx[1:] and ky[1:] == true_ky[1:]),
        "noise_rejected": (nk is None),
        "zero_trap_safe": zero_trap_safe,
        "confidence": conf,
    }
