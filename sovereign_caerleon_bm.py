"""
VenDetta v61.7 — Albion Profit Nexus × Caerleon Black Market Pro Engine (`sovereign_caerleon_bm.py`)
Combines live Albion Europe market scanning with VenDetta's Red-Zone Escort Radar:
  1) Scans 58 high-velocity Black Market items (T4.0..T6.2) across all 5 Royal Cities -> Caerleon Black Market.
  2) Separates INSTANT CASH deals (active Black Market Buy Orders) from Sell Orders, after exact 8% (no-Premium) or 4% tax.
  3) Multi-Item Cargo Bundler (`build_cargo_bundle`): builds an optimal diversified shopping list from ONE Royal City
     fitting both your exact Silver budget and your Mount's safe carry weight (kg).
  4) Dynamic Transport Survival Gear & Mount Advisor + verified 2-Red-Zone Royal -> Caerleon routes!
"""

import json
import threading
import time
import urllib.request
from datetime import datetime, timezone

EUROPE_PRICES_URL = (
    "https://europe.albion-online-data.com/api/v2/stats/prices/{items}"
    "?locations=Martlock,Lymhurst,Bridgewatch,Thetford,Fort%20Sterling,Black%20Market&qualities=1,2"
)

# Mount capacity profiles (conservative safe carry weight leaving room for gear/potions!)
TRANSPORT_MOUNTS: list[tuple[str, str, float, str]] = [
    ("armored_t5", "🐎 T5/T6 Armored Horse (أسرع وأأمن — 180kg)", 180.0, "ممتاز للطلعات السريعة (200K–1M) — صعب جداً ينزّلوك منه ولا يجذب طمع!"),
    ("stag_t5",    "🦌 T4/T5 Stag / Moose (توازن سرعة ووزن — 320kg)", 320.0, "سرعة عالية مع وزن كويس (500K–2M) — خليك بـ Miner Workboots + Iron Will."),
    ("boar_t5",    "🐗 T5 Saddled Wild Boar (وزن حتى لو نزلّوك — 460kg)", 460.0, "أأمن اختيار للملايين (1M–4M) لأن وزنه شغال Passive حتى لو اتنزّلت من الماونت!"),
    ("bear_t6",    "🐻 T6 Grizzly Bear (دبابة ريد زون — 1,100kg)", 1100.0, "للمبالغ الكبيرة (2M–8M) — درع ضخم ومناعة ضد الجانكرز الفرديين، فقط تجنّب العصابات (>5 PK)."),
    ("ox_t8",      "🐂 T8 Transport Ox (وقت الـ Bandit فقط! — 2,400kg)", 2400.0, "⚠️ تحذير: لا تركب الثور في الريد زون غير وقت Bandit Assault أو مع حماية — لو اتنزّلت هتبقى Overweight!"),
]

