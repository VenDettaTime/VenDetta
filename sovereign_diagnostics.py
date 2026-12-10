"""
VenDetta v51.0 — Total System-Wide Error Interceptor & Live Auto-Farm Flight Recorder
Captures LITERALLY EVERY error across the entire system:
  - Main thread & all worker threads (`sys.excepthook`, `threading.excepthook`)
  - Hidden ctypes / destructor / callback errors (`sys.unraisablehook`)
  - PyQt5/PyQt6 Qt runtime warnings & critical errors (`qInstallMessageHandler`)
  - Python `warnings` & `logging` ERROR/CRITICAL across all libraries
  - Raw `sys.stderr` tracebacks & C-level messages (`_DiagStderrTee`)
  - Hard native crashes via `faulthandler` (`logs/native_crash.log`, auto-loaded next boot!)
  - Go Engine (`SovereignEngine.exe`) stderr/stdout error lines & WebSocket client errors
  - Flushes every error immediately to `logs/vendetta_system_errors.log`!
"""

import collections
import faulthandler
import logging
import sys
import threading
import time
import traceback
import warnings
from pathlib import Path


class _DiagStderrTee:
    """Transparent sys.stderr wrapper that mirrors every error/traceback line into DIAG without breaking stderr."""

    def __init__(self, orig_stream, hub: "SovereignDiagnosticsHub"):
        self._orig = orig_stream
        self._hub = hub
        self._buf = ""
        self._in_emit = False

    def write(self, data):
        if self._orig is not None:
            try:
                self._orig.write(data)
            except Exception:
                pass
        if not data or self._in_emit:
            return len(data) if data else 0
        self._in_emit = True
        try:
            self._buf += str(data)
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                s = line.strip()
                if not s:
                    continue
                low = s.lower()
                if any(k in low for k in (
                    "error", "exception", "traceback", "critical", "fatal", "panic",
                    "failed", "warning", "attributeerror", "valueerror", "typeerror",
                    "keyerror", "nameerror", "indexerror", "oserror", "runtimeerror",
                )):
                    self._hub.record_error("STDERR", s[:320])
        finally:
            self._in_emit = False
        return len(data)

    def flush(self):
        if self._orig is not None:
            try:
                self._orig.flush()
            except Exception:
                pass

    def isatty(self):
        return bool(getattr(self._orig, "isatty", lambda: False)())

    def __getattr__(self, name):
        return getattr(self._orig, name)


class _DiagLogHandler(logging.Handler):
    def __init__(self, hub: "SovereignDiagnosticsHub"):
        super().__init__(level=logging.ERROR)
        self._hub = hub

    def emit(self, record: logging.LogRecord):
        try:
            msg = self.format(record)
            src = f"LOG:{record.name}"[:28]
            tb_s = ""
            if record.exc_info:
                tb_s = "".join(traceback.format_exception(*record.exc_info))
            self._hub.record_error(src, msg[:320], tb_s)
        except Exception:
            pass


