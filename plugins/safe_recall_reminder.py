"""Built-in Plugin #2: Smart Banking & R-Back Reminder for Lethal Zones (Synced with Real TripProfitLedger)."""
import time
from sovereign_plugins import SovereignPlugin


class SafeRecallReminderPlugin(SovereignPlugin):
    plugin_id = "safe_recall_reminder"
    name = "تذكير التخزين الآمن (Smart Bank / R-Back)"
    version = "2.0.0"
    description = "ينبّهك تلقائياً لما مكسب طلعتك في البلاك أو الريد زون يعدّي 500K Silver عشان ترجع تخزّن بأمان."

    def __init__(self):
        self._last_reminded_tier = 0
        self._last_ts = 0.0

    def on_tick(self, state):
        now = time.time()
        if now - self._last_ts < 120.0:
            return
        if hasattr(state, "ledger"):
            silver = state.ledger.get_summary()["trip_total_silver"]
        else:
            with state.lock:
                silver = state.session_silver
        eff_pvp = state.get_effective_pvp() if hasattr(state, "get_effective_pvp") else ""
        if eff_pvp not in ("black", "red"):
            return
        tier = silver // 500_000
        if tier > self._last_reminded_tier and tier >= 1:
            self._last_reminded_tier = tier
            self._last_ts = now
            state.trigger_banner(
                f"🏦 مكسب طلعتك وصل +{silver // 1000}K Silver في منطقة قاتلة — يُنصح بالرجوع للتخزين (R-Back)!",
                "#C48A2C", 740,
                detail="أمّن أرباح الطلعة دي قبل ما تكمل!",
                flash=False
            )


def create_plugin():
    return SafeRecallReminderPlugin()
