"""
VenDetta v27.0 — Self-Evolving Autonomous AI Progression Brain
Continuously monitors your real wealth, IP, Fame/hr, Silver/hr, Mists/Open-World performance,
and deaths — persisting learned intelligence in `ai_brain_memory.json` so it gets SMARTER
every session and guides you step-by-step from 0 Silver / 0 Spec all the way to Premium & 100 Spec!
"""

import json
import threading
import time
from pathlib import Path


# 8 Concrete Progression Milestones (every time Silver crosses a tier, AI auto-evolves your plan!)
WEALTH_MILESTONES = [
    {
        "id": 0, "min_s": 0, "target_s": 25_000,
        "name": "المرحلة 1: الانطلاق من الصفر (0 → 25K)",
        "kit": "اللبس اللي عليك حالياً (0 تكلفة!)",
        "focus": "Yellow/Blue Zone + Albion Journal (J) + Faction Flag",
        "steps": [
            "افتح حرف (J) واستلم جوائز Albion Journal المجانية فوراً (بتديك سيلفر وكتب Fame!).",
            "فعّل Faction Flag من المدينة واطلع Yellow Zone اقتل وحوش مطوّرة واجمع موارد .1/.2 بأمان 100%.",
            "أول ما توصل 25K سيلفر: AI هينقلك للمرحلة 2 (طقم T4.0 اقتصادي بـ 22K!).",
        ],
    },
    {
        "id": 1, "min_s": 25_000, "target_s": 100_000,
        "name": "المرحلة 2: بناء رأس المال السريع (25K → 100K)",
        "kit": "Battleaxe + Torch T4.0 Flat (~22K بس!)",
        "focus": "Non-Lethal Mists (من Yellow Zone) + وحوش مطوّرة",
        "steps": [
            "هات طقم Battleaxe T4.0 Flat بـ ~22K بس (مفيش مخاطرة بفلوسك!).",
            "ادخل أي بوابة Mist من Yellow Zone (Non-Lethal — مفيش خسارة لبس) وامسح الكامبات والـ Abbey.",
            "احتفظ بـ 100% من الـ Learning Points (LP) — اوعى تصرفها على القتال، سيبها لأدوات التجميع!",
        ],
    },
    {
        "id": 2, "min_s": 100_000, "target_s": 300_000,
        "name": "المرحلة 3: بوابة الـ Black Zone السريعة (100K → 300K)",
        "kit": "Battleaxe / Dual Swords T4.1 (~60K — معاك احتياطي!)",
        "focus": "S.A.F.E. Portal أو Black Zone T5/T6 هادية (Q1–Q3)",
        "steps": [
            "البس طقم T4.1 (~60K) واضغط [F6 فيم فقط] وادخل من S.A.F.E. Portal لماب BZ هادية.",
            "قنّص الوحوش المطوّرة (⚡S) وبوابات Knightfall Abbey — أول 5 وحوش يرجّعولك تمن الطقم كاش!",
            "قاعدة الـ 3×: أول ما الشنطة تعدّي 180K–240K ارجع بوابة S.A.F.E. أو اعمل Recall (R) وثبّت المكسب.",
        ],
    },
    {
        "id": 3, "min_s": 300_000, "target_s": 1_000_000,
        "name": "المرحلة 4: مضاعفة الفيم وأول مليون (300K → 1M)",
        "kit": "T4.1/T5.1 (~80K) + أدوات تجميع T4/T5 + Pork Pie + Journals",
        "focus": "Lethal Mists + Knightfall Abbey + موارد .2/.3",
        "steps": [
            "اشترِ 3 أطقم T4.1 احتياطي في البنك عشان لو متّ ترجع تلعب في 10 ثواني من غير زعل.",
            "خش أي Rare / Epic / Legendary Mist تظهر على الرادار وركز على الـ Knightfall Abbey (مئات الألوف في 15 دقيقة!).",
            "كل ما أداة تجميع توصل 20% افتح التير اللي بعده بـ LP فوراً (يختصرلك شهور!).",
        ],
    },
    {
        "id": 4, "min_s": 1_000_000, "target_s": 3_000_000,
        "name": "المرحلة 5: عصر المليونير وبناء الاقتصاد (1M → 3M)",
        "kit": "T5.1 / T4.2 (~150K) + Bloodletter T4 للتجميع",
        "focus": "BZ T6/T7 + Lethal Mists + تكرير (Refining) في المدن",
        "steps": [
            "افتح الماركت في Martlock أو Lymhurst وVenDetta هيلقط الأسعار الحية ويطلعلك صفقات التكرير الرابحة.",
            "بدّل بين [F6 فيم] للوصول لـ 100 Spec في سلاحك الأساسي و[F7 فلوس] لقنص .2–.4 والصناديق.",
            "ابدأ بيع لوت الدنجنات والـ Abbey في Caerleon Black Market وقت هدوء أوروبا (مكسب +25% زيادة!).",
        ],
    },
    {
        "id": 5, "min_s": 3_000_000, "target_s": 10_000_000,
        "name": "المرحلة 6: سوبر هيرو 100 Spec (3M → 10M)",
        "kit": "T6.1 (~320K) — Carving / Battleaxe / Bow / Bloodletter",
        "focus": "Lethal Mists + Abbey + T6/T7 Gathering + Refining",
        "steps": [
            "اطلع فيمك لـ 100/100 في سلاحك وطقمك عشان تضرب أضعف وأسرع في أي قتال 1v1.",
            "استغل الـ 10,000 Focus (لو بريميم) أو بونص المدن (+36.7% RRR) لمضاعفة فلوسك كل يوم.",
            "اصطد الصيدات اللي الـ IP بتاعها أقل منك (-150 IP) لما الرادار يعلّمك عليهم 🎯.",
        ],
    },
    {
        "id": 6, "min_s": 10_000_000, "target_s": 35_000_000,
        "name": "المرحلة 7: الطريق السريع للبريميم (10M → Premium)",
        "kit": "T6.1–T7 + Gathering T7/T8 + Market Flipping",
        "focus": "جمع تمن الـ 3,750 Gold (Premium الحي) بدون توقف",
        "steps": [
            "خصّص 30% من رأس مالك لـ Refining/Flipping في الماركت عشان السيلفر يزيد وأنت نايم.",
            "ركّز في اللعب على Rare/Epic/Legendary Mists + T7/T8 Gathering + Abbey (أعلى Silver/hr).",
            "تابع عدّاد الـ Premium الحي على الجنب — أول ما تشتري Premium ارباحك وموارذك هتزيد +50% فوراً!",
        ],
    },
    {
        "id": 7, "min_s": 35_000_000, "target_s": 100_000_000,
        "name": "المرحلة 8: إمبراطور ألبيون (Premium & 100M+)",
        "kit": "أطقم Pro Meta (T7–T8.1) + تجديد Premium ذاتي شهرياً",
        "focus": "High-End Mists + PvP + الاقتصاد الذاتي",
        "steps": [
            "فعّل Auto-Respec لتطليع أي شجرة سلاح تانية في أيام معدودة بدل شهور.",
            "جدّد البريميم كل شهر من أرباح الـ Focus Refining في 15 دقيقة يومياً.",
            "العب للمتعة والـ PvP والـ Abbey واصطد الـ Juicy Loot براحتك!",
        ],
    },
]


