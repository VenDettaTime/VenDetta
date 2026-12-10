"""
Sovereign Radar v13.0 ALBION MIRROR — Modular Hot-Loadable Plugin Engine
Drop ANY .py plugin file into plugins/ (or push it via OTA manifest.json) to add new features
instantly without rewriting the core radar!
"""

import importlib.util
import sys
import traceback
from pathlib import Path
from typing import Callable


class SovereignPlugin:
    """Base class for all Sovereign Radar modular plugins."""
    plugin_id = "base_plugin"
    name = "Base Plugin"
    version = "1.0.0"
    description = ""
    enabled = True

    def on_tick(self, state):
        """Called once per second on UI timer."""

    def on_event(self, state, event_code: int, params: dict):
        """Called on incoming live Photon event."""

    def on_paint(self, painter, overlay, state):
        """Optional custom HUD drawing on top of the radar overlay."""


class PluginManager:
    """Auto-discovers, loads, hot-reloads, and safely executes modular plugins."""

    def __init__(self, plugins_dir: Path, log_cb: Callable[[str], None] | None = None):
        self.plugins_dir = plugins_dir
        self.plugins_dir.mkdir(exist_ok=True)
        self.log_cb = log_cb
        self.plugins: list[SovereignPlugin] = []
        self.disabled_ids: set[str] = set()

    def _log(self, msg: str):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def load_all(self, disabled_ids: list[str] | None = None):
        if disabled_ids is not None:
            self.disabled_ids = set(disabled_ids)
        loaded = []
        for fp in sorted(self.plugins_dir.glob("*.py")):
            if fp.name.startswith("_"):
                continue
            mod_name = f"sovereign_plug_{fp.stem}"
            try:
                if mod_name in sys.modules:
                    del sys.modules[mod_name]
                spec = importlib.util.spec_from_file_location(mod_name, str(fp))
                if not spec or not spec.loader:
                    continue
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                factory = getattr(mod, "create_plugin", None)
                if callable(factory):
                    inst = factory()
                    if isinstance(inst, SovereignPlugin):
                        inst.enabled = inst.plugin_id not in self.disabled_ids
                        loaded.append(inst)
                        self._log(f"[PLUGIN] 🧩 تم تحميل الإضافة: {inst.name} v{inst.version}")
            except Exception as e:
                self._log(f"[PLUGIN] ⚠️ خطأ في تحميل {fp.name}: {e}")
        self.plugins = loaded
        return loaded

    def set_enabled(self, plugin_id: str, enabled: bool):
        if enabled:
            self.disabled_ids.discard(plugin_id)
        else:
            self.disabled_ids.add(plugin_id)
        for pl in self.plugins:
            if pl.plugin_id == plugin_id:
                pl.enabled = enabled

    def dispatch_tick(self, state):
        for pl in self.plugins:
            if pl.enabled:
                try:
                    pl.on_tick(state)
                except Exception:
                    pass

    def dispatch_event(self, state, event_code: int, params: dict):
        for pl in self.plugins:
            if pl.enabled:
                try:
                    pl.on_event(state, event_code, params)
                except Exception:
                    pass

    def dispatch_paint(self, painter, overlay, state):
        for pl in self.plugins:
            if pl.enabled:
                try:
                    pl.on_paint(painter, overlay, state)
                except Exception:
                    pass
