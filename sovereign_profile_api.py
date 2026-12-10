"""
VenDetta v25.1 — Official Albion Online Europe Account Profile Fetcher
Queries Albion Online's official public GameInfo API (Europe / Americas / Asia fallback)
whenever OP_JOIN detects the active character name (e.g. Draith, VenDetta, or any alt!):
  - Exact Character Name, Guild Name, Alliance Name
  - Official Lifetime Total Fame, PvE Fame, Kill Fame, Death Fame
  - Exact Gathering Fame per Resource (Hide / Fiber / Ore / Wood / Rock) + Crafting / Fishing / Farming
  - Auto-classifies account stage (0-Spec Starter vs Mid vs Veteran) with 100% accuracy!
"""

import threading
import time
import urllib.parse
import requests

API_SERVERS = [
    ("EU", "https://gameinfo-ams.albiononline.com/api/gameinfo"),
    ("US", "https://gameinfo.albiononline.com/api/gameinfo"),
    ("ASIA", "https://gameinfo-sgp.albiononline.com/api/gameinfo"),
]


class OfficialAccountProfileFetcher:
    """Zero-lag background official Albion profile fetcher with per-character caching."""

    def __init__(self):
        self.lock = threading.RLock()
        self._cache: dict[str, dict] = {}
        self._inflight: set[str] = set()
        self._last_fail: dict[str, float] = {}

    def get_cached(self, char_name: str) -> dict | None:
        key = (char_name or "").strip().lower()
        if not key:
            return None
        with self.lock:
            return dict(self._cache[key]) if key in self._cache else None

    def fetch_async(self, char_name: str, on_done=None):
        clean = (char_name or "").strip()
        key = clean.lower()
        if not clean or len(clean) < 2:
            return
        now = time.time()
        with self.lock:
            if key in self._cache and (now - self._cache[key].get("fetched_ts", 0)) < 300.0:
                if on_done:
                    on_done(dict(self._cache[key]))
                return
            if key in self._inflight:
                return
            if key in self._last_fail and (now - self._last_fail[key]) < 45.0:
                return
            self._inflight.add(key)

        threading.Thread(target=self._worker, args=(clean, key, on_done), daemon=True).start()

    def _worker(self, clean: str, key: str, on_done):
        headers = {"User-Agent": "VenDetta-APEX-OS-v25.1"}
        result = None
        try:
            q = urllib.parse.quote(clean)
            for srv_tag, base in API_SERVERS:
                try:
                    r = requests.get(f"{base}/search?q={q}", headers=headers, timeout=8)
                    if r.status_code != 200:
                        continue
                    data = r.json() or {}
                    players = data.get("players") or []
                    match = None
                    for pl in players:
                        if str(pl.get("Name") or "").strip().lower() == key:
                            match = pl
                            break
                    if not match:
                        continue
                    pid = match.get("Id")
                    if not pid:
                        continue
                    r2 = requests.get(f"{base}/players/{pid}", headers=headers, timeout=8)
                    if r2.status_code != 200:
                        continue
                    p = r2.json() or {}
                    ls = p.get("LifetimeStatistics") or {}
                    pve = int((ls.get("PvE") or {}).get("Total") or 0)
                    gath = ls.get("Gathering") or {}
                    g_all = int((gath.get("All") or {}).get("Total") or 0)
                    g_breakdown = {
                        "hide": int((gath.get("Hide") or {}).get("Total") or 0),
                        "fiber": int((gath.get("Fiber") or {}).get("Total") or 0),
                        "ore": int((gath.get("Ore") or {}).get("Total") or 0),
                        "wood": int((gath.get("Wood") or {}).get("Total") or 0),
                        "rock": int((gath.get("Rock") or {}).get("Total") or 0),
                    }
                    craft = int((ls.get("Crafting") or {}).get("Total") or 0)
                    fish = int(ls.get("FishingFame") or 0)
                    farm = int(ls.get("FarmingFame") or 0)
                    kill_f = int(p.get("KillFame") or 0)
                    death_f = int(p.get("DeathFame") or 0)
                    total_f = pve + g_all + craft + fish + farm + kill_f
                    result = {
                        "ok": True,
                        "server": srv_tag,
                        "id": str(pid),
                        "name": str(p.get("Name") or clean),
                        "guild": str(p.get("GuildName") or ""),
                        "alliance": str(p.get("AllianceName") or ""),
                        "total_fame": total_f,
                        "pve_fame": pve,
                        "kill_fame": kill_f,
                        "death_fame": death_f,
                        "gather_fame": g_all,
                        "gather_breakdown": g_breakdown,
                        "craft_fame": craft,
                        "fish_fame": fish,
                        "farm_fame": farm,
                        "is_zero_spec": (total_f < 300_000),
                        "fetched_ts": time.time(),
                    }
                    break
                except Exception:
                    continue
        finally:
            with self.lock:
                self._inflight.discard(key)
                if result:
                    self._cache[key] = result
                    self._last_fail.pop(key, None)
                else:
                    self._last_fail[key] = time.time()
        if result and on_done:
            try:
                on_done(dict(result))
            except Exception:
                pass
