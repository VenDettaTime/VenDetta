"""
Sovereign Radar v13.0 ALBION MIRROR — Smart Solo Zone Advisor
Analyzes all 353+ real Albion Open-World zones from zones.json (Biome, Tier, PvP Type, Outlands Quality Q1-Q6),
Europe Server Peak/Off-Peak UTC clock, Player IP, Personal Hotspots, Session Profit, and Ambush History
to recommend the #1 optimal solo zone to visit RIGHT NOW.
"""

import datetime
import re
import time


BIOME_META = {
    "ST": {"ar": "الصحراء (Steppe)", "city": "Bridgewatch", "primary": "hide", "res_ar": "جلود + فايبر + أور"},
    "SW": {"ar": "المستنقع (Swamp)", "city": "Thetford", "primary": "fiber", "res_ar": "فايبر + جلود + خشب"},
    "MN": {"ar": "الجبال (Mountain)", "city": "Fort Sterling", "primary": "ore", "res_ar": "معادن + حجر + فايبر"},
    "FR": {"ar": "الغابة (Forest)", "city": "Lymhurst", "primary": "log", "res_ar": "خشب + جلود + حجر"},
    "HL": {"ar": "الهضاب (Highland)", "city": "Martlock", "primary": "rock", "res_ar": "حجر + معادن + خشب"},
}

GOAL_OPTIONS = [
    ("zero_spec_hero", "🦸‍♂️ بداية من 0 سبيك (تطليع صاروخي + أمان)"),
    ("fame_fast", "⚡ أسرع فيم سولوا (تطليع الأكونت بسرعة)"),
    ("gather_hide", "🦌 تجميع جلود (Hide)"),
    ("gather_fiber", "🌿 تجميع ألياف (Fiber)"),
    ("gather_ore", "⛏️ تجميع معادن (Ore)"),
    ("gather_log", "🪵 تجميع خشب (Wood)"),
    ("gather_rock", "🪨 تجميع صخور (Rock)"),
    ("mists_silver", "🌫️ سيلفر وميستات (Outlands / Red)"),
    ("safe_solo", "🛡️ أمان تام بدون خسارة جير (Yellow Zone)"),
]

CITY_OPTIONS = [
    ("ALL", "🌍 كل البوابات والمدن"),
    ("Bridgewatch", "🏜️ Bridgewatch (صحراء)"),
    ("Martlock", "⛰️ Martlock (هضاب)"),
    ("Lymhurst", "🌲 Lymhurst (غابة)"),
    ("Fort Sterling", "❄️ Fort Sterling (جبال)"),
    ("Thetford", "🌿 Thetford (مستنقع)"),
]


def get_europe_clock_status() -> tuple[str, bool, int]:
    """Returns (Arabic status label, is_off_peak, current_utc_hour) for Albion Europe Server."""
    utc_hour = datetime.datetime.now(datetime.timezone.utc).hour
    # Europe Peak: 16:00–22:59 UTC (18:00–00:59 Cairo) | Off-Peak: 01:00–13:59 UTC
    if 1 <= utc_hour <= 13:
        return "🟢 وقت هدوء (Off-Peak) — مثالي للـ Black Zone والـ Q4–Q6", True, utc_hour
    if 16 <= utc_hour <= 22:
        return "🔴 وقت ذروة (Peak Hours) — زحمة جانكرز، يُفضّل Q2–Q3 أو Yellow", False, utc_hour
    return "🟡 نشاط متوسط — توازن ممتاز بين الفيم والأمان", True, utc_hour


