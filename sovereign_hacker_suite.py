"""
VenDetta v35.0 — Sovereign Omni-Hacker Suite (All-In-One Tactical & Automation Arsenal)
Provides modular, battle-tested engines integrated directly into VenDetta APEX OS:
  1. Strategic Intel Engines:
     - NakedScoutDetector: detects stationary naked/low-IP (<450) gate scouts standing >15s!
     - GearSwapTrapDetector: alerts instantly when a nearby "gatherer" swaps to PvP/Gank gear!
     - StealthPredictionCone: predicts invisible enemy position cone from last velocity vector!
     - RareResourceRespawnTracker: tracks depleted T7/T8 & .3/.4 nodes + 60s pre-spawn alerts!
  2. Pro PvP / Semi-Auto God-Mode Scripts (`evaluate_pvp_script_reaction`):
     - Auto-Reflect / I-Frame (burst enemy casts like Curse Bomb, Boltcasters, Deathgivers -> D / R / 1)
     - Auto-Purge (enemy activates Boots Sprint or Mercenary Jacket -> D / R)
     - Auto-Execute (target HP <= 40% -> E execute / visual alert)
     - Auto-Interrupt (heavy enemy/boss cast -> W / D interrupt)
  3. DynamicHumanDNA:
     - Generates slightly unique biometric speed, arc curvature, jitter & micro-break cadence per session!
  4. ArduinoHIDBridge:
     - Optional COM-port USB HID bridge for Arduino Leonardo/Micro (100% hardware input, zero LLMHF_INJECTED!).
     - Transparently falls back to Win32 Hardware ScanCodes when no COM port is configured.
  5. DiscordWebhookReporter:
     - Async zero-lag remote reporting & urgent alerts (Knockdown, Whisper, Full Bag, Scout) to private Discord!
  6. MaintenanceWindowGuard:
     - Auto-detects Albion Europe daily maintenance window (10:00 UTC ±10m) to trigger safe recall!
"""

import datetime
import json
import math
import random
import threading
import time
import requests


# ================= 1. DYNAMIC HUMAN DNA (PER-SESSION BIOMETRIC PROFILE) =================

class DynamicHumanDNA:
    """Randomizes subtle human motor traits each session so no two sessions share an identical signature."""

    def __init__(self):
        self.regenerate()

    def regenerate(self):
        self.speed_mul = random.uniform(0.92, 1.12)
        self.arc_bias = random.uniform(0.82, 1.22)
        self.jitter_mul = random.uniform(0.80, 1.25)
        self.reaction_lo = random.uniform(0.065, 0.095)
        self.reaction_hi = random.uniform(0.135, 0.195)
        self.break_min_sec = random.uniform(210.0, 290.0)
        self.break_max_sec = random.uniform(360.0, 480.0)
        self.hold_click_lo = random.uniform(0.032, 0.044)
        self.hold_click_hi = random.uniform(0.068, 0.094)

    def reaction_delay(self) -> float:
        return random.uniform(self.reaction_lo, self.reaction_hi)

    def click_hold(self) -> float:
        return random.uniform(self.hold_click_lo, self.hold_click_hi)


# ================= 2. ARDUINO LEONARDO / MICRO HARDWARE HID BRIDGE =================

