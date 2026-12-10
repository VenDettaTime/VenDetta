"""Core Quantitative Trading, Refining, Crafting & Optional Black Market Engine (v30.0 Master)."""
import uuid
from .catalog import (
    ROYAL, ROYAL_RING, RESOURCES, REFINING_RECIPE,
    CRAFT_BONUS_NO_FOCUS, CRAFT_BONUS_WITH_FOCUS,
    CRAFT_RECIPES, MOUNTS, iid, craft_iid, parse_iid, enchant_mat_qty,
    item_weight, item_en_name, item_label,
    format_safe_route, format_multi_leg_route, format_safe_map_route, format_multi_leg_map_route,
    QUALITY_NAMES, SADDLING_RECIPES, JOURNAL_FAME_REQ, craft_journal_type,
    FACTION_CAPES, FACTION_HEART_REQ, estimate_route_minutes
)

def money(v: float) -> str:
    return f"{v / 1_000_000:.2f}M" if abs(v) >= 1_000_000 else (f"{v / 1_000:.1f}K" if abs(v) >= 1_000 else f"{v:,.0f}")

def fmt_age(age_min: float) -> str:
    return "N/A" if age_min >= 99999 else (f"{int(age_min)}m ago" if age_min < 60 else f"{age_min / 60.0:.1f}h ago")

def estimate_sell_time(qty: int, daily_vol: int) -> str:
    if daily_vol <= 0:
        return "سوق حي"
    days = qty / daily_vol
    if days < 0.1:
        return "سريع جداً (< 2h)"
    if days < 0.5:
        return "نفس اليوم"
    if days < 1.0:
        return "يوم واحد"
    return f"{days:.1f} أيام"

def calc_confidence(age_minutes: float, daily_vol: int) -> tuple[int, str]:
    f_score = 60 if age_minutes <= 20 else (50 if age_minutes <= 60 else (40 if age_minutes <= 180 else (28 if age_minutes <= 360 else 15)))
    v_score = 40 if daily_vol >= 2000 else (32 if daily_vol >= 500 else (24 if daily_vol >= 150 else (18 if daily_vol > 0 else 22)))
    total = min(100, f_score + v_score)
    badge = f"🔥 HOT ({total}%)" if total >= 75 else (f"🟢 Safe ({total}%)" if total >= 55 else f"🟡 Fair ({total}%)")
    return total, f"{badge} | {fmt_age(age_minutes)}"

def calc_refining_rrr(use_focus: bool, daily_bonus_pct: int = 0) -> float:
    """Exact Albion Online Royal Bonus City Resource Return Rate (RRR)."""
    local_bonus = 58.0 + float(daily_bonus_pct or 0) + (59.0 if use_focus else 0.0)
    return local_bonus / (100.0 + local_bonus)

def calc_station_fee_unit(tier: int, enchant: int, usage_fee: int = 400) -> float:
    """Exact Albion Online Refining Station Fee per refined unit (ItemValue * 0.1125 * Fee/100)."""
    nutrition = 1.8 * (2 ** max(0, (tier - 4) + enchant))
    return nutrition * (float(usage_fee) / 100.0)

def realistic_sell_price(sell_min: int, avg_p: int) -> int:
    """Prevents stuck orders: never price above real 24h average price (+3% max)."""
    if avg_p and avg_p > 0:
        if sell_min > int(avg_p * 1.15):
            return max(1, int(avg_p * 0.99))
        return max(1, min(sell_min - 1, int(avg_p * 1.03)))
    return max(1, sell_min - 1)

def RLM(text: str) -> str:
    return f"\u202b{text}\u202c"

def ltr(val) -> str:
    """Wraps English names, numbers, and arrows in explicit LTR tags so Qt RTL NEVER scrambles them."""
    return f"<span dir='ltr'>{val}</span>"

def buy_mode_ar(method: str) -> str:
    if "Buy Order" in (method or ""):
        return "<b style='color:#FACC15;'>أمر شراء (Buy Order — استنى يتملّى)</b>"
    return "<b style='color:#38BDF8;'>شراء فوري على طول (Instant Buy)</b>"

def sell_mode_ar(is_instant: bool, city: str = "") -> str:
    if city == "Black Market":
        return "<b style='color:#F87171;'>بيع فوري على طول في الـ Black Market (كاش فوري)</b>"
    if is_instant:
        return "<b style='color:#4ADE80;'>بيع فوري على طول (دوس Sell للـ Buy Order واقبض فوراً)</b>"
    return "<b style='color:#FACC15;'>اعرضه Sell Order (طلب بيع واستنى يتباع)</b>"

def make_step(title: str, lines: list[str], color: str = "#38BDF8", copy=None, btn=None, copy2=None, btn2=None) -> dict:
    body = "<br>".join(f"• {ln}" for ln in lines if ln)
    html = f"<div style='line-height:1.55;'><b style='color:{color}; font-size:13.5px;'>{title}</b><br>{body}</div>"
    d = {"html": html, "text": title, "copy": copy, "btn": btn}
    if copy2 and btn2:
        d["copy2"] = copy2
        d["btn2"] = btn2
    return d


def build_price_index(rows: list[dict], cities: list[str]) -> dict:
    idx = {}
    city_set = set(cities)
    for r in rows:
        c, item = r.get("city"), r.get("item_id")
        if c not in city_set or not item or int(r.get("quality", 1) or 1) != 1:
            continue
        s_min, b_max = r.get("sell_price_min") or 0, r.get("buy_price_max") or 0
        if s_min <= 0 and b_max <= 0:
            continue
        cur = idx.setdefault((item, c), dict(r))
        if s_min > 0 and (cur.get("sell_price_min", 0) <= 0 or r.get("_sell_age_min", 999999) < cur.get("_sell_age_min", 999999)):
            cur.update({"sell_price_min": s_min, "sell_price_min_date": r.get("sell_price_min_date"), "_sell_age_min": r.get("_sell_age_min", 999999)})
        if b_max > 0 and (cur.get("buy_price_max", 0) <= 0 or r.get("_buy_age_min", 999999) < cur.get("_buy_age_min", 999999)):
            cur.update({"buy_price_max": b_max, "buy_price_max_date": r.get("buy_price_max_date"), "_buy_age_min": r.get("_buy_age_min", 999999)})
    return idx

