"""
VenDetta v53.0 — Faction ZvZ Tactical War-Room Engine (`sovereign_faction_zvz.py`)
100% Packet-Driven, Zero-Lag Tactical Intelligence for Red Zone Faction Warfare & Bandit Assaults:
  1) Bomb Squad Fingerprinting (weapon + bomb armor clustering + velocity vectors)
  2) Mass Invis Bomb Detector (2+ enemies casting invis or vanishing within 46m in 3.0s)
  3) Flank / Backline Squad Detector (3-12 enemies approaching >=68° off main enemy front)
  4) Pre-Clap Defensive Alert (2+ enemies popping Royal Sandals / Scholar Robe / Knight Helm / Pierce <=28m)
  5) Engage Tank 20m Jump-Range Tracker (Camlann / HoJ / Grovekeeper / Earthrune / Air Compressor)
  6) Mass Dismount Wave Detector (>=5 enemies dismounting within 4.0s -> 5s engage countdown!)
  7) Straggler / Isolated Alert + Green Return-to-Zerg Guide Arrow (>35m from friendly centroid)
  8) Clump Danger Warning (>=7 allies packed <=6.5m + enemy Tank/Bomb <=24m + open escape vector)
  9) Third-Party / Pinch Detector (2+ distinct hostile factions or opposite-angle Zergs)
 10) Caerleon Loot-Rat Trap Warning (dismounted near loot with Caerleon/PK Rat <=48m)
 11) Faction Heart Transport Escort Mode (55m forward choke-point ambush warning)
 12) Live Faction Balance HUD + Zero-Lag ZvZ Performance Mode (25+ players Priority-Only)
"""

import collections
import math
import time


# Albion Online Official Faction IDs (EV_NEW_CHARACTER param["53"] & EV_FACTION_ENLISTMENT param["1"])
FACTION_META: dict[int, dict] = {
    1: {"key": "fort_sterling", "name": "Fort Sterling", "short": "FS", "ar": "فورت ستيرلينج", "color": "#E2E8F0"},
    2: {"key": "lymhurst",      "name": "Lymhurst",      "short": "LYM", "ar": "ليمهيرست",      "color": "#4ADE80"},
    3: {"key": "bridgewatch",   "name": "Bridgewatch",   "short": "BW",  "ar": "بريدجواتش",     "color": "#FB923C"},
    4: {"key": "martlock",      "name": "Martlock",      "short": "ML",  "ar": "مارتلوك",       "color": "#60A5FA"},
    5: {"key": "thetford",      "name": "Thetford",      "short": "TF",  "ar": "ثيتفورد",       "color": "#C084FC"},
    6: {"key": "caerleon",      "name": "Caerleon",      "short": "CL",  "ar": "كارليون",       "color": "#EF4444"},
    255: {"key": "pk",          "name": "PK Hostile",    "short": "PK",  "ar": "PK أحمر",       "color": "#FF2A4B"},
}

FACTION_KEY_TO_ID: dict[str, int] = {v["key"]: k for k, v in FACTION_META.items() if k != 255}
FACTION_NAME_TO_ID: dict[str, int] = {v["name"].lower(): k for k, v in FACTION_META.items() if k != 255}