class SelfEvolvingAIBrain:
    """Persistent, self-learning progression & tactical intelligence engine."""

    def __init__(self, base_dir: Path):
        self.mem_file = Path(base_dir) / "ai_brain_memory.json"
        self.lock = threading.RLock()
        self.memory = self._load()
        self._last_save_ts = time.time()
        self._last_milestone_id = -1

    def _default_memory(self) -> dict:
        return {
            "version": 1,
            "zones": {},        # zone_name -> {sec, silver, fame, deaths, gankers, visits, pvp, tier}
            "activities": {},   # "mists"|"abbey"|"bz"|"yz"|"rz" -> {sec, silver, fame}
            "milestones_unlocked": [],
            "peak_silver": 0,
            "peak_ip": 0,
            "sessions": 0,
        }

    def _load(self) -> dict:
        if self.mem_file.exists():
            try:
                d = json.loads(self.mem_file.read_text(encoding="utf-8"))
                if isinstance(d, dict) and "zones" in d:
                    return d
            except Exception:
                pass
        return self._default_memory()

    def save(self, force: bool = False):
        now = time.time()
        if not force and (now - self._last_save_ts) < 25.0:
            return
        self._last_save_ts = now
        try:
            with self.lock:
                data = json.dumps(self.memory, indent=2, ensure_ascii=False)
            tmp = self.mem_file.with_suffix(".tmp")
            tmp.write_text(data, encoding="utf-8")
            tmp.replace(self.mem_file)
        except Exception:
            pass

    def record_sample(self, *, zone_name: str, zone_pvp: str, zone_tier: int, is_mist: bool, is_abbey: bool,
                      dt_sec: float, delta_silver: int, delta_fame: int, gankers_seen: int = 0, died: bool = False,
                      cur_silver: int = 0, cur_ip: int = 0):
        """Continuously feeds real gameplay outcomes back into the AI so it learns YOUR best spots!"""
        if dt_sec <= 0 or dt_sec > 30:
            return
        with self.lock:
            if cur_silver > self.memory.get("peak_silver", 0):
                self.memory["peak_silver"] = int(cur_silver)
            if cur_ip > self.memory.get("peak_ip", 0):
                self.memory["peak_ip"] = int(cur_ip)
            if zone_name:
                z = self.memory["zones"].setdefault(
                    zone_name, {"sec": 0.0, "silver": 0, "fame": 0, "deaths": 0, "gankers": 0, "pvp": zone_pvp, "tier": zone_tier}
                )
                z["sec"] += dt_sec
                z["silver"] += max(0, int(delta_silver))
                z["fame"] += max(0, int(delta_fame))
                if gankers_seen > 0:
                    z["gankers"] += int(gankers_seen)
                if died:
                    z["deaths"] += 1
                z["pvp"] = zone_pvp
                if zone_tier > 0:
                    z["tier"] = zone_tier

            act_key = "abbey" if is_abbey else ("mists" if is_mist else ("bz" if zone_pvp == "black" else ("rz" if zone_pvp == "red" else "yz")))
            a = self.memory["activities"].setdefault(act_key, {"sec": 0.0, "silver": 0, "fame": 0})
            a["sec"] += dt_sec
            a["silver"] += max(0, int(delta_silver))
            a["fame"] += max(0, int(delta_fame))
        self.save(force=False)

    def get_current_milestone(self, silver: int, premium_price: int = 35_000_000) -> tuple[dict, float, bool]:
        """Returns (milestone_dict, progress_pct_0_100, just_leveled_up)."""
        s = max(0, int(silver))
        chosen = WEALTH_MILESTONES[0]
        for ms in WEALTH_MILESTONES:
            tgt = premium_price if ms["id"] == 6 else ms["target_s"]
            min_s = premium_price if ms["id"] == 7 else ms["min_s"]
            if s >= min_s:
                chosen = dict(ms)
                chosen["min_s"] = min_s
                chosen["target_s"] = max(min_s + 1, tgt)

        span = max(1, chosen["target_s"] - chosen["min_s"])
        pct = max(0.0, min(100.0, ((s - chosen["min_s"]) / span) * 100.0))

        leveled_up = False
        if self._last_milestone_id >= 0 and chosen["id"] > self._last_milestone_id:
            leveled_up = True
            with self.lock:
                if chosen["id"] not in self.memory["milestones_unlocked"]:
                    self.memory["milestones_unlocked"].append(chosen["id"])
            self.save(force=True)
        self._last_milestone_id = chosen["id"]
        return (chosen, round(pct, 1), leveled_up)

    def get_personal_learned_insights(self) -> str:
        """Summarizes what the AI has personally learned from YOUR past gameplay sessions."""
        with self.lock:
            zones = dict(self.memory.get("zones") or {})
            acts = dict(self.memory.get("activities") or {})

        best_fame_z = None
        best_sil_z = None
        for zn, d in zones.items():
            if d.get("sec", 0) >= 60:
                f_hr = int((d["fame"] / d["sec"]) * 3600)
                s_hr = int((d["silver"] / d["sec"]) * 3600)
                if f_hr > 0 and (best_fame_z is None or f_hr > best_fame_z[1]):
                    best_fame_z = (zn, f_hr)
                if s_hr > 0 and (best_sil_z is None or s_hr > best_sil_z[1]):
                    best_sil_z = (zn, s_hr)

        act_names = {"abbey": "Knightfall Abbey", "mists": "Mists", "bz": "Black Zone", "rz": "Red Zone", "yz": "Yellow Zone"}
        best_act = None
        for ak, ad in acts.items():
            if ad.get("sec", 0) >= 60:
                score = ((ad["silver"] + ad["fame"]) / ad["sec"]) * 3600
                if score > 0 and (best_act is None or score > best_act[1]):
                    best_act = (act_names.get(ak, ak), int(score))

        parts = []
        if best_fame_z:
            parts.append(f"🔥 أعلى ماب فيم ليك: {best_fame_z[0]} ({best_fame_z[1]//1000:,}K/hr)")
        if best_sil_z:
            parts.append(f"💰 أعلى ماب فلوس ليك: {best_sil_z[0]} ({best_sil_z[1]//1000:,}K/hr)")
        if best_act:
            parts.append(f"🏆 أنجح نشاط لأكونتك: {best_act[0]}")
        if not parts:
            return "🧠 ذاكرة الذكاء الاصطناعي جاهزة — كل دقيقة لعب بتتعلّم أحسن ماب ونشاط مخصوص لأكونتك وتطوّر النصايح أوتوماتيك!"
        return "🧠 تعلّم الـ AI من لعبك: " + "  •  ".join(parts)


    @staticmethod
    def evaluate_player_threat(pl: dict, my_ip: int, total_hostiles_nearby: int = 1, zone_pvp: str = "black") -> dict:
        """Billion-IQ Combat/Escape Verdict Engine for ANY nearby player:
        Analyzes weapon archetype, IP diff vs YOUR real IP, crowd count (1vX), and mount state."""
        v = str(pl.get("verdict") or "neutral")
        juicy = bool(pl.get("juicy_loot", False))
        their_ip = int(pl.get("ip") or 0)
        w_up = str(pl.get("weapon") or "").upper()
        diff = (their_ip - my_ip) if (their_ip > 0 and my_ip > 150) else 0

        if zone_pvp == "safe":
            return {"action": "🔵 آمن (مدينة/أزرق)", "color": "#60A5FA", "risk": 0}
        if v == "gatherer":
            if juicy and zone_pvp in ("red", "black") and total_hostiles_nearby <= 1 and (their_ip == 0 or diff <= 80):
                return {"action": "💰 جازرر تقيل — تقدر تصيده!", "color": "#FACC15", "risk": 25}
            return {"action": "⛏️ جازرر مسالم — كمّل فارم", "color": "#38BDF8", "risk": 5}

        # Crowd 1vX automatic protection (NEVER fight outnumbered!)
        if total_hostiles_nearby >= 2 and zone_pvp in ("red", "black"):
            return {"action": f"🚨 اهرب فوراً! حشد ({total_hostiles_nearby} أعداء)", "color": "#EF4444", "risk": 98}

        is_gank_wep = any(k in w_up for k in ("BEARPAW", "DOUBLEBLADED", "CLAW", "BLOODLETTER", "CURSED", "DEATHGIVER", "PROWL"))
        if v == "ganker" or (their_ip > 0 and my_ip > 150 and diff >= 120):
            if diff >= 120:
                return {"action": f"🚨 اهرب! أعلى منك (+{diff} IP)", "color": "#EF4444", "risk": 92}
            if is_gank_wep:
                return {"action": "🚨 بيلد Gank — اركب وابعد!", "color": "#EF4444", "risk": 88}
            return {"action": "⚠️ خصم خطير — خليك على الماونت", "color": "#F97316", "risk": 75}

        if their_ip > 0 and my_ip > 150 and diff <= -120 and zone_pvp in ("red", "black"):
            return {"action": f"🎯 صيدة سهلة! ({diff} IP عنك)", "color": "#22C55E", "risk": 20}

        if juicy and zone_pvp in ("red", "black") and abs(diff) <= 80:
            return {"action": "💰 لوت تقيل — قتال متكافئ!", "color": "#FACC15", "risk": 50}

        return {"action": "👀 راقبه — جاهز تركب الماونت", "color": "#FDE047", "risk": 45}

    @staticmethod
    def compute_efficiency_report(
        *,
        fame_per_hr: int,
        silver_per_hr: int,
        bag_value: int,
        own_ip: int,
        zone_elapsed_sec: float,
        trip_fame: int,
        trip_silver: int,
        zone_pvp: str,
        crowd_count: int,
        mists_nearby: int,
    ) -> dict:
        """Computes live Billion-IQ Efficiency Grade (S+ to C) + Time-Warp Directive."""
        kit_cost = 25_000 if own_ip < 820 else (65_000 if own_ip < 1020 else (160_000 if own_ip < 1200 else 360_000))
        risk_x = round(bag_value / max(1, kit_cost), 1)
        combined = fame_per_hr + silver_per_hr * 1.2

        if combined >= 1_400_000:
            grade, g_col = "S+", "#FACC15"
        elif combined >= 800_000:
            grade, g_col = "S", "#4ADE80"
        elif combined >= 400_000:
            grade, g_col = "A", "#38BDF8"
        elif combined >= 150_000:
            grade, g_col = "B", "#F59E0B"
        else:
            grade, g_col = "C", "#94A3B8"

        if crowd_count >= 3 and zone_pvp in ("red", "black"):
            move_now = f"🚨 الماب زحمة ({crowd_count} لاعبين حولك) — اهرب من الاتجاه المعاكس أو خش Mist فوراً!"
        elif zone_pvp in ("red", "black") and risk_x >= 3.5 and bag_value >= 180_000:
            move_now = f"💰 شنطتك {risk_x}× تمن طقمك — اعمل Recall (R) أو S.A.F.E. دلوقتي وثبّت أرباحك!"
        elif mists_nearby > 0 and zone_pvp in ("yellow", "black") and combined < 350_000:
            move_now = f"🌫️ فيه {mists_nearby} بوابة Mist قريبة — ادخلها تضاعف الفيم والفلوس وتبعد عن الزحمة!"
        elif zone_elapsed_sec >= 95 and trip_fame < 15_000 and trip_silver < 15_000 and zone_pvp != "safe":
            move_now = "⏳ وقت ضايع! الماب دي بطيئة — انقل للماب #1 المقترحة أو ادخل أول Mist/Solo Dungeon!"
        elif grade in ("S+", "S"):
            move_now = f"🔥 سرعة خرافية (تقييم {grade})! كمّل بنفس الرتم — أنت بتختصر أسابيع دلوقتي!"
        else:
            move_now = "⚡ ركّز على الوحوش المطوّرة (.1–.4) وموارد .1–.4 والـ Abbey لرفع تقييمك لـ S+!"

        return {
            "grade": grade,
            "color": g_col,
            "risk_x": risk_x,
            "line": f"🧠 كفاءة الـ AI: [{grade}]  •  ⚡ {fame_per_hr//1000:,}K Fame/hr  •  💰 {silver_per_hr//1000:,}K Silver/hr  •  🎒 مخاطرة الشنطة: {risk_x}×",
            "move_now": move_now,
        }