def get_trade_limits(cfg: dict, unit_price: float, unit_weight: float, daily_vol: int, max_cap_default: int = 1200) -> tuple[int, float]:
    usable_silver = float(cfg.get("silver", 2_000_000))
    max_by_budget = int(usable_silver // max(1.0, unit_price))
    mount_cap = MOUNTS.get(cfg.get("mount"), 3657) * (1.30 if cfg.get("pork_pie") else 1.0)
    max_by_weight = int(mount_cap // max(0.05, unit_weight))
    if cfg.get("fast_liq_cap") and daily_vol > 0:
        max_by_vol = max(15, int(daily_vol * 0.50))
    elif daily_vol > 0:
        max_by_vol = max(25, int(daily_vol * 1.0))
    else:
        max_by_vol = max_cap_default
    qty = max(0, min(max_by_budget, max_by_weight, max_by_vol))
    # Guarantee total cost never exceeds silver
    while qty > 0 and int(qty * unit_price) > int(usable_silver):
        qty -= 1
    return qty, min(100.0, (qty * unit_weight / mount_cap) * 100.0 if mount_cap else 0.0)

def score_deal(profit: float, roi: float, conf_num: int, age_min: float) -> float:
    return profit * (conf_num / 100.0) * (2.0 if age_min <= 30 else (1.5 if age_min <= 120 else 1.0)) * (1.0 + (min(roi, 100.0) / 100.0))

def filter_diversity(deals: list[dict], limit_per_item: int = 2) -> list[dict]:
    grouped = {}
    for d in deals:
        grouped.setdefault(d["item_id"], []).append(d)
    filtered = []
    for item_deals in grouped.values():
        item_deals.sort(key=lambda x: x["score"], reverse=True)
        filtered.extend(item_deals[:limit_per_item])
    return sorted(filtered, key=lambda x: x["score"], reverse=True)

def _pick_input_options(p_idx: dict, item_id: str, cities: list[str], max_age: int, buy_mode: str, preferred_city: str = "All"):
    """Returns best sourcing option (eff_price, display_price, city, method_str, age_min) respecting buy_mode & city."""
    opts = []
    allow_inst = "Buy Orders فقط" not in buy_mode
    allow_bo = "فوري فقط" not in buy_mode

    search_cities = [preferred_city] if (preferred_city != "All" and preferred_city in cities) else cities
    for c in search_cities:
        r = p_idx.get((item_id, c))
        if not r:
            continue
        sp, sa = r.get("sell_price_min") or 0, r.get("_sell_age_min", 999999)
        bp, ba = r.get("buy_price_max") or 0, r.get("_buy_age_min", 999999)
        if allow_inst and sp > 0 and sa <= max_age:
            opts.append((float(sp), int(sp), c, "Instant Buy", sa))
        if allow_bo and bp > 0 and ba <= max_age:
            bo_price = int(bp) + 1
            opts.append((bo_price * 1.025, bo_price, c, "Buy Order", ba))
    if not opts and preferred_city != "All":
        # Fallback to all cities if preferred city had no quote
        return _pick_input_options(p_idx, item_id, cities, max_age, buy_mode, "All")
    return min(opts, key=lambda x: x[0], default=None)

def scan_refining_ops(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """v30.0 Master Refining Engine:
    - Evaluates realistic sell price PER CITY BEFORE picking the best sell city (fixes fake-spike trap!)
    - Supports BOTH Instant Buy & Buy Order for BOTH Raw & Prev-tier materials
    - 100% consistent Sell Order vs Zero-Wait Instant Sell city/price/steps
    - Budget-First Zero-Leftover Loop with optional Liquidity Guard
    - Respects user's current_city intelligently
    """
    p_idx, out = build_price_index(rows, cities), []
    tax = 0.04 if cfg.get("premium") else 0.08
    daily_bonus = int(cfg.get("daily_bonus_pct", 0))
    usage_fee = int(cfg.get("usage_fee", 400))
    rrr = calc_refining_rrr(bool(cfg.get("use_focus")), daily_bonus)
    eff = 1.0 - rrr
    max_age = int(cfg.get("max_age_min", 180))
    buy_mode = cfg.get("buy_mode", "الأذكى (فوري أو Buy Order)")
    cur_city = cfg.get("current_city", "All")
    budget_silver = float(cfg.get("silver", 2_000_000))
    fast_liq = bool(cfg.get("fast_liq_cap", False))

    refine_mode = cfg.get("refine_mode", "الجلد (T4-T8) + الباقي من الصفر (T4)")
    refine_res_filter = cfg.get("refine_resource", "الكل (الأعلى ربحاً)")
    res_map_filter = {
        "الجلد فقط (Leather)": "leather",
        "القماش فقط (Cloth)": "cloth",
        "الحديد فقط (Metal)": "metal",
        "الخشب فقط (Planks)": "planks",
        "الحجر فقط (Stone)": "stone",
    }
    target_res = res_map_filter.get(refine_res_filter)
    avg_p_map = cfg.get("_avg_price_map", {})

    for res_key, (raw_code, ref_code, bonus_city, _) in RESOURCES.items():
        if target_res and res_key != target_res:
            continue
        if "الكل من الصفر" in refine_mode:
            allowed_ref_tiers = (4,)
        elif "الباقي من الصفر" in refine_mode:
            allowed_ref_tiers = range(4, 9) if res_key == "leather" else (4,)
        elif "حتى T5" in refine_mode:
            allowed_ref_tiers = range(4, 9) if res_key == "leather" else (4, 5)
        else:
            allowed_ref_tiers = range(4, 9)

        for t in allowed_ref_tiers:
            raw_req, prev_t = REFINING_RECIPE[t]
            for e in range(4):
                if raw_code == "ROCK" and e > 0:
                    continue
                raw_id = iid(raw_code, t, e)
                prev_id = iid(ref_code, prev_t, 0 if prev_t == 3 else e)
                out_id = iid(ref_code, t, e)

                # Pick best Raw & Prev inputs (prioritizing user's current_city if set)
                best_raw = _pick_input_options(p_idx, raw_id, cities, max_age, buy_mode, cur_city if cur_city != "All" else "All")
                best_prev = _pick_input_options(p_idx, prev_id, cities, max_age, buy_mode, "All")
                if not (best_raw and best_prev):
                    continue

                # Also track best Buy Order specifically for the Buy Order Bank dialog
                bo_only = _pick_input_options(p_idx, raw_id, cities, max_age, "Buy Orders فقط", "All")

                # FIX #7: Compute realistic_sell_price PER CITY BEFORE picking the best Sell Order city!
                sell_order_opts = []
                inst_sell_opts = []
                for c in cities:
                    r = p_idx.get((out_id, c))
                    if not r:
                        continue
                    sp, sa = r.get("sell_price_min") or 0, r.get("_sell_age_min", 999999)
                    bp, ba = r.get("buy_price_max") or 0, r.get("_buy_age_min", 999999)
                    if sp > 0 and sa <= max_age:
                        real_p = realistic_sell_price(int(sp), avg_p_map.get((out_id, c), 0))
                        sell_order_opts.append((real_p, c, sa))
                    if bp > 0 and ba <= max_age:
                        inst_sell_opts.append((int(bp), c, ba))

                best_sell = max(sell_order_opts, key=lambda x: x[0], default=None)
                best_inst_sell = max(inst_sell_opts, key=lambda x: x[0], default=None)
                if not best_sell and not best_inst_sell:
                    continue

                if cur_city != "All":
                    sell_c_check = best_sell[1] if best_sell else (best_inst_sell[1] if best_inst_sell else "")
                    if cur_city not in (best_raw[2], bonus_city, sell_c_check):
                        continue

                station_fee_u = calc_station_fee_unit(t, e, usage_fee)
                eff_cost = (raw_req * best_raw[0] + 1.0 * best_prev[0]) * eff + station_fee_u

                order_unit_prof = (best_sell[0] * (1.0 - tax - 0.025) - eff_cost) if best_sell else -1e9
                inst_unit_prof = (best_inst_sell[0] * (1.0 - tax) - eff_cost) if best_inst_sell else -1e9

                # FIX #6: Keep Sell City, Sell Price, Tax/Setup & Steps 100% consistent!
                use_instant_sell = (inst_unit_prof > 0 and inst_unit_prof >= order_unit_prof)
                if use_instant_sell:
                    chosen_sell_price, chosen_sell_city, chosen_sell_age = best_inst_sell
                    chosen_unit_prof = inst_unit_prof
                    sell_setup = 0.0
                    sell_method_label = "⚡ بيع فوري (Buy Order)"
                elif best_sell and order_unit_prof > 0:
                    chosen_sell_price, chosen_sell_city, chosen_sell_age = best_sell
                    chosen_unit_prof = order_unit_prof
                    sell_setup = 0.025
                    sell_method_label = "📦 Sell Order"
                else:
                    continue

                roi = (chosen_unit_prof / max(1.0, eff_cost)) * 100.0
                if roi > 120.0 or roi < cfg.get("min_roi", 4.0):
                    continue

                daily_vol = vol_map.get((out_id, chosen_sell_city), 0)
                if 0 < daily_vol < 15:
                    continue

                # BUDGET-FIRST ZERO-LEFTOVER LOOP MATH (with optional fast-liquidity cap)
                cost_per_prev_loop = (raw_req * best_raw[0] + 1.0 * best_prev[0]) + (station_fee_u / max(0.1, eff))
                max_prev_by_budget = int(budget_silver // max(1.0, cost_per_prev_loop))
                if max_prev_by_budget <= 0:
                    continue

                if fast_liq and daily_vol > 0:
                    max_out_by_liq = max(20, int(daily_vol * 0.75))
                    max_prev_by_liq = max(1, int(max_out_by_liq * eff))
                    req_prev_qty = min(max_prev_by_budget, max_prev_by_liq)
                else:
                    req_prev_qty = max_prev_by_budget

                req_raw_qty = req_prev_qty * raw_req
                actual_out_qty = max(1, int(req_prev_qty / eff))
                tot_cost = int(req_raw_qty * best_raw[0] + req_prev_qty * best_prev[0] + actual_out_qty * station_fee_u)
                while tot_cost > int(budget_silver) and req_prev_qty > 1:
                    req_prev_qty -= 1
                    req_raw_qty = req_prev_qty * raw_req
                    actual_out_qty = max(1, int(req_prev_qty / eff))
                    tot_cost = int(req_raw_qty * best_raw[0] + req_prev_qty * best_prev[0] + actual_out_qty * station_fee_u)

                if tot_cost <= 0 or tot_cost > int(budget_silver):
                    continue

                tot_prof = int(chosen_unit_prof * actual_out_qty)
                inst_tot_prof = int(inst_unit_prof * actual_out_qty) if (best_inst_sell and inst_unit_prof > 0) else 0
                if tot_prof < cfg.get("min_profit", 10000):
                    continue

                # Trips needed on chosen Mount
                mount_cap = MOUNTS.get(cfg.get("mount"), 3657) * (1.30 if cfg.get("pork_pie") else 1.0)
                total_w = req_raw_qty * item_weight(raw_id) + req_prev_qty * item_weight(prev_id)
                trips_needed = max(1, int((total_w + mount_cap - 1) // max(1.0, mount_cap)))

                worst_age = max(best_raw[4], best_prev[4], chosen_sell_age)
                conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                base_t = "⚡ فوري (0 انتظار)" if use_instant_sell else ("⚡ فوري متاح" if inst_tot_prof > 0 else estimate_sell_time(actual_out_qty, daily_vol))
                est_time = f"{base_t} ({trips_needed} نقلة)" if trips_needed > 1 else base_t
                map_path = format_multi_leg_map_route([best_raw[2], bonus_city, chosen_sell_city])

                # Return-Leg Hauler check
                return_leg_txt = ""
                if chosen_sell_city != best_raw[2]:
                    sell_c_prev = p_idx.get((prev_id, chosen_sell_city))
                    buy_c_prev = p_idx.get((prev_id, best_raw[2]))
                    if sell_c_prev and buy_c_prev:
                        p_there = sell_c_prev.get("sell_price_min") or 0
                        p_home = buy_c_prev.get("sell_price_min") or 0
                        if p_there > 0 and p_home > 0 and p_there < p_home * 0.96:
                            diff_u = int(p_home - p_there)
                            return_leg_txt = f"🔄 الرجعة المربحة: وإنت راجع من {chosen_sell_city} هات معاك {item_label(prev_id)} (أرخص بـ {diff_u:,} Silver للقطعة)!"

                raw_p_disp = best_raw[1]
                prev_p_disp = best_prev[1]
                rrr_pct = round(rrr * 100.0, 1)
                fee_tot = int(actual_out_qty * station_fee_u)

                extra_inst = ""
                if (not use_instant_sell) and best_inst_sell and inst_tot_prof > 0:
                    extra_inst = f" | ⚡ بيع فوري متاح في {best_inst_sell[1]} بـ {best_inst_sell[0]:,} (+{money(inst_tot_prof)})"

                smart_plan = (
                    f"هات {req_raw_qty:,}x {item_label(raw_id)} من {best_raw[2]} ({best_raw[3]} ≤ {raw_p_disp:,}) + "
                    f"{req_prev_qty:,}x {item_label(prev_id)} من {best_prev[2]} ({best_prev[3]} ≤ {prev_p_disp:,}) ➔ "
                    f"كرّر في {bonus_city} ({rrr_pct}% مجاني) ➔ بيع {actual_out_qty:,}x في {chosen_sell_city} ({sell_method_label}) بـ {chosen_sell_price:,}"
                )

                steps = [
                    make_step(
                        "1️⃣ اشترِ الخام (تصفير بواقي 0 Leftover)",
                        [
                            f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(item_label(raw_id))}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{req_raw_qty:,}')} حتة</b>",
                            f"<b>المدينة:</b> {ltr(best_raw[2])}  |  <b>السعر:</b> <b style='color:#38BDF8;'>{ltr(f'≤ {raw_p_disp:,} Silver')}</b>",
                            f"<b>طريقة الشراء:</b> {buy_mode_ar(best_raw[3])}",
                        ],
                        color="#38BDF8", copy=item_en_name(raw_id), btn="📋 انسخ اسم الخام", copy2=str(req_raw_qty), btn2="📋 انسخ الكمية"
                    ),
                    make_step(
                        "2️⃣ اشترِ المادة المساعدة",
                        [
                            f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(item_label(prev_id))}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{req_prev_qty:,}')} حتة</b> (نسبة {ltr(f'{raw_req}:1')} = 0 بواقي)",
                            f"<b>المدينة:</b> {ltr(best_prev[2])}  |  <b>السعر:</b> <b style='color:#38BDF8;'>{ltr(f'≤ {prev_p_disp:,} Silver')}</b>",
                            f"<b>طريقة الشراء:</b> {buy_mode_ar(best_prev[3])}",
                        ],
                        color="#38BDF8", copy=item_en_name(prev_id), btn="📋 انسخ المساعد", copy2=str(req_prev_qty), btn2="📋 انسخ الكمية"
                    ),
                    make_step(
                        f"3️⃣ التكرير في {ltr(bonus_city)}",
                        [
                            f"كرّر الخام في محطة <b>{ltr(bonus_city)}</b> (بونص استرجاع <b style='color:#4ADE80;'>{ltr(f'{rrr_pct}%')}</b> مجاني — كرّر الراجع لحد ما الشنطة تصفّر)",
                            f"ضريبة المحطة المحسوبة: <b>{ltr(money(fee_tot))}</b> (عند {ltr(f'Fee={usage_fee}')})  |  إجمالي الإنتاج: <b style='color:#FACC15;'>{ltr(f'~{actual_out_qty:,}')} حتة {ltr(item_label(out_id))}</b>",
                        ],
                        color="#C084FC"
                    ),
                    make_step(
                        f"4️⃣ بيع الناتج في {ltr(chosen_sell_city)}",
                        [
                            f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(item_label(out_id))}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{actual_out_qty:,}')} حتة</b>",
                            f"<b>طريقة البيع:</b> {sell_mode_ar(use_instant_sell, chosen_sell_city)}",
                            f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{chosen_sell_price:,} Silver')}</b> للقطعة" + (f"<br>• <span style='color:#4ADE80;'>بديل كاش فوري متاح في {ltr(best_inst_sell[1])} بـ {ltr(f'{best_inst_sell[0]:,}')} (+{ltr(money(inst_tot_prof))})</span>" if (not use_instant_sell and best_inst_sell and inst_tot_prof > 0) else ""),
                        ],
                        color="#4ADE80", copy=item_en_name(out_id), btn="📋 اسم الناتج", copy2=str(chosen_sell_price), btn2="📋 سعر البيع"
                    ),
                ]
                if return_leg_txt:
                    steps.append(make_step("5️⃣ نصيحة الرجعة المربحة (اختياري)", [return_leg_txt], color="#FACC15", copy=item_en_name(prev_id), btn="📋 خام الرجعة"))

                cargo_parts = [f"🧠 {smart_plan}"]
                if return_leg_txt:
                    cargo_parts.append(return_leg_txt)

                out.append({
                    "id": str(uuid.uuid4()), "type": "REFINE", "res_key": res_key,
                    "score": score_deal(tot_prof, roi, conf_num, worst_age) * (1.25 if (use_instant_sell or inst_tot_prof > 0) else 1.0),
                    "item_id": out_id, "raw_id": raw_id, "prev_id": prev_id,
                    "tier": t, "enchant": e, "raw_req": raw_req, "rrr": rrr, "rrr_pct": rrr_pct,
                    "usage_fee": usage_fee, "station_fee_u": station_fee_u,
                    "raw_price": raw_p_disp, "prev_price": prev_p_disp,
                    "raw_method": best_raw[3], "prev_method": best_prev[3],
                    "sell_setup": sell_setup, "is_instant_sell": use_instant_sell,
                    "req_raw_qty": req_raw_qty, "req_prev_qty": req_prev_qty,
                    "bo_raw_price": bo_only[1] if bo_only else raw_p_disp,
                    "bo_city": bo_only[2] if bo_only else best_raw[2],
                    "item_label": item_label(out_id), "copy_name": item_en_name(raw_id), "copy_price": str(chosen_sell_price),
                    "buy_city": best_raw[2], "prev_city": best_prev[2], "refine_city": bonus_city, "sell_city": chosen_sell_city,
                    "route_display": f"🛒 {best_raw[2]} ➔ ⚙️ {bonus_city} ➔ 💰 {chosen_sell_city}", "map_route": map_path,
                    "smart_plan": smart_plan, "instant_sell_profit": inst_tot_prof,
                    "qty": actual_out_qty, "sell_price": chosen_sell_price, "cost": tot_cost,
                    "profit": tot_prof, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
                    "daily_vol": daily_vol, "conf_str": conf_str, "est_time": est_time,
                    "cargo": RLM("  |  ".join(cargo_parts)),
                    "steps": steps,
                })
    return filter_diversity(out)


def build_refining_portfolio(refines: list[dict], cfg: dict) -> dict | None:
    """Auto-Portfolio Splitter: Splits user's Silver across Top 4 Refining tiers into 1 combined zero-leftover plan."""
    if not refines:
        return None
    budget = int(cfg.get("silver", 2_000_000))
    picked, seen = [], set()
    for d in refines:
        if d["item_id"] not in seen and d.get("profit", 0) > 0:
            picked.append(d)
            seen.add(d["item_id"])
        if len(picked) >= 4:
            break
    if not picked:
        return None

    per_slot = budget / len(picked)
    steps, labels = [], []
    tot_cost = tot_profit = tot_qty = 0

    for idx, d in enumerate(picked, 1):
        scale = min(1.0, per_slot / max(1, d["cost"]))
        p_qty = max(1, int(d["req_prev_qty"] * scale))
        r_qty = p_qty * d.get("raw_req", 2)
        ratio = p_qty / max(1, d["req_prev_qty"])
        out_qty = max(1, int(d["qty"] * ratio))
        c_slot = int(d["cost"] * ratio)
        pr_slot = int(d["profit"] * ratio)
        tot_cost += c_slot
        tot_profit += pr_slot
        tot_qty += out_qty
        labels.append(d["item_label"])

        steps.append({
            "html": (
                f"<b style='color:#38BDF8;'>الخط {idx} (<span dir='ltr'>{d['item_label']}</span>):</b><br>"
                f"• <b>اشترِ الخام:</b> <b dir='ltr' style='color:#FACC15;'>{r_qty:,}</b> حتة <b dir='ltr'>{item_label(d['raw_id'])}</b> من <b dir='ltr'>{d['buy_city']}</b> بسعر <b dir='ltr'>≤ {d['raw_price']:,} Silver</b><br>"
                f"• <b>اشترِ المساعد:</b> <b dir='ltr' style='color:#FACC15;'>{p_qty:,}</b> حتة <b dir='ltr'>{item_label(d['prev_id'])}</b> من <b dir='ltr'>{d.get('prev_city', d['buy_city'])}</b> بسعر <b dir='ltr'>≤ {d['prev_price']:,} Silver</b><br>"
                f"• <b>كرّر في <span dir='ltr'>{d['refine_city']}</span> وبيع في <span dir='ltr'>{d['sell_city']}</span>:</b> <b dir='ltr'>{out_qty:,}</b> حتة بسعر <b dir='ltr' style='color:#4ADE80;'>{d['sell_price']:,} Silver</b> ➔ صافي الربح: <b dir='ltr' style='color:#4ADE80;'>+{money(pr_slot)}</b>"
            ),
            "text": f"الخط {idx}: {d['item_label']}",
            "copy": item_en_name(d["raw_id"]), "btn": "📋 اسم الخام",
            "copy2": str(d["sell_price"]), "btn2": "📋 سعر البيع",
        })

    roi = (tot_profit / max(1, tot_cost)) * 100.0
    return {
        "id": str(uuid.uuid4()), "type": "PORTFOLIO",
        "item_id": "PORTFOLIO_REFINE",
        "item_label": f"🧠 محفظة تكرير ({len(picked)} خطوط: " + " + ".join(labels[:2]) + ("..." if len(labels) > 2 else "") + ")",
        "copy_name": picked[0]["copy_name"], "copy_price": str(picked[0]["sell_price"]),
        "buy_city": picked[0]["buy_city"], "sell_city": picked[0]["sell_city"],
        "route_display": f"🧠 توزيع {money(tot_cost)} على {len(picked)} خطوط تكرير",
        "map_route": f"شراء مجمّع ➔ تكرير في {picked[0]['refine_city']} ➔ بيع",
        "qty": tot_qty, "sell_price": picked[0]["sell_price"],
        "cost": tot_cost, "profit": tot_profit, "roi": roi,
        "conf_num": min(d.get("conf_num", 70) for d in picked),
        "worst_age": max(d.get("worst_age", 30) for d in picked),
        "daily_vol": min(d.get("daily_vol", 100) for d in picked),
        "conf_str": f"🧠 {len(picked)} صفقات مجمّعة", "est_time": "⚡ توزيع ذكي",
        "cargo": RLM(f"🧠 تم تقسيم رأس مالك ({money(budget)}) على أقوى {len(picked)} خطوط تكرير (0 بواقي) — إجمالي المكسب +{money(tot_profit)}!"),
        "steps": steps,
    }


def scan_quick_flips(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    p_idx, out = build_price_index(rows, cities), []
    tax, setup = 0.04 if cfg.get("premium") else 0.08, 0.025
    max_age = int(cfg.get("max_age_min", 180))
    avg_p_map = cfg.get("_avg_price_map", {})

    by_item = {}
    for (item, c), r in p_idx.items():
        if parse_iid(item)[1] in CRAFT_RECIPES:
            continue
        by_item.setdefault(item, []).append(r)

    for item_id, rr in by_item.items():
        w = item_weight(item_id)
        for a in rr:
            if cfg.get("current_city") != "All" and a["city"] != cfg.get("current_city"):
                continue
            buy, aa = a.get("sell_price_min") or 0, a.get("_sell_age_min", 999999)
            if buy <= 0 or aa > max_age:
                continue

            for b in rr:
                if a["city"] == b["city"]:
                    continue
                raw_sell, ba = b.get("sell_price_min") or 0, b.get("_sell_age_min", 999999)
                if raw_sell <= 0 or ba > max_age:
                    continue
                sell = realistic_sell_price(int(raw_sell), avg_p_map.get((item_id, b["city"]), 0))
                net_unit = sell * (1.0 - tax - setup) - buy
                if net_unit <= 0 or (roi := (net_unit / buy) * 100.0) > 120.0:
                    continue

                daily_vol = vol_map.get((item_id, b["city"]), 0)
                if 0 < daily_vol < 20:
                    continue
                qty, load_pct = get_trade_limits(cfg, buy, w, daily_vol)
                if qty > 0 and (total_profit := int(net_unit * qty)) >= cfg.get("min_profit", 10000) and roi >= cfg.get("min_roi", 4.0):
                    worst_age = max(aa, ba)
                    conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                    lbl, est_time = item_label(item_id), estimate_sell_time(qty, daily_vol)
                    safe_path = format_safe_route(a["city"], b["city"])
                    map_path = format_safe_map_route(a["city"], b["city"])
                    cargo_advice = f"عندك مساحة فاضية {100-load_pct:.0f}% في الدابة — تقدر تدمج صفقة تانية!" if load_pct < 85 else "الدابة مليانة."
                    out.append({
                        "id": str(uuid.uuid4()), "type": "FLIP", "score": score_deal(total_profit, roi, conf_num, worst_age),
                        "item_id": item_id, "item_label": lbl, "copy_name": item_en_name(item_id), "copy_price": str(sell),
                        "buy_city": a["city"], "sell_city": b["city"], "route_display": safe_path, "map_route": map_path,
                        "qty": qty, "sell_price": sell, "cost": int(buy * qty), "sell_setup": setup,
                        "profit": total_profit, "roi": roi, "conf_num": conf_num, "worst_age": worst_age, "daily_vol": daily_vol, "conf_str": conf_str, "est_time": est_time, "cargo": RLM(cargo_advice),
                        "steps": [
                            make_step(
                                f"1️⃣ الشراء من ماركت {ltr(a['city'])}",
                                [
                                    f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(lbl)}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{qty:,}')} حتة</b>",
                                    f"<b>طريقة الشراء:</b> {buy_mode_ar('Instant Buy')} بسعر <b style='color:#38BDF8;'>{ltr(f'≤ {buy:,} Silver')}</b> للقطعة",
                                ],
                                color="#38BDF8", copy=item_en_name(item_id), btn="📋 انسخ الاسم", copy2=str(qty), btn2="📋 انسخ الكمية"
                            ),
                            make_step(
                                f"2️⃣ النقل الآمن إلى {ltr(b['city'])}",
                                [
                                    f"<b>خط السير:</b> <b style='color:#FACC15;'>{ltr(map_path)}</b> (وزن الشحنة {ltr(f'{load_pct:.0f}%')} من الدابة)",
                                ],
                                color="#C084FC"
                            ),
                            make_step(
                                f"3️⃣ البيع في ماركت {ltr(b['city'])}",
                                [
                                    f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(lbl)}</b> ({ltr(f'{qty:,}')} حتة)",
                                    f"<b>طريقة البيع:</b> {sell_mode_ar(False)}",
                                    f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{sell:,} Silver')}</b> للقطعة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(total_profit)}')}</b>",
                                ],
                                color="#4ADE80", copy=str(sell), btn="📋 سعر البيع"
                            ),
                        ],
                    })
    return filter_diversity(out)


