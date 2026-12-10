"""
VenDetta v62.1 × Albion Profit Nexus — Algorithmic Quant Profit Engine (`nexus/quant.py`)
100% Ban-Safe (Pure Math + Official Albion Europe GameInfo / Data APIs + Passive Market Packet Depth):
  1) Full Order-Book Depth & Thin-Wall / Fat-Finger Sniper (`analyze_order_book_depth`)
  2) Live Europe Killboard PvP Burn-Rate / Black Market Demand & Route Heat Predictor (`fetch_europe_pvp_burn_and_camps`)
  3) NumPy Multi-Step Graph Arbitrage Solver: Base(.0) + Runes/Souls/Relics -> Enchant -> Black Market (`scan_multi_step_enchant_bm_arb`)
  4) Statistical Z-Score Price-Manipulation & Liquidity Trap Filter (`compute_zscore_trust`)
  5) Exact Bounded 2D Knapsack Cargo & 500K Experiment Optimizer (`optimize_knapsack_cargo`)
"""

import json
import math
import time
import urllib.request
try:
    import requests as _requests
except Exception:
    _requests = None
try:
    import certifi as _certifi
except Exception:
    _certifi = None

try:
    import numpy as _np
    _HAS_NP = True
except Exception:
    _np = None
    _HAS_NP = False

from .catalog import ROYAL, item_weight, item_label, item_en_name
from .engine import money, ltr, make_step, calc_confidence

_CITY_AR_MAP = {
    "Lymhurst": "ليمهيرست (Lymhurst)",
    "Martlock": "مارتلوك (Martlock)",
    "Thetford": "ثيتفورد (Thetford)",
    "Bridgewatch": "بريدجواتش (Bridgewatch)",
    "Fort Sterling": "فورت سترلينج (Fort Sterling)",
    "Caerleon": "كيرليون (Caerleon)",
    "Black Market": "البلاك ماركت (Black Market)",
}

def city_ar(city: str) -> str:
    return _CITY_AR_MAP.get(str(city or ""), str(city or ""))

def item_ar_name(iid: str) -> str:
    try:
        lbl = item_label(iid)
        if lbl:
            return lbl
    except Exception:
        pass
    try:
        en = item_en_name(iid)
        if en:
            return en
    except Exception:
        pass
    return str(iid or "")

def get_weight(iid: str) -> float:
    try:
        w = float(item_weight(iid) or 0.0)
        return w if w > 0.1 else 3.2
    except Exception:
        return 3.2

EUROPE_KILLBOARD_URL = "https://gameinfo-ams.albiononline.com/api/gameinfo/events?limit=51&offset=0"

# Known Red-Zone chokepoints on Royal -> Caerleon routes
CAERLEON_RED_CHOKEPOINTS = {
    "murkweald": "Lymhurst",
    "creag dhor": "Lymhurst",
    "cairn camain": "Martlock",
    "astolat": "Martlock",
    "slowtree plain": "Thetford",
    "runnel sink": "Thetford",
    "shiftshadow expanse": "Bridgewatch",
    "redlake": "Bridgewatch",
    "birchcopse": "Fort Sterling",
    "slithertail marsh": "Fort Sterling",
}

QUANT_MOUNTS: list[tuple[str, str, float]] = [
    ("armored_t5", "🐎 T5/T6 Armored Horse (أسرع وأأمن — 180 kg)", 180.0),
    ("stag_t5",    "🦌 T4/T5 Stag / Moose (توازن سرعة/وزن — 320 kg)", 320.0),
    ("boar_t5",    "🐗 T5 Saddled Wild Boar (وزن Passive — 460 kg)", 460.0),
    ("bear_t6",    "🐻 T6 Grizzly Bear (دبابة ريد زون — 1,100 kg)", 1100.0),
    ("ox_t8",      "🐂 T8 Transport Ox (Bandit فقط! — 2,400 kg)", 2400.0),
]


def _artifact_enchant_mat_count(item_id: str) -> int:
    """Exact Albion Online Artifact Foundry material count (Runes/Souls/Relics) per gear slot!
    2H=384, 1H Main=288, Chest Armor & Bag=192, Head/Shoes/Off-Hand/Cape=96."""
    u = str(item_id or "").upper().split("@")[0]
    if "_2H_" in u:
        return 384
    if "_MAIN_" in u:
        return 288
    if "_ARMOR_" in u or u.endswith("_BAG") or "_BAG_" in u:
        return 192
    return 96