class SmartSoloZoneAdvisor:
    """Ranks all real Albion zones to tell the solo player the exact best zone to go RIGHT NOW."""

    def __init__(self, db, hotspots):
        self.db = db
        self.hotspots = hotspots
        self._parsed_zones = []
        self._last_zone_count = -1
        self.rebuild_index()

    def rebuild_index(self):
        zones = self.db.zones or {}
        if len(zones) == self._last_zone_count and self._parsed_zones:
            return
        parsed = []
        for zid, z in zones.items():
            zt = str(z.get("type", ""))
            if "OPENPVP" not in zt:
                continue
            fn = str(z.get("file", ""))
            pvp = str(z.get("pvpType", "black")).lower()
            tier = int(z.get("tier") or 5)
            name = str(z.get("name") or zid)

            mb = re.search(r"_(ST|FR|SW|MN|HL)_", fn)
            biome = mb.group(1) if mb else "FR"
            binfo = BIOME_META.get(biome, BIOME_META["FR"])

            mq = re.search(r"_Q([1-6])", fn)
            quality = int(mq.group(1)) if mq else (0 if pvp != "black" else 1)

            parsed.append({
                "id": str(zid),
                "name": name,
                "pvp": pvp,
                "tier": tier,
                "biome": biome,
                "biome_ar": binfo["ar"],
                "city": binfo["city"],
                "primary_res": binfo["primary"],
                "res_ar": binfo["res_ar"],
                "quality": quality,
            })
        self._parsed_zones = parsed
        self._last_zone_count = len(zones)

    def recommend(self, goal: str = "fame_fast", my_ip: int = 1150,
                  city_filter: str = "ALL", current_zone_id: str = "",
                  zone_stats: dict | None = None, top_n: int = 6) -> tuple[str, list[dict]]:
        self.rebuild_index()
        clock_txt, is_off_peak, _ = get_europe_clock_status()
        zone_stats = zone_stats or {}
        now = time.time()

        # Ideal Tier band based on player's current IP for fast solo clear speed
        if my_ip < 1000:
            ideal_t_min, ideal_t_max = 5, 6
        elif my_ip < 1200:
            ideal_t_min, ideal_t_max = 5, 7
        else:
            ideal_t_min, ideal_t_max = 6, 8

        scored = []
        for z in self._parsed_zones:
            if city_filter != "ALL" and z["city"] != city_filter:
                continue

            pvp = z["pvp"]
            tier = z["tier"]
            q = z["quality"]

            # Hard goal filters
            if goal == "safe_solo" and pvp != "yellow":
                continue
            if goal == "fame_fast" and pvp == "safe":
                continue

            score = 50.0
            reasons = []

            # 1. Goal-specific scoring
            if goal == "zero_spec_hero":
                # Tailored for 0-Spec Starter (800-1000 IP, T4.1 gear): Quiet T5-T6 Black Zones (Q1-Q3), Swamp/Highland/Steppe!
                if pvp == "black":
                    score += 34.0
                    if tier in (5, 6):
                        score += 26.0
                        reasons.append(f"مثالية لـ 0 Spec (T{tier} مسح سريع)")
                    elif tier == 7:
                        score -= 8.0
                    else:
                        score -= 20.0
                    if q in (1, 2, 3):
                        score += 14.0
                        reasons.append(f"جودة Q{q} هادية بعيد عن زحمة الجيلدات")
                    else:
                        score -= 12.0
                    if z["city"] in ("Thetford", "Martlock"):
                        score += 8.0
                elif pvp == "red":
                    score += 16.0
                    reasons.append("Red Zone (عدّاد أعداء ظاهر)")
                elif pvp == "yellow":
                    score += 8.0
            elif goal == "fame_fast":
                if pvp == "black":
                    score += 36.0
                    score += q * (6.5 if is_off_peak else 3.0)
                    if is_off_peak and q >= 4:
                        reasons.append(f"جودة عالية Q{q} في وقت هدوء")
                    elif not is_off_peak and q in (2, 3):
                        score += 10.0
                        reasons.append(f"Q{q} هادية نسبياً في الذروة")
                    elif not is_off_peak and q >= 5:
                        score -= 14.0
                elif pvp == "red":
                    score += 14.0
                    reasons.append("Red Zone (عدّاد أعداء ظاهر)")
                else:
                    score += 4.0

                if ideal_t_min <= tier <= ideal_t_max:
                    score += 22.0
                    reasons.append(f"مناسبة للـ IP بتاعك ({my_ip})")
                elif tier > ideal_t_max:
                    score -= (tier - ideal_t_max) * 14.0
                else:
                    score -= (ideal_t_min - tier) * 8.0

            elif goal.startswith("gather_"):
                want_res = goal.replace("gather_", "")
                if z["primary_res"] == want_res:
                    score += 48.0
                    reasons.append(f"مورد أساسي ({z['biome_ar']})")
                else:
                    score -= 22.0
                if pvp == "black":
                    score += 22.0 + q * (5.0 if is_off_peak else 2.0)
                elif pvp == "yellow":
                    score += 16.0
                    reasons.append("أمان عالي للتجميع")
                elif pvp == "red":
                    score += 12.0
                if tier >= 6:
                    score += (tier - 5) * 8.0
                    reasons.append(f"موارد T{tier} ومطوّرة")

            elif goal == "mists_silver":
                if pvp == "black":
                    score += 32.0 + q * 5.5
                    reasons.append(f"بوابات Mist نادرة (Q{q})")
                elif pvp == "red":
                    score += 22.0
                    reasons.append("ماب Red Zone للميستات والصناديق")
                if 6 <= tier <= 7:
                    score += 15.0

            elif goal == "safe_solo":
                score += tier * 10.0
                reasons.append(f"Yellow Zone T{tier} بدون خسارة جير")

            # 2. Personal Hotspots Bonus (zones where YOU found rich nodes!)
            hspots = self.hotspots.get_zone_hotspots(z["id"])
            if hspots:
                rich = sum(1 for s in hspots if s.get("best_ench", 0) >= 2 or s.get("best_tier", 0) >= 7)
                score += min(28.0, len(hspots) * 1.5 + rich * 4.0)
                reasons.append(f"عندك {len(hspots)} Hotspot مسجلين")

            # 3. Personal Session Profit Bonus
            zs = zone_stats.get(z["name"])
            if zs and (zs.get("silver", 0) > 0 or zs.get("fame", 0) > 0):
                score += min(25.0, (zs.get("silver", 0) / 30000.0) + (zs.get("fame", 0) / 40000.0))
                reasons.append("حققت فيها أعلى عائد اليوم")

            # 4. Ambush Risk Penalty (from ambush_db.json)
            ambushes = self.hotspots.get_zone_ambushes(z["id"])
            recent_amb = sum(1 for a in ambushes if (now - a.get("ts", 0)) < 7200)
            total_hits = sum(a.get("hits", 1) for a in ambushes)
            if recent_amb > 0:
                score -= min(45.0, recent_amb * 16.0)
                risk_lbl = f"🔴 خطر ({recent_amb} كمين حديث)"
            elif total_hits >= 3:
                score -= min(20.0, total_hits * 3.0)
                risk_lbl = f"🟠 حذر ({total_hits} سجل كمين)"
            else:
                risk_lbl = "🟢 هادية (0 كمائن مسجلة)"

            # Slight penalty for staying in exact same zone if user asks where to go next
            if current_zone_id and z["id"] == str(current_zone_id):
                score -= 3.0

            pvp_ar = {"black": "Black Zone", "red": "Red Zone", "yellow": "Yellow Zone"}.get(pvp, pvp)
            q_tag = f" • Q{q}" if q > 0 else ""
            scored.append({
                "id": z["id"],
                "name": z["name"],
                "tier": tier,
                "pvp": pvp,
                "pvp_label": f"T{tier} {pvp_ar}{q_tag}",
                "city": z["city"],
                "biome_ar": z["biome_ar"],
                "res_ar": z["res_ar"],
                "risk_lbl": risk_lbl,
                "score": round(score, 1),
                "reason": " • ".join(reasons[:3]) if reasons else f"{z['biome_ar']} • {z['res_ar']}",
            })

        scored.sort(key=lambda item: (item["score"], item["tier"]), reverse=True)
        return clock_txt, scored[:top_n]
