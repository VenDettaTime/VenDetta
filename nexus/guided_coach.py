"""
VenDetta v63.6 — One-Step Guided Live Wizard & Exact Order-Book Walker (`nexus/guided_coach.py`)
ZERO confusion, ZERO conflicting API estimates, ONE giant clear action at a time:
  - Walks you step-by-step (Step 1 Buy -> Step 2 Stone [if Enchant] -> Step 3 Buyer/Sell Check)
  - Auto-copies the exact next search name the instant each step is read from Albion's Marketplace!
  - Catches common mistakes immediately (e.g., forgetting to switch Enchantment `.0 -> .1` or opening `Buy` instead of `Create Buy Order -> Order`!)
  - Prints ONE giant unmistakable Green Shopping List with the EXACT unit count (`اشترِ بالظبط X قطعة`) or Red Trap Abort!
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import urllib.request

try:
    import requests as _requests
except Exception:
    _requests = None
try:
    import certifi as _certifi
except Exception:
    _certifi = None

from .engine import money
from .quant import city_ar
from .foundry_sniper import (
    _en, _num, _enchant_mat_count, stone_search_name, official_en_name,
)

EUROPE_HISTORY_API = "https://europe.albion-online-data.com/api/v2/stats/history"


def _parse_tier_ench(item_id: str) -> tuple[str, str]:
    u = str(item_id or "").upper().strip()
    t = f"T{u[1]}" if (len(u) >= 2 and u[0] == "T" and u[1].isdigit()) else "الكل"
    e = f".{u.split('@')[1]}" if "@" in u else ".0"
    return (t, e)


def fetch_24h_history_map(item_ids: list[str], cities: tuple[str, ...], timeout: float = 10.0) -> dict[tuple[str, str], tuple[int, int]]:
    """Fetches real 24h sales volume (`item_count`) & average price (`avg_price`) for candidate deals (<1.5s!)."""
    uniq = sorted({str(x) for x in item_ids if x})
    if not uniq:
        return {}
    loc_str = ",".join(sorted(set(cities)))
    chunks = [uniq[i:i + 40] for i in range(0, len(uniq), 40)]
    verify_opt = _certifi.where() if _certifi is not None else True

    def _one(ch: list[str]) -> dict[tuple[str, str], tuple[int, int]]:
        url = f"{EUROPE_HISTORY_API}/{','.join(ch)}.json"
        params = {"locations": loc_str, "time-scale": 24, "qualities": "1"}
        hdrs = {"User-Agent": "VenDetta-OneStepWizard/63.6", "Accept-Encoding": "gzip, deflate"}
        data = None
        for _ in range(2):
            try:
                if _requests is not None:
                    try:
                        r = _requests.get(url, params=params, headers=hdrs, timeout=timeout, verify=verify_opt)
                    except Exception as ssl_e:
                        if "SSL" in str(ssl_e).upper() or "CERT" in str(ssl_e).upper():
                            r = _requests.get(url, params=params, headers=hdrs, timeout=timeout, verify=False)
                        else:
                            raise
                    if r.status_code == 200:
                        data = r.json()
                        break
                else:
                    loc_enc = loc_str.replace(" ", "%20")
                    req = urllib.request.Request(f"{url}?locations={loc_enc}&time-scale=24&qualities=1", headers={"User-Agent": "VenDetta-OneStepWizard/63.6"})
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        break
            except Exception:
                continue
        local: dict[tuple[str, str], tuple[int, int]] = {}
        if isinstance(data, list):
            for entry in data:
                iid = str(entry.get("item_id") or "")
                city = str(entry.get("location") or "")
                pts = entry.get("data") or []
                if not iid or not city or not pts:
                    continue
                rec = pts[-2:]
                vol = int(sum(int(p.get("item_count") or 0) for p in rec) / max(1, len(rec)))
                ps = [int(p.get("avg_price") or 0) for p in rec if int(p.get("avg_price") or 0) > 0]
                avg_p = int(sum(ps) / len(ps)) if ps else 0
                prev = local.get((iid, city))
                if prev is None or vol > prev[0]:
                    local[(iid, city)] = (vol, avg_p)
        return local

    out: dict[tuple[str, str], tuple[int, int]] = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(_one, c) for c in chunks]
        for fut in as_completed(futs):
            try:
                out.update(fut.result())
            except Exception:
                pass
    return out


def normalize_deal_for_coach(d: dict, engine_key: str, hist_map: dict, salvage_yield: int = 9) -> dict | None:
    """Converts any engine deal into a unified Zero-Memorization Guided Wizard Mission!"""
    city = str(d.get("city") or "")
    if not city:
        return None

    m: dict = {
        "engine": engine_key,
        "kind": str(d.get("kind") or ""),
        "title": str(d.get("name") or d.get("pool") or ""),
        "city": city,
        "sell_city": str(d.get("sell_city") or city),
        "building": str(d.get("building") or "Marketplace"),
        "est_profit": int(d.get("profit") or d.get("ev_profit") or 0),
        "est_profit_unit": int(d.get("profit_unit") or d.get("profit") or 0),
        "est_roi": float(d.get("roi") or d.get("ev_roi") or 0.0),
        "est_buy_price": int(d.get("buy_price") or d.get("gear_price") or d.get("craft_cost") or 0),
        "est_sell_price": int(d.get("sell_price") or d.get("salvage_net") or 0),
        "max_buy_price": int(d.get("max_buy_price") or d.get("buy_price") or 0),
        "is_instant": bool(d.get("is_instant", False)),
        "age_label": str(d.get("age_label") or f"⏱️ {int(round(float(d.get('age_min', 0))))}د"),
        "buy_copy": str(d.get("buy_copy") or ""),
        "mat_copy": "",
        "sell_copy": str(d.get("sell_copy") or d.get("buy_copy") or ""),
        "buy_id": "",
        "mat_id": "",
        "mat_ratio": 0,
        "sell_id": "",
        "sell_ratio": 1,
        "buy_ratio": 1,
        "buy_tier": "الكل",
        "buy_ench": ".0",
        "sell_tier": "الكل",
        "sell_ench": ".0",
        "qual_req": 1,
        "qual_label": "Normal (عادي)",
        "guide_eg": str(d.get("guide_eg") or ""),
    }

    if engine_key == "salvage":
        aid = str(d.get("item_id") or "")
        t_ch = aid[1] if len(aid) > 1 and aid[1].isdigit() else "6"
        st_lbl = str(d.get("stone_label") or "")
        st_t = "SHARD_AVALONIAN" if "Avalonian" in st_lbl else ("RELIC" if "Relic" in st_lbl else ("SOUL" if "Soul" in st_lbl else "RUNE"))
        sid = f"T{t_ch}_{st_t}"
        m["buy_id"] = aid
        m["sell_id"] = sid
        m["sell_ratio"] = int(salvage_yield)
        m["buy_tier"], m["buy_ench"] = f"T{t_ch}", "Artifact"
        m["sell_tier"], m["sell_ench"] = f"T{t_ch}", "بدون إنشانت"
    elif engine_key == "enchant":
        dst_id = str(d.get("item_id") or "")
        base_id = dst_id.split("@")[0]
        dst_e = int(dst_id.split("@")[1]) if "@" in dst_id else 1
        src_e = max(0, dst_e - 1)
        src_id = base_id if src_e == 0 else f"{base_id}@{src_e}"
        t_ch = base_id[1] if len(base_id) > 1 and base_id[1].isdigit() else "5"
        st_t = {1: "RUNE", 2: "SOUL", 3: "RELIC"}.get(dst_e, "RUNE")
        m["buy_id"] = src_id
        m["mat_id"] = f"T{t_ch}_{st_t}"
        m["mat_ratio"] = _enchant_mat_count(base_id)
        m["mat_copy"] = stone_search_name(int(t_ch), st_t)
        m["sell_id"] = dst_id
        m["sell_copy"] = str(d.get("buy_copy") or "")
        m["buy_tier"], m["buy_ench"] = f"T{t_ch}", f".{src_e}"
        m["sell_tier"], m["sell_ench"] = f"T{t_ch}", f".{dst_e}"
    elif engine_key == "t5to1":
        t_map = {"Adept's": 4, "Expert's": 5, "Master's": 6, "Grandmaster's": 7, "Elder's": 8}
        bc = m["buy_copy"]
        t_low = next((tv for tk, tv in t_map.items() if tk in bc), 5)
        st_t = "SHARD_AVALONIAN" if "Avalonian" in bc else ("RELIC" if "Relic" in bc else ("SOUL" if "Soul" in bc else "RUNE"))
        m["buy_id"] = f"T{t_low}_{st_t}"
        m["sell_id"] = f"T{t_low + 1}_{st_t}"
        m["buy_ratio"] = 5
        m["sell_ratio"] = 1
        m["buy_tier"], m["buy_ench"] = f"T{t_low}", "بدون إنشانت"
        m["sell_tier"], m["sell_ench"] = f"T{t_low + 1}", "بدون إنشانت"
    elif engine_key == "flip":
        iid = str(d.get("item_id") or "")
        m["buy_id"] = iid
        m["sell_id"] = iid
        m["buy_tier"], m["buy_ench"] = _parse_tier_ench(iid)
        m["sell_tier"], m["sell_ench"] = m["buy_tier"], m["buy_ench"]
    elif engine_key == "quality":
        iid = str(d.get("item_id") or "")
        m["buy_id"] = iid
        m["sell_id"] = iid
        m["buy_tier"], m["buy_ench"] = _parse_tier_ench(iid)
        m["sell_tier"], m["sell_ench"] = m["buy_tier"], m["buy_ench"]
        if "Excellent" in m["title"]:
            m["qual_req"] = 4
            m["qual_label"] = "Excellent (Q4)"
        elif "Outstanding" in m["title"]:
            m["qual_req"] = 3
            m["qual_label"] = "Outstanding (Q3)"
        elif "Masterpiece" in m["title"]:
            m["qual_req"] = 5
            m["qual_label"] = "Masterpiece (Q5)"
    elif engine_key == "craft":
        iid = str(d.get("item_id") or "")
        m["sell_id"] = iid
        m["buy_tier"], m["buy_ench"] = _parse_tier_ench(iid)
        m["sell_tier"], m["sell_ench"] = m["buy_tier"], m["buy_ench"]
    elif engine_key == "caerleon_bm":
        m["bm_mode"] = str(d.get("bm_mode") or "direct")
        m["buy_id"] = str(d.get("buy_id") or d.get("item_id") or "")
        m["mat_id"] = str(d.get("mat_id") or "")
        m["mat_ratio"] = int(d.get("mat_ratio") or 0)
        m["mat_copy"] = str(d.get("mat_copy") or "")
        m["sell_id"] = str(d.get("sell_id") or d.get("item_id") or "")
        m["sell_city"] = "Black Market"
        m["reroll_est"] = int(d.get("reroll_est") or 0)
        m["buy_tier"], m["buy_ench"] = _parse_tier_ench(m["buy_id"])
        m["sell_tier"], m["sell_ench"] = _parse_tier_ench(m["sell_id"])
        qr = int(d.get("qual_req") or 1)
        m["qual_req"] = qr
        m["qual_label"] = {3: "Outstanding (Q3)", 4: "Excellent (Q4)", 5: "Masterpiece (Q5)"}.get(qr, "Normal (عادي)")
    else:
        return None

    h_sell = hist_map.get((m["sell_id"], m["sell_city"])) if m["sell_id"] else None
    h_buy = hist_map.get((m["buy_id"], m["city"])) if m["buy_id"] else None
    vol_24h = int(h_sell[0]) if h_sell else (int(h_buy[0]) if h_buy else -1)
    avg_24h = int(h_sell[1]) if h_sell else 0
    m["vol_24h"] = vol_24h
    m["avg_24h"] = avg_24h

    liq_bonus = 180_000 if vol_24h >= 100 else (90_000 if vol_24h >= 20 else (-40_000 if vol_24h >= 0 else -20_000))
    inst_bonus = 500_000 if m["is_instant"] else 0
    slow_t3_penalty = -120_000 if (engine_key == "enchant" and m["sell_ench"] == ".3" and not m["is_instant"]) else 0
    roi_bonus = min(40_000, int(m["est_roi"] * 800))
    bm_bonus = 220_000 if engine_key == "caerleon_bm" else 0
    # v64.0 HIGH-PROFIT SCALING RANK: Rewards Caerleon->BM zero-transport & big instant profits up to +600K!
    m["_score"] = inst_bonus + bm_bonus + liq_bonus + slow_t3_penalty + int(min(m["est_profit"], 600_000)) + roi_bonus
    return m


def build_guided_coach_queue(
    salv: list[dict],
    ench: list[dict],
    qcb: list[dict],
    t51: list[dict],
    craft: list[dict],
    flips: list[dict],
    hist_map: dict,
    salvage_yield: int = 9,
    max_items: int = 10,
    instant_only: bool = False,
    allow_buy_orders: bool = False,
    caerleon_bm: list[dict] | None = None,
) -> list[dict]:
    """Automatically selects the Top 10 cleanest same-city deals (including Caerleon Zero-Transport BM!)."""
    pool: list[dict] = []
    sources = [
        ("caerleon_bm", (caerleon_bm or [])[:15]),
        ("salvage", salv[:12]),
        ("enchant", ench[:12]),
        ("t5to1",   t51[:10]),
        ("quality", qcb[:8]),
        ("craft",   craft[:10]),
    ]
    if allow_buy_orders:
        sources.append(("flip", flips[:10]))
    for ekey, lst in sources:
        for d in lst:
            if not d.get("same_city", True):
                continue
            nd = normalize_deal_for_coach(d, ekey, hist_map, salvage_yield=salvage_yield)
            if nd is None:
                continue
            if instant_only and not nd["is_instant"]:
                continue
            if nd["vol_24h"] == 0 and ekey in ("enchant", "flip", "craft"):
                continue
            pool.append(nd)

    pool.sort(key=lambda x: (-x["_score"], -x["est_profit"]))
    picked: list[dict] = []
    per_eng: dict[str, int] = {}
    cap_per_eng = 8 if (caerleon_bm and len(caerleon_bm) >= 3) else (5 if instant_only else 3)
    for item in pool:
        ek = item["engine"]
        if per_eng.get(ek, 0) >= cap_per_eng:
            continue
        picked.append(item)
        per_eng[ek] = per_eng.get(ek, 0) + 1
        if len(picked) >= max_items:
            break
    return picked


def _expand_orders(orders: list[tuple[int, int, int]], ascending: bool, min_qual: int = 1, max_qual: int = 5, cap_units: int = 10000) -> list[int]:
    filtered = [(int(p), int(a)) for p, a, q in orders if int(p) > 0 and int(a) > 0 and min_qual <= int(q) <= max_qual]
    filtered.sort(key=lambda x: x[0] if ascending else -x[0])
    stream: list[int] = []
    for p, a in filtered:
        take = min(a, cap_units - len(stream))
        if take <= 0:
            break
        stream.extend([p] * take)
    return stream


def _filter_badge(tier: str, ench: str, tab_name: str, extra: str = "") -> str:
    e_num = ench.lstrip(".") if ench.startswith(".") else ench
    e_txt = f"Enchantment: {e_num}" if ench.startswith(".") else ench
    parts = [
        f"<span style='background:#1E3A5F; color:#7DD3FC; padding:2px 8px; border-radius:5px; font-weight:900;'>التاب: {tab_name}</span>",
        f"<span style='background:#1E293B; color:#FDE047; padding:2px 8px; border-radius:5px; font-weight:900;'>Tier: {tier}</span>",
        f"<span style='background:#3B0764; color:#E9D5FF; padding:2px 8px; border-radius:5px; font-weight:900;'>{e_txt}</span>",
    ]
    if extra:
        parts.append(f"<span style='background:#14532D; color:#86EFAC; padding:2px 8px; border-radius:5px; font-weight:900;'>{extra}</span>")
    return " &nbsp; ".join(parts)


def _wizard_checking_html(
    m: dict,
    step_num: int,
    total_steps: int,
    checklist_rows: list[str],
    now_title: str,
    now_instructions: str,
    filter_html: str,
    hint_warn: str = "",
) -> str:
    chk_html = "".join(f"<div style='margin-bottom:4px;'>{r}</div>" for r in checklist_rows)
    warn_blk = (
        f"<div style='background:#451A03; border:1px solid #F59E0B; border-radius:7px; padding:7px 10px; margin-top:8px; color:#FDE68A; font-weight:800;'>{hint_warn}</div>"
        if hint_warn else ""
    )
    mode_tag = "⚡ كاش فوري (بدون انتظار)" if m.get("is_instant") else "⏳ بيع بأوردر (Sell Order)"
    return (
        "<div dir='rtl' style='font-family:Segoe UI,Tahoma; color:#F1F5F9; line-height:1.6;'>"
        f"<div style='background:#111827; border:1px solid #1F2937; border-radius:8px; padding:8px 12px; margin-bottom:10px;'>"
        f"<div style='color:#94A3B8; font-size:11.5px; margin-bottom:5px;'><b>📋 تقدم الفحص الحي ({step_num} من {total_steps})</b> &nbsp;•&nbsp; {city_ar(m['city'])} &nbsp;•&nbsp; {mode_tag} &nbsp;•&nbsp; <span style='color:#FDE047;'>متشتريش حاجة لسه قبل ما يطلعلك الكارت الأخضر!</span></div>"
        f"<div style='font-size:12.5px;'>{chk_html}</div>"
        "</div>"
        f"<div style='background:#0C1E35; border:2px solid #38BDF8; border-radius:10px; padding:12px 14px;'>"
        f"<div style='color:#FDE047; font-size:15px; font-weight:900; margin-bottom:6px;'>{now_title}</div>"
        f"<div style='font-size:13px; color:#E2E8F0; margin-bottom:8px;'>{now_instructions}</div>"
        f"<div style='margin-top:6px;'>{filter_html}</div>"
        f"{warn_blk}"
        "</div>"
        "</div>"
    )


def _wizard_profit_html(
    m: dict,
    buy_line: str,
    mat_line: str,
    do_line: str,
    sell_line: str,
    safe_qty_warn: str,
    total_cost: int,
    guar_profit: int,
    roi_pct: float,
    buy_mode_badge: str = "⚡ شراء فوري من تاب Buy (اضغط زر Buy الأحمر — أوعى تعمل Buy Order!)",
    sell_mode_badge: str = "⚡ بيع فوري من تاب Sell (كاش في ثانية بدون انتظار!)",
) -> str:
    mat_row = f"<div style='font-size:14.5px; margin-bottom:6px;'><b style='color:#C084FC;'>💎 واشترِ الأحجار (فوري من تاب Buy):</b> {mat_line}</div>" if mat_line else ""
    sell_bg = "#14532D" if "فوري" in sell_mode_badge else "#713F12"
    sell_fg = "#86EFAC" if "فوري" in sell_mode_badge else "#FDE047"
    return (
        "<div dir='rtl' style='font-family:Segoe UI,Tahoma; color:#F8FAFC; line-height:1.65;'>"
        "<div style='background:#052E16; border:2px solid #4ADE80; border-radius:10px; padding:14px 16px;'>"
        f"<div style='color:#4ADE80; font-size:17px; font-weight:900; margin-bottom:8px;'>✅ الصفقة متأكّدة 100% من لعبتك — نفّذ الأرقام دي بالملّي دلوقتي!</div>"
        "<div style='margin-bottom:10px; font-size:12.8px; font-weight:900;'>"
        f"<span style='background:#0C4A6E; color:#7DD3FC; padding:4px 10px; border-radius:6px; border:1px solid #38BDF8;'>🛒 الشراء: {buy_mode_badge}</span>"
        "&nbsp;&nbsp;"
        f"<span style='background:{sell_bg}; color:{sell_fg}; padding:4px 10px; border-radius:6px; border:1px solid {sell_fg};'>💵 البيع: {sell_mode_badge}</span>"
        "</div>"
        f"<div style='font-size:14.5px; margin-bottom:6px;'><b style='color:#38BDF8;'>🛒 1. هتشتري إيه وبكام؟</b> {buy_line}</div>"
        f"{mat_row}"
        f"<div style='font-size:14.5px; margin-bottom:6px;'><b style='color:#FDE047;'>🔨 2. هتعمل إيه؟</b> {do_line}</div>"
        f"<div style='font-size:14.5px; margin-bottom:10px;'><b style='color:#4ADE80;'>💵 3. هتبيع إزاي؟</b> {sell_line}</div>"
        f"<div style='background:#064E3B; border:1px solid #34D399; border-radius:8px; padding:9px 12px; font-size:14px; font-weight:900; color:#A7F3D0;'>"
        f"💰 رأس المال المطلوب: {_num(money(total_cost), '#FFFFFF')} &nbsp;➔&nbsp; صافي مكسبك المضمون بعد الضريبة: {_num(f'+{guar_profit:,} Silver', '#4ADE80')} ({roi_pct:.1f}% ROI)!"
        "</div>"
        f"<div style='margin-top:8px; color:#FCA5A5; font-size:12.5px; font-weight:900;'>{safe_qty_warn}</div>"
        "</div></div>"
    )


def _wizard_trap_html(headline: str, reason: str) -> str:
    return (
        "<div dir='rtl' style='font-family:Segoe UI,Tahoma; color:#FEE2E2; line-height:1.65;'>"
        "<div style='background:#450A0A; border:2px solid #F87171; border-radius:10px; padding:16px;'>"
        f"<div style='color:#FCA5A5; font-size:17px; font-weight:900; margin-bottom:8px;'>{headline}</div>"
        f"<div style='font-size:13.5px; color:#FECACA; margin-bottom:10px;'>{reason}</div>"
        "<div style='color:#FDE047; font-size:13px; font-weight:900;'>👈 اضغط الزرار الأحمر «⏭️ فخ / اللي بعدها» عشان ننتقل فوراً للصفقة الجاية بدون أي خسارة!</div>"
        "</div></div>"
    )


def walk_live_order_book_for_mission(
    m: dict,
    order_book: dict,
    tax_rate: float = 0.08,
    capital: int = 500_000,
    last_sniffed_id: str = "",
) -> dict:
    """v63.6 ONE-STEP WIZARD LIVE ORDER-BOOK WALKER (ZERO Conflicting Numbers!)."""
    eng = m.get("engine", "")
    city = m.get("city", "")
    bid = m.get("buy_id", "")
    mid = m.get("mat_id", "")
    sid = m.get("sell_id", "")
    usable_cap = max(25_000, int(capital * 0.92))

    def _pick_ob(target_id: str, copy_name: str = "") -> dict | None:
        if not target_id and not copy_name:
            return None
        if target_id:
            v = order_book.get((target_id, city))
            if v and (v.get("sells") or v.get("buys")):
                return v
            v2 = order_book.get((target_id, "_ACTIVE_"))
            if v2 and (v2.get("sells") or v2.get("buys")):
                return v2
            for (k_id, _k_c), v3 in order_book.items():
                if k_id == target_id and (v3.get("sells") or v3.get("buys")):
                    return v3
        cn_low = str(copy_name or "").strip().lower()
        if cn_low:
            req_e = target_id.split("@")[1] if ("@" in str(target_id)) else ""
            for (k_id, _k_c), v4 in order_book.items():
                if not (v4.get("sells") or v4.get("buys")):
                    continue
                k_e = k_id.split("@")[1] if ("@" in str(k_id)) else ""
                if req_e != k_e:
                    continue
                if official_en_name(k_id, "").strip().lower() == cn_low:
                    return v4
        return None

    ob_buy = _pick_ob(bid, m.get("buy_copy", ""))
    ob_mat = _pick_ob(mid, m.get("mat_copy", ""))
    ob_sell = _pick_ob(sid, m.get("sell_copy", ""))

    has_buy_sells = bool(ob_buy and ob_buy.get("sells"))
    has_mat_sells = (not mid) or bool(ob_mat and ob_mat.get("sells"))
    has_sell_buys = bool(ob_sell and ob_sell.get("buys"))
    has_sell_sells = bool(ob_sell and ob_sell.get("sells"))

    # Smart Mistake Detector: Did the player open the RIGHT item with the WRONG Enchantment (e.g., .0 instead of .1)?
    def _wrong_ench_hint(expected_id: str) -> str:
        if not expected_id or not last_sniffed_id:
            return ""
        exp_b = expected_id.split("@")[0]
        got_b = last_sniffed_id.split("@")[0]
        if exp_b == got_b and expected_id != last_sniffed_id:
            exp_e = expected_id.split("@")[1] if "@" in expected_id else "0"
            got_e = last_sniffed_id.split("@")[1] if "@" in last_sniffed_id else "0"
            return f"💡 تنبيه سريع: إنت فتحت إنشانت .{got_e} بالغلط — غيّر قائمة Enchantment في الماركت إلى {exp_e} عشان أقرأها!"
        return ""

    # === SPECIAL CASE (v64.0): CAERLEON ZERO-TRANSPORT -> BLACK MARKET ===
    if eng == "caerleon_bm":
        bm_mode = str(m.get("bm_mode") or "direct")
        tot_s_bm = 2 if mid else 1
        ob_caer_buy = order_book.get((bid, "Caerleon")) or _pick_ob(bid, m.get("buy_copy", ""))
        ob_caer_mat = (order_book.get((mid, "Caerleon")) or _pick_ob(mid, m.get("mat_copy", ""))) if mid else None
        ob_bm_live = order_book.get((sid, "Black Market"))
        has_cb = bool(ob_caer_buy and ob_caer_buy.get("sells"))
        has_cm = (not mid) or bool(ob_caer_mat and ob_caer_mat.get("sells"))
        has_bm_buys = bool(ob_bm_live and ob_bm_live.get("buys"))

        lb_p = ob_caer_buy["sells"][0][0] if has_cb else 0
        lb_q = sum(x[1] for x in ob_caer_buy["sells"]) if has_cb else 0
        lm_p = ob_caer_mat["sells"][0][0] if (mid and has_cm) else 0
        lm_q = sum(x[1] for x in ob_caer_mat["sells"]) if (mid and has_cm) else 0

        def _bm_chk(step_n: int) -> list[str]:
            r1 = f"✅ <b>1. سعر الشراء في Caerleon Marketplace:</b> اتقرأ {_num(f'{lb_p:,}')} ({_num(f'{lb_q:,}')} حبة)" if has_cb else f"👈 <b>1. فحص الشراء في Caerleon Marketplace:</b> {_en(m['buy_copy'])}"
            rows_b = [r1]
            if mid:
                r2 = f"✅ <b>2. سعر الحجر في Caerleon Marketplace:</b> اتقرأ {_num(f'{lm_p:,}')} ({_num(f'{lm_q:,}')} حجر)" if has_cm else f"{'👈' if step_n == 2 else '⏳'} <b>2. فحص الحجر في Caerleon Marketplace:</b> {_en(m['mat_copy'])}"
                rows_b.append(r2)
            est_sp_b = int(m.get("est_sell_price") or 0)
            age_lb_b = str(m.get("age_label") or "")
            rows_b.append(f"🏰 <b>البيع في Black Market (15 خطوة):</b> سعر مرصود {_num(f'{est_sp_b:,}')} ({age_lb_b})")
            return rows_b

        if not has_cb:
            return {
                "status": "WAITING_BUY", "step_key": "cbm_s1",
                "headline": f"👈 خطوة 1 من {tot_s_bm} (كيرليون): الصق «{m['buy_copy']}» في Caerleon Marketplace (تاب Buy)!",
                "next_copy": m["buy_copy"],
                "next_btn_label": f"1️⃣ 📋 نسخ «{m['buy_copy']}» (افتح Caerleon Marketplace ➔ Buy)",
                "wizard_html": _wizard_checking_html(
                    m, 1, tot_s_bm, _bm_chk(1),
                    f"👈 المطلوب دلوقتي في Caerleon Marketplace (خطوة 1 من {tot_s_bm}):",
                    f"افتح {_en('Caerleon Marketplace')} ← تاب {_en('Buy')} ← اعمل <b>Ctrl+V</b> على {_en(m['buy_copy'])} واضبط الفلاتر تحت عشان أتأكد من السعر والكمية قبل ما تشتري!",
                    _filter_badge(m["buy_tier"], m["buy_ench"], "Caerleon Marketplace ➔ Buy"),
                    hint_warn=_wrong_ench_hint(bid),
                ),
                "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0,
            }

        est_max_b = int(m.get("max_buy_price") or 0)
        if est_max_b > 0 and lb_p > int(est_max_b * 1.03):
            hl = f"❌ فخ في كيرليون! أرخص سعر حي ({lb_p:,}) أغلى من حد المكسب ({est_max_b:,})"
            rs = f"لحقناك قبل ما تشتري — سعر القطعة دلوقتي في Caerleon Marketplace {_num(f'{lb_p:,}', '#FCA5A5')} وده أعلى من حد المكسب قصاد الـ Black Market."
            return {"status": "TRAP_ABORT", "step_key": "trap", "headline": hl, "next_copy": "", "next_btn_label": "⏭️ فخ — اضغط هنا لصفقة تانية", "wizard_html": _wizard_trap_html(hl, rs), "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0}

        if mid and not has_cm:
            return {
                "status": "WAITING_MAT", "step_key": "cbm_s2",
                "headline": f"👈 خطوة 2 من 2 (اتنسخ تلقائياً!): الصق «{m['mat_copy']}» في Caerleon Marketplace (تاب Buy)!",
                "next_copy": m["mat_copy"],
                "next_btn_label": f"2️⃣ 📋 نسخ الحجر «{m['mat_copy']}» (Caerleon Marketplace ➔ Buy)",
                "wizard_html": _wizard_checking_html(
                    m, 2, 2, _bm_chk(2),
                    "👈 ممتاز! فاضل فحص سعر الحجر في Caerleon Marketplace (اتنسخلك تلقائياً!):",
                    f"وأنت في نفس تاب {_en('Buy')} في {_en('Caerleon Marketplace')}: امسح البحث واعمل <b>Ctrl+V</b> على {_en(m['mat_copy'])} (وEnchantment على <b>All</b>).",
                    _filter_badge(m["buy_tier"], "All (كل الإنشانت)", "Caerleon Marketplace ➔ Buy"),
                ),
                "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0,
            }

        # Live Caerleon prices verified! Walk real Caerleon sells against live Black Market (if sniffed) OR API BM price!
        m_ratio_bm = max(0, int(m.get("mat_ratio") or 0))
        reroll_e = int(m.get("reroll_est") or 0)
        is_bm_inst = bool(m.get("is_instant", True))
        eff_t_bm = tax_rate if (is_bm_inst or has_bm_buys) else (tax_rate + 0.025)
        b_stream_bm = _expand_orders(ob_caer_buy["sells"], ascending=True, min_qual=1, max_qual=5, cap_units=500)
        m_stream_bm = _expand_orders(ob_caer_mat["sells"], ascending=True, min_qual=1, max_qual=5, cap_units=10000) if mid else []
        bm_sell_stream = _expand_orders(ob_bm_live["buys"], ascending=False, min_qual=int(m.get("qual_req") or 1), max_qual=5, cap_units=500) if has_bm_buys else []
        api_bm_p = int(m.get("est_sell_price") or 0)

        qty_bm = 0
        tot_cost_bm = 0
        tot_net_bm = 0
        last_bp_bm = lb_p
        last_mp_bm = lm_p
        bp_i = mp_i = 0
        max_batch = 30 if has_bm_buys else 12
        while qty_bm < max_batch:
            if bp_i >= len(b_stream_bm):
                break
            if m_ratio_bm > 0 and (mp_i + m_ratio_bm > len(m_stream_bm)):
                break
            if has_bm_buys and qty_bm >= len(bm_sell_stream):
                break
            unit_b = b_stream_bm[bp_i]
            unit_m = sum(m_stream_bm[mp_i:mp_i + m_ratio_bm]) if m_ratio_bm > 0 else 0
            u_cost = unit_b + unit_m + reroll_e
            if tot_cost_bm + u_cost > usable_cap:
                break
            bm_p_now = bm_sell_stream[qty_bm] if has_bm_buys else api_bm_p
            u_net = int(bm_p_now * (1.0 - eff_t_bm))
            if u_net <= u_cost + 500:
                break
            qty_bm += 1
            tot_cost_bm += u_cost
            tot_net_bm += u_net
            last_bp_bm = unit_b
            if m_ratio_bm > 0:
                last_mp_bm = m_stream_bm[mp_i + m_ratio_bm - 1]
            bp_i += 1
            mp_i += m_ratio_bm

        guar_p_bm = tot_net_bm - tot_cost_bm
        if qty_bm == 0 or guar_p_bm < 1_000:
            hl = "❌ فخ في كيرليون — التكلفة الحية أعلى من سعر الـ Black Market!"
            rs = f"أرخص شراء حي الآن {_num(f'{lb_p:,}')}" + (f" + حجر {_num(f'{lm_p:,}')}" if mid else "") + f" قصاد سعر الـ Black Market ({_num(f'{(bm_sell_stream[0] if bm_sell_stream else api_bm_p):,}')}) — متشتريش!"
            return {"status": "TRAP_ABORT", "step_key": "trap", "headline": hl, "next_copy": "", "next_btn_label": "⏭️ فخ — اضغط هنا لصفقة تانية", "wizard_html": _wizard_trap_html(hl, rs), "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0}

        roi_bm = (guar_p_bm / float(max(1, tot_cost_bm))) * 100.0
        mat_u_bm = qty_bm * m_ratio_bm
        bm_disp_p = bm_sell_stream[0] if has_bm_buys else api_bm_p

        if has_bm_buys:
            qty_txt = f"اشترِ بالظبط {_num(f'{qty_bm} قطعة', '#4ADE80')} (متأكّدة لايف من البلاك ماركت!)"
            warn_bm = f"🛑 متأكّد من البلاك ماركت لايف! اشترِ «{qty_bm}» قطعة بس ومتزودش — لأن القطعة رقم {qty_bm + 1} هتخسّرك!"
            hl_bm = f"✅ كيرليون ➔ BM متأكّدة 100% لايف: اشترِ {qty_bm} قطعة ➔ مكسبك الفوري +{money(guar_p_bm)} ({roi_bm:.1f}%)!"
        else:
            test_n = min(qty_bm, 2)
            qty_txt = f"جرّب الأول {_num(f'{test_n} قطعة', '#FDE047')} (الحد الأقصى المتاح بربح: {_num(f'{qty_bm} قطعة', '#4ADE80')})"
            warn_bm = f"💡 أمان البلاك ماركت: البلاك ماركت مفيهوش تاب Buy — فاشترِ «{test_n}» قطعة الأول وجرّب بيعهم في البلاك ماركت؛ أول ما تضغط Sell هناك، VenDetta هيقرأ الكمية الحقيقية للبلاك ماركت لايف ويفتحلك باقي الـ {qty_bm} قطعة بأمان!"
            hl_bm = f"✅ كيرليون ➔ BM: جرّب {test_n} قطعة (حتى {qty_bm} قطعة) ➔ مكسب متوقع +{money(guar_p_bm)} ({roi_bm:.1f}%)!"

        do_bm = (
            f"امشِ 15 خطوة مباشرة للـ {_en('Black Market', '#FACC15')} جوه كيرليون (0 إنشانت و0 سفر!)."
            if bm_mode == "direct" else (
                f"امشِ 10 خطوات لـ {_en('Artifact Foundry', '#C084FC')} ← تاب {_en('Enchant', '#C084FC')} ← طوّر القطعة من {_num(m['buy_ench'], '#38BDF8')} إلى {_num(m['sell_ench'], '#4ADE80')}."
                if bm_mode == "enchant" else
                f"روح {_en('Repair Station', '#C084FC')} ← تاب {_en('Reroll Quality', '#C084FC')} لحد ما تقلب {_en(m['qual_label'], '#C084FC')}."
            )
        )
        sell_bm_line = (
            f"افتح {_en('Black Market', '#FACC15')} ← تاب {_en('Sell', '#4ADE80')} ← بيع {'فوري (Sell — كاش في ثانية!)' if (is_bm_inst or has_bm_buys) else _en('Sell Order', '#FACC15')} بسعر ~{_num(f'{bm_disp_p:,}')} للقطعة."
        )
        return {
            "status": "VERIFIED_PROFIT", "step_key": "done_bm_live" if has_bm_buys else "done_bm_api",
            "headline": hl_bm,
            "next_copy": m["buy_copy"],
            "next_btn_label": f"🏰 نسخ «{m['buy_copy']}» — شراء فوري (Caerleon Marketplace ➔ Buy)",
            "wizard_html": _wizard_profit_html(
                m,
                f"افتح {_en('Caerleon Marketplace')} ← تاب {_en('Buy', '#38BDF8')} (<b>شراء فوري — أوعى Buy Order!</b>): {qty_txt} من {_en(m['buy_copy'])} ({m['buy_tier']} {m['buy_ench']}) بحد أقصى {_num(f'{last_bp_bm:,}')}.",
                f"اشترِ فوري من {_en('Caerleon Marketplace')} {_num(f'{mat_u_bm:,} حجر', '#C084FC')} من {_en(m['mat_copy'])} بحد أقصى {_num(f'{last_mp_bm:,}')}." if mat_u_bm > 0 else "",
                do_bm, sell_bm_line, warn_bm, tot_cost_bm, guar_p_bm, roi_bm,
                buy_mode_badge="⚡ شراء فوري من Caerleon Marketplace (تاب Buy — أوعى Buy Order!)",
                sell_mode_badge=("⚡ بيع فوري في Black Market (15 خطوة — كاش في ثانية!)" if (is_bm_inst or has_bm_buys) else "⏳ Sell Order في Black Market (15 خطوة)"),
            ),
            "safe_qty": qty_bm, "total_cost": tot_cost_bm, "guaranteed_profit": guar_p_bm,
        }

    # === SPECIAL CASE: FAST FLIP ===
    if eng == "flip":
        if not (has_buy_sells and has_sell_buys):
            need_s = not has_buy_sells
            chk = [
                f"{'✅' if has_buy_sells else '👈'} <b>1. أسعار البيع (Buy):</b> {'اتقرأت لايف!' if has_buy_sells else 'مطلوبة الآن'}",
                f"{'✅' if has_sell_buys else '⏳'} <b>2. طلبات الشراء (Create Buy Order ➔ Order):</b> {'اتقرأت لايف!' if has_sell_buys else 'بعد الخطوة 1'}",
            ]
            tab_t = "Buy" if need_s else "Create Buy Order ➔ Order"
            inst = (
                f"اعمل <b>Ctrl+V</b> في بحث {_en('Marketplace')} (تاب {_en('Buy')}) على {_en(m['buy_copy'])}."
                if need_s else
                f"افتح تاب {_en('Create Buy Order', '#FACC15')} (التالت) ← الصق {_en(m['buy_copy'])} ← اضغط {_en('Order', '#4ADE80')} عشان أقرأ أعلى طلب شراء!"
            )
            return {
                "status": "WAITING_BUY" if need_s else "WAITING_SELL",
                "step_key": "flip_s1" if need_s else "flip_s2",
                "headline": f"👈 {'خطوة 1/2: افحص البيع في تاب Buy' if need_s else 'خطوة 2/2: افتح Create Buy Order واضغط Order'}",
                "next_copy": m["buy_copy"],
                "next_btn_label": f"📋 نسخ «{m['buy_copy']}» (وافتح {tab_t})",
                "wizard_html": _wizard_checking_html(
                    m, 1 if need_s else 2, 2, chk,
                    f"👈 المطلوب دلوقتي ({'1 من 2' if need_s else '2 من 2'}):",
                    inst, _filter_badge(m["buy_tier"], m["buy_ench"], tab_t),
                    hint_warn=_wrong_ench_hint(bid),
                ),
                "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0,
            }
        best_s = min(p for p, _a, q in ob_buy["sells"] if q == 1) if any(q == 1 for _, _, q in ob_buy["sells"]) else ob_buy["sells"][0][0]
        best_b = max(p for p, _a, q in ob_sell["buys"] if q == 1) if any(q == 1 for _, _, q in ob_sell["buys"]) else ob_sell["buys"][0][0]
        my_bo, my_so = best_b + 1, best_s - 1
        u_cost, u_net = int(my_bo * 1.025), int(my_so * (1.0 - tax_rate - 0.025))
        u_prof = u_net - u_cost
        if u_prof <= 300 or (u_prof / max(1.0, float(u_cost))) < 0.05:
            hl = "❌ فخ — الفرق في الماركت ضيّق ومش هيكسّبك!"
            rs = f"أرخص بيع دلوقتي {_num(f'{best_s:,}')} وأعلى Buy Order {_num(f'{best_b:,}')} — بعد ضريبة {int(tax_rate*100)}% + 5% أوامر هتخسر."
            return {"status": "TRAP_ABORT", "step_key": "trap", "headline": hl, "next_copy": "", "next_btn_label": "⏭️ فخ — اضغط هنا لصفقة تانية", "wizard_html": _wizard_trap_html(hl, rs), "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0}
        qty = min(max(1, int((usable_cap * 0.40) // max(1, u_cost))), 10)
        tot_p = u_prof * qty
        roi_f = (u_prof / float(max(1, u_cost))) * 100.0
        return {
            "status": "VERIFIED_PROFIT", "step_key": "done",
            "headline": f"✅ مضمونة لايف — حط Buy Order لـ {qty} قطعة بـ {my_bo:,} ➔ مكسب +{money(tot_p)}!",
            "next_copy": m["buy_copy"], "next_btn_label": f"📋 نسخ «{m['buy_copy']}»",
            "wizard_html": _wizard_profit_html(
                m,
                f"حط {_en('Buy Order')} لـ {_num(f'{qty} قطعة')} من {_en(m['buy_copy'])} ({m['buy_tier']}{m['buy_ench']}) بسعر {_num(f'{my_bo:,}')}.",
                "", "استنّى أمر الشراء يتنفّذ في نفس المدينة.",
                f"اعرضهم {_en('Sell Order', '#FACC15')} بسعر {_num(f'{my_so:,}')} للقطعة.",
                f"🛑 لو حد علّى الـ Buy Order فوق {int(u_net / 1.025) - 1:,} الغي الأمر!",
                u_cost * qty, tot_p, roi_f,
                buy_mode_badge="⏳ أمر شراء Buy Order (هتستنى حد يبيعلك)",
                sell_mode_badge="⏳ عرض Sell Order (هتستنى حد يشتري)",
            ),
            "safe_qty": qty, "total_cost": u_cost * qty, "guaranteed_profit": tot_p,
        }

    # === SPECIAL CASE: 0-SPEC CRAFT ===
    if eng == "craft":
        if not (has_sell_buys or has_sell_sells):
            chk = [f"👈 <b>1. فحص سعر بيع القطعة النهائية:</b> {_en(m['sell_copy'])}"]
            return {
                "status": "WAITING_SELL", "step_key": "craft_s1",
                "headline": f"👈 خطوة 1/1: ابحث عن «{m['sell_copy']}» في الماركت عشان أتأكد من سعرها الحي!",
                "next_copy": m["sell_copy"], "next_btn_label": f"📋 نسخ «{m['sell_copy']}» (وافتح Buy)",
                "wizard_html": _wizard_checking_html(
                    m, 1, 1, chk, "👈 خطوة واحدة بس للتأكد:",
                    f"افتح {_en('Marketplace')} ← تاب {_en('Buy')} ← اعمل <b>Ctrl+V</b> على {_en(m['sell_copy'])} عشان أقرأ سعر البيع الحقيقي قبل ما تشتري الخامات.",
                    _filter_badge(m["sell_tier"], m["sell_ench"], "Buy"),
                ),
                "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0,
            }
        is_craft_order = not bool(m.get("is_instant", True))
        use_inst_craft = has_sell_buys and ((not is_craft_order) or (not has_sell_sells))
        live_p = max(p for p, _, _ in ob_sell["buys"]) if use_inst_craft else min(p for p, _, _ in ob_sell["sells"])
        eff_t = tax_rate if use_inst_craft else (tax_rate + 0.025)
        net_live = int(live_p * (1.0 - eff_t))
        est_c = int(m.get("est_buy_price") or 0)
        prof_u = net_live - est_c
        if prof_u < 1_000:
            hl = "❌ فخ — سعر البيع نزل ومش هيكسّبك!"
            rs = f"سعر البيع الحقيقي الآن {_num(f'{live_p:,}')} (صافي {_num(f'{net_live:,}')}) وتكلفة الخامات ~{_num(f'{est_c:,}')}."
            return {"status": "TRAP_ABORT", "step_key": "trap", "headline": hl, "next_copy": "", "next_btn_label": "⏭️ فخ — اضغط هنا لصفقة تانية", "wizard_html": _wizard_trap_html(hl, rs), "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0}
        qty = min(max(1, usable_cap // max(1, est_c)), 8)
        tot_p = prof_u * qty
        roi_c = (prof_u / float(max(1, est_c))) * 100.0
        return {
            "status": "VERIFIED_PROFIT", "step_key": "done",
            "headline": f"✅ متأكّد لايف — اصنع {qty} قطعة «{m['sell_copy']}» ➔ مكسب ~+{money(tot_p)}!",
            "next_copy": m["buy_copy"], "next_btn_label": f"📋 نسخ خامة «{m['buy_copy']}»",
            "wizard_html": _wizard_profit_html(
                m,
                f"اشترِ خامات {_num(f'{qty} قطعة')} من {_en(m['title'])} (تكلفة القطعة ~{_num(f'{est_c:,}')} — تفاصيل الخامات: {m.get('buy_copy')}).",
                "", f"روح مبنى {_en(m['building'], '#C084FC')} واصنع {_num(f'{qty} قطعة')} (بدون كرافت سبيك).",
                f"ارجع {_en('Marketplace')} وبيعهم {'فوري (' + _en('Sell', '#4ADE80') + ')' if use_inst_craft else _en('Sell Order', '#FACC15')} بسعر {_num(f'{live_p:,}')}.",
                f"🛑 اتأكد إن إجمالي خامات القطعة الواحدة أقل من {net_live - 500:,} سيلفر!",
                est_c * qty, tot_p, roi_c,
                buy_mode_badge="⚡ شراء فوري للخامات من تاب Buy (أوعى تعمل Buy Order!)",
                sell_mode_badge=("⚡ بيع فوري من تاب Sell (كاش في ثانية!)" if use_inst_craft else "⏳ عرض Sell Order (هتستنى حد يشتري)"),
            ),
            "safe_qty": qty, "total_cost": est_c * qty, "guaranteed_profit": tot_p,
        }

    # === MAIN EXACT UNIT-BY-UNIT ENGINES: `t5to1`, `salvage`, `enchant`, `quality` ===
    total_steps = 3 if mid else 2
    live_b_min = ob_buy["sells"][0][0] if has_buy_sells else 0
    live_b_qty = sum(x[1] for x in ob_buy["sells"]) if has_buy_sells else 0
    live_m_min = ob_mat["sells"][0][0] if (mid and has_mat_sells) else 0
    live_m_qty = sum(x[1] for x in ob_mat["sells"]) if (mid and has_mat_sells) else 0

    def _chk_rows(cur_step: int) -> list[str]:
        r1 = f"✅ <b>الخطوة 1 (سعر الشراء):</b> اتقرأ {_num(f'{live_b_min:,}')} سيلفر (متاح {_num(f'{live_b_qty:,}')} حبة)" if has_buy_sells else f"👈 <b>الخطوة 1 (فحص الشراء):</b> {_en(m['buy_copy'])} — اعملها دلوقتي!"
        rows_c = [r1]
        if mid:
            r2 = f"✅ <b>الخطوة 2 (سعر الحجر):</b> اتقرأ {_num(f'{live_m_min:,}')} سيلفر (متاح {_num(f'{live_m_qty:,}')} حجر)" if has_mat_sells else f"{'👈' if cur_step == 2 else '⏳'} <b>الخطوة 2 (فحص الحجر):</b> {_en(m['mat_copy'])}"
            rows_c.append(r2)
        s_num = 3 if mid else 2
        s_lbl = "كمية المشترين الفوريين" if m.get("is_instant") else "سعر بيع المنافسين"
        r3 = f"{'👈' if cur_step == s_num else '⏳'} <b>الخطوة {s_num} ({s_lbl}):</b> {_en(m['sell_copy'])} ({m['sell_tier']} {m['sell_ench']})"
        rows_c.append(r3)
        return rows_c

    # STEP 1: Check Buy Offers (`OP 81`)
    if not has_buy_sells:
        return {
            "status": "WAITING_BUY", "step_key": "s1_buy",
            "headline": f"👈 خطوة 1 من {total_steps}: الصق «{m['buy_copy']}» في تاب Buy ({m['buy_tier']} {m['buy_ench']})!",
            "next_copy": m["buy_copy"],
            "next_btn_label": f"1️⃣ 📋 نسخ «{m['buy_copy']}» (الخطوة 1 الآن)",
            "wizard_html": _wizard_checking_html(
                m, 1, total_steps, _chk_rows(1),
                f"👈 المطلوب منك دلوقتي (خطوة 1 من {total_steps}):",
                f"افتح {_en('Marketplace')} ← تاب {_en('Buy')} ← اعمل <b>Ctrl+V</b> في خانة البحث (الاسم اتنسخلك لوحده: {_en(m['buy_copy'])}) واضبط الفلاتر اللي تحت. <b>متشتريش حاجة لسه!</b>",
                _filter_badge(m["buy_tier"], m["buy_ench"], "Buy", m["qual_label"] if m["qual_req"] > 1 else ""),
                hint_warn=_wrong_ench_hint(bid),
            ),
            "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0,
        }

    # EARLY STEP-1 TRAP CATCH
    est_max_b = int(m.get("max_buy_price") or 0)
    if est_max_b > 0 and live_b_min > int(est_max_b * 1.03):
        hl = f"❌ فخ من الخطوة 1! السعر الحقيقي ({live_b_min:,}) أغلى من حد المكسب ({est_max_b:,})"
        rs = f"الحمد لله لحقناك قبل ما تشتري — أرخص بيع دلوقتي في لعبتك {_num(f'{live_b_min:,}', '#FCA5A5')} وده أعلى من حد الخسارة ({_num(f'{est_max_b:,}')})."
        return {"status": "TRAP_ABORT", "step_key": "trap", "headline": hl, "next_copy": "", "next_btn_label": "⏭️ فخ — اضغط هنا لصفقة تانية", "wizard_html": _wizard_trap_html(hl, rs), "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0}

    # STEP 2 (Enchant only): Check Material Stone (`OP 81`)
    if mid and not has_mat_sells:
        return {
            "status": "WAITING_MAT", "step_key": "s2_mat",
            "headline": f"👈 خطوة 2 من {total_steps} (اتنسخ تلقائياً!): الصق «{m['mat_copy']}» في تاب Buy!",
            "next_copy": m["mat_copy"],
            "next_btn_label": f"2️⃣ 📋 نسخ الحجر «{m['mat_copy']}» (الخطوة 2 الآن)",
            "wizard_html": _wizard_checking_html(
                m, 2, total_steps, _chk_rows(2),
                f"👈 ممتاز! دلوقتي خطوة 2 من {total_steps} (اتنسخ تلقائياً في الكليببورد!):",
                f"وأنت في نفس تاب {_en('Buy')} في الماركت: امسح البحث واعمل <b>Ctrl+V</b> على {_en(m['mat_copy'])} (وخلي Enchantment على <b>All</b>) عشان أحسبلك تكلفة الأحجار الحقيقية بالملّي.",
                _filter_badge(m["buy_tier"], "All (كل الإنشانت)", "Buy"),
            ),
            "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0,
        }

    # SELL-ORDER DEAL (`is_instant == False`): ALWAYS evaluate on `OP 81` Sell Offers (`has_sell_sells`)
    # even AFTER the player opens the `Sell` tab and Albion sends lowball `OP 82` Buy Orders (`has_sell_buys=True`)!
    is_order_deal = not bool(m.get("is_instant", True))
    if is_order_deal and has_sell_sells:
        b_ratio_o = max(1, int(m.get("buy_ratio") or 1))
        s_ratio_o = max(1, int(m.get("sell_ratio") or 1))
        m_ratio_o = max(0, int(m.get("mat_ratio") or 0))
        live_sell_p = max(1, ob_sell["sells"][0][0] - 1)
        cyc_net_o = int((live_sell_p * s_ratio_o) * (1.0 - tax_rate - 0.025))
        # Walk REAL Sell-Offers (`ob_buy["sells"]`) unit-by-unit so EVERY bought piece is profitable!
        b_stream_o = _expand_orders(ob_buy["sells"], ascending=True, min_qual=1, max_qual=5, cap_units=500)
        m_stream_o = _expand_orders(ob_mat["sells"], ascending=True, min_qual=1, max_qual=5, cap_units=5000) if mid else []
        qty_o = 0
        tot_cost_o = 0
        last_bp_o = live_b_min
        last_mp_o = live_m_min
        bp_i = mp_i = 0
        while qty_o < 10:
            if bp_i + b_ratio_o > len(b_stream_o):
                break
            if m_ratio_o > 0 and (mp_i + m_ratio_o > len(m_stream_o)):
                break
            cb_u = sum(b_stream_o[bp_i:bp_i + b_ratio_o])
            cm_u = sum(m_stream_o[mp_i:mp_i + m_ratio_o]) if m_ratio_o > 0 else 0
            c_tot = cb_u + cm_u
            if tot_cost_o + c_tot > usable_cap or cyc_net_o <= c_tot + 400:
                break
            qty_o += 1
            tot_cost_o += c_tot
            last_bp_o = b_stream_o[bp_i + b_ratio_o - 1]
            if m_ratio_o > 0:
                last_mp_o = m_stream_o[mp_i + m_ratio_o - 1]
            bp_i += b_ratio_o
            mp_i += m_ratio_o
        tot_p_o = (cyc_net_o * qty_o) - tot_cost_o
        if qty_o == 0 or tot_p_o < 500 or tot_cost_o <= 0:
            hl = f"❌ فخ! سعر البيع الحقيقي ({live_sell_p:,}) خسران بعد الضريبة!"
            rs = f"أرخص شراء حي الآن {_num(f'{live_b_min:,}')} وصافي البيع بعد الضريبة {_num(f'{cyc_net_o:,}')} — متشتريهاش!"
            return {"status": "TRAP_ABORT", "step_key": "trap", "headline": hl, "next_copy": "", "next_btn_label": "⏭️ فخ — اضغط هنا لصفقة تانية", "wizard_html": _wizard_trap_html(hl, rs), "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0}
        roi_o = (tot_p_o / float(tot_cost_o)) * 100.0
        buy_u_o = qty_o * b_ratio_o
        mat_u_o = qty_o * m_ratio_o
        return {
            "status": "VERIFIED_PROFIT", "step_key": "done",
            "headline": f"✅ شراء فوري (تاب Buy): {buy_u_o:,} قطعة ➔ اعرض Sell Order بـ {live_sell_p:,} (+{money(tot_p_o)})!",
            "next_copy": m["buy_copy"], "next_btn_label": f"🛒 نسخ الشراء «{m['buy_copy']}» (تاب Buy فوري — {buy_u_o:,} قطعة)",
            "wizard_html": _wizard_profit_html(
                m,
                f"افتح تاب {_en('Buy', '#38BDF8')} واضغط زرار Buy الأحمر (<b>شراء فوري — أوعى تعمل Buy Order!</b>) لـ {_num(f'{buy_u_o:,} قطعة', '#4ADE80')} من {_en(m['buy_copy'])} ({m['buy_tier']} {m['buy_ench']}) بحد أقصى {_num(f'{last_bp_o:,}')}.",
                f"افتح تاب {_en('Buy', '#38BDF8')} واشترِ فوري {_num(f'{mat_u_o:,} حجر', '#C084FC')} من {_en(m['mat_copy'])} بحد أقصى {_num(f'{last_mp_o:,}')}." if mat_u_o > 0 else "",
                f"روح مبنى {_en(m['building'], '#C084FC')} ونفّذ التحويل.",
                f"ارجع {_en('Marketplace')} ← تاب {_en('Sell', '#FACC15')} ← اختار {_en('Sell Order', '#FACC15')} واعرض {_num(f'{qty_o * s_ratio_o:,} قطعة')} بسعر {_num(f'{live_sell_p:,}')}.",
                (
                    f"⚠️ تنبيه مهم وأنت في تاب Sell: أوعى تضغط Sell فوري (عشان المشتري الفوري عارض {ob_sell['buys'][0][0]:,} بس وده خسارة!) — اختار Sell Order واعرض بسعر {live_sell_p:,}!"
                    if has_sell_buys else
                    f"⏳ ملحوظة: الشراء هنا فوري في ثانية من تاب Buy، بس البيع Sell Order (هتستنى حد يشتري) — لو عايز كاش في دقيقة علّم صح على «⚡ كاش فوري بس» واختار «كل المدن»!"
                ),
                tot_cost_o, tot_p_o, roi_o,
                buy_mode_badge="⚡ شراء فوري من تاب Buy (اضغط زر Buy الأحمر — مش Buy Order!)",
                sell_mode_badge="⏳ عرض Sell Order (هتستنى حد يشتري)",
            ),
            "safe_qty": buy_u_o, "total_cost": tot_cost_o, "guaranteed_profit": tot_p_o,
        }

    # STEP 3 (or 2): Check Buyer Orders (`OP 82`) for Instant Cash OR Sell Offers (`OP 81`) for Sell-Order!
    if not has_sell_buys:
        cur_s = total_steps
        if is_order_deal:
            how_txt = (
                f"في تاب {_en('Buy')}: اعمل <b>Ctrl+V</b> على {_en(m['sell_copy'])} واضبط الفلاتر تحت "
                f"عشان أقرأ أرخص سعر بيع للمنافسين دلوقتي وأحسبلك الكمية بالظبط!"
            )
            tab_lbl = "Buy"
            warn_s3 = _wrong_ench_hint(sid)
        else:
            how_txt = (
                f"عشان أشوف <b>كمية المشترين الفوريين الحقيقية</b>: افتح تاب {_en('Create Buy Order', '#FACC15')} (التاب التالت على يمين الماركت) "
                f"← اعمل <b>Ctrl+V</b> على {_en(m['sell_copy'])} ← اضبط الفلاتر ← واضغط زرار {_en('Order', '#4ADE80')} على القطعة (متشتريش، بس افتح شاشة Order ثانية واحدة وهقرأها لوحدي!)."
            )
            tab_lbl = "Create Buy Order ➔ Order"
            warn_s3 = _wrong_ench_hint(sid)
            if not warn_s3 and has_sell_sells:
                warn_s3 = "💡 أنا شايفك فتحت تاب Buy (عروض البيع) — عشان أقرأ كمية المشترين الفوريين، افتح التاب التالت «Create Buy Order» واضغط زرار «Order» على القطعة!"
        return {
            "status": "WAITING_SELL", "step_key": "s3_sell",
            "headline": f"👈 آخر خطوة ({cur_s} من {total_steps} • اتنسخ تلقائياً!): افتح «{tab_lbl}» لـ «{m['sell_copy']}»!",
            "next_copy": m["sell_copy"],
            "next_btn_label": f"{cur_s}️⃣ 📋 نسخ البيع «{m['sell_copy']}» (الخطوة الأخيرة الآن)",
            "wizard_html": _wizard_checking_html(
                m, cur_s, total_steps, _chk_rows(cur_s),
                f"👈 ممتاز جداً! فاضل آخر خطوة ({cur_s} من {total_steps}) عشان أطلعلك العدد بالملّي:",
                how_txt, _filter_badge(m["sell_tier"], m["sell_ench"], tab_lbl),
                hint_warn=warn_s3,
            ),
            "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0,
        }

    # === ALL LIVE BOOKS PRESENT -> EXACT UNIT-BY-UNIT WALK! ===
    b_ratio = max(1, int(m.get("buy_ratio") or 1))
    s_ratio = max(1, int(m.get("sell_ratio") or 1))
    m_ratio = max(0, int(m.get("mat_ratio") or 0))

    if eng == "quality":
        q_req = int(m.get("qual_req") or 3)
        buy_stream = _expand_orders(ob_buy["sells"], ascending=True, min_qual=q_req, max_qual=5, cap_units=500)
        sell_stream = _expand_orders(ob_sell["buys"], ascending=False, min_qual=1, max_qual=q_req, cap_units=500)
    else:
        buy_stream = _expand_orders(ob_buy["sells"], ascending=True, min_qual=1, max_qual=5, cap_units=10000)
        sell_stream = _expand_orders(ob_sell["buys"], ascending=False, min_qual=1, max_qual=5, cap_units=10000)
    mat_stream = _expand_orders(ob_mat["sells"], ascending=True, min_qual=1, max_qual=5, cap_units=15000) if mid else []

    safe_cycles = 0
    tot_cost = 0
    tot_net_rev = 0
    last_buy_p = 0
    last_mat_p = 0
    first_buy_p = buy_stream[0] if buy_stream else 0
    first_sell_p = sell_stream[0] if sell_stream else 0
    tot_buyer_units = len(sell_stream)

    b_pos = m_pos = s_pos = 0
    while True:
        if b_pos + b_ratio > len(buy_stream):
            break
        if m_ratio > 0 and (m_pos + m_ratio > len(mat_stream)):
            break
        if s_pos + s_ratio > len(sell_stream):
            break

        c_buy = sum(buy_stream[b_pos:b_pos + b_ratio])
        c_mat = sum(mat_stream[m_pos:m_pos + m_ratio]) if m_ratio > 0 else 0
        cyc_cost = c_buy + c_mat
        if tot_cost + cyc_cost > usable_cap:
            break
        cyc_gross = sum(sell_stream[s_pos:s_pos + s_ratio])
        cyc_net = int(cyc_gross * (1.0 - tax_rate))
        if cyc_net <= cyc_cost:
            break

        safe_cycles += 1
        tot_cost += cyc_cost
        tot_net_rev += cyc_net
        last_buy_p = buy_stream[b_pos + b_ratio - 1]
        if m_ratio > 0:
            last_mat_p = mat_stream[m_pos + m_ratio - 1]
        b_pos += b_ratio
        m_pos += m_ratio
        s_pos += s_ratio
        if safe_cycles >= 1200:
            break

    guar_profit = tot_net_rev - tot_cost
    if safe_cycles == 0 or guar_profit < 400:
        hl = "❌ فخ حقيقي — اخرج فوراً ومتشتريش ولا قطعة!"
        rs = (
            f"أرخص شراء حي الآن {_num(f'{first_buy_p:,}')}"
            + (f" + الحجر {_num(f'{live_m_min:,}')}" if mid else "")
            + f" | وأعلى مشتري فوري {_num(f'{first_sell_p:,}')} (إجمالي الكمية المطلوبة في السوق: {_num(f'{tot_buyer_units:,}')} حبة) "
            f"— بعد ضريبة {int(tax_rate*100)}% الصفقة خسرانة!"
        )
        return {"status": "TRAP_ABORT", "step_key": "trap", "headline": hl, "next_copy": "", "next_btn_label": "⏭️ فخ — اضغط هنا لصفقة تانية", "wizard_html": _wizard_trap_html(hl, rs), "safe_qty": 0, "total_cost": 0, "guaranteed_profit": 0}

    buy_units = safe_cycles * b_ratio
    mat_units = safe_cycles * m_ratio
    sell_units = safe_cycles * s_ratio
    roi_real = (guar_profit / float(max(1, tot_cost))) * 100.0

    buy_line = f"افتح تاب {_en('Buy', '#38BDF8')} واضغط زر Buy الأحمر (<b>شراء فوري — أوعى تعمل Buy Order!</b>) لـ {_num(f'{buy_units:,} حبة', '#4ADE80')} من {_en(m['buy_copy'])} ({m['buy_tier']} {m['buy_ench']}) بحد أقصى {_num(f'{last_buy_p:,}', '#FDE047')} للحبة."
    mat_line = f"افتح تاب {_en('Buy', '#38BDF8')} واشترِ فوري {_num(f'{mat_units:,} حجر', '#C084FC')} من {_en(m['mat_copy'])} بحد أقصى {_num(f'{last_mat_p:,}', '#FDE047')} للحجر." if mat_units > 0 else ""
    do_line = f"روح مبنى {_en(m['building'], '#C084FC')} ونفّذ التحويل لكل الـ {_num(f'{safe_cycles:,}')} قطعة."
    sell_line = f"ارجع {_en('Marketplace')} ← تاب {_en('Sell', '#4ADE80')} ← اختار {_en('Sell', '#4ADE80')} (بيع فوري مش Sell Order!) لـ {_num(f'{sell_units:,} حبة')} من {_en(m['sell_copy'])} ← الكاش في جيبك في ثانية!"
    warn_qty = f"🛑 تحذير مهم: اشتري «{buy_units:,}» حبة بس من تاب Buy ومتزودش حبة واحدة — لأن الحبة رقم {buy_units + 1:,} هتخسّرك!"

    return {
        "status": "VERIFIED_PROFIT", "step_key": "done",
        "headline": f"✅ شراء فوري (تاب Buy): {buy_units:,} حبة ➔ بيع فوري (Sell) ➔ مكسبك الآن +{money(guar_profit)} ({roi_real:.1f}%)!",
        "next_copy": m["buy_copy"],
        "next_btn_label": f"🛒 نسخ الشراء «{m['buy_copy']}» — شراء فوري (تاب Buy) لـ {buy_units:,} حبة!",
        "wizard_html": _wizard_profit_html(m, buy_line, mat_line, do_line, sell_line, warn_qty, tot_cost, guar_profit, roi_real),
        "safe_qty": buy_units,
        "total_cost": tot_cost,
        "guaranteed_profit": guar_profit,
        "max_unit_buy": last_buy_p,
    }