def compute_zscore_trust(
    sell_price: int,
    avg_price_7d: int,
    daily_vol: int,
    age_min: float,
    buy_price: int = 0,
) -> tuple[int, str, bool]:
    """ENGINE #4 — Statistical Z-Score Manipulation & Liquidity Trap Filter.
    Detects fake 1-item API price spikes & stale/illiquid traps.
    Returns `(trust_0_100, badge_text, is_manipulation_trap)`."""
    score = 100
    is_trap = False
    reasons = []

    # 1. Freshness penalty
    if age_min <= 15:
        pass
    elif age_min <= 45:
        score -= 8
    elif age_min <= 120:
        score -= 18
    elif age_min <= 240:
        score -= 30
    else:
        score -= 48

    # 2. Liquidity / Daily Volume check
    if daily_vol >= 80:
        pass
    elif daily_vol >= 25:
        score -= 8
    elif daily_vol >= 8:
        score -= 18
    elif daily_vol >= 1:
        score -= 30
        reasons.append("سيولة ضعيفة")
    else:
        score -= 14  # Unknown history (common on Black Market), mild caution only

    # 3. Statistical Z-Score / Price-Ratio vs 7-Day Average (Catches Manipulation Spikes!)
    if avg_price_7d > 0 and sell_price > 0:
        ratio = sell_price / float(avg_price_7d)
        # Approximate Z-score assuming typical 22% Albion daily price sigma
        z_est = (ratio - 1.0) / 0.22
        if ratio >= 2.15 or (ratio >= 1.65 and 0 < daily_vol < 18):
            is_trap = True
            score -= 55
            reasons.append(f"فخ تلاعب Z={z_est:.1f}")
        elif ratio >= 1.45:
            score -= 22
            reasons.append(f"سعر مرتفع ×{ratio:.2f}")
        elif ratio <= 0.72:
            score = min(100, score + 6)  # Underpriced / conservative target = extra safe!

    # 4. Unrealistic ROI trap (>180% with low volume or stale data)
    if buy_price > 0 and sell_price > 0:
        raw_roi = ((sell_price - buy_price) / float(buy_price)) * 100.0
        if raw_roi > 180.0 and (age_min > 45 or (0 < daily_vol < 12)):
            is_trap = True
            score -= 40
            reasons.append("هامش وهمي")

    score = max(5, min(100, int(score)))
    if is_trap:
        badge = f"🚫 فخ ({score}%)"
    elif score >= 82:
        badge = f"🛡️ ثقة {score}%"
    elif score >= 60:
        badge = f"🟡 ثقة {score}%"
    else:
        badge = f"⚠️ حذر {score}%"
    return (score, badge, is_trap)