def scan_buy_order_snipes(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    p_idx, out = build_price_index(rows, cities), []
    tax, setup = 0.04 if cfg.get("premium") else 0.08, 0.025
    max_age = int(cfg.get("max_age_min", 180))
    avg_p_map = cfg.get("_avg_price_map", {})

    by_item = {}
    for (item, c), r in p_idx.items():
        if parse_iid(item)[1] in CRAFT_RECIPES:
            continue
        by_item.setdefault(item, []).append(r)

    for item_id, rr in by_item.items():
        w = item_weight(item_id)
        for a in rr:
            if cfg.get("current_city") != "All" and a["city"] != cfg.get("current_city"):
                continue
            bid, ba = a.get("buy_price_max") or 0, a.get("_buy_age_min", 999999)
            if bid <= 0 or ba > max_age:
                continue
            bid_cost = (bid + 1) * (1.0 + setup)

            for b in rr:
                raw_ask, aa = b.get("sell_price_min") or 0, b.get("_sell_age_min", 999999)
                if raw_ask <= 0 or aa > max_age:
                    continue
                ask = realistic_sell_price(int(raw_ask), avg_p_map.get((item_id, b["city"]), 0))
                net = ask * (1.0 - tax - setup) - bid_cost
                if net <= 0 or (roi := (net / bid_cost) * 100.0) > 120.0:
                    continue

                daily_vol = vol_map.get((item_id, b["city"]), 0)
                if 0 < daily_vol < 20:
                    continue
                qty, _ = get_trade_limits(cfg, bid_cost, w, daily_vol)
                if qty > 0 and (tot_prof := int(net * qty)) >= cfg.get("min_profit", 10000) and roi >= max(5.0, cfg.get("min_roi", 4.0)):
                    worst_age = max(ba, aa)
                    conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                    lbl, est_time = item_label(item_id), estimate_sell_time(qty, daily_vol)
                    safe_path = format_safe_route(a["city"], b["city"])
                    map_path = format_safe_map_route(a["city"], b["city"])
                    out.append({
                        "id": str(uuid.uuid4()), "type": "SNIPE", "score": score_deal(tot_prof, roi, conf_num, worst_age),
                        "item_id": item_id, "item_label": lbl, "copy_name": item_en_name(item_id), "copy_price": str(ask),
                        "buy_city": a["city"], "sell_city": b["city"], "route_display": safe_path, "map_route": map_path,
                        "qty": qty, "sell_price": ask, "cost": int(bid_cost * qty), "sell_setup": setup,
                        "profit": tot_prof, "roi": roi, "conf_num": conf_num, "worst_age": worst_age, "daily_vol": daily_vol, "conf_str": conf_str, "est_time": est_time, "cargo": "",
                        "steps": [
                            make_step(
                                f"1️⃣ حط أمر شراء في ماركت {ltr(a['city'])}",
                                [
                                    f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(lbl)}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{qty:,}')} حتة</b>",
                                    f"<b>طريقة الشراء:</b> {buy_mode_ar('Buy Order')} بسعر <b style='color:#38BDF8;'>{ltr(f'{bid+1:,} Silver')}</b> للقطعة",
                                ],
                                color="#FACC15", copy=item_en_name(item_id), btn="📋 انسخ الاسم", copy2=str(bid+1), btn2="📋 سعر Buy Order"
                            ),
                            make_step(
                                f"2️⃣ بعد ما الطلب يتملّى ➔ انقل لـ {ltr(b['city'])}",
                                [
                                    f"<b>خط السير الآمن:</b> <b style='color:#FACC15;'>{ltr(map_path)}</b>",
                                ],
                                color="#C084FC"
                            ),
                            make_step(
                                f"3️⃣ البيع في ماركت {ltr(b['city'])}",
                                [
                                    f"<b>طريقة البيع:</b> {sell_mode_ar(False)}",
                                    f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{ask:,} Silver')}</b> للقطعة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(tot_prof)}')}</b>",
                                ],
                                color="#4ADE80", copy=str(ask), btn="📋 سعر البيع"
                            ),
                        ],
                    })
    return filter_diversity(out)


def scan_crafting_ops(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str], include_leveling: bool = True) -> list[dict]:
    """Gear & Accessory Crafting for Profit & Spec Leveling (supports optional Black Market selling!)."""
    all_cities = list(cities) + (["Black Market"] if cfg.get("enable_black_market") else [])
    p_idx, out = build_price_index(rows, all_cities), []
    tax, setup = 0.04 if cfg.get("premium") else 0.08, 0.025
    rrr = CRAFT_BONUS_WITH_FOCUS if cfg.get("use_focus") else CRAFT_BONUS_NO_FOCUS
    eff = 1.0 - rrr
    max_age = int(cfg.get("max_age_min", 180))
    cur_city = cfg.get("current_city", "All")
    avg_p_map = cfg.get("_avg_price_map", {})

    craft_lvl = cfg.get("craft_level", "T4 فقط (من الصفر)")
    allowed_tiers = (4, 5, 6) if "T6" in craft_lvl else ((4, 5) if "T5" in craft_lvl else (4,))
    craft_cat = cfg.get("craft_category", "الكل")
    fame_by_tier = {4: 360, 5: 1080, 6: 3240}

    for base_code, (en_name, cat_name, bonus_city, w, mats) in CRAFT_RECIPES.items():
        if craft_cat != "الكل" and craft_cat.lower() not in cat_name.lower():
            continue
        for t in allowed_tiers:
            for e in (0, 1, 2):
                out_id = craft_iid(base_code, t, e)

                # Evaluate realistic sell price per city (and Black Market buy_price_max if enabled!)
                sell_opts = []
                for c in cities:
                    r = p_idx.get((out_id, c))
                    if r and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age:
                        rp = realistic_sell_price(int(r["sell_price_min"]), avg_p_map.get((out_id, c), 0))
                        sell_opts.append((rp, c, r["_sell_age_min"], setup))
                if cfg.get("enable_black_market"):
                    bm = p_idx.get((out_id, "Black Market"))
                    if bm and (bm.get("buy_price_max") or 0) > 0 and bm.get("_buy_age_min", 999999) <= max_age:
                        sell_opts.append((int(bm["buy_price_max"]), "Black Market", bm["_buy_age_min"], 0.0))

                if not sell_opts:
                    continue
                sell_price, sell_city, sell_age, used_setup = max(sell_opts, key=lambda x: x[0] * (1.0 - tax - x[3]))

                mat_plan, total_mat_cost_unit, worst_age, missing_mat = [], 0.0, sell_age, False
                for mat_code, req_qty in mats:
                    m_id = iid(mat_code, t, e)
                    best_m = min(
                        [(r.get("sell_price_min"), c, r.get("_sell_age_min", 999999))
                         for c in cities if (r := p_idx.get((m_id, c)))
                         and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age],
                        default=None
                    )
                    if not best_m:
                        missing_mat = True
                        break
                    m_price, m_city, m_age = best_m
                    worst_age = max(worst_age, m_age)
                    total_mat_cost_unit += (req_qty * m_price) * eff
                    mat_plan.append((m_id, m_city, m_price, req_qty))

                if missing_mat:
                    continue
                if cur_city != "All" and cur_city not in ([m[1] for m in mat_plan] + [bonus_city, sell_city]):
                    continue

                station_fee = calc_station_fee_unit(t, e, int(cfg.get("usage_fee", 400))) * 1.5
                unit_cost = total_mat_cost_unit + station_fee
                net_rev = sell_price * (1.0 - tax - used_setup)

                # Exact Albion Crafting Fame per unit + Full Journals Multiplier!
                total_mat_units = sum(req_qty for _, req_qty in mats)
                unit_fame = total_mat_units * 11.25 * (2 ** max(0, t - 4)) * (2 ** e)
                j_empty_cost_u = 0.0
                j_profit_u = 0.0
                j_meta = None
                if cfg.get("use_journals", True) and t in JOURNAL_FAME_REQ:
                    j_type = craft_journal_type(cat_name)
                    j_empty_id = f"T{t}_JOURNAL_{j_type}_EMPTY"
                    j_full_id = f"T{t}_JOURNAL_{j_type}_FULL"
                    j_e_opts = [(r.get("sell_price_min"), c) for c in cities if (r := p_idx.get((j_empty_id, c))) and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age]
                    j_f_opts = [(realistic_sell_price(int(r["sell_price_min"]), avg_p_map.get((j_full_id, c), 0)), c) for c in cities if (r := p_idx.get((j_full_id, c))) and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age]
                    if j_e_opts and j_f_opts:
                        je_p, je_c = min(j_e_opts, key=lambda x: x[0])
                        jf_p, jf_c = max(j_f_opts, key=lambda x: x[0])
                        j_net_one = jf_p * (1.0 - tax - setup) - je_p
                        if j_net_one > 0:
                            j_per_item = unit_fame / float(JOURNAL_FAME_REQ[t])
                            j_empty_cost_u = je_p * j_per_item
                            j_profit_u = j_net_one * j_per_item
                            j_meta = (j_empty_id, j_full_id, je_p, je_c, jf_p, jf_c, j_per_item)

                eff_unit_cost = unit_cost + j_empty_cost_u
                unit_profit = (net_rev - unit_cost) + j_profit_u
                roi = (unit_profit / max(1.0, eff_unit_cost)) * 100.0
                if roi > 135.0:
                    continue
                if unit_profit <= 0 and (not include_leveling or roi < -12.0):
                    continue

                daily_vol = vol_map.get((out_id, sell_city), 0)
                if 0 < daily_vol < 10:
                    continue
                qty, _ = get_trade_limits(cfg, eff_unit_cost, w, daily_vol, max_cap_default=60)
                qty = min(qty, 150)
                if qty <= 0:
                    continue

                tot_profit, tot_cost = int(unit_profit * qty), int(eff_unit_cost * qty)
                j_tot_bonus = int(j_profit_u * qty)
                est_fame = int(unit_fame * qty)
                conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                est_time = "☠️ كاش Black Market" if sell_city == "Black Market" else estimate_sell_time(qty, daily_vol)

                first_mat_city = mat_plan[0][1]
                if sell_city == "Black Market":
                    safe_path = f"{first_mat_city} ➔ {bonus_city} ➔ ☠️ Black Market (Caerleon)"
                    map_path = f"⚠️ {bonus_city} ➔ Red Zone ➔ Caerleon (وقت Bandit Assault)"
                else:
                    safe_path = format_multi_leg_route([first_mat_city, bonus_city, sell_city])
                    map_path = format_multi_leg_map_route([first_mat_city, bonus_city, sell_city])

                j_tag = f" + 📓 {money(j_tot_bonus)}" if (j_meta and j_tot_bonus >= 5000) else ""
                mode_badge = ("☠️ BM ربح ضخم" if (sell_city == "Black Market" and tot_profit > 0) else ("💰 ربح + تلفيل" if tot_profit > 0 else "🎓 تلفيل Spec سريع")) + j_tag

                steps, step_num = [], 1
                for m_id, m_city, m_price, req_qty in mat_plan:
                    buy_m_qty = max(1, int(round(qty * req_qty * eff)))
                    steps.append(make_step(
                        f"{step_num}️⃣ اشترِ خام الكرافت من {ltr(m_city)}",
                        [
                            f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(item_label(m_id))}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{buy_m_qty:,}')} حتة</b>",
                            f"<b>طريقة الشراء:</b> {buy_mode_ar('Instant Buy')} بسعر <b style='color:#38BDF8;'>{ltr(f'≤ {m_price:,} Silver')}</b>",
                        ],
                        color="#38BDF8", copy=item_en_name(m_id), btn="📋 انسخ الخام", copy2=str(buy_m_qty), btn2="📋 الكمية"
                    ))
                    step_num += 1
                if j_meta and j_tot_bonus >= 5000:
                    je_id, jf_id, je_p, je_c, jf_p, jf_c, j_per_item = j_meta
                    j_cnt = max(1, int(round(j_per_item * qty)))
                    steps.append(make_step(
                        f"{step_num}️⃣ مضاعف الـ Journals 📓 (زيادة +{ltr(money(j_tot_bonus))})",
                        [
                            f"<b>خد معاك في الشنطة:</b> <b style='color:#FACC15;'>{ltr(f'{j_cnt:,}')}x {ltr(item_label(je_id))}</b> (اشترِ من {ltr(je_c)} بـ {ltr(f'≤ {je_p:,}')})",
                            f"<b>بعد ما يتمّلوا أوتوماتيك:</b> بيعهم {sell_mode_ar(False)} في <b>{ltr(jf_c)}</b> بسعر <b style='color:#4ADE80;'>{ltr(f'{jf_p:,} Silver')}</b>",
                        ],
                        color="#FACC15", copy=item_en_name(je_id), btn="📋 انسخ Journal"
                    ))
                    step_num += 1
                steps.append(make_step(
                    f"{step_num}️⃣ الكرافت في مدينة البونص {ltr(bonus_city)}",
                    [
                        f"اعمل <b>Craft</b> لـ <b style='color:#FACC15;'>{ltr(f'{qty:,}')} قطعة</b> من <b style='color:#FFFFFF;'>{ltr(item_label(out_id))}</b> (استرجاع {ltr(f'{rrr*100:.1f}%')})",
                        f"<b>خط السير:</b> <b style='color:#FACC15;'>{ltr(map_path)}</b>",
                    ],
                    color="#C084FC"
                ))
                step_num += 1
                steps.append(make_step(
                    f"{step_num}️⃣ البيع في {ltr(sell_city)}",
                    [
                        f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(item_label(out_id))}</b> ({ltr(f'{qty:,}')} قطعة)",
                        f"<b>طريقة البيع:</b> {sell_mode_ar(sell_city == 'Black Market', sell_city)}",
                        f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{sell_price:,} Silver')}</b> للقطعة",
                    ],
                    color="#4ADE80", copy=item_en_name(out_id), btn="📋 اسم القطعة", copy2=str(sell_price), btn2="📋 سعر البيع"
                ))

                deal_score = score_deal(max(1000, tot_profit), max(0.0, roi), conf_num, worst_age) if tot_profit > 0 else (est_fame * 0.1)
                out.append({
                    "id": str(uuid.uuid4()), "type": "CRAFT", "score": deal_score,
                    "item_id": out_id, "item_label": item_label(out_id), "category": cat_name,
                    "copy_name": item_en_name(mat_plan[0][0]), "copy_price": str(sell_price),
                    "buy_city": first_mat_city, "craft_city": bonus_city, "sell_city": sell_city,
                    "route_display": safe_path, "map_route": map_path, "qty": qty, "sell_price": sell_price,
                    "cost": tot_cost, "profit": tot_profit, "roi": roi, "est_fame": est_fame, "sell_setup": used_setup,
                    "mode_badge": mode_badge, "conf_num": conf_num, "worst_age": worst_age, "daily_vol": daily_vol, "conf_str": conf_str, "est_time": est_time,
                    "cargo": RLM(f"{mode_badge} | +{est_fame:,} Fame | بونص: {bonus_city}"),
                    "steps": steps,
                })
    return filter_diversity(out, limit_per_item=1)


def scan_instant_to_instant(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """INSTANT-TO-INSTANT (Zero-Wait Cash) + Optional Caerleon Black Market Instant Runs!"""
    sell_cities = list(cities) + (["Black Market"] if cfg.get("enable_black_market") else [])
    p_idx, out = build_price_index(rows, sell_cities), []
    tax = 0.04 if cfg.get("premium") else 0.08
    max_age = int(cfg.get("max_age_min", 180))

    by_item = {}
    for (item, c), r in p_idx.items():
        if "_RUNE" in item or "_SOUL" in item:
            continue
        by_item.setdefault(item, []).append(r)

    for item_id, rr in by_item.items():
        w = item_weight(item_id)
        for a in rr:
            if a["city"] == "Black Market":
                continue
            if cfg.get("current_city") != "All" and a["city"] != cfg.get("current_city"):
                continue
            buy, aa = a.get("sell_price_min") or 0, a.get("_sell_age_min", 999999)
            if buy <= 0 or aa > max_age:
                continue

            for b in rr:
                if a["city"] == b["city"]:
                    continue
                inst_sell, ba = b.get("buy_price_max") or 0, b.get("_buy_age_min", 999999)
                if inst_sell <= 0 or ba > max_age:
                    continue

                net_unit = inst_sell * (1.0 - tax) - buy
                if net_unit <= 0:
                    continue
                roi = (net_unit / buy) * 100.0
                if roi > 130.0:
                    continue

                daily_vol = vol_map.get((item_id, b["city"]), 0)
                if 0 < daily_vol < 15:
                    continue

                qty, load_pct = get_trade_limits(cfg, buy, w, daily_vol, max_cap_default=500)
                if qty <= 0:
                    continue
                total_profit = int(net_unit * qty)
                if total_profit < cfg.get("min_profit", 10000) or roi < max(3.0, cfg.get("min_roi", 4.0) * 0.75):
                    continue

                worst_age = max(aa, ba)
                conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                lbl = item_label(item_id)
                is_bm = (b["city"] == "Black Market")
                safe_path = f"⚠️ {a['city']} ➔ ☠️ Black Market (Caerleon)" if is_bm else format_safe_route(a["city"], b["city"])
                map_path = f"⚠️ {a['city']} ➔ Red Zone ➔ Caerleon (انقل وقت Bandit Assault!)" if is_bm else format_safe_map_route(a["city"], b["city"])

                out.append({
                    "id": str(uuid.uuid4()), "type": "INSTANT",
                    "score": score_deal(total_profit, roi, conf_num, worst_age) * (1.5 if is_bm else 1.35),
                    "item_id": item_id, "item_label": ("☠️ " + lbl) if is_bm else lbl,
                    "copy_name": item_en_name(item_id), "copy_price": str(inst_sell),
                    "buy_city": a["city"], "sell_city": b["city"], "route_display": safe_path, "map_route": map_path,
                    "qty": qty, "sell_price": inst_sell, "cost": int(buy * qty), "sell_setup": 0.0,
                    "profit": total_profit, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
                    "daily_vol": daily_vol, "conf_str": ("☠️ BM " + conf_str) if is_bm else conf_str,
                    "est_time": "☠️ كاش فوري BM" if is_bm else "⚡ فوري (0 انتظار)",
                    "cargo": RLM(f"⚡ بيع فوري (بدون 2.5% Setup) في {b['city']} — الكاش في جيبك فوراً!"),
                    "steps": [
                        make_step(
                            f"1️⃣ شراء فوري من {ltr(a['city'])}",
                            [
                                f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(lbl)}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{qty:,}')} حتة</b>",
                                f"<b>طريقة الشراء:</b> {buy_mode_ar('Instant Buy')} بسعر <b style='color:#38BDF8;'>{ltr(f'≤ {buy:,} Silver')}</b> للقطعة",
                            ],
                            color="#38BDF8", copy=item_en_name(item_id), btn="📋 انسخ الاسم", copy2=str(qty), btn2="📋 انسخ الكمية"
                        ),
                        make_step(
                            f"2️⃣ سافر إلى {ltr(b['city'])}",
                            [
                                f"<b>الطريق:</b> <b style='color:#FACC15;'>{ltr(map_path)}</b> (الحمولة {ltr(f'{load_pct:.0f}%')} من الدابة)",
                            ],
                            color="#C084FC"
                        ),
                        make_step(
                            f"3️⃣ بيع فوري في {ltr(b['city'])} (0 انتظار!)",
                            [
                                f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(lbl)}</b> ({ltr(f'{qty:,}')} حتة)",
                                f"<b>طريقة البيع:</b> {sell_mode_ar(True, b['city'])}",
                                f"<b>السعر المتوقع:</b> <b style='color:#4ADE80;'>{ltr(f'{inst_sell:,} Silver')}</b> للقطعة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(total_profit)}')}</b>",
                            ],
                            color="#4ADE80", copy=str(inst_sell), btn="📋 سعر البيع"
                        ),
                    ],
                })
    return filter_diversity(out, limit_per_item=2)