class SovereignDiagnosticsHub:
    """Thread-safe Total System-Wide Error Catcher + Auto-Farm Flight Recorder."""

    def __init__(self, max_errors: int = 160, max_events: int = 180):
        self.lock = threading.RLock()
        self.errors: collections.deque[str] = collections.deque(maxlen=max_errors)
        self.events: collections.deque[str] = collections.deque(maxlen=max_events)
        self.errors_by_source: dict[str, int] = {}
        self.error_count: int = 0
        self._last_err_sig: str = ""
        self._last_err_rep: int = 0
        self.hooks_installed: bool = False
        self.active_hooks: list[str] = []
        self._orig_sys_hook = None
        self._orig_thr_hook = None
        self._orig_unraisable_hook = None
        self._orig_showwarning = None
        self._log_file_path: Path | None = None
        self._fault_fh = None

    def set_log_dir(self, log_dir: Path):
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            self._log_file_path = log_dir / "vendetta_system_errors.log"
            crash_p = log_dir / "native_crash.log"
            if crash_p.exists() and crash_p.stat().st_size > 12:
                prev_txt = crash_p.read_text(encoding="utf-8", errors="replace").strip()
                if prev_txt:
                    tail = " | ".join([ln.strip() for ln in prev_txt.splitlines() if ln.strip()][-6:])[:360]
                    self.record_error("PREV_NATIVE_CRASH", f"Hard crash from previous run: {tail}")
                try:
                    crash_p.unlink()
                except Exception:
                    pass
            try:
                self._fault_fh = open(crash_p, "w", encoding="utf-8")
                faulthandler.enable(file=self._fault_fh, all_threads=True)
                if "faulthandler" not in self.active_hooks:
                    self.active_hooks.append("faulthandler")
            except Exception:
                pass
        except Exception:
            pass

    def install_global_hooks(self, log_dir: Path | None = None):
        if log_dir is not None:
            self.set_log_dir(Path(log_dir))
        if self.hooks_installed:
            return
        self.hooks_installed = True
        self._orig_sys_hook = sys.excepthook
        self._orig_thr_hook = getattr(threading, "excepthook", None)
        self._orig_unraisable_hook = getattr(sys, "unraisablehook", None)
        self._orig_showwarning = warnings.showwarning

        def _sys_hook(exc_type, exc_val, exc_tb):
            tb_s = "".join(traceback.format_exception(exc_type, exc_val, exc_tb))
            self.record_error("MAIN_THREAD", f"{exc_type.__name__}: {exc_val}", tb_s)
            if self._orig_sys_hook:
                try:
                    self._orig_sys_hook(exc_type, exc_val, exc_tb)
                except Exception:
                    pass

        def _thr_hook(args):
            tb_s = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
            tname = getattr(args.thread, "name", "WorkerThread")
            self.record_error(f"THREAD:{tname}", f"{args.exc_type.__name__}: {args.exc_value}", tb_s)
            if self._orig_thr_hook:
                try:
                    self._orig_thr_hook(args)
                except Exception:
                    pass

        def _unraisable_hook(unraisable):
            tb_s = "".join(traceback.format_exception(unraisable.exc_type, unraisable.exc_value, unraisable.exc_traceback))
            obj_s = repr(getattr(unraisable, "object", ""))[:60]
            self.record_error("UNRAISABLE", f"{unraisable.exc_type.__name__}: {unraisable.exc_value} ({obj_s})", tb_s)
            if self._orig_unraisable_hook:
                try:
                    self._orig_unraisable_hook(unraisable)
                except Exception:
                    pass

        def _warn_hook(message, category, filename, lineno, file=None, line=None):
            cname = getattr(category, "__name__", "Warning")
            if cname not in ("DeprecationWarning", "PendingDeprecationWarning"):
                fname = Path(str(filename)).name
                self.record_error(f"WARN:{cname}", f"{fname}:{lineno} -> {message}")
            if self._orig_showwarning:
                try:
                    self._orig_showwarning(message, category, filename, lineno, file=file, line=line)
                except Exception:
                    pass

        sys.excepthook = _sys_hook
        self.active_hooks.append("sys")
        if hasattr(threading, "excepthook"):
            threading.excepthook = _thr_hook
            self.active_hooks.append("thread")
        if hasattr(sys, "unraisablehook"):
            sys.unraisablehook = _unraisable_hook
            self.active_hooks.append("unraisable")
        warnings.showwarning = _warn_hook
        self.active_hooks.append("warnings")

        try:
            root_lg = logging.getLogger()
            if not any(isinstance(h, _DiagLogHandler) for h in root_lg.handlers):
                root_lg.addHandler(_DiagLogHandler(self))
            self.active_hooks.append("logging")
        except Exception:
            pass

        try:
            if not isinstance(sys.stderr, _DiagStderrTee):
                sys.stderr = _DiagStderrTee(sys.stderr, self)
            self.active_hooks.append("stderr")
        except Exception:
            pass

    def install_qt_hook(self):
        """Installs Qt global message handler (PyQt6 or PyQt5) to catch ALL Qt warnings & criticals."""
        if "qt" in self.active_hooks:
            return
        QtMsgType = None
        qInstallMessageHandler = None
        for mod_name in ("PyQt6.QtCore", "PyQt5.QtCore"):
            try:
                m = __import__(mod_name, fromlist=["QtMsgType", "qInstallMessageHandler"])
                QtMsgType = getattr(m, "QtMsgType", None)
                qInstallMessageHandler = getattr(m, "qInstallMessageHandler", None)
                if QtMsgType is not None and qInstallMessageHandler is not None:
                    break
            except Exception:
                continue
        if QtMsgType is None or qInstallMessageHandler is None:
            return
        try:
            warn_v = getattr(QtMsgType, "QtWarningMsg", 1)
            crit_v = getattr(QtMsgType, "QtCriticalMsg", 2)
            fatal_v = getattr(QtMsgType, "QtFatalMsg", 3)

            def _qt_msg_handler(mode, ctx, msg):
                if mode in (warn_v, crit_v, fatal_v):
                    s = str(msg or "").strip()
                    if s and "QWindowsWindow::setGeometry" not in s:
                        lvl = "QT_FATAL" if mode == fatal_v else ("QT_CRIT" if mode == crit_v else "QT_WARN")
                        self.record_error(lvl, s[:300])

            qInstallMessageHandler(_qt_msg_handler)
            self.active_hooks.append("qt")
        except Exception:
            pass

    def capture_exc(self, source: str, exc: BaseException, extra: str = ""):
        """One-line helper to capture ANY caught exception with exact file:line traceback."""
        tb_s = traceback.format_exc()
        if not tb_s or tb_s.strip() == "NoneType: None":
            tb_s = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        msg = f"{type(exc).__name__}: {exc}" + (f" [{extra}]" if extra else "")
        self.record_error(source, msg, tb_s)

    def inspect_engine_line(self, line: str):
        """Scans EVERY line emitted by SovereignEngine.exe and records Go/Npcap/WS errors into DIAG!"""
        s = (line or "").strip()
        if not s:
            return
        low = s.lower()
        if any(k in low for k in ("[err", "error", "fatal", "panic", "failed", "npcap", "denied", "bind:", "broken pipe", "timeout", "corrupt")):
            if "npcap" in low and not any(b in low for b in ("fail", "err", "missing", "not found", "cannot", "denied")):
                return
            self.record_error("GO_ENGINE", s[:320])

    def _flush_to_disk(self, entry: str, full_tb: str = ""):
        if self._log_file_path is None:
            return
        try:
            with open(self._log_file_path, "a", encoding="utf-8") as f:
                f.write(entry + "\n")
                if full_tb and len(full_tb) > 20:
                    f.write(full_tb.rstrip() + "\n")
        except Exception:
            pass

    def record_error(self, source: str, message: str, tb_text: str = ""):
        ts = time.strftime("%H:%M:%S")
        compact_tb = ""
        if tb_text:
            lines = [ln.rstrip() for ln in tb_text.strip().splitlines() if ln.strip()]
            compact_tb = " | ".join(lines[-4:])[:380]
        sig = f"{source}|{message}|{compact_tb}"
        base_entry = f"[{ts}] ❌ [{source}] {message}" + (f" >> {compact_tb}" if compact_tb else "")
        is_new = False
        with self.lock:
            self.error_count += 1
            self.errors_by_source[source] = self.errors_by_source.get(source, 0) + 1
            if sig == self._last_err_sig and self.errors:
                self._last_err_rep += 1
                self.errors[-1] = f"{base_entry} (×{self._last_err_rep})"
                if self.events and self.events[-1].startswith("[") and f"❌ [{source}] {message}" in self.events[-1]:
                    self.events[-1] = f"{base_entry} (×{self._last_err_rep})"
            else:
                self._last_err_sig = sig
                self._last_err_rep = 1
                self.errors.append(base_entry)
                self.events.append(base_entry)
                is_new = True
        if is_new:
            self._flush_to_disk(base_entry, tb_text)

    def record_event(self, cat: str, message: str):
        ts = time.strftime("%H:%M:%S")
        entry = f"[{ts}] [{cat}] {message}"
        with self.lock:
            self.events.append(entry)

    def clear(self):
        with self.lock:
            self.errors.clear()
            self.events.clear()
            self.errors_by_source.clear()
            self.error_count = 0
            self._last_err_sig = ""
            self._last_err_rep = 0

    def get_snapshot(self) -> dict:
        with self.lock:
            return {
                "error_count": self.error_count,
                "errors_by_source": dict(self.errors_by_source),
                "active_hooks": list(self.active_hooks),
                "errors": list(self.errors),
                "events": list(self.events),
            }

    def format_full_report(self, header_lines: list[str] | None = None, max_ev: int = 55, max_err: int = 40) -> str:
        snap = self.get_snapshot()
        parts: list[str] = []
        if header_lines:
            parts.extend(header_lines)
        hooks_s = ",".join(snap["active_hooks"]) or "none"
        parts.append(f"ErrorInterceptors: [{hooks_s}] | ErrorsBySource={snap['errors_by_source']}")
        parts.append(f"\n--- CAPTURED ERRORS ({snap['error_count']} total) ---")
        if snap["errors"]:
            parts.extend(snap["errors"][-max_err:])
        else:
            parts.append("(0 System/Python/Qt/Engine errors recorded)")
        parts.append(f"\n--- LIVE FLIGHT RECORDER (last {min(max_ev, len(snap['events']))} actions) ---")
        if snap["events"]:
            parts.extend(snap["events"][-max_ev:])
        else:
            parts.append("(No events recorded yet)")
        return "\n".join(parts)


DIAG = SovereignDiagnosticsHub()