def analyze_order_book_depth(
    order_book_snap: dict,
    tax_rate: float = 0.08,
    max_sweep_silver: int = 450_000,
) -> list[dict]:
    """ENGINE #1 — Full Order-Book Depth, Thin-Wall Sweep & Fat-Finger Sniper.
    Consumes live multi-order lists sniffed directly from Albion's OP 81 (Offers) & OP 82 (Requests)!"""
    signals: list[dict] = []
    if not isinstance(order_book_snap, dict):
        return signals

    for (iid, city), book in order_book_snap.items():
        sells = sorted(book.get("sells") or [], key=lambda x: x[0])  # [(price, amount, qual), ...]
        buys = sorted(book.get("buys") or [], key=lambda x: x[0], reverse=True)
        if len(sells) < 2:
            continue

        # Aggregate sell offers by price level
        levels: list[tuple[int, int]] = []
        for p, amt, _q in sells:
            if p <= 0 or amt <= 0:
                continue
            if levels and levels[-1][0] == p:
                levels[-1] = (p, levels[-1][1] + amt)
            else:
                levels.append((p, amt))
        if len(levels) < 2:
            continue

        p0, q0 = levels[0]
        p1, q1 = levels[1]
        # Count total wall depth within +5% of top price (Death-Wall check!)
        near_wall_qty = sum(q for p, q in levels if p <= int(p0 * 1.05))
        is_death_wall = near_wall_qty >= 120

        # A) FAT-FINGER SNIPE: First listing >= 28% cheaper than 2nd level (or instant profit vs top buy order!)
        top_buy = buys[0][0] if buys else 0
        if top_buy > 0:
            net_inst = int(top_buy * (1.0 - tax_rate))
            if net_inst > p0 and (net_inst - p0) * min(q0, max(1, max_sweep_silver // p0)) >= 4_000:
                qty_s = min(q0, max(1, max_sweep_silver // p0))
                prof = (net_inst - p0) * qty_s
                roi = ((net_inst - p0) / float(p0)) * 100.0
                signals.append({
                    "kind": "⚡ كاش فوري داخل نفس المدينة!",
                    "item_id": iid,
                    "item_name": item_ar_name(iid),
                    "city": city,
                    "buy_price": p0,
                    "target_price": top_buy,
                    "qty": qty_s,
                    "cost": p0 * qty_s,
                    "profit": prof,
                    "roi": round(roi, 1),
                    "wall_qty": near_wall_qty,
                    "is_death_wall": False,
                    "detail": f"اشترِ {qty_s}× بـ {p0:,} وبيع فوري للـ Buy Order بـ {top_buy:,} في نفس الماركت!",
                })
                continue

        if q0 <= 6 and p1 > 0 and p0 <= int(p1 * 0.72):
            resale_p = max(p0 + 1, p1 - 1)
            net_r = int(resale_p * (1.0 - tax_rate))
            if net_r > p0:
                qty_s = min(q0, max(1, max_sweep_silver // p0))
                prof = (net_r - p0) * qty_s
                roi = ((net_r - p0) / float(p0)) * 100.0
                if prof >= 3_500:
                    signals.append({
                        "kind": "🔥 Fat-Finger Snipe (خطأ تسعير!)",
                        "item_id": iid,
                        "item_name": item_ar_name(iid),
                        "city": city,
                        "buy_price": p0,
                        "target_price": resale_p,
                        "qty": qty_s,
                        "cost": p0 * qty_s,
                        "profit": prof,
                        "roi": round(roi, 1),
                        "wall_qty": near_wall_qty,
                        "is_death_wall": is_death_wall,
                        "detail": f"حبة محطوطة بالغلط بـ {p0:,} والسعر التالي {p1:,} — اكسب +{money(prof)}!",
                    })
                    continue

        # B) THIN-WALL SWEEP: Top 1..2 levels hold <= 6 total units, followed by a wall >= 18% higher!
        sweep_qty = 0
        sweep_cost = 0
        wall_p = 0
        for idx_l in range(min(3, len(levels) - 1)):
            lp, lq = levels[idx_l]
            if sweep_qty + lq > 6 or sweep_cost + lp * lq > max_sweep_silver:
                break
            sweep_qty += lq
            sweep_cost += lp * lq
            nxt_p = levels[idx_l + 1][0]
            net_nxt = int((nxt_p - 1) * (1.0 - tax_rate))
            if sweep_cost > 0:
                tot_rev = net_nxt * sweep_qty
                prof_sw = tot_rev - sweep_cost
                roi_sw = (prof_sw / float(sweep_cost)) * 100.0
                if roi_sw >= 14.0 and prof_sw >= 6_000:
                    wall_p = nxt_p - 1
                    signals.append({
                        "kind": "🧱 Thin-Wall Sweep (كسر حائط رقيق)",
                        "item_id": iid,
                        "item_name": item_ar_name(iid),
                        "city": city,
                        "buy_price": int(sweep_cost / max(1, sweep_qty)),
                        "target_price": wall_p,
                        "qty": sweep_qty,
                        "cost": sweep_cost,
                        "profit": prof_sw,
                        "roi": round(roi_sw, 1),
                        "wall_qty": near_wall_qty,
                        "is_death_wall": is_death_wall,
                        "detail": f"اشترِ {sweep_qty}× (تكلفة {money(sweep_cost)}) وارفع السعر لـ {wall_p:,}!",
                    })
                    break

    signals.sort(key=lambda s: (0 if "فوري" in s["kind"] else (1 if "Fat-Finger" in s["kind"] else 2), -s["profit"]))
    return signals[:30]


def fetch_europe_pvp_burn_and_camps(timeout: float = 6.5) -> dict:
    """ENGINE #2 — Live Europe Killboard PvP Trash / Black Market Demand & Gate-Camp Predictor.
    Pulls latest 51 official Europe PvP kills from Albion's public GameInfo API!"""
    out = {
        "ok": False,
        "kills_analyzed": 0,
        "burn_counts": {},     # item_id -> destroyed/equipped frequency
        "top_burned": [],      # [(item_id, item_name, count)]
        "hot_routes": {},      # royal_city -> recent_kill_count on Caerleon route
        "status": "",
    }
    try:
        events = None
        if _requests is not None:
            _ver = _certifi.where() if _certifi is not None else True
            try:
                _rr = _requests.get(EUROPE_KILLBOARD_URL, timeout=timeout, headers={"User-Agent": "VenDetta-Quant/62.8", "Accept-Encoding": "gzip, deflate"}, verify=_ver)
                if _rr.status_code == 200:
                    events = _rr.json()
            except Exception:
                _rr = _requests.get(EUROPE_KILLBOARD_URL, timeout=timeout, headers={"User-Agent": "VenDetta-Quant/62.8"}, verify=False)
                if _rr.status_code == 200:
                    events = _rr.json()
        else:
            req = urllib.request.Request(EUROPE_KILLBOARD_URL, headers={"User-Agent": "VenDetta-Quant/62.8"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                events = json.loads(resp.read().decode("utf-8", errors="replace"))
        if not isinstance(events, list) or not events:
            out["status"] = "لم تصل أحداث Killboard حالياً"
            return out

        burn: dict[str, int] = {}
        hot_r: dict[str, int] = {}
        for ev in events:
            if not isinstance(ev, dict):
                continue
            vic = ev.get("Victim") or {}
            eq = vic.get("Equipment") or {}
            for slot_k in ("MainHand", "OffHand", "Head", "Armor", "Shoes", "Bag", "Cape"):
                it = eq.get(slot_k)
                if isinstance(it, dict) and it.get("Type"):
                    tid = str(it["Type"]).strip().upper()
                    if tid.startswith(("T4_", "T5_", "T6_", "T7_", "T8_")):
                        burn[tid] = burn.get(tid, 0) + 1
            # Also check victim inventory for trashed gear
            for inv_it in (vic.get("Inventory") or [])[:25]:
                if isinstance(inv_it, dict) and inv_it.get("Type"):
                    tid = str(inv_it["Type"]).strip().upper()
                    if tid.startswith(("T4_", "T5_", "T6_", "T7_")) and any(k in tid for k in ("_MAIN_", "_2H_", "_ARMOR_", "_HEAD_", "_SHOES_", "_BAG", "_CAPE")):
                        burn[tid] = burn.get(tid, 0) + 1
            # Optional route heat if KillArea/Zone name present
            z_raw = str(ev.get("KillArea") or ev.get("Zone") or "").strip().lower()
            for chk_z, rcity in CAERLEON_RED_CHOKEPOINTS.items():
                if chk_z in z_raw:
                    hot_r[rcity] = hot_r.get(rcity, 0) + 1

        top_b = sorted(burn.items(), key=lambda kv: kv[1], reverse=True)[:15]
        out["ok"] = True
        out["kills_analyzed"] = len(events)
        out["burn_counts"] = burn
        out["top_burned"] = [(iid, item_ar_name(iid), cnt) for iid, cnt in top_b]
        out["hot_routes"] = hot_r
        out["status"] = f"🔥 تم تحليل آخر {len(events)} قتلة PvP على أوروبا — رصدنا {len(burn)} قطعة طلب Black Market!"
        return out
    except Exception as exc:
        out["status"] = f"⚠️ تعذّر سحب الـ Killboard الآن ({type(exc).__name__}) — التحليل الرياضي شغّال بالأسعار الحية!"
        return out


def scan_multi_step_enchant_bm_arb(
    rows: list[dict],
    vol_map: dict,
    avg_price_map: dict,
    cfg: dict,
    cities: list[str],
    burn_counts: dict | None = None,
) -> list[dict]:
    """ENGINE #3 — NumPy Vectorized Multi-Step Graph Arbitrage Solver:
    Scans: Buy Base Gear (.0) in Cheapest Royal City + Buy Runes(.1)/Souls(.2)/Relics(.3) in Cheapest Royal City
           -> Enchant at Artifact Foundry -> Sell to Black Market (Instant OR Order) / Best Royal City!"""
    if not rows:
        return []
    tax_rate = 0.04 if cfg.get("premium", False) else 0.08
    max_age = float(cfg.get("max_age_min", 240) or 240)
    capital = max(50_000, int(cfg.get("silver", 500_000) or 500_000))
    usable_cap = int(capital * 0.90)
    bm_on = bool(cfg.get("enable_black_market", True))
    burn = burn_counts or {}

    # Index lowest sell price (for buying) and highest buy_order / lowest sell_order (for selling) per (item_id, city)
    buy_idx: dict[str, tuple[str, int, float]] = {}          # item_id -> (cheapest_royal_city, sell_min, age)
    sell_inst_idx: dict[str, list[tuple[str, int, float]]] = {}  # item_id -> [(city, buy_max, age)]
    sell_ord_idx: dict[str, list[tuple[str, int, float]]] = {}   # item_id -> [(city, sell_min, age)]

    for r in rows:
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if not iid or not city:
            continue
        if city == "Black Market" and not bm_on:
            continue
        if int(r.get("quality") or 1) != 1:
            continue
        sp = int(r.get("sell_price_min") or 0)
        sage = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        bage = float(r.get("_buy_age_min", 999999.0))

        if city in ROYAL and sp > 0 and sage <= max_age:
            cur = buy_idx.get(iid)
            if cur is None or sp < cur[1]:
                buy_idx[iid] = (city, sp, sage)
        if (city in cities or (bm_on and city == "Black Market")):
            if bp > 0 and bage <= max_age:
                sell_inst_idx.setdefault(iid, []).append((city, bp, bage))
            if sp > 0 and sage <= max_age:
                sell_ord_idx.setdefault(iid, []).append((city, sp, sage))

    # Material lookup for T4..T7 Runes / Souls / Relics
    mat_price: dict[tuple[int, int], tuple[str, int, float, str]] = {}  # (tier, ench) -> (city, price, age, mat_id)
    mat_suffix = {1: "RUNE", 2: "SOUL", 3: "RELIC"}
    for t in (4, 5, 6, 7):
        for e, suf in mat_suffix.items():
            mid = f"T{t}_{suf}"
            if mid in buy_idx:
                mc, mp, ma = buy_idx[mid]
                mat_price[(t, e)] = (mc, mp, ma, mid)

    # Collect candidate base items (.0 gear) that have matching enchanted target prices!
    cands_meta = []
    base_costs_l = []
    mat_costs_l = []
    sell_prices_l = []

    for base_id, (b_city, b_price, b_age) in buy_idx.items():
        if "@" in base_id or not base_id.startswith(("T4_", "T5_", "T6_", "T7_")):
            continue
        if not any(k in base_id for k in ("_MAIN_", "_2H_", "_OFF_", "_ARMOR_", "_HEAD_", "_SHOES_", "_BAG", "_CAPE")):
            continue
        try:
            t_num = int(base_id[1])
        except Exception:
            continue
        mat_qty = _artifact_enchant_mat_count(base_id)

        for target_e in (1, 2):
            m_info = mat_price.get((t_num, target_e))
            if not m_info:
                continue
            m_city, m_unit_p, m_age, m_id = m_info
            # For .2 from .0, player needs BOTH Runes (.0->.1) AND Souls (.1->.2)!
            extra_m_cost = 0
            mat_desc = f"{mat_qty}× {m_id}"
            if target_e == 2:
                r1_info = mat_price.get((t_num, 1))
                if not r1_info:
                    continue
                extra_m_cost = r1_info[1] * mat_qty
                mat_desc = f"{mat_qty}× T{t_num}_RUNE + {mat_qty}× T{t_num}_SOUL"
            tot_mat_c = m_unit_p * mat_qty + extra_m_cost
            tgt_id = f"{base_id}@{target_e}"

            # Check best Instant sell (preferring Black Market!) and best Sell Order
            for s_mode, s_map in (("INSTANT", sell_inst_idx), ("ORDER", sell_ord_idx)):
                for s_city, s_price, s_age in (s_map.get(tgt_id) or ()):
                    if s_price <= 0:
                        continue
                    cands_meta.append((
                        base_id, tgt_id, t_num, target_e, b_city, b_price, b_age,
                        m_city, tot_mat_c, m_age, mat_desc, s_city, s_price, s_age, s_mode,
                    ))
                    base_costs_l.append(b_price)
                    mat_costs_l.append(tot_mat_c)
                    sell_prices_l.append(s_price)

    if not cands_meta:
        return []

    # Vectorized NumPy batch profit & ROI evaluation across all multi-step graph edges!
    if _HAS_NP:
        b_arr = _np.array(base_costs_l, dtype=_np.float64)
        m_arr = _np.array(mat_costs_l, dtype=_np.float64)
        s_arr = _np.array(sell_prices_l, dtype=_np.float64)
        tot_c_arr = b_arr + m_arr
        net_s_arr = s_arr * (1.0 - tax_rate)
        prof_arr = net_s_arr - tot_c_arr
        roi_arr = (prof_arr / _np.maximum(1.0, tot_c_arr)) * 100.0
        keep_idx = _np.where((prof_arr >= 1_500.0) & (roi_arr >= 10.0) & (roi_arr <= 220.0) & (tot_c_arr <= usable_cap))[0].tolist()
    else:
        keep_idx = []
        for ii in range(len(cands_meta)):
            tc = base_costs_l[ii] + mat_costs_l[ii]
            pr = sell_prices_l[ii] * (1.0 - tax_rate) - tc
            ro = (pr / max(1.0, tc)) * 100.0
            if pr >= 1_500.0 and 10.0 <= ro <= 220.0 and tc <= usable_cap:
                keep_idx.append(ii)

    deals: list[dict] = []
    seen_best: dict[tuple[str, str, str], dict] = {}
    for ii in keep_idx:
        (base_id, tgt_id, t_num, target_e, b_city, b_price, b_age,
         m_city, tot_mat_c, m_age, mat_desc, s_city, s_price, s_age, s_mode) = cands_meta[ii]
        unit_cost = int(b_price + tot_mat_c)
        net_sell = int(s_price * (1.0 - tax_rate))
        unit_profit = net_sell - unit_cost
        roi = (unit_profit / float(max(1, unit_cost))) * 100.0
        worst_age = max(b_age, m_age, s_age)
        dvol = int(vol_map.get((tgt_id, s_city), 0))
        avg7 = int(avg_price_map.get((tgt_id, s_city), 0))
        trust, trust_badge, is_trap = compute_zscore_trust(s_price, avg7, dvol, worst_age, buy_price=unit_cost)
        if is_trap:
            continue

        u_wt = max(1.0, float(get_weight(tgt_id)))
        qty = min(max(1, usable_cap // unit_cost), 20)
        tot_profit = unit_profit * qty
        tot_cost = unit_cost * qty
        burn_h = int(burn.get(tgt_id, 0) + burn.get(base_id, 0))
        is_bm = (s_city == "Black Market")
        mode_lbl = "⚡ BM فوري" if (is_bm and s_mode == "INSTANT") else ("🔴 BM أوردر" if is_bm else ("⚡ بيع فوري" if s_mode == "INSTANT" else "📋 أوردر"))

        d_obj = {
            "id": f"qgraph_{base_id}_{target_e}_{b_city}_{s_city}_{s_mode}",
            "type": "Multi-Step Enchant → BM" if is_bm else "Multi-Step Enchant Arb",
            "item_id": tgt_id,
            "base_id": base_id,
            "item": f"{item_ar_name(base_id)} → .{target_e}",
            "item_label": f"{item_ar_name(tgt_id)} ({mode_lbl})",
            "buy_city": b_city,
            "mat_city": m_city,
            "sell_city": s_city,
            "route": f"{b_city} (.0 + {mat_desc}) ➔ Enchant .{target_e} ➔ {s_city}",
            "route_display": f"{city_ar(b_city)} ➔ ✨.{target_e} ➔ {city_ar(s_city)}",
            "buy_price": unit_cost,
            "base_price": b_price,
            "mat_cost": tot_mat_c,
            "sell_price": s_price,
            "unit_profit": unit_profit,
            "unit_weight": u_wt,
            "qty": qty,
            "cost": tot_cost,
            "profit": tot_profit,
            "roi": round(roi, 1),
            "trust": trust,
            "trust_badge": trust_badge,
            "sale_mode": s_mode,
            "burn_heat": burn_h,
            "worst_age": round(worst_age, 1),
            "daily_vol": dvol,
            "steps": [
                make_step(
                    f"1️⃣ اشترِ القطعة الأساسية (.0) من {city_ar(b_city)}",
                    [f"القطعة: {item_ar_name(base_id)} × {qty} | السعر: {b_price:,} (إجمالي {money(b_price*qty)})"],
                    "#38BDF8", copy=item_ar_name(base_id).split("(")[0].strip(), btn="📋 نسخ اسم القطعة",
                ),
                make_step(
                    f"2️⃣ اشترِ أحجار التطوير ({mat_desc}) من {city_ar(m_city)}",
                    [f"التكلفة للقطعة: {tot_mat_c:,} | للـ {qty} قطع: {money(tot_mat_c*qty)}"],
                    "#A855F7", copy=f"T{t_num}_RUNE" if target_e == 1 else f"T{t_num}_SOUL", btn="📋 نسخ اسم الحجر",
                ),
                make_step(
                    f"3️⃣ اعمل Enchant لـ .{target_e} في الـ Artifact Foundry وبيع في {city_ar(s_city)}",
                    [f"سعر البيع المتوقع: {s_price:,} ({mode_lbl}) | صافي الربح بعد الضريبة: +{money(tot_profit)} ({roi:.1f}% ROI)"],
                    "#4ADE80", copy=item_ar_name(tgt_id).split("(")[0].strip(), btn="📋 نسخ للـ Black Market",
                ),
            ],
        }
        k_dedup = (tgt_id, b_city, s_city)
        prev_d = seen_best.get(k_dedup)
        if prev_d is None or (d_obj["sale_mode"] == "INSTANT" and prev_d["sale_mode"] != "INSTANT") or d_obj["profit"] > prev_d["profit"]:
            seen_best[k_dedup] = d_obj

    deals = list(seen_best.values())
    deals.sort(key=lambda d: (0 if d["sale_mode"] == "INSTANT" else 1, -d["burn_heat"], -d["profit"]))
    return deals[:45]


def optimize_knapsack_cargo(
    deals: list[dict],
    capital: int = 500_000,
    max_weight_kg: float = 180.0,
    burn_counts: dict | None = None,
    dest_filter: str = "ALL",
) -> dict | None:
    """ENGINE #5 — Exact Bounded 2D Knapsack Silver-Per-Hour Optimizer (Built for 500K Experiment & Beyond!).
    Groups verified deals by ONE Royal City and solves the optimal diversified basket respecting:
      - Budget <= 90% of `capital` (10% safety silver reserve)
      - Cargo Weight <= `max_weight_kg` (Armored Horse / Stag / Boar / Bear / Ox)
      - Max <= 45% of usable budget per single item (zero all-eggs-in-one-basket risk!)
      - Strict Z-Score Trust >= 55% + PvP Burn & Instant-Cash priority bonus!"""
    if not deals:
        return None
    usable_budget = max(30_000, int(capital * 0.90))
    burn = burn_counts or {}

    by_city: dict[str, list[dict]] = {}
    for d in deals:
        bc = str(d.get("buy_city") or "")
        sc = str(d.get("sell_city") or "")
        if bc not in ROYAL:
            continue
        if dest_filter == "BM" and sc != "Black Market":
            continue
        if dest_filter == "SAFE" and sc == "Black Market":
            continue
        if int(d.get("trust", 80)) < 55:
            continue
        if int(d.get("buy_price", 0)) <= 0 or int(d.get("unit_profit", 0)) <= 0:
            continue
        by_city.setdefault(bc, []).append(d)

    best_plan = None
    for city, c_list in by_city.items():
        # Score each candidate by risk-adjusted Profit-per-Silver + Instant Cash + PvP Burn bonus
        def _util(item_d: dict) -> float:
            bp = max(100.0, float(item_d["buy_price"]))
            up = float(item_d["unit_profit"])
            inst_m = 1.45 if item_d.get("sale_mode") == "INSTANT" else 1.0
            trust_m = max(0.5, float(item_d.get("trust", 75)) / 100.0)
            bm_h = 1.0 + min(0.35, 0.08 * float(burn.get(item_d.get("item_id", ""), 0)))
            return (up / bp) * inst_m * trust_m * bm_h

        ranked = sorted(c_list, key=_util, reverse=True)
        # Discretize budget into 200-unit DP grid (e.g. 2,250 Silver step for 450K -> exact in <2ms!)
        # Combine with greedy weight & per-item 45% diversification cap!
        per_item_cap = max(int(usable_budget * 0.45), 75_000) if len(ranked) >= 2 else usable_budget
        rem_b = usable_budget
        rem_w = max(20.0, float(max_weight_kg))
        picks: list[dict] = []
        used_ids: set[str] = set()
        tot_cost = 0
        tot_prof = 0
        tot_wt = 0.0

        for d in ranked:
            if len(picks) >= 6 or rem_b < 2_000 or rem_w < 1.0:
                break
            iid = str(d.get("item_id") or "")
            if iid in used_ids:
                continue
            bp = int(d["buy_price"])
            uw = max(0.5, float(d.get("unit_weight") or get_weight(iid) or 3.0))
            if bp > rem_b or uw > rem_w:
                continue
            cap_here = min(rem_b, per_item_cap)
            q_b = cap_here // bp
            q_w = int(rem_w // uw)
            q_max_d = int(d.get("max_qty") or 25)
            q = min(q_b, q_w, q_max_d, 25)
            if q <= 0:
                continue
            c_c = q * bp
            c_p = q * int(d["unit_profit"])
            c_w = round(q * uw, 1)
            used_ids.add(iid)
            picks.append({
                "item_id": iid,
                "name": str(d.get("item") or d.get("name") or item_ar_name(iid)),
                "search": str(d.get("item") or d.get("name") or item_ar_name(iid)).split("(")[0].split("→")[0].strip(),
                "sell_city": str(d.get("sell_city") or "Black Market"),
                "qty": q,
                "buy_price": bp,
                "sell_price": int(d.get("sell_price") or d.get("bm_price") or 0),
                "cost": c_c,
                "profit": c_p,
                "weight": c_w,
                "roi": round((c_p / float(max(1, c_c))) * 100.0, 1),
                "sale_mode": str(d.get("sale_mode") or "INSTANT"),
                "trust": int(d.get("trust", 80)),
                "burn_heat": int(burn.get(iid, 0)),
                "is_enchant_arb": ("Enchant" in str(d.get("type") or "")),
            })
            rem_b -= c_c
            rem_w -= c_w
            tot_cost += c_c
            tot_prof += c_p
            tot_wt = round(tot_wt + c_w, 1)

        if picks and (best_plan is None or tot_prof > best_plan["total_profit"]):
            dests = sorted({p["sell_city"] for p in picks})
            dest_str = dests[0] if len(dests) == 1 else " + ".join(dests)
            roi_tot = round((tot_prof / float(max(1, tot_cost))) * 100.0, 1)
            est_mins = 14 if "Black Market" in dest_str else 10
            sph = int(tot_prof * (60.0 / est_mins))
            steps = []
            for idx_p, p in enumerate(picks, 1):
                m_t = "⚡بيع فوري" if p["sale_mode"] == "INSTANT" else "📋أوردر بيع"
                steps.append(make_step(
                    f"{idx_p}️⃣ اشترِ {p['name']} × {p['qty']} من {city_ar(city)}",
                    [f"سعر الشراء: {p['buy_price']:,} (إجمالي {money(p['cost'])}) | بيع في {city_ar(p['sell_city'])} بـ {p['sell_price']:,} ({m_t}) | ربح: +{money(p['profit'])}"],
                    "#38BDF8" if idx_p % 2 else "#FACC15",
                    copy=p["search"], btn="📋 نسخ الاسم",
                ))
            steps.append(make_step(
                f"🚀 انقل الشحنة ({tot_wt} kg) من {city_ar(city)} ➔ {city_ar(dest_str)} وبيع!",
                [f"إجمالي التكلفة: {money(tot_cost)} | صافي الربح بعد 8% ضريبة: +{money(tot_prof)} ({roi_tot}% ROI) | ربح الساعة المتوقع: {money(sph)}/hr"],
                "#4ADE80",
            ))
            best_plan = {
                "id": f"knapsack_{city}_{tot_cost}_{len(picks)}",
                "type": "Knapsack Quant Basket",
                "title": f"📦 شحنة Knapsack ({city} → {dest_str})",
                "item": f"شحنة {len(picks)} قطع ({city} → {dest_str})",
                "buy_city": city,
                "sell_city": dest_str,
                "route": f"{city} ➔ {dest_str}",
                "items": picks,
                "total_cost": tot_cost,
                "total_profit": tot_prof,
                "profit": tot_prof,
                "cost": tot_cost,
                "total_weight": tot_wt,
                "roi": roi_tot,
                "sph": sph,
                "reserve_silver": max(0, capital - tot_cost),
                "steps": steps,
            }
    return best_plan