# 58 High-velocity, fast-selling Black Market items (T4.0..T6.2 non-artifact gear)
# Tuple: (item_id, display_name, weight_kg)
BM_CANDIDATE_ITEMS: list[tuple[str, str, float]] = [
    ("T4_BAG", "Adept's Bag (T4.0)", 3.2),
    ("T4_BAG@1", "Adept's Bag (T4.1)", 3.2),
    ("T4_BAG@2", "Adept's Bag (T4.2)", 3.2),
    ("T5_BAG", "Expert's Bag (T5.0)", 4.4),
    ("T5_BAG@1", "Expert's Bag (T5.1)", 4.4),
    ("T6_BAG", "Master's Bag (T6.0)", 5.8),
    ("T4_CAPE", "Adept's Cape (T4.0)", 2.2),
    ("T4_CAPE@1", "Adept's Cape (T4.1)", 2.2),
    ("T5_CAPE", "Expert's Cape (T5.0)", 3.0),
    ("T5_CAPE@1", "Expert's Cape (T5.1)", 3.0),
    ("T6_CAPE", "Master's Cape (T6.0)", 4.0),
    ("T4_ARMOR_LEATHER_SET2", "Adept's Mercenary Jacket (T4.0)", 4.5),
    ("T4_ARMOR_LEATHER_SET2@1", "Adept's Mercenary Jacket (T4.1)", 4.5),
    ("T5_ARMOR_LEATHER_SET2", "Expert's Mercenary Jacket (T5.0)", 6.0),
    ("T5_ARMOR_LEATHER_SET2@1", "Expert's Mercenary Jacket (T5.1)", 6.0),
    ("T6_ARMOR_LEATHER_SET2", "Master's Mercenary Jacket (T6.0)", 7.8),
    ("T4_ARMOR_LEATHER_SET3", "Adept's Assassin Jacket (T4.0)", 4.5),
    ("T4_ARMOR_LEATHER_SET3@1", "Adept's Assassin Jacket (T4.1)", 4.5),
    ("T5_ARMOR_LEATHER_SET3", "Expert's Assassin Jacket (T5.0)", 6.0),
    ("T4_ARMOR_CLOTH_SET2", "Adept's Cleric Robe (T4.0)", 3.5),
    ("T4_ARMOR_CLOTH_SET2@1", "Adept's Cleric Robe (T4.1)", 3.5),
    ("T5_ARMOR_CLOTH_SET2", "Expert's Cleric Robe (T5.0)", 4.6),
    ("T5_ARMOR_CLOTH_SET2@1", "Expert's Cleric Robe (T5.1)", 4.6),
    ("T4_ARMOR_PLATE_SET1", "Adept's Soldier Armor (T4.0)", 7.5),
    ("T4_ARMOR_PLATE_SET1@1", "Adept's Soldier Armor (T4.1)", 7.5),
    ("T4_ARMOR_PLATE_SET3", "Adept's Guardian Armor (T4.0)", 7.5),
    ("T4_HEAD_LEATHER_SET2", "Adept's Hunter Hood (T4.0)", 2.2),
    ("T4_HEAD_LEATHER_SET2@1", "Adept's Hunter Hood (T4.1)", 2.2),
    ("T5_HEAD_LEATHER_SET2", "Expert's Hunter Hood (T5.0)", 3.0),
    ("T4_HEAD_CLOTH_SET3", "Adept's Mage Cowl (T4.0)", 1.8),
    ("T4_HEAD_CLOTH_SET3@1", "Adept's Mage Cowl (T4.1)", 1.8),
    ("T4_HEAD_CLOTH_SET1", "Adept's Scholar Cowl (T4.0)", 1.8),
    ("T4_HEAD_PLATE_SET2", "Adept's Guardian Helmet (T4.0)", 3.0),
    ("T4_HEAD_PLATE_SET2@1", "Adept's Guardian Helmet (T4.1)", 3.0),
    ("T5_HEAD_PLATE_SET2", "Expert's Guardian Helmet (T5.0)", 4.0),
    ("T4_SHOES_PLATE_SET1", "Adept's Soldier Boots (T4.0)", 3.0),
    ("T4_SHOES_PLATE_SET1@1", "Adept's Soldier Boots (T4.1)", 3.0),
    ("T5_SHOES_PLATE_SET1", "Expert's Soldier Boots (T5.0)", 4.0),
    ("T4_SHOES_CLOTH_SET1", "Adept's Scholar Sandals (T4.0)", 1.8),
    ("T4_SHOES_CLOTH_SET2", "Adept's Cleric Sandals (T4.0)", 1.8),
    ("T4_SHOES_LEATHER_SET3", "Adept's Assassin Shoes (T4.0)", 2.2),
    ("T4_SHOES_LEATHER_SET3@1", "Adept's Assassin Shoes (T4.1)", 2.2),
    ("T4_MAIN_AXE", "Adept's Battleaxe (T4.0)", 5.2),
    ("T4_MAIN_AXE@1", "Adept's Battleaxe (T4.1)", 5.2),
    ("T5_MAIN_AXE", "Expert's Battleaxe (T5.0)", 6.8),
    ("T4_2H_DUALSWORD", "Adept's Dual Swords (T4.0)", 5.5),
    ("T4_2H_DUALSWORD@1", "Adept's Dual Swords (T4.1)", 5.5),
    ("T5_2H_DUALSWORD", "Expert's Dual Swords (T5.0)", 7.2),
    ("T4_2H_BOW", "Adept's Bow (T4.0)", 4.5),
    ("T4_2H_BOW@1", "Adept's Bow (T4.1)", 4.5),
    ("T4_2H_LONGBOW", "Adept's Longbow (T4.0)", 5.0),
    ("T4_MAIN_FIRESTAFF", "Adept's Fire Staff (T4.0)", 4.0),
    ("T4_MAIN_FIRESTAFF@1", "Adept's Fire Staff (T4.1)", 4.0),
    ("T4_MAIN_NATURESTAFF", "Adept's Nature Staff (T4.0)", 4.0),
    ("T4_MAIN_CURSEDSTAFF", "Adept's Cursed Staff (T4.0)", 4.0),
    ("T4_OFF_TORCH", "Adept's Torch (T4.0)", 1.6),
    ("T4_OFF_TORCH@1", "Adept's Torch (T4.1)", 1.6),
    ("T5_OFF_TORCH", "Expert's Torch (T5.0)", 2.0),
]

