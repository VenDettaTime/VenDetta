"""
VenDetta v24.0 APEX OS — Live In-Game Market & Refining Profit Engine
- Captures real-time live market orders directly from Albion's OP 81 (AuctionGetOffers)
  & OP 82 (AuctionGetRequests) packets whenever the player opens any Royal City Market!
- Falls back seamlessly to Europe Albion Data API prices when market hasn't been opened yet
- Computes exact Hide / Fiber / Ore / Wood / Rock refining profits (with & without Focus)
  in friendly Egyptian Arabic + English Albion terms.
"""

import json
import threading
import time
from datetime import datetime, timezone

_MARKET_LOC_MAP = {
    "0007": "Thetford", "0000": "Thetford", "0301": "Thetford", "0008": "Thetford",
    "1002": "Lymhurst", "1000": "Lymhurst", "1301": "Lymhurst", "1006": "Lymhurst", "1012": "Lymhurst",
    "2004": "Bridgewatch", "2000": "Bridgewatch", "2301": "Bridgewatch", "2006": "Bridgewatch",
    "3008": "Martlock", "3000": "Martlock", "3301": "Martlock", "3009": "Martlock",
    "4002": "Fort Sterling", "4000": "Fort Sterling", "4301": "Fort Sterling", "4006": "Fort Sterling",
    "3003": "Black Market",
    "3005": "Caerleon", "3004": "Caerleon",
    "5003": "Brecilien", "5000": "Brecilien", "5001": "Brecilien",
}

def _resolve_market_city(loc_id, zone_name: str = "") -> str:
    lid = str(loc_id or "").strip().split("@")[0]
    if lid.isdigit():
        lid4 = lid.zfill(4)
        if lid4 in _MARKET_LOC_MAP:
            return _MARKET_LOC_MAP[lid4]
    if lid in _MARKET_LOC_MAP:
        return _MARKET_LOC_MAP[lid]
    zn = str(zone_name or "").lower()
    if "black market" in zn:
        return "Black Market"
    for cname in ("Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling", "Caerleon"):
        if cname.lower() in zn:
            return cname
    return ""


REFINING_RECIPES = [
    ("HIDE", "LEATHER", "جلود (Hide -> Leather)", "Martlock"),
    ("FIBER", "CLOTH", "ألياف (Fiber -> Cloth)", "Lymhurst"),
    ("ORE", "METALBAR", "معادن (Ore -> Metal Bar)", "Thetford"),
    ("WOOD", "PLANKS", "خشب (Wood -> Planks)", "Fort Sterling"),
    ("ROCK", "STONEBLOCK", "حجر (Rock -> Stone Block)", "Bridgewatch"),
]

RAW_PER_TIER = {4: 2, 5: 3, 6: 4, 7: 5, 8: 5}