def scan_enchanting_ops(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """ENCHANTING RADAR (Runes & Souls at Artifact Foundry — Same City, Zero Travel!)."""
    p_idx, out = build_price_index(rows, cities), []
    tax, setup = 0.04 if cfg.get("premium") else 0.08, 0.025
    max_age = int(cfg.get("max_age_min", 180))
    cur_city = cfg.get("current_city", "All")
    avg_p_map = cfg.get("_avg_price_map", {})

    for city in cities:
        if cur_city != "All" and city != cur_city:
            continue
        for t in (4, 5, 6):
            rune_row = p_idx.get((f"T{t}_RUNE", city))
            soul_row = p_idx.get((f"T{t}_SOUL", city))
            for base_code, (en_name, cat_name, _, w, _) in CRAFT_RECIPES.items():
                mat_req = enchant_mat_qty(base_code)
                for e_from, e_to, mat_id, mat_row in [(0, 1, f"T{t}_RUNE", rune_row), (1, 2, f"T{t}_SOUL", soul_row)]:
                    if not mat_row:
                        continue
                    mat_price, mat_age = mat_row.get("sell_price_min") or 0, mat_row.get("_sell_age_min", 999999)
                    if mat_price <= 0 or mat_age > max_age:
                        continue

                    src_id, dst_id = craft_iid(base_code, t, e_from), craft_iid(base_code, t, e_to)
                    src_row, dst_row = p_idx.get((src_id, city)), p_idx.get((dst_id, city))
                    if not (src_row and dst_row):
                        continue
                    src_buy, src_age = src_row.get("sell_price_min") or 0, src_row.get("_sell_age_min", 999999)
                    if src_buy <= 0 or src_age > max_age:
                        continue

                    unit_cost = src_buy + (mat_req * mat_price)
                    dst_inst, dst_inst_age = dst_row.get("buy_price_max") or 0, dst_row.get("_buy_age_min", 999999)
                    dst_order_raw, dst_order_age = dst_row.get("sell_price_min") or 0, dst_row.get("_sell_age_min", 999999)
                    dst_order = realistic_sell_price(int(dst_order_raw), avg_p_map.get((dst_id, city), 0)) if dst_order_raw > 0 else 0

                    inst_profit_u = (dst_inst * (1.0 - tax) - unit_cost) if (dst_inst > 0 and dst_inst_age <= max_age) else -1
                    order_profit_u = (dst_order * (1.0 - tax - setup) - unit_cost) if (dst_order > 0 and dst_order_age <= max_age) else -1

                    if inst_profit_u > 0:
                        sell_price, unit_profit, sell_age, used_setup = dst_inst, inst_profit_u, dst_inst_age, 0.0
                        sell_mode = "⚡ بيع فوري (0 انتظار)"
                        sell_step_txt = f"4) اعمل Sell فوري (Buy Order) في {city} على سعر {sell_price:,} Silver واقبض فوراً!"
                    elif order_profit_u > 0:
                        sell_price, unit_profit, sell_age, used_setup = dst_order, order_profit_u, dst_order_age, setup
                        sell_mode = "📦 Sell Order (نفس المدينة)"
                        sell_step_txt = f"4) اعرضهم Sell Order في {city} بسعر: {sell_price:,} Silver."
                    else:
                        continue

                    roi = (unit_profit / max(1, unit_cost)) * 100.0
                    if roi > 120.0 or roi < cfg.get("min_roi", 4.0):
                        continue

                    daily_vol = vol_map.get((dst_id, city), 0)
                    # FIX #1: Never kill real Enchanting deals when history volume is temporarily missing!
                    if 0 < daily_vol < 10:
                        continue

                    qty, _ = get_trade_limits(cfg, unit_cost, w, daily_vol, max_cap_default=25)
                    qty = min(qty, 40)
                    if qty <= 0:
                        continue
                    tot_profit = int(unit_profit * qty)
                    if tot_profit < cfg.get("min_profit", 10000):
                        continue

                    worst_age = max(src_age, mat_age, sell_age)
                    conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                    tot_mats = mat_req * qty

                    out.append({
                        "id": str(uuid.uuid4()), "type": "ENCHANT",
                        "score": score_deal(tot_profit, roi, conf_num, worst_age) * (1.3 if inst_profit_u > 0 else 1.0),
                        "item_id": dst_id, "item_label": f"{item_en_name(dst_id)} [T{t}.{e_from} ➔ T{t}.{e_to}]",
                        "copy_name": item_en_name(src_id), "copy_price": str(sell_price),
                        "buy_city": city, "sell_city": city, "route_display": f"✨ نفس المدينة ({city})",
                        "map_route": f"✨ بدون سفر — Artifact Foundry في {city}",
                        "qty": qty, "sell_price": sell_price, "cost": int(unit_cost * qty), "sell_setup": used_setup,
                        "profit": tot_profit, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
                        "daily_vol": daily_vol, "conf_str": conf_str, "est_time": sell_mode,
                        "cargo": RLM(f"✨ بدون سفر! اشتري {qty:,}x T{t}.{e_from} + {tot_mats:,}x {item_en_name(mat_id)} واعمل Enchant في {city}."),
                        "steps": [
                            make_step(
                                f"1️⃣ اشترِ القطع في {ltr(city)} (بدون سفر)",
                                [
                                    f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(item_label(src_id))}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{qty:,}')} قطعة</b>",
                                    f"<b>طريقة الشراء:</b> {buy_mode_ar('Instant Buy')} بسعر <b style='color:#38BDF8;'>{ltr(f'≤ {src_buy:,} Silver')}</b>",
                                ],
                                color="#38BDF8", copy=item_en_name(src_id), btn="📋 انسخ القطعة", copy2=str(qty), btn2="📋 الكمية"
                            ),
                            make_step(
                                f"2️⃣ اشترِ الـ {ltr(item_en_name(mat_id))} في {ltr(city)}",
                                [
                                    f"<b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{tot_mats:,}')} حبة</b> ({ltr(mat_req)} لكل قطعة) بسعر <b style='color:#38BDF8;'>{ltr(f'≤ {mat_price:,} Silver')}</b>",
                                ],
                                color="#38BDF8", copy=item_en_name(mat_id), btn="📋 انسخ Rune/Soul", copy2=str(tot_mats), btn2="📋 الكمية"
                            ),
                            make_step(
                                f"3️⃣ التطوير في الـ Artifact Foundry ({ltr(city)})",
                                [f"افتح الـ <b>Artifact Foundry</b> وحوّلهم من <b>{ltr(f'T{t}.{e_from}')}</b> إلى <b>{ltr(f'T{t}.{e_to}')}</b>"],
                                color="#C084FC"
                            ),
                            make_step(
                                f"4️⃣ البيع في {ltr(city)}",
                                [
                                    f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(item_label(dst_id))}</b> ({ltr(f'{qty:,}')} قطعة)",
                                    f"<b>طريقة البيع:</b> {sell_mode_ar(inst_profit_u > 0)}",
                                    f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{sell_price:,} Silver')}</b> للقطعة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(tot_profit)}')}</b>",
                                ],
                                color="#4ADE80", copy=str(sell_price), btn="📋 سعر البيع"
                            ),
                        ],
                    })
    return filter_diversity(out, limit_per_item=2)


def build_round_trips(deals: list[dict], cfg: dict) -> list[dict]:
    travel_deals = [
        d for d in deals
        if d.get("type") in ("INSTANT", "FLIP")
        and d.get("buy_city") and d.get("sell_city")
        and d["buy_city"] != d["sell_city"]
        and d["sell_city"] != "Black Market"
        and d.get("profit", 0) > 0
    ]
    by_leg = {}
    for d in travel_deals:
        key = (d["buy_city"], d["sell_city"])
        if key not in by_leg or d["profit"] > by_leg[key]["profit"]:
            by_leg[key] = d

    seen_pairs, out = set(), []
    for (a, b), leg1 in by_leg.items():
        if (b, a) not in by_leg:
            continue
        pair_key = tuple(sorted((a, b)))
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)
        leg2 = by_leg[(b, a)]
        tot_profit = leg1["profit"] + leg2["profit"]
        tot_cost = max(leg1["cost"], leg2["cost"])
        roi = (tot_profit / max(1, tot_cost)) * 100.0
        conf_num = min(leg1.get("conf_num", 70), leg2.get("conf_num", 70))
        worst_age = max(leg1.get("worst_age", 60), leg2.get("worst_age", 60))

        u1 = int(leg1['cost'] / max(1, leg1['qty']))
        u2 = int(leg2['cost'] / max(1, leg2['qty']))
        steps = [
            {
                "html": (
                    f"<b style='color:#38BDF8;'>1️⃣ الروحة (من <span dir='ltr'>{a}</span> ➔ <span dir='ltr'>{b}</span>):</b><br>"
                    f"• <b>اشترِ في <span dir='ltr'>{a}</span>:</b> <b dir='ltr' style='color:#FACC15;'>{leg1['qty']:,}</b> حتة من <b dir='ltr'>{leg1['item_label']}</b> بسعر <b dir='ltr'>≤ {u1:,} Silver</b><br>"
                    f"• <b>بيع في <span dir='ltr'>{b}</span>:</b> بسعر <b dir='ltr' style='color:#4ADE80;'>{leg1['sell_price']:,} Silver</b> ➔ صافي الربح: <b dir='ltr' style='color:#4ADE80;'>+{money(leg1['profit'])}</b>"
                ),
                "text": f"الروحة: {leg1['item_label']}",
                "copy": leg1["copy_name"], "btn": "📋 اسم الصنف",
                "copy2": str(leg1["sell_price"]), "btn2": "📋 سعر البيع",
            },
            {
                "html": (
                    f"<b style='color:#C084FC;'>2️⃣ الرجعة (من <span dir='ltr'>{b}</span> ➔ <span dir='ltr'>{a}</span>):</b><br>"
                    f"• <b>اشترِ في <span dir='ltr'>{b}</span>:</b> <b dir='ltr' style='color:#FACC15;'>{leg2['qty']:,}</b> حتة من <b dir='ltr'>{leg2['item_label']}</b> بسعر <b dir='ltr'>≤ {u2:,} Silver</b><br>"
                    f"• <b>بيع في <span dir='ltr'>{a}</span>:</b> بسعر <b dir='ltr' style='color:#4ADE80;'>{leg2['sell_price']:,} Silver</b> ➔ صافي الربح: <b dir='ltr' style='color:#4ADE80;'>+{money(leg2['profit'])}</b>"
                ),
                "text": f"الرجعة: {leg2['item_label']}",
                "copy": leg2["copy_name"], "btn": "📋 اسم الصنف",
                "copy2": str(leg2["sell_price"]), "btn2": "📋 سعر البيع",
            },
        ]
        out.append({
            "id": str(uuid.uuid4()), "type": "ROUNDTRIP",
            "score": score_deal(tot_profit, roi, conf_num, worst_age) * 1.2,
            "item_id": f"RT_{leg1['item_id']}_{leg2['item_id']}",
            "item_label": f"🔄 {leg1['item_label']}  +  {leg2['item_label']}",
            "copy_name": leg1["copy_name"], "copy_price": str(leg1["sell_price"]),
            "buy_city": a, "sell_city": b, "route_display": f"🔄 {a} ⇄ {b} (رايح جاي)",
            "map_route": f"{a} ➔ {b} ➔ {a}", "qty": leg1["qty"] + leg2["qty"], "sell_price": leg1["sell_price"],
            "cost": tot_cost, "profit": tot_profit, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
            "daily_vol": min(leg1.get("daily_vol", 0), leg2.get("daily_vol", 0)),
            "conf_str": f"🔥 رايح جاي ({conf_num}%)", "est_time": "⚡ لفة مزدوجة",
            "cargo": RLM(f"🔄 مش هترجع فاضي! مكسب الروحة +{money(leg1['profit'])} + مكسب الرجعة +{money(leg2['profit'])}"),
            "steps": steps,
        })
    return sorted(out, key=lambda x: x["profit"], reverse=True)


def build_cargo_bundles(deals: list[dict], cfg: dict) -> list[dict]:
    mount_cap = MOUNTS.get(cfg.get("mount"), 3657) * (1.30 if cfg.get("pork_pie") else 1.0)
    usable_silver = float(cfg.get("silver", 2_000_000))
    by_route = {}
    for d in deals:
        if d.get("type") in ("INSTANT", "FLIP") and d.get("buy_city") != d.get("sell_city") and d.get("profit", 0) > 0:
            by_route.setdefault((d["buy_city"], d["sell_city"]), []).append(d)

    out = []
    for (a, b), rdeals in by_route.items():
        if len(rdeals) < 2:
            continue
        rdeals.sort(key=lambda x: x["profit"], reverse=True)
        picked, used_w, used_silver, seen_items = [], 0.0, 0, set()
        for d in rdeals:
            if d["item_id"] in seen_items:
                continue
            w = item_weight(d["item_id"]) * d["qty"]
            if used_w + w <= mount_cap and used_silver + d["cost"] <= usable_silver:
                picked.append(d)
                seen_items.add(d["item_id"])
                used_w += w
                used_silver += d["cost"]
            if len(picked) >= 4:
                break
        if len(picked) < 2:
            continue

        tot_profit, tot_cost = sum(x["profit"] for x in picked), sum(x["cost"] for x in picked)
        roi = (tot_profit / max(1, tot_cost)) * 100.0
        load_pct = min(100.0, (used_w / max(1.0, mount_cap)) * 100.0)
        conf_num = min(x.get("conf_num", 70) for x in picked)
        worst_age = max(x.get("worst_age", 60) for x in picked)

        steps = []
        for idx, x in enumerate(picked, 1):
            ux = int(x["cost"] / max(1, x["qty"]))
            steps.append({
                "html": (
                    f"<b style='color:#FACC15;'>الصنف {idx} (من <span dir='ltr'>{a}</span> ➔ <span dir='ltr'>{b}</span>):</b><br>"
                    f"• <b>اشترِ في <span dir='ltr'>{a}</span>:</b> <b dir='ltr' style='color:#FACC15;'>{x['qty']:,}</b> حتة من <b dir='ltr'>{x['item_label']}</b> بسعر <b dir='ltr'>≤ {ux:,} Silver</b><br>"
                    f"• <b>بيع في <span dir='ltr'>{b}</span>:</b> بسعر <b dir='ltr' style='color:#4ADE80;'>{x['sell_price']:,} Silver</b> ➔ صافي الربح: <b dir='ltr' style='color:#4ADE80;'>+{money(x['profit'])}</b>"
                ),
                "text": f"صنف {idx}: {x['item_label']}",
                "copy": x["copy_name"], "btn": "📋 اسم الصنف",
                "copy2": str(x["sell_price"]), "btn2": "📋 سعر البيع",
            })
        out.append({
            "id": str(uuid.uuid4()), "type": "BUNDLE", "score": score_deal(tot_profit, roi, conf_num, worst_age),
            "item_id": f"BND_{a}_{b}", "item_label": f"📦 حمولة {len(picked)} صفقات ({load_pct:.0f}% من الدابة)",
            "copy_name": picked[0]["copy_name"], "copy_price": str(picked[0]["sell_price"]),
            "buy_city": a, "sell_city": b, "route_display": f"📦 {a} ➔ {b} ({len(picked)} أصناف)",
            "map_route": format_safe_route(a, b) if b != "Black Market" else f"⚠️ {a} ➔ ☠️ Black Market",
            "qty": sum(x["qty"] for x in picked), "sell_price": picked[0]["sell_price"],
            "cost": tot_cost, "profit": tot_profit, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
            "daily_vol": min(x.get("daily_vol", 0) for x in picked),
            "conf_str": f"📦 حمولة {load_pct:.0f}%", "est_time": "⚡ نقلة واحدة",
            "cargo": RLM(f"📦 املى الدابة في نقلة واحدة: {len(picked)} صفقات على خط {a} ➔ {b} بإجمالي مكسب +{money(tot_profit)}!"),
            "steps": steps,
        })
    return sorted(out, key=lambda x: x["profit"], reverse=True)