ROYAL_CITIES = ("Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling")

CAERLEON_ROUTES: dict[str, dict] = {
    "Lymhurst": {
        "red_count": 2,
        "red_zones": ["Murkweald", "Creag Dhor"],
        "path": "Lymhurst -> Timbertop Wood (Y) -> Murkweald (Red) -> Creag Dhor (Red) -> Caerleon",
        "tip": "أقصر طريق لكرليون! لو لقيت PKs ≥ 4 في Murkweald ارجع بالـ Bubble وادخل من ناحية Thetford.",
    },
    "Martlock": {
        "red_count": 2,
        "red_zones": ["Cairn Camain", "Astolat"],
        "path": "Martlock -> Highbole Glen (Y) -> Cairn Camain (Red) -> Astolat (Red) -> Caerleon",
        "tip": "طريق واسع وسهل الهروب فيه — راقب عدّاد الـ PK في Astolat قبل ما تعدّي لبوابة كيرليون.",
    },
    "Thetford": {
        "red_count": 2,
        "red_zones": ["Slowtree Plain", "Runnel Sink"],
        "path": "Thetford -> Inis Mon (Y) -> Slowtree Plain (Red) -> Runnel Sink (Red) -> Caerleon",
        "tip": "ممتاز وقت الـ Bandit Assault — خليك دايماً بعيد عن النص وامشي على الحواف.",
    },
    "Bridgewatch": {
        "red_count": 2,
        "red_zones": ["Shiftshadow Expanse", "Redlake"],
        "path": "Bridgewatch -> Prospector's Hope (Y) -> Shiftshadow Expanse (Red) -> Redlake (Red) -> Caerleon",
        "tip": "طريق صحراوي مفتوح — سهل تشوف أي كمين بدري على الرادار.",
    },
    "Fort Sterling": {
        "red_count": 2,
        "red_zones": ["Birchcopse", "Slithertail Marsh"],
        "path": "Fort Sterling -> Mase Knoll (Y) -> Birchcopse (Red) -> Slithertail Marsh (Red) -> Caerleon",
        "tip": "طريق هادي نسبياً — لو Slithertail فيها أكتر من 4 PKs استنى 3 دقايق أو لف.",
    },
}


def get_transport_gear_plan(capital: int, mount_key: str = "armored_t5") -> str:
    """Returns exact Red-Zone Caerleon transport survival loadout tailored to budget & mount."""
    m_tip = next((m[3] for m in TRANSPORT_MOUNTS if m[0] == mount_key), TRANSPORT_MOUNTS[0][3])
    if mount_key == "ox_t8":
        boots = "<b>Miner Workboots (Flee)</b> (احتياطي فقط — ركّز على عدم النزول أبداً!)"
    else:
        boots = "<b>Miner Workboots (Flee)</b> + <b>Dual Swords (W: Iron Will تمنع Purge البوت!)</b>"
    tier_rec = "T4.1" if capital < 1_000_000 else "T5.1"
    return (
        f"🛡️ <b>طقم النجاة المثالي للطلعة ({tier_rec}):</b> {boots}  •  "
        f"<b>Guardian Helmet</b> (يشيل Bleed/Poison لتركب فوراً)  •  "
        f"<b>Assassin Jacket</b> (Ambush اختفاء)  •  <b>Fort Sterling Cape</b> (يفك أول Stun)  •  "
        f"<b>T8 Invisibility Potion</b> + <b>Pork Pie</b> (وزن +30%).<br>"
        f"🐎 <b>نصيحة الماونت:</b> {m_tip}"
    )


def _age_hours(iso_s: str) -> float:
    if not iso_s or iso_s.startswith("0001-"):
        return 999.0
    try:
        s = iso_s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0)
    except Exception:
        return 999.0


