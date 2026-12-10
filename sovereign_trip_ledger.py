"""
Sovereign Radar v13.0 ALBION MIRROR — Real Bag & Trip Profit Ledger
Reads Albion Online's actual inventory, item, silver, and fame packets:
- NewSimpleItem (32) / NewEquipmentItem (30) / NewJournalItem (35)
- InventoryDeleteItem (27) / InventoryState (28)
- TakeSilver (62) / UpdateMoney (81) / UpdateFame (82)
Separates your EXISTING bag baseline from NEW loot earned during THIS TRIP ("مكسب الطلعة دي فقط"),
and prices every single dropped or gathered item live via Albion Data Project (Europe Server)!
"""

import threading
import time
from collections import deque

import requests

EUROPE_SINGLE_PRICE_URL = (
    "https://europe.albion-online-data.com/api/v2/stats/prices/{item_id}"
    "?locations=Bridgewatch,Martlock,Lymhurst,FortSterling,Thetford,Caerleon&qualities=1"
)

RES_AR_MAP = {
    "HIDE": "جلد", "FIBER": "فايبر", "ORE": "معدن", "WOOD": "خشب", "ROCK": "حجر",
    "LEATHER": "جلد مصنّع", "CLOTH": "قماش", "METALBAR": "سبيكة", "PLANKS": "ألواح", "STONEBLOCK": "طوب",
    "RUNE": "رون", "SOUL": "سول", "RELIC": "ريليك", "SKILLBOOK": "كتاب فيم", "SILVERBAG": "كيس سيلفر",
}


def format_item_arabic(unique_name: str) -> str:
    if not unique_name:
        return "عنصر"
    up = unique_name.upper()
    tier = f"T{up[1]}" if (len(up) >= 2 and up[0] == "T" and up[1].isdigit()) else ""
    ench = ""
    if "@" in up:
        tail = up.split("@")[-1]
        if tail.isdigit() and int(tail) > 0:
            ench = f".{tail}"
    for kw, ar in RES_AR_MAP.items():
        if kw in up:
            return f"{ar} {tier}{ench}".strip()
    parts = [p for p in up.split("@")[0].split("_") if p and not (len(p) == 2 and p[0] == "T" and p[1].isdigit())]
    short = " ".join(parts[-2:]).title() if parts else unique_name[:18]
    return f"{short} {tier}{ench}".strip()


def fallback_item_price(unique_name: str, db_prices: dict) -> int:
    """Fast local price estimate before live Europe API returns exact market value."""
    if not unique_name:
        return 0
    up = unique_name.upper()
    if up in db_prices:
        return int(db_prices[up])

    tier = int(up[1]) if (len(up) >= 2 and up[0] == "T" and up[1].isdigit()) else 4
    ench = 0
    if "@" in up:
        tail = up.split("@")[-1]
        if tail.isdigit():
            ench = int(tail)
    elif "_LEVEL" in up:
        try:
            ench = int(up.split("_LEVEL")[-1][0])
        except Exception:
            pass

    if "SILVERBAG" in up:
        return {1: 1000, 2: 5000, 3: 10000, 4: 10000, 5: 25000, 6: 50000, 7: 100000, 8: 250000}.get(tier, 10000)
    if "SKILLBOOK" in up:
        return 18000 if "NONTRADABLE" not in up else 0
    if "RUNE" in up:
        return {4: 120, 5: 380, 6: 1200, 7: 3500, 8: 9500}.get(tier, 200)
    if "SOUL" in up:
        return {4: 350, 5: 1100, 6: 3400, 7: 9500, 8: 26000}.get(tier, 600)
    if "RELIC" in up:
        return {4: 900, 5: 2800, 6: 8200, 7: 22000, 8: 60000}.get(tier, 1500)

    for rk in ("HIDE", "FIBER", "ORE", "WOOD", "ROCK"):
        if f"_{rk}" in up:
            base = db_prices.get(f"T{max(4, min(8, tier))}_{rk}", 250)
            mult = (1.0, 2.6, 7.5, 22.0, 65.0)[min(4, max(0, ench))]
            return int(base * mult)

    tier_base = {1: 50, 2: 200, 3: 800, 4: 4500, 5: 14000, 6: 48000, 7: 165000, 8: 520000}.get(tier, 3000)
    mult = (1.0, 2.1, 4.8, 12.0, 35.0)[min(4, max(0, ench))]
    return int(tier_base * mult)


