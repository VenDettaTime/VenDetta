"""
VenDetta v57.0 — 100% Offline English Voice & Calm Tactical Chime Engine (`sovereign_audio.py`)
- ZERO internet calls, ZERO online TTS timeouts, ZERO Egyptian mispronunciation!
- Warm persistent Windows SAPI English voice daemon (<40ms latency, picks clearest Windows 11 English voice).
- Smooth pure-Python synthesized calm bell/marimba WAV chimes + optional `sounds_cache/my_voice/<cat>.wav` overrides.
"""

import math
import os
import queue
import re
import struct
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

_APP_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
BASE_AUDIO_DIR = _APP_ROOT / "sounds_cache"
CUSTOM_VOICE_DIR = BASE_AUDIO_DIR / "my_voice"


def compute_direction_label(dx: float, dy: float, angle_deg: float = 135.0, flip_x: bool = True) -> str:
    """Official Albion isometric direction label (Arabic UI display)."""
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    sx = dx * ca - dy * sa
    sy = dx * sa + dy * ca
    if flip_x:
        sx = -sx
    deg = (math.degrees(math.atan2(sy, sx)) + 360.0) % 360.0
    if 337.5 <= deg or deg < 22.5:
        return "يمينك"
    if 22.5 <= deg < 67.5:
        return "تحت يمين"
    if 67.5 <= deg < 112.5:
        return "تحتك"
    if 112.5 <= deg < 157.5:
        return "تحت شمال"
    if 157.5 <= deg < 202.5:
        return "شمالك"
    if 202.5 <= deg < 247.5:
        return "فوق شمال"
    if 247.5 <= deg < 292.5:
        return "فوقك"
    return "فوق يمين"


def compute_direction_en(dx: float, dy: float, angle_deg: float = 135.0, flip_x: bool = True) -> str:
    """Crisp English direction label for offline English voice."""
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    sx = dx * ca - dy * sa
    sy = dx * sa + dy * ca
    if flip_x:
        sx = -sx
    deg = (math.degrees(math.atan2(sy, sx)) + 360.0) % 360.0
    if 337.5 <= deg or deg < 22.5:
        return "Right"
    if 22.5 <= deg < 67.5:
        return "Bottom Right"
    if 67.5 <= deg < 112.5:
        return "Down"
    if 112.5 <= deg < 157.5:
        return "Bottom Left"
    if 157.5 <= deg < 202.5:
        return "Left"
    if 202.5 <= deg < 247.5:
        return "Top Left"
    if 247.5 <= deg < 292.5:
        return "Up"
    return "Top Right"