class CaerleonBMScanner:
    """Albion Profit Nexus × VenDetta Live Europe Caerleon Black Market Scanner & Cargo Bundler."""

    def __init__(self):
        self.lock = threading.RLock()
        self.last_deals: list[dict] = []
        self.last_bundle: dict | None = None
        self.last_scan_ts: float = 0.0
        self.last_error: str = ""
        self.scanning: bool = False

    def scan_live_deals(
        self,
        capital: int = 200_000,
        city_filter: str = "ALL",
        no_premium: bool = True,
        max_weight_kg: float = 180.0,
        instant_only: bool = False,
        live_packet_rows: list[dict] | None = None,
    ) -> tuple[list[dict], str]:
        """Fetches live Europe prices across 58 items (split into 2 clean batches) & returns `(deals, status)`."""
        tax_rate = 0.08 if no_premium else 0.04
        usable_budget = max(25_000, int(capital * 0.90))
        meta_map = {it[0]: (it[1], it[2]) for it in BM_CANDIDATE_ITEMS}

        # Split into 2 URL chunks (~29 items each) so query string stays short and fast (<1.2s)
        all_rows: list[dict] = []
        chunks = [BM_CANDIDATE_ITEMS[:30], BM_CANDIDATE_ITEMS[30:]]
        last_exc = None
        for ch in chunks:
            if not ch:
                continue
            ids_str = ",".join(it[0] for it in ch)
            url = EUROPE_PRICES_URL.format(items=ids_str)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "VenDetta-ProfitNexus/61.7"})
                with urllib.request.urlopen(req, timeout=8.5) as resp:
                    part = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if isinstance(part, list):
                        all_rows.extend(part)
            except Exception as exc:
                last_exc = exc

        # v62.0 LIVE PACKET OVERLAY: Merge 0-second sniffed market packets directly on top of Europe API!
        live_pkt_used = 0
        if live_packet_rows:
            all_rows.extend(live_packet_rows)
            live_pkt_used = len(live_packet_rows)

        if not all_rows:
            err = f"تعذّر الاتصال بسيرفر أسعار أوروبا: {type(last_exc).__name__ if last_exc else 'NoData'}"
            with self.lock:
                self.last_error = err
            return ([], err)

        royal_buy: dict[str, list[tuple[str, int, float]]] = {}
        bm_instant: dict[str, tuple[int, float]] = {}
        bm_order: dict[str, tuple[int, float]] = {}

        for r in all_rows:
            if not isinstance(r, dict):
                continue
            iid = str(r.get("item_id") or "")
            city = str(r.get("city") or "")
            if iid not in meta_map:
                continue
            if city == "Black Market":
                bp = int(r.get("buy_price_max") or 0)
                bage = _age_hours(str(r.get("buy_price_max_date") or ""))
                if bp > 0 and bage <= 24.0:
                    cur = bm_instant.get(iid)
                    if cur is None or bp > cur[0]:
                        bm_instant[iid] = (bp, bage)
                sp = int(r.get("sell_price_min") or 0)
                sage = _age_hours(str(r.get("sell_price_min_date") or ""))
                if sp > 0 and sage <= 24.0:
                    cur_s = bm_order.get(iid)
                    if cur_s is None or sp > cur_s[0]:
                        bm_order[iid] = (sp, sage)
            elif city in ROYAL_CITIES:
                if city_filter != "ALL" and city != city_filter:
                    continue
                sp = int(r.get("sell_price_min") or 0)
                age = _age_hours(str(r.get("sell_price_min_date") or ""))
                if sp > 0 and age <= 24.0:
                    royal_buy.setdefault(iid, []).append((city, sp, age))

        deals: list[dict] = []
        for iid, (disp_name, w_kg) in meta_map.items():
            cands = royal_buy.get(iid) or []
            if not cands:
                continue
            best_city, buy_p, buy_age = min(cands, key=lambda x: x[1])
            if buy_p <= 0 or buy_p > usable_budget:
                continue

            # Prefer Instant Buy-Order cash price on Black Market!
            inst_row = bm_instant.get(iid)
            ord_row = bm_order.get(iid)
            chosen_p, chosen_age, sale_mode = 0, 999.0, "INSTANT"
            if inst_row is not None:
                net_i = int(inst_row[0] * (1.0 - tax_rate))
                if (net_i - buy_p) >= 350:
                    chosen_p, chosen_age, sale_mode = inst_row[0], inst_row[1], "INSTANT"
            if chosen_p <= 0 and (not instant_only) and ord_row is not None:
                net_o = int(ord_row[0] * (1.0 - tax_rate))
                if (net_o - buy_p) >= 500:
                    chosen_p, chosen_age, sale_mode = ord_row[0], ord_row[1], "ORDER"
            if chosen_p <= 0:
                continue

            net_sell = int(chosen_p * (1.0 - tax_rate))
            profit_unit = net_sell - buy_p
            roi = (profit_unit / float(buy_p)) * 100.0
            if roi < 8.0 or roi > 260.0:
                continue

            max_qty_budget = max(1, usable_budget // buy_p)
            max_qty_weight = max(1, int(max_weight_kg // max(0.5, w_kg)))
            qty = min(max_qty_budget, max_qty_weight, 45)
            total_cost = qty * buy_p
            total_profit = qty * profit_unit
            total_weight = round(qty * w_kg, 1)
            deals.append({
                "item_id": iid,
                "name": disp_name,
                "buy_city": best_city,
                "buy_price": buy_p,
                "bm_price": chosen_p,
                "net_sell": net_sell,
                "profit_unit": profit_unit,
                "roi": round(roi, 1),
                "sale_mode": sale_mode,
                "unit_weight": w_kg,
                "qty": qty,
                "total_cost": total_cost,
                "total_profit": total_profit,
                "total_weight": total_weight,
                "fresh_h": round(max(chosen_age, buy_age), 1),
            })

        # Sort: Instant Cash deals first, then highest total profit & ROI!
        deals.sort(key=lambda d: (0 if d["sale_mode"] == "INSTANT" else 1, -d["total_profit"], -d["roi"]))
        bundle = self.build_cargo_bundle(deals, capital=capital, max_weight_kg=max_weight_kg)
        with self.lock:
            self.last_deals = deals
            self.last_bundle = bundle
            self.last_scan_ts = time.time()
            self.last_error = ""
        inst_cnt = sum(1 for d in deals if d["sale_mode"] == "INSTANT")
        pkt_tag = f" + 📡 {live_pkt_used} سعر باكت حي" if live_pkt_used > 0 else ""
        msg = (
            f"✅ فحص حي لـ {len(BM_CANDIDATE_ITEMS)} قطعة على أوروبا{pkt_tag} — "
            f"لقينا {len(deals)} صفقة ({inst_cnt} ⚡ بيع فوري Instant Cash) لرأس مال {capital:,} Silver!"
        )
        return (deals, msg)

    @staticmethod
    def build_cargo_bundle(deals: list[dict], capital: int, max_weight_kg: float) -> dict | None:
        """Albion Profit Nexus Multi-Item Cargo Bundler:
        Groups top 3-5 diversified items from the SINGLE best Royal City within your budget & mount weight!"""
        if not deals:
            return None
        usable_budget = max(25_000, int(capital * 0.90))
        by_city: dict[str, list[dict]] = {}
        for d in deals:
            by_city.setdefault(d["buy_city"], []).append(d)

        best_b = None
        for city, c_deals in by_city.items():
            # Rank by profit-per-silver & instant cash bonus
            ranked = sorted(
                c_deals,
                key=lambda x: ((1.35 if x["sale_mode"] == "INSTANT" else 1.0) * (x["profit_unit"] / max(100.0, float(x["buy_price"])))),
                reverse=True,
            )
            rem_cap = usable_budget
            rem_wt = max(20.0, float(max_weight_kg))
            picks = []
            tot_cost = 0
            tot_prof = 0
            tot_wt = 0.0
            # Diversify: cap each item to <=45% of total budget (unless only 1 deal available)
            per_item_cap = max(int(usable_budget * 0.45), 60_000) if len(ranked) >= 2 else usable_budget
            for d in ranked[:8]:
                if len(picks) >= 5 or rem_cap < d["buy_price"] or rem_wt < d["unit_weight"]:
                    continue
                cap_here = min(rem_cap, per_item_cap)
                q_b = cap_here // d["buy_price"]
                q_w = int(rem_wt // max(0.5, d["unit_weight"]))
                q = min(q_b, q_w, 25)
                if q <= 0:
                    continue
                c_c = q * d["buy_price"]
                c_p = q * d["profit_unit"]
                c_w = round(q * d["unit_weight"], 1)
                picks.append({
                    "name": d["name"],
                    "search": d["name"].split("(")[0].strip(),
                    "qty": q,
                    "buy_price": d["buy_price"],
                    "bm_price": d["bm_price"],
                    "cost": c_c,
                    "profit": c_p,
                    "weight": c_w,
                    "roi": d["roi"],
                    "sale_mode": d["sale_mode"],
                })
                rem_cap -= c_c
                rem_wt -= c_w
                tot_cost += c_c
                tot_prof += c_p
                tot_wt = round(tot_wt + c_w, 1)
            if picks and (best_b is None or tot_prof > best_b["total_profit"]):
                best_b = {
                    "city": city,
                    "items": picks,
                    "total_cost": tot_cost,
                    "total_profit": tot_prof,
                    "total_weight": tot_wt,
                    "roi": round((tot_prof / max(1.0, float(tot_cost))) * 100.0, 1),
                    "instant_all": all(p["sale_mode"] == "INSTANT" for p in picks),
                }
        return best_b
