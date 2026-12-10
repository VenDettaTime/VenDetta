"""Built-in Plugin #1: Solo Zero-to-Hero Milestone Tracker (Synced with Real TripProfitLedger)."""
from sovereign_plugins import SovereignPlugin


class SoloMilestonePlugin(SovereignPlugin):
    plugin_id = "solo_milestones"
    name = "إنجازات السولوا (Zero-to-Hero Milestones)"
    version = "2.0.0"
    description = "يحتفل تلقائياً بوصولك لأهداف الفيم والسيلفر الحقيقية في الطلعة (100K / 250K / 500K / 1M)."

    def __init__(self):
        self._fame_hits = set()
        self._silver_hits = set()
        self._targets = (100_000, 250_000, 500_000, 1_000_000, 2_000_000)

    def on_tick(self, state):
        if hasattr(state, "ledger"):
            lsum = state.ledger.get_summary()
            fame = lsum["trip_fame"]
            silver = lsum["trip_total_silver"]
        else:
            with state.lock:
                fame = state.session_fame
                silver = state.session_silver
        for t in self._targets:
            if fame >= t and t not in self._fame_hits:
                self._fame_hits.add(t)
                state.trigger_banner(
                    f"🏆 إنجاز فيم الطلعة: تخطّيت {t // 1000}K Fame حقيقية!",
                    "#16A34A", 660, flash=False
                )
            if silver >= t and t not in self._silver_hits:
                self._silver_hits.add(t)
                state.trigger_banner(
                    f"💰 إنجاز مكسب الطلعة: تخطّيت +{t // 1000}K Silver!",
                    "#C48A2C", 700, flash=False
                )


def create_plugin():
    return SoloMilestonePlugin()