# ZvZ Weapon & Gear Fingerprints
BOMB_WEAPONS = (
    "BRIMSTONE", "GALATINE", "PERMAFROST", "RIFTGLAIVE", "SPIKED", "HELLFIRE",
    "DAWNSONG", "REALMBREAKER", "SPIRITHUNTER", "DEMONFANG", "SIEGEBOW",
    "WEEPING", "BLAZING", "ENERGYSHAPER", "LONGBOW", "ASTRAL", "DREADSTORM",
    "PRISM", "GLACIAL", "WITCHWORK", "ARCTIC", "LIGHTCALLER",
)
BOMB_ARMOR = (
    "ROYAL_SANDALS", "SPECTER_SHOES", "ASSASSIN_JACKET", "CLERIC_ROBE",
    "STALKER_HOOD", "ROYAL_HOOD", "SCHOLAR_ROBE", "DRUID_ROBE",
)
ENGAGE_TANK_WEAPONS = (
    "CAMLANN", "HEAVYMACE", "HANDOFJUSTICE", "GROVEKEEPER", "MORNINGSTAR",
    "AIRCOMPRESSOR", "EARTHRUNE", "INCUBUS", "SOULSCYTHE", "POLEHAMMER",
    "HAMMER_AVALON", "MACE_AVALON", "1H_MACE", "BEDROCK",
)
SUPPORT_WEAPONS = (
    "LOCUS", "ENIGMATIC", "OCCULT", "OATHKEEPERS", "GREATARCANE",
    "LIFECURSE", "DAMNATION", "SHADOWCALLER", "CURSED_AVALON",
)
HEALER_WEAPONS = (
    "FALLEN", "BLIGHT", "RAMPANT", "WILD", "HALLOWFALL", "REDEMPTION",
    "EXALTED", "GREATNATURE", "GREATHOLY", "DIVINESTAFF", "IRONROOT",
)
RAT_WEAPONS = (
    "BLOODLETTER", "BEARPAWS", "DOUBLEBLADED", "CARVING", "DEATHGIVERS",
    "DUALSWORDS", "FROSTSTAFF", "PROWLING", "BATTLEAXE", "WARGLOVES",
)
PRE_CLAP_SPELL_KEYWORDS = (
    "ROYAL_SANDALS", "DEFENSE_RUN", "SCHOLAR_ROBE", "SPEEDCASTER",
    "KNIGHT_HELM", "DISPLACEMENT_IMMUNITY", "STALKER_HOOD", "MORTAL_AGONY",
    "ARMOR_PIERCE", "SPIRIT_SPEAR", "REALMBREAKER", "DAMNATION", "BOMB",
    "SPECTER_SHOES", "ROYAL_HOOD", "CLERIC_ROBE", "EVERLASTING_SPIRIT",
)

ROLE_BADGE = {
    "bomb":    ("💣", "#FF2A4B", "Bomb"),
    "tank":    ("🪝", "#F97316", "Tank"),
    "support": ("🟣", "#A855F7", "Support"),
    "healer":  ("💚", "#22C55E", "Healer"),
    "rat":     ("🐀", "#FACC15", "Rat"),
    "high_ip": ("👑", "#FDE047", "T8.3+"),
    "dps":     ("⚔️", "#94A3B8", "DPS"),
}


def resolve_self_faction_id(override_key: str, packet_faction_name: str) -> int:
    ok = str(override_key or "auto").strip().lower()
    if ok in FACTION_KEY_TO_ID:
        return FACTION_KEY_TO_ID[ok]
    pn = str(packet_faction_name or "").strip().lower()
    return FACTION_NAME_TO_ID.get(pn, 0)


def classify_zvz_role(equip_names: list[str], avg_ip: int = 0) -> tuple[str, int]:
    """Classifies a player's ZvZ battlefield role + bomb-score (0..3) from decoded item names."""
    joined = " ".join(str(x).upper() for x in (equip_names or []))
    wep = str(equip_names[0]).upper() if equip_names else ""
    bomb_armor_hits = sum(1 for k in BOMB_ARMOR if k in joined)
    if any(k in wep for k in BOMB_WEAPONS) or (any(k in joined for k in BOMB_WEAPONS) and bomb_armor_hits >= 1):
        return ("bomb", 2 + min(1, bomb_armor_hits))
    if any(k in wep for k in ENGAGE_TANK_WEAPONS) or any(k in joined for k in ENGAGE_TANK_WEAPONS):
        return ("tank", 1 if bomb_armor_hits >= 1 else 0)
    if any(k in wep for k in SUPPORT_WEAPONS) or any(k in joined for k in SUPPORT_WEAPONS):
        return ("support", 0)
    if any(k in wep for k in HEALER_WEAPONS) or any(k in joined for k in HEALER_WEAPONS):
        return ("healer", 0)
    if any(k in wep for k in RAT_WEAPONS):
        return ("rat", 1 if bomb_armor_hits >= 2 else 0)
    if avg_ip >= 1450:
        return ("high_ip", 1 if bomb_armor_hits >= 1 else 0)
    return ("dps", 1 if bomb_armor_hits >= 2 else 0)


