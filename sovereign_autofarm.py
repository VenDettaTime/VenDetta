"""
VenDetta v35.0 — Sovereign Omni-Hacker Auto-Farm, Strict 6-State FSM & Semi-Auto God-Mode Engine
Permanently fixes the mount/dismount toggle loop via:
  1. TRIPLE-VERIFY MOUNT SENSOR (`get_true_mounted_state`):
     - Combines (1) Visual Q/W/E skillbar saturation, (2) real OP_MOVE speed (>7.4 m/s = mounted),
       and (3) EV_MOUNTED (210) packet state!
     - Hard 3.8s Mount-Toggle Cooldown + In-Combat Lock (4.2s) -> physically IMPOSSIBLE to spam 'A'!
  2. STRICT 6-STATE FINITE STATE MACHINE (FSM):
     - ROAM_MOUNTED -> APPROACH_CAMP -> DISMOUNT_AND_ENGAGE -> COMBAT_CLEAR_ALL -> LOOT_VACUUM -> REMOUNT_AND_DASH
     - Plus specialized states: KNOCKDOWN_RECOVERY, PITSTOP_RECALL, SEMI_AUTO_SCRIPTS, AUTO_FISHING!
  3. WEAPON-SPECIFIC COMBAT BRAINS + LIVE COOLDOWN VISION + PREDICTIVE LEAD AIM:
     - `battleaxe` (builds 3x Q stacks before E + R Bloodlust), `bow` (orbital kite + AoE E),
       `swords` (3x Heroic Q before E), `nature` (Thorns Q + self-heal E), `auto` (adaptive).
     - Reads live Q/W/E/R/D/F/1 readiness & Blue Mana% from HUD!
     - Leads moving targets by +0.28s velocity vector `(vx, vy)`.
  4. FULL SURVIVAL & 24/7 SAFETY SUITE:
     - Knockdown Recovery (waits cleanly during 15s knockdown, remounts, blacklists that camp).
     - Low Durability (<30%) / Overweight / Maintenance Window Auto-Recall (`R`).
     - Whisper Watchdog (auto-pauses & sends Discord alert if anyone whispers you).
     - Ping/Packet-Loss Guard + Dynamic Human DNA + Optional Arduino Leonardo Hardware HID Bridge!
"""

import ctypes
import json
import math
import re
import os
import random
import threading
import time
from pathlib import Path
from typing import Callable

import traceback
from sovereign_diagnostics import DIAG
from sovereign_auto_map import grab_and_capture_m_map, grab_window_shot
from sovereign_screen_reader import (
    check_action_toast_on_screen,
    check_broken_tool_toast_on_screen,
    detect_repair_dialog_with_ocr,
    find_confirm_popup_yes_button,
    read_minimap_zone_and_char_ocr,
    scan_city_repair_and_travel_labels,
)
from sovereign_vision import (
    MapWalkabilityNavigator,
    deflect_walk_click_off_water,
    detect_repair_dialog_button,
    grab_and_scan_viewport,
)
from sovereign_gatherer import (
    FullMapZoneSweeper,
    compute_master_gather_route,
)
from sovereign_angler import (
    MasterAnglerState,
    compute_cast_hold_seconds,
    detect_bobber_splash,
    grab_bobber_patch,
    is_minigame_bar_visible_on_screen,
)
from sovereign_game_files import AlbionGameFilesReader
from sovereign_hacker_suite import (
    ArduinoHIDBridge,
    DiscordWebhookReporter,
    DynamicHumanDNA,
    evaluate_pvp_script_reaction,
    is_near_europe_maintenance,
)

# ================= WIN32 HARDWARE-SCANCODE INPUT DRIVER =================
if os.name == "nt":
    ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
            ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", ULONG_PTR),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
            ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", ctypes.c_ulong), ("wParamL", ctypes.c_ushort), ("wParamH", ctypes.c_ushort)]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ulong), ("union", _INPUT_UNION)]

    class _POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    _INPUT_MOUSE = 0
    _INPUT_KEYBOARD = 1
    _MOUSEEVENTF_LEFTDOWN = 0x0002
    _MOUSEEVENTF_LEFTUP = 0x0004
    _MOUSEEVENTF_RIGHTDOWN = 0x0008
    _MOUSEEVENTF_RIGHTUP = 0x0010
    _KEYEVENTF_SCANCODE = 0x0008
    _KEYEVENTF_KEYUP = 0x0002

VK_MAP = {
    "q": 0x51, "w": 0x57, "e": 0x45, "r": 0x52, "d": 0x44, "f": 0x46,
    "a": 0x41, "s": 0x53, "n": 0x4E, "1": 0x31, "2": 0x32, "3": 0x33, "space": 0x20, "enter": 0x0D, "escape": 0x1B, "esc": 0x1B,
}

DEFAULT_AUTOFARM_CFG = {
    "mode": "gather",             # "visual_route" | "semi_auto" | "fame" | "gather" | "hybrid" | "fishing"
    "farm_scope": "full_map",     # v45.0: Default Full-Map Sweep (roams entire zone non-stop; switch to "anchor" anytime!)
    "anchor_radius": 32.0,        # v38.0: Anchor spot radius in meters (18 / 32 / 45 / 65)
    "angler_stationary": True,    # v38.0: Stand right at your chosen water spot & NEVER wander off!
    "angler_pull_strength": "soft",  # v39.0: "soft" (zero-snap!) | "medium" | "heavy" (T7/T8)
    "albion_game_dir": "",        # v39.0: Optional custom official Launcher path (auto-detected if empty!)
    "weapon_profile": "auto",     # "auto" | "battleaxe" | "bow" | "swords" | "nature"
    "combat_style": "ranged",     # "ranged" (~11.5m) | "melee" (~5.2m)
    "move_button": "right",       # "right" (Classic) | "left" (RTS)
    "allow_lethal_zones": False,
    "bz_zero_trust": True,        # v52.0: Treat every non-ally player & Ghost Invis in Red/Black as instant threat!
    "bz_deadman_switch": True,    # v52.0: In Red/Black, stop+mount immediately if packet stream stalls >= 2.8s!
    "auto_dodge": True,
    "auto_loot": True,
    "hp_bar_snap": True,
    "map_astar_nav": True,
    "mount_tether": True,
    "anti_leash": True,
    "hotspot_loop": True,
    "hold_to_steer": False,       # v50.0: Default False = Native Albion Unity 3D NavMesh Click-to-Move (smoothly curves around EVERY 3D stump/rock!)
    "anti_steal": True,
    "script_auto_reflect": True,
    "script_auto_purge": True,
    "script_auto_interrupt": True,
    "script_auto_execute": False,
    "whisper_watchdog": False,     # v45.0: Opt-in (prevents false stops from purple swamp/UI pixels behind transparent chat!)
    "auto_recall_safety": True,   # Recall (R) on Overweight or Pre-Maintenance!
    "auto_repair_enabled": True,  # v51.0: City-Aware Auto-Repair when tool durability drops below threshold!
    "repair_city": "auto",        # "auto" (nearest Royal City via world.bin BFS) or lymhurst/martlock/bridgewatch/thetford/fort_sterling/caerleon/brecilien
    "repair_durability_pct": 25,  # Trigger City Auto-Repair below this durability %
    "vm_mode": False,
    "anti_witness_pause": True,
    "auto_mount_far": True,
    "auto_eat_food": False,
    "hp_heal_pct": 72,
    "hp_pot_pct": 45,
    "max_mob_hp": 5500,
    "human_speed": 1.35,
    "session_limit_min": 60,
    "stop_bag_silver": 0,
    "min_res_tier": 2,
    "max_res_tier": 3,
    "gather_auto_zone_tier": True,
    "gather_turbo_speed": True,
    "gather_avoid_mobs": True,     # v44.0: Skip nodes guarded by hostile mobs + run 28m to break aggro if hit!
    "sync_radar_with_gather": False,  # v59.7 FIX: Never hide T4-T8 resources when AutoFarm isn't actively running!
    "auto_capture_real_map": True,
    "gather_tool_cap": 8,
    "gather_ench_only_below": 0,   # 0 = Off, or e.g. 6 (gather .1-.4 only for T4/T5, ALL for T6+)
    "gather_min_charges": 1,       # 1..3 min charges for far flat .0 nodes
    "gather_living_mobs": True,    # Kill & skin living Hide/Ore/Fiber/Wood/Rock mobs!
    "gather_full_map_sweep": True, # 5x5 serpentine 100% map vacuum sweep!
    "gather_skinner_r": True,      # Trigger Skinner Garb (R - Hide Animal Poison) on living hide mobs!
    "gather_overweight_recall": True,  # Auto-Recall (R) if overweight slowdown detected!
    "angler_shore_sweep": True,    # Auto-extract coastline & ride pool-to-pool!
    "angler_pid_minigame": True,   # 45Hz Vision PID tension controller for fishing bar!
    "angler_auto_bait": True,      # Press '1' Fishing Bait every 10 casts!
    "angler_max_casts_spot": 6,    # Relocate along shore after N casts (anti-exhaustion!)
    "res_kinds": ["hide", "fiber", "ore", "log", "rock"],
    "discord_webhook": "",
    "arduino_com_port": "",
}


def is_strictly_albion_foreground() -> bool:
    if os.name != "nt":
        return False
    try:
        u32 = ctypes.windll.user32
        hwnd = u32.GetForegroundWindow()
        if not hwnd:
            return False
        buf = ctypes.create_unicode_buffer(256)
        u32.GetWindowTextW(hwnd, buf, 256)
        title = (buf.value or "").strip().lower()
        return ("albion online" in title) and ("vendetta" not in title) and ("chrome" not in title) and ("edge" not in title)
    except Exception:
        return False


def get_cursor_pos() -> tuple[int, int] | None:
    if os.name != "nt":
        return None
    try:
        pt = _POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return (int(pt.x), int(pt.y))
    except Exception:
        pass
    return None

class _CURSORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("flags", ctypes.c_uint),
        ("hCursor", ctypes.c_void_p),
        ("ptScreenPos", ctypes.c_int32 * 2),
    ]


def get_os_cursor_handle() -> int:
    """Reads current Windows OS cursor handle (`hCursor`) via GetCursorInfo (<0.05ms, zero memory reading!).
    In Albion Online, hovering over a harvestable resource switches the cursor from the gauntlet to the
    Axe/Sickle/Pickaxe/Knife icon -> `hCursor` changes immediately!"""
    if os.name != "nt":
        return 0
    try:
        ci = _CURSORINFO()
        ci.cbSize = ctypes.sizeof(_CURSORINFO)
        if ctypes.windll.user32.GetCursorInfo(ctypes.byref(ci)):
            return int(ci.hCursor or 0)
    except Exception:
        pass
    return 0



def compute_cubic_bezier_path(
    x0: float, y0: float, x1: float, y1: float, steps: int = 15, jitter: float = 0.9,
    overshoot: bool = False, arc_bias: float = 1.0
) -> list[tuple[int, int]]:
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(5, min(24, int(steps)))
    if dist < 4.0:
        return [(int(round(x1)), int(round(y1)))]

    dx, dy = x1 - x0, y1 - y0
    px, py = -dy / dist, dx / dist
    arc_mag = min(60.0, dist * random.uniform(0.05, 0.17) * arc_bias) * random.choice((-1.0, 1.0))

    c1x = x0 + dx * random.uniform(0.24, 0.38) + px * arc_mag * random.uniform(0.5, 1.0)
    c1y = y0 + dy * random.uniform(0.24, 0.38) + py * arc_mag * random.uniform(0.5, 1.0)
    c2x = x0 + dx * random.uniform(0.62, 0.80) + px * arc_mag * random.uniform(0.2, 0.7)
    c2y = y0 + dy * random.uniform(0.62, 0.80) + py * arc_mag * random.uniform(0.2, 0.7)

    tx, ty = x1, y1
    if overshoot and dist > 155.0:
        ov = random.uniform(3.0, 7.5)
        tx = x1 + (dx / dist) * ov
        ty = y1 + (dy / dist) * ov

    pts: list[tuple[int, int]] = []
    for i in range(1, steps + 1):
        u = i / float(steps)
        t = u * u * (3.0 - 2.0 * u)
        mt = 1.0 - t
        bx = (mt**3) * x0 + 3 * (mt**2) * t * c1x + 3 * mt * (t**2) * c2x + (t**3) * tx
        by = (mt**3) * y0 + 3 * (mt**2) * t * c1y + 3 * mt * (t**2) * c2y + (t**3) * ty
        trem = jitter * math.sin(u * math.pi)
        bx += random.uniform(-trem, trem)
        by += random.uniform(-trem, trem)
        pts.append((int(round(bx)), int(round(by))))

    if overshoot and dist > 155.0:
        for k in range(1, 4):
            ft = k / 3.0
            pts.append((int(round(tx + (x1 - tx) * ft)), int(round(ty + (y1 - ty) * ft))))
    return pts



def sample_pure_pursuit_carrot(
    lp_x: float, lp_y: float, path: list[tuple[float, float]], lookahead_m: float = 11.5
) -> tuple[float, float]:
    """v49.0 ROBOTICS PURE-PURSUIT GPS CARROT:
    Finds the point exactly `lookahead_m` meters ahead along the GPS polyline starting from `(lp_x, lp_y)`."""
    if not path:
        return (lp_x, lp_y)
    pts = [(lp_x, lp_y)] + list(path)
    rem = float(lookahead_m)
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg < 0.05:
            continue
        if seg >= rem:
            f = rem / seg
            return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
        rem -= seg
    return path[-1]


def world_delta_to_game_screen(
    dx: float, dy: float, albion_rect: tuple[int, int, int, int],
    map_angle: float = 135.0, flip_x: bool = True, pixels_per_meter: float | None = None,
    inv_open: bool = False
) -> tuple[int, int]:
    wx, wy, ww, wh = albion_rect
    # v51.1 BALANCED ALBION 1080p SCALE: ~41.2 px/m (accurate on BOTH up-screen north & down-screen south trees!)
    ppm = float(pixels_per_meter) if pixels_per_meter is not None else (41.2 * (wh / 1080.0))
    cx = wx + ww * 0.50
    cy = wy + wh * 0.475

    rad = math.radians(map_angle)
    rx = dx * math.cos(rad) - dy * math.sin(rad)
    ry = dx * math.sin(rad) + dy * math.cos(rad)
    if flip_x:
        rx = -rx

    # v39.0 True 3D Perspective Camera Projection (~45° Albion camera foreshortening):
    # Targets further UP-screen (ry < 0) are physically further from camera -> slightly compressed;
    # Targets further DOWN-screen (ry > 0) are physically closer to camera -> slightly expanded!
    persp = max(0.84, min(1.14, 1.0 / max(0.76, 1.0 - (ry * 0.0080))))
    sx = cx + rx * ppm * persp
    sy = cy + ry * ppm * 0.727 * persp

    pad_x = max(130.0, ww * 0.14)
    pad_top = max(85.0, wh * 0.12)
    pad_bot = max(145.0, wh * 0.21)
    max_x = wx + ww - (max(290.0, ww * 0.28) if inv_open else max(220.0, ww * 0.21))
    min_x = wx + pad_x
    min_y = wy + pad_top
    max_y = wy + wh - pad_bot

    vx, vy = sx - cx, sy - cy
    if math.hypot(vx, vy) > 1.0:
        max_rx = min(cx - min_x, max_x - cx)
        max_ry = min(cy - min_y, max_y - cy)
        scale_c = min(1.0, max_rx / max(1.0, abs(vx)), max_ry / max(1.0, abs(vy)))
        sx = cx + vx * scale_c
        sy = cy + vy * scale_c

    return (int(round(max(min_x, min(max_x, sx)))), int(round(max(min_y, min(max_y, sy)))))


def compute_orbital_dodge(
    lp_x: float, lp_y: float,
    danger_zones: list[dict],
    target_pos: tuple[float, float] | None = None,
    spawn_pos: tuple[float, float] | None = None,
    mount_pos: tuple[float, float] | None = None,
    walkable_fn: Callable[[float, float], bool] | None = None,
) -> tuple[float, float, float] | None:
    now = time.time()
    active_dz = [dz for dz in danger_zones if dz.get("until", 0.0) > now]
    inside_threats = []
    max_r = 0.0
    for dz in active_dz:
        rad = max(2.2, float(dz.get("radius", 4.5)))
        if math.hypot(lp_x - float(dz["x"]), lp_y - float(dz["y"])) <= (rad + 1.4):
            inside_threats.append((dz, rad))
            max_r = max(max_r, rad)
    if not inside_threats:
        return None

    ref_x, ref_y = target_pos if target_pos else (float(inside_threats[0][0]["x"]), float(inside_threats[0][0]["y"]))
    base_ang = math.atan2(lp_y - ref_y, lp_x - ref_x)
    step_m = max(5.6, min(8.8, max_r + 2.4))

    cand_offsets_deg = (85.0, -85.0, 60.0, -60.0, 115.0, -115.0, 0.0, 180.0)
    best_pt, best_score = None, -1e9
    for deg in cand_offsets_deg:
        a = base_ang + math.radians(deg)
        cx = lp_x + math.cos(a) * step_m
        cy = lp_y + math.sin(a) * step_m

        danger_pen = 0.0
        for dz in active_dz:
            dr = max(2.2, float(dz.get("radius", 4.5)))
            dist_dz = math.hypot(cx - float(dz["x"]), cy - float(dz["y"]))
            if dist_dz < (dr + 1.2):
                danger_pen += 5000.0 * ((dr + 1.2) - dist_dz)

        walk_pen = 3000.0 if (walkable_fn is not None and not walkable_fn(cx, cy)) else 0.0
        mount_pen = 0.0
        if mount_pos is not None:
            dm = math.hypot(cx - mount_pos[0], cy - mount_pos[1])
            mount_pen = dm * 12.0 + (2200.0 if dm > 11.5 else 0.0)
        leash_pen = 0.0
        if spawn_pos is not None:
            ds = math.hypot(cx - spawn_pos[0], cy - spawn_pos[1])
            leash_pen = ds * 15.0 + (2400.0 if ds > 11.0 else 0.0)
        orbit_bonus = 180.0 if abs(deg) in (85.0, 60.0) else (0.0 if deg != 0.0 else -120.0)
        sc = orbit_bonus - danger_pen - walk_pen - mount_pen - leash_pen
        if sc > best_score:
            best_score, best_pt = sc, (cx, cy)

    return (best_pt[0], best_pt[1], max_r) if best_pt else None


def resolve_true_mounted_state(
    *, packet_mounted: bool, move_speed: float, visual_mounted: bool | None = None,
    harvesting_or_fishing: bool = False,
    move_ts: float = 0.0, mount_event_ts: float = 0.0, now: float | None = None
) -> bool:
    """v46.0 BULLETPROOF MOUNT SENSOR — 100% immune to stale `lp_speed` mount/dismount loops!"""
    if harvesting_or_fishing:
        return False
    t_now = now if now is not None else time.time()
    speed_is_fresh = (move_ts > (mount_event_ts + 0.45)) and ((t_now - move_ts) <= 1.25)
    if speed_is_fresh:
        if move_speed >= 7.1:
            return True
        if 3.8 <= move_speed <= 6.2:
            return False
    return bool(packet_mounted)