def _synth_wav_file(path: Path, notes: list[tuple[float, float, float, float]], sample_rate: int = 22050):
    if path.exists() and path.stat().st_size > 200:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    total_sec = max((s + d for s, d, _, _ in notes), default=0.24) + 0.04
    n_samples = int(total_sec * sample_rate)
    buf = [0.0] * n_samples
    for start_s, dur_s, freq, vol in notes:
        i0 = int(start_s * sample_rate)
        ln = max(1, int(dur_s * sample_rate))
        atk = max(1, int(0.016 * sample_rate))
        for j in range(ln):
            idx = i0 + j
            if idx >= n_samples:
                break
            t = j / sample_rate
            env = (j / atk) if j < atk else math.exp(-4.6 * (j - atk) / max(1, ln - atk))
            sig = (
                0.84 * math.sin(2.0 * math.pi * freq * t)
                + 0.14 * math.sin(2.0 * math.pi * freq * 2.0 * t)
                + 0.02 * math.sin(2.0 * math.pi * freq * 3.0 * t)
            )
            buf[idx] += sig * env * vol
    pcm = bytearray()
    for v in buf:
        clamped = max(-0.85, min(0.85, v))
        pcm.extend(struct.pack("<h", int(clamped * 32767)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(pcm))


class TacticalAudioEngine:
    """VenDetta v57.0 — 100% Offline Windows SAPI English Voice + Calm Tactical WAV Chimes."""

    CHIME_SPECS = {
        "ganker":    [(0.00, 0.15, 440.0, 0.44), (0.14, 0.20, 554.37, 0.48)],
        "counter":   [(0.00, 0.14, 493.88, 0.42), (0.14, 0.18, 587.33, 0.45)],
        "dismount":  [(0.00, 0.11, 523.25, 0.50), (0.11, 0.11, 440.0, 0.45), (0.22, 0.18, 659.25, 0.54)],
        "invis":     [(0.00, 0.15, 659.25, 0.44), (0.13, 0.22, 440.0, 0.38)],
        "low_hp":    [(0.00, 0.12, 587.33, 0.40), (0.12, 0.16, 880.0, 0.44)],
        "mist_rare": [(0.00, 0.14, 523.25, 0.36), (0.11, 0.16, 659.25, 0.40), (0.22, 0.22, 783.99, 0.42)],
        "jackpot":   [(0.00, 0.14, 587.33, 0.35), (0.12, 0.20, 783.99, 0.38)],
        "bank":      [(0.00, 0.12, 523.25, 0.36), (0.12, 0.12, 659.25, 0.40), (0.24, 0.24, 1046.5, 0.44)],
        "info":      [(0.00, 0.12, 523.25, 0.26)],
    }

    def __init__(self, start_daemon: bool = True):
        self._last_tone_by_cat: dict[str, float] = {}
        self._last_voice_by_cat: dict[str, float] = {}
        self._last_any_voice = 0.0
        self._wav_paths: dict[str, Path] = {}
        self._voice_q: queue.Queue = queue.Queue(maxsize=12)
        self._ps_proc = None
        self._ps_lock = threading.Lock()
        self.voice_lang: str = "en"
        self.calm_mode: bool = True
        self.custom_voice_dir: Path = CUSTOM_VOICE_DIR
        self.active_engine_label: str = "✅ Calm Clear English Voice (بطيء وواضح • 0 سبام)"
        self.last_voice_error: str = ""
        self.spoken_history: list[tuple[float, str, str]] = []
        self._prepare_wavs()
        if os.name == "nt" and start_daemon:
            threading.Thread(target=self._voice_daemon_loop, name="VenDettaEnglishVoice", daemon=True).start()

    def set_voice_lang(self, lang: str):
        self.voice_lang = "en"

    def set_calm_mode(self, calm: bool):
        self.calm_mode = bool(calm)

    def set_elevenlabs(self, api_key: str = "", voice_id: str = ""):
        # Kept for backwards-compatible config callers (unused — 100% offline!)
        pass

    def _prepare_wavs(self):
        try:
            CUSTOM_VOICE_DIR.mkdir(parents=True, exist_ok=True)
            for name, spec in self.CHIME_SPECS.items():
                p = BASE_AUDIO_DIR / f"vd_{name}_v57.wav"
                _synth_wav_file(p, spec)
                self._wav_paths[name] = p
        except Exception as e:
            self.last_voice_error = str(e)

    def _infer_chime_kind(self, freq: int, kind: str = "") -> str:
        if kind and kind in self.CHIME_SPECS:
            return kind
        if freq >= 950:
            return "mist_rare" if freq >= 975 else "dismount"
        if freq >= 890:
            return "invis" if freq == 920 else "dismount"
        if freq >= 820:
            return "ganker"
        if freq >= 680:
            return "jackpot"
        return "info"

    def play_chime(self, kind: str = "info", enabled: bool = True, stream_muted: bool = False, priority: str = "normal"):
        if not enabled or stream_muted:
            return
        now = time.time()
        cd = (1.6 if priority == "critical" else (3.5 if priority == "high" else 5.0)) if self.calm_mode else (0.9 if priority == "critical" else 2.2)
        if now - self._last_tone_by_cat.get(kind, 0.0) < cd:
            return
        self._last_tone_by_cat[kind] = now
        if os.name != "nt":
            return
        custom_w = CUSTOM_VOICE_DIR / f"{kind}.wav"
        wav_p = custom_w if (custom_w.exists() and custom_w.stat().st_size > 200) else (self._wav_paths.get(kind) or self._wav_paths.get("info"))
        if wav_p and wav_p.exists():
            try:
                import winsound
                winsound.PlaySound(str(wav_p), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            except Exception as e:
                self.last_voice_error = str(e)

    def play_tone(self, freq: int = 740, dur_ms: int = 110, enabled: bool = True, stream_muted: bool = False,
                  kind: str = "", priority: str = "normal"):
        self.play_chime(self._infer_chime_kind(int(freq), kind), enabled=enabled, stream_muted=stream_muted, priority=priority)

    def speak_callout(self, phrase: str, enabled: bool = True, stream_muted: bool = False,
                      cooldown: float = 3.0, priority: str = "normal", category: str = "general"):
        if not enabled or stream_muted or not phrase:
            return
        now = time.time()
        is_test = (category == "test")
        if not is_test:
            if priority == "critical":
                crit_global = 1.6 if self.calm_mode else 1.2
                if (now - self._last_any_voice) < crit_global:
                    return
                if (now - self._last_voice_by_cat.get(category, 0.0)) < 3.5:
                    return
                while not self._voice_q.empty():
                    try:
                        self._voice_q.get_nowait()
                    except Exception:
                        break
            else:
                norm_global = 3.2 if self.calm_mode else 2.2
                if (now - self._last_any_voice) < norm_global:
                    return
                cat_cd = max(cooldown, 8.0 if self.calm_mode else 5.0)
                if (now - self._last_voice_by_cat.get(category, 0.0)) < cat_cd:
                    return

        self._last_voice_by_cat[category] = now
        self._last_any_voice = now
        # Strip any non-English characters cleanly so English SAPI always speaks crisply!
        clean = re.sub(r"[^\x20-\x7E]", " ", str(phrase))
        clean = re.sub(r"\s+", " ", clean).replace("'", "").replace('"', "").strip()[:100]
        if not clean:
            return
        self.spoken_history.append((now, category, clean))
        if len(self.spoken_history) > 40:
            self.spoken_history = self.spoken_history[-40:]
        if os.name != "nt":
            return
        # Keep queue size <= 1 so speech NEVER builds up a backlog!
        while not self._voice_q.empty():
            try:
                self._voice_q.get_nowait()
            except Exception:
                break
        try:
            self._voice_q.put_nowait((priority, clean, now))
        except queue.Full:
            pass

    def _ensure_ps_voice(self):
        if self._ps_proc is not None and self._ps_proc.poll() is None:
            return self._ps_proc
        init_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "$prefs = @('Aria','Jenny','Zira','Hazel','Eva','Guy','Mark','David'); "
            "$voices = $s.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name }; "
            "foreach ($p in $prefs) { "
            "  $m = $voices | Where-Object { $_ -like ('*' + $p + '*') } | Select-Object -First 1; "
            "  if ($m) { try { $s.SelectVoice($m); break } catch {} } "
            "}; "
            "$s.Rate = -1; $s.Volume = 100; "
            "while (($line = [Console]::In.ReadLine()) -ne $null) { "
            "  if ($line.StartsWith('CRIT|')) { $s.SpeakAsyncCancelAll(); $s.SpeakAsync($line.Substring(5)) | Out-Null } "
            "  elseif ($line.Length -gt 0) { $s.SpeakAsync($line) | Out-Null } "
            "}"
        )
        try:
            self._ps_proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", init_script],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                text=True, encoding="utf-8",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return self._ps_proc
        except Exception as e:
            self.last_voice_error = str(e)
            self._ps_proc = None
            return None

    def _voice_daemon_loop(self):
        while True:
            try:
                item = self._voice_q.get()
                if len(item) == 3:
                    priority, text, q_ts = item
                    if (time.time() - q_ts) > 2.5:
                        continue
                else:
                    priority, text = item
                with self._ps_lock:
                    proc = self._ensure_ps_voice()
                    if proc and proc.stdin:
                        payload = f"CRIT|{text}\n" if priority == "critical" else f"{text}\n"
                        proc.stdin.write(payload)
                        proc.stdin.flush()
            except Exception as e:
                self.last_voice_error = str(e)
                self._ps_proc = None
                time.sleep(0.4)