class LiveMarketRefiner:
    """Tracks live scanned in-game market prices and calculates top Refining opportunities."""

    def __init__(self, db):
        self.db = db
        self.lock = threading.RLock()
        self.live_sell_min: dict[str, int] = {}
        self.live_buy_max: dict[str, int] = {}
        # v62.0 LIVE PACKET -> PROFIT NEXUS BRIDGE: (item_id, city, quality) -> {sell_min, buy_max, ts}
        self.live_nexus_quotes: dict[tuple[str, str, int], dict] = {}
        # v62.1 FULL ORDER-BOOK DEPTH BUFFER: (item_id, city) -> {"sells": [(p, amt, q)], "buys": [(p, amt, q)], "ts": float}
        self.live_order_book: dict[tuple[str, str], dict] = {}
        self.preferred_city: str = ""
        self.scanned_count = 0
        self.last_scan_ts = 0.0
        self.last_op_seen: int = 0
        self.last_seen_item: str = ""
        self.last_seen_city: str = ""
        self.last_seen_side: str = ""

    def set_preferred_city(self, city: str):
        c = str(city or "").strip()
        if c in ("كل المدن", "All", "ALL"):
            c = ""
        with self.lock:
            self.preferred_city = c

    def invalidate_items(self, item_ids: list[str]):
        """v63.7: Clears consumed live order-book & live quote entries right after the player executes a deal
        so re-checking that deal ALWAYS requires fresh post-trade OP 81/82 readings from Albion!"""
        targets = {str(x or "").strip().upper() for x in (item_ids or []) if x}
        if not targets:
            return
        with self.lock:
            for k in [k for k in self.live_order_book.keys() if k[0] in targets]:
                self.live_order_book.pop(k, None)
            for k in [k for k in self.live_nexus_quotes.keys() if k[0] in targets]:
                self.live_nexus_quotes.pop(k, None)
            for tid in targets:
                self.live_sell_min.pop(tid, None)
                self.live_buy_max.pop(tid, None)
            if self.last_seen_item in targets:
                self.last_seen_item = ""

    def get_live_diag(self) -> dict:
        """Returns real-time live market sniffer telemetry for Coach & Floating HUD!"""
        now_ts = time.time()
        with self.lock:
            iid = self.last_seen_item
            city = self.last_seen_city or "_ACTIVE_"
            ob = self.live_order_book.get((iid, city)) or self.live_order_book.get((iid, "_ACTIVE_")) if iid else None
            sells = list(ob.get("sells") or []) if ob else []
            buys = list(ob.get("buys") or []) if ob else []
            return {
                "scanned_count": int(self.scanned_count),
                "last_scan_age_sec": round(max(0.0, now_ts - self.last_scan_ts), 1) if self.last_scan_ts > 0 else -1.0,
                "last_op": int(self.last_op_seen),
                "last_item_id": iid,
                "last_city": self.last_seen_city,
                "last_side": self.last_seen_side,
                "best_sell": sells[0][0] if sells else 0,
                "sell_qty": sum(x[1] for x in sells) if sells else 0,
                "best_buy": buys[0][0] if buys else 0,
                "buy_qty": sum(x[1] for x in buys) if buys else 0,
                "tracked_books": len(self.live_order_book),
            }

    @staticmethod
    def _extract_order_strings(params: dict) -> list[str]:
        """Extracts Albion JSON order strings from ANY list parameter (0, 1, etc.) — 100% patch-proof!"""
        if not isinstance(params, dict):
            return []
        raw0 = params.get("0")
        if isinstance(raw0, list) and raw0 and isinstance(raw0[0], str) and "UnitPriceSilver" in raw0[0]:
            return raw0
        for v in params.values():
            if isinstance(v, list) and v:
                first = v[0]
                if isinstance(first, str) and "{" in first and ("UnitPriceSilver" in first or "ItemTypeId" in first):
                    return v
        return []

    def handle_market_response(self, op_code: int, params: dict, zone_name: str = ""):
        """v63.3 PATCH-PROOF LIVE MARKET PARSER:
        - Works on ANY opcode (81, 82, or shifted Albion patch opcodes!)
        - Detects Sell ('offer') vs Buy ('request') directly from JSON `AuctionType`!
        - NEVER drops live orders when `zone_name == ''` or `LocationId` is absent (saves under city AND '_ACTIVE_')!"""
        raw_orders = self._extract_order_strings(params)
        if not raw_orders:
            return
        got = 0
        now_ts = time.time()
        # Separate per-side batches: `(full_id, city_key, is_sell) -> list[(price, amt, qual)]`
        batch_ob: dict[tuple[str, str, bool], list[tuple[int, int, int]]] = {}
        last_iid_b = ""
        last_city_b = ""
        last_side_b = ""
        with self.lock:
            pref_c = self.preferred_city
            for entry in raw_orders:
                if not isinstance(entry, str) or "{" not in entry:
                    continue
                try:
                    obj = json.loads(entry)
                    uid = str(obj.get("ItemTypeId") or "").strip().upper()
                    raw_p = obj.get("UnitPriceSilver") or 0
                    price = int(raw_p / 10000) if raw_p >= 10000 else int(raw_p)
                    if not uid or price <= 0:
                        continue
                    atype = str(obj.get("AuctionType") or "").strip().lower()
                    if atype == "offer":
                        is_sell = True
                    elif atype == "request":
                        is_sell = False
                    else:
                        is_sell = (op_code == 81)
                    qual = max(1, min(5, int(obj.get("QualityLevel") or 1)))
                    ench = int(obj.get("EnchantmentLevel") or 0)
                    full_id = f"{uid}@{ench}" if (ench > 0 and "@" not in uid) else uid
                    city = _resolve_market_city(obj.get("LocationId"), zone_name=zone_name) or pref_c
                    amt_o = max(1, int(obj.get("Amount") or 1))
                    if is_sell:
                        prev = self.live_sell_min.get(full_id)
                        if prev is None or price < prev:
                            self.live_sell_min[full_id] = price
                    else:
                        prev = self.live_buy_max.get(full_id)
                        if prev is None or price > prev:
                            self.live_buy_max[full_id] = price
                    # ALWAYS store under `_ACTIVE_` AND under resolved `city` so 0 packets are EVER dropped!
                    store_cities = ("_ACTIVE_", city) if city else ("_ACTIVE_",)
                    for sc_k in store_cities:
                        batch_ob.setdefault((full_id, sc_k, is_sell), []).append((price, amt_o, qual))
                    if city:
                        qkey = (full_id, city, qual)
                        rec = self.live_nexus_quotes.get(qkey)
                        if rec is None or (now_ts - rec["ts"]) > 900.0:
                            rec = {"sell_min": 0, "buy_max": 0, "ts": now_ts}
                            self.live_nexus_quotes[qkey] = rec
                        rec["ts"] = now_ts
                        if is_sell:
                            if rec["sell_min"] <= 0 or price < rec["sell_min"]:
                                rec["sell_min"] = price
                        else:
                            if price > rec["buy_max"]:
                                rec["buy_max"] = price
                    last_iid_b = full_id
                    last_city_b = city
                    last_side_b = "offer" if is_sell else "request"
                    got += 1
                except Exception:
                    continue
            for (fid_b, sc_k, is_s), entries in batch_ob.items():
                ob_key = (fid_b, sc_k)
                ob = self.live_order_book.get(ob_key)
                if ob is None:
                    ob = {"sells": [], "buys": [], "sells_ts": 0.0, "buys_ts": 0.0, "ts": now_ts}
                    self.live_order_book[ob_key] = ob
                ob["ts"] = now_ts
                if is_s:
                    ob["sells"] = sorted(entries, key=lambda x: x[0])[:60]
                    ob["sells_ts"] = now_ts
                else:
                    ob["buys"] = sorted(entries, key=lambda x: -x[0])[:60]
                    ob["buys_ts"] = now_ts
            if got > 0:
                self.scanned_count += got
                self.last_scan_ts = now_ts
                self.last_op_seen = int(op_code or 0)
                self.last_seen_item = last_iid_b
                self.last_seen_city = last_city_b
                self.last_seen_side = last_side_b

    def export_order_book_depth(self, max_age_sec: float = 900.0) -> dict:
        """Returns fresh full multi-order depth snapshot for Thin-Wall & Fat-Finger Sniper!"""
        now_ts = time.time()
        out = {}
        with self.lock:
            for k, ob in self.live_order_book.items():
                s_ok = (now_ts - float(ob.get("sells_ts", ob.get("ts", 0.0)))) <= max_age_sec
                b_ok = (now_ts - float(ob.get("buys_ts", ob.get("ts", 0.0)))) <= max_age_sec
                if s_ok or b_ok:
                    out[k] = {
                        "sells": list(ob["sells"]) if s_ok else [],
                        "buys": list(ob["buys"]) if b_ok else [],
                        "sells_ts": float(ob.get("sells_ts", 0.0)) if s_ok else 0.0,
                        "buys_ts": float(ob.get("buys_ts", 0.0)) if b_ok else 0.0,
                        "ts": float(ob.get("ts", 0.0)),
                    }
        return out

    def export_nexus_live_rows(self, max_age_sec: float = 1800.0) -> list[dict]:
        """Exports fresh 0-second sniffed in-game market packets in Albion Online Data API row format!"""
        now_ts = time.time()
        out: list[dict] = []
        with self.lock:
            items = list(self.live_nexus_quotes.items())
        for (iid, city, qual), rec in items:
            age_s = max(0.0, now_ts - float(rec.get("ts", 0.0)))
            if age_s > max_age_sec:
                continue
            iso_dt = datetime.fromtimestamp(rec["ts"], tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
            age_m = age_s / 60.0
            sm = int(rec.get("sell_min") or 0)
            bm = int(rec.get("buy_max") or 0)
            if sm <= 0 and bm <= 0:
                continue
            out.append({
                "item_id": iid,
                "city": city,
                "quality": qual,
                "sell_price_min": sm,
                "sell_price_min_date": iso_dt if sm > 0 else "0001-01-01T00:00:00",
                "buy_price_max": bm,
                "buy_price_max_date": iso_dt if bm > 0 else "0001-01-01T00:00:00",
                "_sell_age_min": age_m if sm > 0 else 999999.0,
                "_buy_age_min": age_m if bm > 0 else 999999.0,
                "_from_live_packet": True,
            })
        return out

    def _get_price(self, item_key: str) -> tuple[int, bool]:
        with self.lock:
            if item_key in self.live_sell_min:
                return (self.live_sell_min[item_key], True)
        with self.db.lock:
            p = int(self.db.market_prices.get(item_key, 0) or 0)
        return (p, False)

    def compute_top_refining_deals(self, silver: int = 0, focus: int = 0, max_rows: int = 6) -> list[dict]:
        rrr_no_focus = 0.367
        rrr_focus = 0.539
        tax = 0.065
        deals = []

        for raw_k, ref_k, ar_name, bonus_city in REFINING_RECIPES:
            for tier in (4, 5, 6):
                raw_cnt = RAW_PER_TIER[tier]
                raw_id = f"T{tier}_{raw_k}"
                prev_ref_id = f"T{tier-1}_{ref_k}"
                out_ref_id = f"T{tier}_{ref_k}"

                p_raw, live1 = self._get_price(raw_id)
                p_prev, _ = self._get_price(prev_ref_id)
                p_out, live2 = self._get_price(out_ref_id)

                if p_raw <= 0 or p_out <= 0:
                    continue
                if p_prev <= 0:
                    p_prev = max(40, int(p_raw * 0.55))

                mat_cost = p_raw * raw_cnt + p_prev
                net_sell = int(p_out * (1.0 - tax))
                cost_nf = int(mat_cost * (1.0 - rrr_no_focus))
                cost_foc = int(mat_cost * (1.0 - rrr_focus))

                prof_nf = net_sell - cost_nf
                prof_foc = net_sell - cost_foc
                roi_nf = (prof_nf / max(1, cost_nf)) * 100.0
                roi_foc = (prof_foc / max(1, cost_foc)) * 100.0

                use_focus = (focus >= 500)
                best_prof = prof_foc if use_focus else prof_nf
                best_roi = roi_foc if use_focus else roi_nf

                deals.append({
                    "tier": tier,
                    "label": f"T{tier} {ar_name}",
                    "city": bonus_city,
                    "raw_id": raw_id,
                    "out_id": out_ref_id,
                    "p_raw": p_raw,
                    "p_out": p_out,
                    "profit_unit": best_prof,
                    "roi_pct": round(best_roi, 1),
                    "with_focus": use_focus,
                    "is_live": (live1 or live2),
                })

        deals.sort(key=lambda d: (d["roi_pct"], d["profit_unit"]), reverse=True)
        return deals[:max_rows]

    def get_summary_text(self, silver: int = 0, focus: int = 0) -> str:
        deals = self.compute_top_refining_deals(silver=silver, focus=focus, max_rows=5)
        with self.lock:
            sc = self.scanned_count
        hdr = (
            f"📡 أسعار حية مسحوبة من سوق اللعبة: {sc} عرض  |  "
            if sc > 0 else
            "💡 افتح الماركت في أي مدينة (Buy/Sell) وVenDetta هيلقط الأسعار الحية فوراً!  |  "
        )
        if not deals:
            return (
                hdr + "خريطة التكرير السريع لأكونت 0 Spec:\n"
                "• كرّر الـ Hide في Martlock (+36.7% RRR)\n"
                "• كرّر الـ Fiber في Lymhurst (+36.7% RRR)\n"
                "• كرّر الـ Ore في Thetford (+36.7% RRR)\n"
                "• كرّر الـ Wood في Fort Sterling (+36.7% RRR)\n"
                "• بيع اللوت والشنط في المدينة الأعلى سعراً أو Caerleon Black Market وقت الهدوء!"
            )
        lines = [hdr + ("(محسوب بـ Focus 53.9% RRR)" if focus >= 500 else "(محسوب بدون Focus 36.7% RRR)")]
        for d in deals:
            tag = "🟢 LIVE" if d["is_live"] else "🌐 API"
            sign = "+" if d["profit_unit"] >= 0 else ""
            lines.append(
                f"• {tag}  {d['label']} في {d['city']}  |  خام: {d['p_raw']:,} -> مكرّر: {d['p_out']:,}  |  صافي: {sign}{d['profit_unit']:,}/قطعة ({sign}{d['roi_pct']}%)"
            )
        return "\n".join(lines)
