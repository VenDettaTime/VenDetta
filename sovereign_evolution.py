"""
Sovereign Radar v13.0 ALBION MIRROR — Self-Evolving, Market Price Sync & Profile Manager
1. Upstream Albion data sync (mobs, items, spells, harvestables, zones) with ETag + backup + hot-reload.
2. Live Europe Server Market Prices from Albion Data Project API (real-time silver valuation).
3. Live Self-Learning Registry (learned_db.json) for brand-new patch mobs, items, spells, zones.
4. On-demand icon & map WebP -> PNG auto-conversion.
5. Full 1-File Profile Export / Import (settings + hotspots + ambushes + learned_db).
"""

import json
import threading
import time
from io import BytesIO
from pathlib import Path
from typing import Callable

import requests

try:
    from PIL import Image
    HAS_PIL = True
except Exception:
    HAS_PIL = False


UPSTREAM_FEEDS = {
    "mobs.min.json": [
        "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/ao-bin-dumps/mobs.min.json",
    ],
    "items.min.json": [
        "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/ao-bin-dumps/items.min.json",
    ],
    "spells.min.json": [
        "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/ao-bin-dumps/spells.min.json",
    ],
    "harvestables.min.json": [
        "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/ao-bin-dumps/harvestables.min.json",
    ],
    "zones.json": [
        "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/ao-bin-dumps/zones.json",
    ],
}

MAP_BASE_URLS = [
    "http://127.0.0.1:19777/images/map/{fname}.webp",
    "http://127.0.0.1:19777/images/map/{zid}.webp",
    "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/images/Maps/{fname}.webp",
    "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/images/Maps/{zid}.webp",
    "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/images/Maps/{zid_raw}.webp",
    "https://raw.githubusercontent.com/nospy/albion-openradar/main/web/images/Maps/{fname}.webp",
    "https://raw.githubusercontent.com/nospy/albion-openradar/main/web/images/Maps/{zid}.webp",
    "https://raw.githubusercontent.com/Zeldruck/Albion-Online-ZQRadar/main/images/Maps/{zid}.png",
    "https://raw.githubusercontent.com/Zeldruck/Albion-Online-ZQRadar/main/images/Maps/{zid_raw}.png",
    "https://raw.githubusercontent.com/Zeldruck/Albion-Online-ZQRadar/main/images/Maps/{fname}.png",
    "https://assets.albiononline2d.com/assets/images/maps/{fname}.png",
    "https://assets.albiononline2d.com/assets/images/maps/{zid}.png",
    "https://assets.albiononline2d.com/assets/images/maps/{zid_raw}.png",
    "http://127.0.0.1:5001/images/map/{fname}.webp",
    "http://127.0.0.1:5001/images/map/{zid}.webp",
]

ICON_BASE_URLS = [
    "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/images/Resources/{fname}.webp",
    "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/web/images/Resources/{fname}.png",
]

EUROPE_PRICE_API = "https://europe.albion-online-data.com/api/v2/stats/prices/{items}?locations=Bridgewatch,Martlock,Lymhurst,FortSterling,Thetford,Caerleon&qualities=1"
EUROPE_GOLD_API = "https://europe.albion-online-data.com/api/v2/stats/gold?count=1"
PREMIUM_GOLD_COST = 3750


def _entry_count(obj) -> int:
    if isinstance(obj, list):
        return sum(1 for x in obj if x is not None)
    if isinstance(obj, dict):
        return len(obj)
    return 0


def webp_bytes_to_png_file(raw_bytes: bytes, out_png: Path) -> bool:
    if HAS_PIL:
        try:
            with Image.open(BytesIO(raw_bytes)) as im:
                im.convert("RGBA").save(out_png, "PNG", optimize=True)
            return True
        except Exception:
            pass
    if raw_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        out_png.write_bytes(raw_bytes)
        return True
    return False