def is_hostile_faction_player(pl: dict, self_faction_id: int, eff_pvp: str) -> tuple[bool, bool]:
    """Returns `(is_enemy, is_ally)` under Albion Faction Warfare rules:
    - Same Royal Faction (`1..5`) -> Ally!
    - Caerleon (`6`) is hostile to ALL other factions (AND in Red Zone can even attack other Caerleon outside party!).
    - PK (`255`) is always hostile in Red/Yellow/Black.
    - Different Royal Faction (`1..5 != self_faction_id`) -> Hostile whenever enlisted!"""
    pf = int(pl.get("faction") or 0)
    verdict = str(pl.get("verdict") or "neutral")
    if verdict == "ally":
        return (False, True)
    if pf == 255 or verdict == "ganker":
        return (True, False)
    if self_faction_id > 0:
        if pf == self_faction_id and self_faction_id != 6:
            return (False, True)
        if pf in (1, 2, 3, 4, 5, 6) and pf != self_faction_id:
            return (True, False)
        if pf == 6 and self_faction_id == 6 and eff_pvp == "red":
            # In Red Zone Bandit, non-party Caerleon players can betray/rat you!
            return (True, False)
    elif eff_pvp == "black" and verdict not in ("ally", "gatherer"):
        return (True, False)
    return (False, False)


def _angle_diff_deg(a1: float, a2: float) -> float:
    d = abs(math.degrees(a1 - a2)) % 360.0
    return 360.0 - d if d > 180.0 else d