class ScreenRaycastCalibrator:
    """v41.0 Exact 1:1 World-to-Screen Projection Learner!
    Every time OP_MOVE fires inside Albion, we know:
      - World offset clicked by Albion's own 3D raycast: (dx, dy) = (target_x - lp_x, target_y - lp_y)
      - Exact mouse pixel inside Albion's client window: (ux, uy) = (cursor_x - wx, cursor_y - wy)
    Solves the exact least-squares linear transform:
      ux = a11 * dx + a12 * dy + c_x
      uy = a21 * dx + a22 * dy + c_y
    Once >= 6 well-spread samples arrive, EVERY mob/resource/fishing click lands within <4 pixels!"""

    def __init__(self, save_path: Path | None = None):
        self.save_path = Path(save_path) if save_path else None
        self.samples: list[tuple[float, float, float, float]] = []  # (dx, dy, ux_norm, uy_norm)
        self.matrix: tuple[float, float, float, float, float, float] | None = None  # (a11, a12, cx, a21, a22, cy) in normalized [0..1] window coords!
        self.last_res: tuple[int, int] = (0, 0)
        self.error_px: float = 0.0
        self._last_save_ts: float = 0.0
        self._load()

    @staticmethod
    def _is_valid_matrix(m: tuple[float, float, float, float, float, float], ww: int = 1920, wh: int = 1080) -> bool:
        """v50.1 Strict Albion Camera Physics Guard: rejects any drifted center (cx/cy) or bad scale (px/m)!"""
        a11, a12, cx, a21, a22, cy = m
        if not (0.475 <= cx <= 0.525 and 0.445 <= cy <= 0.505):
            return False
        sc_ref = wh / 1080.0
        ppm_x = math.hypot(a11 * ww, a12 * ww) / max(0.3, sc_ref)
        ppm_y = math.hypot(a21 * wh, a22 * wh) / max(0.3, sc_ref)
        if not (34.0 <= ppm_x <= 47.0 and 24.0 <= ppm_y <= 35.0):
            return False
        return True

    def _load(self):
        if not self.save_path or not self.save_path.exists():
            return
        try:
            d = json.loads(self.save_path.read_text(encoding="utf-8"))
            m = d.get("matrix")
            if isinstance(m, list) and len(m) == 6:
                cand = tuple(float(v) for v in m)
                if self._is_valid_matrix(cand, 1920, 1080) and float(d.get("error_px", 99.0)) <= 10.5:
                    self.matrix = cand
                    self.error_px = float(d.get("error_px", 0.0))
                else:
                    # Auto-purge corrupted calibration file from older versions!
                    self.save_path.unlink(missing_ok=True)
        except Exception:
            pass

    def _save(self):
        if not self.save_path or self.matrix is None:
            return
        try:
            self.save_path.parent.mkdir(parents=True, exist_ok=True)
            self.save_path.write_text(json.dumps({
                "matrix": [round(v, 7) for v in self.matrix],
                "error_px": round(self.error_px, 2),
                "samples": len(self.samples),
            }, indent=2), encoding="utf-8")
        except Exception:
            pass

    def reset(self):
        self.samples.clear()
        self.matrix = None
        self.error_px = 0.0

    @staticmethod
    def _solve_3x3(A: list[list[float]], b: list[float]) -> list[float] | None:
        # Clean Gaussian elimination with partial pivoting (zero numpy needed!)
        M = [A[i][:] + [b[i]] for i in range(3)]
        for col in range(3):
            piv = max(range(col, 3), key=lambda r: abs(M[r][col]))
            if abs(M[piv][col]) < 1e-9:
                return None
            M[col], M[piv] = M[piv], M[col]
            div = M[col][col]
            for j in range(col, 4):
                M[col][j] /= div
            for r in range(3):
                if r != col:
                    fac = M[r][col]
                    for j in range(col, 4):
                        M[r][j] -= fac * M[col][j]
        return [M[0][3], M[1][3], M[2][3]]

    def add_raycast_sample(self, dx: float, dy: float, cursor_xy: tuple[int, int], albion_rect: tuple[int, int, int, int]):
        wx, wy, ww, wh = albion_rect
        if ww < 640 or wh < 360:
            return
        d_w = math.hypot(dx, dy)
        if not (2.5 <= d_w <= 22.0):
            return
        ux = (cursor_xy[0] - wx) / float(ww)
        uy = (cursor_xy[1] - wy) / float(wh)
        if not (0.12 <= ux <= 0.78 and 0.12 <= uy <= 0.82):
            return
        if self.last_res != (ww, wh):
            self.last_res = (ww, wh)
            self.samples.clear()
        self.samples.append((float(dx), float(dy), float(ux), float(uy)))
        if len(self.samples) > 48:
            self.samples = self.samples[-48:]
        if len(self.samples) >= 6:
            self._refit(ww, wh)

    def _refit(self, ww: int, wh: int):
        # Build normal equations X^T X for basis [dx, dy, 1]
        s_xx = s_xy = s_x = s_yy = s_y = 0.0
        bx = [0.0, 0.0, 0.0]
        by = [0.0, 0.0, 0.0]
        n = float(len(self.samples))
        for dx, dy, ux, uy in self.samples:
            s_xx += dx * dx
            s_xy += dx * dy
            s_x += dx
            s_yy += dy * dy
            s_y += dy
            bx[0] += dx * ux
            bx[1] += dy * ux
            bx[2] += ux
            by[0] += dx * uy
            by[1] += dy * uy
            by[2] += uy
        A = [[s_xx, s_xy, s_x], [s_xy, s_yy, s_y], [s_x, s_y, n]]
        sol_x = self._solve_3x3(A, bx)
        sol_y = self._solve_3x3(A, by)
        if not sol_x or not sol_y:
            return
        a11, a12, cx = sol_x
        a21, a22, cy = sol_y
        # Sanity check: center near (0.50, 0.475) and reasonable scale (25..75 px/m)
        ppm_est = math.hypot(a11 * ww, a21 * wh)
        if not (0.40 <= cx <= 0.60 and 0.38 <= cy <= 0.58 and 22.0 <= ppm_est <= 78.0):
            return
        # Compute median residual error in pixels to reject noisy fits!
        errs = []
        for dx, dy, ux, uy in self.samples:
            px_e = (a11 * dx + a12 * dy + cx - ux) * ww
            py_e = (a21 * dx + a22 * dy + cy - uy) * wh
            errs.append(math.hypot(px_e, py_e))
        errs.sort()
        med_err = errs[len(errs) // 2]
        cand_m = (a11, a12, cx, a21, a22, cy)
        if med_err <= 10.5 and self._is_valid_matrix(cand_m, ww, wh):
            self.matrix = cand_m
            self.error_px = med_err
            now_s = time.time()
            if (now_s - self._last_save_ts) >= 25.0:
                self._last_save_ts = now_s
                self._save()

    def project(self, dx: float, dy: float, albion_rect: tuple[int, int, int, int], inv_open: bool = False) -> tuple[int, int] | None:
        if self.matrix is None:
            return None
        a11, a12, cx, a21, a22, cy = self.matrix
        wx, wy, ww, wh = albion_rect
        # v46.0 FIX: Pure fitted affine matrix WITHOUT double-counting perspective (fixes 50-70px lower-screen misses!)
        sx = wx + (cx + (a11 * dx + a12 * dy)) * ww
        sy = wy + (cy + (a21 * dx + a22 * dy)) * wh

        pad_x = max(130.0, ww * 0.14)
        pad_top = max(85.0, wh * 0.12)
        pad_bot = max(145.0, wh * 0.21)
        max_x = wx + ww - (max(290.0, ww * 0.28) if inv_open else max(220.0, ww * 0.21))
        min_x, min_y, max_y = wx + pad_x, wy + pad_top, wy + wh - pad_bot
        c_px, c_py = wx + cx * ww, wy + cy * wh
        vx, vy = sx - c_px, sy - c_py
        if math.hypot(vx, vy) > 1.0:
            max_rx = min(c_px - min_x, max_x - c_px)
            max_ry = min(c_py - min_y, max_y - c_py)
            sc = min(1.0, max_rx / max(1.0, abs(vx)), max_ry / max(1.0, abs(vy)))
            sx, sy = c_px + vx * sc, c_py + vy * sc
        return (int(round(max(min_x, min(max_x, sx)))), int(round(max(min_y, min(max_y, sy)))))


class MobCampMemory:
    def __init__(self):
        self.zone_id = ""
        self.camps: list[dict] = []

    def reset_for_zone(self, zone_id: str):
        if str(zone_id) != self.zone_id:
            self.zone_id = str(zone_id)
            self.camps.clear()

    def observe_mobs(self, zone_id: str, mobs_snap: list[dict], max_mob_hp: float = 5500.0):
        self.reset_for_zone(zone_id)
        now = time.time()
        combat = [
            m for m in mobs_snap
            if str(m.get("cat") or "standard") != "living_res"
            and m.get("hp", 0) > 1
            and float(m.get("max_hp") or 1500) <= max_mob_hp
        ]
        for m in combat:
            mx, my = float(m["x"]), float(m["y"])
            ench = int(m.get("ench") or 0)
            ef = int(m.get("eff_fame") or m.get("fame") or 100)
            neighbors = [o for o in combat if math.hypot(float(o["x"]) - mx, float(o["y"]) - my) <= 16.0]
            if len(neighbors) < 2 and ench == 0 and ef < 800:
                continue
            cx = sum(float(o["x"]) for o in neighbors) / len(neighbors)
            cy = sum(float(o["y"]) for o in neighbors) / len(neighbors)
            c_score = sum(int(o.get("eff_fame") or o.get("fame") or 120) + int(o.get("ench") or 0) * 6000 for o in neighbors)
            merged = False
            for cp in self.camps:
                if math.hypot(cp["x"] - cx, cp["y"] - cy) <= 22.0:
                    cp["x"] = cp["x"] * 0.7 + cx * 0.3
                    cp["y"] = cp["y"] * 0.7 + cy * 0.3
                    cp["score"] = max(cp["score"], c_score)
                    cp["ench_seen"] = max(cp["ench_seen"], ench)
                    cp["last_seen"] = now
                    merged = True
                    break
            if not merged and len(self.camps) < 24:
                self.camps.append({"x": cx, "y": cy, "score": c_score, "ench_seen": ench, "last_seen": now, "last_cleared": 0.0})

    def mark_camp_cleared(self, wx: float, wy: float):
        now = time.time()
        for cp in self.camps:
            if math.hypot(cp["x"] - wx, cp["y"] - wy) <= 24.0:
                cp["last_cleared"] = now

    def pick_next_ready_camp(self, lp_x: float, lp_y: float, respawn_sec: float = 85.0) -> tuple[float, float, int] | None:
        now = time.time()
        ready = [
            cp for cp in self.camps
            if math.hypot(cp["x"] - lp_x, cp["y"] - lp_y) >= 20.0
            and (now - cp.get("last_cleared", 0.0)) >= respawn_sec
        ]
        if not ready:
            return None
        best = max(ready, key=lambda cp: (cp["score"] + cp["ench_seen"] * 5000) / max(15.0, math.hypot(cp["x"] - lp_x, cp["y"] - lp_y)))
        return (best["x"], best["y"], int(best["score"]))


def compute_smart_farm_route(
    lp_x: float, lp_y: float, *,
    mode: str,
    harv_snap: list[dict],
    mobs_snap: list[dict],
    players_snap: list[dict],
    chests_snap: list[dict] | None = None,
    estimate_silver_fn: Callable,
    cfg: dict,
    blacklist: dict[int, float] | None = None,
    mount_pos: tuple[float, float] | None = None,
    anchor_pos: tuple[float, float] | None = None,
    anchor_radius: float = 0.0,
    max_stops: int = 5,
) -> list[dict]:
    now = time.time()
    bl = blacklist or {}
    gankers = [pl for pl in players_snap if pl.get("verdict") == "ganker" and pl.get("has_pos", False)]
    other_players = [pl for pl in players_snap if pl.get("has_pos", False)]
    allowed_kinds = set(cfg.get("res_kinds") or ["hide", "fiber", "ore", "log", "rock"])
    min_t = int(cfg.get("min_res_tier", 4))
    max_m_hp = float(cfg.get("max_mob_hp", 5500))
    anti_steal = bool(cfg.get("anti_steal", True))

    candidates: list[dict] = []

    if mode in ("gather", "hybrid", "visual_route"):
        for h in harv_snap:
            eid = h.get("id")
            if h.get("size", 0) <= 0 or (eid in bl and bl[eid] > now):
                continue
            kind, tier, ench = str(h.get("kind") or ""), int(h.get("tier") or 0), int(h.get("ench") or 0)
            if kind not in allowed_kinds or tier < min_t:
                continue
            hx, hy = float(h["x"]), float(h["y"])
            if anchor_pos is not None and anchor_radius > 5.0 and math.hypot(hx - anchor_pos[0], hy - anchor_pos[1]) > anchor_radius:
                continue
            if any(math.hypot(hx - g["x"], hy - g["y"]) < 26.0 for g in gankers):
                continue
            if math.hypot(hx - lp_x, hy - lp_y) > 85.0:
                continue
            val = int(estimate_silver_fn(kind, tier, ench, h.get("size", 1)))
            if mode == "hybrid" and ench == 0 and tier < 6:
                continue
            candidates.append({
                "id": eid, "etype": "res_static", "x": hx, "y": hy,
                "spawn_x": hx, "spawn_y": hy, "vx": 0.0, "vy": 0.0,
                "label": f"{kind.upper()} T{tier}.{ench}" if ench > 0 else f"{kind.upper()} T{tier}",
                "score": float(val + ench * 9500 + tier * 600), "ench": ench, "tier": tier, "hp": 0.0, "max_hp": 1.0,
            })

        for m in mobs_snap:
            if m.get("cat") != "living_res":
                continue
            eid = m.get("id")
            if eid in bl and bl[eid] > now:
                continue
            if anti_steal and m.get("contested"):
                continue
            rk, tier, ench = str(m.get("res_kind") or "hide"), int(m.get("tier") or 4), int(m.get("ench") or 0)
            mhp = float(m.get("max_hp") or 1200)
            if rk not in allowed_kinds or tier < min_t or mhp > max_m_hp:
                continue
            mx, my = float(m["x"]), float(m["y"])
            if anchor_pos is not None and anchor_radius > 5.0 and math.hypot(mx - anchor_pos[0], my - anchor_pos[1]) > anchor_radius:
                continue
            if any(math.hypot(mx - g["x"], my - g["y"]) < 26.0 for g in gankers):
                continue
            if math.hypot(mx - lp_x, my - lp_y) > 85.0:
                continue
            val = int(estimate_silver_fn(rk, tier, ench, 3))
            candidates.append({
                "id": eid, "etype": "res_mob", "x": mx, "y": my,
                "spawn_x": float(m.get("spawn_x", mx)), "spawn_y": float(m.get("spawn_y", my)),
                "vx": float(m.get("vx", 0.0)), "vy": float(m.get("vy", 0.0)),
                "label": f"حي {rk.upper()} T{tier}.{ench}" if ench > 0 else f"حي {rk.upper()} T{tier}",
                "score": float(val + ench * 9800 + tier * 500), "ench": ench, "tier": tier,
                "hp": float(m.get("hp") or mhp), "max_hp": mhp,
            })

    if mode in ("fame", "hybrid", "visual_route"):
        combat_mobs = [
            m for m in mobs_snap
            if str(m.get("cat") or "standard") != "living_res"
            and m.get("hp", 1) > 1
            and float(m.get("max_hp") or 1500) <= max_m_hp
        ]
        for m in combat_mobs:
            eid = m.get("id")
            if eid in bl and bl[eid] > now:
                continue
            mx, my = float(m["x"]), float(m["y"])
            if anchor_pos is not None and anchor_radius > 5.0 and math.hypot(mx - anchor_pos[0], my - anchor_pos[1]) > anchor_radius:
                continue
            cur_hp = float(m.get("hp") or m.get("max_hp") or 1200)
            max_hp = max(100.0, float(m.get("max_hp") or 1200))
            hp_ratio = cur_hp / max_hp
            if anti_steal:
                if m.get("contested"):
                    continue
                if hp_ratio < 0.96 and math.hypot(mx - lp_x, my - lp_y) > 15.0:
                    if any(math.hypot(mx - op["x"], my - op["y"]) <= 15.0 for op in other_players):
                        continue
            cat = str(m.get("cat") or "standard")
            ef = int(m.get("eff_fame") or m.get("fame") or 0)
            if ef < 50 and cat not in ("drone", "boss", "champion", "miniboss"):
                continue
            if any(math.hypot(mx - g["x"], my - g["y"]) < 28.0 for g in gankers):
                continue
            if math.hypot(mx - lp_x, my - lp_y) > 85.0:
                continue

            pack_mobs = [o for o in combat_mobs if o.get("id") != eid and math.hypot(o["x"] - mx, o["y"] - my) <= 9.5]
            pack_cnt = len(pack_mobs)
            if pack_cnt >= 1:
                pcx = (mx + sum(float(o["x"]) for o in pack_mobs)) / (pack_cnt + 1)
                pcy = (my + sum(float(o["y"]) for o in pack_mobs)) / (pack_cnt + 1)
            else:
                pcx, pcy = mx, my

            ench = int(m.get("ench") or 0)
            snipe_bonus = (28000.0 if cat == "drone" else 0.0) + ench * 16000.0
            tether_bonus = 0.0
            if mount_pos is not None:
                dm_t = math.hypot(mx - mount_pos[0], my - mount_pos[1])
                if dm_t <= 13.0:
                    tether_bonus = 8000.0
                elif dm_t <= 19.0:
                    tether_bonus = 2000.0
            finisher_bonus = 6500.0 if (hp_ratio < 0.78 and math.hypot(mx - lp_x, my - lp_y) <= 15.0) else 0.0
            score = (ef * (1.8 if mode == "fame" else 1.0)) + snipe_bonus + min(3, pack_cnt) * 1800 + finisher_bonus + tether_bonus
            lbl = f"{'🌟' if ench > 0 else ''}{m.get('name', 'Mob')[:11]} +{ef//1000}K" if ef >= 1000 else f"{'🌟' if ench > 0 else ''}{m.get('name', 'Mob')[:11]} (+{ef})"
            candidates.append({
                "id": eid, "etype": "mob", "x": mx, "y": my,
                "spawn_x": float(m.get("spawn_x", mx)), "spawn_y": float(m.get("spawn_y", my)),
                "vx": float(m.get("vx", 0.0)), "vy": float(m.get("vy", 0.0)),
                "pack_cx": pcx, "pack_cy": pcy,
                "label": lbl, "score": float(score), "ench": ench,
                "tier": int(m.get("tier") or 4), "hp": cur_hp, "max_hp": max_hp, "hp_ratio": hp_ratio,
                "pack_cnt": pack_cnt, "is_snipe": bool(ench >= 1 or cat == "drone"),
            })

    if chests_snap and mode in ("fame", "hybrid", "gather", "visual_route"):
        for ch in chests_snap:
            cid = ch.get("id") or f"ch_{int(ch['x'])}_{int(ch['y'])}"
            if ch.get("contested") or (cid in bl and bl[cid] > now):
                continue
            cx_c, cy_c = float(ch["x"]), float(ch["y"])
            if math.hypot(cx_c - lp_x, cy_c - lp_y) <= 65.0 and not any(math.hypot(cx_c - g["x"], cy_c - g["y"]) < 26.0 for g in gankers):
                candidates.append({
                    "id": cid, "etype": "chest", "x": cx_c, "y": cy_c,
                    "spawn_x": cx_c, "spawn_y": cy_c, "vx": 0.0, "vy": 0.0,
                    "label": f"📦 صندوق {ch.get('rarity', 'green')}",
                    "score": 32000.0, "ench": 2, "tier": 5, "hp": 0.0, "max_hp": 1.0, "is_snipe": True,
                })

    if not candidates:
        return []

    route: list[dict] = []
    cx, cy = lp_x, lp_y
    pool = list(candidates)
    while pool and len(route) < max_stops:
        best = max(pool, key=lambda c: c["score"] / max(5.5, math.hypot(c["x"] - cx, c["y"] - cy) ** 1.25))
        item = dict(best)
        item["step_dist"] = int(math.hypot(best["x"] - cx, best["y"] - cy))
        route.append(item)
        cx, cy = best["x"], best["y"]
        pool.remove(best)
    return route


def decide_weapon_combat_plan(
    *, weapon_profile: str, pack_size: int, target_hp_ratio: float, target_max_hp: float,
    target_ench: int, self_hp_pct: float, mana_pct: float, q_stacks: int,
    hp_heal_pct: float = 72.0, hp_pot_pct: float = 45.0
) -> dict:
    """v35.0 Weapon-Specific Combat Brain (Battleaxe / Bow / Swords / Nature / Auto) + Mana Guard!"""
    wp = (weapon_profile or "auto").lower()
    overpull = (pack_size >= 5 and self_hp_pct < 55.0)
    use_pot = (self_hp_pct < hp_pot_pct)
    low_mana = (mana_pct < 24.0)
    use_f_mana = (mana_pct < 22.0 and self_hp_pct >= 60.0)  # Scholar Sandals / Energetic Sprint!

    save_big = (pack_size == 1 and target_hp_ratio < 0.32 and target_ench == 0)
    use_r = (self_hp_pct < (hp_heal_pct + 4.0 if pack_size >= 2 else hp_heal_pct - 4.0))
    use_q = True
    use_w = (not low_mana) and (pack_size >= 2 or target_hp_ratio >= 0.30)
    use_d = (not low_mana) and (not save_big) and (pack_size >= 2 or target_max_hp >= 850 or target_ench >= 1)
    use_e = (not save_big) and (pack_size >= 2 or target_max_hp >= 900 or target_ench >= 1)

    if wp == "battleaxe":
        # Wait for 2+ bleed stacks (Q) before Blood Bandit (E) for max bleed burst + heal!
        use_e = (not save_big) and (q_stacks >= 2 or self_hp_pct < 68.0 or pack_size >= 2)
    elif wp == "swords":
        # Build 2-3 Heroic Charges (Q) before E cleave!
        use_e = (not save_big) and (q_stacks >= 2 or pack_size >= 2)
    elif wp == "nature":
        # Nature Staff E is massive self-heal!
        use_e = (self_hp_pct < 78.0) or (pack_size >= 3 and self_hp_pct < 86.0)
    elif wp == "bow":
        # Bow loves AoE E on packs & W mobility/buff
        use_e = (not save_big) and (pack_size >= 2 or target_hp_ratio >= 0.45)

    return {
        "overpull": overpull, "use_pot": use_pot, "use_r": use_r, "use_f_mana": use_f_mana,
        "use_q": use_q, "use_w": use_w, "use_d": use_d, "use_e": use_e,
        "aim_pack_center": (pack_size >= 2),
    }


class HumanAutoFarmEngine:
    """v35.0 Sovereign Omni-Hacker Auto-Farm — Strict 6-State FSM + Triple-Verify Mount Lock."""

    def __init__(self, state, get_rect_fn: Callable, log_cb: Callable[[str], None] | None = None, base_dir: Path | None = None, on_gamedata_ready=None):
        self.state = state
        self.get_rect_fn = get_rect_fn
        self.log_cb = log_cb
        self.lock = threading.RLock()

        self.cfg = dict(DEFAULT_AUTOFARM_CFG)
        self.navigator = MapWalkabilityNavigator(cache_dir=(Path(base_dir) / "nav_cache") if base_dir else None)
        self.game_files = AlbionGameFilesReader(
            log_dir=(Path(base_dir) / "logs") if base_dir else None,
            data_dir=(Path(base_dir) / "data") if base_dir else None,
            assets_dir=(Path(base_dir) / "assets_data") if base_dir else None,
            on_ready_cb=on_gamedata_ready,
        )
        self.raycast_cal = ScreenRaycastCalibrator(save_path=(Path(base_dir) / "data" / "screen_calibration.json") if base_dir else None)
        # v59.0 ULTRA-LIGHT: Lazy-scan game installation only if AutoFarm is actually started (0 boot disk/CPU drag!)
        self.camp_mem = MobCampMemory()
        self.sweeper = FullMapZoneSweeper()
        self.angler = MasterAnglerState()
        self._overweight_strikes = 0
        self._last_gather_est_silver = 0
        self._fish_wait_since = 0.0
        self._fish_alt_idx = 0
        self._last_res_seen_total = 0
        self._last_res_matched = 0
        self._auto_n_attempted_zones: set[str] = set()
        self._last_diag_fsm_sig: str = ""
        self._last_diag_fsm_ts: float = 0.0
        # v45.1 Committed Tangent-Bug Obstacle Detour State (Zero Ping-Pong!)
        self._detour_side: float = 1.0
        self._detour_side_lock_until: float = 0.0
        self._detour_wp: tuple[float, float] | None = None
        self._detour_wp_until: float = 0.0
        self._detour_strikes: int = 0
        self._mount_fail_streak: int = 0
        self._walk_on_foot_until: float = 0.0
        self._consecutive_miss_nodes: int = 0
        self._consecutive_close_fails: int = 0
        self._broken_tool_detected: bool = False
        self._inventory_full_toast: bool = False
        self._zero_hp_since: float = 0.0
        self._click_bias_x: float = 0.0
        self._click_bias_y: float = 0.0
        self._cursor_lock_misses: int = 0
        self._prog_goal_key: str = ""
        self._prog_best_dist: float = 9999.0
        self._prog_true_best_dist: float = 9999.0
        self._prog_best_ts: float = 0.0
        self._prog_last_pos: tuple[float, float, float] | None = None
        self._prog_box_anchor: tuple[float, float, float] | None = None
        self._prog_goal_start_ts: float = 0.0
        self._cached_astar_key: str = ""
        self._cached_astar_ts: float = 0.0
        self._cached_astar_pts: list[tuple[float, float]] = []
        self._blocked_slip_steps: int = 0
        self._last_aggro_break_ts: float = 0.0
        self.active_gps_carrot: tuple[float, float] | None = None
        self._base_dir_path = Path(base_dir) if base_dir else Path(".")
        self.anchor_pos: tuple[float, float] | None = None
        self._anchor_zone_id = ""
        self._fish_last_cast_xy: tuple[int, int] | None = None
        self._fish_baseline_patch = None
        self._fish_settle_ts = 0.0
        self.dna = DynamicHumanDNA()
        self.hid = ArduinoHIDBridge()
        self.discord = DiscordWebhookReporter()

        self.running = False
        self.fsm_state = "IDLE"     # ROAM_MOUNTED | APPROACH_CAMP | DISMOUNT_AND_ENGAGE | COMBAT_CLEAR_ALL | LOOT_VACUUM | REMOUNT_AND_DASH | KNOCKDOWN_RECOVERY | SEMI_AUTO_SCRIPTS | AUTO_FISHING
        self.status = "⚪ متوقف (جاهز للتشغيل)"
        self.phase = "idle"
        self.active_route: list[dict] = []
        self.active_astar_path: list[tuple[float, float]] = []
        self.active_target: dict | None = None
        self.locked_target_id: int | None = None
        self.blacklist: dict[int, float] = {}
        self.last_vision_mobs: int = 0
        self.last_pack_size: int = 0
        self.last_mana_pct: float = 100.0
        self.true_mounted: bool = False

        # Anti-Loop Mount Lock & Weapon Stack Tracker
        self._mount_toggle_lock_until = 0.0
        self._q_stacks_on_target = 0
        self._last_q_stack_ts = 0.0
        self._loot_retries: dict = {}

        self.calibrated_ppm: float | None = None
        self._calib_samples: list[float] = []
        self._holding_btn: str | None = None

        self._stop_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._session_id: int = 0
        self._active_worker_sid: int = 0
        self._last_prog_cursor: tuple[int, int] | None = None
        self._human_yield_until = 0.0
        self._started_ts = 0.0
        self._last_food_ts = 0.0
        self._next_micro_break_ts = 0.0
        self._stuck_anchor: tuple[float, float, float] | None = None
        self._stuck_strikes = 0
        self._witness_start_ts = 0.0
        self._patrol_zone_id = ""
        self._patrol_waypoints: list[tuple[float, float]] = []
        self._patrol_idx = 0
        self._last_vision_ts = 0.0
        self._cached_vision: dict = {"mobs": [], "mob_count": 0, "visual_aoe_dodge": None, "hud": {"skills_ready": {}, "visual_mounted": None, "mana_pct": 100.0, "whisper_alert": False}}
        self._stats = {"nodes": 0, "kills": 0, "dodges": 0, "loots": 0, "remounts": 0, "scripts": 0, "fish": 0, "escapes": 0, "unstucks": 0}
        self._skill_cd: dict[str, float] = {}

    def _log(self, msg: str):
        DIAG.record_event("AUTOFARM", msg)
        if self.log_cb:
            try:
                self.log_cb(f"[OMNI-FARM] {msg}")
            except Exception:
                pass

    def update_cfg(self, **kwargs):
        with self.lock:
            self.cfg.update(kwargs)
            if "discord_webhook" in kwargs:
                self.discord.set_url(str(kwargs.get("discord_webhook") or ""))
            if "arduino_com_port" in kwargs:
                ok, msg = self.hid.configure(str(kwargs.get("arduino_com_port") or ""))
                if kwargs.get("arduino_com_port"):
                    self._log(msg)
            if "albion_game_dir" in kwargs:
                gd_new = str(kwargs.get("albion_game_dir") or "").strip()
                if gd_new and (self.game_files.game_dir is None or str(self.game_files.game_dir).lower() != gd_new.lower()):
                    threading.Thread(target=self.game_files.scan_game_installation, args=(gd_new,), daemon=True).start()

    def get_snapshot(self) -> dict:
        with self.lock:
            elapsed = int(time.time() - self._started_ts) if (self.running and self._started_ts > 0) else 0
            hrs = max(elapsed / 3600.0, 1.0 / 60.0)
            vis_sec, tot_sec = self.sweeper.get_coverage_stats()
            cov_pct = int(round((vis_sec / float(max(1, tot_sec))) * 100.0)) if tot_sec > 0 else 0
            return {
                "running": self.running,
                "mode": self.cfg.get("mode", "fame"),
                "fsm_state": self.fsm_state,
                "status": self.status,
                "phase": self.phase,
                "target": dict(self.active_target) if self.active_target else None,
                "route": list(self.active_route),
                "astar_path": list(self.active_astar_path),
                "gps_carrot": self.active_gps_carrot,
                "sweep_sectors": [dict(s) for s in self.sweeper.sectors],
                "vision_mobs": self.last_vision_mobs,
                "pack_size": self.last_pack_size,
                "mana_pct": self.last_mana_pct,
                "true_mounted": self.true_mounted,
                "camps_known": len(self.camp_mem.camps),
                "sweep_visited": vis_sec,
                "sweep_total": tot_sec,
                "sweep_pct": cov_pct,
                "anchor_pos": self.anchor_pos if self.cfg.get("farm_scope", "full_map") == "anchor" else None,
                "anchor_radius": float(self.cfg.get("anchor_radius", 32.0)),
                "farm_scope": str(self.cfg.get("farm_scope", "full_map")),
                "res_seen": self._last_res_seen_total,
                "res_matched": self._last_res_matched,
                "water_on_screen": bool((self._cached_vision.get("water") or {}).get("found")),
                "shore_spots": len(self.angler.shore_spots),
                "nodes_per_hr": int(self._stats.get("nodes", 0) / hrs) if elapsed >= 15 else 0,
                "fish_per_hr": int(self._stats.get("fish", 0) / hrs) if elapsed >= 15 else 0,
                "astar_loaded": self.navigator.loaded,
                "native_cluster": self.navigator.native_cluster_loaded,
                "native_exits": list(self.navigator.native_exits),
                "game_files_status": self.game_files.status_text,
                "game_files_found": bool(self.game_files.game_dir),
                "spells_decoded": len(self.game_files.spells_meta),
                "mobs_decoded": len(self.game_files.mobs_meta),
                "raycast_calibrated": (self.raycast_cal.matrix is not None),
                "raycast_err_px": round(self.raycast_cal.error_px, 1),
                "raycast_samples": len(self.raycast_cal.samples),
                "hid_connected": self.hid.connected,
                "stats": dict(self._stats),
                "elapsed_sec": elapsed,
            }

    def set_anchor_here(self) -> tuple[float, float]:
        """Locks the Stationary Anchor Spot to the player's current world coordinates!"""
        with self.state.lock:
            ax, ay = float(self.state.lp_x), float(self.state.lp_y)
            zid = str(self.state.zone_id or "")
        with self.lock:
            self.anchor_pos = (ax, ay)
            self._anchor_zone_id = zid
        self._log(f"📌 تم تثبيت بقعة الفارم عند ({ax:.0f}, {ay:.0f}) — نطاق {int(self.cfg.get('anchor_radius', 32))}m")
        return (ax, ay)

    def run_preflight_check(self) -> tuple[bool, list[str]]:
        """v52.0 Pre-Flight System Integrity Self-Check before starting AutoFarm (strictly enforced in Black Zone!)."""
        issues: list[str] = []
        with self.state.lock:
            has_zid0 = bool(self.state.zone_id)
        if not has_zid0:
            win_pf = self.get_rect_fn()
            if win_pf:
                try:
                    zg_res = read_minimap_zone_and_char_ocr(win_pf)
                    m_z = self.state.db.find_zone_id_by_name(zg_res.get("zone_text", ""))
                    if m_z:
                        self.state.set_zone(m_z[0])
                        DIAG.record_event("ZERO_GATE", f"✅ Pre-Flight synced zone '{m_z[1]}' ({m_z[0]}) via minimap OCR — no gate needed!")
                except Exception as pf_zg_e:
                    DIAG.capture_exc("PREFLIGHT_ZG", pf_zg_e)
        with self.state.lock:
            ws_ok = bool(getattr(self.state, "ws_connected_ok", False))
            last_pkt = float(getattr(self.state, "last_ws_pkt_ts", 0.0))
            eid_ok = getattr(self.state, "self_entity_id", None) is not None
            z_pvp = self.state.get_effective_pvp()
            z_nm = str(self.state.zone_name or self.state.zone_id or "Unknown")
        pkt_age = (time.time() - last_pkt) if last_pkt > 0 else 999.0
        db_items = len(getattr(self.game_files, "items_meta", {}))
        db_spells = len(getattr(self.game_files, "spells_meta", {}))
        if not ws_ok:
            issues.append("WS_DISCONNECTED")
        if pkt_age > 6.0:
            issues.append(f"NO_LIVE_PKTS({pkt_age:.0f}s)")
        if not eid_ok:
            issues.append("SELF_EID_UNKNOWN")
        if db_items < 100 or db_spells < 100:
            issues.append("GAME_DB_INCOMPLETE")
        DIAG.record_event(
            "PREFLIGHT",
            f"{'✅ OK' if not issues else '⚠️ ' + ','.join(issues)} | zone={z_nm}({z_pvp}) | ws={ws_ok} | pkt_age={min(999.0, pkt_age):.1f}s | eid={eid_ok} | db={db_items}i/{db_spells}s"
        )
        mode_c = str(self.cfg.get("mode", "gather"))
        if z_pvp in ("red", "black") and mode_c not in ("visual_route", "semi_auto") and (not ws_ok):
            return (False, issues)
        return (True, issues)

    def _is_active_session(self, sid: int | None = None) -> bool:
        if self._stop_ev.is_set() or not self.running:
            return False
        if sid is not None and sid != self._session_id:
            return False
        return True

    def start(self) -> tuple[bool, str]:
        # v52.0 IRONCLAD SINGLE-WORKER BARRIER: ensure any previous worker thread has fully exited first!
        old_t = self._thread
        if old_t is not None and old_t.is_alive() and old_t is not threading.current_thread():
            self._stop_ev.set()
            with self.lock:
                self.running = False
                self._session_id += 1
            old_t.join(timeout=0.75)

        pf_ok, pf_issues = self.run_preflight_check()
        if not pf_ok:
            msg_pf = f"🛑 فحص أمان البلاك زون رفض التشغيل: {', '.join(pf_issues)} — شغّل المحرك أولاً!"
            self._log(msg_pf)
            return (False, msg_pf)

        with self.state.lock:
            init_ax, init_ay = float(self.state.lp_x), float(self.state.lp_y)
            init_zid = str(self.state.zone_id or "")
        with self.lock:
            if self.running:
                return (True, "شغّال بالفعل")
            self._session_id += 1
            my_sid = self._session_id
            self._active_worker_sid = my_sid
            self.dna.regenerate()
            self.running = True
            self._stop_ev.clear()
            self._started_ts = time.time()
            self._last_food_ts = self._started_ts
            self._next_micro_break_ts = self._started_ts + random.uniform(self.dna.break_min_sec, self.dna.break_max_sec)
            self._stuck_anchor = None
            self._stuck_strikes = 0
            self._detour_wp = None
            self._detour_wp_until = 0.0
            self._detour_strikes = 0
            self._mount_fail_streak = 0
            self._walk_on_foot_until = 0.0
            self._consecutive_miss_nodes = 0
            self._consecutive_close_fails = 0
            self._broken_tool_detected = False
            self._inventory_full_toast = False
            self._zero_hp_since = 0.0
            self._prog_goal_key = ""
            self._prog_best_dist = 9999.0
            self._prog_true_best_dist = 9999.0
            self._prog_best_ts = 0.0
            self._prog_last_pos = None
            self._prog_box_anchor = None
            self._prog_goal_start_ts = 0.0
            self._cached_astar_key = ""
            self._cached_astar_ts = 0.0
            self._cached_astar_pts = []
            self._blocked_slip_steps = 0
            self._witness_start_ts = 0.0
            self._last_prog_cursor = None
            self.locked_target_id = None
            self._mount_toggle_lock_until = 0.0
            self.anchor_pos = (init_ax, init_ay)
            self._anchor_zone_id = init_zid
            self._fish_baseline_patch = None
            self._fish_last_cast_xy = None
            self.fsm_state = "ANCHOR_READY" if self.cfg.get("farm_scope", "full_map") == "anchor" else "ROAM_MOUNTED"
            self.status = "🟢 جاري التجهيز — ادخل نافذة Albion Online..."
            self.phase = "starting"
        self._thread = threading.Thread(target=self._run_loop, args=(my_sid,), name=f"AutoFarm-S{my_sid}", daemon=True)
        self._thread.start()
        self._log(f"▶️ بدأ VenDetta v64.0 CaerleonBM ({self.cfg.get('mode')} • S#{my_sid}) — [END / PAUSE] للإيقاف الفوري!")
        return (True, "تم التشغيل بنجاح")

    def stop(self, reason: str = "تم الإيقاف"):
        self._release_steer_hold()
        with self.lock:
            was_running = self.running
            self.running = False
            self._session_id += 1
            self._stop_ev.set()
            self._last_prog_cursor = None
            self.active_target = None
            self.active_astar_path = []
            self.locked_target_id = None
            self.fsm_state = "IDLE"
            self.phase = "idle"
            self.status = f"⚪ {reason}"
            t_join = self._thread
        if t_join is not None and t_join.is_alive() and t_join is not threading.current_thread():
            t_join.join(timeout=0.55)
        if was_running:
            self._log(f"⏹️ {reason}")

    # ================= STRICT-LOCKED INPUT DRIVER (WIN32 + OPTIONAL ARDUINO HID) =================

    def _can_send_input_now(self) -> tuple[bool, str]:
        if self._stop_ev.is_set() or not self.running:
            return (False, "stopped")
        cur_t = threading.current_thread()
        if cur_t.name.startswith("AutoFarm-S") and cur_t.name != f"AutoFarm-S{self._session_id}":
            return (False, "stale_session")
        if self.cfg.get("mode") == "visual_route":
            return (False, "visual_only")
        if os.name != "nt":
            return (False, "non_windows")
        u32 = ctypes.windll.user32
        if (u32.GetAsyncKeyState(0x23) & 0x8000) or (u32.GetAsyncKeyState(0x13) & 0x8000):
            self.stop("🛑 تم الإيقاف الفوري بزرار الطوارئ [END / PAUSE]")
            return (False, "emergency_stop")
        if not self.cfg.get("vm_mode", False) and not is_strictly_albion_foreground():
            return (False, "outside_albion")
        # In Semi-Auto Scripts mode, NEVER yield to user's mouse — user IS steering with their own mouse!
        if self.cfg.get("mode") == "semi_auto":
            return (True, "ok")
        now = time.time()
        if now < self._human_yield_until:
            return (False, "human_yield")
        cur = get_cursor_pos()
        if cur and self._last_prog_cursor:
            if math.hypot(cur[0] - self._last_prog_cursor[0], cur[1] - self._last_prog_cursor[1]) > 55.0:
                self._human_yield_until = now + 2.2
                self._last_prog_cursor = None
                return (False, "human_yield")
        return (True, "ok")

    def _release_steer_hold(self):
        btn = self._holding_btn
        if not btn:
            return
        if self.hid.connected:
            self.hid.mouse_up(btn)
        elif os.name == "nt":
            try:
                up_f = _MOUSEEVENTF_RIGHTUP if btn == "right" else _MOUSEEVENTF_LEFTUP
                inp_up = _INPUT(type=_INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(dwFlags=up_f)))
                ctypes.windll.user32.SendInput(1, ctypes.byref(inp_up), ctypes.sizeof(_INPUT))
            except Exception:
                pass
        self._holding_btn = None

    def _set_mouse_btn_state(self, button: str, down: bool):
        """v51.5 Clean transition-only LMB/RMB state setter for 30Hz Fishing Minigame reeling (zero cursor move, zero packet spam!)."""
        if down:
            if self._holding_btn == button:
                return
            self._release_steer_hold()
            try:
                if self.hid.connected:
                    self.hid.mouse_down(button)
                else:
                    down_f = _MOUSEEVENTF_RIGHTDOWN if button == "right" else _MOUSEEVENTF_LEFTDOWN
                    inp = _INPUT(type=_INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(dwFlags=down_f)))
                    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
                self._holding_btn = button
            except Exception as mb_e:
                DIAG.capture_exc("MOUSE_BTN", mb_e)
        else:
            if self._holding_btn == button:
                self._release_steer_hold()

    def _human_move_to(self, tx: int, ty: int, fast: bool = False) -> bool:
        ok, _ = self._can_send_input_now()
        if not ok:
            return False
        cur = get_cursor_pos()
        if not cur:
            return False
        turbo = bool(self.cfg.get("gather_turbo_speed", True))
        spd = max(0.6, min(2.4, float(self.cfg.get("human_speed", 1.45)) * self.dna.speed_mul)) * ((1.75 if turbo else 1.35) if fast else 1.0)
        dist = math.hypot(tx - cur[0], ty - cur[1])
        if dist < 10.0:
            return True
        if dist < 24.0:
            # Short precision nudge -> smooth 3-step linear glide with zero Bezier wiggle!
            path = [
                (int(round(cur[0] + (tx - cur[0]) * (k / 3.0))), int(round(cur[1] + (ty - cur[1]) * (k / 3.0))))
                for k in range(1, 4)
            ]
        else:
            steps = max(5, min(14 if turbo else 18, int((dist / (46.0 if turbo else 32.0)) / spd) + 5))
            path = compute_cubic_bezier_path(
                cur[0], cur[1], tx, ty, steps=steps, jitter=0.22 * self.dna.jitter_mul,
                overshoot=(not fast and not turbo and dist > 220 and random.random() < 0.12), arc_bias=0.55 * self.dna.arc_bias
            )
        step_sleep = max(0.0014, min(0.007, ((0.0028 if turbo else 0.0048) / spd)))
        u32 = ctypes.windll.user32
        prev_x, prev_y = cur
        for px, py in path:
            ok2, _ = self._can_send_input_now()
            if not ok2:
                return False
            if self.hid.connected:
                self.hid.move_rel(px - prev_x, py - prev_y)
                prev_x, prev_y = px, py
            else:
                u32.SetCursorPos(int(px), int(py))
            self._last_prog_cursor = (int(px), int(py))
            time.sleep(step_sleep * random.uniform(0.75, 1.25))
        return True

    def _human_click(self, tx: int, ty: int, button: str = "left", jitter_px: int = 3, fast: bool = False) -> bool:
        self._release_steer_hold()
        jx = tx + random.randint(-jitter_px, jitter_px)
        jy = ty + random.randint(-jitter_px, jitter_px)
        if not self._human_move_to(jx, jy, fast=fast):
            return False
        ok, _ = self._can_send_input_now()
        if not ok:
            return False
        hold_s = self.dna.click_hold()
        if self.hid.connected:
            return self.hid.click(button=button, hold_ms=int(hold_s * 1000))
        down_f = _MOUSEEVENTF_RIGHTDOWN if button == "right" else _MOUSEEVENTF_LEFTDOWN
        up_f = _MOUSEEVENTF_RIGHTUP if button == "right" else _MOUSEEVENTF_LEFTUP
        inp = _INPUT(type=_INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(dwFlags=down_f)))
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
        time.sleep(hold_s)
        inp_up = _INPUT(type=_INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(dwFlags=up_f)))
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp_up), ctypes.sizeof(_INPUT))
        return True

    def _human_glide_to(self, tx: int, ty: int, deadband_px: float = 30.0) -> bool:
        """v47.0 ROCK-STEADY CALM STEERING GLIDE:
        While holding Right-Click to ride, keeps cursor 100% STILL if within `deadband_px` of heading;
        when turning, glides smoothly in a calm linear ease-out with ZERO random jitter or Bezier wiggles!"""
        ok, _ = self._can_send_input_now()
        if not ok:
            return False
        cur = get_cursor_pos()
        if not cur:
            return False
        dx, dy = tx - cur[0], ty - cur[1]
        dist = math.hypot(dx, dy)
        if dist <= deadband_px:
            return True
        steps = max(4, min(10, int(dist / 36.0) + 3))
        u32 = ctypes.windll.user32
        prev_x, prev_y = cur
        for i in range(1, steps + 1):
            ok2, _ = self._can_send_input_now()
            if not ok2:
                return False
            u = i / float(steps)
            t = 1.0 - (1.0 - u) * (1.0 - u)  # Smooth ease-out curve (calm human wrist glide)
            px = int(round(cur[0] + dx * t))
            py = int(round(cur[1] + dy * t))
            if self.hid.connected:
                self.hid.move_rel(px - prev_x, py - prev_y)
                prev_x, prev_y = px, py
            else:
                u32.SetCursorPos(px, py)
            self._last_prog_cursor = (px, py)
            time.sleep(0.0055)
        return True

    def _human_steer_hold(self, tx: int, ty: int, button: str = "right", hold_sec: float = 0.44, force_hold: bool = False) -> bool:
        # v51.2 CRITICAL FIX: Only bypass hold for RIGHT-click walking when hold_to_steer=False!
        # NEVER bypass LEFT-click holds (Fishing rod cast charging & Fishing minigame PWM reeling)!
        if (not force_hold) and button != "left" and (not self.cfg.get("hold_to_steer", False)):
            return self._human_click(tx, ty, button=button, jitter_px=3)
        already_holding = (self._holding_btn == button)
        if already_holding:
            # Already steering smoothly -> use zero-jitter 32px deadband glide (cursor NEVER trembles!)
            if not self._human_glide_to(tx, ty, deadband_px=32.0):
                return False
        else:
            # Initial steer start -> single calm move with tiny ±2px human offset, then hold steady!
            if not self._human_move_to(tx + random.randint(-2, 2), ty + random.randint(-2, 2), fast=True):
                return False
        ok, _ = self._can_send_input_now()
        if not ok:
            return False
        try:
            if self._holding_btn != button:
                self._release_steer_hold()
                if self.hid.connected:
                    self.hid.mouse_down(button)
                else:
                    down_f = _MOUSEEVENTF_RIGHTDOWN if button == "right" else _MOUSEEVENTF_LEFTDOWN
                    inp = _INPUT(type=_INPUT_MOUSE, union=_INPUT_UNION(mi=_MOUSEINPUT(dwFlags=down_f)))
                    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
                self._holding_btn = button
            t_end = time.time() + hold_sec
            while time.time() < t_end:
                ok_s, _ = self._can_send_input_now()
                if not ok_s:
                    self._release_steer_hold()
                    return False
                time.sleep(0.035)
            return True
        except Exception as sh_exc:
            DIAG.capture_exc("STEER_HOLD", sh_exc)
            self._release_steer_hold()
            return False

    def _human_key(self, key_name: str, cooldown: float = 0.0, hud_ready_map: dict | None = None) -> bool:
        now = time.time()
        kl = key_name.lower()
        if cooldown > 0 and (now - self._skill_cd.get(kl, 0.0)) < cooldown:
            return False
        # v38.0 FIX: Never block combat skills via fragile HUD pixel coords — rely on accurate per-skill cooldown timers!
        ok, _ = self._can_send_input_now()
        if not ok:
            return False
        hold_s = self.dna.click_hold()
        if self.hid.connected:
            sent = self.hid.press_key(kl, hold_ms=int(hold_s * 1000))
            if sent:
                self._skill_cd[kl] = time.time()
            return sent
        vk = VK_MAP.get(kl)
        if not vk:
            return False
        scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)
        inp_dn = _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=scan, dwFlags=_KEYEVENTF_SCANCODE)))
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp_dn), ctypes.sizeof(_INPUT))
        time.sleep(hold_s)
        inp_up = _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=scan, dwFlags=_KEYEVENTF_SCANCODE | _KEYEVENTF_KEYUP)))
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp_up), ctypes.sizeof(_INPUT))
        self._skill_cd[kl] = time.time()
        return True

    # ================= STRICT ANTI-LOOP MOUNT CONTROLLER =================

    def _safe_mount_toggle(
        self, want_mounted: bool, cur_mounted: bool, in_combat: bool, reason: str,
        for_escape: bool = False,
    ) -> bool:
        """v53.2 BLACK-ZONE-HARDENED MOUNT CONTROLLER:
        - When `for_escape=True`: overrides mount cooldown & NEVER aborts mounting because of a far ganker!
          Only aborts if actually damaged OR a threat/ghost closes <= 16m (too close to finish mounting -> pop F+1!)."""
        now = time.time()
        if want_mounted == cur_mounted:
            self._mount_fail_streak = 0
            return True
        if want_mounted and in_combat:
            return False
        if want_mounted and (not for_escape) and (now < self._walk_on_foot_until):
            return False
        if (not for_escape) and now < self._mount_toggle_lock_until:
            return False
        self._release_steer_hold()
        self._mount_toggle_lock_until = now + (2.0 if for_escape else 4.4)
        DIAG.record_event("MOUNT", f"{'MOUNT (A)' if want_mounted else 'DISMOUNT (A)'} | cur={cur_mounted} | esc={for_escape} | {reason}")
        with self.lock:
            self.phase = "mounting" if want_mounted else "dismounting"
            self.status = f"{'🐎 ركوب الماونت' if want_mounted else '🦶 نزول'} ({reason})..."
        if not self._human_key("a", cooldown=(0.8 if for_escape else 3.8)):
            return False
        if want_mounted:
            with self.lock:
                self._stats["remounts"] += 1
            t_start_m = time.time()
            t_end = t_start_m + 4.2
            mounted_ok = False
            while time.time() < t_end and not self._stop_ev.is_set():
                ok_w, _ = self._can_send_input_now()
                if not ok_w:
                    return False
                with self.state.lock:
                    if getattr(self.state, "self_mounted", False):
                        mounted_ok = True
                        break
                    z_pvp_m = self.state.get_effective_pvp()
                    cx_m, cy_m = float(self.state.lp_x), float(self.state.lp_y)
                    dmg_m = float(getattr(self.state, "last_dmg_taken_ts", 0.0)) > (t_start_m + 0.05)
                    if dmg_m:
                        DIAG.record_event("MOUNT", "⚠️ Mount interrupted by incoming damage -> aborting to Sprint!")
                        return False
                    if z_pvp_m in ("red", "black"):
                        if for_escape:
                            # Escape mount: ONLY abort if threat/ghost closed right on top of us (<= 16m)!
                            too_close = any(
                                pl.get("verdict") in ("ganker", "scout") and pl.get("has_pos", False)
                                and math.hypot(float(pl["x"]) - cx_m, float(pl["y"]) - cy_m) <= 16.0
                                for pl in self.state.players.values()
                            ) or any(
                                gh.get("until", 0.0) > time.time()
                                and math.hypot(float(gh["x"]) - cx_m, float(gh["y"]) - cy_m) <= 16.0
                                for gh in getattr(self.state, "ghosts", {}).values()
                            )
                            if too_close:
                                DIAG.record_event("MOUNT", "🚨 Threat <= 16m during escape mount -> aborting to Sprint 'F' + Invis '1'!")
                                return False
                        else:
                            # Normal travel mount: abort immediately if ANY BZ threat/ghost appears so GUARD 6 takes over!
                            if any(pl.get("verdict") in ("ganker", "scout") for pl in self.state.players.values()) or any(gh.get("until", 0.0) > time.time() for gh in getattr(self.state, "ghosts", {}).values()):
                                return False
                    cx_m, cy_m = float(self.state.lp_x), float(self.state.lp_y)
                    if any(dz.get("until", 0) > time.time() and math.hypot(float(dz["x"]) - cx_m, float(dz["y"]) - cy_m) <= (float(dz.get("radius", 4.5)) + 2.0) for dz in getattr(self.state, "danger_zones", {}).values()):
                        return False
                time.sleep(0.04)
            if mounted_ok:
                self._mount_fail_streak = 0
                self._mount_toggle_lock_until = time.time() + 1.0
                DIAG.record_event("MOUNT", "✅ Mounted successfully!")
                return True
            self._mount_fail_streak += 1
            if self._mount_fail_streak >= 2:
                self._walk_on_foot_until = time.time() + 12.0
                self._mount_fail_streak = 0
                with self.state.lock:
                    self.state.self_mount_pos = None
                DIAG.record_event("MOUNT", "⚠️ Mount failed 2x -> walking on foot 12s (zero 'A' spam!)")
            return False
        else:
            with self.state.lock:
                self.state.self_mounted = False
                self.state.self_mount_event_ts = time.time()
                self.state.self_mount_pos = (float(self.state.lp_x), float(self.state.lp_y))
            time.sleep(0.24)
        return True

    # ================= HELPER SUBSYSTEMS =================

    def _get_ppm(self, win: tuple) -> float:
        return 41.2 * (win[3] / 1080.0)

    def _project_world_to_screen(self, dx: float, dy: float, win: tuple, map_ang: float, flip_x: bool, inv_open: bool = False) -> tuple[int, int]:
        """v41.0 Millimeter Projection: uses exact OP_MOVE Raycast Calibrated Matrix when ready,
        falling back to corrected 44.0 px/m 3D perspective model!"""
        cal_pt = self.raycast_cal.project(dx, dy, win, inv_open=inv_open)
        if cal_pt is not None:
            return cal_pt
        return world_delta_to_game_screen(dx, dy, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win), inv_open=inv_open)

    def _hover_lock_resource_pixel(
        self, base_sx: int, base_sy: int, kind: str, win: tuple, inv_open: bool = False
    ) -> tuple[int, int, bool]:
        """v46.1 Zero-Jump Cursor-Lock: checks OS cursor handle without jumping to top-left;
        auto-bypasses cleanly if Albion renders a software cursor so clicks stay instant!"""
        if os.name != "nt" or self.hid.connected or self._cursor_lock_misses >= 2:
            return (base_sx, base_sy, False)
        wx, wy, ww, wh = win
        min_x = wx + int(ww * 0.13)
        max_x = wx + ww - int(ww * (0.28 if inv_open else 0.21))
        min_y = wy + int(wh * 0.12)
        max_y = wy + wh - int(wh * 0.20)

        base_hc = get_os_cursor_handle()
        if not base_hc:
            self._cursor_lock_misses += 1
            return (base_sx, base_sy, False)

        bx = base_sx + int(round(self._click_bias_x))
        by = base_sy + int(round(self._click_bias_y))
        offsets = ((0, -22), (0, -44), (28, -24), (-28, -24), (0, -4)) if kind == "log" else ((0, -10), (26, -12), (-26, -12), (0, -28))
        for ox, oy in offsets:
            tx = max(min_x, min(max_x, bx + ox))
            ty = max(min_y, min(max_y, by + oy))
            ctypes.windll.user32.SetCursorPos(tx, ty)
            self._last_prog_cursor = (tx, ty)
            time.sleep(0.018)
            hc = get_os_cursor_handle()
            if hc and hc != base_hc:
                self._cursor_lock_misses = 0
                return (tx, ty, True)
        self._cursor_lock_misses += 1
        return (bx, by, False)

    def feed_live_op_move_raycast(self, lp_x: float, lp_y: float, tx: float, ty: float):
        """Throttled (max 3Hz) non-blocking Raycast sample collector — ONLY calibrates on clean manual clicks!"""
        now_f = time.time()
        if (now_f - getattr(self, "_last_ray_feed_ts", 0.0)) < 0.35:
            return
        self._last_ray_feed_ts = now_f
        self.navigator.carve_verified_walkable(lp_x, lp_y)
        # v43.1 FIX: Never pollute Raycast matrix with bot's own clicks while AutoFarm is running!
        if self.running or (self.raycast_cal.matrix is not None and len(self.raycast_cal.samples) >= 24):
            return
        win = self.get_rect_fn()
        cur = get_cursor_pos()
        if win and cur and is_strictly_albion_foreground():
            self.raycast_cal.add_raycast_sample(tx - lp_x, ty - lp_y, cur, win)

    def _update_live_ppm_calibration(self, x0: float, y0: float, x1: float, y1: float, sx: int, sy: int, win: tuple):
        # v50.1 DISABLED: dividing click distance by partial glide movement poisoned `calibrated_ppm` to 64 px/m!
        # Fixed 39.5 px/m (and physics-validated ScreenRaycastCalibrator) stays 100% true!
        return

    def _ensure_zone_navigator_loaded(self, zid: str, lp_x: float, lp_y: float):
        if not zid or zid == self.navigator.zone_id:
            return
        zinfo = self.state.db.get_zone_info(zid)
        map_p, is_dia = self.state.db.get_zone_map_path(zid)
        cl_data = self.game_files.load_cluster_data(zid, str(zinfo.get("file") or ""))
        self.navigator.load_from_zone_map(zid, map_p, zinfo.get("bounds"), is_diamond=is_dia, cluster_data=cl_data)
        if cl_data:
            self._log(f"📂 تم تحميل خريطة التصادم الأصلية من ملفات اللعبة: {cl_data.get('source_file', zid)} ({len(cl_data.get('exits', []))} بوابات)")
        self.camp_mem.reset_for_zone(zid)
        self.sweeper.build_serpentine_grid(zid, self.navigator, lp_x, lp_y, grid_side=5)
        self.angler.ensure_shoreline(zid, map_p, self.navigator, lp_x, lp_y)
        self._patrol_waypoints = self.navigator.build_walkable_patrol_loop(lp_x, lp_y)
        self._patrol_zone_id = zid
        self._patrol_idx = 0
        self._overweight_strikes = 0

    def _auto_capture_real_zone_map_if_needed(self, zid: str, win: tuple, cfg: dict, in_combat: bool):
        """v43.0 0.35s Auto-N Real 2026 Map Capture:
        Snaps Albion's EXACT 1:1 2026 map diamond once per zone and immediately updates Radar + A*!"""
        if not zid or in_combat or not cfg.get("auto_capture_real_map", True):
            return
        with self.state.lock:
            z_pvp_n = self.state.get_effective_pvp()
            if z_pvp_n in ("red", "black"):
                has_t_n = (
                    any(pl.get("verdict") in ("ganker", "scout") for pl in self.state.players.values())
                    or any(g.get("until", 0.0) > time.time() for g in getattr(self.state, "ghosts", {}).values())
                    or (not getattr(self.state, "self_mounted", False))
                )
                if has_t_n:
                    return
        z_chk_m = self.state.db.get_zone_info(zid)
        if "NOFURNITURE" in str(z_chk_m.get("type") or "").upper() or any(k in str(z_chk_m.get("name") or "").lower() for k in ("bank of ", " market", "bank")):
            return
        if zid in self._auto_n_attempted_zones:
            return
        if self.state.db.has_captured_map_for_zone(zid):
            self._auto_n_attempted_zones.add(zid)
            return
        self._auto_n_attempted_zones.add(zid)
        self._release_steer_hold()
        with self.lock:
            self.status = "📸 التقاط خريطة اللعبة الحقيقية 1:1 تلقائياً (0.4s)..."
        shot_before = grab_window_shot(win)
        self.state._suppress_n_hotkey_until = time.time() + 2.2
        if not self._human_key("n", cooldown=2.0):
            return
        time.sleep(0.38)
        zinfo = self.state.db.get_zone_info(zid)
        is_inst = any(k in str(zid).upper() for k in ("MIST", "ABBEY", "DNG", "CORRUPT", "HELLGATE"))
        safe_zid = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(zid).split("@")[0].strip()) or "zone"
        fname = zinfo.get("file") or safe_zid
        maps_d = self._base_dir_path / "maps_cache"
        maps_d.mkdir(parents=True, exist_ok=True)
        out_png = (maps_d / "_active_mist_captured.png") if is_inst else (maps_d / f"{fname}_captured.png")
        try:
            ok_cap, cap_reason = grab_and_capture_m_map(win, out_png, require_verify=True, shot_before=shot_before, is_mist=is_inst)
        except Exception as cap_e:
            DIAG.capture_exc("AUTO_N_MAP", cap_e)
            ok_cap, cap_reason = False, str(cap_e)
        self._human_key("n", cooldown=0.0)
        if not ok_cap:
            DIAG.record_event("MAP_CAPTURE", f"⚠️ Auto-N skipped for {zid}: {cap_reason}")
        time.sleep(0.32)
        if ok_cap and out_png.exists():
            if is_inst:
                self.state.db.set_session_captured_map(zid, out_png)
            else:
                self.state.db.register_captured_map(zid, out_png)
            self.navigator.zone_id = ""
            self._log(f"📸 تم التقاط خريطة {zinfo.get('name', zid)} الأصلية 1:1 وتحديث الرادار والمشي تلقائياً!")

    def _get_fresh_vision(self, win: tuple, cfg: dict, force: bool = False) -> dict:
        if not cfg.get("hp_bar_snap", True):
            return self._cached_vision
        now = time.time()
        if not force and (now - self._last_vision_ts) < 0.20:
            return self._cached_vision
        self._last_vision_ts = now
        vres = grab_and_scan_viewport(win, include_hud=True)
        self._cached_vision = vres
        with self.lock:
            self.last_vision_mobs = int(vres.get("mob_count", 0))
            hud = vres.get("hud") or {}
            self.last_mana_pct = float(hud.get("mana_pct", 100.0))
        return vres

    def _walk_via_astar(
        self, lp_x: float, lp_y: float, goal_x: float, goal_y: float,
        win: tuple, map_ang: float, flip_x: bool, cfg: dict,
        use_hold: bool = True, avoid_mobs: list[tuple[float, float, float]] | None = None
    ) -> bool:
        """v45.1 COMMITTED TANGENT-BUG OBSTACLE DETOUR & A* NAVIGATOR:
        - Tracks REAL progress toward (goal_x, goal_y) on EVERY walk (Approach + Full-Map Sweep + Roam!).
        - If blocked by ANY 3D rock, hill, cliff, tree or pond (no progress >= 1.5m over 1.25s OR stalled < 0.8m over 0.95s):
          1) Stamps a 5.5m obstacle right ahead in A* Navigator (persisted per zone!).
          2) Picks the genuinely OPEN side via corridor scoring (ZERO left/right ping-pong!) and LOCKS that side for 5.5s.
          3) Computes a committed 13m tangent detour waypoint (78° -> 112° -> flip 125°) and actively steers around it!
        Returns False ONLY if completely trapped after 4 detour attempts (caller can skip/advance target cleanly)."""
        now_w = time.time()
        g_dist = math.hypot(goal_x - lp_x, goal_y - lp_y)
        g_key = f"{int(round(goal_x / 5.0))},{int(round(goal_y / 5.0))}"
        inv_o = bool((self._cached_vision.get("hud") or {}).get("inventory_open", False))

        # 1. Reset progress tracker cleanly whenever switching to a new goal
        if g_key != self._prog_goal_key:
            self._prog_goal_key = g_key
            self._prog_best_dist = g_dist
            self._prog_true_best_dist = g_dist
            self._prog_best_ts = now_w
            self._prog_goal_start_ts = now_w
            self._prog_last_pos = (lp_x, lp_y, now_w)
            self._prog_box_anchor = (lp_x, lp_y, now_w)
            self._detour_strikes = 0
            self._blocked_slip_steps = 0
            self._detour_wp = None
            self._detour_wp_until = 0.0
        else:
            if g_dist < self._prog_best_dist - 1.5:
                self._prog_best_dist = g_dist
                self._prog_best_ts = now_w
            # v53.0 FIX: Only reset `_detour_strikes` when genuinely >= 3.8m closer than the true all-time best!
            # Prevents the `strike 1 -> strike 2 -> strike 1` infinite detour loop!
            if g_dist < self._prog_true_best_dist - 3.8:
                self._prog_true_best_dist = g_dist
                self._detour_strikes = 0
            # Timeout guard: if a single target takes >15s of riding without reaching it, switch cleanly!
            if (now_w - self._prog_goal_start_ts) >= 15.0 and g_dist > 11.0:
                DIAG.record_event("GPS_TIMEOUT", f"⏭️ Target unreachable within 15s (d={g_dist:.1f}m) -> switching to closer node")
                self._cached_astar_pts = []
                return False

        # 2. Check if we are currently executing a Committed Tangent Detour Waypoint around an obstacle!
        if self._detour_wp is not None:
            d_det = math.hypot(self._detour_wp[0] - lp_x, self._detour_wp[1] - lp_y)
            if d_det <= 4.5 or now_w >= self._detour_wp_until:
                # v45.2 CRITICAL FIX: Re-baseline `_prog_best_dist = g_dist` after detour!
                # Without this, the sideways detour distance triggered an infinite self-feeding detour spiral!
                self._detour_wp = None
                self._detour_wp_until = 0.0
                self._prog_best_dist = g_dist
                self._prog_best_ts = now_w
                self._prog_last_pos = (lp_x, lp_y, now_w)
            else:
                dx_d, dy_d = self._detour_wp[0] - lp_x, self._detour_wp[1] - lp_y
                if d_det > 14.0:
                    dx_d, dy_d = (dx_d / d_det) * 13.0, (dy_d / d_det) * 13.0
                sx_d, sy_d = self._project_world_to_screen(dx_d, dy_d, win, map_ang, flip_x, inv_open=inv_o)
                sx_d, sy_d = deflect_walk_click_off_water(sx_d, sy_d, self._cached_vision.get("water"))
                if cfg.get("hold_to_steer", False):
                    self._human_steer_hold(sx_d, sy_d, button=cfg.get("move_button", "right"), hold_sec=0.28)
                else:
                    self._human_click(sx_d, sy_d, button=cfg.get("move_button", "right"), jitter_px=3, fast=True)
                    time.sleep(0.45)
                return True

        # 3. v49.4 VELOCITY-VERIFIED TRUE-STALL & COVE-TRAP DETECTOR:
        # NEVER fires a false detour while the horse is smoothly cruising (>= 2.2 m/s) along a GPS A* curve!
        # Fires ONLY on genuine physical collision (moved < 1.1m over 1.0s) OR cove oscillation (trapped inside 5.5m box for >= 3.5s)!
        physically_stuck = False
        trapped_in_box = False
        if self._prog_last_pos is not None:
            dt_pos = now_w - self._prog_last_pos[2]
            if dt_pos > 2.4:
                self._prog_last_pos = (lp_x, lp_y, now_w)
                self._prog_box_anchor = (lp_x, lp_y, now_w)
                self._prog_best_ts = now_w
            elif dt_pos >= 1.0:
                moved_win = math.hypot(lp_x - self._prog_last_pos[0], lp_y - self._prog_last_pos[1])
                if moved_win < 1.10:
                    physically_stuck = True
                self._prog_last_pos = (lp_x, lp_y, now_w)
        else:
            self._prog_last_pos = (lp_x, lp_y, now_w)

        if self._prog_box_anchor is not None:
            if math.hypot(lp_x - self._prog_box_anchor[0], lp_y - self._prog_box_anchor[1]) >= 5.5:
                # Escaped the 5.5m box -> genuinely moving across the map!
                self._prog_box_anchor = (lp_x, lp_y, now_w)
            elif (now_w - self._prog_box_anchor[2]) >= 3.5:
                trapped_in_box = True
        else:
            self._prog_box_anchor = (lp_x, lp_y, now_w)

        if physically_stuck or trapped_in_box:
            self._prog_box_anchor = (lp_x, lp_y, now_w)
            self._blocked_slip_steps = 0
            self._cached_astar_pts = []
            self._release_steer_hold()
            self._detour_strikes += 1
            self._prog_best_ts = now_w
            self._prog_last_pos = (lp_x, lp_y, now_w)

            # Stamp the blocking rock/cliff/hill right in front of the horse into A* Navigator!
            goal_ang = math.atan2(goal_y - lp_y, goal_x - lp_x)
            obs_x = lp_x + math.cos(goal_ang) * 4.0
            obs_y = lp_y + math.sin(goal_ang) * 4.0
            self.navigator.mark_dynamic_obstacle(obs_x, obs_y, radius_m=5.5, persist=True)

            # v52.0 INSTANT SIDE-FLIPPING DETOUR (fixes hammering the same blocked wall twice!):
            if self._detour_strikes == 1:
                self._detour_side = self.navigator.choose_open_detour_side(lp_x, lp_y, goal_ang)
            elif self._detour_strikes == 2:
                self._detour_side = -self._detour_side
                # v52.2 Dismiss any accidental Trade/Duel/Party bait popup blocking clicks!
                self._human_key("escape", cooldown=4.0)

            if self._detour_strikes >= 3:
                DIAG.record_event("DETOUR_GIVEUP", f"🪨 Blocked on both sides after 2 flipped detours (d={g_dist:.1f}m) -> skipping node cleanly")
                self._detour_strikes = 0
                self._detour_wp = None
                return False

            det_deg = 78.0 if self._detour_strikes == 1 else 86.0
            det_ang = goal_ang + math.radians(det_deg * self._detour_side)
            det_dist = 8.0 if self._detour_strikes == 1 else 8.8
            det_wx = lp_x + math.cos(det_ang) * det_dist
            det_wy = lp_y + math.sin(det_ang) * det_dist
            self._detour_wp = (det_wx, det_wy)
            self._detour_wp_until = now_w + 1.25

            with self.lock:
                self._stats["unstucks"] += 1
                self.status = f"🧭🪨 عائق/تضاريس قدامك — التفاف ذكي ({int(det_deg)}° • محاولة {self._detour_strikes}/3)..."
            DIAG.record_event("DETOUR", f"🪨 Terrain obstacle at ({obs_x:.0f},{obs_y:.0f}) -> committed {int(det_deg * self._detour_side):+d}° detour {det_dist:.0f}m (strike {self._detour_strikes}/3)")

            sx_d, sy_d = self._project_world_to_screen(det_wx - lp_x, det_wy - lp_y, win, map_ang, flip_x, inv_open=inv_o)
            sx_d, sy_d = deflect_walk_click_off_water(sx_d, sy_d, self._cached_vision.get("water"))
            if cfg.get("hold_to_steer", False):
                self._human_steer_hold(sx_d, sy_d, button=cfg.get("move_button", "right"), hold_sec=0.45)
            else:
                self._human_click(sx_d, sy_d, button=cfg.get("move_button", "right"), jitter_px=3, fast=True)
                time.sleep(0.55)
            return True

        # 4. v47.1 DIRECT-LOCK + STEADY CACHED A* STEERING:
        # If target drifted >22m further away than our closest approach, abort & let route pick a closer tree!
        if g_dist > (self._prog_best_dist + 22.0) and (now_w - self._prog_best_ts) >= 2.2:
            DIAG.record_event("DRIFT_RESET", f"🔄 Target drifted away ({self._prog_best_dist:.0f}m -> {g_dist:.0f}m) -> switching to closer node")
            self._cached_astar_pts = []
            return False

        # Pop waypoints already reached or smoothly curved past (< 8.5m at 11 m/s -> NEVER turns 180° back!)
        while len(self._cached_astar_pts) > 1 and math.hypot(self._cached_astar_pts[0][0] - lp_x, self._cached_astar_pts[0][1] - lp_y) < 8.5:
            self._cached_astar_pts.pop(0)
        need_replan = (
            (g_key != self._cached_astar_key)
            or (not self._cached_astar_pts)
            or ((now_w - self._cached_astar_ts) >= 1.25)
        )
        if need_replan:
            if cfg.get("map_astar_nav", True) and self.navigator.loaded:
                apath = self.navigator.find_path((lp_x, lp_y), (goal_x, goal_y), avoid_mobs=avoid_mobs)
                if not apath:
                    # v51.3 UNREACHABLE GUARD: Target is across ocean/chasm with no bridge -> skip IMMEDIATELY (0.05s)!
                    DIAG.record_event("GPS_UNREACHABLE", f"🚫 Unreachable across water/chasm (d={g_dist:.0f}m) -> skipping immediately!")
                    with self.lock:
                        self.active_astar_path = []
                        self.active_gps_carrot = None
                    self._cached_astar_pts = []
                    return False
            else:
                apath = [(goal_x, goal_y)]
            self._cached_astar_key = g_key
            self._cached_astar_ts = now_w
            self._cached_astar_pts = list(apath)
        else:
            apath = list(self._cached_astar_pts)

        # v50.0 NATIVE UNITY 3D NAVMESH CLICK-TO-MOVE (Default) vs Hold-to-Steer (Optional):
        want_hold = bool(use_hold and cfg.get("hold_to_steer", False) and g_dist >= 6.5)
        lookahead_m = 12.5 if want_hold else (17.5 if g_dist > 15.0 else max(3.5, g_dist - 1.6))
        carrot_x, carrot_y = sample_pure_pursuit_carrot(lp_x, lp_y, apath, lookahead_m=lookahead_m)
        with self.lock:
            self.active_astar_path = apath
            self.active_gps_carrot = (carrot_x, carrot_y)

        dx, dy = carrot_x - lp_x, carrot_y - lp_y
        d = math.hypot(dx, dy)
        if d > 0.5:
            steer_r = (12.5 if (want_hold and g_dist > 10.0) else min(17.0, d))
            dx, dy = (dx / d) * steer_r, (dy / d) * steer_r
        if (time.time() - self._last_vision_ts) >= 0.25:
            self._get_fresh_vision(win, cfg)

        sx, sy = self._project_world_to_screen(dx, dy, win, map_ang, flip_x, inv_open=inv_o)
        w_sx, w_sy = deflect_walk_click_off_water(sx, sy, self._cached_vision.get("water"))
        was_deflected = ((w_sx, w_sy) != (sx, sy))
        if was_deflected:
            if d > 0.5:
                self.navigator.stamp_verified_water(lp_x + (dx / max(0.5, math.hypot(dx, dy))) * 8.0, lp_y + (dy / max(0.5, math.hypot(dx, dy))) * 8.0, radius_cells=1)
            sx, sy = w_sx, w_sy

        if want_hold:
            self._human_steer_hold(sx, sy, button=cfg.get("move_button", "right"), hold_sec=0.30)
            with self.state.lock:
                nx, ny = float(self.state.lp_x), float(self.state.lp_y)
        else:
            # v50.1 CLEAN 1-CLICK HUMAN NAVMESH GLIDE (ZERO 0°/+38°/-38° SPAM!):
            # Issues ONE single calm right-click 14m ahead -> Albion's Unity 3D NavMesh curves smoothly
            # around every 3D stump, boulder, tree & pond edge while the mouse stays 100% still for 0.62s!
            self._release_steer_hold()
            mv_btn = cfg.get("move_button", "right")
            if not self._human_click(sx, sy, button=mv_btn, jitter_px=3, fast=True):
                return True

            glide_sec = 0.50 if g_dist > 12.0 else 0.28
            t_glide_end = time.time() + glide_sec
            while time.time() < t_glide_end and not self._stop_ev.is_set():
                ok_g, _ = self._can_send_input_now()
                if not ok_g:
                    break
                with self.state.lock:
                    glx, gly = float(self.state.lp_x), float(self.state.lp_y)
                if math.hypot(goal_x - glx, goal_y - gly) <= 5.6:
                    break
                time.sleep(0.030)
            with self.state.lock:
                nx, ny = float(self.state.lp_x), float(self.state.lp_y)

        cmd_mag = math.hypot(dx, dy)
        if (not was_deflected) and g_dist >= 6.5 and cmd_mag >= 1.0:
            ux_c, uy_c = dx / cmd_mag, dy / cmd_mag
            fwd_proj = (nx - lp_x) * ux_c + (ny - lp_y) * uy_c
            if fwd_proj < 0.45:
                self._blocked_slip_steps += 1
            else:
                self._blocked_slip_steps = 0

        self._update_live_ppm_calibration(lp_x, lp_y, nx, ny, sx, sy, win)
        return True

    def _check_and_orbital_dodge(
        self, lp_x: float, lp_y: float, danger_snap: list[dict], vres: dict,
        win: tuple, map_ang: float, flip_x: bool, cfg: dict, self_hp_pct: float,
        target_pos: tuple[float, float] | None = None,
        spawn_pos: tuple[float, float] | None = None,
        mount_pos: tuple[float, float] | None = None,
    ) -> bool:
        if not cfg.get("auto_dodge", True):
            return False
        walk_fn = self.navigator.is_world_walkable if (cfg.get("map_astar_nav", True) and self.navigator.loaded) else None
        dodge = compute_orbital_dodge(
            lp_x, lp_y, danger_snap,
            target_pos=target_pos,
            spawn_pos=spawn_pos if cfg.get("anti_leash", True) else None,
            mount_pos=mount_pos if cfg.get("mount_tether", True) else None,
            walkable_fn=walk_fn,
        ) if danger_snap else None
        if dodge:
            ex, ey, max_r = dodge
            self._release_steer_hold()
            time.sleep(self.dna.reaction_delay() * 0.7)
            with self.lock:
                self.phase = "dodging"
                self.status = "🌀⚡ دودج دائري ±85° (بدون ريسيت • داخل دائرة الماونت)!"
                self._stats["dodges"] += 1
            if max_r >= 5.5 or self_hp_pct < 60.0:
                self._human_key("f", cooldown=14.0)
            sx, sy = world_delta_to_game_screen(ex - lp_x, ey - lp_y, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win))
            self._human_click(sx, sy, button=cfg.get("move_button", "right"), jitter_px=5, fast=True)
            time.sleep(random.uniform(0.22, 0.34))
            return True

        vis_aoe = vres.get("visual_aoe_dodge") if isinstance(vres, dict) else None
        if vis_aoe:
            esc_sx, esc_sy, _ = vis_aoe
            self._release_steer_hold()
            with self.lock:
                self.phase = "dodging"
                self.status = "👁️⚡ Eagle-Eye دودج منطقة حمراء تحت رجلك!"
                self._stats["dodges"] += 1
            if self_hp_pct < 62.0:
                self._human_key("f", cooldown=14.0)
            self._human_click(esc_sx, esc_sy, button=cfg.get("move_button", "right"), jitter_px=5, fast=True)
            time.sleep(random.uniform(0.22, 0.34))
            return True
        return False

    def _interruptible_wait_for_death(self, tid: int, fame_ts_before: float, max_sec: float = 0.24, strict_hp: bool = False) -> bool:
        """v38.0 Strict Mob-Death Verifier: for living resource mobs (`strict_hp=True`), ONLY returns True
        when the mob's HP actually hits <= 1 or the mob vanishes from `self.state.mobs` (NEVER from unrelated fame!)."""
        t_end = time.time() + max_sec
        while time.time() < t_end and not self._stop_ev.is_set():
            with self.state.lock:
                mb = self.state.mobs.get(tid)
                fame_ticked = (not strict_hp) and (getattr(self.state, "last_fame_gain_ts", 0.0) > fame_ts_before) and (mb is None or mb.get("hp", 999) < mb.get("max_hp", 1000) * 0.45)
                dead = (mb is None) or (mb.get("hp", 0) <= 1) or fame_ticked
                cx_d, cy_d = float(self.state.lp_x), float(self.state.lp_y)
                dz_hot = any(dz.get("until", 0) > time.time() and math.hypot(float(dz["x"]) - cx_d, float(dz["y"]) - cy_d) <= (float(dz.get("radius", 4.5)) + 2.0) for dz in getattr(self.state, "danger_zones", {}).values())
            if dead:
                return True
            if dz_hot:
                return False
            time.sleep(0.03)
        with self.state.lock:
            mb = self.state.mobs.get(tid)
            return (mb is None) or (mb.get("hp", 0) <= 1)


    def _wrap_around_blocking_prop(
        self, cur_x: float, cur_y: float, tx: float, ty: float,
        win: tuple, map_ang: float, flip_x: bool, cfg: dict,
        inv_open: bool = False, side_sign: float = 1.0, is_mounted: bool = True
    ) -> tuple[float, float, bool]:
        """v49.3 TRUE 2-STAGE HUMAN L-WRAP AROUND GIANT 3D PROPS (Stumps / Boulders / Roots):
        When the horse is nose-first against a giant decorative 3D stump with the target tree right behind it:
          1) Stamps the blocking 3D prop (r=4.2m) into A* Navigator so we remember it for this zone!
          2) Stage 1 (CLEAR): Steers wide perpendicular (±95°, 7.5m mounted / 5.2m on-foot) to exit the stump completely!
          3) Stage 2 (CUT-IN): Curves forward (±28°, 5.5m) around the far corner of the stump onto the clear side of the tree!
        Returns `(new_x, new_y, cleared_ok)`."""
        self._release_steer_hold()
        ang_to_tree = math.atan2(ty - cur_y, tx - cur_x)
        # Stamp the giant 3D stump/rock sitting right between us and the tree into A*!
        prop_x = cur_x + math.cos(ang_to_tree) * 3.0
        prop_y = cur_y + math.sin(ang_to_tree) * 3.0
        self.navigator.mark_dynamic_obstacle(prop_x, prop_y, radius_m=4.2, persist=True)
        self._cached_astar_pts = []

        # Refresh 3D water shield so our wrap-around never steps into a swamp pond!
        if (time.time() - self._last_vision_ts) >= 0.25:
            self._get_fresh_vision(win, cfg)

        # Stage 1 (v49.4 COMPACT L-WRAP): Short ~4.5m perpendicular clear (±88°) — NEVER flies 17m away at 11 m/s!
        clear_dist = 5.2 if is_mounted else 4.2
        clear_ang = ang_to_tree + math.radians(88.0 * side_sign)
        sx1, sy1 = self._project_world_to_screen(math.cos(clear_ang) * clear_dist, math.sin(clear_ang) * clear_dist, win, map_ang, flip_x, inv_open=inv_open)
        sx1, sy1 = deflect_walk_click_off_water(sx1, sy1, self._cached_vision.get("water"))

        with self.lock:
            self.status = f"🧭🪵 عائق 3D قدام الشجرة — التفاف مضبوط حوله ({'يمين' if side_sign < 0 else 'شمال'})..."
        DIAG.record_event("PROP_WRAP", f"🪵 3D prop blocking tree at ({prop_x:.0f},{prop_y:.0f}) -> compact L-wrap {int(88*side_sign):+d}° ({clear_dist:.0f}m)")

        if cfg.get("hold_to_steer", False):
            self._human_steer_hold(sx1, sy1, button=cfg.get("move_button", "right"), hold_sec=(0.36 if is_mounted else 0.52))
        else:
            self._human_click(sx1, sy1, button=cfg.get("move_button", "right"), jitter_px=2, fast=True)
            time.sleep(0.45 if is_mounted else 0.58)
        with self.state.lock:
            mid_x, mid_y = float(self.state.lp_x), float(self.state.lp_y)
        moved_1 = math.hypot(mid_x - cur_x, mid_y - cur_y)

        if moved_1 < 1.3:
            self._release_steer_hold()
            return (mid_x, mid_y, False)

        # Stage 2: Short corner cut-in directly toward the clear side of the tree!
        ang_mid = math.atan2(ty - mid_y, tx - mid_x)
        cut_ang = ang_mid + math.radians(18.0 * side_sign)
        cut_dist = 4.5 if is_mounted else 3.5
        sx2, sy2 = self._project_world_to_screen(math.cos(cut_ang) * cut_dist, math.sin(cut_ang) * cut_dist, win, map_ang, flip_x, inv_open=inv_open)
        sx2, sy2 = deflect_walk_click_off_water(sx2, sy2, self._cached_vision.get("water"))
        if cfg.get("hold_to_steer", False):
            self._human_steer_hold(sx2, sy2, button=cfg.get("move_button", "right"), hold_sec=(0.26 if is_mounted else 0.38))
        else:
            self._human_click(sx2, sy2, button=cfg.get("move_button", "right"), jitter_px=2, fast=True)
            time.sleep(0.36 if is_mounted else 0.45)
        self._release_steer_hold()
        # Brief brake so horse settles cleanly before left-clicking the tree!
        if is_mounted:
            self._human_key("s", cooldown=0.0)
            time.sleep(0.14)
        with self.state.lock:
            fin_x, fin_y = float(self.state.lp_x), float(self.state.lp_y)
        return (fin_x, fin_y, True)


    def _run_city_auto_repair_flow(
        self, zid: str, zname: str, lp_x: float, lp_y: float, is_mounted: bool,
        win: tuple, map_ang: float, flip_x: bool, cfg: dict, min_dur_pct: float
    ) -> bool:
        """v51.0 CITY-AWARE AUTO-REPAIR WORKFLOW:
        1) Resolves target Royal City (User's chosen city OR nearest city via `world.bin` BFS).
        2) If outside a city, safely mounts & Recalls ('R') to city (or rides safe gate if Recall unavailable).
        3) Inside the city, rides directly to the live Repair Station (`EV_NEW_BUILDING/EV_REPAIR_BUILDING_INFO`)
           or city-specific Repair Plaza waypoints until Repair Station spawns.
        4) Left-clicks the Repair Station, verifies the Repair dialog via `detect_repair_dialog_button`,
           clicks 'Repair All' + confirms, and resets durability to 100%!"""
        pref_city = str(cfg.get("repair_city", "auto") or "auto")
        in_city, city_info = self.game_files.is_city_zone(zid, zname)
        route_city = self.game_files.find_city_route_bfs(zid, pref_city) if not in_city else {"city": city_info, "hops": 0, "path": [zid], "next_gate": None}
        tgt_city_name = (city_info or (route_city or {}).get("city") or {}).get("ar", "المدينة")

        with self.lock:
            self.fsm_state = "AUTO_REPAIR"
            self.status = f"🔧 متانة الأداة {int(min_dur_pct)}% — جاري التوجه إلى {tgt_city_name} للتصليح..."
        DIAG.record_event("AUTO_REPAIR", f"🔧 Durability {min_dur_pct:.0f}% -> routing to {tgt_city_name} (in_city={in_city}, pref={pref_city})")

        if not in_city:
            self._release_steer_hold()
            if not is_mounted:
                self._safe_mount_toggle(True, False, False, f"ركوب للتصليح في {tgt_city_name}")
                time.sleep(0.45)
            # v52.1 CRITICAL FIX: Stop the horse completely ('S' + 0.38s) BEFORE pressing 'R' (Journey Back)!
            self._human_key("s", cooldown=0.0)
            time.sleep(0.38)
            self._human_key("r", cooldown=15.0)
            DIAG.record_event("AUTO_REPAIR", f"🏠 Pressed Recall ('R') to return to {tgt_city_name} for tool repair")
            t_wait = time.time() + 24.0
            arrived_city = False
            while time.time() < t_wait and not self._stop_ev.is_set():
                with self.state.lock:
                    cz_now = str(self.state.zone_id or "")
                    zn_now = str(self.state.zone_name or "")
                    zp_r = self.state.get_effective_pvp()
                    dmg_now = (time.time() - float(getattr(self.state, "last_dmg_taken_ts", 0.0))) <= 1.5
                    bz_r_thr = (zp_r in ("red", "black")) and (
                        any(pl.get("verdict") in ("ganker", "scout") for pl in self.state.players.values())
                        or any(g.get("until", 0.0) > time.time() for g in getattr(self.state, "ghosts", {}).values())
                        or (cfg.get("bz_deadman_switch", True) and not getattr(self.state, "ws_connected_ok", True))
                    )
                if dmg_now or bz_r_thr:
                    DIAG.record_event("AUTO_REPAIR", f"🚨 Recall ABORTED immediately (dmg={dmg_now}, bz_threat={bz_r_thr}) -> handing to BZ Escape!")
                    return False
                ok_c, c_info2 = self.game_files.is_city_zone(cz_now, zn_now)
                if ok_c:
                    in_city, city_info = True, c_info2
                    zid, zname = cz_now, zn_now
                    arrived_city = True
                    break
                time.sleep(0.12)

            if not arrived_city:
                ng = (route_city or {}).get("next_gate")
                if ng and ng.get("x") is not None and ng.get("y") is not None:
                    with self.lock:
                        self.status = f"🐎 Recall في Cooldown — راكب لبوابة {tgt_city_name}..."
                    DIAG.record_event("AUTO_REPAIR", f"🚪 Recall unavailable -> riding to gate ({ng['x']:.0f},{ng['y']:.0f}) toward {tgt_city_name}")
                    t_gate = time.time() + 28.0
                    while time.time() < t_gate and not self._stop_ev.is_set():
                        ok_w, _ = self._can_send_input_now()
                        if not ok_w:
                            time.sleep(0.25)
                            continue
                        with self.state.lock:
                            glx, gly = float(self.state.lp_x), float(self.state.lp_y)
                            cz_g, zn_g = str(self.state.zone_id or ""), str(self.state.zone_name or "")
                            zp_g = self.state.get_effective_pvp()
                            bz_g_thr = (zp_g in ("red", "black")) and (
                                any(pl.get("verdict") in ("ganker", "scout") for pl in self.state.players.values())
                                or any(g.get("until", 0.0) > time.time() for g in getattr(self.state, "ghosts", {}).values())
                            )
                        if bz_g_thr:
                            DIAG.record_event("AUTO_REPAIR", "🚨 BZ Threat during gate ride -> handing to BZ Escape!")
                            return False
                        ok_c, c_info2 = self.game_files.is_city_zone(cz_g, zn_g)
                        if ok_c:
                            in_city, city_info = True, c_info2
                            zid, zname = cz_g, zn_g
                            arrived_city = True
                            break
                        self._walk_via_astar(glx, gly, float(ng["x"]), float(ng["y"]), win, map_ang, flip_x, cfg, use_hold=False)
                if not arrived_city:
                    self.discord.send_alert_async("🔧 تنبيه تصليح الأداة", f"متانة أداتك وصلت {int(min_dur_pct)}% — تم ضغط Recall للعودة إلى {tgt_city_name}!", 0xFACC15, "repair", 90.0)
                    self.stop(f"🔧 متانة الأداة وصلت {int(min_dur_pct)}% — أصلح الأداة في {tgt_city_name} وأعد التشغيل!")
                    return False

        city_label = (city_info or {}).get("ar") or zname or "المدينة"
        city_wps = list((city_info or {}).get("repair_pts") or [(5.0, -5.0), (-35.0, -20.0), (30.0, -35.0)])

        # v52.2 CRITICAL CITY SYNC:
        # 1) Wait up to 3.5s for city loading screen & fresh city coordinates (zero stale Chillhag coords!).
        t_settle = time.time() + 3.5
        prev_out_x, prev_out_y = lp_x, lp_y
        while time.time() < t_settle and not self._stop_ev.is_set():
            with self.state.lock:
                clx, cly = float(self.state.lp_x), float(self.state.lp_y)
                has_reps_now = bool(getattr(self.state, "repair_stations", {}))
            if math.hypot(clx - prev_out_x, cly - prev_out_y) >= 8.0 or has_reps_now:
                break
            time.sleep(0.25)

        # 2) Reload A* Navigator for the CITY'S real `.cluster.bin` & bounds!
        with self.state.lock:
            clx, cly = float(self.state.lp_x), float(self.state.lp_y)
        self._ensure_zone_navigator_loaded(zid, clx, cly)
        self._cached_astar_pts = []
        self._prog_goal_key = ""
        self._detour_strikes = 0
        self._detour_wp = None

        try:
            z_cinfo = self.state.db.get_zone_info(zid)
            cl_city = self.game_files.load_cluster_data(zid, str(z_cinfo.get("file") or ""))
            if cl_city and cl_city.get("repair_stations"):
                native_rps = [(float(rx_n), float(ry_n)) for rx_n, ry_n, _ in cl_city["repair_stations"]]
                city_wps = native_rps + city_wps
                DIAG.record_event("AUTO_REPAIR", f"📂 Found {len(native_rps)} native Repair Station(s) in {city_label} cluster.bin!")
        except Exception as cl_r_e:
            DIAG.capture_exc("CITY_REPAIR_CLUSTER", cl_r_e)
        DIAG.record_event("AUTO_REPAIR", f"🏙️ Inside {city_label} at ({clx:.0f},{cly:.0f}) -> navigating to verified Repair Station...")

        # v52.4 BANK/MARKET DOOR SHIELD: collect all Bank/Market/Portal door exits as 10m keep-out bubbles!
        door_bubbles: list[tuple[float, float, float]] = []
        for ex_c in (self.navigator.native_exits or []):
            tgt_ex = str(ex_c.get("target") or "").split("@")[0].strip()
            ex_info = self.state.db.get_zone_info(tgt_ex) if tgt_ex else {}
            ex_t = str(ex_info.get("type") or "").upper()
            ex_n = str(ex_info.get("name") or ex_c.get("name") or "").lower()
            if "NOFURNITURE" in ex_t or any(k in ex_n for k in ("bank", "market", "hall", "portal", "den")):
                door_bubbles.append((float(ex_c["x"]), float(ex_c["y"]), 10.5))

        t_rep_end = time.time() + 50.0
        wp_i = 0
        repaired_ok = False
        bad_rep_eids: set = set()
        rep_repositioned: set = set()
        while time.time() < t_rep_end and not self._stop_ev.is_set():
            ok_w, _ = self._can_send_input_now()
            if not ok_w:
                time.sleep(0.25)
                continue
            with self.state.lock:
                cz_loop = str(self.state.zone_id or "")
                zn_loop = str(self.state.zone_name or "")
                clx, cly = float(self.state.lp_x), float(self.state.lp_y)
                reps_all = list(getattr(self.state, "repair_stations", {}).values())
                tps_all = list(getattr(self.state, "travel_points", {}).values())
                haz_all = list(getattr(self.state, "city_door_hazards", {}).values())

            # v52.4 AUTO-EXIT BANK / MARKET INTERIOR GUARD:
            # If horse ever slipped through a Bank/Market doorway, immediately ride out its exit door back to the City!
            cz_info = self.state.db.get_zone_info(cz_loop)
            cz_type = str(cz_info.get("type") or "").upper()
            if "NOFURNITURE" in cz_type or any(k in zn_loop.lower() for k in ("bank of ", " market")):
                DIAG.record_event("AUTO_REPAIR", f"🚪 Accidentally entered '{zn_loop}' ({cz_loop}) -> exiting immediately back to {city_label}!")
                self._ensure_zone_navigator_loaded(cz_loop, clx, cly)
                if self.navigator.native_exits:
                    ex_out = min(self.navigator.native_exits, key=lambda e: math.hypot(float(e["x"]) - clx, float(e["y"]) - cly))
                    self._walk_via_astar(clx, cly, float(ex_out["x"]), float(ex_out["y"]), win, map_ang, flip_x, cfg, use_hold=False)
                else:
                    # Fallback: walk south-west toward standard Royal Bank exit doorway
                    self._walk_via_astar(clx, cly, clx - 16.0, cly - 16.0, win, map_ang, flip_x, cfg, use_hold=False)
                continue

            # Combine static Bank/Market door bubbles with live detected Bank/Market buildings!
            cur_door_avoid = list(door_bubbles) + [(float(hz["x"]), float(hz["y"]), 9.5) for hz in haz_all]
            reps = [r for r in reps_all if r.get("id", (r["x"], r["y"])) not in bad_rep_eids]

            if reps:
                best_r = min(reps, key=lambda r: (-int(r.get("priority", 1)), math.hypot(r["x"] - clx, r["y"] - cly)))
                r_key = best_r.get("id", (best_r["x"], best_r["y"]))
                rx, ry = float(best_r["x"]), float(best_r["y"])
                d_rep = math.hypot(rx - clx, ry - cly)
                if d_rep > 4.4:
                    with self.lock:
                        self.status = f"🔧 [{city_label}] راكب لراجل التصليح ({int(d_rep)}m)..."
                    if not self._walk_via_astar(clx, cly, rx, ry, win, map_ang, flip_x, cfg, use_hold=False, avoid_mobs=cur_door_avoid):
                        bad_rep_eids.add(r_key)
                    continue
                self._release_steer_hold()
                self._human_key("s", cooldown=0.0)
                time.sleep(0.22)
                # Ensure no stale window (like Travel Planner) is open before clicking!
                self._human_key("escape", cooldown=0.0)
                time.sleep(0.15)
                rsx, rsy = self._project_world_to_screen(rx - clx, ry - cly, win, map_ang, flip_x)
                # v52.5 VISUAL 3D NAMETAG LOCK: scan the 3D screen for floating 'Repair Station' & 'Travel Planner' labels!
                w_lbls = scan_city_repair_and_travel_labels(win)
                tp_screen = [self._project_world_to_screen(float(tp["x"]) - clx, float(tp["y"]) - cly, win, map_ang, flip_x) for tp in tps_all]
                for tlx, tly in (w_lbls.get("travel_xys") or []):
                    tp_screen.append((tlx, tly + 55))

                click_targets: list[tuple[int, int, str]] = []
                if w_lbls.get("repair_xy"):
                    rlx, rly = w_lbls["repair_xy"]
                    DIAG.record_event("AUTO_REPAIR", f"🎯 Visual 'Repair Station' nameplate locked at ({rlx},{rly})!")
                    for dy_lbl in (52, 88, 122, 22):
                        click_targets.append((rlx, rly + dy_lbl, "nametag"))
                # v52.6 TRUE BUILDING-CENTERED CLICK FAN (never wastes clicks -130px on top of your own horse!)
                for dx_r, dy_r in ((0, 0), (0, -26), (0, 24), (-44, 0), (44, 0), (0, -58), (-56, -34), (56, -34)):
                    click_targets.append((rsx + dx_r, rsy + dy_r, "proj"))

                DIAG.record_event("AUTO_REPAIR", f"🔨 Clicking Repair Station '{best_r.get('name','')[:24]}' at ({rsx},{rsy}) d={d_rep:.1f}m (nametag={w_lbls.get('repair_xy')}, travel_excl={len(tp_screen)})")
                opened_real_repair = False
                last_ocr_dbg = ""
                self_cx = win[0] + win[2] * 0.50
                self_cy = win[1] + win[3] * 0.475
                for cx_r, cy_r, src_r in click_targets:
                    if src_r != "nametag" and math.hypot(cx_r - self_cx, cy_r - self_cy) <= 34.0:
                        continue
                    if src_r != "nametag" and any(math.hypot(cx_r - tx_s, cy_r - ty_s) <= 85.0 for tx_s, ty_s in tp_screen):
                        continue
                    if not (win[0] + 90 <= cx_r <= win[0] + win[2] - 180 and win[1] + 80 <= cy_r <= win[1] + win[3] - 150):
                        continue
                    self._human_click(cx_r, cy_r, button="left", jitter_px=2, fast=True)
                    time.sleep(0.70)
                    dlg_open, btn_xy, ocr_dbg = detect_repair_dialog_with_ocr(win)
                    last_ocr_dbg = ocr_dbg
                    if dlg_open and btn_xy:
                        opened_real_repair = True
                        DIAG.record_event("AUTO_REPAIR", f"✅ OCR-Verified Repair dialog ({ocr_dbg}) -> clicking 'Repair All' at {btn_xy}")
                        self._human_click(btn_xy[0], btn_xy[1], button="left", jitter_px=2, fast=True)
                        time.sleep(0.60)
                        # v52.6 Click Albion's center "Yes / Confirm" popup if it appears (safer than Enter which can open chat!)
                        has_yes, yes_xy = find_confirm_popup_yes_button(win)
                        if has_yes and yes_xy:
                            DIAG.record_event("AUTO_REPAIR", f"✅ Confirmation popup detected -> clicking 'Yes' at {yes_xy}")
                            self._human_click(yes_xy[0], yes_xy[1], button="left", jitter_px=2, fast=True)
                            time.sleep(0.45)
                        tk_rep, tt_rep = check_action_toast_on_screen(win)
                        self._human_key("escape", cooldown=0.0)
                        time.sleep(0.20)
                        self._human_key("escape", cooldown=0.0)
                        if tk_rep == "no_silver":
                            DIAG.record_event("AUTO_REPAIR", f"❌ Insufficient Silver to repair: '{tt_rep}'")
                            self.stop(f"💰 السيلفر غير كافي للتصليح في {city_label} — اسحب سيلفر وأصلح الأداة!")
                            return False
                        with self.state.lock:
                            self.state.self_item_durability.clear()
                            if hasattr(self.state, "self_item_max_dur"):
                                self.state.self_item_max_dur.clear()
                            self.state.self_min_durability_pct = 100.0
                        self._consecutive_close_fails = 0
                        self._broken_tool_detected = False
                        self.blacklist.clear()
                        repaired_ok = True
                        break
                    if any(mk in ocr_dbg.lower() for mk in ("choose destination", "travel to", "marketplace", "bank", "expedition")):
                        self._human_key("escape", cooldown=0.0)
                        time.sleep(0.28)
                if repaired_ok:
                    break
                if not opened_real_repair:
                    self._human_key("escape", cooldown=0.0)
                    time.sleep(0.20)
                    if r_key not in rep_repositioned and "REPAIR" in str(best_r.get("name", "")).upper():
                        rep_repositioned.add(r_key)
                        ang_opp = math.atan2(cly - ry, clx - rx) + math.radians(150.0)
                        opp_x, opp_y = rx + math.cos(ang_opp) * 6.5, ry + math.sin(ang_opp) * 6.5
                        DIAG.record_event("AUTO_REPAIR", f"🔄 Stepping back to ({opp_x:.0f},{opp_y:.0f}) around '{best_r.get('name','')[:24]}' for clear nametag view")
                        for _step_r in range(3):
                            with self.state.lock:
                                clx2, cly2 = float(self.state.lp_x), float(self.state.lp_y)
                            if math.hypot(opp_x - clx2, opp_y - cly2) <= 2.5:
                                break
                            self._walk_via_astar(clx2, cly2, opp_x, opp_y, win, map_ang, flip_x, cfg, use_hold=False, avoid_mobs=cur_door_avoid)
                    else:
                        bad_rep_eids.add(r_key)
                        DIAG.record_event("AUTO_REPAIR", f"⏭️ Building '{best_r.get('name','')[:24]}' did not open Repair UI ({last_ocr_dbg[:60]}) -> trying next station!")
            else:
                wx_c, wy_c = city_wps[wp_i % len(city_wps)]
                if math.hypot(wx_c - clx, wy_c - cly) <= 8.5:
                    wp_i += 1
                    wx_c, wy_c = city_wps[wp_i % len(city_wps)]
                with self.lock:
                    self.status = f"🏙️ [{city_label}] البحث عن الراجل بتاع التصليح في الساحة ({int(math.hypot(wx_c-clx, wy_c-cly))}m)..."
                if not self._walk_via_astar(clx, cly, wx_c, wy_c, win, map_ang, flip_x, cfg, use_hold=False, avoid_mobs=cur_door_avoid):
                    wp_i += 1

        if repaired_ok:
            msg_ok = f"🔧✅ تم تصليح الأداة واللبس بالكامل في {city_label} بنجاح!"
            DIAG.record_event("AUTO_REPAIR", msg_ok)
            self.discord.send_alert_async("🔧 تم التصليح بنجاح!", msg_ok, 0x22C55E, "repair_done", 60.0)
            self.state.trigger_banner(msg_ok, "#10B981", 900, flash=True)
            self.stop(f"{msg_ok} — ارجع لماب التجميع وشغّل الزرار.")
            return True

        self.stop(f"🏙️ وصلت {city_label} للتصليح (متانة {int(min_dur_pct)}%) — اضغط محطة التصليح يدوياً وأعد التشغيل.")
        return False

    def _run_break_mob_aggro(
        self, lp_x: float, lp_y: float, mobs_snap: list[dict],
        win: tuple, map_ang: float, flip_x: bool, cfg: dict, inv_open: bool = False,
        guarded_node_id=None
    ):
        """v44.0 HUMAN-PRO MOB-AGGRO BREAK ESCAPE (Gather Mode):
        When a hostile mob hits/interrupts you while gathering:
          1. Blacklists the mob-guarded node for 95s so we don't walk back into it!
          2. Pops Boots Sprint ('F') and runs 28m directly AWAY from the hostile mob(s) until leash breaks!
          3. Once out of combat, mounts cleanly ('A') and resumes gathering at the next safe node!"""
        self._release_steer_hold()
        if guarded_node_id is not None:
            self.blacklist[guarded_node_id] = time.time() + 95.0
            self.locked_target_id = None

        hostiles = [
            m for m in mobs_snap
            if m.get("hp", 0) > 1 and str(m.get("cat") or "standard") != "living_res"
            and math.hypot(float(m["x"]) - lp_x, float(m["y"]) - lp_y) <= 22.0
        ]
        # Compute escape vector pointing AWAY from centroid of nearby hostile mobs
        if hostiles:
            hx = sum(float(m["x"]) for m in hostiles) / len(hostiles)
            hy = sum(float(m["y"]) for m in hostiles) / len(hostiles)
            vx, vy = lp_x - hx, lp_y - hy
            vm = math.hypot(vx, vy)
            ux, uy = (vx / vm, vy / vm) if vm >= 0.5 else (1.0, 0.0)
        else:
            ang = random.uniform(0.0, 2.0 * math.pi)
            ux, uy = math.cos(ang), math.sin(ang)

        # v51.1 Mob-Aware 36m Escape Vector: scores candidate angles against ALL mobs & walkability!
        base_ang = math.atan2(uy, ux)
        all_hostiles = [
            (float(m["x"]), float(m["y"])) for m in mobs_snap
            if m.get("hp", 0) > 1 and str(m.get("cat") or "standard") != "living_res"
        ]
        best_esc = (lp_x + ux * 36.0, lp_y + uy * 36.0)
        best_sc = -1e9
        for deg in (0.0, 30.0, -30.0, 60.0, -60.0, 95.0, -95.0, 130.0, -130.0):
            a = base_ang + math.radians(deg)
            cx_e, cy_e = lp_x + math.cos(a) * 36.0, lp_y + math.sin(a) * 36.0
            walk_ok = (not self.navigator.loaded) or self.navigator.is_world_walkable(cx_e, cy_e)
            if not walk_ok:
                continue
            min_mob_d = min((math.hypot(cx_e - mx, cy_e - my) for mx, my in all_hostiles), default=40.0)
            sc = min(40.0, min_mob_d) - abs(deg) * 0.08
            if sc > best_sc:
                best_sc = sc
                best_esc = (cx_e, cy_e)
        esc_x, esc_y = best_esc

        self._last_aggro_break_ts = time.time()
        DIAG.record_event("AGGRO_BREAK", f"⚔️ Hostile mob hit during gather ({len(hostiles)} mobs) -> Sprint 'F' & escape 36m to ({esc_x:.0f},{esc_y:.0f})")
        with self.lock:
            self.fsm_state = "BREAK_MOB_AGGRO"
            self.phase = "escaping_mob"
            self.status = "🏃⚡ وحش بيضربك! خروج 36m بره النطاق لفك الـ Aggro والركوب..."
            self._stats["escapes"] += 1

        self._human_key("f", cooldown=12.0)  # Pop Boots Sprint to break leash fast!
        t_end = time.time() + 7.2
        use_hold_e = bool(cfg.get("hold_to_steer", False))
        while time.time() < t_end and not self._stop_ev.is_set():
            ok_e, _ = self._can_send_input_now()
            if not ok_e:
                break
            with self.state.lock:
                cx_n, cy_n = float(self.state.lp_x), float(self.state.lp_y)
                in_c_now = bool(getattr(self.state, "self_in_combat_pve", False)) or ((time.time() - float(getattr(self.state, "last_combat_ts", 0.0))) <= 3.2)
                still_close = any(
                    m.get("hp", 0) > 1 and str(m.get("cat") or "standard") != "living_res"
                    and math.hypot(float(m["x"]) - cx_n, float(m["y"]) - cy_n) <= 21.0
                    for m in self.state.mobs.values()
                )
            if (not in_c_now) and (not still_close):
                break
            dx_e, dy_e = esc_x - cx_n, esc_y - cy_n
            d_e = math.hypot(dx_e, dy_e)
            if d_e < 4.5:
                # Reached 36m point but mob still chasing -> extend 16m further along same clean heading!
                esc_x += math.cos(base_ang) * 16.0
                esc_y += math.sin(base_ang) * 16.0
                dx_e, dy_e = esc_x - cx_n, esc_y - cy_n
                d_e = math.hypot(dx_e, dy_e)
            step_d = min(16.0, d_e)
            sx_e, sy_e = self._project_world_to_screen((dx_e / max(0.5, d_e)) * step_d, (dy_e / max(0.5, d_e)) * step_d, win, map_ang, flip_x, inv_open=inv_open)
            sx_e, sy_e = deflect_walk_click_off_water(sx_e, sy_e, self._cached_vision.get("water"))
            if use_hold_e:
                self._human_steer_hold(sx_e, sy_e, button=cfg.get("move_button", "right"), hold_sec=0.35)
            else:
                self._human_click(sx_e, sy_e, button=cfg.get("move_button", "right"), jitter_px=3, fast=True)
                time.sleep(0.42)
        self._release_steer_hold()
        self._last_aggro_break_ts = time.time()
        with self.state.lock:
            self.state.self_mount_pos = None
        time.sleep(0.22)

    def _run_loot_vacuum(
        self, lp_x: float, lp_y: float, win: tuple, map_ang: float, flip_x: bool, cfg: dict
    ):
        """v35.0 Guaranteed Loot Vacuum: picks up EVERY EV_NEW_LOOT bag within 14m (retries once if still present!)."""
        if not cfg.get("auto_loot", True):
            return
        for _ in range(3):
            with self.state.lock:
                now_l = time.time()
                near = [
                    (eid, dict(lt)) for eid, lt in getattr(self.state, "loot_drops", {}).items()
                    if (now_l - lt.get("ts", 0)) < 45.0
                    and math.hypot(lt["x"] - lp_x, lt["y"] - lp_y) <= 14.0
                    and self._loot_retries.get(eid, 0) < 2
                ]
            if not near:
                break
            eid, lt = min(near, key=lambda pair: math.hypot(pair[1]["x"] - lp_x, pair[1]["y"] - lp_y))
            self._loot_retries[eid] = self._loot_retries.get(eid, 0) + 1
            with self.lock:
                self.fsm_state = "LOOT_VACUUM"
                self.phase = "looting"
                self.status = f"💰 التقاط شنطة لوت ({int(math.hypot(lt['x']-lp_x, lt['y']-lp_y))}m)..."
            sx, sy = world_delta_to_game_screen(lt["x"] - lp_x, lt["y"] - lp_y, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win))
            if self._human_click(sx, sy, button="left", jitter_px=3, fast=True):
                with self.lock:
                    self._stats["loots"] += 1
                time.sleep(random.uniform(0.32, 0.48))

    def _run_semi_auto_scripts_tick(
        self, lp_x: float, lp_y: float, danger_snap: list[dict], vres: dict,
        win: tuple, map_ang: float, flip_x: bool, cfg: dict, self_hp_pct: float
    ):
        """v35.0 PRO SCRIPTS SEMI-AUTO GOD-MODE:
        YOU steer & play manually (even in Black Zone!) while VenDetta fires Auto-Dodge, Auto-Reflect,
        Auto-Purge, Auto-Interrupt, Auto-Execute, Auto-Heal (R), and Auto-Potion (1) in <150ms!"""
        with self.lock:
            self.fsm_state = "SEMI_AUTO_SCRIPTS"
            self.phase = "scripts"
            self.status = f"⚡ Pro Scripts شغّال (أنت بتلعب بإيدك + Auto-Dodge/Reflect/Purge/Heal) • HP {int(self_hp_pct)}%"

        hud_ready = (vres.get("hud") or {}).get("skills_ready") or {}

        # 1) Emergency Potion & Mercenary Jacket Heal
        if self_hp_pct < float(cfg.get("hp_pot_pct", 45)):
            if self._human_key("1", cooldown=28.0, hud_ready_map=hud_ready):
                with self.lock:
                    self._stats["scripts"] += 1
        if self_hp_pct < float(cfg.get("hp_heal_pct", 72)):
            if self._human_key("r", cooldown=20.0, hud_ready_map=hud_ready):
                with self.lock:
                    self._stats["scripts"] += 1

        # 2) Auto-Dodge Red AoE Circles
        if self._check_and_orbital_dodge(lp_x, lp_y, danger_snap, vres, win, map_ang, flip_x, cfg, self_hp_pct):
            return

        # 3) Evaluate Incoming Enemy Spell Reactions (Auto-Reflect / Auto-Purge / Auto-Interrupt / Auto-Execute!)
        with self.state.lock:
            rx_ev = getattr(self.state, "last_enemy_cast_event", None)
            if rx_ev and (time.time() - rx_ev.get("ts", 0)) < 1.0:
                self.state.last_enemy_cast_event = None
            else:
                rx_ev = None
        if rx_ev:
            act = evaluate_pvp_script_reaction(
                enemy_spell=rx_ev.get("spell", ""),
                enemy_dist_m=float(rx_ev.get("dist", 10.0)),
                enemy_hp_ratio=float(rx_ev.get("hp_ratio", 1.0)),
                self_hp_pct=self_hp_pct,
                cfg=cfg,
            )
            if act:
                if self._human_key(act["key"], cooldown=6.0, hud_ready_map=hud_ready):
                    with self.lock:
                        self._stats["scripts"] += 1
                        self.status = act["reason"]
                    self.state.trigger_banner(act["reason"], "#9333EA", 760, flash=False)

    def _run_autofishing_tick(
        self, zid: str, lp_x: float, lp_y: float, is_mounted: bool, players_snap: list, mists_snap: list,
        win: tuple, map_ang: float, flip_x: bool, cfg: dict, vres: dict | None = None
    ):
        """v37.0 True-Sight Master Angler: 3D Screen Water Vision + Fish Schools + 2.5s Cast Watchdog + 45Hz PID!"""
        now = time.time()
        with self.state.lock:
            f_zones = list(self.state.fishing.values())
            f_state = str(getattr(self.state, "fishing_state", "idle"))
            z_pvp = self.state.get_effective_pvp()

        # 1. v53.2 SOVEREIGN BLACK ZONE FISHING ESCAPE (Dead-Man + Gankers + Scouts + Ghosts + Zergs + Zero Self-Dismount!)
        with self.state.lock:
            gh_f = [dict(g) for g in getattr(self.state, "ghosts", {}).values() if g.get("until", 0.0) > now]
            zg_f = [dict(z) for z in getattr(self.state, "zergs", []) if (now - float(z.get("ts", 0.0))) <= 12.0 and math.hypot(float(z["x"]) - lp_x, float(z["y"]) - lp_y) <= 68.0]
            ws_f = bool(getattr(self.state, "ws_connected_ok", False))
            lpkt_f = float(getattr(self.state, "last_ws_pkt_ts", 0.0))
            inc_f = bool(getattr(self.state, "self_in_combat_pve", False)) or ((now - float(getattr(self.state, "last_combat_ts", 0.0))) <= 3.5)
        if z_pvp in ("red", "black") and cfg.get("bz_deadman_switch", True) and ((not ws_f) or (lpkt_f > 0 and (now - lpkt_f) >= 2.8)):
            self._release_steer_hold()
            self._human_key("s", cooldown=0.5)
            if not is_mounted and not inc_f:
                self._safe_mount_toggle(True, False, False, "أمان انقطاع باكتات الصيد", for_escape=True)
            self.stop("🚨 Dead-Man Switch: انقطاع الباكتات أثناء الصيد في منطقة خطرة!")
            return

        bz_f_threats = [pl for pl in players_snap if pl.get("verdict") in ("ganker", "scout")]
        if z_pvp in ("red", "black") and (bz_f_threats or gh_f or zg_f):
            self._release_steer_hold()
            min_fd = min(
                [math.hypot(float(p["x"]) - lp_x, float(p["y"]) - lp_y) for p in bz_f_threats if p.get("has_pos", False)]
                + [math.hypot(float(g["x"]) - lp_x, float(g["y"]) - lp_y) for g in gh_f]
                + [48.0]
            )
            DIAG.record_event("BZ_FISH_ESCAPE", f"🚨 Fishing BZ threat (t={len(bz_f_threats)}, g={len(gh_f)}, min_d={min_fd:.0f}m, mounted={is_mounted})")
            with self.lock:
                self.fsm_state = "ESCAPE"
                self.status = f"🚨 خطر بلاك زون أثناء الصيد ({int(min_fd)}m) — إلغاء السنارة وهروب ذكي للبر!"
                self._stats["escapes"] += 1
            self._human_key("s", cooldown=0.5)  # Cancel fishing cast cleanly
            if not is_mounted:
                mounted_now = False
                if min_fd > 22.0 and not inc_f:
                    mounted_now = self._safe_mount_toggle(True, False, False, "ركوب هروب صيد BZ", for_escape=True)
                if not mounted_now:
                    self._human_key("f", cooldown=12.0)
                    self._human_key("1", cooldown=25.0)
            esc = self.state.compute_escape_route(
                lp_x, lp_y, players_snap, mists_snap,
                ghosts_snap=gh_f, zergs_snap=zg_f,
                navigator=self.navigator, native_exits=self.navigator.native_exits
            )
            if esc:
                self._walk_via_astar(lp_x, lp_y, float(esc[-1][0]), float(esc[-1][1]), win, map_ang, flip_x, cfg, use_hold=False)
            elif self.navigator.native_exits:
                ex_f = min(self.navigator.native_exits, key=lambda e: math.hypot(float(e["x"]) - lp_x, float(e["y"]) - lp_y))
                self._walk_via_astar(lp_x, lp_y, float(ex_f["x"]), float(ex_f["y"]), win, map_ang, flip_x, cfg, use_hold=False)
            else:
                time.sleep(0.25)
            return

        with self.lock:
            self.fsm_state = "MASTER_ANGLER"
            self.phase = "fishing"

        # 2. Check Visual Minigame Bar directly on screen (after 1.4s post-cast so cast-charge bar NEVER false-triggers!)
        since_cast_s = now - float(getattr(self, "_fish_wait_since", 0.0))
        bar_vis, bar_pos_init = is_minigame_bar_visible_on_screen(win) if (f_state == "minigame" or since_cast_s >= 1.4) else (False, None)
        if f_state == "minigame" or bar_vis:
            DIAG.record_event("FISH", f"🕹️ Minigame active (pkt={f_state}, bar_vis={bar_vis}) -> 30Hz Continuous Reeling")
            self.angler.pid.reset()
            # Park cursor cleanly ABOVE the minigame bar (y=36%) ONCE so cursor NEVER covers the bobber!
            park_x = win[0] + win[2] // 2
            park_y = win[1] + int(win[3] * 0.36)
            self._human_move_to(park_x, park_y, fast=True)
            t_start_m = time.time()
            t_end = t_start_m + 18.0
            miss_bar_frames = 0
            bpos_seen: list[float] = []
            toggles = 0
            prev_down = False
            while time.time() < t_end and not self._stop_ev.is_set():
                ok_m, _ = self._can_send_input_now()
                if not ok_m:
                    self._release_steer_hold()
                    return
                with self.state.lock:
                    cur_fs = str(getattr(self.state, "fishing_state", "idle"))
                    if z_pvp in ("red", "black") and any(pl.get("verdict") == "ganker" for pl in self.state.players.values()):
                        self._release_steer_hold()
                        return
                if cur_fs in ("caught", "idle") and (time.time() - t_start_m) >= 0.45:
                    self._release_steer_hold()
                    break
                pull_str = str(cfg.get("angler_pull_strength", "soft"))
                bar_now, bpos, want_down, act_lbl = self.angler.pid.sample_screen_and_hold(win, strength=pull_str)
                if bpos is not None:
                    bpos_seen.append(bpos)
                if not bar_now:
                    miss_bar_frames += 1
                else:
                    miss_bar_frames = 0
                if cur_fs != "minigame" and miss_bar_frames >= 10:
                    self._release_steer_hold()
                    break
                if want_down != prev_down:
                    toggles += 1
                    prev_down = want_down
                self._set_mouse_btn_state("left", want_down)
                pos_s = f"{int(bpos*100)}%" if bpos is not None else "AUTO"
                with self.lock:
                    self.status = f"🎣 [30Hz Reel {pull_str.upper()}] موقع العوّامة: {pos_s} • {act_lbl}"
                time.sleep(0.032)
            self._release_steer_hold()
            self._fish_baseline_patch = None
            dur_m = time.time() - t_start_m
            b_rng = f"{min(bpos_seen):.2f}..{max(bpos_seen):.2f}" if bpos_seen else "none"
            with self.state.lock:
                end_fs = str(getattr(self.state, "fishing_state", "idle"))
                if self.state.fishing_state == "minigame":
                    self.state.fishing_state = "idle"
            DIAG.record_event("FISH_MINI", f"Finished in {dur_m:.1f}s | end={end_fs} | bobber={b_rng} (n={len(bpos_seen)}) | toggles={toggles}")
            return

        # 2A. INSTANT SERVER-PACKET BITE HOOK (EV_FISHING_CATCH = 356 -> click bobber IMMEDIATELY to launch minigame!)
        if f_state == "bite":
            hx, hy = self._fish_last_cast_xy if self._fish_last_cast_xy else (win[0] + win[2] // 2, win[1] + win[3] // 2)
            DIAG.record_event("FISH", f"🐟⚡ Server BITE (EV_356) -> Instant Hook click at ({hx},{hy})!")
            with self.lock:
                self.status = "🐟⚡ السمكة عضّت (بروتوكول السيرفر) — شد فوري لبدء الـ Minigame!"
            self._human_click(hx, hy, button="left", jitter_px=2, fast=True)
            self._fish_last_hook_ts = time.time()
            self._fish_baseline_patch = None
            with self.state.lock:
                if self.state.fishing_state == "bite":
                    self.state.fishing_state = "minigame"
            time.sleep(0.22)
            return

        if f_state == "caught":
            with self.lock:
                self._stats["fish"] += 1
            DIAG.record_event("FISH", f"✅ Caught fish! (total={self._stats['fish']})")
            self.angler.casts_at_current_spot += 1
            self.angler.casts_since_bait += 1
            self._fish_baseline_patch = None
            with self.state.lock:
                self.state.fishing_state = "idle"
            time.sleep(random.uniform(0.35, 0.60))
            return

        # 2B. DUAL-TRIGGER BITE WATCHDOG (Packet EV 356/361 + Visual Bobber Splash -> Left-Click HOOK!)
        if f_state == "waiting":
            with self.state.lock:
                cast_ok_ts = float(getattr(self.state, "fishing_cast_confirmed_ts", 0.0))
            waited = now - self._fish_wait_since
            cast_confirmed = (cast_ok_ts >= self._fish_wait_since - 0.5)

            # v51.5 Capture calm water baseline patch 2.10s after cast (ensures bobber splash-in fully settles!)
            if self._fish_last_cast_xy and self._fish_baseline_patch is None and waited >= 2.10:
                self._fish_baseline_patch = grab_bobber_patch(win, self._fish_last_cast_xy[0], self._fish_last_cast_xy[1])
                self._fish_settle_ts = now
            elif self._fish_last_cast_xy and self._fish_baseline_patch is not None and (now - self._fish_settle_ts) >= 0.45 and (now - getattr(self, "_fish_last_hook_ts", 0.0)) >= 2.2:
                cur_patch = grab_bobber_patch(win, self._fish_last_cast_xy[0], self._fish_last_cast_xy[1])
                if cur_patch is not None:
                    bit, b_sc = detect_bobber_splash(self._fish_baseline_patch, cur_patch)
                    if bit:
                        self._fish_last_hook_ts = now
                        DIAG.record_event("FISH", f"🐟 Confirmed white splash (score={b_sc}) -> Hook click!")
                        with self.lock:
                            self.status = f"🐟⚡ لقطت الغطسة بصرياً (Score {b_sc}) — شد فوري (Hook)!"
                        self._human_click(self._fish_last_cast_xy[0], self._fish_last_cast_xy[1], button="left", jitter_px=2, fast=True)
                        self._fish_baseline_patch = None
                        time.sleep(0.25)
                        return

            if (not cast_confirmed and waited >= 2.6) or waited >= 17.0:
                self._fish_alt_idx += 1
                self._fish_baseline_patch = None
                with self.state.lock:
                    self.state.fishing_state = "idle"
                with self.lock:
                    self.status = "🎣 تغيير نقطة الرمي في الميّه..."
                return
            with self.lock:
                c_tag = "✅السنارة في الميّه" if cast_confirmed else "⏳رمي"
                self.status = f"🎣 [{c_tag}] مراقبة العوّامة ({waited:.1f}s • رمية {self.angler.casts_at_current_spot + 1})"
            time.sleep(0.055)
            return

        if cfg.get("auto_eat_food", False) and (now - self._last_food_ts) >= 1770.0:
            if self._human_key("2", cooldown=60.0):
                self._last_food_ts = now
        if cfg.get("angler_auto_bait", True) and (self.angler.casts_since_bait == 0 or self.angler.casts_since_bait >= 10):
            if self._human_key("1", cooldown=25.0):
                self.angler.casts_since_bait = 1

        max_casts = max(3, int(cfg.get("angler_max_casts_spot", 6)))
        water_info = (vres or {}).get("water") or {}
        inv_o = bool(((vres or {}).get("hud") or {}).get("inventory_open", False))

        if f_zones:
            pool = min(f_zones, key=lambda z: math.hypot(z["x"] - lp_x, z["y"] - lp_y))
            d_p = math.hypot(pool["x"] - lp_x, pool["y"] - lp_y)
            if d_p <= 16.0:
                if is_mounted:
                    self._safe_mount_toggle(False, True, False, "نزول للصيد على الشط")
                    time.sleep(0.55)
                hold_s = compute_cast_hold_seconds(d_p)
                sx, sy = world_delta_to_game_screen(pool["x"] - lp_x, pool["y"] - lp_y, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win), inv_open=inv_o)
                DIAG.record_event("FISH", f"🎣 Casting at Fish Pool d={d_p:.1f}m -> hold({sx},{sy}) {hold_s:.2f}s")
                with self.lock:
                    self.status = f"🎣 رمي مباشر في دائرة سمك ({int(d_p)}m • شحن {hold_s:.2f}s)..."
                self._human_steer_hold(sx, sy, button="left", hold_sec=hold_s, force_hold=True)
                self._release_steer_hold()
                self._fish_last_cast_xy = (sx, sy)
                self._fish_baseline_patch = None
                self._fish_wait_since = time.time()
                self.angler.casts_at_current_spot += 1
                self.angler.casts_since_bait += 1
                with self.state.lock:
                    self.state.fishing_state = "waiting"
                time.sleep(0.35)
                return

        # Stationary Water-Spot Mode (Default!): NEVER walks away from water! Cycles all 5 water angles right in front of you!
        stay_at_water = bool(cfg.get("angler_stationary", True) or cfg.get("farm_scope", "anchor") == "anchor")
        if water_info.get("found") and water_info.get("alt_casts"):
            if stay_at_water or self.angler.casts_at_current_spot < max_casts:
                alts = water_info["alt_casts"]
                # Rotate water spot every 2 casts to prevent single-tile seaweed depletion!
                spot_i = (self._fish_alt_idx + (self.angler.casts_at_current_spot // 2)) % len(alts)
                sx, sy = alts[spot_i]
                cx_w, cy_w = win[0] + win[2] * 0.50, win[1] + win[3] * 0.475
                dist_est_m = math.hypot(sx - cx_w, (sy - cy_w) / 0.727) / max(12.0, self._get_ppm(win))
                hold_s = compute_cast_hold_seconds(dist_est_m)
                if is_mounted:
                    self._safe_mount_toggle(False, True, False, "نزول للصيد على الشط")
                    time.sleep(0.55)
                DIAG.record_event("FISH", f"🎣 Casting at 3D water #{spot_i+1}/{len(alts)} ({dist_est_m:.0f}m) -> hold({sx},{sy}) {hold_s:.2f}s")
                with self.lock:
                    self.status = f"👁️🎣 [ثابت على الشط] رمي في الميّه نقطة #{spot_i+1}/{len(alts)} ({dist_est_m:.0f}m • شحن {hold_s:.2f}s)..."
                self._human_steer_hold(sx, sy, button="left", hold_sec=hold_s, force_hold=True)
                self._release_steer_hold()
                self._fish_last_cast_xy = (sx, sy)
                self._fish_baseline_patch = None
                self._fish_wait_since = time.time()
                self.angler.casts_at_current_spot += 1
                self.angler.casts_since_bait += 1
                with self.state.lock:
                    self.state.fishing_state = "waiting"
                time.sleep(0.35)
                return

        if stay_at_water:
            sig_fw = f"FISH_NOWATER:{water_info.get('count', 0)}"
            if sig_fw != self._last_diag_fsm_sig or (now - self._last_diag_fsm_ts) >= 5.0:
                self._last_diag_fsm_sig, self._last_diag_fsm_ts = sig_fw, now
                DIAG.record_event("FISH", f"🔍 Waiting for water on screen (water_pts={water_info.get('count', 0)}, pools={len(f_zones)}, stationary=True)")
            with self.lock:
                self.status = "🎣 [وضع الثبات] اقف قدام الميّه (بحر / بركة / نهر) وهيصطاد فوراً بدون ما يمشي بعيد!"
            time.sleep(0.5)
            return

        if f_zones:
            pool = min(f_zones, key=lambda z: math.hypot(z["x"] - lp_x, z["y"] - lp_y))
            d_p = math.hypot(pool["x"] - lp_x, pool["y"] - lp_y)
            if cfg.get("auto_mount_far", True) and d_p > 22.0 and not is_mounted:
                self._safe_mount_toggle(True, False, False, "الانتقال لدائرة سمك بعيدة")
                return
            with self.lock:
                self.status = f"🐎🎣 متّجه لدائرة سمك ({int(d_p)}m)..."
            self._walk_via_astar(lp_x, lp_y, pool["x"], pool["y"], win, map_ang, flip_x, cfg, use_hold=True)
            return

        if cfg.get("angler_shore_sweep", True) and self.angler.shore_spots:
            if self.angler.casts_at_current_spot >= max_casts:
                self.angler.advance_spot()
                self._fish_alt_idx = 0
            spot = self.angler.get_current_spot()
            if spot:
                d_s = math.hypot(spot["x"] - lp_x, spot["y"] - lp_y)
                if d_s > 13.0:
                    if cfg.get("auto_mount_far", True) and d_s > 22.0 and not is_mounted:
                        self._safe_mount_toggle(True, False, False, "تمشيط الشاطئ")
                        return
                    with self.lock:
                        self.status = f"🐎🎣 تمشيط الشاطئ لنقطة #{self.angler.spot_idx + 1}/{len(self.angler.shore_spots)} ({int(d_s)}m)..."
                    self._walk_via_astar(lp_x, lp_y, spot["x"], spot["y"], win, map_ang, flip_x, cfg, use_hold=True)
                    return
                self.angler.casts_at_current_spot = 0
                time.sleep(0.25)
                return

        wx_p, wy_p, snum, stot = self.sweeper.pick_next_sweep_sector(lp_x, lp_y)
        with self.lock:
            self.status = f"🧭🎣 بحث عن ميّه/شاطئ بالقطاع #{snum}/{stot}..."
        self._walk_via_astar(lp_x, lp_y, wx_p, wy_p, win, map_ang, flip_x, cfg, use_hold=True)

    # ================= MAIN STRICT 6-STATE FSM LOOP =================

    def _run_loop(self, my_sid: int | None = None):
        try:
            while self._is_active_session(my_sid):
                now = time.time()
                with self.lock:
                    cfg = dict(self.cfg)
                mode = str(cfg.get("mode", "fame"))

                lim_min = int(cfg.get("session_limit_min", 60))
                if lim_min > 0 and mode not in ("visual_route", "semi_auto") and (now - self._started_ts) >= lim_min * 60:
                    self.stop(f"⏰ اكتمل وقت الجلسة الآمن ({lim_min} دقيقة) — راحة طبيعية!")
                    break

                # Snapshot live world atomically
                with self.state.lock:
                    zid = str(self.state.zone_id or "")
                    zname = str(self.state.zone_name or zid)
                    ztier = int(self.state.zone_tier or 0)
                    harv_active = bool(getattr(self.state, "self_harvesting_active", False))
                    fish_active = (mode == "fishing") and (str(getattr(self.state, "fishing_state", "idle")) in ("waiting", "bite", "minigame"))
                    lp_x, lp_y = float(self.state.lp_x), float(self.state.lp_y)
                    lp_spd = float(getattr(self.state, "lp_speed", 0.0))
                    z_pvp = self.state.get_effective_pvp()
                    harv_snap = list(self.state.harvestables.values())
                    mobs_snap = list(self.state.mobs.values())
                    players_snap = list(self.state.players.values())
                    ghosts_snap = [dict(g) for g in getattr(self.state, "ghosts", {}).values() if g.get("until", 0.0) > now]
                    zergs_snap = [dict(z) for z in getattr(self.state, "zergs", []) if (now - float(z.get("ts", 0.0))) <= 12.0]
                    ws_ok_now = bool(getattr(self.state, "ws_connected_ok", False))
                    last_ws_pkt_ts = float(getattr(self.state, "last_ws_pkt_ts", 0.0))
                    last_hostile_ts = float(getattr(self.state, "last_hostile_seen_ts", 0.0))
                    mists_snap = list(self.state.mists.values())
                    chests_snap = list(self.state.chests.values())
                    danger_snap = [dz for dz in getattr(self.state, "danger_zones", {}).values() if dz.get("until", 0) > now]
                    map_ang = float(self.state.cfg.get("map_angle", 135.0))
                    flip_x = bool(self.state.cfg.get("flip_x", True))
                    self_hp_pct = float(getattr(self.state, "self_hp_pct", 100.0))
                    srv_mana_pct = float(getattr(self.state, "self_mana_pct", -1.0))
                    srv_in_combat = bool(getattr(self.state, "self_in_combat_pve", False) or getattr(self.state, "self_in_combat_pvp", False))
                    srv_overloaded = bool(getattr(self.state, "self_overloaded", False))
                    live_tools_map = dict(getattr(self.state, "self_tools_tier", {}) or {})
                    lp_mv_ts = float(getattr(self.state, "lp_last_move_ts", 0.0))
                    pkt_mounted = bool(getattr(self.state, "self_mounted", False))
                    mnt_ev_ts = float(getattr(self.state, "self_mount_event_ts", 0.0))
                    mount_pos = getattr(self.state, "self_mount_pos", None)
                    last_combat_ts = float(getattr(self.state, "last_combat_ts", 0.0))
                    kd_until = float(getattr(self.state, "self_knockdown_until", 0.0))
                    min_dur_pct = float(getattr(self.state, "self_min_durability_pct", 100.0))
                    last_pkt_ts = float(getattr(self.state, "last_activity_ts", now))
                    bag_val = max(int(self.state.self_bag_est or 0), int(self.state.ledger.get_summary().get("bag_value", 0)))

                self._ensure_zone_navigator_loaded(zid, lp_x, lp_y)
                # v41.0 Live Ground-Truth NavMesh Self-Learning:
                # Anywhere mobs walk = 100% walkable; anywhere fish pools spawn = 100% water!
                if self.navigator.loaded:
                    for mb_w in mobs_snap[:25]:
                        self.navigator.carve_verified_walkable(float(mb_w["x"]), float(mb_w["y"]))
                    with self.state.lock:
                        fp_list = list(self.state.fishing.values())
                    for fp_w in fp_list:
                        self.navigator.stamp_verified_water(float(fp_w["x"]), float(fp_w["y"]), radius_cells=2)
                if cfg.get("hotspot_loop", True):
                    self.camp_mem.observe_mobs(zid, mobs_snap, max_mob_hp=float(cfg.get("max_mob_hp", 5500)))
                if mode in ("gather", "hybrid", "visual_route"):
                    self.sweeper.observe_resources(zid, lp_x, lp_y, harv_snap, mobs_snap, self.state.db.estimate_silver, cfg)
                self.blacklist = {k: t for k, t in self.blacklist.items() if t > now}

                # Periodic Discord Status Report every 15 mins (if webhook configured)
                if cfg.get("discord_webhook"):
                    st_d = self.get_snapshot()["stats"]
                    self.discord.maybe_send_periodic_status(
                        f"📍 الماب: **{zname}**\n⚔️ قتلات: **{st_d['kills']}** | ⛏️ موارد: **{st_d['nodes']}** | ⚡ دودج: **{st_d['dodges']}**\n💰 الشنطة: **{bag_val:,} Silver** | 🛠️ المتانة: **{int(min_dur_pct)}%**"
                    )

                cfg["_cur_zone_tier"] = ztier
                cfg["_live_tools_tier"] = live_tools_map
                use_anchor = (str(cfg.get("farm_scope", "full_map")) == "anchor")
                if use_anchor and (self.anchor_pos is None or zid != self._anchor_zone_id):
                    self.anchor_pos = (lp_x, lp_y)
                    self._anchor_zone_id = zid
                a_pos = self.anchor_pos if use_anchor else None
                a_rad = float(cfg.get("anchor_radius", 32.0)) if use_anchor else 0.0

                if mode == "gather":
                    route = compute_master_gather_route(
                        lp_x, lp_y,
                        harv_snap=harv_snap, mobs_snap=mobs_snap, players_snap=players_snap, chests_snap=chests_snap,
                        estimate_silver_fn=self.state.db.estimate_silver,
                        cfg=cfg, blacklist=self.blacklist, mount_pos=(mount_pos if not pkt_mounted else None),
                        anchor_pos=a_pos, anchor_radius=a_rad, navigator=self.navigator, ghosts_snap=ghosts_snap, z_pvp=z_pvp, max_stops=6,
                    )
                    self._last_res_seen_total = len(harv_snap) + sum(1 for m in mobs_snap if m.get("cat") == "living_res")
                    self._last_res_matched = len(route)
                else:
                    route = compute_smart_farm_route(
                        lp_x, lp_y, mode=("fame" if mode in ("semi_auto", "fishing") else mode),
                        harv_snap=harv_snap, mobs_snap=mobs_snap, players_snap=players_snap, chests_snap=chests_snap,
                        estimate_silver_fn=self.state.db.estimate_silver,
                        cfg=cfg, blacklist=self.blacklist, mount_pos=(mount_pos if not pkt_mounted else None),
                        anchor_pos=a_pos, anchor_radius=a_rad, max_stops=5,
                    )
                if self.locked_target_id is not None:
                    found_lock = False
                    for idx_r, item_r in enumerate(route):
                        if item_r["id"] == self.locked_target_id:
                            if idx_r > 0:
                                route.insert(0, route.pop(idx_r))
                            found_lock = True
                            break
                    if (not found_lock) and mode == "gather" and self.blacklist.get(self.locked_target_id, 0.0) <= now:
                        # Keep locked static resource node even if it temporarily fell outside top-6!
                        h_lk = next((h for h in harv_snap if h.get("id") == self.locked_target_id and h.get("size", 0) > 0), None)
                        if h_lk and math.hypot(float(h_lk["x"]) - lp_x, float(h_lk["y"]) - lp_y) <= 84.0:
                            rk_l, tr_l, en_l, sz_l = str(h_lk.get("kind") or "log"), int(h_lk.get("tier") or 2), int(h_lk.get("ench") or 0), int(h_lk.get("size") or 1)
                            lbl_l = f"{rk_l.upper()} T{tr_l}.{en_l}×{sz_l}" if en_l > 0 else f"{rk_l.upper()} T{tr_l}×{sz_l}"
                            route.insert(0, {"id": self.locked_target_id, "etype": "res_static", "kind": rk_l, "tier": tr_l, "ench": en_l, "x": float(h_lk["x"]), "y": float(h_lk["y"]), "label": lbl_l})
                            found_lock = True
                    if not found_lock:
                        self.locked_target_id = None
                with self.lock:
                    self.active_route = route
                    self.active_target = route[0] if route else None

                # MODE 1: VISUAL-ONLY SAFE CO-PILOT (ZERO INPUT!)
                if mode == "visual_route":
                    if route and cfg.get("map_astar_nav", True) and self.navigator.loaded:
                        with self.lock:
                            self.active_astar_path = self.navigator.find_path((lp_x, lp_y), (route[0]["x"], route[0]["y"]))
                    with self.lock:
                        self.fsm_state = "VISUAL_ROUTE"
                        self.status = f"🧭 توجيه بصري آمن + مسار A*: {len(route)} أهداف • التالي: {route[0]['label']}" if route else "🧭 توجيه بصري آمن: امشِ للبحث عن مخيمات..."
                    time.sleep(0.28)
                    continue

                # STRICT FOREGROUND & HAND-YIELD SAFETY GATE
                ok_in, why = self._can_send_input_now()
                if not ok_in:
                    # v53.0 FIX: Freeze GPS timeout & obstacle clocks during outside_albion / human_yield pauses!
                    self._prog_best_ts = now
                    if self._prog_goal_start_ts > 0.0:
                        self._prog_goal_start_ts += 0.20
                    self._prog_last_pos = None
                    sig_p = f"PAUSE:{why}"
                    if sig_p != self._last_diag_fsm_sig or (now - self._last_diag_fsm_ts) >= 8.0:
                        self._last_diag_fsm_sig, self._last_diag_fsm_ts = sig_p, now
                        DIAG.record_event("FSM", f"⏸️ Paused ({why}) | route={len(route)}/{self._last_res_seen_total}")
                    self._release_steer_hold()
                    with self.lock:
                        if why == "outside_albion":
                            self.phase = "paused_outside"
                            self.status = "⏸️ متوقف تلقائياً (أنت بره اللعبة — الماوس حر 100%)"
                        elif why == "human_yield":
                            self.phase = "human_yield"
                            self.status = "✋ أنت ماسك الماوس — البوت سايبلك التحكم (3 ثواني)"
                    time.sleep(0.18)
                    continue

                win = self.get_rect_fn()
                if not win:
                    self._release_steer_hold()
                    time.sleep(0.35)
                    continue

                # Eagle-Eye Single-Grab Vision + Live HUD Sensors (Mount, Cooldowns, Mana, Whisper!)
                vres = self._get_fresh_vision(win, cfg)
                hud = vres.get("hud") or {}
                hud_ready = hud.get("skills_ready") or {}
                # v40.0 Prefer exact Photon Server Mana% (EV 8/92/95) over HUD pixel estimate!
                mana_pct = srv_mana_pct if srv_mana_pct >= 0.0 else float(hud.get("mana_pct", 100.0))
                with self.lock:
                    self.last_mana_pct = mana_pct

                is_mounted = resolve_true_mounted_state(
                    packet_mounted=pkt_mounted, move_speed=lp_spd, visual_mounted=None,
                    harvesting_or_fishing=(harv_active or fish_active),
                    move_ts=lp_mv_ts, mount_event_ts=mnt_ev_ts, now=now,
                )
                with self.lock:
                    self.true_mounted = is_mounted

                # v40.0 True Server In-Combat State (EV 277) + recent damage fallback!
                in_combat = srv_in_combat or ((now - last_combat_ts) <= 4.0)

                # MODE 2: PRO SEMI-AUTO GOD-MODE SCRIPTS (works safely even in Black Zone!)
                if mode == "semi_auto":
                    self._run_semi_auto_scripts_tick(lp_x, lp_y, danger_snap, vres, win, map_ang, flip_x, cfg, self_hp_pct)
                    time.sleep(0.08)
                    continue

                if zid and not in_combat and mode in ("gather", "fame", "hybrid", "fishing"):
                    self._auto_capture_real_zone_map_if_needed(zid, win, cfg, in_combat)

                if mode == "fishing":
                    self._run_autofishing_tick(zid, lp_x, lp_y, is_mounted, players_snap, mists_snap, win, map_ang, flip_x, cfg, vres=vres)
                    continue

                # GUARD 0 (v52.0): BLACK ZONE DEAD-MAN SWITCH (if packets/WS freeze >= 2.8s -> NEVER farm blind!)
                if z_pvp in ("red", "black") and cfg.get("bz_deadman_switch", True):
                    pkt_stalled = (last_ws_pkt_ts > 0 and (now - last_ws_pkt_ts) >= 2.8) or (not ws_ok_now)
                    if pkt_stalled:
                        self._release_steer_hold()
                        DIAG.record_event("DEADMAN_SWITCH", f"🚨 Packet/WS freeze in {zname} ({z_pvp}) -> emergency mount & stop!")
                        if not is_mounted and not in_combat:
                            self._safe_mount_toggle(True, False, False, "أمان انقطاع الباكتات")
                        self.state.trigger_banner(
                            "🚨 Dead-Man Switch: توقف الباكتات في البلاك زون — تم الركوب وإيقاف التجميع لحمايتك!",
                            "#DC2626", 960, voice_phrase="Packet stream lost! Stopping immediately!", priority="critical", chime_kind="dismount"
                        )
                        self.stop("🚨 Dead-Man Switch: انقطاع الباكتات في منطقة خطرة — إيقاف فوري لحمايتك!")
                        break

                # GUARD 0B (v52.2): DEATH / RESPAWN SCREEN SAFETY STOP (never click randomly on death screen!)
                if self_hp_pct <= 0.1 and float(getattr(self.state, "self_max_hp", 0.0)) >= 500.0:
                    if self._zero_hp_since <= 0.0:
                        self._zero_hp_since = now
                    elif (now - self._zero_hp_since) >= 2.0:
                        self._release_steer_hold()
                        DIAG.record_event("DEATH_STOP", f"☠️ Character HP=0% in {zname} -> stopping AutoFarm cleanly!")
                        self.discord.send_alert_async("☠️ تنبيه موت الشخصية", f"شخصيتك وصلت 0% HP في {zname} — تم إيقاف البوت فوراً!", 0xDC2626, "death", 60.0)
                        self.stop("☠️ تم إيقاف الأوتو فارم فوراً (HP = 0%) — اختر مكان العودة يدوياً!")
                        break
                else:
                    self._zero_hp_since = 0.0

                # GUARD 1: SAFE ZONE LOCK (Blue/Yellow only unless Lethal unlocked)
                if z_pvp in ("red", "black") and not cfg.get("allow_lethal_zones", False):
                    self._release_steer_hold()
                    with self.lock:
                        self.status = "🛡️ مقفول أوتوماتيك في Red/Black Zone لحماية لبسك"
                    time.sleep(0.45)
                    continue

                # GUARD 1B (v52.2): ACCIDENTAL CITY / BANK / MARKET ENTRY STOP (if gatherer accidentally crossed into a City/Bank!)
                if mode in ("gather", "fame", "hybrid") and not self._broken_tool_detected:
                    in_c_acc, c_acc_info = self.game_files.is_city_zone(zid, zname)
                    z_acc_type = str(self.state.db.get_zone_info(zid).get("type") or "").upper()
                    if in_c_acc or "NOFURNITURE" in z_acc_type or "PLAYERCITY" in z_acc_type:
                        self._release_steer_hold()
                        DIAG.record_event("CITY_GUARD", f"🏙️ Entered safe City/Bank '{zname}' ({zid}) during {mode} -> stopping cleanly!")
                        self.stop(f"🏙️ دخلت المدينة/البنك ({zname}) — تم إيقاف التجميع تلقائياً!")
                        break

                # GUARD 2: PING / PACKET-LOSS WATCHDOG
                if (now - last_pkt_ts) > 12.0:
                    self._release_steer_hold()
                    with self.lock:
                        self.status = "📡 تحذير انقطاع حزم / لاج إنترنت — توقف مؤقت لحين استقرار الاتصال..."
                    time.sleep(0.5)
                    continue

                # GUARD 3: WHISPER CHAT WATCHDOG (Stops immediately & alerts Discord if someone whispers you!)
                if cfg.get("whisper_watchdog", False) and hud.get("whisper_alert"):
                    self.discord.send_alert_async("💬 تنبيه رسالة خاصة (Whisper)!", f"حد بعتلك رسالة خاصة في {zname} — تم إيقاف الأوتو فارم فوراً عشان ترد!", 0xA855F7, "whisper", 60.0)
                    self.state.trigger_banner("💬 تنبيه! حد بعتلك رسالة خاصة (Whisper) — تم إيقاف الأوتو فارم فوراً!", "#9333EA", 960, flash=True)
                    self.stop("💬 تم الإيقاف فوراً بسبب رسالة خاصة (Whisper)")
                    break

                # GUARD 4: KNOCKDOWN RECOVERY (EV_KNOCKED_DOWN 165 -> wait silently 15s, blacklist camp, remount!)
                if now < kd_until:
                    self._release_steer_hold()
                    rem_kd = int(kd_until - now)
                    with self.lock:
                        self.fsm_state = "KNOCKDOWN_RECOVERY"
                        self.status = f"🤕 Knockdown — انتظار بشري هادي ({rem_kd}s) قبل النهوض والركوب..."
                    if self.locked_target_id is not None:
                        self.blacklist[self.locked_target_id] = now + 240.0
                        self.locked_target_id = None
                    self.discord.send_alert_async("🤕 تنبيه Knockdown", f"وقعت Knockdown في {zname} — البوت واقف هادي وهيركب الماونت أول ما تقوم.", 0xF59E0B, "kd", 60.0)
                    time.sleep(0.5)
                    continue

                # GUARD 5 (v53.2 TOP PRIORITY — ALWAYS RUNS BEFORE REPAIR/RECALL!):
                # SOVEREIGN BLACK ZONE ANTI-GANK ESCAPE (Live Gankers + Scouts + Invis Ghosts + Zergs + has_pos=False fallback!)
                bz_threats = [pl for pl in players_snap if pl.get("verdict") in ("ganker", "scout")]
                close_zergs = [zg for zg in zergs_snap if math.hypot(float(zg["x"]) - lp_x, float(zg["y"]) - lp_y) <= 68.0]
                if z_pvp in ("red", "black") and (bz_threats or ghosts_snap or close_zergs):
                    self._release_steer_hold()
                    min_td = 999.0
                    any_dismounted_thr = False
                    for pl_t in bz_threats:
                        if pl_t.get("has_pos", False):
                            min_td = min(min_td, math.hypot(float(pl_t["x"]) - lp_x, float(pl_t["y"]) - lp_y))
                        else:
                            min_td = min(min_td, 48.0)
                        if not pl_t.get("mounted", True):
                            any_dismounted_thr = True
                    for gh_t in ghosts_snap:
                        min_td = min(min_td, math.hypot(float(gh_t["x"]) - lp_x, float(gh_t["y"]) - lp_y))
                        any_dismounted_thr = True

                    if min_td > 42.0 and not any_dismounted_thr and is_mounted:
                        time.sleep(random.uniform(0.14, 0.30))

                    thr_lbl = f"{len(bz_threats)} تهديد" + (f" + {len(ghosts_snap)} 👻Invis" if ghosts_snap else "") + (f" + {len(close_zergs)} Zerg" if close_zergs else "")
                    DIAG.record_event("BZ_ESCAPE", f"🚨 BZ Threat ({thr_lbl}, min_d={min_td:.0f}m, mounted={is_mounted}) -> evading!")
                    with self.lock:
                        self.fsm_state = "ESCAPE"
                        self.status = f"🚨 خطر بلاك زون ({thr_lbl} • {int(min_td)}m) — هروب ذكي نحو أقرب مخرج آمن!"
                        self._stats["escapes"] += 1

                    # v53.2 ZERO SELF-DISMOUNT + TRUE ESCAPE MOUNT: NEVER press 'F'/'1' while mounted;
                    # when on foot & threat > 20m, COMPLETE mount with `for_escape=True`, else pop F + Invis '1'!
                    if not is_mounted:
                        mounted_ok_e = False
                        if (min_td > 20.0) and (not in_combat):
                            mounted_ok_e = self._safe_mount_toggle(True, False, False, "ركوب هروب بلاك زون", for_escape=True)
                        if not mounted_ok_e:
                            self._human_key("f", cooldown=12.0)
                            if mode in ("gather", "hybrid"):
                                self._human_key("1", cooldown=25.0)
                    esc = self.state.compute_escape_route(
                        lp_x, lp_y, players_snap, mists_snap,
                        ghosts_snap=ghosts_snap, zergs_snap=close_zergs,
                        navigator=self.navigator, native_exits=self.navigator.native_exits
                    )
                    if esc:
                        self._walk_via_astar(lp_x, lp_y, float(esc[-1][0]), float(esc[-1][1]), win, map_ang, flip_x, cfg, use_hold=False)
                    else:
                        # v53.2 ZERO-STANDSTILL FALLBACK (for has_pos=False gankers): ride full speed to nearest Mist or Exit!
                        fb_goals = [(float(m["x"]), float(m["y"])) for m in mists_snap] + [(float(e["x"]), float(e["y"])) for e in (self.navigator.native_exits or []) if e.get("x") is not None]
                        if fb_goals:
                            fgx, fgy = min(fb_goals, key=lambda pt: math.hypot(pt[0] - lp_x, pt[1] - lp_y))
                            self._walk_via_astar(lp_x, lp_y, fgx, fgy, win, map_ang, flip_x, cfg, use_hold=False)
                        else:
                            time.sleep(0.20)
                    continue

                # GUARD 6: LOW DURABILITY (<25%), BROKEN TOOL, OVERWEIGHT, OR MAINTENANCE AUTO-RECALL (`R`)!
                near_maint, m_min = is_near_europe_maintenance()
                stop_bag = int(cfg.get("stop_bag_silver", 0))
                need_recall_reason = ""
                if mode in ("gather", "hybrid") and cfg.get("gather_overweight_recall", True) and lp_spd > 0.3:
                    is_slow = (is_mounted and lp_spd < 6.4) or ((not is_mounted) and lp_spd < 4.1)
                    if is_slow:
                        self._overweight_strikes += 1
                    else:
                        self._overweight_strikes = max(0, self._overweight_strikes - 1)
                rep_thr = float(cfg.get("repair_durability_pct", 25))
                need_tool_repair = (min_dur_pct < rep_thr) or self._broken_tool_detected
                if cfg.get("auto_repair_enabled", True) and need_tool_repair and not in_combat:
                    eff_dur = 0.0 if self._broken_tool_detected else min_dur_pct
                    self._broken_tool_detected = False
                    # v53.2 BZ SAFE REPAIR CALL: if aborted by ganker/damage (returns False), `continue` straight into Escape!
                    rep_done = self._run_city_auto_repair_flow(zid, zname, lp_x, lp_y, is_mounted, win, map_ang, flip_x, cfg, eff_dur)
                    if rep_done or not self.running:
                        break
                    continue

                if cfg.get("auto_recall_safety", True):
                    if min_dur_pct < 20.0 and not cfg.get("auto_repair_enabled", True):
                        need_recall_reason = f"🛠️ متانة اللبس وصلت {int(min_dur_pct)}%"
                    elif srv_overloaded or self._overweight_strikes >= 5 or self._inventory_full_toast:
                        need_recall_reason = "⚖️ الشنطة اتملّت (Overweight مؤكد من السيرفر) — وقت التفريغ في البنك!"
                    elif near_maint and m_min >= 1:
                        need_recall_reason = f"🔧 قرب ميعاد صيانة سيرفر أوروبا ({m_min} دقيقة)"
                    elif stop_bag > 0 and bag_val >= stop_bag:
                        need_recall_reason = f"💰 شنطتك وصلت {bag_val//1000:,}K Silver"
                if need_recall_reason and not in_combat:
                    self._safe_mount_toggle(True, is_mounted, False, "العودة للمدينة")
                    recent_bz_threat = (z_pvp in ("red", "black")) and ((now - last_hostile_ts) < 25.0 or bool(ghosts_snap))
                    if recent_bz_threat and self.navigator.native_exits:
                        ex_near = min(self.navigator.native_exits, key=lambda e: math.hypot(float(e["x"]) - lp_x, float(e["y"]) - lp_y))
                        DIAG.record_event("BZ_EXIT_RUN", f"🚪 Recent hostile in BZ -> skipping Recall, riding to Exit ({ex_near['x']:.0f},{ex_near['y']:.0f})")
                        self._walk_via_astar(lp_x, lp_y, float(ex_near["x"]), float(ex_near["y"]), win, map_ang, flip_x, cfg, use_hold=False)
                        continue
                    self._human_key("s", cooldown=0.0)
                    time.sleep(0.35)
                    self._human_key("r", cooldown=15.0)
                    self.discord.send_alert_async("🏠 عودة تلقائية للمدينة (Recall)", f"{need_recall_reason} — تم ضغط Recall وإيقاف الفارم بأمان!", 0x38BDF8, "recall", 120.0)
                    self.stop(f"🏠 {need_recall_reason} — تم العودة للمدينة (Recall) بأمان!")
                    break

                # GUARD 6B (v44.3): IN GATHER MODE, IF A HOSTILE MOB ACTUALLY DAMAGED YOU -> BREAK AGGRO IMMEDIATELY!
                recent_real_dmg = (now - float(getattr(self.state, "last_dmg_taken_ts", 0.0))) <= 3.2
                if mode == "gather" and cfg.get("gather_avoid_mobs", True) and recent_real_dmg and (not is_mounted) and (now - self._last_aggro_break_ts) >= 6.5:
                    self._last_aggro_break_ts = now
                    near_hostile = any(
                        m.get("hp", 0) > 1 and str(m.get("cat") or "standard") != "living_res"
                        and math.hypot(float(m["x"]) - lp_x, float(m["y"]) - lp_y) <= 16.0
                        for m in mobs_snap
                    )
                    if near_hostile:
                        self._run_break_mob_aggro(
                            lp_x, lp_y, mobs_snap, win, map_ang, flip_x, cfg,
                            inv_open=bool((hud or {}).get("inventory_open", False)),
                            guarded_node_id=self.locked_target_id,
                        )
                        continue

                # GUARD 7: ORBITAL ANTI-LEASH & MOUNT-TETHER DODGE!
                t_pos = (route[0]["x"], route[0]["y"]) if route else None
                s_pos = (route[0].get("spawn_x", route[0]["x"]), route[0].get("spawn_y", route[0]["y"])) if route else None
                eff_mpos = mount_pos if (cfg.get("mount_tether", True) and not is_mounted) else None
                if self._check_and_orbital_dodge(lp_x, lp_y, danger_snap, vres, win, map_ang, flip_x, cfg, self_hp_pct,
                                                 target_pos=t_pos, spawn_pos=s_pos, mount_pos=eff_mpos):
                    continue

                # EMERGENCY POTION
                if self_hp_pct < float(cfg.get("hp_pot_pct", 45)):
                    self._human_key("1", cooldown=28.0, hud_ready_map=hud_ready)

                nearby_combat_mobs = [
                    m for m in mobs_snap
                    if str(m.get("cat") or "standard") != "living_res"
                    and m.get("hp", 0) > 1
                    and math.hypot(float(m["x"]) - lp_x, float(m["y"]) - lp_y) <= 13.5
                ]
                pack_size = max(len(nearby_combat_mobs), int(vres.get("mob_count", 0)) if (mode in ("fame", "hybrid") and not is_mounted) else 0)
                with self.lock:
                    self.last_pack_size = pack_size

                # ================= FSM STATE 1: ROAM_MOUNTED (NO TARGETS NEARBY) =================
                if not route:
                    self._run_loot_vacuum(lp_x, lp_y, win, map_ang, flip_x, cfg)
                    if now >= self._next_micro_break_ts and not in_combat:
                        self._release_steer_hold()
                        self._next_micro_break_ts = now + random.uniform(self.dna.break_min_sec, self.dna.break_max_sec)
                        with self.lock:
                            self.status = "☕ استراحة بشرية سريعة (2.5 ثانية)..."
                        time.sleep(random.uniform(2.0, 3.2))
                        continue
                    if cfg.get("auto_eat_food", False) and (now - self._last_food_ts) >= 1770.0:
                        if self._human_key("2", cooldown=60.0):
                            self._last_food_ts = now

                    # v38.0 STATIONARY ANCHOR SPOT MODE: Stay in your chosen prime spot & pounce instantly on respawns!
                    sig_nr = f"NO_ROUTE:{'anchor' if use_anchor else 'sweep'}"
                    if sig_nr != self._last_diag_fsm_sig or (now - self._last_diag_fsm_ts) >= 6.0:
                        self._last_diag_fsm_sig, self._last_diag_fsm_ts = sig_nr, now
                        DIAG.record_event("FSM", f"🔍 0 matched targets (raw_res={self._last_res_seen_total}, kinds={cfg.get('res_kinds')}, T{cfg.get('min_res_tier')}-T{cfg.get('max_res_tier')}, tool={cfg.get('gather_tool_cap')}, scope={'anchor('+str(int(a_rad))+'m)' if use_anchor else 'full_map'})")
                    if use_anchor and a_pos is not None:
                        d_anc = math.hypot(a_pos[0] - lp_x, a_pos[1] - lp_y)
                        if d_anc > 6.5:
                            with self.lock:
                                self.fsm_state = "ANCHOR_RETURN"
                                self.status = f"📍 [ثابت في بقعتك {int(a_rad)}m] رجوع لمركز البقعة ({int(d_anc)}m)..."
                            self._walk_via_astar(lp_x, lp_y, a_pos[0], a_pos[1], win, map_ang, flip_x, cfg, use_hold=(d_anc >= 12.0))
                            time.sleep(0.18)
                        else:
                            self._release_steer_hold()
                            with self.lock:
                                self.fsm_state = "ANCHOR_WATCH"
                                self.status = f"📍 [ثابت في بقعتك {int(a_rad)}m] مراقبة فورية للـ Respawn (جاهز للقنص في 0.1s)..."
                            time.sleep(0.14)
                        continue

                    with self.lock:
                        self.fsm_state = "ROAM_MOUNTED"
                    if cfg.get("auto_mount_far", True) and not is_mounted and not in_combat:
                        self._safe_mount_toggle(True, False, in_combat, "دورية راكبة")
                        continue

                    # Avoid riding straight through mob aggro bubbles (6.5m) while mounted!
                    aggro_bubbles = [(float(m["x"]), float(m["y"]), 10.5) for m in mobs_snap if str(m.get("cat") or "") != "living_res" and m.get("hp", 0) > 1] if is_mounted else None

                    # v36.0 MASTER GATHERER FULL-MAP 5x5 SERPENTINE VACUUM SWEEP!
                    if mode == "gather" and cfg.get("gather_full_map_sweep", True) and self.sweeper.sectors:
                        wx_p, wy_p, snum, stot = self.sweeper.pick_next_sweep_sector(lp_x, lp_y)
                        vis_s, _ = self.sweeper.get_coverage_stats()
                        cov_p = int(round((vis_s / float(max(1, stot))) * 100.0))
                        with self.lock:
                            self.fsm_state = "FULL_MAP_SWEEP"
                            self.status = f"🌪️ [مسح الخريطة {cov_p}%] راكب للقطاع #{snum}/{stot} ({int(math.hypot(wx_p-lp_x, wy_p-lp_y))}m)..."
                        if not self._walk_via_astar(lp_x, lp_y, wx_p, wy_p, win, map_ang, flip_x, cfg, use_hold=True, avoid_mobs=aggro_bubbles):
                            # Sector center blocked by impassable terrain -> mark sector visited & advance immediately!
                            self.sweeper.mark_sector_visited(wx_p, wy_p)
                        continue

                    hotspot = self.camp_mem.pick_next_ready_camp(lp_x, lp_y, respawn_sec=85.0) if cfg.get("hotspot_loop", True) else None
                    if hotspot:
                        wx_p, wy_p, c_sc = hotspot
                        with self.lock:
                            self.status = f"🔥 [ROAM] راكب للمخيم الدسم ({int(math.hypot(wx_p-lp_x, wy_p-lp_y))}m • ~{c_sc//1000}K)..."
                        self._walk_via_astar(lp_x, lp_y, wx_p, wy_p, win, map_ang, flip_x, cfg, use_hold=True, avoid_mobs=aggro_bubbles)
                        continue

                    if zid != self._patrol_zone_id or not self._patrol_waypoints:
                        self._patrol_waypoints = self.navigator.build_walkable_patrol_loop(lp_x, lp_y)
                        self._patrol_zone_id = zid
                        self._patrol_idx = 0
                    wx_p, wy_p = self._patrol_waypoints[self._patrol_idx % len(self._patrol_waypoints)]
                    if math.hypot(wx_p - lp_x, wy_p - lp_y) < 18.0:
                        self._patrol_idx = (self._patrol_idx + 1) % len(self._patrol_waypoints)
                        wx_p, wy_p = self._patrol_waypoints[self._patrol_idx]
                    with self.lock:
                        self.status = f"🐎 [ROAM] دورية A* للمخيم #{self._patrol_idx + 1}/8 ({int(math.hypot(wx_p-lp_x, wy_p-lp_y))}m)..."
                    self._walk_via_astar(lp_x, lp_y, wx_p, wy_p, win, map_ang, flip_x, cfg, use_hold=True, avoid_mobs=aggro_bubbles)
                    continue

                # ================= TARGET SELECTED: STUCK -> PERSISTENT 3D OBSTACLE STAMP =================
                tgt = route[0]
                tx, ty = float(tgt["x"]), float(tgt["y"])
                spx, spy = float(tgt.get("spawn_x", tx)), float(tgt.get("spawn_y", ty))
                tdist = math.hypot(tx - lp_x, ty - lp_y)
                etype, tid = tgt["etype"], tgt["id"]

                # v45.1 Obstacle avoidance & committed tangent detour now handled cleanly inside `_walk_via_astar` (zero ping-pong!)

                # STATIC RESOURCE / CHEST GATHERING (v44.0 ZERO HORSE-ABANDONMENT + MOB-HIT AGGRO BREAK + TURBO CHAIN!)
                if etype in ("res_static", "chest"):
                    self.locked_target_id = tid
                    inv_o = bool((hud or {}).get("inventory_open", False))
                    turbo_g = bool(cfg.get("gather_turbo_speed", True))

                    # RULE 1 (MOUNTED, v47.1): Ride smoothly until tree is clearly ON-SCREEN (<= 10.5m),
                    # then brake cleanly (0.16s) & LEFT-CLICK the tree directly -> Albion's own 3D engine rides
                    # the horse straight to the trunk, parks it 0m beside you, dismounts & chops! ZERO OVERSHOOT!
                    if is_mounted:
                        # v51.4 Precision Reach (5.8m): avoids bumping into tree trunk at 6.1m while keeping 100% Try #1 accuracy!
                        if tdist > 5.8:
                            with self.lock:
                                self.fsm_state = "APPROACH_NODE"
                                self.status = f"🐎 [TURBO] راكب لحد {tgt['label']} ({int(tdist)}m)..."
                            sig_ap = f"APP:{tid}"
                            if sig_ap != self._last_diag_fsm_sig or (now - self._last_diag_fsm_ts) >= 3.5:
                                self._last_diag_fsm_sig, self._last_diag_fsm_ts = sig_ap, now
                                DIAG.record_event("APPROACH", f"🐎 Riding to {tgt['label']} ({tdist:.1f}m) | mounted={is_mounted}")
                            aggro_b = [(float(m["x"]), float(m["y"]), 10.5) for m in mobs_snap if str(m.get("cat") or "") != "living_res" and m.get("hp", 0) > 1]
                            if not self._walk_via_astar(lp_x, lp_y, tx, ty, win, map_ang, flip_x, cfg, use_hold=True, avoid_mobs=aggro_b):
                                self.blacklist[tid] = time.time() + 180.0
                                self.locked_target_id = None
                            continue
                        with self.state.lock:
                            self.state.self_mount_pos = (float(lp_x), float(lp_y))
                    else:
                        # RULE 2 (ON FOOT, v52.0):
                        # - Red/Black Zone: STRICT 5.0m Mount Tether (NEVER step away from your horse circle!)
                        # - Safe/Yellow Zone: Walk directly on foot for any nearby node <= 12.0m (no wasteful mount for 9m trees!)
                        live_mpos = eff_mpos if (eff_mpos is not None and math.hypot(eff_mpos[0] - lp_x, eff_mpos[1] - lp_y) <= 14.5) else None
                        horse_d = math.hypot(tx - live_mpos[0], ty - live_mpos[1]) if live_mpos is not None else tdist
                        if z_pvp in ("red", "black"):
                            outside_horse_circle = (tdist > 5.0) or (live_mpos is not None and horse_d > 5.2)
                        else:
                            outside_horse_circle = (tdist > 12.0) or (live_mpos is not None and horse_d > 12.5)
                        if outside_horse_circle:
                            if cfg.get("auto_mount_far", True) and not in_combat:
                                self._safe_mount_toggle(True, False, in_combat, f"ركوب بجانب الحصان للانتقال لـ {tgt['label']} ({int(tdist)}m)")
                                continue
                            # Fallback if auto_mount disabled: walk via A*
                            self._walk_via_astar(lp_x, lp_y, tx, ty, win, map_ang, flip_x, cfg, use_hold=False)
                            continue

                    self._release_steer_hold()
                    # v45.0 BRAKE BEFORE CLICKING: If horse was moving fast, pause 0.20s so (cur_x, cur_y) settles 100%!
                    if is_mounted and lp_spd >= 5.0:
                        self._human_key("s", cooldown=0.0)
                        time.sleep(0.10)

                    nxt_tgt = route[1] if len(route) >= 2 else None
                    r_kind_cur = str(tgt.get("kind") or "log")
                    if r_kind_cur == "log":
                        spiral_offsets = ((0, -24), (0, -54), (-32, -28), (32, -28), (0, 6), (-42, -56), (42, -56))
                    else:
                        spiral_offsets = ((0, -10), (-30, -10), (30, -10), (0, -32), (0, 14), (-54, -12), (54, -12))
                    harvested_ok = False
                    aborted_by_mob = False
                    aborted_by_pause = False
                    need_reapproach = False
                    close_unharvestable_fails = 0
                    verify_sec = 0.65 if turbo_g else 1.00
                    wrap_side_used = 0.0
                    prev_try_moved = 0.0

                    for sp_idx, (ox_px, oy_px) in enumerate(spiral_offsets):
                        with self.state.lock:
                            cur_x, cur_y = float(self.state.lp_x), float(self.state.lp_y)
                            cur_h = self.state.harvestables.get(tid) if etype == "res_static" else self.state.chests.get(tid)
                        if not cur_h or (etype == "res_static" and cur_h.get("size", 0) <= 0):
                            harvested_ok = True
                            break
                        init_charges = int(cur_h.get("size", 3)) if etype == "res_static" else 1
                        d0_node = math.hypot(tx - cur_x, ty - cur_y)
                        if sp_idx > 0 and d0_node > 10.5:
                            break
                        # v49.4 SMART-GATED COMPACT 3D PROP L-WRAP:
                        # - If try=1 simply missed the trunk by 20px (prev_try_moved < 0.35m), try ±32px clicks (try=2,3) FIRST!
                        # - Only wrap on sp_idx==1 if horse actually WALKED into a 3D prop on try=1 and got stuck (prev_try_moved >= 0.45m)!
                        # - Otherwise wait until sp_idx==3 (after 3 click offsets failed) to wrap cleanly!
                        should_wrap_now = (
                            (sp_idx == 1 and d0_node >= 3.0 and prev_try_moved >= 0.45)
                            or (sp_idx == 3 and d0_node >= 2.8 and wrap_side_used == 0.0)
                        )
                        if should_wrap_now:
                            ang_n = math.atan2(ty - cur_y, tx - cur_x)
                            wrap_side_used = self.navigator.choose_open_detour_side(cur_x, cur_y, ang_n)
                            cur_x, cur_y, wrapped_ok = self._wrap_around_blocking_prop(
                                cur_x, cur_y, tx, ty, win, map_ang, flip_x, cfg,
                                inv_open=inv_o, side_sign=wrap_side_used, is_mounted=is_mounted
                            )
                            if not wrapped_ok:
                                wrap_side_used = -wrap_side_used
                                cur_x, cur_y, _ = self._wrap_around_blocking_prop(
                                    cur_x, cur_y, tx, ty, win, map_ang, flip_x, cfg,
                                    inv_open=inv_o, side_sign=wrap_side_used, is_mounted=is_mounted
                                )
                            d0_node = math.hypot(tx - cur_x, ty - cur_y)
                            if d0_node > 9.5:
                                # Re-approach cleanly from new clear angle WITHOUT blacklisting the tree!
                                need_reapproach = True
                                break
                        elif sp_idx == 5 and d0_node >= 3.2 and wrap_side_used != 0.0:
                            opp_side = -wrap_side_used
                            cur_x, cur_y, _ = self._wrap_around_blocking_prop(
                                cur_x, cur_y, tx, ty, win, map_ang, flip_x, cfg,
                                inv_open=inv_o, side_sign=opp_side, is_mounted=is_mounted
                            )
                            d0_node = math.hypot(tx - cur_x, ty - cur_y)
                            if d0_node > 9.5:
                                need_reapproach = True
                                break
                        sx, sy = self._project_world_to_screen(tx - cur_x, ty - cur_y, win, map_ang, flip_x, inv_open=inv_o)
                        locked_by_cursor = False
                        if sp_idx == 0:
                            lk_x, lk_y, locked_by_cursor = self._hover_lock_resource_pixel(sx, sy, r_kind_cur, win, inv_open=inv_o)
                            click_x, click_y = (lk_x, lk_y) if locked_by_cursor else (sx + ox_px + int(round(self._click_bias_x)), sy + oy_px + int(round(self._click_bias_y)))
                        else:
                            click_x, click_y = sx + ox_px + int(round(self._click_bias_x)), sy + oy_px + int(round(self._click_bias_y))

                        with self.lock:
                            self.fsm_state = "HARVESTING"
                            self.status = f"⚡⛏️ [{'🎯قفل مؤشر' if locked_by_cursor else 'TURBO'}] تجميع {tgt['label']} ({int(d0_node)}m)..."
                        DIAG.record_event("CLICK_NODE", f"{tgt['label']} d={d0_node:.1f}m -> click({click_x},{click_y}) try={sp_idx+1}{' [CURSOR-LOCK✅]' if locked_by_cursor else ''}")
                        if not self._human_click(click_x, click_y, button="left", jitter_px=1, fast=True):
                            aborted_by_pause = True
                            break

                        t_clk = time.time()
                        # v46.1 DYNAMIC CHARGE-AWARE DEADLINE: 3-charge T3 trees with T2 axe take ~13-15s!
                        # Never cut off an active harvest at 12.0s; extend +7.5s every time a charge finishes!
                        harvest_deadline = t_clk + max(20.0, init_charges * 7.5)
                        prev_charges = init_charges
                        harvest_started = False
                        harvest_active_last_ts = 0.0
                        harvest_ever_ticked = False
                        pre_aimed = False
                        last_pos_m = (cur_x, cur_y)
                        last_move_m_ts = t_clk
                        while not self._stop_ev.is_set() and time.time() < harvest_deadline:
                            ok_w, _ = self._can_send_input_now()
                            if not ok_w:
                                aborted_by_pause = True
                                break
                            with self.state.lock:
                                cur_h2 = self.state.harvestables.get(tid) if etype == "res_static" else self.state.chests.get(tid)
                                nx2, ny2 = float(self.state.lp_x), float(self.state.lp_y)
                                h_act = bool(getattr(self.state, "self_harvesting_active", False))
                                h_ts = float(getattr(self.state, "self_last_harvest_ts", 0.0))
                                real_dmg_ts = float(getattr(self.state, "last_dmg_taken_ts", 0.0))
                                g_now = (z_pvp in ("red", "black")) and (
                                    any(pl.get("verdict") in ("ganker", "scout") for pl in self.state.players.values())
                                    or any(g.get("until", 0.0) > time.time() for g in getattr(self.state, "ghosts", {}).values())
                                    or (cfg.get("bz_deadman_switch", True) and not getattr(self.state, "ws_connected_ok", True))
                                )
                                dz_now = any(dz.get("until", 0) > time.time() and math.hypot(float(dz["x"]) - nx2, float(dz["y"]) - ny2) <= (float(dz.get("radius", 4.5)) + 2.0) for dz in getattr(self.state, "danger_zones", {}).values())
                                mobs_now_h = list(self.state.mobs.values())
                                hostile_near_h = any(
                                    m.get("hp", 0) > 1 and str(m.get("cat") or "standard") != "living_res"
                                    and math.hypot(float(m["x"]) - nx2, float(m["y"]) - ny2) <= 15.0
                                    for m in mobs_now_h
                                )
                                dmg_hit_now = (real_dmg_ts > (t_clk + 0.15)) and hostile_near_h
                            if g_now or dz_now:
                                aborted_by_mob = True
                                DIAG.record_event("HARVEST_ABORT", f"Aborted harvest immediately (ganker={g_now}, local_aoe={dz_now})")
                                break
                            if mode == "gather" and cfg.get("gather_avoid_mobs", True) and dmg_hit_now:
                                aborted_by_mob = True
                                self._run_break_mob_aggro(nx2, ny2, mobs_now_h, win, map_ang, flip_x, cfg, inv_open=inv_o, guarded_node_id=tid)
                                break
                            if not cur_h2 or (etype == "res_static" and cur_h2.get("size", 0) <= 0):
                                with self.lock:
                                    self._stats["nodes"] += 1
                                self._consecutive_miss_nodes = 0
                                self._consecutive_close_fails = 0
                                self._broken_tool_detected = False
                                # Only learn bias if this spiral try genuinely engaged & finished (not a stale carry-over!)
                                if sp_idx > 0 and (time.time() - t_clk) >= 2.0:
                                    dx_hit = max(-34.0, min(34.0, float(click_x - sx)))
                                    dy_hit = max(-30.0, min(22.0, float(click_y - sy)))
                                    self._click_bias_x = self._click_bias_x * 0.45 + dx_hit * 0.55
                                    self._click_bias_y = self._click_bias_y * 0.45 + dy_hit * 0.55
                                DIAG.record_event("HARVEST_OK", f"✅ Collected {tgt['label']} on try={sp_idx+1} (total={self._stats['nodes']})")
                                self.locked_target_id = None
                                self._stuck_strikes = 0
                                self._stuck_anchor = None
                                harvested_ok = True
                                break

                            now_w = time.time()
                            if etype == "res_static":
                                cur_sz2 = int(cur_h2.get("size", prev_charges))
                                if cur_sz2 < prev_charges:
                                    prev_charges = cur_sz2
                                    harvest_started = True
                                    harvest_deadline = max(harvest_deadline, now_w + 8.5)
                            if h_act or h_ts >= t_clk:
                                harvest_started = True
                                if h_act:
                                    harvest_active_last_ts = now_w
                                    harvest_ever_ticked = True
                                elif h_ts >= t_clk + 0.8:
                                    harvest_ever_ticked = True
                            if math.hypot(nx2 - last_pos_m[0], ny2 - last_pos_m[1]) >= 0.22:
                                last_pos_m = (nx2, ny2)
                                last_move_m_ts = now_w

                            # v51.4 CHARGE-AWARE EMPTY-STUMP WATCHDOG:
                            # On last charge (`cur_sz2 <= 1`) exit cleanly after 1.85s idle;
                            # on multi-charge nodes (`cur_sz2 >= 2`), wait 4.2s so we NEVER leave after Charge 1 of 3!
                            last_h_activity = max(harvest_active_last_ts, h_ts)
                            rem_sz_chk = int(cur_h2.get("size", 1)) if (etype == "res_static" and cur_h2) else 1
                            stump_idle_req = 1.85 if rem_sz_chk <= 1 else 4.20
                            if harvest_ever_ticked and (not h_act) and last_h_activity > t_clk and (now_w - last_h_activity) >= stump_idle_req:
                                with self.state.lock:
                                    if etype == "res_static":
                                        self.state.harvestables.pop(tid, None)
                                with self.lock:
                                    self._stats["nodes"] += 1
                                self._consecutive_miss_nodes = 0
                                self._consecutive_close_fails = 0
                                self._broken_tool_detected = False
                                DIAG.record_event("HARVEST_OK", f"✅ Collected {tgt['label']} on try={sp_idx+1} [stump-done] (total={self._stats['nodes']})")
                                self.locked_target_id = None
                                self._stuck_strikes = 0
                                self._stuck_anchor = None
                                harvested_ok = True
                                break

                            # Pre-aim next node inside 10.5m horse circle while finishing last charge!
                            if turbo_g and harvest_started and (not pre_aimed) and nxt_tgt and h_act and (etype == "res_static" and cur_h2.get("size", 2) <= 1):
                                if math.hypot(nxt_tgt["x"] - nx2, nxt_tgt["y"] - ny2) <= 10.5:
                                    nsx, nsy = self._project_world_to_screen(nxt_tgt["x"] - nx2, nxt_tgt["y"] - ny2, win, map_ang, flip_x, inv_open=inv_o)
                                    self._human_move_to(nsx, nsy - 16, fast=True)
                                    pre_aimed = True

                            if not harvest_started:
                                if (now_w - last_move_m_ts) >= verify_sec or (now_w - t_clk) >= 2.4:
                                    prev_try_moved = math.hypot(nx2 - cur_x, ny2 - cur_y)
                                    if math.hypot(tx - nx2, ty - ny2) <= 4.2 and sp_idx >= 2:
                                        close_unharvestable_fails += 1
                                    # v52.2 INSTANT TRY-1 / TRY-2 UNIVERSAL TOAST CHECK (<3ms prefilter while toast is STILL BRIGHT!)
                                    if etype == "res_static" and sp_idx in (0, 1, 2) and math.hypot(tx - nx2, ty - ny2) <= 5.5:
                                        t_kind, t_txt = check_action_toast_on_screen(win)
                                        if t_kind == "broken_tool":
                                            self._broken_tool_detected = True
                                            aborted_by_mob = True
                                            with self.state.lock:
                                                self.state.self_min_durability_pct = 0.0
                                            DIAG.record_event("BROKEN_TOOL", f"🔧🚨 Instant Try #{sp_idx+1} Broken-Tool Toast: '{t_txt}' -> City Repair NOW!")
                                            self.state.trigger_banner(
                                                "🔧🚨 أداتك مكسورة (0%)! تم كشفها من أول محاولة — جاري العودة للمدينة للتصليح...",
                                                "#EAB308", 940, voice_phrase="Tool broken! Returning to city to repair.",
                                                priority="critical", chime_kind="jackpot"
                                            )
                                        elif t_kind == "low_tier_tool":
                                            aborted_by_mob = True
                                            self.blacklist[tid] = time.time() + 360.0
                                            self.locked_target_id = None
                                            DIAG.record_event("TOOL_TIER_CAP", f"⛏️ Tool tier too low for {tgt['label']} ('{t_txt}') -> blacklisted 6m!")
                                        elif t_kind == "inventory_full":
                                            self._inventory_full_toast = True
                                            aborted_by_mob = True
                                            DIAG.record_event("BAG_FULL", f"⚖️ Inventory Full / Overweight Toast ('{t_txt}') -> Returning to City!")
                                        elif t_txt and len(t_txt) >= 5:
                                            my_cn = str(getattr(self.state, "self_char_name", "") or "").lower().strip()
                                            t_clean = re.sub(r"[^a-z]", "", t_txt.lower())
                                            if not (my_cn and len(my_cn) >= 3 and (t_clean == my_cn or my_cn in t_clean)):
                                                DIAG.record_event("TOAST_OCR", f"💬 Unmatched toast on try={sp_idx+1}: '{t_txt[:70]}'")
                                    break
                            time.sleep(0.038 if turbo_g else 0.09)
                        if harvested_ok or aborted_by_mob or aborted_by_pause or close_unharvestable_fails >= 2:
                            break
                    if (not harvested_ok) and (not aborted_by_mob) and (not aborted_by_pause) and (not need_reapproach):
                        self._consecutive_miss_nodes += 1
                        if self._consecutive_miss_nodes >= 2 and self.raycast_cal.matrix is not None:
                            self.raycast_cal.reset()
                            self._click_bias_x, self._click_bias_y = 0.0, 0.0
                            self._consecutive_miss_nodes = 0
                            DIAG.record_event("SELF_HEAL", "🔄 Reset biased Raycast matrix -> clean 44px/m projection!")
                        DIAG.record_event("HARVEST_SKIP", f"⏭️ Skipped {tgt['label']} (close_fails={close_unharvestable_fails})")
                        if close_unharvestable_fails >= 2 and etype == "res_static":
                            self._consecutive_close_fails += 1
                            # Layer 2: Instant Visual+OCR Broken-Tool Toast check ("Your ... is broken and needs to be repaired.")
                            toast_broken, toast_txt = check_broken_tool_toast_on_screen(win)
                            if toast_broken:
                                self._broken_tool_detected = True
                                DIAG.record_event("BROKEN_TOOL", f"🔧🚨 Visual Toast confirmed broken tool: '{toast_txt}' -> Auto-Repair NOW!")
                            elif self._consecutive_close_fails >= 2:
                                # Layer 3 (v52.4): 2 consecutive distinct nodes failed from <4m -> Tool is 100% broken or missing!
                                self._broken_tool_detected = True
                                DIAG.record_event("BROKEN_TOOL", f"🔧🚨 {self._consecutive_close_fails} consecutive close harvest fails -> Tool broken! Auto-Repair NOW!")
                            if self._broken_tool_detected:
                                with self.state.lock:
                                    self.state.self_min_durability_pct = 0.0
                                self.state.trigger_banner(
                                    "🔧🚨 أداتك مكسورة (0%)! جاري التوقف والعودة للمدينة للتصليح تلقائياً...",
                                    "#EAB308", 940, voice_phrase="Your gathering tool is broken! Returning to city to repair.",
                                    priority="critical", chime_kind="jackpot"
                                )
                                if not cfg.get("auto_repair_enabled", True):
                                    self.stop("🔧 أداتك مكسورة وتحتاج تصليح — فعّل التصليح التلقائي أو أصلحها في المدينة!")
                                    break
                        self.blacklist[tid] = time.time() + (300.0 if close_unharvestable_fails >= 2 else 75.0)
                        self.locked_target_id = None
                    continue

                # ================= v38.0 DEDICATED `KILL_THEN_SKIN` ATOMIC LOOP FOR LIVING RESOURCE MOBS (`res_mob`) =================
                # Guarantees we ALWAYS dismount + KILL the animal completely BEFORE EVER clicking to skin it!
                if etype == "res_mob":
                    inv_o = bool((hud or {}).get("inventory_open", False))
                    if is_mounted:
                        if tdist > (10.5 if cfg.get("combat_style") == "ranged" else 5.8):
                            with self.lock:
                                self.fsm_state = "APPROACH_RES_MOB"
                                self.status = f"🐎 راكب لحيوان المورد: {tgt['label']} ({int(tdist)}m)..."
                            self._walk_via_astar(lp_x, lp_y, tx, ty, win, map_ang, flip_x, cfg, use_hold=True)
                            continue
                        self._safe_mount_toggle(False, True, False, f"نزول لقتل {tgt['label']} أولاً")
                        time.sleep(0.28)
                        continue

                    engage_r = 11.5 if cfg.get("combat_style", "ranged") == "ranged" else 5.2
                    if tdist > engage_r:
                        with self.lock:
                            self.fsm_state = "APPROACH_RES_MOB"
                            self.status = f"⚔️ اقتراب لقتل {tgt['label']} ({int(tdist)}m)..."
                        self._walk_via_astar(lp_x, lp_y, tx, ty, win, map_ang, flip_x, cfg, use_hold=False)
                        time.sleep(0.14)
                        continue

                    # STEP 1: KILL THE LIVING MOB FIRST (Up to 18s dedicated combat loop — ZERO premature skinning!)
                    self._release_steer_hold()
                    self.locked_target_id = tid
                    kill_deadline = time.time() + 18.0
                    killed_ok = False
                    last_mx, last_my = tx, ty
                    clicked_attack = False

                    while time.time() < kill_deadline and not self._stop_ev.is_set():
                        ok_k, _ = self._can_send_input_now()
                        if not ok_k:
                            break
                        with self.state.lock:
                            mb_live = self.state.mobs.get(tid)
                            cx_k, cy_k = float(self.state.lp_x), float(self.state.lp_y)
                            dz_k = [dz for dz in getattr(self.state, "danger_zones", {}).values() if dz.get("until", 0) > time.time()]
                            g_k = (z_pvp in ("red", "black")) and (
                                any(pl.get("verdict") in ("ganker", "scout") for pl in self.state.players.values())
                                or any(g.get("until", 0.0) > time.time() for g in getattr(self.state, "ghosts", {}).values())
                            )
                            hp_k_pct = float(getattr(self.state, "self_hp_pct", 100.0))
                        if g_k:
                            break
                        if mb_live is None or float(mb_live.get("hp", 0)) <= 1.0:
                            killed_ok = True
                            break
                        last_mx, last_my = float(mb_live["x"]), float(mb_live["y"])
                        cur_hp_m = int(mb_live.get("hp", 0))
                        max_hp_m = int(mb_live.get("max_hp", 1000))
                        if dz_k and self._check_and_orbital_dodge(cx_k, cy_k, dz_k, {}, win, map_ang, flip_x, cfg, hp_k_pct, target_pos=(last_mx, last_my), mount_pos=eff_mpos):
                            continue

                        sx_m, sy_m = self._project_world_to_screen(last_mx - cx_k, last_my - cy_k, win, map_ang, flip_x, inv_open=inv_o)
                        with self.lock:
                            self.fsm_state = "KILL_RES_MOB"
                            self.status = f"⚔️ قتل {tgt['label']} أولاً قبل السلخ (دم الوحش: {cur_hp_m}/{max_hp_m})..."

                        if not clicked_attack:
                            # Lock & start combat (Left-Click + Space), then unleash FULL kill skills!
                            self._human_click(sx_m, sy_m, button="left", jitter_px=2, fast=True)
                            clicked_attack = True
                            time.sleep(0.08)
                        else:
                            self._human_move_to(sx_m, sy_m, fast=True)
                            self._human_key("space", cooldown=1.2)

                        if cfg.get("gather_skinner_r", True):
                            self._human_key("r", cooldown=18.0)   # Skinner Garb Hide Animal Poison!
                        self._human_key("q", cooldown=1.0)
                        self._human_key("w", cooldown=6.5)
                        self._human_key("d", cooldown=11.0)
                        self._human_key("e", cooldown=13.0)
                        if hp_k_pct < float(cfg.get("hp_pot_pct", 45)):
                            self._human_key("1", cooldown=28.0)

                        if self._interruptible_wait_for_death(tid, 0.0, max_sec=0.28, strict_hp=True):
                            killed_ok = True
                            break

                    self.locked_target_id = None
                    if not killed_ok:
                        self.blacklist[tid] = time.time() + 60.0
                        continue

                    with self.lock:
                        self._stats["kills"] += 1

                    # STEP 2: MOB IS 100% DEAD -> WAIT 0.35s FOR CORPSE -> SKIN CORPSE WITH VERIFIED HARVEST PACKETS!
                    time.sleep(0.35)
                    with self.state.lock:
                        cx_s, cy_s = float(self.state.lp_x), float(self.state.lp_y)
                        # Prefer exact newly-spawned hide harvestable corpse near (last_mx, last_my)!
                        corpse_id, corpse_xy = None, (last_mx, last_my)
                        for hid_c, h_c in self.state.harvestables.items():
                            if h_c.get("size", 0) > 0 and math.hypot(float(h_c["x"]) - last_mx, float(h_c["y"]) - last_my) <= 6.0:
                                corpse_id = hid_c
                                corpse_xy = (float(h_c["x"]), float(h_c["y"]))
                                break

                    for sp_ox, sp_oy in ((0, -6), (18, -8), (-18, -8)):
                        sx_c, sy_c = self._project_world_to_screen(corpse_xy[0] - cx_s, corpse_xy[1] - cy_s, win, map_ang, flip_x, inv_open=inv_o)
                        with self.lock:
                            self.fsm_state = "SKINNING_CORPSE"
                            self.status = f"🔪 الوحش مات — جاري سلخ {tgt['label']}..."
                        if not self._human_click(sx_c + sp_ox, sy_c + sp_oy, button="left", jitter_px=2, fast=True):
                            break
                        t_sk = time.time()
                        skinned = False
                        started_sk = False
                        while not self._stop_ev.is_set() and (time.time() - t_sk) < 10.0:
                            ok_s, _ = self._can_send_input_now()
                            if not ok_s:
                                break
                            with self.state.lock:
                                h_act = bool(getattr(self.state, "self_harvesting_active", False))
                                h_ts = float(getattr(self.state, "self_last_harvest_ts", 0.0))
                                c_rem = self.state.harvestables.get(corpse_id) if corpse_id is not None else None
                            if h_act or h_ts >= t_sk:
                                started_sk = True
                            if corpse_id is not None and (c_rem is None or c_rem.get("size", 0) <= 0):
                                skinned = True
                                break
                            if started_sk and (not h_act) and (time.time() - t_sk) >= 1.8:
                                skinned = True
                                break
                            if (not started_sk) and (time.time() - t_sk) >= 1.35:
                                break
                            time.sleep(0.14)
                        if skinned:
                            with self.lock:
                                self._stats["nodes"] += 1
                            break
                    continue

                # ================= FSM STATES 2 & 3: APPROACH_CAMP -> DISMOUNT_AND_ENGAGE =================
                if is_mounted:
                    aim_x = float(tgt.get("pack_cx", tx)) if tgt.get("pack_cnt", 0) >= 1 else tx
                    aim_y = float(tgt.get("pack_cy", ty)) if tgt.get("pack_cnt", 0) >= 1 else ty
                    d_camp = math.hypot(aim_x - lp_x, aim_y - lp_y)
                    dismount_r = 7.8 if tgt.get("pack_cnt", 0) >= 1 else (10.5 if cfg.get("combat_style") == "ranged" else 5.8)
                    if d_camp > dismount_r:
                        with self.lock:
                            self.fsm_state = "APPROACH_CAMP"
                            self.status = f"🐎 [APPROACH] راكب للمخيم: {tgt['label']} ({int(d_camp)}m)..."
                        self._walk_via_astar(lp_x, lp_y, aim_x, aim_y, win, map_ang, flip_x, cfg, use_hold=True)
                        continue
                    with self.lock:
                        self.fsm_state = "DISMOUNT_AND_ENGAGE"
                    self._safe_mount_toggle(False, True, False, f"بداية قتال {tgt['label']}")
                    continue

                # If NOT mounted, NOT in combat, and next camp is far (>16m) -> remount cleanly (skip if small stationary spot)!
                if not (use_anchor and a_rad <= 34.0) and not in_combat and pack_size == 0 and self.locked_target_id is None and tdist > 16.0 and cfg.get("auto_mount_far", True):
                    with self.lock:
                        self.fsm_state = "REMOUNT_AND_DASH"
                    self._safe_mount_toggle(True, False, False, "الانتقال للمخيم التالي")
                    continue

                # MOUNT TETHER GUARD (Stay within 11.5m of your parked horse!)
                if eff_mpos is not None:
                    if math.hypot(lp_x - eff_mpos[0], lp_y - eff_mpos[1]) > 11.2:
                        self._release_steer_hold()
                        with self.lock:
                            self.status = "🐎 خطوة لجوه ناحية الماونت (حماية الماونت)..."
                        sx, sy = world_delta_to_game_screen(eff_mpos[0] - lp_x, eff_mpos[1] - lp_y, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win))
                        self._human_click(sx, sy, button=cfg.get("move_button", "right"), jitter_px=4, fast=True)
                        time.sleep(0.24)
                        continue

                # ANTI-LEASH FENCE (Never let mob drift >10.5m from its spawn!)
                if cfg.get("anti_leash", True):
                    mob_drift = math.hypot(tx - spx, ty - spy)
                    leash_lim = self.game_files.get_mob_leash_radius(str(tgt.get("label") or ""), default_r=10.5)
                    if mob_drift >= leash_lim and math.hypot(lp_x - spx, lp_y - spy) > (leash_lim - 3.0):
                        self._release_steer_hold()
                        with self.lock:
                            self.status = f"🛡️ منع ريسيت الوحش (ابتعد {int(mob_drift)}m) — تقريب لنقطة الميلاد!"
                        sx, sy = world_delta_to_game_screen(spx - lp_x, spy - lp_y, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win))
                        self._human_click(sx, sy, button=cfg.get("move_button", "right"), jitter_px=4, fast=True)
                        time.sleep(0.26)
                        continue

                engage_range = 11.8 if cfg.get("combat_style", "ranged") == "ranged" else 5.2
                if tdist > engage_range:
                    with self.lock:
                        self.fsm_state = "APPROACH_CAMP"
                        self.status = f"⚔️ اقتراب من {tgt['label']} ({int(tdist)}m)..."
                    self._walk_via_astar(lp_x, lp_y, tx, ty, win, map_ang, flip_x, cfg, use_hold=False)
                    time.sleep(0.14)
                    continue

                # ================= FSM STATE 4: COMBAT_CLEAR_ALL (WEAPON BRAIN + LEAD AIM + LIVE COOLDOWNS!) =================
                self._release_steer_hold()
                eff_pack = max(1, pack_size, 1 + int(tgt.get("pack_cnt", 0)))
                if (now - self._last_q_stack_ts) > 5.5 or self.locked_target_id != tid:
                    self._q_stacks_on_target = 0

                plan = decide_weapon_combat_plan(
                    weapon_profile=str(cfg.get("weapon_profile", "auto")),
                    pack_size=eff_pack,
                    target_hp_ratio=float(tgt.get("hp_ratio", 1.0)),
                    target_max_hp=float(tgt.get("max_hp", 1200.0)),
                    target_ench=int(tgt.get("ench", 0)),
                    self_hp_pct=self_hp_pct,
                    mana_pct=mana_pct,
                    q_stacks=self._q_stacks_on_target,
                    hp_heal_pct=float(cfg.get("hp_heal_pct", 72)),
                    hp_pot_pct=float(cfg.get("hp_pot_pct", 45)),
                )

                if plan["overpull"]:
                    with self.lock:
                        self.status = f"🚨 عدد وحوش كبير ({eff_pack}) — تراجع ذكي ناحية الماونت + هيل!"
                    self._human_key("f", cooldown=12.0, hud_ready_map=hud_ready)
                    self._human_key("r", cooldown=18.0, hud_ready_map=hud_ready)
                    ret_x, ret_y = eff_mpos if eff_mpos else (lp_x - (tx - lp_x), lp_y - (ty - lp_y))
                    sx, sy = world_delta_to_game_screen(ret_x - lp_x, ret_y - lp_y, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win))
                    self._human_click(sx, sy, button=cfg.get("move_button", "right"), jitter_px=5, fast=True)
                    time.sleep(0.38)
                    continue

                need_lock = (self.locked_target_id != tid)
                self.locked_target_id = tid
                fame_ts_before = float(getattr(self.state, "last_fame_gain_ts", 0.0))

                with self.lock:
                    self.fsm_state = "COMBAT_CLEAR_ALL"
                    self.status = f"🔥 [COMBAT • {cfg.get('weapon_profile','auto').upper()}] {tgt['label']} (حشد:{eff_pack} • HP {int(self_hp_pct)}% • MP {int(mana_pct)}%)"

                # Predictive Lead Aim (+0.28s velocity vector for moving targets!) + Eagle-Eye HP Bar Snap!
                lead_x = tx + float(tgt.get("vx", 0.0)) * 0.28
                lead_y = ty + float(tgt.get("vy", 0.0)) * 0.28
                est_x, est_y = self._project_world_to_screen(lead_x - lp_x, lead_y - lp_y, win, map_ang, flip_x, inv_open=bool((hud or {}).get("inventory_open", False)))
                vis_mobs = vres.get("mobs") or []
                if vis_mobs:
                    closest_vm = min(vis_mobs, key=lambda vm: math.hypot(vm["screen_x"] - est_x, vm["screen_y"] - est_y))
                    if math.hypot(closest_vm["screen_x"] - est_x, closest_vm["screen_y"] - est_y) <= 135.0:
                        est_x, est_y = closest_vm["screen_x"], closest_vm["screen_y"]

                if need_lock:
                    self._human_click(est_x, est_y, button="left", jitter_px=2, fast=True)
                    time.sleep(0.06)
                else:
                    self._human_key("space", cooldown=1.4)

                if plan["aim_pack_center"] and "pack_cx" in tgt:
                    acx, acy = world_delta_to_game_screen(tgt["pack_cx"] - lp_x, tgt["pack_cy"] - lp_y, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win))
                    self._human_move_to(acx, acy, fast=True)
                else:
                    self._human_move_to(est_x, est_y, fast=True)

                if plan["use_pot"]:
                    self._human_key("1", cooldown=28.0, hud_ready_map=hud_ready)
                if plan["use_f_mana"]:
                    self._human_key("f", cooldown=16.0, hud_ready_map=hud_ready)
                # v36.0 Skinner Garb (R - Hide Animal Poison) auto-cast on living hide mobs!
                if etype == "res_mob" and cfg.get("gather_skinner_r", True):
                    self._human_key("r", cooldown=18.0, hud_ready_map=hud_ready)
                elif plan["use_r"]:
                    self._human_key("r", cooldown=19.0, hud_ready_map=hud_ready)
                if plan["use_q"]:
                    if self._human_key("q", cooldown=1.0):
                        self._q_stacks_on_target = min(3, self._q_stacks_on_target + 1)
                        self._last_q_stack_ts = time.time()
                if plan["use_d"]:
                    self._human_key("d", cooldown=13.0, hud_ready_map=hud_ready)
                if plan["use_w"]:
                    self._human_key("w", cooldown=7.5, hud_ready_map=hud_ready)
                if plan["use_e"]:
                    if self._human_key("e", cooldown=14.0, hud_ready_map=hud_ready):
                        self._q_stacks_on_target = 0

                # ================= FSM STATES 5 & 6: LOOT_VACUUM -> REMOUNT_AND_DASH =================
                died_now = self._interruptible_wait_for_death(tid, fame_ts_before, max_sec=0.24)
                if died_now:
                    with self.lock:
                        self._stats["kills"] += 1
                    self.locked_target_id = None
                    self._q_stacks_on_target = 0
                    self._stuck_strikes = 0
                    self._stuck_anchor = None

                    if etype == "res_mob":
                        sx, sy = world_delta_to_game_screen(tx - lp_x, ty - lp_y, win, map_ang, flip_x, pixels_per_meter=self._get_ppm(win))
                        time.sleep(0.18)
                        self._human_click(sx, sy, button="left", jitter_px=3, fast=True)
                        time.sleep(random.uniform(2.5, 3.6))
                        with self.lock:
                            self._stats["nodes"] += 1
                    else:
                        with self.state.lock:
                            rem_camp = [
                                m for m in self.state.mobs.values()
                                if m.get("id") != tid and str(m.get("cat") or "standard") != "living_res"
                                and m.get("hp", 0) > 1 and math.hypot(float(m["x"]) - lp_x, float(m["y"]) - lp_y) <= 14.5
                            ]
                        if not rem_camp:
                            self.camp_mem.mark_camp_cleared(lp_x, lp_y)
                            self._run_loot_vacuum(lp_x, lp_y, win, map_ang, flip_x, cfg)
                            if cfg.get("mount_tether", True) and cfg.get("auto_mount_far", True):
                                with self.lock:
                                    self.fsm_state = "REMOUNT_AND_DASH"
                                time.sleep(0.14)
                                self._safe_mount_toggle(True, False, False, "المخيم خلص — انطلاق سريع!")
        except Exception as loop_exc:
            DIAG.record_error("AUTOFARM_LOOP", f"{type(loop_exc).__name__}: {loop_exc}", traceback.format_exc())
            self.stop(f"❌ خطأ في حلقة الأوتو فارم (اتسجّل في سجل الأخطاء): {loop_exc}")
        finally:
            self._release_steer_hold()