class ArduinoHIDBridge:
    """Optional USB Serial bridge to Arduino Leonardo/Micro running `hardware/vendetta_hid_arduino.ino`.
    Protocol (newline-terminated ASCII):
      M <dx> <dy>     -> relative hardware mouse move
      C <L|R> <ms>    -> hardware mouse click
      D <L|R>         -> hardware mouse button down
      U <L|R>         -> hardware mouse button up
      K <key> <ms>    -> hardware key press & release"""

    def __init__(self):
        self.port_name = ""
        self._ser = None
        self.lock = threading.RLock()
        self.connected = False

    def configure(self, com_port: str) -> tuple[bool, str]:
        clean = (com_port or "").strip().upper()
        with self.lock:
            if clean == self.port_name and self.connected:
                return (True, f"متصل بـ Arduino HID على {clean}")
            self.close()
            self.port_name = clean
            if not clean:
                return (True, "وضع السوفتوير الافتراضي (Win32 ScanCodes)")
            try:
                import serial  # pyserial (optional)
                self._ser = serial.Serial(clean, 115200, timeout=0.05, write_timeout=0.05)
                time.sleep(0.15)
                self.connected = True
                return (True, f"✅ تم ربط Arduino HID بنجاح على {clean} (ماوس وكيبورد هاردوير 100%)!")
            except Exception as exc:
                self._ser = None
                self.connected = False
                return (False, f"⚠️ تعذّر فتح {clean} ({exc}) — تم التحويل لـ Win32 ScanCodes تلقائياً")

    def close(self):
        with self.lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:
                    pass
            self._ser = None
            self.connected = False

    def _send(self, cmd: str) -> bool:
        with self.lock:
            if not self.connected or self._ser is None:
                return False
            try:
                self._ser.write((cmd + "\n").encode("ascii"))
                return True
            except Exception:
                self.close()
                return False

    def move_rel(self, dx: int, dy: int) -> bool:
        return self._send(f"M {int(dx)} {int(dy)}")

    def click(self, button: str = "left", hold_ms: int = 55) -> bool:
        b = "R" if button == "right" else "L"
        return self._send(f"C {b} {max(20, min(180, int(hold_ms)))}")

    def mouse_down(self, button: str = "right") -> bool:
        return self._send(f"D {'R' if button == 'right' else 'L'}")

    def mouse_up(self, button: str = "right") -> bool:
        return self._send(f"U {'R' if button == 'right' else 'L'}")

    def press_key(self, key_name: str, hold_ms: int = 60) -> bool:
        k = (key_name or "").strip().lower()
        if not k:
            return False
        return self._send(f"K {k} {max(25, min(180, int(hold_ms)))}")


# ================= 3. PRO PvP / SEMI-AUTO GOD-MODE SCRIPT EVALUATOR =================

BURST_REFLECT_SPELLS = (
    "DEATHCURSE", "CURSE_BOMB", "E_CURSED", "BOLTCASTER", "DEATHGIVER", "SNIPE",
    "EXPLOSIVE_SHOT", "METEOR", "SOULSCYTHE", "CARVING", "BEARP", "CLAWS_E", "ONEHAND_DAGGER",
    "FIRE_WAVE", "PYROBLAST", "FROST_BOMB", "GALATINE", "KINGMAKER", "REALMBREAKER",
)
PURGEABLE_BUFF_SPELLS = (
    "BLOODLUST", "MERCENARY_JACKET", "SPRINT", "WANDERLUST", "FLEE", "ASSASSIN_SPIRIT",
    "HELLION_JACKET", "CLERIC_ROBE", "CULTIST_ROBE", "ROYAL_SANDALS", "REFRESHING_SPRINT",
)
INTERRUPTIBLE_CASTS = (
    "CHANNEL", "BEAM", "METEOR", "SUMMON", "HEAL", "REVIVE", "SLAM", "CHARGE", "BARRAGE",
)