class TripProfitLedger:
    """Tracks real Albion Bag Value + Pure Current-Trip Profit (Loot + Raw Silver + Real Server Fame)."""

    def __init__(self, db, log_cb=None):
        self.db = db
        self.log_cb = log_cb
        self.lock = threading.Lock()

        self.trip_start_ts = time.time()
        self.baseline_until = time.time() + 3.0

        self.bag_objects = {}
        self.baseline_bag_val = 0
        self.trip_loot_silver = 0
        self.trip_raw_silver = 0
        self.trip_fame = 0
        self.trip_items_count = 0
        self.last_wallet_silver = None
        self.last_total_fame = None

        self.loot_feed = deque(maxlen=40)
        self.zone_profits = {}
        self._fetching_prices = set()
        self._recent_harvest_ts = {}   # unique_name -> last harvest ts (prevents double counting)
        self._last_wallet_ts = 0.0     # prevents TakeSilver + UpdateMoney double counting

    def _log(self, msg: str):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def on_zone_join(self):
        # v16.0 FIX: ALWAYS re-arm 4.5s baseline grace window on every zone gate crossing
        # so Albion's inventory/gear re-sync packets NEVER create fake trip profit!
        with self.lock:
            self.baseline_until = time.time() + 4.5

    def start_new_trip(self):
        with self.lock:
            self.trip_start_ts = time.time()
            self.baseline_until = time.time() + 0.5
            self.baseline_bag_val = self._compute_bag_value_locked()
            self.trip_loot_silver = 0
            self.trip_raw_silver = 0
            self.trip_fame = 0
            self.trip_items_count = 0
            self.loot_feed.clear()
            self.zone_profits.clear()
        self._log("[TRIP] 🎒 بدأت طلعة جديدة! تم تصفير عدّاد مكسب الطلعة والاحتفاظ بشنطتك الحالية كـ Baseline.")

    def seed_demo_trip(self):
        now_s = time.strftime("%H:%M:%S")
        with self.lock:
            self.trip_start_ts = time.time() - 900
            self.baseline_until = 0.0
            self.bag_objects = {
                1: {"item_id": 1060, "name": "T7_HIDE_LEVEL2@2", "amount": 14, "unit_price": 19500},
                2: {"item_id": 1055, "name": "T6_FIBER_LEVEL3@3", "amount": 9, "unit_price": 14800},
            }
            self.trip_loot_silver = 406200
            self.trip_raw_silver = 78800
            self.trip_fame = 345000
            self.trip_items_count = 23
            self.loot_feed.clear()
            self.loot_feed.appendleft({"ts": now_s, "label": "جلد T7.2", "amount": 14, "value": 273000, "is_silver": False})
            self.loot_feed.appendleft({"ts": now_s, "label": "فايبر T6.3", "amount": 9, "value": 133200, "is_silver": False})
            self.loot_feed.appendleft({"ts": now_s, "label": "سيلفر مباشر", "amount": 1, "value": 78800, "is_silver": True})
            self.zone_profits = {
                "Sunstrand Quicksands [DEMO]": {"silver": 485000, "fame": 345000, "items": 23}
            }

    def _compute_bag_value_locked(self) -> int:
        return sum(int(o["amount"] * o["unit_price"]) for o in self.bag_objects.values())

    def _fetch_live_item_price_bg(self, unique_name: str):
        if not unique_name or unique_name in self._fetching_prices or "NONTRADABLE" in unique_name.upper():
            return
        self._fetching_prices.add(unique_name)
        threading.Thread(target=self._price_worker, args=(unique_name,), daemon=True).start()

    def _price_worker(self, unique_name: str):
        try:
            url = EUROPE_SINGLE_PRICE_URL.format(item_id=unique_name)
            r = requests.get(url, headers={"User-Agent": "SovereignMirror-v13"}, timeout=8)
            if r.status_code == 200:
                rows = r.json()
                vals = sorted(
                    int(x.get("sell_price_min") or x.get("buy_price_max") or 0)
                    for x in rows
                    if (x.get("sell_price_min") or x.get("buy_price_max") or 0) > 10
                )
                if vals:
                    median_p = vals[len(vals) // 2]
                    self.db.update_market_prices({unique_name.upper(): median_p})
                    with self.lock:
                        for obj in self.bag_objects.values():
                            if obj["name"].upper() == unique_name.upper():
                                obj["unit_price"] = median_p
        except Exception:
            pass
        finally:
            self._fetching_prices.discard(unique_name)

    def handle_new_item_packet(self, params: dict, zone_name: str = ""):
        obj_id = params.get("0")
        item_type_id = params.get("1")
        amount = params.get("2", 1)
        if obj_id is None or item_type_id is None:
            return
        try:
            item_type_id = int(item_type_id)
            amount = int(amount if amount is not None else 1)
        except Exception:
            return
        if item_type_id <= 0 or amount <= 0 or amount > 9999:
            return

        unique_name, _ = self.db.get_item_info(item_type_id)
        if not unique_name:
            return

        up = unique_name.upper()
        # v16.0 FIX: Ignore worn/nearby-player gear, mounts, capes, bags, tools, vanity, potions & food
        # (EV_NEW_EQUIPMENT_ITEM / gear packets fire for other players passing by and caused fake +92K profit!)
        ignore_gear = (
            "_MAIN_", "_2H_", "_OFF_", "_HEAD_", "_ARMOR_", "_SHOES_", "_CAPE", "_BAG",
            "_MOUNT_", "_TOOL_", "_POTION_", "_MEAL_", "_JOURNAL_", "UNIQUE_", "QUESTITEM"
        )
        if any(k in up for k in ignore_gear):
            return

        with self.db.lock:
            unit_p = fallback_item_price(unique_name, self.db.market_prices)
            in_cache = up in self.db.market_prices
        if not in_cache:
            self._fetch_live_item_price_bg(unique_name)

        now = time.time()
        with self.lock:
            prev = self.bag_objects.get(obj_id)
            delta_amt = amount - prev["amount"] if prev else amount
            self.bag_objects[obj_id] = {
                "item_id": item_type_id,
                "name": unique_name,
                "amount": amount,
                "unit_price": unit_p,
            }

            if now <= self.baseline_until:
                self.baseline_bag_val = self._compute_bag_value_locked()
                return

            # Deduplicate if EV_HARVEST_FINISHED already credited this exact resource within 2.5s
            if (now - self._recent_harvest_ts.get(up, 0.0)) < 2.5:
                return

            if delta_amt > 0 and unit_p > 0:
                gained_val = int(delta_amt * unit_p)
                if gained_val > 5_000_000:
                    return
                self.trip_loot_silver += gained_val
                self.trip_items_count += delta_amt
                ar_name = format_item_arabic(unique_name)
                self.loot_feed.appendleft({
                    "ts": time.strftime("%H:%M:%S"),
                    "label": ar_name,
                    "amount": delta_amt,
                    "value": gained_val,
                    "is_silver": False,
                })
                if zone_name:
                    zp = self.zone_profits.setdefault(zone_name, {"silver": 0, "fame": 0, "items": 0})
                    zp["silver"] += gained_val
                    zp["items"] += delta_amt

    def record_harvest_gain(self, kind: str, tier: int, ench: int, amount: int, zone_name: str = ""):
        """Directly credits verified gathered resources from EV_HARVEST_FINISHED using live Europe market prices."""
        if amount <= 0 or amount > 30:
            return
        kmap = {"hide": "HIDE", "fiber": "FIBER", "ore": "ORE", "log": "WOOD", "rock": "ROCK"}
        rk = kmap.get(kind.lower(), "HIDE")
        tier = max(1, min(8, int(tier)))
        ench = max(0, min(4, int(ench)))
        uname = f"T{tier}_{rk}" if ench == 0 else f"T{tier}_{rk}_LEVEL{ench}@{ench}"
        with self.db.lock:
            unit_p = fallback_item_price(uname, self.db.market_prices)
            in_cache = uname.upper() in self.db.market_prices
        if not in_cache:
            self._fetch_live_item_price_bg(uname)
        if unit_p <= 0:
            return
        gained_val = int(amount * unit_p)
        now = time.time()
        with self.lock:
            self._recent_harvest_ts[uname.upper()] = now
            # Also track in synthetic bag slot so Refining Advisor stays live even without EV_NEW_SIMPLE_ITEM
            syn_key = f"harv_{uname}"
            prev_s = self.bag_objects.get(syn_key)
            prev_amt = prev_s["amount"] if prev_s else 0
            self.bag_objects[syn_key] = {
                "item_id": 0, "name": uname, "amount": prev_amt + amount, "unit_price": unit_p
            }
            self.trip_loot_silver += gained_val
            self.trip_items_count += amount
            ar_name = format_item_arabic(uname)
            self.loot_feed.appendleft({
                "ts": time.strftime("%H:%M:%S"),
                "label": ar_name,
                "amount": amount,
                "value": gained_val,
                "is_silver": False,
            })
            if zone_name:
                zp = self.zone_profits.setdefault(zone_name, {"silver": 0, "fame": 0, "items": 0})
                zp["silver"] += gained_val
                zp["items"] += amount

    def handle_inventory_delete(self, params: dict):
        obj_id = params.get("0")
        if obj_id is not None:
            with self.lock:
                self.bag_objects.pop(obj_id, None)

    def handle_take_silver(self, params: dict, zone_name: str = ""):
        raw = params.get("2") or params.get("3") or params.get("1")
        if not isinstance(raw, (int, float)) or raw <= 0:
            return
        val = int(raw / 10000) if raw >= 10000 else int(raw)
        if val <= 0 or val > 500_000:
            return
        now = time.time()
        with self.lock:
            # v16.0 FIX: Prevent double-counting when EV_UPDATE_MONEY already tracks wallet delta!
            if self.last_wallet_silver is not None and (now - self._last_wallet_ts) < 30.0:
                return
            if now <= self.baseline_until:
                return
            self.trip_raw_silver += val
            self.loot_feed.appendleft({
                "ts": time.strftime("%H:%M:%S"),
                "label": "سيلفر مباشر",
                "amount": 1,
                "value": val,
                "is_silver": True,
            })
            if zone_name:
                zp = self.zone_profits.setdefault(zone_name, {"silver": 0, "fame": 0, "items": 0})
                zp["silver"] += val

    def handle_update_money(self, params: dict, zone_name: str = ""):
        raw = params.get("1") or params.get("2")
        if not isinstance(raw, (int, float)) or raw <= 0:
            return
        cur = int(raw / 10000) if raw >= 10000 else int(raw)
        now = time.time()
        with self.lock:
            self._last_wallet_ts = now
            if self.last_wallet_silver is None:
                self.last_wallet_silver = cur
                return
            delta = cur - self.last_wallet_silver
            self.last_wallet_silver = cur
            if 0 < delta <= 500_000 and now > self.baseline_until:
                self.trip_raw_silver += delta
                self.loot_feed.appendleft({
                    "ts": time.strftime("%H:%M:%S"),
                    "label": "سيلفر مباشر",
                    "amount": 1,
                    "value": delta,
                    "is_silver": True,
                })
                if zone_name:
                    zp = self.zone_profits.setdefault(zone_name, {"silver": 0, "fame": 0, "items": 0})
                    zp["silver"] += delta

    def handle_update_fame(self, params: dict, zone_name: str = ""):
        raw_gain = params.get("2")
        raw_total = params.get("1")
        gained = 0
        if isinstance(raw_gain, (int, float)) and raw_gain > 0:
            gained = int(raw_gain / 10000) if raw_gain >= 10000 else int(raw_gain)
        elif isinstance(raw_total, (int, float)) and raw_total > 0:
            cur_tot = int(raw_total / 10000) if raw_total >= 10000 else int(raw_total)
            with self.lock:
                if self.last_total_fame is not None and 0 < (cur_tot - self.last_total_fame) <= 1_000_000:
                    gained = cur_tot - self.last_total_fame
                self.last_total_fame = cur_tot

        if gained <= 0 or gained > 1_000_000:
            return
        with self.lock:
            self.trip_fame += gained
            if zone_name:
                zp = self.zone_profits.setdefault(zone_name, {"silver": 0, "fame": 0, "items": 0})
                zp["fame"] += gained

    def get_refining_advice_locked(self) -> str:
        """Analyzes raw resources in current bag and recommends best Europe Royal Refining City (+36.7% RRR)."""
        city_bonus = {
            "HIDE": ("جلد", "Martlock", "+36.7%"),
            "FIBER": ("فايبر", "Lymhurst", "+36.7%"),
            "ORE": ("معدن", "Thetford", "+36.7%"),
            "WOOD": ("خشب", "Fort Sterling", "+36.7%"),
            "ROCK": ("حجر", "Bridgewatch", "+36.7%"),
        }
        totals = {}
        with self.db.lock:
            prices = dict(self.db.market_prices)
        for obj in self.bag_objects.values():
            # v16.0 FIX: Read actual stored keys ("name" & "amount")!
            un = str(obj.get("name") or obj.get("unique") or "").upper()
            cnt = int(obj.get("amount") or obj.get("count") or 0)
            if cnt <= 0:
                continue
            for rk in city_bonus:
                if f"_{rk}" in un and not any(x in un for x in ("LEATHER", "CLOTH", "METALBAR", "PLANKS", "STONEBLOCK")):
                    val = fallback_item_price(un, prices) * cnt
                    totals[rk] = totals.get(rk, 0) + val
                    break
        if not totals:
            return "🏛️ نصيحة البيع/التكرير: جمّع موارد وسيظهر أفضل مدينة تكرير هنا"
        top_rk, top_val = max(totals.items(), key=lambda kv: kv[1])
        ar_name, city, rrr = city_bonus[top_rk]
        est_bonus = int(top_val * 0.22)
        if top_val < 15000:
            return f"🏛️ أغلب شنطتك {ar_name} (~{top_val/1000:.1f}K) — بيع خام سريع أو كمّل تجميع"
        return f"🏛️ كرّر الـ {ar_name} في {city} ({rrr}) -> ربح إضافي ~+{est_bonus/1000:.1f}K Silver!"

    def get_summary(self, premium_price: int = 28_000_000) -> dict:
        now = time.time()
        with self.lock:
            elapsed_sec = max(1.0, now - self.trip_start_ts)
            elapsed_hr = max(1 / 60.0, elapsed_sec / 3600.0)
            bag_val = self._compute_bag_value_locked()
            trip_total_silver = self.trip_loot_silver + self.trip_raw_silver
            sph = int(trip_total_silver / elapsed_hr)
            prem_hrs = (premium_price / sph) if sph >= 25_000 else 0.0
            refine_tip = self.get_refining_advice_locked()
            return {
                "bag_value": bag_val,
                "trip_loot_silver": self.trip_loot_silver,
                "trip_raw_silver": self.trip_raw_silver,
                "trip_total_silver": trip_total_silver,
                "trip_fame": self.trip_fame,
                "trip_items_count": self.trip_items_count,
                "silver_per_hr": sph,
                "fame_per_hr": int(self.trip_fame / elapsed_hr),
                "elapsed_sec": int(elapsed_sec),
                "premium_hours": prem_hrs,
                "refine_advice": refine_tip,
                "loot_feed": list(self.loot_feed),
                "zone_profits": dict(self.zone_profits),
            }