class SelfEvolvingEngine:
    def __init__(self, base_dir: Path, data_dir: Path, maps_cache_dir: Path,
                 log_cb: Callable[[str], None] | None = None,
                 reload_cb: Callable[[], None] | None = None,
                 prices_cb: Callable[[dict], None] | None = None):
        self.base_dir = base_dir
        self.data_dir = data_dir
        self.res_dir = data_dir / "Resources"
        self.maps_cache_dir = maps_cache_dir
        self.log_cb = log_cb
        self.reload_cb = reload_cb
        self.prices_cb = prices_cb

        self.meta_file = base_dir / "evolution_meta.json"
        self.learned_file = base_dir / "learned_db.json"
        self.market_file = base_dir / "market_europe_cache.json"
        self.lock = threading.Lock()
        self.updating = False
        self.syncing_prices = False
        self._dirty_learned = False
        self._last_save_ts = 0.0
        self._downloading_icons = set()

        self.meta = self._load_json(self.meta_file, {
            "etags": {},
            "last_check_ts": 0,
            "last_update_summary": "لم يتم الفحص بعد",
            "last_price_sync": "الأسعار الافتراضية",
            "update_history": [],
        })

        self.learned = self._load_json(self.learned_file, {
            "mobs": {},
            "items": {},
            "spells": {},
            "zones": {},
            "harvestables": {},
        })

        self.self_heal_project_structure()

    def _log(self, msg: str):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def _load_json(self, path: Path, default: dict) -> dict:
        if path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    for k, v in default.items():
                        loaded.setdefault(k, v)
                    return loaded
            except Exception:
                pass
        return json.loads(json.dumps(default))

    def _save_meta(self):
        try:
            self.meta_file.write_text(json.dumps(self.meta, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def save_learned(self, force: bool = False):
        now = time.time()
        if not force and (not self._dirty_learned or now - self._last_save_ts < 4.0):
            return
        with self.lock:
            snap = json.dumps(self.learned, indent=2, ensure_ascii=False)
            self._dirty_learned = False
            self._last_save_ts = now
        try:
            self.learned_file.write_text(snap, encoding="utf-8")
        except Exception:
            pass

    def self_heal_project_structure(self):
        web_dir = self.base_dir / "web"
        if web_dir.exists():
            for sub in ("images", "scripts", "sounds", "styles", "ao-bin-dumps"):
                d = web_dir / sub
                d.mkdir(parents=True, exist_ok=True)
                ph = d / "empty.txt"
                if not ph.exists():
                    try:
                        ph.write_text("Sovereign Radar v12 Apex embed placeholder\n", encoding="utf-8")
                    except Exception:
                        pass

    def fetch_missing_icon_async(self, icon_name: str):
        if not icon_name or icon_name in self._downloading_icons:
            return
        self._downloading_icons.add(icon_name)
        threading.Thread(target=self._fetch_icon_worker, args=(icon_name,), daemon=True).start()

    def _fetch_icon_worker(self, icon_name: str):
        try:
            out_png = self.res_dir / f"{icon_name}.png"
            if out_png.exists():
                return
            for tmpl in ICON_BASE_URLS:
                try:
                    r = requests.get(tmpl.format(fname=icon_name), timeout=8)
                    if r.status_code == 200 and len(r.content) > 200:
                        if webp_bytes_to_png_file(r.content, out_png):
                            self._log(f"[AUTO-ICON] 🖼️ تحميل أيقونة جديدة: {icon_name}.png")
                            break
                except Exception:
                    continue
        finally:
            self._downloading_icons.discard(icon_name)

    # ================= LIVE EUROPE MARKET PRICES (ALBION DATA PROJECT) =================

    def load_cached_market_prices(self) -> dict:
        if self.market_file.exists():
            try:
                d = json.loads(self.market_file.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    return d
            except Exception:
                pass
        return {}

    def sync_europe_prices_async(self, done_cb: Callable[[str], None] | None = None):
        if self.syncing_prices:
            return
        threading.Thread(target=self._sync_prices_worker, args=(done_cb,), daemon=True).start()

    def _sync_prices_worker(self, done_cb: Callable[[str], None] | None):
        self.syncing_prices = True
        self._log("[MARKET EU] 💹 جاري سحب أسعار الموارد الحية من سيرفر أوروبا (Albion Data Project)...")
        try:
            ids = []
            for kind in ("HIDE", "FIBER", "ORE", "WOOD", "ROCK"):
                for t in range(4, 9):
                    ids.append(f"T{t}_{kind}")
                    for e in (1, 2, 3):
                        ids.append(f"T{t}_{kind}_LEVEL{e}@{e}")
            for refk in ("LEATHER", "CLOTH", "METALBAR", "PLANKS", "STONEBLOCK"):
                for t in range(3, 7):
                    ids.append(f"T{t}_{refk}")

            prices = self.load_cached_market_prices()
            # Query in 2 clean batches so URL stays short
            for i in range(0, len(ids), 50):
                batch = ",".join(ids[i:i + 50])
                url = EUROPE_PRICE_API.format(items=batch)
                resp = requests.get(url, headers={"User-Agent": "SovereignMirror-v13"}, timeout=12)
                if resp.status_code != 200:
                    continue
                rows = resp.json()
                grouped = {}
                for r in rows:
                    iid = r.get("item_id")
                    val = r.get("sell_price_min") or r.get("buy_price_max") or 0
                    if iid and val > 10:
                        grouped.setdefault(iid, []).append(int(val))
                for iid, vals in grouped.items():
                    vals.sort()
                    prices[iid] = vals[len(vals) // 2]  # Median price across Royal Cities

            # v25.0: Fetch LIVE Europe Gold Price -> Exact Dynamic 30-Day Premium Price (3,750 Gold)!
            try:
                gr = requests.get(EUROPE_GOLD_API, headers={"User-Agent": "VenDetta-v25"}, timeout=10)
                if gr.status_code == 200:
                    grows = gr.json()
                    if isinstance(grows, list) and grows:
                        gp = int(grows[0].get("price") or 0)
                        if 1000 <= gp <= 50000:
                            prices["__GOLD_PRICE__"] = gp
                            prices["__PREMIUM_PRICE__"] = gp * PREMIUM_GOLD_COST
                            self._log(f"[GOLD EU] 👑 سعر الذهب الحي في أوروبا: {gp:,} Silver -> البريميم (3,750g): {gp * PREMIUM_GOLD_COST / 1_000_000:.2f}M Silver")
            except Exception:
                pass

            if prices:
                self.market_file.write_text(json.dumps(prices, indent=1), encoding="utf-8")
                ts_str = time.strftime("%H:%M:%S")
                summary = f"تم تحديث {len(prices)} سعر حي (سيرفر أوروبا • {ts_str}) ✅"
                self.meta["last_price_sync"] = summary
                self._save_meta()
                if self.prices_cb:
                    self.prices_cb(prices)
                self._log(f"[MARKET EU] ✅ {summary}")
                if done_cb:
                    done_cb(summary)
            else:
                msg = "تعذر سحب الأسعار الحية — استخدام الكاش المحلي"
                self._log(f"[MARKET EU] ℹ️ {msg}")
                if done_cb:
                    done_cb(msg)
        except Exception as e:
            msg = f"تعذر الاتصال بسوق أوروبا: {e}"
            self._log(f"[MARKET EU] ⚠️ {msg}")
            if done_cb:
                done_cb(msg)
        finally:
            self.syncing_prices = False

    # ================= LIVE SELF-LEARNING =================

    def learn_unknown_mob(self, type_id: int, max_hp: float, tier_hint: int = 0, enchant: int = 0) -> dict:
        key = str(type_id)
        now = int(time.time())
        with self.lock:
            entry = self.learned["mobs"].get(key)
            hp_val = max(100.0, float(max_hp or 0))
            if entry:
                entry["seen"] = entry.get("seen", 1) + 1
                entry["last_seen"] = now
                if hp_val > entry.get("max_hp", 0):
                    entry["max_hp"] = int(hp_val)
            else:
                if hp_val >= 28000:
                    cat, est_fame = "boss", int(hp_val * 3.6)
                elif hp_val >= 9500:
                    cat, est_fame = "miniboss", int(hp_val * 3.1)
                elif hp_val >= 3200:
                    cat, est_fame = "champion", int(hp_val * 2.8)
                else:
                    cat, est_fame = "standard", int(hp_val * 2.0)

                inferred_tier = tier_hint if 1 <= tier_hint <= 8 else (
                    8 if hp_val >= 14000 else (7 if hp_val >= 6500 else (6 if hp_val >= 2600 else 5))
                )
                entry = {
                    "type_id": type_id, "name": f"NewMob#{type_id}", "max_hp": int(hp_val),
                    "tier": inferred_tier, "est_fame": est_fame, "category": cat,
                    "enchant_seen": enchant, "seen": 1, "last_seen": now,
                }
                self.learned["mobs"][key] = entry
                self._log(f"[AUTO-LEARN] 🧠 وحش جديد ID={type_id} | HP={int(hp_val)} | تصنيف: {cat}")
            self._dirty_learned = True
            return dict(entry)

    def learn_unknown_item(self, item_id: int, slot_idx: int = -1):
        if item_id <= 0:
            return
        key = str(item_id)
        with self.lock:
            entry = self.learned["items"].get(key)
            if entry:
                entry["seen"] = entry.get("seen", 1) + 1
                entry["last_seen"] = int(time.time())
            else:
                self.learned["items"][key] = {"item_id": item_id, "slot_idx": slot_idx, "seen": 1, "last_seen": int(time.time())}
                self._log(f"[AUTO-LEARN] 🧠 آيتم جديد ID={item_id}")
            self._dirty_learned = True

    def learn_unknown_spell(self, spell_id: int):
        if spell_id <= 0:
            return
        key = str(spell_id)
        with self.lock:
            entry = self.learned["spells"].get(key)
            if entry:
                entry["seen"] = entry.get("seen", 1) + 1
            else:
                self.learned["spells"][key] = {"spell_id": spell_id, "seen": 1, "last_seen": int(time.time())}
            self._dirty_learned = True

    def purge_instanced_zone_bounds(self):
        """v53.2 Removes any stale dynamically-stretched Mist/Abbey/Instance bounds that caused map sliding!"""
        with self.lock:
            zdict = self.learned.get("zones") or {}
            bad_keys = [
                k for k in list(zdict.keys())
                if any(tag in str(k).upper() for tag in ("MIST", "ABBEY", "DNG", "CORRUPT", "HELLGATE", "@"))
            ]
            for k in bad_keys:
                zdict.pop(k, None)
            if bad_keys:
                self._dirty_learned = True

    def learn_unknown_zone_pos(self, zone_id: str, x: float, y: float):
        if not zone_id:
            return
        key = str(zone_id)
        ku = key.upper()
        if any(tag in ku for tag in ("MIST", "ABBEY", "DNG", "CORRUPT", "HELLGATE", "@")):
            return
        with self.lock:
            z = self.learned["zones"].get(key)
            if not z:
                z = {"id": key, "name": f"Zone {key}", "min_x": round(x - 120, 1), "max_x": round(x + 120, 1),
                     "min_y": round(y - 120, 1), "max_y": round(y + 120, 1), "seen": 1}
                self.learned["zones"][key] = z
                self._log(f"[AUTO-LEARN] 🧠 خريطة جديدة ({key}) — حساب الحدود تلقائياً")
            else:
                z["min_x"] = round(min(z["min_x"], x - 40), 1)
                z["max_x"] = round(max(z["max_x"], x + 40), 1)
                z["min_y"] = round(min(z["min_y"], y - 40), 1)
                z["max_y"] = round(max(z["max_y"], y + 40), 1)
                z["seen"] = z.get("seen", 1) + 1
            self._dirty_learned = True

    def learn_unknown_harvestable(self, type_num: int, tier: int):
        key = str(type_num)
        with self.lock:
            entry = self.learned["harvestables"].get(key)
            if entry:
                entry["seen"] = entry.get("seen", 1) + 1
                entry["max_tier"] = max(entry.get("max_tier", tier), tier)
            else:
                self.learned["harvestables"][key] = {"type_num": type_num, "max_tier": tier, "seen": 1}
            self._dirty_learned = True

    def reconcile_with_official(self, mobs_len: int, items_dict: dict, spells_len: int, zones_dict: dict):
        removed = 0
        with self.lock:
            for k in list(self.learned["mobs"].keys()):
                tid = int(k)
                if 0 <= tid - 15 < mobs_len or 0 <= tid < mobs_len:
                    del self.learned["mobs"][k]
                    removed += 1
            for k in list(self.learned["items"].keys()):
                if int(k) in items_dict:
                    del self.learned["items"][k]
                    removed += 1
            for k in list(self.learned["spells"].keys()):
                if 0 <= int(k) < spells_len:
                    del self.learned["spells"][k]
                    removed += 1
            for k in list(self.learned["zones"].keys()):
                if k in zones_dict:
                    del self.learned["zones"][k]
                    removed += 1
            if removed > 0:
                self._dirty_learned = True
        if removed > 0:
            self.save_learned(force=True)
            self._log(f"[AUTO-EVOLVE] ✨ ترقية {removed} عناصر للبيانات الرسمية!")

    def get_learned_counts(self) -> dict:
        with self.lock:
            return {k: len(v) for k, v in self.learned.items()}

    def clear_learned(self):
        with self.lock:
            for k in self.learned:
                self.learned[k] = {}
            self._dirty_learned = True
        self.save_learned(force=True)

    # ================= UPSTREAM GAME DATA AUTO-UPDATER =================

    def check_for_updates_async(self, force: bool = False, done_cb: Callable[[str], None] | None = None):
        if self.updating:
            return
        threading.Thread(target=self._run_update_worker, args=(force, done_cb), daemon=True).start()

    def _run_update_worker(self, force: bool, done_cb: Callable[[str], None] | None):
        self.updating = True
        self._log("[AUTO-UPDATE] 🔄 فحص تحديثات بيانات Albion Online...")
        updated_files, deltas = [], []
        try:
            for fname, urls in UPSTREAM_FEEDS.items():
                dest = self.data_dir / fname
                old_count = 0
                if dest.exists():
                    try:
                        old_count = _entry_count(json.loads(dest.read_text(encoding="utf-8")))
                    except Exception:
                        old_count = 0

                headers = {"User-Agent": "SovereignMirror-v13-AutoUpdater"}
                prev_etag = self.meta.get("etags", {}).get(fname)
                if prev_etag and not force and dest.exists():
                    headers["If-None-Match"] = prev_etag

                fetched_ok = False
                for url in urls:
                    try:
                        resp = requests.get(url, headers=headers, timeout=14)
                        if resp.status_code == 304:
                            fetched_ok = True
                            break
                        if resp.status_code == 200 and len(resp.content) > 200:
                            parsed = json.loads(resp.content.decode("utf-8"))
                            new_count = _entry_count(parsed)
                            if new_count < 10:
                                continue
                            # Strict schema validation so a bad upstream file can NEVER break local DBs
                            if fname == "zones.json" and not (isinstance(parsed, dict) and any(isinstance(v, dict) and "name" in v for v in list(parsed.values())[:5])):
                                continue
                            if fname in ("mobs.min.json", "spells.min.json") and not isinstance(parsed, list):
                                continue
                            if dest.exists():
                                try:
                                    (self.data_dir / f"{fname}.bak").write_bytes(dest.read_bytes())
                                except Exception:
                                    pass
                            dest.write_bytes(resp.content)
                            web_ao = self.base_dir / "web" / "ao-bin-dumps" / fname
                            if web_ao.parent.exists():
                                try:
                                    web_ao.write_bytes(resp.content)
                                except Exception:
                                    pass
                            if resp.headers.get("ETag"):
                                self.meta.setdefault("etags", {})[fname] = resp.headers["ETag"]
                            diff = new_count - old_count
                            updated_files.append(fname)
                            sign = f"+{diff}" if diff > 0 else str(diff)
                            deltas.append(f"{fname} ({new_count:,} | {sign})")
                            self._log(f"[AUTO-UPDATE] ✅ تم تحديث {fname}: {new_count:,} ({sign})")
                            fetched_ok = True
                            break
                    except Exception:
                        continue
                if not fetched_ok:
                    self._log(f"[AUTO-UPDATE] ℹ️ استخدام النسخة المحلية لـ {fname}")

            self.meta["last_check_ts"] = int(time.time())
            if updated_files:
                summary = f"تحديث {len(updated_files)} ملفات: " + " | ".join(deltas)
                self.meta["last_update_summary"] = summary
                hist = self.meta.setdefault("update_history", [])
                hist.insert(0, {"ts": int(time.time()), "summary": summary})
                self.meta["update_history"] = hist[:20]
                if self.reload_cb:
                    self.reload_cb()
            else:
                summary = "كل قواعد البيانات محدثة لأحدث نسخة ✅"
                self.meta["last_update_summary"] = summary
                self._log(f"[AUTO-UPDATE] {summary}")
            self._save_meta()
            if done_cb:
                done_cb(summary)
        finally:
            self.updating = False

    # ================= PROFILE EXPORT / IMPORT =================

    def export_profile_bundle(self, out_path: Path, cfg: dict, hotspots_data: dict, ambushes_data: dict) -> bool:
        try:
            with self.lock:
                bundle = {
                    "version": "13.0-albion-mirror",
                    "exported_at": int(time.time()),
                    "settings": cfg,
                    "hotspots": hotspots_data,
                    "ambushes": ambushes_data,
                    "learned": self.learned,
                }
            out_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8")
            self._log(f"[PROFILE] 💾 تم تصدير النسخة الاحتياطية الكاملة إلى {out_path.name}")
            return True
        except Exception as e:
            self._log(f"[PROFILE] ⚠️ فشل التصدير: {e}")
            return False

    def import_profile_bundle(self, in_path: Path) -> dict | None:
        try:
            bundle = json.loads(in_path.read_text(encoding="utf-8"))
            if not isinstance(bundle, dict) or "settings" not in bundle:
                return None
            if isinstance(bundle.get("learned"), dict):
                with self.lock:
                    for k in self.learned:
                        if isinstance(bundle["learned"].get(k), dict):
                            self.learned[k].update(bundle["learned"][k])
                    self._dirty_learned = True
                self.save_learned(force=True)
            self._log(f"[PROFILE] 📂 تم استيراد البروفايل بنجاح من {in_path.name}")
            return bundle
        except Exception as e:
            self._log(f"[PROFILE] ⚠️ فشل الاستيراد: {e}")
            return None
