"""Persistent configuration, Active Missions, Trade History, and Fast Market Cache."""
import json
import csv
from pathlib import Path

DEFAULT = {
    "player": "VenDettaTimeNow",
    "server": "europe",
    "premium": False,
    "use_focus": False,
    "silver": 2_000_000,
    "min_profit": 10_000,
    "min_roi": 4.0,
    "max_age_min": 180,
    "daily_bonus_pct": 0,
    "usage_fee": 400,
    "current_city": "All",
    "mount": "Transport Ox T8 (3,657 kg)",
    "pork_pie": False,
    "station_fee_est": 180,
    "craft_level": "T4 فقط (من الصفر)",
    "craft_category": "الكل",
    "refine_mode": "الجلد (T4-T8) + الباقي من الصفر (T4)",
    "refine_resource": "الكل (الأعلى ربحاً)",
    "buy_mode": "الأذكى (فوري أو Buy Order)",
    "fast_liq_cap": False,
    "enable_black_market": False,
    "scanned_specs": {},
    "use_journals": True,
    "global_discount_pct": 15,
    "rank_by_sph": True,
}

class Store:
    def __init__(self, base: Path):
        self.data_dir = base / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.settings_p = self.data_dir / "settings_v30.json"
        self.old_settings_p = self.data_dir / "settings_v20.json"
        self.missions_p = self.data_dir / "active_missions_v20.json"
        self.history_p = self.data_dir / "history_v20.json"
        self.cache_p = self.data_dir / "market_cache_v30.json"

    def load(self) -> dict:
        for p in (self.settings_p, self.old_settings_p):
            try:
                if p.exists():
                    return {**DEFAULT, **json.loads(p.read_text(encoding="utf-8"))}
            except Exception:
                continue
        return DEFAULT.copy()

    def save(self, x: dict):
        clean = {k: v for k, v in x.items() if not str(k).startswith("_")}
        self.settings_p.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_missions(self) -> list:
        try:
            return json.loads(self.missions_p.read_text(encoding="utf-8")) if self.missions_p.exists() else []
        except Exception:
            return []

    def save_missions(self, missions: list):
        self.missions_p.write_text(json.dumps(missions, ensure_ascii=False, indent=2), encoding="utf-8")

    def load_history(self) -> list:
        try:
            return json.loads(self.history_p.read_text(encoding="utf-8")) if self.history_p.exists() else []
        except Exception:
            return []

    def save_history(self, history: list):
        self.history_p.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")

    def save_cache(self, server: str, rows: list, vol_map: dict, avg_price_map: dict):
        try:
            payload = {
                "server": server,
                "rows": rows,
                "vol": [[k[0], k[1], v] for k, v in vol_map.items()],
                "avg": [[k[0], k[1], v] for k, v in avg_price_map.items()],
            }
            self.cache_p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def load_cache(self, server: str):
        try:
            if not self.cache_p.exists():
                return [], {}, {}
            payload = json.loads(self.cache_p.read_text(encoding="utf-8"))
            if payload.get("server") != server:
                return [], {}, {}
            rows = payload.get("rows", [])
            vol_map = {(a, b): v for a, b, v in payload.get("vol", [])}
            avg_map = {(a, b): v for a, b, v in payload.get("avg", [])}
            return rows, vol_map, avg_map
        except Exception:
            return [], {}, {}

    def export_csv(self, history: list, dest_path: str):
        with open(dest_path, mode='w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(["Date", "Item", "Type", "Profit", "ROI %", "Time Spent (Mins)", "Silver/Hour"])
            for h in history:
                writer.writerow([h.get('date'), h.get('item_label'), h.get('type'), h.get('profit'), h.get('roi'), h.get('time_mins'), h.get('silver_per_hour')])