def evaluate_pvp_script_reaction(
    *,
    enemy_spell: str,
    enemy_dist_m: float,
    enemy_hp_ratio: float,
    self_hp_pct: float,
    cfg: dict,
) -> dict | None:
    """Evaluates an incoming enemy/mob cast or low-HP threshold for Pro Semi-Auto God-Mode Scripts!
    Returns {'action': str, 'key': str, 'reason': str} or None."""
    sp = (enemy_spell or "").upper()

    # 1. Auto-Reflect / I-Frame against lethal enemy burst within 22m!
    if cfg.get("script_auto_reflect", True) and enemy_dist_m <= 22.0 and sp:
        if any(k in sp for k in BURST_REFLECT_SPELLS):
            key = "d" if self_hp_pct >= 45.0 else "1"  # Hunter Hood (D) or Gigantify Pot (1)!
            return {"action": "reflect", "key": key, "reason": f"🛡️ Auto-Reflect ضد {sp[:16]}!"}

    # 2. Auto-Purge enemy Sprint / Mercenary Jacket / Hellion within 18m!
    if cfg.get("script_auto_purge", True) and enemy_dist_m <= 18.0 and sp:
        if any(k in sp for k in PURGEABLE_BUFF_SPELLS):
            return {"action": "purge", "key": "d", "reason": f"⚡ Auto-Purge ضد {sp[:16]}!"}

    # 3. Auto-Interrupt heavy channeled casts within 14m!
    if cfg.get("script_auto_interrupt", True) and enemy_dist_m <= 14.0 and sp:
        if any(k in sp for k in INTERRUPTIBLE_CASTS):
            return {"action": "interrupt", "key": "w", "reason": f"🛑 Auto-Interrupt لـ {sp[:16]}!"}

    # 4. Auto-Execute when locked enemy drops <= 40% HP within 11m!
    if cfg.get("script_auto_execute", False) and 0.01 < enemy_hp_ratio <= 0.40 and enemy_dist_m <= 11.0:
        return {"action": "execute", "key": "e", "reason": f"💀 Auto-Execute ({int(enemy_hp_ratio*100)}% HP)!"}

    return None


# ================= 4. STRATEGIC INTEL: SCOUTS, GEAR-SWAP TRAPS, STEALTH CONE & RARE RESPAWNS =================

class StrategicIntelEngine:
    """Zero-overhead strategic threat intelligence for Black Zone, Red Zone & Yellow Zone."""

    def __init__(self):
        self._station_track: dict = {}     # eid -> (x, y, first_ts)
        self._alerted_scouts: set = set()
        self._prev_verdict: dict = {}      # eid -> verdict
        self._alerted_swaps: set = set()
        self.rare_respawns: dict = {}      # key -> {zone_id, x, y, kind, tier, ench, ready_at, alerted_60s}

    def reset_zone(self):
        self._station_track.clear()
        self._alerted_scouts.clear()
        self._prev_verdict.clear()
        self._alerted_swaps.clear()

    def check_naked_scout(self, pl: dict, zone_bounds: dict | None, zone_pvp: str) -> str | None:
        """Detects stationary low-IP (<450) gate scouts standing >15s near zone borders!"""
        if zone_pvp not in ("red", "black") or not pl.get("has_pos"):
            return None
        eid = pl.get("id")
        if eid in self._alerted_scouts:
            return None
        ip = int(pl.get("ip") or 0)
        if ip >= 450 and ip != 0:
            return None
        px, py = float(pl["x"]), float(pl["y"])
        # Check if near zone perimeter/gate (within 95m of any map boundary) if bounds known
        near_edge = True
        if zone_bounds and zone_bounds.get("min") and zone_bounds.get("max"):
            x0, y0 = float(zone_bounds["min"][0]), float(zone_bounds["min"][1])
            x1, y1 = float(zone_bounds["max"][0]), float(zone_bounds["max"][1])
            margin = min(abs(px - x0), abs(x1 - px), abs(py - y0), abs(y1 - py))
            near_edge = (margin <= 115.0)
        if not near_edge:
            return None

        now = time.time()
        prev = self._station_track.get(eid)
        if prev is None or math.hypot(px - prev[0], py - prev[1]) > 5.0:
            self._station_track[eid] = (px, py, now)
            return None
        if (now - prev[2]) >= 15.0:
            self._alerted_scouts.add(eid)
            pl["is_scout"] = True
            return f"👁️ كشّاف بوابة (Scout): {pl.get('name', '?')} (IP {ip}) واقف ثابت — غالباً فيه كمين وراه!"
        return None

    def check_gear_swap_trap(self, pl: dict, zone_pvp: str) -> str | None:
        """Alerts immediately if a nearby Gatherer/Neutral swaps into Ganker/PvP gear!"""
        eid = pl.get("id")
        cur_v = str(pl.get("verdict") or "neutral")
        old_v = self._prev_verdict.get(eid)
        self._prev_verdict[eid] = cur_v
        if zone_pvp in ("red", "black") and old_v == "gatherer" and cur_v == "ganker" and eid not in self._alerted_swaps:
            self._alerted_swaps.add(eid)
            return f"🎭 فخ تبديل لبس! {pl.get('name', '?')} كان جازرر وبدّل لـ {pl.get('weapon', 'Gank')}!"
        return None

    def record_rare_node_depleted(self, zone_id: str, eid, kind: str, tier: int, ench: int, x: float, y: float, respawn_sec: float):
        if tier >= 7 or ench >= 3:
            key = f"{zone_id}_{eid}"
            self.rare_respawns[key] = {
                "zone_id": str(zone_id), "x": float(x), "y": float(y),
                "kind": kind, "tier": int(tier), "ench": int(ench),
                "ready_at": time.time() + max(60.0, float(respawn_sec)),
                "alerted_60s": False,
            }

    def poll_upcoming_rare_respawns(self, cur_zone_id: str) -> list[dict]:
        """Returns rare nodes in current zone that will respawn within the next 60s (alerts once each!)."""
        now = time.time()
        alerts = []
        expired = []
        for k, item in self.rare_respawns.items():
            rem = item["ready_at"] - now
            if rem < -30.0:
                expired.append(k)
                continue
            if item["zone_id"] == str(cur_zone_id) and 0.0 <= rem <= 60.0 and not item["alerted_60s"]:
                item["alerted_60s"] = True
                alerts.append(dict(item, rem_sec=int(rem)))
        for k in expired:
            self.rare_respawns.pop(k, None)
        return alerts


