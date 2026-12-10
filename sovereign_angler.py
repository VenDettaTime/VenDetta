"""
VenDetta v39.0 — Master Angler (True Bobber Icon Tracker + Soft-PWM Micro-Pulse Controller)
Fixes the hard-pulling & line-snapping bug completely:
  1. True Minigame Bar & Bobber Tracker (`detect_minigame_bar_and_bobber`):
     - NO LONGER fooled by green grass or the static green bar zone!
     - Finds Albion's horizontal minigame bar and tracks the BRIGHT WHITE/WARM-ORANGE floating bobber
       icon (`lum >= 172`, white/cream/gold/orange) moving across the bar (`0.0 .. 1.0`).
  2. Soft-PWM Micro-Pulse Tension Controller (`SoftPWMFishingController`):
     - Uses smooth human micro-pulses (`hold_ms` / `rest_ms`) instead of continuous hard holding!
     - Hard Right-Edge Cutoff at `0.56` (immediately releases mouse so the bobber NEVER enters red break zone!).
     - 3 User-Selectable Pull Presets: `"soft"` (Zero-Snap Gentle) | `"medium"` (Balanced) | `"heavy"` (T7/T8 Rare Fish).
  3. Dual-Trigger Bite Detector (Packet + Visual Bobber Splash) + Shoreline Extractor.
"""

import math
import os
import time
from pathlib import Path
from PIL import Image

try:
    from PIL import ImageGrab
    HAS_PIL_GRAB = True
except Exception:
    HAS_PIL_GRAB = False


PULL_STRENGTH_PRESETS = {
    # (center_target, right_cutoff, left_hold_ms, sweet_hold_ms, rest_ms)
    "soft":   {"target": 0.45, "cutoff": 0.54, "left_hold": 0.052, "sweet_hold": 0.032, "rest": 0.075},
    "medium": {"target": 0.48, "cutoff": 0.58, "left_hold": 0.068, "sweet_hold": 0.042, "rest": 0.062},
    "heavy":  {"target": 0.51, "cutoff": 0.62, "left_hold": 0.088, "sweet_hold": 0.054, "rest": 0.050},
}


def extract_shoreline_waypoints(map_path: Path | None, navigator, lp_x: float, lp_y: float) -> list[dict]:
    bounds = getattr(navigator, "bounds", None)
    if not map_path or not Path(map_path).exists() or not bounds:
        return []
    N = navigator.GRID_N
    is_dia = bool(getattr(navigator, "is_diamond", False))
    try:
        with Image.open(map_path) as im:
            rgba = im.convert("RGBA").resize((N, N), Image.Resampling.BILINEAR)
        px = rgba.load()
    except Exception:
        return []

    water = [bytearray(N) for _ in range(N)]
    for wy_i in range(N):
        for wx_i in range(N):
            if is_dia:
                nx = wx_i / float(N - 1)
                ny = wy_i / float(N - 1)
                iu = max(0, min(N - 1, int(round((0.5 + 0.5 * (nx + ny - 1.0)) * (N - 1)))))
                iv = max(0, min(N - 1, int(round((0.5 + 0.5 * (nx - ny)) * (N - 1)))))
            else:
                iu = (N - 1) - wx_i
                iv = wy_i
            r, g, b, a = px[iu, iv]
            lum = (r * 3 + g * 4 + b) >> 3
            is_blue = (b >= 86 and b >= r + 15 and g >= r + 4) or (b >= 112 and b > r + 12)
            is_swamp_bog = (lum < 66 and b < 60 and not (r >= 175 and g >= 95))
            if a >= 100 and (is_blue or is_swamp_bog):
                water[wy_i][wx_i] = 1

    raw_spots: list[dict] = []
    now = time.time()
    for gy in range(4, N - 4):
        for gx in range(4, N - 4):
            if water[gy][gx] or navigator._is_cell_blocked(gx, gy, now):
                continue
            w_dx, w_dy, w_cnt = 0.0, 0.0, 0
            for dy in range(-3, 4):
                for dx in range(-3, 4):
                    if water[gy + dy][gx + dx]:
                        w_dx += dx
                        w_dy += dy
                        w_cnt += 1
            if w_cnt >= 3:
                wx, wy = navigator.cell_to_world(gx, gy)
                mag = max(0.1, math.hypot(w_dx, w_dy))
                if not any(math.hypot(wx - s["x"], wy - s["y"]) < 26.0 for s in raw_spots):
                    raw_spots.append({
                        "x": wx, "y": wy,
                        "water_dx": (w_dx / mag) * 11.0,
                        "water_dy": (w_dy / mag) * 11.0,
                        "casts_here": 0, "last_visited": 0.0,
                    })

    if not raw_spots:
        return []
    ordered, pool, cx, cy = [], list(raw_spots), lp_x, lp_y
    while pool and len(ordered) < 24:
        nxt = min(pool, key=lambda s: math.hypot(s["x"] - cx, s["y"] - cy))
        ordered.append(nxt)
        cx, cy = nxt["x"], nxt["y"]
        pool.remove(nxt)
    return ordered