def check_better_sell_city(mission: dict, rows: list[dict], cfg: dict, cities: list[str]) -> dict | None:
    """Checks if another city offers a higher REALISTIC net profit (uses avg_price & exact setup fee!)."""
    if mission.get("type") in ("ROUNDTRIP", "BUNDLE", "PORTFOLIO", "RINGLOOP", "CHAIN"):
        return None
    item_id = mission.get("item_id")
    cur_sell_city = mission.get("sell_city")
    qty = mission.get("qty", 0)
    cost = mission.get("cost", 0)
    cur_profit = mission.get("profit", 0)
    if not item_id or not cur_sell_city or qty <= 0 or cost <= 0:
        return None

    p_idx = build_price_index(rows, cities)
    tax = 0.04 if cfg.get("premium") else 0.08
    setup = float(mission.get("sell_setup", 0.0 if mission.get("type") == "INSTANT" else 0.025))
    max_age = int(cfg.get("max_age_min", 180))
    avg_p_map = cfg.get("_avg_price_map", {})

    best_city, best_price, best_profit = None, 0, cur_profit
    for c in cities:
        if c == cur_sell_city:
            continue
        r = p_idx.get((item_id, c))
        if not r:
            continue
        if setup == 0.0:
            s_p, s_age = r.get("buy_price_max") or 0, r.get("_buy_age_min", 999999)
        else:
            raw_s, s_age = r.get("sell_price_min") or 0, r.get("_sell_age_min", 999999)
            s_p = realistic_sell_price(int(raw_s), avg_p_map.get((item_id, c), 0)) if raw_s > 0 else 0
        if s_p <= 0 or s_age > max_age:
            continue
        new_profit = int(s_p * (1.0 - tax - setup) * qty - cost)
        if new_profit > best_profit:
            best_profit, best_city, best_price = new_profit, c, int(s_p)

    extra = best_profit - cur_profit
    if best_city and extra >= max(15000, int(abs(cur_profit) * 0.05)):
        new_roi = (best_profit / max(1, cost)) * 100.0
        origin = mission.get("craft_city") or mission.get("refine_city") or mission.get("buy_city") or cur_sell_city
        new_path = format_safe_route(origin, best_city)
        new_map_path = format_safe_map_route(origin, best_city)
        return {
            "new_city": best_city, "new_price": best_price, "new_profit": best_profit,
            "extra_profit": extra, "new_roi": new_roi, "new_path": new_path, "new_map_path": new_map_path,
        }
    return None

def apply_reroute_to_mission(mission: dict, reroute: dict):
    old_city = mission.get("sell_city", "")
    new_city, new_price = reroute["new_city"], reroute["new_price"]
    new_path = reroute.get("new_path", new_city)

    mission["sell_city"] = new_city
    mission["sell_price"] = new_price
    mission["copy_price"] = str(new_price)
    mission["profit"] = reroute["new_profit"]
    mission["roi"] = reroute["new_roi"]
    mission["route_display"] = new_path
    mission["map_route"] = reroute.get("new_map_path", new_path)
    mission.pop("reroute", None)

    for st in mission.get("steps", []):
        txt = st.get("text", "")
        if "أسرع طريق" in txt:
            st["text"] = RLM(f"أسرع طريق آمن محدّث 🔄: {mission['map_route']}")
        elif old_city and old_city in txt and ("Sell" in txt or "بيع" in txt):
            st["text"] = RLM(f"بيع في {new_city} بسعر: {new_price:,} Silver للقطعة (مسار محدّث 🔄).")
            st["copy"] = str(new_price)
            st["btn"] = "📋 سعر البيع الجديد"


# ==============================================================================
# WHALE ECONOMY ALGORITHMS (v32.0):
# 1. Endless 5-City Ring Loops (Zero Empty Travel!)
# 2. Compound Chain Refining (Double 36.7% Return Bonus T4->T5 / T5->T6)
# 3. Golden Buy Dip & Sell Peak Radar (Arbitrage vs 24h Average)
# 4. 10,000 Daily Focus Optimizer (Exact Silver / Focus using Destiny Board Specs)
# ==============================================================================

BASE_FOCUS_COST = {
    (4, 0): 54,   (4, 1): 94,   (4, 2): 164,  (4, 3): 287,
    (5, 0): 94,   (5, 1): 164,  (5, 2): 287,  (5, 3): 503,
    (6, 0): 164,  (6, 1): 287,  (6, 2): 503,  (6, 3): 880,
    (7, 0): 287,  (7, 1): 503,  (7, 2): 880,  (7, 3): 1540,
    (8, 0): 503,  (8, 1): 880,  (8, 2): 1540, (8, 3): 2695,
}


def build_endless_ring_loops(refines: list[dict], instants: list[dict], flips: list[dict], cfg: dict) -> list[dict]:
    """
    THE 5-CITY ENDLESS RING LOOP (دايرة المدن التي لا تقف):
    Finds closed 3-leg, 4-leg, and 5-leg circular routes (A -> B -> C -> ... -> A)
    combining Refining + Instant + Flip legs so your Ox NEVER rides empty!
    """
    budget = int(cfg.get("silver", 2_000_000))
    pool = []
    for d in (refines + instants + flips):
        a, b = d.get("buy_city"), d.get("sell_city")
        if a in ROYAL_RING and b in ROYAL_RING and a != b and 0 < d.get("cost", 0) <= budget and d.get("profit", 0) > 0:
            pool.append(d)

    # Best deal for each directed city pair (A -> B)
    best_edge = {}
    for d in pool:
        key = (d["buy_city"], d["sell_city"])
        if key not in best_edge or d["profit"] > best_edge[key]["profit"]:
            best_edge[key] = d

    # Find closed cycles of length 3, 4, or 5 using DFS on the 5-city graph
    cycles_found = []
    seen_sigs = set()

    def dfs(start, cur, visited, path_edges):
        if len(path_edges) >= 2 and (cur, start) in best_edge:
            cyc = path_edges + [best_edge[(cur, start)]]
            cities_loop = [e["buy_city"] for e in cyc]
            # Canonical cycle signature (rotation-invariant)
            min_idx = cities_loop.index(min(cities_loop))
            sig = tuple(cities_loop[min_idx:] + cities_loop[:min_idx])
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                cycles_found.append(cyc)
        if len(path_edges) >= 4:
            return
        for nxt in ROYAL_RING:
            if nxt != start and nxt not in visited and (cur, nxt) in best_edge:
                dfs(start, nxt, visited | {nxt}, path_edges + [best_edge[(cur, nxt)]])

    for start_c in ROYAL_RING:
        dfs(start_c, start_c, {start_c}, [])

    out = []
    for cyc in cycles_found:
        tot_profit = sum(e["profit"] for e in cyc)
        max_leg_cost = max(e["cost"] for e in cyc)
        roi = (tot_profit / max(1, max_leg_cost)) * 100.0
        cities_chain = [e["buy_city"] for e in cyc] + [cyc[0]["buy_city"]]
        route_str = " ➔ ".join(cities_chain)
        conf_num = min(e.get("conf_num", 70) for e in cyc)
        worst_age = max(e.get("worst_age", 60) for e in cyc)

        steps = []
        for i, e in enumerate(cyc, 1):
            if e["type"] == "REFINE":
                raw_lbl = item_label(e["raw_id"]) if e.get("raw_id") else e["item_label"]
                prev_lbl = item_label(e["prev_id"]) if e.get("prev_id") else ""
                sell_kind = sell_mode_ar(bool(e.get("is_instant_sell")), e["sell_city"])
                txt = (
                    f"<b style='color:#38BDF8;'>المرحلة {i} (⚙️ تكرير):</b> من <b dir='ltr'>{e['buy_city']}</b> ➔ <b dir='ltr'>{e.get('refine_city', e['sell_city'])}</b> ➔ <b dir='ltr'>{e['sell_city']}</b><br>"
                    f"• <b>اشترِ الخام:</b> <b dir='ltr' style='color:#FACC15;'>{e.get('req_raw_qty', e['qty']):,}</b> حتة من <b dir='ltr'>{raw_lbl}</b> في <b dir='ltr'>{e['buy_city']}</b> بسعر <b dir='ltr'>≤ {e.get('raw_price', 0):,} Silver</b> — {buy_mode_ar(e.get('raw_method', 'Instant'))}<br>"
                    f"• <b>اشترِ المساعد:</b> <b dir='ltr' style='color:#FACC15;'>{e.get('req_prev_qty', 0):,}</b> حتة من <b dir='ltr'>{prev_lbl}</b> في <b dir='ltr'>{e.get('prev_city', e['buy_city'])}</b> بسعر <b dir='ltr'>≤ {e.get('prev_price', 0):,} Silver</b><br>"
                    f"• <b>كرّر في <span dir='ltr'>{e.get('refine_city', 'Martlock')}</span> وبيع في <span dir='ltr'>{e['sell_city']}</span> — {sell_kind}:</b> <b dir='ltr'>{e['qty']:,}</b> حتة <b dir='ltr'>{e['item_label']}</b> بسعر <b dir='ltr' style='color:#4ADE80;'>{e['sell_price']:,} Silver</b> ➔ صافي الربح: <b dir='ltr' style='color:#4ADE80;'>+{money(e['profit'])}</b>"
                )
                steps.append({
                    "html": txt,
                    "text": f"المرحلة {i}: تكرير {e['item_label']}",
                    "copy": e["copy_name"], "btn": "📋 اسم الخام",
                    "copy2": str(e["sell_price"]), "btn2": "📋 سعر البيع",
                })
            else:
                unit_buy = int(round(e["cost"] / max(1, e["qty"])))
                is_inst = (e["type"] == "INSTANT")
                tag_lbl = "⚡ كاش فوري (0 انتظار)" if is_inst else "📦 نقل سريع (Sell Order)"
                sell_word = sell_mode_ar(is_inst, e["sell_city"])
                txt = (
                    f"<b style='color:#FACC15;'>المرحلة {i} ({tag_lbl}):</b> من <b dir='ltr'>{e['buy_city']}</b> ➔ <b dir='ltr'>{e['sell_city']}</b><br>"
                    f"• <b>اشترِ في <span dir='ltr'>{e['buy_city']}</span>:</b> <b dir='ltr' style='color:#FACC15;'>{e['qty']:,}</b> حتة من <b dir='ltr'>{e['item_label']}</b> بسعر <b dir='ltr'>≤ {unit_buy:,} Silver</b> (التكلفة: <b dir='ltr'>{money(e['cost'])}</b>)<br>"
                    f"• <b>سافر إلى <span dir='ltr'>{e['sell_city']}</span> — طريقة البيع:</b> {sell_word} | <b>السعر:</b> <b dir='ltr' style='color:#4ADE80;'>{e['sell_price']:,} Silver</b> ➔ صافي الربح: <b dir='ltr' style='color:#4ADE80;'>+{money(e['profit'])}</b>"
                )
                steps.append({
                    "html": txt,
                    "text": f"المرحلة {i}: نقل {e['item_label']}",
                    "copy": e["copy_name"], "btn": "📋 اسم الصنف",
                    "copy2": str(e["sell_price"]), "btn2": "📋 سعر البيع",
                })

        out.append({
            "id": str(uuid.uuid4()), "type": "RINGLOOP",
            "score": score_deal(tot_profit, roi, conf_num, worst_age),
            "item_id": "RING_" + "_".join(c[:3] for c in cities_chain),
            "item_label": f"🔄 دايرة {len(cyc)} مدن متصلة (0 متر فاضي)",
            "copy_name": cyc[0]["copy_name"], "copy_price": str(cyc[0]["sell_price"]),
            "buy_city": cyc[0]["buy_city"], "sell_city": cyc[0]["buy_city"],
            "route_display": route_str, "map_route": route_str,
            "qty": sum(e["qty"] for e in cyc), "sell_price": cyc[0]["sell_price"],
            "cost": max_leg_cost, "profit": tot_profit, "roi": roi,
            "conf_num": conf_num, "worst_age": worst_age, "daily_vol": 200,
            "conf_str": f"🐋 دايرة {len(cyc)} مراحل", "est_time": f"🔄 {len(cyc)} محطات",
            "cargo": RLM(f"🔄 لف الدايرة بنفس رأس المال ({money(max_leg_cost)}) من غير ما ترجع فاضي — إجمالي مكسب الدايرة: +{money(tot_profit)} ({roi:.1f}% ROI)!"),
            "steps": steps,
        })
    return sorted(out, key=lambda x: x["profit"], reverse=True)[:25]