# ================= 5. DISCORD WEBHOOK REMOTE REPORTER =================

class DiscordWebhookReporter:
    """Zero-lag background Discord Webhook reporter for remote monitoring from phone."""

    def __init__(self):
        self.webhook_url = ""
        self._last_periodic_ts = 0.0
        self._last_alert_ts: dict[str, float] = {}

    def set_url(self, url: str):
        self.webhook_url = (url or "").strip()

    def send_alert_async(self, title: str, message: str, color_hex: int = 0xEF4444, cooldown_key: str = "", min_gap: float = 20.0):
        url = self.webhook_url
        if not url or not url.startswith("http"):
            return
        now = time.time()
        if cooldown_key and (now - self._last_alert_ts.get(cooldown_key, 0.0)) < min_gap:
            return
        if cooldown_key:
            self._last_alert_ts[cooldown_key] = now

        def _post():
            try:
                payload = {
                    "username": "VenDetta v35.0 Omni-AI",
                    "embeds": [{
                        "title": title[:200],
                        "description": message[:1500],
                        "color": color_hex,
                    }],
                }
                requests.post(url, json=payload, timeout=6)
            except Exception:
                pass
        threading.Thread(target=_post, daemon=True).start()

    def maybe_send_periodic_status(self, summary_text: str, interval_sec: float = 900.0):
        now = time.time()
        if not self.webhook_url or (now - self._last_periodic_ts) < interval_sec:
            return
        self._last_periodic_ts = now
        self.send_alert_async("📊 تقرير VenDetta الحي (كل 15 دقيقة)", summary_text, color_hex=0x22C55E)


# ================= 6. ALBION EUROPE DAILY MAINTENANCE GUARD =================

def is_near_europe_maintenance(utc_now: datetime.datetime | None = None) -> tuple[bool, int]:
    """Albion Europe daily server maintenance occurs around 10:00 UTC.
    Returns (is_near_maintenance_within_10min, minutes_until_maintenance)."""
    dt = utc_now or datetime.datetime.now(datetime.timezone.utc)
    maint = dt.replace(hour=10, minute=0, second=0, microsecond=0)
    diff_min = (maint - dt).total_seconds() / 60.0
    # v49.1 FIX: ONLY warn BEFORE maintenance starts (09:52..09:59:30 UTC).
    # NEVER trigger after 10:00 UTC (diff_min <= 0) — if packets are live after 10:00 UTC, maintenance is already OVER!
    if 0.5 <= diff_min <= 8.0:
        return (True, max(1, int(round(diff_min))))
    return (False, int(round(diff_min)))