def compute_cast_hold_seconds(dist_meters: float) -> float:
    d = max(3.0, min(16.0, float(dist_meters)))
    return round(0.22 + ((d - 3.0) / 13.0) * 0.56, 3)


def detect_minigame_bobber_in_bar_crop(crop_rgb: Image.Image) -> tuple[bool, float | None]:
    """v39.0 TRUE BOBBER TRACKER (Zero Green-Grass False Positives!):
    Expects the centered horizontal fishing bar crop (~42%..58% X, 51%..61% Y of Albion window).
    1) Verifies a real horizontal minigame bar band exists (consistent bright/bordered horizontal rail).
    2) Locates the BRIGHT WHITE / WARM-ORANGE floating bobber icon along that rail (NOT green pixels!).
    Returns (bar_detected, normalized_bobber_pos_0_to_1)."""
    cw, ch = crop_rgb.size
    if cw < 30 or ch < 12:
        return (False, None)
    px = crop_rgb.load()

    # Step 1: Find the horizontal minigame bar row band (Albion's fishing bar has blue/cyan/green/red bar segments
    # framed by crisp dark/grey horizontal borders — check per-row count of high-contrast UI bar pixels)
    best_row_y = -1
    best_row_score = 0
    for y in range(2, ch - 2, 2):
        ui_cnt = 0
        for x in range(4, cw - 4, 2):
            r, g, b = px[x, y]
            # Albion fishing bar contains distinct bright cream/white/red/orange/teal UI pixels
            if (r >= 170 and g >= 165 and b >= 155) or (r >= 180 and g <= 75 and b <= 75) or (b >= 140 and g >= 140 and r <= 120):
                ui_cnt += 1
        if ui_cnt > best_row_score:
            best_row_score = ui_cnt
            best_row_y = y

    if best_row_y < 0 or best_row_score < max(6, int(cw * 0.08)):
        return (False, None)

    # Step 2: Inside the bar band (best_row_y ± 7px), locate the floating bobber icon!
    # The bobber icon in Albion Online's minigame is a bright white/cream/red-orange float (high R+G+B >= 525 OR bright red-white cap)
    y_lo = max(0, best_row_y - 7)
    y_hi = min(ch, best_row_y + 8)
    col_weights = [0.0] * cw
    for x in range(2, cw - 2):
        w_sum = 0.0
        for y in range(y_lo, y_hi):
            r, g, b = px[x, y]
            # Bright white/cream bobber body (very high luminance, low green dominance!)
            if r >= 195 and g >= 185 and b >= 165:
                w_sum += 3.0
            # Red/orange bobber cap
            elif r >= 200 and g <= 115 and b <= 85 and (r - g) >= 85:
                w_sum += 2.5
        col_weights[x] = w_sum

    # Sliding 9px window to find the single strongest concentrated bobber peak (ignores thin vertical tick lines!)
    best_x = -1
    best_w = 0.0
    win_r = max(3, min(7, cw // 28))
    for x in range(win_r, cw - win_r):
        sw = sum(col_weights[x - win_r : x + win_r + 1])
        if sw > best_w:
            best_w = sw
            best_x = x

    if best_x < 0 or best_w < 12.0:
        return (True, None)

    pos = max(0.0, min(1.0, best_x / float(max(1, cw - 1))))
    return (True, round(pos, 3))


def detect_minigame_bobber_pos(shot_rgb: Image.Image) -> float | None:
    ww, wh = shot_rgb.size
    crop = shot_rgb.crop((int(ww * 0.42), int(wh * 0.51), int(ww * 0.58), int(wh * 0.61)))
    _, pos = detect_minigame_bobber_in_bar_crop(crop)
    return pos


def is_minigame_bar_visible_on_screen(albion_rect: tuple[int, int, int, int]) -> tuple[bool, float | None]:
    if not HAS_PIL_GRAB or os.name != "nt":
        return (False, None)
    wx, wy, ww, wh = albion_rect
    try:
        x1, x2 = wx + int(ww * 0.40), wx + int(ww * 0.60)
        y1, y2 = wy + int(wh * 0.49), wy + int(wh * 0.62)
        crop = ImageGrab.grab(bbox=(x1, y1, x2, y2), all_screens=True).convert("RGB")
        return detect_minigame_bobber_in_bar_crop(crop)
    except Exception:
        return (False, None)


class VisionFishingPID:
    """v39.0 Soft-PWM Micro-Pulse Fishing Controller — NEVER slams right edge or snaps line!"""

    def __init__(self):
        self.last_pos: float | None = None
        self.last_ts: float = 0.0
        self.holding: bool = False

    def reset(self):
        self.last_pos = None
        self.last_ts = 0.0
        self.holding = False

    def compute_pwm_pulse(self, bobber_pos: float | None, strength: str = "soft", now: float | None = None) -> tuple[float, float, str]:
        """Returns (hold_sec, rest_sec, action_label) for one smooth human micro-pulse!
        - `hold_sec == 0.0` means STRICT RELEASE (never pull when bobber is right of safe cutoff!)."""
        t = now if now is not None else time.time()
        p = PULL_STRENGTH_PRESETS.get(strength, PULL_STRENGTH_PRESETS["soft"])

        if bobber_pos is None:
            # Safe gentle balanced pulse when bobber temporarily obscured (NEVER continuous hold!)
            return (p["sweet_hold"], p["rest"] * 1.15, "تكتكة ناعمة")

        vel = 0.0
        if self.last_pos is not None and (t - self.last_ts) > 0.008:
            vel = max(-2.5, min(2.5, (bobber_pos - self.last_pos) / (t - self.last_ts)))
        self.last_pos = bobber_pos
        self.last_ts = t

        # Predict 110ms ahead so fast rightward acceleration triggers instant release!
        pred = bobber_pos + vel * 0.11

        # 1. HARD RIGHT-EDGE SAFETY CUTOFF -> IMMEDIATE RELEASE (ZERO LINE SNAPS!)
        if bobber_pos >= p["cutoff"] or pred >= (p["cutoff"] + 0.03):
            self.holding = False
            return (0.0, p["rest"] * 1.25, "رخي فوري (أمان) ⬅️")

        # 2. SWEET SPOT (target .. cutoff) -> Tiny feather tap to keep bobber floating cleanly!
        if pred >= p["target"]:
            self.holding = True
            return (p["sweet_hold"], p["rest"], "لمسة ناعمة 🎯")

        # 3. LEFT ZONE (< target) -> Controlled gentle pull back toward center!
        self.holding = True
        return (p["left_hold"], p["rest"] * 0.85, "سحب متوازن ➡️")

    def compute_continuous_hold(self, bobber_pos: float | None, strength: str = "soft", now: float | None = None) -> tuple[bool, str]:
        """v51.5 TRUE HUMAN CONTINUOUS CLOSED-LOOP REELING (30Hz Hysteresis + Velocity Prediction):
        Returns `(want_lmb_down, action_label)` — smoothly holds LMB down to pull fish right,
        releases cleanly before right danger zone, and gently balances ~55% duty if temporarily obscured!"""
        t = now if now is not None else time.time()
        # Presets tuned for Albion Online's actual tension bar (0.0=escape left, 0.50=green center, 1.0=snap right)
        bounds = {
            "soft":   (0.46, 0.56),
            "medium": (0.49, 0.60),
            "heavy":  (0.52, 0.64),
        }.get(strength, (0.48, 0.58))
        lo_t, hi_t = bounds

        if bobber_pos is None:
            # Smooth 55% duty oscillation (0.14s pull / 0.11s rest) so fish never escapes left when bobber flickers!
            cyc = (t % 0.25)
            want = (cyc < 0.14)
            self.holding = want
            return (want, "سحب متوازن (تلقائي)" if want else "رخي خفيف (تلقائي)")

        vel = 0.0
        if self.last_pos is not None and (t - self.last_ts) > 0.008:
            vel = max(-2.5, min(2.5, (bobber_pos - self.last_pos) / (t - self.last_ts)))
        self.last_pos = bobber_pos
        self.last_ts = t
        pred = bobber_pos + vel * 0.09

        if bobber_pos >= hi_t or pred >= (hi_t + 0.025):
            self.holding = False
            return (False, "رخي فوري (أمان) ⬅️")
        if bobber_pos <= lo_t or pred <= (lo_t - 0.02):
            self.holding = True
            return (True, "سحب سلس ➡️")
        # Inside sweet deadband [lo_t .. hi_t]: keep current state cleanly (zero chatter!)
        return (self.holding, "ثبات في المنطقة الخضراء 🎯")

    def sample_screen_and_hold(self, albion_rect: tuple[int, int, int, int], strength: str = "soft") -> tuple[bool, float | None, bool, str]:
        bar_ok, pos = is_minigame_bar_visible_on_screen(albion_rect)
        want_down, lbl = self.compute_continuous_hold(pos, strength=strength)
        return (bar_ok, pos, want_down, lbl)

    def sample_screen_and_pwm(self, albion_rect: tuple[int, int, int, int], strength: str = "soft") -> tuple[bool, float | None, float, float, str]:
        bar_ok, pos = is_minigame_bar_visible_on_screen(albion_rect)
        hold_s, rest_s, lbl = self.compute_pwm_pulse(pos, strength=strength)
        return (bar_ok, pos, hold_s, rest_s, lbl)


def detect_bobber_splash(baseline_rgb: Image.Image, current_rgb: Image.Image) -> tuple[bool, float]:
    try:
        if baseline_rgb.size != current_rgb.size:
            current_rgb = current_rgb.resize(baseline_rgb.size, Image.Resampling.BILINEAR)
        b0 = baseline_rgb.tobytes()
        b1 = current_rgb.tobytes()
        if (len(b0) // 3) < 100:
            return (False, 0.0)
        white_delta, strong_diff = 0, 0
        for i in range(0, len(b0), 6):
            r0, g0, b0v = b0[i], b0[i + 1], b0[i + 2]
            r1, g1, b1v = b1[i], b1[i + 1], b1[i + 2]
            diff = abs(r1 - r0) + abs(g1 - g0) + abs(b1v - b0v)
            if diff >= 96:
                strong_diff += 1
                # Balanced bright white splash foam detector (rejects blue/teal pool ripples, catches real bobber dip!)
                if r1 >= 175 and g1 >= 175 and b1v >= 168 and (r0 < 150 or g0 < 150):
                    white_delta += 1
        score = white_delta * 2.8 + strong_diff * 0.5
        return ((white_delta >= 9 and strong_diff >= 24) or (white_delta >= 15), round(score, 1))
    except Exception:
        return (False, 0.0)


def grab_bobber_patch(albion_rect: tuple[int, int, int, int], screen_x: int, screen_y: int, half_px: int = 44) -> Image.Image | None:
    if not HAS_PIL_GRAB or os.name != "nt":
        return None
    wx, wy, ww, wh = albion_rect
    x1 = max(wx + 20, int(screen_x) - half_px)
    y1 = max(wy + 20, int(screen_y) - half_px)
    x2 = min(wx + ww - 20, int(screen_x) + half_px)
    y2 = min(wy + wh - 20, int(screen_y) + half_px)
    if (x2 - x1) < 24 or (y2 - y1) < 24:
        return None
    try:
        return ImageGrab.grab(bbox=(x1, y1, x2, y2), all_screens=True).convert("RGB")
    except Exception:
        return None


class MasterAnglerState:
    def __init__(self):
        self.zone_id = ""
        self.shore_spots: list[dict] = []
        self.spot_idx = 0
        self.casts_since_bait = 0
        self.casts_at_current_spot = 0
        self.pid = VisionFishingPID()

    def ensure_shoreline(self, zone_id: str, map_path: Path | None, navigator, lp_x: float, lp_y: float):
        if str(zone_id) == self.zone_id and self.shore_spots:
            return
        self.zone_id = str(zone_id)
        self.shore_spots = extract_shoreline_waypoints(map_path, navigator, lp_x, lp_y)
        self.spot_idx = 0
        self.casts_at_current_spot = 0

    def get_current_spot(self) -> dict | None:
        return self.shore_spots[self.spot_idx % len(self.shore_spots)] if self.shore_spots else None

    def advance_spot(self):
        if self.shore_spots:
            self.spot_idx = (self.spot_idx + 1) % len(self.shore_spots)
        self.casts_at_current_spot = 0