def scan_chain_refining_ops(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """
    COMPOUND CHAIN REFINING (التطوير المركّب T4 -> T5 و T5 -> T6):
    Buys T{t} Raw + T{t-1} Prev -> Refines T{t} in Bonus City (gets 36.7% RRR #1) ->
    Immediately buys T{t+1} Raw & refines all T{t} output into T{t+1} (gets 36.7% RRR #2!) ->
    Sells T{t+1} in the highest paying Royal City.
    """
    p_idx, out = build_price_index(rows, cities), []
    tax = 0.04 if cfg.get("premium") else 0.08
    daily_bonus = int(cfg.get("daily_bonus_pct", 0))
    usage_fee = int(cfg.get("usage_fee", 400))
    rrr = calc_refining_rrr(bool(cfg.get("use_focus")), daily_bonus)
    eff = 1.0 - rrr
    max_age = int(cfg.get("max_age_min", 180))
    buy_mode = cfg.get("buy_mode", "الأذكى (فوري أو Buy Order)")
    budget = float(cfg.get("silver", 2_000_000))
    avg_p_map = cfg.get("_avg_price_map", {})

    refine_res_filter = cfg.get("refine_resource", "الكل (الأعلى ربحاً)")
    res_map_filter = {
        "الجلد فقط (Leather)": "leather", "القماش فقط (Cloth)": "cloth",
        "الحديد فقط (Metal)": "metal", "الخشب فقط (Planks)": "planks", "الحجر فقط (Stone)": "stone",
    }
    target_res = res_map_filter.get(refine_res_filter)

    for res_key, (raw_code, ref_code, bonus_city, _) in RESOURCES.items():
        if target_res and res_key != target_res:
            continue
        for t1 in (4, 5):
            t2 = t1 + 1
            raw1_req, prev0_t = REFINING_RECIPE[t1]
            raw2_req, _ = REFINING_RECIPE[t2]
            for e in (0, 1, 2):
                if raw_code == "ROCK" and e > 0:
                    continue
                raw1_id = iid(raw_code, t1, e)
                prev0_id = iid(ref_code, prev0_t, 0 if prev0_t <= 3 else e)
                mid_id = iid(ref_code, t1, e)
                raw2_id = iid(raw_code, t2, e)
                out2_id = iid(ref_code, t2, e)

                b_raw1 = _pick_input_options(p_idx, raw1_id, cities, max_age, buy_mode, "All")
                b_prev0 = _pick_input_options(p_idx, prev0_id, cities, max_age, buy_mode, "All")
                b_raw2 = _pick_input_options(p_idx, raw2_id, cities, max_age, buy_mode, "All")
                if not (b_raw1 and b_prev0 and b_raw2):
                    continue

                sell_opts = [
                    (realistic_sell_price(int(r["sell_price_min"]), avg_p_map.get((out2_id, c), 0)), c, r["_sell_age_min"])
                    for c in cities if (r := p_idx.get((out2_id, c))) and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age
                ]
                if not sell_opts:
                    continue
                sell_p, sell_c, sell_age = max(sell_opts, key=lambda x: x[0])

                # Compound unit cost of 1 final T{t2} refined item:
                # Stage 1 produces T{t1} at effective cost c1
                fee1_u = calc_station_fee_unit(t1, e, usage_fee)
                fee2_u = calc_station_fee_unit(t2, e, usage_fee)
                c_mid_u = (raw1_req * b_raw1[0] + 1.0 * b_prev0[0]) * eff + fee1_u
                # Stage 2 consumes (raw2_req * raw2 + 1 * mid) * eff + fee2
                c_final_u = (raw2_req * b_raw2[0] + 1.0 * c_mid_u) * eff + fee2_u

                net_prof_u = sell_p * (1.0 - tax - 0.025) - c_final_u
                if net_prof_u <= 0:
                    continue
                roi = (net_prof_u / max(1.0, c_final_u)) * 100.0
                if roi > 140.0 or roi < cfg.get("min_roi", 4.0):
                    continue

                # Scale quantities to exact budget (zero-leftover across both stages!)
                # For K units of prev0 -> produces K/eff of mid -> needs (K/eff)*raw2_req of raw2 -> produces K/(eff^2) of final!
                cost_per_prev0 = (
                    (raw1_req * b_raw1[0] + b_prev0[0])
                    + (fee1_u / eff)
                    + ((raw2_req / eff) * b_raw2[0])
                    + (fee2_u / (eff * eff))
                )
                req_prev0 = int(budget // max(1.0, cost_per_prev0))
                if req_prev0 <= 0:
                    continue

                req_raw1 = req_prev0 * raw1_req
                est_mid = max(1, int(req_prev0 / eff))
                req_raw2 = est_mid * raw2_req
                est_final = max(1, int(est_mid / eff))
                tot_cost = int(req_raw1 * b_raw1[0] + req_prev0 * b_prev0[0] + req_raw2 * b_raw2[0] + est_mid * fee1_u + est_final * fee2_u)
                while tot_cost > int(budget) and req_prev0 > 1:
                    req_prev0 -= 1
                    req_raw1 = req_prev0 * raw1_req
                    est_mid = max(1, int(req_prev0 / eff))
                    req_raw2 = est_mid * raw2_req
                    est_final = max(1, int(est_mid / eff))
                    tot_cost = int(req_raw1 * b_raw1[0] + req_prev0 * b_prev0[0] + req_raw2 * b_raw2[0] + est_mid * fee1_u + est_final * fee2_u)

                if tot_cost <= 0 or tot_cost > int(budget):
                    continue
                tot_prof = int(net_prof_u * est_final)
                if tot_prof < cfg.get("min_profit", 10000):
                    continue

                worst_age = max(b_raw1[4], b_prev0[4], b_raw2[4], sell_age)
                daily_vol = vol_map.get((out2_id, sell_c), 0)
                conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                rrr_pct = round(rrr * 100.0, 1)

                steps = [
                    make_step(
                        f"1️⃣ شراء خامات المرحلة الأولى ({ltr(f'T{t1}.{e}')})",
                        [
                            f"<b>الخام:</b> <b style='color:#FACC15;'>{ltr(f'{req_raw1:,}')} حتة {ltr(item_label(raw1_id))}</b> من <b>{ltr(b_raw1[2])}</b> ({buy_mode_ar(b_raw1[3])} ≤ {ltr(f'{b_raw1[1]:,}')})",
                            f"<b>المساعد:</b> <b style='color:#FACC15;'>{ltr(f'{req_prev0:,}')} حتة {ltr(item_label(prev0_id))}</b> من <b>{ltr(b_prev0[2])}</b> ({buy_mode_ar(b_prev0[3])} ≤ {ltr(f'{b_prev0[1]:,}')})",
                        ],
                        color="#38BDF8", copy=item_en_name(raw1_id), btn="📋 اسم الخام 1", copy2=item_en_name(prev0_id), btn2="📋 اسم المساعد"
                    ),
                    make_step(
                        f"2️⃣ شراء خام المرحلة الثانية ({ltr(f'T{t2}.{e}')})",
                        [
                            f"<b>الخام:</b> <b style='color:#FACC15;'>{ltr(f'{req_raw2:,}')} حتة {ltr(item_label(raw2_id))}</b> من <b>{ltr(b_raw2[2])}</b> ({buy_mode_ar(b_raw2[3])} ≤ {ltr(f'{b_raw2[1]:,}')})",
                        ],
                        color="#38BDF8", copy=item_en_name(raw2_id), btn="📋 اسم الخام 2", copy2=str(req_raw2), btn2="📋 الكمية"
                    ),
                    make_step(
                        f"3️⃣ التكرير المزدوج في {ltr(bonus_city)}",
                        [
                            f"كرّر <b>{ltr(f'T{t1}.{e}')}</b> الأول (ناتج {ltr(f'~{est_mid:,}')} حتة) ➔ ثم كرّرهم فوراً إلى <b>{ltr(f'T{t2}.{e}')}</b> (ناتج {ltr(f'~{est_final:,}')} حتة) — بتاخد بونص {ltr(f'{rrr_pct}%')} مرتين!",
                        ],
                        color="#C084FC"
                    ),
                    make_step(
                        f"4️⃣ بيع الناتج النهائي في {ltr(sell_c)}",
                        [
                            f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(item_label(out2_id))}</b> ({ltr(f'{est_final:,}')} حتة)",
                            f"<b>طريقة البيع:</b> {sell_mode_ar(False)}",
                            f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{sell_p:,} Silver')}</b> للقطعة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(tot_prof)}')}</b>",
                        ],
                        color="#4ADE80", copy=item_en_name(out2_id), btn="📋 اسم الناتج", copy2=str(sell_p), btn2="📋 سعر البيع"
                    ),
                ]
                out.append({
                    "id": str(uuid.uuid4()), "type": "CHAIN",
                    "score": score_deal(tot_prof, roi, conf_num, worst_age),
                    "item_id": out2_id, "item_label": f"⛓️ سلسلة T{t1}.{e} ➔ T{t2}.{e} ({item_en_name(out2_id)})",
                    "copy_name": item_en_name(raw1_id), "copy_price": str(sell_p),
                    "buy_city": b_raw1[2], "refine_city": bonus_city, "sell_city": sell_c,
                    "route_display": f"⛓️ T{t1}.{e} ➔ T{t2}.{e} ({bonus_city} ➔ {sell_c})",
                    "map_route": format_multi_leg_map_route([b_raw1[2], bonus_city, sell_c]),
                    "qty": est_final, "sell_price": sell_p, "cost": tot_cost, "profit": tot_prof, "roi": roi,
                    "conf_num": conf_num, "worst_age": worst_age, "daily_vol": daily_vol,
                    "conf_str": f"⛓️ بونص مزدوج | {fmt_age(worst_age)}", "est_time": estimate_sell_time(est_final, daily_vol),
                    "cargo": RLM(f"⛓️ بونص الاسترجاع ({rrr_pct}%) بيتضرب مرتين: T{t1}.{e} ➔ T{t2}.{e} = صافي ربح +{money(tot_prof)} ({roi:.1f}% ROI)!"),
                    "steps": steps,
                })
    return sorted(out, key=lambda x: x["profit"], reverse=True)[:50]


