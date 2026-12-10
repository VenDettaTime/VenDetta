"""Self-Learning Trade Brain (v27.0) - Learns what sells fast and blocks slow/stuck traps."""
import json
from pathlib import Path

class TradeBrain:
    def __init__(self, base: Path):
        self.path = base / "data" / "brain_v27.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data = self._load()

    def _load(self) -> dict:
        default = {"item_scores": {}, "route_scores": {}, "blocked_items": [], "fast_wins": 0, "slow_blocks": 0}
        try:
            if self.path.exists():
                return {**default, **json.loads(self.path.read_text(encoding="utf-8"))}
        except Exception:
            pass
        return default

    def save(self):
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def record_win(self, item_id: str, buy_city: str, sell_city: str, time_mins: int):
        """Boosts items & routes that actually sold fast."""
        boost = 1.45 if time_mins <= 30 else (1.25 if time_mins <= 120 else 1.05)
        cur = self.data["item_scores"].get(item_id, 1.0)
        self.data["item_scores"][item_id] = round(min(2.5, cur * boost), 3)

        rkey = f"{buy_city}->{sell_city}"
        rcur = self.data["route_scores"].get(rkey, 1.0)
        self.data["route_scores"][rkey] = round(min(2.0, rcur * 1.15), 3)

        if item_id in self.data["blocked_items"]:
            self.data["blocked_items"].remove(item_id)
        self.data["fast_wins"] = self.data.get("fast_wins", 0) + 1
        self.save()

    def record_stuck(self, item_id: str, buy_city: str, sell_city: str):
        """Penalizes and blocks items that didn't sell (stuck in market)."""
        if item_id and item_id not in self.data["blocked_items"]:
            self.data["blocked_items"].append(item_id)
        self.data["item_scores"][item_id] = 0.15
        rkey = f"{buy_city}->{sell_city}"
        rcur = self.data["route_scores"].get(rkey, 1.0)
        self.data["route_scores"][rkey] = round(max(0.4, rcur * 0.8), 3)
        self.data["slow_blocks"] = self.data.get("slow_blocks", 0) + 1
        self.save()

    def is_blocked(self, item_id: str) -> bool:
        return item_id in self.data.get("blocked_items", [])

    def multiplier(self, item_id: str, buy_city: str, sell_city: str) -> float:
        i_mult = self.data.get("item_scores", {}).get(item_id, 1.0)
        r_mult = self.data.get("route_scores", {}).get(f"{buy_city}->{sell_city}", 1.0)
        return i_mult * r_mult

    def summary_text(self) -> str:
        w = self.data.get("fast_wins", 0)
        b = len(self.data.get("blocked_items", []))
        return f"🧠 AI Brain: {w} صفقات سريعة • {b} أصناف بطيئة محظورة"