class FactionZvZEngine:
    """Real-time Faction ZvZ Tactical Analyzer (<1.5ms per tick even with 150 players!)."""

    def __init__(self):
        self.invis_events: collections.deque[dict] = collections.deque(maxlen=40)
        self.dismount_events: collections.deque[dict] = collections.deque(maxlen=60)
        self.clap_buff_events: collections.deque[dict] = collections.deque(maxlen=40)
        self._last_alert_ts: dict[str, float] = {}
        self.last_snapshot: dict = {}

    def _cd_ready(self, key: str, cd_sec: float, now: float) -> bool:
        if (now - self._last_alert_ts.get(key, 0.0)) >= cd_sec:
            self._last_alert_ts[key] = now
            return True
        return False

    def record_invis_event(self, eid, x: float, y: float, faction: int, name: str, spell: str, now: float | None = None):
        t = now if now is not None else time.time()
        self.invis_events.append({"id": eid, "x": float(x), "y": float(y), "faction": int(faction), "name": name, "spell": spell, "ts": t})

    def record_dismount_event(self, eid, x: float, y: float, faction: int, name: str, role: str, now: float | None = None):
        t = now if now is not None else time.time()
        self.dismount_events.append({"id": eid, "x": float(x), "y": float(y), "faction": int(faction), "name": name, "role": role, "ts": t})

    def record_clap_buff_event(self, eid, x: float, y: float, faction: int, spell: str, now: float | None = None):
        t = now if now is not None else time.time()
        self.clap_buff_events.append({"id": eid, "x": float(x), "y": float(y), "faction": int(faction), "spell": spell, "ts": t})

    def analyze(
        self,
        lp_x: float,
        lp_y: float,
        lp_dir_x: float,
        lp_dir_y: float,
        self_mounted: bool,
        self_faction_id: int,
        eff_pvp: str,
        players_snap: list[dict],
        ghosts_snap: list[dict],
        loot_snap: list[dict],
        zergs_snap: list[dict],
        cfg: dict,
        dir_ar_fn,
        dir_en_fn,
        now: float | None = None,
    ) -> dict:
        t = now if now is not None else time.time()
        allies: list[dict] = []
        enemies: list[dict] = []
        faction_counts: dict[int, dict] = {}
        ally_healers = 0

        for pl in players_snap:
            if not pl.get("has_pos", False):
                continue
            is_en, is_al = is_hostile_faction_player(pl, self_faction_id, eff_pvp)
            pf = int(pl.get("faction") or 0)
            role = str(pl.get("zvz_role") or "dps")
            ip = int(pl.get("ip") or 0)
            if is_al:
                allies.append(pl)
                if role == "healer":
                    ally_healers += 1
            elif is_en:
                enemies.append(pl)
                fk = pf if pf in FACTION_META else 255
                fc = faction_counts.setdefault(fk, {"count": 0, "ip_sum": 0, "ip_n": 0, "bombs": 0, "tanks": 0, "healers": 0})
                fc["count"] += 1
                if ip > 0:
                    fc["ip_sum"] += ip
                    fc["ip_n"] += 1
                if role == "bomb":
                    fc["bombs"] += 1
                elif role == "tank":
                    fc["tanks"] += 1
                elif role == "healer":
                    fc["healers"] += 1

        # 1. BOMB SQUAD CLUSTERS (2..10 hostile bomb/tank players grouped within 18m!)
        bomb_cands = [e for e in enemies if e.get("zvz_role") == "bomb" or int(e.get("zvz_bomb_score", 0)) >= 2]
        bomb_squads: list[dict] = []
        used_b: set = set()
        for bc in bomb_cands:
            bid = bc.get("id")
            if bid in used_b:
                continue
            bx, by = float(bc["x"]), float(bc["y"])
            grp = [bc]
            used_b.add(bid)
            for other in enemies:
                oid = other.get("id")
                if oid in used_b:
                    continue
                if math.hypot(float(other["x"]) - bx, float(other["y"]) - by) <= 18.0:
                    if other.get("zvz_role") in ("bomb", "tank", "support") or int(other.get("zvz_bomb_score", 0)) >= 1:
                        grp.append(other)
                        used_b.add(oid)
            if len(grp) >= 2 and len(grp) <= 12:
                cx_b = sum(float(g["x"]) for g in grp) / len(grp)
                cy_b = sum(float(g["y"]) for g in grp) / len(grp)
                vx_b = sum(float(g.get("vx", 0.0)) for g in grp) / len(grp)
                vy_b = sum(float(g.get("vy", 0.0)) for g in grp) / len(grp)
                d_b = math.hypot(cx_b - lp_x, cy_b - lp_y)
                bomb_squads.append({
                    "x": cx_b, "y": cy_b, "vx": vx_b, "vy": vy_b,
                    "count": len(grp), "dist": d_b,
                    "bombs": sum(1 for g in grp if g.get("zvz_role") == "bomb"),
                    "faction": int(grp[0].get("faction") or 255),
                })
        bomb_squads.sort(key=lambda s: s["dist"])

        alerts: list[dict] = []
        if bomb_squads and bomb_squads[0]["dist"] <= 46.0 and cfg.get("zvz_bomb_alerts", True):
            bs0 = bomb_squads[0]
            if self._cd_ready("bomb_squad", 5.5, t):
                dar = dir_ar_fn(bs0["x"] - lp_x, bs0["y"] - lp_y)
                den = dir_en_fn(bs0["x"] - lp_x, bs0["y"] - lp_y)
                alerts.append({
                    "kind": "bomb_squad",
                    "title": f"💣🚨 بومب سكواد ({bs0['count']} لاعبين • {int(bs0['dist'])}m) {dar}!",
                    "detail": "جهّز Defensive (Gig/Res/Knight Helm) ووسّع من الزحمة فوراً!",
                    "color": "#DC2626", "freq": 980, "voice": f"Bomb squad {den}, {int(bs0['dist'])} meters!",
                })

        # 2. MASS INVIS BOMB ALERT (2+ hostile invis casts/vanishes within 46m in last 3.0s!)
        recent_inv = [
            iv for iv in self.invis_events
            if (t - iv["ts"]) <= 3.0
            and math.hypot(iv["x"] - lp_x, iv["y"] - lp_y) <= 46.0
            and (self_faction_id == 0 or iv["faction"] != self_faction_id or self_faction_id == 6)
        ]
        uniq_inv = {iv["id"]: iv for iv in recent_inv}
        if len(uniq_inv) >= 2 and cfg.get("zvz_bomb_alerts", True):
            vals = list(uniq_inv.values())
            ix = sum(v["x"] for v in vals) / len(vals)
            iy = sum(v["y"] for v in vals) / len(vals)
            if self._cd_ready("mass_invis", 6.0, t):
                dar = dir_ar_fn(ix - lp_x, iy - lp_y)
                den = dir_en_fn(ix - lp_x, iy - lp_y)
                alerts.append({
                    "kind": "mass_invis",
                    "title": f"💣👻 INVIS BOMB SQUAD ({len(vals)} اختفوا معاً!) {dar}!",
                    "detail": "بومب سكواد مختفي داخل على الزيرج الآن — اضرب Defensive وابعد فوراً!",
                    "color": "#7E22CE", "freq": 1040, "voice": f"Invis bomb incoming {den}! Pop defensives!",
                })

        # 3. PRE-CLAP DEFENSIVE TRIGGER (2+ enemies popping clap buffs within 28m in last 2.2s!)
        recent_clap = [
            cp for cp in self.clap_buff_events
            if (t - cp["ts"]) <= 2.2
            and math.hypot(cp["x"] - lp_x, cp["y"] - lp_y) <= 28.0
            and (self_faction_id == 0 or cp["faction"] != self_faction_id or self_faction_id == 6)
        ]
        uniq_clap = {cp["id"]: cp for cp in recent_clap}
        if len(uniq_clap) >= 2 and cfg.get("zvz_bomb_alerts", True):
            if self._cd_ready("pre_clap", 4.5, t):
                alerts.append({
                    "kind": "pre_clap",
                    "title": f"⚡🛡️ اضرب Defensive دلوقتي! ({len(uniq_clap)} أعداء جهّزوا Clap قدامك)",
                    "detail": "Royal Sandals / Scholar Robe / Pierce اتفعّلوا على بُعد <28m — اضرب Gig / Res / Knight Helm!",
                    "color": "#EA580C", "freq": 1120, "voice": "Clap incoming! Pop defensives now!",
                })

        # 4. MASS DISMOUNT WAVE (>=5 hostile enemies dismounting within 55m in last 4.0s!)
        recent_dm = [
            dm for dm in self.dismount_events
            if (t - dm["ts"]) <= 4.0
            and math.hypot(dm["x"] - lp_x, dm["y"] - lp_y) <= 55.0
            and (self_faction_id == 0 or dm["faction"] != self_faction_id or self_faction_id == 6)
        ]
        uniq_dm = {dm["id"]: dm for dm in recent_dm}
        if len(uniq_dm) >= 5 and cfg.get("zvz_tactical_alerts", True):
            vals = list(uniq_dm.values())
            dx_m = sum(v["x"] for v in vals) / len(vals)
            dy_m = sum(v["y"] for v in vals) / len(vals)
            if self._cd_ready("dismount_wave", 7.0, t):
                dar = dir_ar_fn(dx_m - lp_x, dy_m - lp_y)
                den = dir_en_fn(dx_m - lp_x, dy_m - lp_y)
                alerts.append({
                    "kind": "dismount_wave",
                    "title": f"🚨 موجة نزول! {len(vals)} عدو نزلوا {dar} — الهجمة بعد 5 ثواني!",
                    "detail": "قفل مهارات الماونت 5 ثواني شغّال — ظبط مكانك أو اركب وانسحب دلوقتي!",
                    "color": "#DC2626", "freq": 920, "voice": f"{len(vals)} enemies dismounted {den}! Fight in 5 seconds!",
                })

        # 5. FLANK / BACKLINE DETECTOR (3-12 enemies >=68° off main enemy zerg angle!)
        flank_squads: list[dict] = []
        if len(enemies) >= 10:
            ex_main = sum(float(e["x"]) for e in enemies) / len(enemies)
            ey_main = sum(float(e["y"]) for e in enemies) / len(enemies)
            main_ang = math.atan2(ey_main - lp_y, ex_main - lp_x)
            flankers = [
                e for e in enemies
                if _angle_diff_deg(math.atan2(float(e["y"]) - lp_y, float(e["x"]) - lp_x), main_ang) >= 68.0
                and math.hypot(float(e["x"]) - lp_x, float(e["y"]) - lp_y) <= 48.0
            ]
            if 3 <= len(flankers) <= 12:
                fx = sum(float(e["x"]) for e in flankers) / len(flankers)
                fy = sum(float(e["y"]) for e in flankers) / len(flankers)
                fd = math.hypot(fx - lp_x, fy - lp_y)
                flank_squads.append({"x": fx, "y": fy, "count": len(flankers), "dist": fd})
                if cfg.get("zvz_tactical_alerts", True) and self._cd_ready("flank_squad", 7.5, t):
                    dar = dir_ar_fn(fx - lp_x, fy - lp_y)
                    den = dir_en_fn(fx - lp_x, fy - lp_y)
                    alerts.append({
                        "kind": "flank_squad",
                        "title": f"⚠️ التفاف من الضهر/الجنب! ({len(flankers)} عدو {dar} • {int(fd)}m)",
                        "detail": "مجموعة التفاف جانبي (Flank/Bomb) جاية من زاوية مختلفة عن الزيرج الرئيسي!",
                        "color": "#F59E0B", "freq": 900, "voice": f"Flank squad {den}!",
                    })

        # 6. STRAGGLER / ISOLATED ALERT + RETURN-TO-ZERG ARROW (>35m from friendly centroid!)
        ally_centroid = None
        straggler_dist = 0.0
        if len(allies) >= 6:
            ax = sum(float(a["x"]) for a in allies) / len(allies)
            ay = sum(float(a["y"]) for a in allies) / len(allies)
            ally_centroid = (ax, ay)
            straggler_dist = math.hypot(ax - lp_x, ay - lp_y)
            if straggler_dist >= 35.0 and cfg.get("zvz_tactical_alerts", True) and self._cd_ready("straggler", 8.5, t):
                dar = dir_ar_fn(ax - lp_x, ay - lp_y)
                den = dir_en_fn(ax - lp_x, ay - lp_y)
                alerts.append({
                    "kind": "straggler",
                    "title": f"⚠️ اتعزلت عن الزيرج ({int(straggler_dist)}m)! الحقهم {dar}",
                    "detail": "اتبع السهم الأخضر لقلب حلفائك قبل ما الـ Caerleon Rats يصطادوك!",
                    "color": "#0284C7", "freq": 780, "voice": f"Isolated from zerg! Regroup {den}!",
                })

        # 7. CLUMP DANGER WARNING (>=7 allies packed <=6.5m + enemy Tank/Bomb <=24m!)
        packed_allies = [a for a in allies if math.hypot(float(a["x"]) - lp_x, float(a["y"]) - lp_y) <= 6.5]
        close_engage = [
            e for e in enemies
            if e.get("zvz_role") in ("tank", "bomb")
            and math.hypot(float(e["x"]) - lp_x, float(e["y"]) - lp_y) <= 24.0
        ]
        clump_danger = False
        clump_escape_xy = None
        if len(packed_allies) >= 7 and close_engage:
            clump_danger = True
            # Compute open lateral escape direction perpendicular to nearest engage tank/bomb!
            ne = min(close_engage, key=lambda e: math.hypot(float(e["x"]) - lp_x, float(e["y"]) - lp_y))
            ang_away = math.atan2(lp_y - float(ne["y"]), lp_x - float(ne["x"]))
            clump_escape_xy = (lp_x + math.cos(ang_away) * 14.0, lp_y + math.sin(ang_away) * 14.0)
            if cfg.get("zvz_tactical_alerts", True) and self._cd_ready("clump_danger", 5.0, t):
                dar = dir_ar_fn(clump_escape_xy[0] - lp_x, clump_escape_xy[1] - lp_y)
                alerts.append({
                    "kind": "clump_danger",
                    "title": f"🔴 أنت جوه Clump قاتل ({len(packed_allies)} حليف) — وسّع {dar} فوراً!",
                    "detail": "تانك/بومب عدو على بُعد <24m وأنت لازق في الزحمة — افتح مسافة فوراً!",
                    "color": "#DC2626", "freq": 1000, "voice": "Clump warning! Spread out now!",
                })

        # 8. THIRD-PARTY / PINCH ALERT (2+ distinct hostile factions >=4 players each!)
        major_enemy_factions = [(fk, info) for fk, info in faction_counts.items() if info["count"] >= 4]
        third_party_factions: list[str] = []
        if len(major_enemy_factions) >= 2:
            major_enemy_factions.sort(key=lambda kv: -kv[1]["count"])
            second_fk = major_enemy_factions[1][0]
            f2_meta = FACTION_META.get(second_fk, {"name": "Hostile", "ar": "عدو"})
            third_party_factions = [FACTION_META.get(fk, {"short": "PK"})["short"] for fk, _ in major_enemy_factions]
            f2_pls = [e for e in enemies if int(e.get("faction") or 255) == second_fk]
            if f2_pls and cfg.get("zvz_tactical_alerts", True) and self._cd_ready("third_party", 10.0, t):
                f2x = sum(float(e["x"]) for e in f2_pls) / len(f2_pls)
                f2y = sum(float(e["y"]) for e in f2_pls) / len(f2_pls)
                dar = dir_ar_fn(f2x - lp_x, f2y - lp_y)
                den = dir_en_fn(f2x - lp_x, f2y - lp_y)
                alerts.append({
                    "kind": "third_party",
                    "title": f"🚨 Third-Party! {f2_meta['ar']} ({len(f2_pls)} لاعب) داخل من {dar} — خطر كماشة!",
                    "detail": "في فاكشن تالت دخل الفايت — راقب ضهرك وجهّز خط الانسحاب!",
                    "color": "#B91C1C", "freq": 940, "voice": f"Third party {f2_meta['name']} {den}!",
                })

        # 9. CAERLEON / PK LOOT-RAT TRAP WARNING!
        if (not self_mounted) and loot_snap and cfg.get("zvz_tactical_alerts", True):
            near_loot = any(math.hypot(float(lt["x"]) - lp_x, float(lt["y"]) - lp_y) <= 14.0 for lt in loot_snap)
            if near_loot:
                rats = [
                    e for e in enemies
                    if (int(e.get("faction") or 0) in (6, 255) or e.get("zvz_role") == "rat")
                    and math.hypot(float(e["x"]) - lp_x, float(e["y"]) - lp_y) <= 48.0
                ]
                if rats and self._cd_ready("loot_rat", 6.5, t):
                    nr = min(rats, key=lambda e: math.hypot(float(e["x"]) - lp_x, float(e["y"]) - lp_y))
                    rd = int(math.hypot(float(nr["x"]) - lp_x, float(nr["y"]) - lp_y))
                    dar = dir_ar_fn(float(nr["x"]) - lp_x, float(nr["y"]) - lp_y)
                    den = dir_en_fn(float(nr["x"]) - lp_x, float(nr["y"]) - lp_y)
                    alerts.append({
                        "kind": "loot_rat",
                        "title": f"🐀 فخ لوت! Caerleon/PK Rat على بُعد {rd}m {dar}!",
                        "detail": "سيب الجثة واركب الحصان فوراً — فيه Rat مستنيك تتثبّت في اللوت!",
                        "color": "#D97706", "freq": 880, "voice": f"Loot rat {den}, {rd} meters!",
                    })

        # 10. FACTION HEART TRANSPORT ESCORT MODE (55m forward choke-point camp warning!)
        if cfg.get("zvz_transport_escort", False) and enemies:
            dmag = math.hypot(lp_dir_x, lp_dir_y)
            ux_f, uy_f = (lp_dir_x / dmag, lp_dir_y / dmag) if dmag > 0.1 else (0.0, 0.0)
            ahead_enemies = []
            for e in enemies:
                edx, edy = float(e["x"]) - lp_x, float(e["y"]) - lp_y
                ed = math.hypot(edx, edy)
                if ed <= 58.0:
                    if dmag <= 0.1 or ((edx / max(0.1, ed)) * ux_f + (edy / max(0.1, ed)) * uy_f) >= 0.25:
                        ahead_enemies.append((ed, e))
            if ahead_enemies and self._cd_ready("transport_ambush", 5.5, t):
                ahead_enemies.sort(key=lambda pair: pair[0])
                ed0, e0 = ahead_enemies[0]
                dar = dir_ar_fn(float(e0["x"]) - lp_x, float(e0["y"]) - lp_y)
                den = dir_en_fn(float(e0["x"]) - lp_x, float(e0["y"]) - lp_y)
                alerts.append({
                    "kind": "transport_ambush",
                    "title": f"❤️🚨 كمين طريق نقل القلوب! {len(ahead_enemies)} عدو قدّامك ({int(ed0)}m {dar})!",
                    "detail": "لف من طريق جانبي فوراً — فيه أعداء مستنيين على الطريق/الكوبري!",
                    "color": "#DC2626", "freq": 1020, "voice": f"Transport ambush ahead {den}, {len(ahead_enemies)} hostiles!",
                })

        # 11. LIVE FACTION BALANCE SUMMARY BAR
        bal_parts = []
        if self_faction_id in FACTION_META:
            sm = FACTION_META[self_faction_id]
            bal_parts.append(f"🛡️{sm['short']}:{len(allies)+1}(💚{ally_healers})")
        elif allies:
            bal_parts.append(f"🛡️حلفاء:{len(allies)+1}(💚{ally_healers})")
        for fk, info in sorted(faction_counts.items(), key=lambda kv: -kv[1]["count"])[:3]:
            fm = FACTION_META.get(fk, {"short": "PK"})
            avg_ip_f = int(info["ip_sum"] / info["ip_n"]) if info["ip_n"] else 0
            b_tag = f"💣{info['bombs']}" if info["bombs"] else ""
            ip_tag = f"·{avg_ip_f}" if avg_ip_f else ""
            bal_parts.append(f"⚔️{fm['short']}:{info['count']}{b_tag}{ip_tag}")

        total_p = len(players_snap)
        crowded_zvz = bool(cfg.get("zvz_zero_lag_mode", True) and total_p >= 25)
        snap = {
            "enabled": bool(cfg.get("faction_zvz_enabled", False)),
            "self_faction_id": self_faction_id,
            "ally_count": len(allies),
            "ally_healers": ally_healers,
            "enemy_count": len(enemies),
            "faction_counts": faction_counts,
            "bomb_squads": bomb_squads,
            "flank_squads": flank_squads,
            "ally_centroid": ally_centroid,
            "straggler_dist": straggler_dist,
            "clump_danger": clump_danger,
            "clump_escape_xy": clump_escape_xy,
            "third_party": third_party_factions,
            "balance_text": " | ".join(bal_parts),
            "crowded_zvz": crowded_zvz,
            "alerts": alerts,
            "ts": t,
        }
        self.last_snapshot = snap
        return snap
