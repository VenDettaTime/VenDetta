"""High-Speed Parallel Albion Online Data Project API Fetcher with Retries & Cache Merging."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import requests
from .catalog import gear_quality_ids

HOSTS = {
    "europe": "https://europe.albion-online-data.com",
    "west": "https://west.albion-online-data.com",
    "east": "https://east.albion-online-data.com",
}

def _age_min(iso_str: str) -> float:
    if not iso_str or iso_str.startswith("0001-01-01"):
        return 999999.0
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 60.0)
    except Exception:
        return 999999.0

def recompute_row_ages(rows: list[dict]) -> list[dict]:
    """Refreshes live minute ages on cached or newly fetched rows."""
    for item in rows:
        item["_sell_age_min"] = _age_min(item.get("sell_price_min_date", ""))
        item["_buy_age_min"] = _age_min(item.get("buy_price_max_date", ""))
    return rows

def merge_market_data(old_rows: list[dict], new_rows: list[dict], old_vol: dict, new_vol: dict, old_avg: dict, new_avg: dict):
    """Merges fast-scan resource updates into the full market cache without wiping other tabs."""
    merged = {}
    for r in old_rows:
        key = (r.get("item_id"), r.get("city"), r.get("quality", 1))
        if key[0] and key[1]:
            merged[key] = dict(r)
    for r in new_rows:
        key = (r.get("item_id"), r.get("city"), r.get("quality", 1))
        if key[0] and key[1]:
            merged[key] = dict(r)
    rows = recompute_row_ages(list(merged.values()))
    vol_map = dict(old_vol)
    vol_map.update(new_vol)
    avg_map = dict(old_avg)
    avg_map.update(new_avg)
    valid_quotes = sum(1 for x in rows if (x.get("sell_price_min") or 0) > 0 or (x.get("buy_price_max") or 0) > 0)
    return rows, vol_map, {"valid_quotes": valid_quotes, "total_rows": len(rows), "avg_price_map": avg_map}

class DataHub:
    def __init__(self, base: Path):
        self.base = base

    def _get_json(self, url: str, params: dict, timeout: int = 15):
        for attempt in range(2):
            try:
                r = requests.get(url, params=params, timeout=timeout, headers={"Accept-Encoding": "gzip, deflate"})
                if r.status_code == 200:
                    return r.json()
            except Exception:
                continue
        return None

    def fetch_market_bundle(self, server: str, item_ids: list[str], cities: list[str], progress_cb=None):
        host = HOSTS.get(server, HOSTS["europe"])
        loc_str = ",".join(cities)
        rows = []
        vol_map = {}
        avg_price_map = {}

        # 1. Parallel Live Prices Fetch (Quality 1 for resources, Qualities 1-4 for Gear & Capes!)
        gear_set = set(gear_quality_ids())
        q1_ids = [x for x in item_ids if x not in gear_set]
        q4_ids = [x for x in item_ids if x in gear_set]
        p_tasks = (
            [(q1_ids[i:i + 65], "1") for i in range(0, len(q1_ids), 65)]
            + [(q4_ids[i:i + 45], "1,2,3,4") for i in range(0, len(q4_ids), 45)]
        )
        total_p = len(p_tasks)

        def fetch_price_chunk(task):
            ch, q_str = task
            url = f"{host}/api/v2/stats/prices/{','.join(ch)}.json"
            data = self._get_json(url, {"locations": loc_str, "qualities": q_str})
            out = []
            if isinstance(data, list):
                for item in data:
                    item["_sell_age_min"] = _age_min(item.get("sell_price_min_date", ""))
                    item["_buy_age_min"] = _age_min(item.get("buy_price_max_date", ""))
                    out.append(item)
            return out

        done_p = 0
        with ThreadPoolExecutor(max_workers=5) as ex:
            futs = [ex.submit(fetch_price_chunk, t) for t in p_tasks]
            for fut in as_completed(futs):
                done_p += 1
                if progress_cb:
                    progress_cb(f"⚡ سحب الأسعار ({done_p}/{total_p})...")
                try:
                    rows.extend(fut.result())
                except Exception:
                    continue

        # 2. Parallel 24h Volume & Avg Price History Fetch
        h_chunks = [item_ids[i:i + 50] for i in range(0, len(item_ids), 50)]
        total_h = len(h_chunks)

        def fetch_hist_chunk(ch):
            url = f"{host}/api/v2/stats/history/{','.join(ch)}.json"
            data = self._get_json(url, {"locations": loc_str, "time-scale": 24, "qualities": "1"})
            local_vol = {}
            local_avg = {}
            if isinstance(data, list):
                for entry in data:
                    iid_val = entry.get("item_id")
                    city_val = entry.get("location")
                    pts = entry.get("data") or []
                    if iid_val and city_val and pts:
                        recent = pts[-3:]
                        avg_v = int(sum(p.get("item_count", 0) for p in recent) / max(1, len(recent)))
                        local_vol[(iid_val, city_val)] = max(local_vol.get((iid_val, city_val), 0), avg_v)
                        prices_p = [p.get("avg_price", 0) for p in recent if (p.get("avg_price") or 0) > 0]
                        if prices_p:
                            local_avg[(iid_val, city_val)] = int(sum(prices_p) / len(prices_p))
            return local_vol, local_avg

        done_h = 0
        with ThreadPoolExecutor(max_workers=5) as ex:
            futs = [ex.submit(fetch_hist_chunk, ch) for ch in h_chunks]
            for fut in as_completed(futs):
                done_h += 1
                if progress_cb:
                    progress_cb(f"📊 سحب السيولة ({done_h}/{total_h})...")
                try:
                    lv, la = fut.result()
                    for k, v in lv.items():
                        vol_map[k] = max(vol_map.get(k, 0), v)
                    avg_price_map.update(la)
                except Exception:
                    continue

        valid_quotes = sum(1 for x in rows if (x.get("sell_price_min") or 0) > 0 or (x.get("buy_price_max") or 0) > 0)
        return rows, vol_map, {"valid_quotes": valid_quotes, "total_rows": len(rows), "avg_price_map": avg_price_map}