def scan_dip_and_peak(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """
    GOLDEN BUY DIP & SELL PEAK RADAR (مؤشر القاع والقمة):
    Detects raw resources currently crashed >= 7% BELOW their 24h average (Buy Now!)
    and refined resources currently spiked >= 7% ABOVE their 24h average (Sell Now!).
    """
    p_idx = build_price_index(rows, cities)
    avg_p_map = cfg.get("_avg_price_map", {})
    max_age = int(cfg.get("max_age_min", 180))
    out = []

    raw_codes = {v[0] for v in RESOURCES.values()}
    ref_codes = {v[1] for v in RESOURCES.values()}

    for (item_id, city), r in p_idx.items():
        t, base, e = parse_iid(item_id)
        if base not in raw_codes and base not in ref_codes:
            continue
        cur_p = r.get("sell_price_min") or 0
        age = r.get("_sell_age_min", 999999)
        avg_p = avg_p_map.get((item_id, city), 0)
        if cur_p <= 0 or avg_p <= 0 or age > max_age:
            continue

        pct_diff = ((cur_p - avg_p) / avg_p) * 100.0
        vol = vol_map.get((item_id, city), 0)
        if 0 < vol < 30:
            continue

        if base in raw_codes and pct_diff <= -7.0 and pct_diff >= -65.0:
            out.append({
                "signal": "🟢 قاع شراء (خام رخيص!)",
                "color": "#4ADE80",
                "item_id": item_id, "label": item_label(item_id), "en_name": item_en_name(item_id),
                "city": city, "cur_price": int(cur_p), "avg_price": int(avg_p),
                "pct_diff": pct_diff, "vol": vol, "age": fmt_age(age),
                "advice": f"خزّن من {city} دلوقتي — أرخص من متوسط السوق بـ {abs(pct_diff):.1f}%!"
            })
        elif base in ref_codes and pct_diff >= 7.0 and pct_diff <= 75.0:
            out.append({
                "signal": "🔥 قمة بيع (سعر عالي!)",
                "color": "#FACC15",
                "item_id": item_id, "label": item_label(item_id), "en_name": item_en_name(item_id),
                "city": city, "cur_price": int(cur_p), "avg_price": int(avg_p),
                "pct_diff": pct_diff, "vol": vol, "age": fmt_age(age),
                "advice": f"بيع مخزونك في {city} دلوقتي — أعلى من المتوسط بـ +{pct_diff:.1f}%!"
            })

    return sorted(out, key=lambda x: abs(x["pct_diff"]), reverse=True)[:80]


def scan_focus_optimizer(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """
    10,000 DAILY FOCUS OPTIMIZER (أعلى Silver / Focus بناءً على اسبكاتك):
    Calculates exact Focus cost per craft using saved Destiny Board specs (or defaults),
    measures the EXACT extra Silver generated by Focus (53.9% vs 36.7% RRR),
    and ranks every refining tier by Silver per Focus Point and Daily 10k Focus Profit!
    """
    p_idx = build_price_index(rows, cities)
    avg_p_map = cfg.get("_avg_price_map", {})
    tax = 0.04 if cfg.get("premium") else 0.08
    daily_bonus = int(cfg.get("daily_bonus_pct", 0))
    usage_fee = int(cfg.get("usage_fee", 400))
    max_age = int(cfg.get("max_age_min", 180))
    saved_specs = cfg.get("scanned_specs") or {}

    rrr_no = calc_refining_rrr(False, daily_bonus)
    rrr_yes = calc_refining_rrr(True, daily_bonus)
    eff_no, eff_yes = 1.0 - rrr_no, 1.0 - rrr_yes

    out = []
    for res_key, (raw_code, ref_code, bonus_city, _) in RESOURCES.items():
        tree_info = saved_specs.get(res_key) or {}
        mastery = int(tree_info.get("mastery") or 50)
        specs_d = tree_info.get("specs") or {}

        for t in range(4, 9):
            raw_req, prev_t = REFINING_RECIPE[t]
            this_spec = int(specs_d.get(f"T{t}", 50 if res_key == "leather" else 10))
            other_specs = sum(int(specs_d.get(f"T{k}", 20 if res_key == "leather" else 0)) for k in range(4, 9) if k != t)
            total_fce = mastery * 30 + other_specs * 30 + this_spec * 250
            focus_mult = 0.5 ** (total_fce / 10000.0)

            for e in range(4):
                if raw_code == "ROCK" and e > 0:
                    continue
                base_f = BASE_FOCUS_COST.get((t, e), 100)
                focus_per_craft = max(1.0, base_f * focus_mult)

                raw_id = iid(raw_code, t, e)
                prev_id = iid(ref_code, prev_t, 0 if prev_t <= 3 else e)
                out_id = iid(ref_code, t, e)

                b_raw = _pick_input_options(p_idx, raw_id, cities, max_age, "الأذكى (فوري أو Buy Order)", "All")
                b_prev = _pick_input_options(p_idx, prev_id, cities, max_age, "الأذكى (فوري أو Buy Order)", "All")
                if not (b_raw and b_prev):
                    continue

                sell_opts = [
                    (realistic_sell_price(int(r["sell_price_min"]), avg_p_map.get((out_id, c), 0)), c)
                    for c in cities if (r := p_idx.get((out_id, c))) and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age
                ]
                if not sell_opts:
                    continue
                sell_p, sell_c = max(sell_opts, key=lambda x: x[0])

                # Exact Silver saved per craft purely by spending Focus:
                # Without focus, 1 craft consumes (raw_req*raw + prev) * (1 - rrr_no)
                # With focus,    1 craft consumes (raw_req*raw + prev) * (1 - rrr_yes)
                input_bundle_cost = raw_req * b_raw[0] + b_prev[0]
                silver_saved_by_focus = input_bundle_cost * (eff_no - eff_yes)
                silver_per_focus = silver_saved_by_focus / focus_per_craft

                # Total net profit with focus per craft
                fee_u = calc_station_fee_unit(t, e, usage_fee)
                net_prof_focus_u = sell_p * (1.0 - tax - 0.025) - (input_bundle_cost * eff_yes + fee_u)
                if net_prof_focus_u <= 0 or silver_per_focus <= 5:
                    continue

                crafts_per_10k = int(10_000 // focus_per_craft)
                daily_10k_profit = int(net_prof_focus_u * crafts_per_10k)
                daily_10k_focus_bonus = int(silver_per_focus * 10_000)

                out.append({
                    "item_id": out_id, "label": item_label(out_id), "en_name": item_en_name(out_id),
                    "bonus_city": bonus_city, "sell_city": sell_c,
                    "focus_per_craft": round(focus_per_craft, 1),
                    "silver_per_focus": round(silver_per_focus, 1),
                    "crafts_per_10k": crafts_per_10k,
                    "daily_10k_bonus": daily_10k_focus_bonus,
                    "daily_10k_profit": daily_10k_profit,
                    "spec_used": this_spec,
                })
    return sorted(out, key=lambda x: x["silver_per_focus"], reverse=True)[:60]


def _sim_discrete_refine_loop(raw_qty: int, prev_qty: int, raw_req: int, rrr: float) -> tuple[int, int, int]:
    """Exact discrete Albion refining return loop simulation."""
    h, p, out = int(raw_qty), int(prev_qty), 0
    while h >= raw_req and p >= 1:
        crafts = min(h // raw_req, p)
        out += crafts
        h -= crafts * raw_req
        p -= crafts
        h += int(crafts * raw_req * rrr)
        p += int(crafts * 1 * rrr)
    return out, h, p


def compute_offline_bag_cascade(res_key: str, raw_counts: dict, existing_ref: dict, rows: list[dict], cfg: dict) -> dict:
    """
    100% Offline Zero-Leftover Bag Cascade + Best 5-City Sell Valuation + Chain-Up Recommender.
    raw_counts: {(tier, enchant): qty} for raw items in bag (e.g. (3,0): 219, (4,2): 1775)
    existing_ref: {(tier, enchant): qty} for refined items already in bag (e.g. (3,0): 783)
    """
    import math
    raw_code, ref_code, bonus_city, _ = RESOURCES.get(res_key, RESOURCES["leather"])
    rrr = calc_refining_rrr(bool(cfg.get("use_focus")), int(cfg.get("daily_bonus_pct", 0)))
    tax = 0.04 if cfg.get("premium") else 0.08
    usage_fee = int(cfg.get("usage_fee", 400))
    p_idx = build_price_index(rows or [], ROYAL)
    avg_p_map = cfg.get("_avg_price_map", {})

    ref_stock = {k: int(v) for k, v in (existing_ref or {}).items() if int(v) > 0}
    raw_list = sorted([(t, e, int(q)) for (t, e), q in (raw_counts or {}).items() if int(q) > 0])

    shopping = {}
    tiny_raw = []
    refine_steps = []
    est_buy_cost = 0
    est_fees = 0

    for t, e, h_qty in raw_list:
        if t < 3 or t > 8:
            continue
        if raw_code == "ROCK":
            e = 0
        raw_req, prev_t = REFINING_RECIPE[t]
        prev_e = 0 if prev_t <= 3 else e

        if h_qty < raw_req:
            tiny_raw.append({
                "item_id": iid(raw_code, t, e),
                "label": item_label(iid(raw_code, t, e)),
                "have": h_qty, "need_extra": raw_req - h_qty, "raw_req": raw_req
            })
            continue

        need_prev = math.ceil(h_qty / raw_req)
        have_prev = ref_stock.get((prev_t, prev_e), 0)
        used_stock = min(have_prev, need_prev)
        buy_prev = max(0, need_prev - have_prev)

        if used_stock > 0:
            ref_stock[(prev_t, prev_e)] = have_prev - used_stock
        if buy_prev > 0:
            shopping[(prev_t, prev_e)] = shopping.get((prev_t, prev_e), 0) + buy_prev

        est_out, _, _ = _sim_discrete_refine_loop(h_qty, need_prev, raw_req, rrr)
        ref_stock[(t, e)] = ref_stock.get((t, e), 0) + est_out
        est_fees += int(est_out * calc_station_fee_unit(t, e, usage_fee))

        raw_id, prev_id, out_id = iid(raw_code, t, e), iid(ref_code, prev_t, prev_e), iid(ref_code, t, e)
        refine_steps.append({
            "bonus_city": bonus_city,
            "raw_id": raw_id, "raw_label": item_label(raw_id), "raw_qty": h_qty,
            "prev_id": prev_id, "prev_label": item_label(prev_id), "need_prev": need_prev,
            "buy_prev": buy_prev, "out_id": out_id, "out_label": item_label(out_id), "est_out": est_out,
        })

    shopping_list = []
    for (t, e), q in sorted(shopping.items()):
        item_id = iid(ref_code, t, e)
        best_c, best_p = "Bridgewatch", 0
        opts = [(r.get("sell_price_min"), c) for c in ROYAL if (r := p_idx.get((item_id, c))) and (r.get("sell_price_min") or 0) > 0]
        if opts:
            best_p, best_c = min(opts, key=lambda x: x[0])
            est_buy_cost += int(best_p * q)
        shopping_list.append({
            "item_id": item_id, "label": item_label(item_id), "en_name": item_en_name(item_id),
            "qty": q, "best_city": best_c, "unit_price": int(best_p), "est_cost": int(best_p * q),
        })

    sell_plan = []
    total_net_rev = 0
    for (t, e), q in sorted(ref_stock.items(), key=lambda x: (-x[0][0], -x[0][1])):
        if q <= 0:
            continue
        item_id = iid(ref_code, t, e)
        best_city, best_price, inst_city, inst_price = "Lymhurst", 0, "", 0
        s_opts, i_opts = [], []
        for c in ROYAL:
            r = p_idx.get((item_id, c))
            if not r:
                continue
            sp, bp = r.get("sell_price_min") or 0, r.get("buy_price_max") or 0
            if sp > 0:
                s_opts.append((realistic_sell_price(int(sp), avg_p_map.get((item_id, c), 0)), c))
            if bp > 0:
                i_opts.append((int(bp), c))
        if s_opts:
            best_price, best_city = max(s_opts, key=lambda x: x[0])
        if i_opts:
            inst_price, inst_city = max(i_opts, key=lambda x: x[0])
        net_val = int(best_price * (1.0 - tax - 0.025) * q) if best_price > 0 else 0
        total_net_rev += net_val
        sell_plan.append({
            "item_id": item_id, "label": item_label(item_id), "en_name": item_en_name(item_id),
            "qty": q, "best_city": best_city, "sell_price": int(best_price),
            "inst_city": inst_city, "inst_price": int(inst_price), "net_value": net_val,
        })

    steps, si = [], 1
    for sh in shopping_list:
        p_txt = f" (أرخص في {sh['best_city']} بحوالي {sh['unit_price']:,})" if sh["unit_price"] > 0 else ""
        steps.append({"text": RLM(f"{si}) [شراء ناقص] اشتري {sh['qty']:,}x {sh['label']}{p_txt}."), "copy": sh["en_name"], "btn": f"📋 {sh['label']}"})
        si += 1
    for rs in refine_steps:
        steps.append({"text": RLM(f"{si}) [تكرير في {rs['bonus_city']}] كرّر {rs['raw_qty']:,}x {rs['raw_label']} بـ {rs['need_prev']:,}x {rs['prev_label']} ➔ ~{rs['est_out']:,}x {rs['out_label']}."), "copy": item_en_name(rs["raw_id"]), "btn": f"📋 {rs['raw_label']}"})
        si += 1
    for sp in sell_plan[:8]:
        p_txt = f" بسعر {sp['sell_price']:,} (صافي ~{money(sp['net_value'])})" if sp["sell_price"] > 0 else ""
        steps.append({"text": RLM(f"{si}) [بيع] بيع {sp['qty']:,}x {sp['label']} في {sp['best_city']}{p_txt}."), "copy": sp["en_name"], "btn": f"📋 {sp['label']}"})
        si += 1

    net_cash = max(0, total_net_rev - est_buy_cost - est_fees)
    mission_obj = {
        "id": str(uuid.uuid4()), "type": "PORTFOLIO", "item_id": f"BAG_{res_key.upper()}",
        "item_label": f"🎒 خطة تصفير الشنطة ({res_key.title()})",
        "copy_name": shopping_list[0]["en_name"] if shopping_list else (sell_plan[0]["en_name"] if sell_plan else ""),
        "copy_price": str(sell_plan[0]["sell_price"]) if sell_plan else "0",
        "buy_city": shopping_list[0]["best_city"] if shopping_list else bonus_city,
        "sell_city": sell_plan[0]["best_city"] if sell_plan else "Lymhurst",
        "route_display": f"🎒 شراء {len(shopping_list)} نواقص ➔ تكرير {len(refine_steps)} مراحل ➔ بيع {len(sell_plan)} أصناف",
        "map_route": f"تصفير شنطة {bonus_city} (0 بواقي)",
        "qty": sum(s["qty"] for s in sell_plan), "sell_price": sell_plan[0]["sell_price"] if sell_plan else 0,
        "cost": max(1, est_buy_cost + est_fees), "profit": net_cash,
        "roi": (net_cash / max(1, est_buy_cost + est_fees)) * 100.0 if (est_buy_cost + est_fees) > 0 else 100.0,
        "conf_num": 95, "worst_age": 0, "daily_vol": 500, "conf_str": "🎒 خطة الشنطة", "est_time": "⚡ جاهز فوراً",
        "cargo": RLM(f"💰 إجمالي بيع الشنطة: {money(total_net_rev)} | تكلفة النواقص: {money(est_buy_cost)} | صافي الكاش: {money(net_cash)}"),
        "steps": steps,
    }
    return {
        "rrr_pct": round(rrr * 100.0, 1),
        "bonus_city": bonus_city,
        "shopping_list": shopping_list,
        "tiny_raw": tiny_raw,
        "refine_steps": refine_steps,
        "sell_plan": sell_plan,
        "est_buy_cost": est_buy_cost,
        "est_fees": est_fees,
        "total_net_rev": total_net_rev,
        "net_cash": net_cash,
        "mission": mission_obj,
    }


# ==============================================================================
# v34.0 GRANDMASTER ECONOMY ENGINES:
# 1. Transmutation Arbitrage Radar (Raw Tier-Up & Enchant-Up)
# 2. Mount Saddling Radar (Grown Animals + Leather/Planks/Metal)
# 3. Faction Capes Crafting Radar (Crest + Hearts + Base Cape)
# 4. Quality 1-4 Sniping Radar (Good / Outstanding / Excellent)
# 5. True Silver / Hour Ranker (Real Travel + Multi-Trip Time)
# ==============================================================================

# Exact Albion Online Base Transmutation Silver Fees (before Global Discount)
# Format: (src_tier, src_e, dst_tier, dst_e) -> base_silver_fee
TRANSMUTE_BASE_FEE = {
    # Flat Tier-Up (1:1)
    (4, 0, 5, 0): 320,
    (5, 0, 6, 0): 960,
    (6, 0, 7, 0): 3840,
    (7, 0, 8, 0): 11520,
    # Same-Tier Enchant-Up (1:1)
    (4, 0, 4, 1): 320,   (4, 1, 4, 2): 640,   (4, 2, 4, 3): 1920,
    (5, 0, 5, 1): 960,   (5, 1, 5, 2): 1920,  (5, 2, 5, 3): 5760,
    (6, 0, 6, 1): 3840,  (6, 1, 6, 2): 7680,  (6, 2, 6, 3): 23040,
    (7, 0, 7, 1): 11520, (7, 1, 7, 2): 23040, (7, 2, 7, 3): 69120,
    (8, 0, 8, 1): 34560, (8, 1, 8, 2): 69120, (8, 2, 8, 3): 207360,
}


def attach_true_sph(deals: list[dict], cfg: dict) -> list[dict]:
    """
    TRUE SILVER / HOUR RANKER:
    Estimates exact execution minutes from verified map counts & Ox trips,
    attaches `est_mins`, `sph` (Silver/Hour), and enriches `est_time`.
    """
    mount_cap = MOUNTS.get(cfg.get("mount"), 3657) * (1.30 if cfg.get("pork_pie") else 1.0)
    rank_sph = bool(cfg.get("rank_by_sph", True))

    for d in deals:
        dtype = d.get("type", "")
        if dtype in ("ENCHANT", "TRANSMUTE"):
            stops = [d.get("buy_city")]
            extra = 3.5
            trips = 1
        elif dtype == "RINGLOOP":
            stops = [x.strip() for x in d.get("route_display", "").split("➔")]
            extra = 6.0
            trips = 1
        elif dtype == "ROUNDTRIP":
            stops = [d.get("buy_city"), d.get("sell_city"), d.get("buy_city")]
            extra = 4.0
            trips = 1
        elif dtype == "REFINE":
            stops = [d.get("buy_city"), d.get("refine_city"), d.get("sell_city")]
            total_w = d.get("req_raw_qty", 0) * item_weight(d.get("raw_id", "T4_HIDE")) + d.get("req_prev_qty", 0) * item_weight(d.get("prev_id", "T3_LEATHER"))
            trips = max(1, int((total_w + mount_cap - 1) // max(1.0, mount_cap)))
            extra = 4.5
        elif dtype in ("CRAFT", "SADDLE", "FCAPE"):
            stops = [d.get("buy_city"), d.get("craft_city") or d.get("buy_city"), d.get("sell_city")]
            trips = 1
            extra = 4.0
        else:
            stops = [d.get("buy_city"), d.get("sell_city")]
            total_w = d.get("qty", 1) * item_weight(d.get("item_id", "T4_HIDE"))
            trips = max(1, int((total_w + mount_cap - 1) // max(1.0, mount_cap)))
            extra = 3.0

        est_mins = estimate_route_minutes(stops, trips=trips, extra_mins=extra)
        sph = int((d.get("profit", 0) / max(1.0, est_mins)) * 60.0)
        d["est_mins"] = round(est_mins, 1)
        d["sph"] = sph
        if "M/h" not in d.get("est_time", "") and "K/h" not in d.get("est_time", ""):
            d["est_time"] = f"⏱️ {money(sph)}/h • {d.get('est_time', '')}"

    if rank_sph:
        return sorted(deals, key=lambda x: (x.get("sph", 0) * (x.get("conf_num", 60) / 100.0)), reverse=True)
    return sorted(deals, key=lambda x: x.get("score", 0), reverse=True)


def scan_transmutation_ops(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """
    TRANSMUTATION ARBITRAGE RADAR (التحويل السري للخامات):
    Scans Tier-Up & Enchant-Up transmutations for all Raw Resources.
    Finds deals where (Source Raw + Transmute Silver Fee) < Target Raw Price in same or best Royal City!
    """
    p_idx, out = build_price_index(rows, cities), []
    tax, setup = 0.04 if cfg.get("premium") else 0.08, 0.025
    max_age = int(cfg.get("max_age_min", 180))
    cur_city = cfg.get("current_city", "All")
    disc_pct = max(0.0, min(50.0, float(cfg.get("global_discount_pct", 15))))
    disc_mult = 1.0 - (disc_pct / 100.0)
    avg_p_map = cfg.get("_avg_price_map", {})

    for res_key, (raw_code, _, _, _) in RESOURCES.items():
        for (st, se, dt, de), base_fee in TRANSMUTE_BASE_FEE.items():
            if raw_code == "ROCK" and (se > 0 or de > 0):
                continue
            src_id = iid(raw_code, st, se)
            dst_id = iid(raw_code, dt, de)
            fee_u = int(round(base_fee * disc_mult))

            for c in cities:
                if cur_city != "All" and c != cur_city:
                    continue
                sr = p_idx.get((src_id, c))
                dr = p_idx.get((dst_id, c))
                if not (sr and dr):
                    continue
                src_buy, sa = sr.get("sell_price_min") or 0, sr.get("_sell_age_min", 999999)
                if src_buy <= 0 or sa > max_age:
                    continue

                unit_cost = src_buy + fee_u
                dst_inst, dia = dr.get("buy_price_max") or 0, dr.get("_buy_age_min", 999999)
                dst_ord_raw, doa = dr.get("sell_price_min") or 0, dr.get("_sell_age_min", 999999)
                dst_ord = realistic_sell_price(int(dst_ord_raw), avg_p_map.get((dst_id, c), 0)) if dst_ord_raw > 0 else 0

                inst_prof = (dst_inst * (1.0 - tax) - unit_cost) if (dst_inst > 0 and dia <= max_age) else -1
                ord_prof = (dst_ord * (1.0 - tax - setup) - unit_cost) if (dst_ord > 0 and doa <= max_age) else -1

                if inst_prof > 0 and inst_prof >= ord_prof:
                    sell_p, unit_prof, sell_age, used_setup = dst_inst, inst_prof, dia, 0.0
                    sell_lbl = "⚡ بيع فوري (0 انتظار)"
                elif ord_prof > 0:
                    sell_p, unit_prof, sell_age, used_setup = dst_ord, ord_prof, doa, setup
                    sell_lbl = "📦 Sell Order (نفس المدينة)"
                else:
                    continue

                roi = (unit_prof / max(1, unit_cost)) * 100.0
                if roi > 120.0 or roi < cfg.get("min_roi", 4.0):
                    continue

                daily_vol = vol_map.get((dst_id, c), 0)
                if 0 < daily_vol < 15:
                    continue
                qty, _ = get_trade_limits(cfg, unit_cost, item_weight(dst_id), daily_vol, max_cap_default=400)
                if qty <= 0:
                    continue
                tot_prof = int(unit_prof * qty)
                if tot_prof < cfg.get("min_profit", 10000):
                    continue

                worst_age = max(sa, sell_age)
                conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                out.append({
                    "id": str(uuid.uuid4()), "type": "TRANSMUTE",
                    "score": score_deal(tot_prof, roi, conf_num, worst_age) * 1.35,
                    "item_id": dst_id,
                    "item_label": f"⚗️ {item_en_name(dst_id)} [T{st}.{se} ➔ T{dt}.{de}]",
                    "copy_name": item_en_name(src_id), "copy_price": str(sell_p),
                    "buy_city": c, "sell_city": c,
                    "route_display": f"⚗️ نفس المدينة ({c}) — بدون سفر",
                    "map_route": f"⚗️ محطة التكرير (تاب Transmute) في {c}",
                    "qty": qty, "sell_price": sell_p, "cost": int(unit_cost * qty), "sell_setup": used_setup,
                    "profit": tot_prof, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
                    "daily_vol": daily_vol, "conf_str": conf_str, "est_time": sell_lbl,
                    "cargo": RLM(f"⚗️ بدون سفر! رسوم التحويل ~{fee_u:,} Silver/قطعة (بخصم {int(disc_pct)}%) — اتأكد من الرسوم جوه تاب Transmute قبل التنفيذ."),
                    "steps": [
                        make_step(
                            f"1️⃣ شراء الخام في {ltr(c)} (بدون سفر)",
                            [
                                f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(item_label(src_id))}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{qty:,}')} حتة</b>",
                                f"<b>طريقة الشراء:</b> {buy_mode_ar('Instant Buy')} بسعر <b style='color:#38BDF8;'>{ltr(f'≤ {src_buy:,} Silver')}</b>",
                            ],
                            color="#38BDF8", copy=item_en_name(src_id), btn="📋 انسخ الخام", copy2=str(qty), btn2="📋 الكمية"
                        ),
                        make_step(
                            f"2️⃣ التحويل في تاب Transmute ({ltr(c)})",
                            [f"افتح محطة التكرير ➔ تاب <b>Transmute</b> وحوّلهم إلى <b>{ltr(item_label(dst_id))}</b> (رسوم التحويل ~{ltr(f'{fee_u:,} Silver')} للقطعة)"],
                            color="#C084FC"
                        ),
                        make_step(
                            f"3️⃣ البيع في نفس المدينة ({ltr(c)})",
                            [
                                f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(item_label(dst_id))}</b> ({ltr(f'{qty:,}')} حتة)",
                                f"<b>طريقة البيع:</b> {sell_mode_ar(used_setup == 0.0)}",
                                f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{sell_p:,} Silver')}</b> للقطعة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(tot_prof)}')}</b>",
                            ],
                            color="#4ADE80", copy=str(sell_p), btn="📋 سعر البيع"
                        ),
                    ],
                })
    return attach_true_sph(filter_diversity(out, limit_per_item=2), cfg)


def scan_saddling_ops(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """
    MOUNT SADDLING RADAR (تسريج الدواب في الـ Saddler — استغلال الجلد والخشب!):
    Exact Albion rules: Grown Animal has 0% RRR; Refined Mats get 15.2% RRR (43.5% with Focus).
    """
    p_idx, out = build_price_index(rows, cities), []
    tax, setup = 0.04 if cfg.get("premium") else 0.08, 0.025
    rrr_mat = 0.435 if cfg.get("use_focus") else 0.152
    eff_mat = 1.0 - rrr_mat
    max_age = int(cfg.get("max_age_min", 180))
    cur_city = cfg.get("current_city", "All")
    avg_p_map = cfg.get("_avg_price_map", {})

    for mount_id, (m_label, w, animal_id, animal_en, mats) in SADDLING_RECIPES.items():
        # Best animal price
        a_opts = [
            (r.get("sell_price_min"), c, r.get("_sell_age_min", 999999))
            for c in cities if (r := p_idx.get((animal_id, c)))
            and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age
        ]
        if not a_opts:
            continue
        animal_p, animal_c, animal_age = min(a_opts, key=lambda x: x[0])

        # Best refined material prices
        mat_plan, mat_cost_u, worst_age, missing = [], 0.0, animal_age, False
        for m_code, m_t, m_qty in mats:
            m_id = iid(m_code, m_t, 0)
            m_opts = [
                (r.get("sell_price_min"), c, r.get("_sell_age_min", 999999))
                for c in cities if (r := p_idx.get((m_id, c)))
                and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age
            ]
            if not m_opts:
                missing = True
                break
            mp, mc, ma = min(m_opts, key=lambda x: x[0])
            worst_age = max(worst_age, ma)
            mat_cost_u += (m_qty * mp) * eff_mat
            mat_plan.append((m_id, mc, mp, m_qty))
        if missing:
            continue

        # Best mount sell price (Instant or Sell Order)
        s_opts, i_opts = [], []
        for c in cities:
            r = p_idx.get((mount_id, c))
            if not r:
                continue
            sp, sa = r.get("sell_price_min") or 0, r.get("_sell_age_min", 999999)
            bp, ba = r.get("buy_price_max") or 0, r.get("_buy_age_min", 999999)
            if sp > 0 and sa <= max_age:
                s_opts.append((realistic_sell_price(int(sp), avg_p_map.get((mount_id, c), 0)), c, sa))
            if bp > 0 and ba <= max_age:
                i_opts.append((int(bp), c, ba))

        best_s = max(s_opts, key=lambda x: x[0], default=None)
        best_i = max(i_opts, key=lambda x: x[0], default=None)
        if not (best_s or best_i):
            continue

        t_m, _, _ = parse_iid(mount_id)
        station_fee = calc_station_fee_unit(max(4, t_m), 0, int(cfg.get("usage_fee", 400))) * 2.0
        unit_cost = animal_p + mat_cost_u + station_fee

        ord_prof = (best_s[0] * (1.0 - tax - setup) - unit_cost) if best_s else -1e9
        inst_prof = (best_i[0] * (1.0 - tax) - unit_cost) if best_i else -1e9

        if inst_prof > 0 and inst_prof >= ord_prof:
            sell_p, sell_c, sell_age, unit_prof, used_setup = best_i[0], best_i[1], best_i[2], inst_prof, 0.0
            sell_lbl = "⚡ فوري (Buy Order)"
        elif best_s and ord_prof > 0:
            sell_p, sell_c, sell_age, unit_prof, used_setup = best_s[0], best_s[1], best_s[2], ord_prof, setup
            sell_lbl = "📦 Sell Order"
        else:
            continue

        if cur_city != "All" and cur_city not in ([animal_c, sell_c] + [x[1] for x in mat_plan]):
            continue

        roi = (unit_prof / max(1.0, unit_cost)) * 100.0
        if roi > 125.0 or roi < cfg.get("min_roi", 4.0):
            continue

        daily_vol = vol_map.get((mount_id, sell_c), 0)
        if 0 < daily_vol < 5:
            continue
        qty, _ = get_trade_limits(cfg, unit_cost, w, daily_vol, max_cap_default=25)
        qty = min(qty, 40)
        if qty <= 0:
            continue
        tot_prof = int(unit_prof * qty)
        if tot_prof < cfg.get("min_profit", 10000):
            continue

        worst_age = max(worst_age, sell_age)
        conf_num, conf_str = calc_confidence(worst_age, daily_vol)
        safe_path = format_multi_leg_route([animal_c, sell_c])

        steps = [
            make_step(
                f"1️⃣ اشترِ الحيوان من {ltr(animal_c)}",
                [
                    f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(animal_en)}</b>  |  <b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{qty:,}')}</b>",
                    f"<b>طريقة الشراء:</b> {buy_mode_ar('Instant Buy')} بسعر <b style='color:#38BDF8;'>{ltr(f'≤ {animal_p:,} Silver')}</b>",
                ],
                color="#38BDF8", copy=animal_en, btn="📋 اسم الحيوان", copy2=str(qty), btn2="📋 الكمية"
            )
        ]
        si = 2
        for m_id, mc, mp, mq in mat_plan:
            req_m = max(1, int(round(qty * mq * eff_mat)))
            steps.append(make_step(
                f"{si}️⃣ جهّز الخام المكرّر",
                [f"هات <b style='color:#FACC15;'>{ltr(f'{req_m:,}')} حتة {ltr(item_label(m_id))}</b> (من جلدك/خشبك أو اشتري من <b>{ltr(mc)}</b> بـ {ltr(f'≤ {mp:,} Silver')})"],
                color="#38BDF8", copy=item_en_name(m_id), btn="📋 اسم الخام"
            ))
            si += 1
        steps.append(make_step(
            f"{si}️⃣ التسريج في الـ Saddler ({ltr(animal_c)})",
            [f"سرّج <b style='color:#FACC15;'>{ltr(f'{qty:,}')} دابة</b> (بونص استرجاع {ltr(f'{rrr_mat*100:.1f}%')} للجلد/الخشب المكرّر)"],
            color="#C084FC"
        ))
        steps.append(make_step(
            f"{si+1}️⃣ بيع الدواب في {ltr(sell_c)}",
            [
                f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(m_label)}</b> ({ltr(f'{qty:,}')} دابة)",
                f"<b>طريقة البيع:</b> {sell_mode_ar(used_setup == 0.0)}",
                f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{sell_p:,} Silver')}</b> للدابة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(tot_prof)}')}</b>",
            ],
            color="#4ADE80", copy=str(sell_p), btn="📋 سعر البيع"
        ))

        out.append({
            "id": str(uuid.uuid4()), "type": "SADDLE",
            "score": score_deal(tot_prof, roi, conf_num, worst_age),
            "item_id": mount_id, "item_label": f"🐎 {m_label}",
            "copy_name": animal_en, "copy_price": str(sell_p),
            "buy_city": animal_c, "craft_city": animal_c, "sell_city": sell_c,
            "route_display": f"🐎 {animal_c} ➔ 💰 {sell_c}", "map_route": safe_path,
            "qty": qty, "sell_price": sell_p, "cost": int(unit_cost * qty), "sell_setup": used_setup,
            "profit": tot_prof, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
            "daily_vol": daily_vol, "conf_str": conf_str, "est_time": sell_lbl,
            "cargo": RLM(f"🐎 تحويل الجلد/الخشب المكرّر لدواب سريعة البيع: {qty:,}x {m_label} = +{money(tot_prof)} ({roi:.1f}% ROI)!"),
            "steps": steps,
        })
    return attach_true_sph(out, cfg)


def scan_faction_capes_ops(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """
    FACTION CAPES CRAFTING RADAR (كرافت كابات الفاكشن عالية الطلب للـ PvP/ZvZ):
    Exact recipe: 1x Base Cape (T{t}.@{e}) + 1x City Crest (T{t}_BP) + {1/3/5}x City Heart (0% RRR).
    """
    all_cities = list(cities) + (["Black Market"] if cfg.get("enable_black_market") else [])
    p_idx, out = build_price_index(rows, all_cities), []
    tax, setup = 0.04 if cfg.get("premium") else 0.08, 0.025
    max_age = int(cfg.get("max_age_min", 180))
    cur_city = cfg.get("current_city", "All")
    avg_p_map = cfg.get("_avg_price_map", {})

    for _, (ccode, cname, faction_city, heart_id, heart_en) in FACTION_CAPES.items():
        h_opts = [
            (r.get("sell_price_min"), c, r.get("_sell_age_min", 999999))
            for c in cities if (r := p_idx.get((heart_id, c)))
            and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age
        ]
        if not h_opts:
            continue
        heart_p, heart_c, heart_age = min(h_opts, key=lambda x: x[0])

        for t in (4, 5, 6):
            crest_id = f"T{t}_{ccode}_BP"
            cr_opts = [
                (r.get("sell_price_min"), c, r.get("_sell_age_min", 999999))
                for c in cities if (r := p_idx.get((crest_id, c)))
                and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age
            ]
            if not cr_opts:
                continue
            crest_p, crest_c, crest_age = min(cr_opts, key=lambda x: x[0])
            h_req = FACTION_HEART_REQ[t]

            for e in (0, 1, 2):
                base_cape_id = craft_iid("CAPE", t, e)
                out_cape_id = craft_iid(ccode, t, e)

                bc_opts = [
                    (r.get("sell_price_min"), c, r.get("_sell_age_min", 999999))
                    for c in cities if (r := p_idx.get((base_cape_id, c)))
                    and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age
                ]
                if not bc_opts:
                    continue
                bc_p, bc_c, bc_age = min(bc_opts, key=lambda x: x[0])

                sell_opts = []
                for c in cities:
                    r = p_idx.get((out_cape_id, c))
                    if r and (r.get("sell_price_min") or 0) > 0 and r.get("_sell_age_min", 999999) <= max_age:
                        rp = realistic_sell_price(int(r["sell_price_min"]), avg_p_map.get((out_cape_id, c), 0))
                        sell_opts.append((rp, c, r["_sell_age_min"], setup))
                if cfg.get("enable_black_market"):
                    bm = p_idx.get((out_cape_id, "Black Market"))
                    if bm and (bm.get("buy_price_max") or 0) > 0 and bm.get("_buy_age_min", 999999) <= max_age:
                        sell_opts.append((int(bm["buy_price_max"]), "Black Market", bm["_buy_age_min"], 0.0))

                if not sell_opts:
                    continue
                sell_p, sell_c, sell_age, used_setup = max(sell_opts, key=lambda x: x[0] * (1.0 - tax - x[3]))

                if cur_city != "All" and cur_city not in (bc_c, crest_c, heart_c, sell_c):
                    continue

                station_fee = calc_station_fee_unit(t, e, int(cfg.get("usage_fee", 400))) * 1.5
                unit_cost = bc_p + crest_p + (h_req * heart_p) + station_fee
                unit_prof = sell_p * (1.0 - tax - used_setup) - unit_cost
                if unit_prof <= 0:
                    continue
                roi = (unit_prof / max(1.0, unit_cost)) * 100.0
                if roi > 130.0 or roi < cfg.get("min_roi", 4.0):
                    continue

                daily_vol = vol_map.get((out_cape_id, sell_c), 0)
                if 0 < daily_vol < 5:
                    continue
                qty, _ = get_trade_limits(cfg, unit_cost, 1.5, daily_vol, max_cap_default=30)
                qty = min(qty, 40)
                if qty <= 0:
                    continue
                tot_prof = int(unit_prof * qty)
                if tot_prof < cfg.get("min_profit", 10000):
                    continue

                worst_age = max(heart_age, crest_age, bc_age, sell_age)
                conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                is_bm = (sell_c == "Black Market")
                safe_path = f"{bc_c} ➔ ☠️ Black Market" if is_bm else format_multi_leg_route([bc_c, sell_c])
                crest_en = item_en_name(crest_id)

                steps = [
                    make_step(f"1️⃣ اشترِ الكاب العادي من {ltr(bc_c)}", [f"<b style='color:#FACC15;'>{ltr(f'{qty:,}')}x {ltr(item_label(base_cape_id))}</b> ({buy_mode_ar('Instant Buy')} ≤ {ltr(f'{bc_p:,} Silver')})"], color="#38BDF8", copy=item_en_name(base_cape_id), btn="📋 Base Cape"),
                    make_step(f"2️⃣ اشترِ الـ Crest من {ltr(crest_c)}", [f"<b style='color:#FACC15;'>{ltr(f'{qty:,}')}x {ltr(crest_en)}</b> ({buy_mode_ar('Instant Buy')} ≤ {ltr(f'{crest_p:,} Silver')})"], color="#38BDF8", copy=crest_en, btn="📋 Crest"),
                    make_step(f"3️⃣ اشترِ القلوب من {ltr(heart_c)}", [f"<b style='color:#FACC15;'>{ltr(f'{qty * h_req:,}')}x {ltr(heart_en)}</b> ({ltr(h_req)} لكل كاب — ≤ {ltr(f'{heart_p:,} Silver')})"], color="#38BDF8", copy=heart_en, btn=f"📋 {heart_en}"),
                    make_step(
                        f"4️⃣ كرافت في Toolmaker ثم البيع في {ltr(sell_c)}",
                        [
                            f"<b>هتبيع إيه:</b> <b style='color:#FFFFFF;'>{ltr(item_label(out_cape_id))}</b> ({ltr(f'{qty:,}')} كاب)",
                            f"<b>طريقة البيع:</b> {sell_mode_ar(is_bm, sell_c)}",
                            f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{sell_p:,} Silver')}</b> للقطعة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(tot_prof)}')}</b>",
                        ],
                        color="#4ADE80", copy=str(sell_p), btn="📋 سعر البيع"
                    ),
                ]
                out.append({
                    "id": str(uuid.uuid4()), "type": "FCAPE",
                    "score": score_deal(tot_prof, roi, conf_num, worst_age),
                    "item_id": out_cape_id, "item_label": f"🦸 {item_label(out_cape_id)}",
                    "copy_name": crest_en, "copy_price": str(sell_p),
                    "buy_city": bc_c, "craft_city": bc_c, "sell_city": sell_c,
                    "route_display": f"🦸 {bc_c} ➔ 💰 {sell_c}", "map_route": safe_path,
                    "qty": qty, "sell_price": sell_p, "cost": int(unit_cost * qty), "sell_setup": used_setup,
                    "profit": tot_prof, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
                    "daily_vol": daily_vol, "conf_str": conf_str,
                    "est_time": "☠️ كاش BM" if is_bm else estimate_sell_time(qty, daily_vol),
                    "cargo": RLM(f"🦸 كابات فاكشن عالية السحب في الـ PvP: {qty:,}x {item_label(out_cape_id)} = +{money(tot_prof)} ({roi:.1f}% ROI)!"),
                    "steps": steps,
                })
    return attach_true_sph(filter_diversity(out, limit_per_item=1), cfg)


def scan_quality_snipes(rows: list[dict], vol_map: dict, cfg: dict, cities: list[str]) -> list[dict]:
    """
    QUALITY 1-4 SNIPING RADAR (قناص فرق الكواليتي: Good / Outstanding / Excellent):
    Finds underpriced Quality 2, 3, or 4 gear/faction capes in City A and flips them in City B or Black Market!
    """
    all_cities = list(cities) + (["Black Market"] if cfg.get("enable_black_market") else [])
    city_set = set(all_cities)
    tax, setup = 0.04 if cfg.get("premium") else 0.08, 0.025
    max_age = int(cfg.get("max_age_min", 180))
    cur_city = cfg.get("current_city", "All")

    # Build multi-quality index: (item_id, quality) -> list of city rows
    by_iq = {}
    for r in rows:
        c, item = r.get("city"), r.get("item_id")
        q = int(r.get("quality", 1) or 1)
        if c not in city_set or not item or q not in (2, 3, 4):
            continue
        if (r.get("sell_price_min") or 0) <= 0 and (r.get("buy_price_max") or 0) <= 0:
            continue
        by_iq.setdefault((item, q), []).append(r)

    out = []
    for (item_id, q), rr in by_iq.items():
        q_name = QUALITY_NAMES.get(q, f"Q{q}")
        w = item_weight(item_id)
        for a in rr:
            if a["city"] == "Black Market":
                continue
            if cur_city != "All" and a["city"] != cur_city:
                continue
            buy, aa = a.get("sell_price_min") or 0, a.get("_sell_age_min", 999999)
            if buy <= 0 or aa > max_age:
                continue

            for b in rr:
                if a["city"] == b["city"]:
                    continue
                is_bm = (b["city"] == "Black Market")
                if is_bm:
                    sell, ba, used_setup = b.get("buy_price_max") or 0, b.get("_buy_age_min", 999999), 0.0
                else:
                    raw_s, ba = b.get("sell_price_min") or 0, b.get("_sell_age_min", 999999)
                    sell, used_setup = max(1, int(raw_s) - 1) if raw_s > 0 else 0, setup

                if sell <= 0 or ba > max_age:
                    continue
                net_u = sell * (1.0 - tax - used_setup) - buy
                if net_u <= 0:
                    continue
                roi = (net_u / buy) * 100.0
                if roi > 125.0 or roi < max(6.0, cfg.get("min_roi", 4.0)):
                    continue

                daily_vol = vol_map.get((item_id, b["city"]), 0)
                if 0 < daily_vol < 8:
                    continue
                qty, _ = get_trade_limits(cfg, buy, w, daily_vol, max_cap_default=15)
                qty = min(qty, 20)
                if qty <= 0:
                    continue
                tot_prof = int(net_u * qty)
                if tot_prof < cfg.get("min_profit", 10000):
                    continue

                worst_age = max(aa, ba)
                conf_num, conf_str = calc_confidence(worst_age, daily_vol)
                safe_path = f"⚠️ {a['city']} ➔ ☠️ Black Market" if is_bm else format_safe_route(a["city"], b["city"])
                map_path = f"⚠️ {a['city']} ➔ Red Zone ➔ Caerleon" if is_bm else format_safe_map_route(a["city"], b["city"])
                out.append({
                    "id": str(uuid.uuid4()), "type": "QUALITY",
                    "score": score_deal(tot_prof, roi, conf_num, worst_age),
                    "item_id": item_id, "quality": q,
                    "item_label": f"✨ [{q_name}] {item_label(item_id)}",
                    "copy_name": item_en_name(item_id), "copy_price": str(sell),
                    "buy_city": a["city"], "sell_city": b["city"],
                    "route_display": safe_path, "map_route": map_path,
                    "qty": qty, "sell_price": sell, "cost": int(buy * qty), "sell_setup": used_setup,
                    "profit": tot_prof, "roi": roi, "conf_num": conf_num, "worst_age": worst_age,
                    "daily_vol": daily_vol, "conf_str": f"✨ {q_name} | {fmt_age(worst_age)}",
                    "est_time": "☠️ كاش BM" if is_bm else estimate_sell_time(qty, daily_vol),
                    "cargo": RLM(f"✨ صيدة كواليتي ({q_name}): اشتري من {a['city']} بـ ≤ {buy:,} وبيع في {b['city']} بـ {sell:,}!"),
                    "steps": [
                        make_step(
                            f"1️⃣ شراء كواليتي {ltr(q_name)} من {ltr(a['city'])}",
                            [
                                f"<b>الصنف:</b> <b style='color:#FFFFFF;'>{ltr(item_label(item_id))}</b>  |  <b>الكواليتي:</b> <b style='color:#FACC15;'>{ltr(q_name)}</b>",
                                f"<b>الكمية:</b> <b style='color:#FACC15;'>{ltr(f'{qty:,}')}</b>  |  <b>طريقة الشراء:</b> {buy_mode_ar('Instant Buy')} بسعر <b style='color:#38BDF8;'>{ltr(f'≤ {buy:,} Silver')}</b>",
                            ],
                            color="#FACC15", copy=item_en_name(item_id), btn="📋 انسخ الاسم"
                        ),
                        make_step(f"2️⃣ النقل إلى {ltr(b['city'])}", [f"<b>الطريق:</b> <b style='color:#FACC15;'>{ltr(map_path)}</b>"], color="#C084FC"),
                        make_step(
                            f"3️⃣ البيع في {ltr(b['city'])}",
                            [
                                f"<b>طريقة البيع:</b> {sell_mode_ar(is_bm, b['city'])}",
                                f"<b>سعر البيع:</b> <b style='color:#4ADE80;'>{ltr(f'{sell:,} Silver')}</b> للقطعة ➔ صافي الربح: <b style='color:#4ADE80;'>{ltr(f'+{money(tot_prof)}')}</b>",
                            ],
                            color="#4ADE80", copy=str(sell), btn="📋 سعر البيع"
                        ),
                    ],
                })
    return attach_true_sph(filter_diversity(out, limit_per_item=2), cfg)
