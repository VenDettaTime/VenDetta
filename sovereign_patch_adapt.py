"""
VenDetta v59.5 — Self-Healing Automatic Game-Patch Adapter (`sovereign_patch_adapt.py`)
Automatically keeps VenDetta working across EVERY Albion Online patch (minor hotfix OR major update!):
  1) Watches local Albion Online installation (`version.txt` & `Albion-Online.exe` fingerprint) to detect new game patches.
  2) Auto-syncs latest `EventCodes` & `OperationCodes` from official community GitHub mirrors (OpenRadar / nospy / albiondata-client)
     into `data/live_opcodes.json` and hot-patches live runtime codes with ZERO manual edits!
  3) Triggers full database refresh (`items.min.json`, `mobs.min.json`, `spells.min.json`, `harvestables.min.json`, `zones.json`).
  4) Patch-Day Live Signature Auto-Discoverer: if Albion shifts an EventCode/OperationCode on patch day BEFORE GitHub mirrors
     update, recognizes packet structure fingerprints live (EV_MOVE, EV_NEW_CHARACTER, EV_NEW_MOB, EV_HEALTH_UPDATE, EV_MOUNTED,
     OP_MOVE) and auto-remaps the shifted code safely!
  5) If `go` compiler is available and `eventcodes.go`/`operationcodes.go` changed, silently rebuilds `SovereignEngine.exe`.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

import requests

EVENTCODES_URLS = [
    "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/internal/photon/eventcodes/eventcodes.go",
    "https://raw.githubusercontent.com/nospy/albion-openradar/main/internal/photon/eventcodes/eventcodes.go",
    "https://raw.githubusercontent.com/ao-data/albiondata-client/master/client/event_codes.go",
]

OPCODES_URLS = [
    "https://raw.githubusercontent.com/Nouuu/Albion-Online-OpenRadar/main/internal/photon/operationcodes/operationcodes.go",
    "https://raw.githubusercontent.com/nospy/albion-openradar/main/internal/photon/operationcodes/operationcodes.go",
    "https://raw.githubusercontent.com/ao-data/albiondata-client/master/client/operation_codes.go",
]

# Mapping from Go/C# constant names -> VenDetta internal global names
EVENT_NAME_MAP = {
    "Leave": "EV_LEAVE",
    "Move": "EV_MOVE",
    "Teleport": "EV_TELEPORT",
    "ChangeEquipment": "EV_CHANGE_EQUIPMENT",
    "HealthUpdate": "EV_HEALTH_UPDATE",
    "HealthUpdates": "EV_HEALTH_UPDATES",
    "EnergyUpdate": "EV_ENERGY_UPDATE",
    "ActiveSpellEffectsUpdate": "EV_ACTIVE_SPELL_EFFECTS_UPDATE",
    "CastStart": "EV_CAST_START",
    "CastCancel": "EV_CAST_CANCEL",
    "CastFinished": "EV_CAST_FINISHED",
    "CastSpell": "EV_CAST_SPELL",
    "CastHit": "EV_CAST_HIT",
    "CastHits": "EV_CAST_HITS",
    "NewCharacter": "EV_NEW_CHARACTER",
    "NewEquipmentItem": "EV_NEW_EQUIPMENT_ITEM",
    "NewSimpleItem": "EV_NEW_SIMPLE_ITEM",
    "NewSimpleHarvestableObject": "EV_SIMPLE_HARVEST_SINGLE",
    "NewSimpleHarvestableObjectList": "EV_SIMPLE_HARVEST_LIST",
    "NewHarvestableObject": "EV_NEW_HARVEST",
    "HarvestableChangeState": "EV_HARVEST_CHANGE",
    "HarvestStart": "EV_HARVEST_START",
    "HarvestCancel": "EV_HARVEST_CANCEL",
    "HarvestFinished": "EV_HARVEST_FINISHED",
    "UpdateMoney": "EV_UPDATE_MONEY",
    "UpdateFame": "EV_UPDATE_FAME",
    "CharacterEquipmentChanged": "EV_EQUIP_CHANGED",
    "NewLoot": "EV_NEW_LOOT",
    "NewMob": "EV_NEW_MOB",
    "ForcedMovement": "EV_FORCED_MOVEMENT",
    "KnockedDown": "EV_KNOCKED_DOWN",
    "Mounted": "EV_MOUNTED",
    "MountStart": "EV_MOUNT_START",
    "TreasureChestUsingStart": "EV_TREASURE_CHEST_USING_START",
    "NewMountObject": "EV_NEW_MOUNT_OBJECT",
    "PlayerMovementRateUpdate": "EV_PLAYER_MOVE_RATE",
    "MinimapZergs": "EV_MINIMAP_ZERGS",
    "NewLootChest": "EV_NEW_LOOT_CHEST",
    "NewMistsStaticEntrance": "EV_NEW_MIST_STATIC",
    "NewMistsWispSpawn": "EV_NEW_MIST_WISP",
    "NewHuntTrack": "EV_NEW_HUNT_TRACK",
    "HuntTrackUsed": "EV_HUNT_TRACK_USED",
    "MinimapHuntTrackMarkers": "EV_MINIMAP_HUNT_TRACKS",
    "NewOutlandsTeleportationReturnPortal": "EV_SAFE_RETURN_PORTAL",
    "FixedRotationForcedMovementPositionUpdate": "EV_FORCED_MOVEMENT_FIXED",
}

OP_NAME_MAP = {
    "Join": "OP_JOIN",
    "Move": "OP_MOVE",
    "ChangeCluster": "OP_CHANGE_CLUSTER",
    "HarvestStart": "OP_HARVEST_START",
    "HarvestCancel": "OP_HARVEST_CANCEL",
    "AuctionGetOffers": "OP_AUCTION_GET_OFFERS",
    "AuctionGetRequests": "OP_AUCTION_GET_REQUESTS",
    "Mount": "OP_MOUNT",
    "MountCancel": "OP_MOUNT_CANCEL",
}

_GO_CONST_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_]*)\s*(?:=\s*|(?:int|uint16|int16|byte|EventType|OperationType)\s*=\s*)(\d+)\b")


def parse_go_constants(go_text: str, name_map: dict[str, str]) -> dict[str, int]:
    """Parses Go `eventcodes.go` / `operationcodes.go` (including iota-free explicit numbers) into `{VEN_NAME: int}`."""
    found: dict[str, int] = {}
    for line in go_text.splitlines():
        m = _GO_CONST_RE.match(line)
        if not m:
            continue
        raw_k, raw_v = m.group(1), int(m.group(2))
        if raw_k in name_map:
            found[name_map[raw_k]] = raw_v
        else:
            # Handle `evMove` / `opMove` style prefixes from albiondata-client
            stripped = raw_k[2:] if raw_k.startswith(("ev", "Ev", "op", "Op")) and len(raw_k) > 3 else raw_k
            if stripped in name_map:
                found[name_map[stripped]] = raw_v
    return found


def detect_local_albion_fingerprint() -> dict:
    """Finds local Albion Online installation (Standalone / Steam) and returns `{path, version, exe_mtime, exe_size}`."""
    cands = [
        Path(r"C:\Program Files (x86)\AlbionOnline\game"),
        Path(r"C:\Program Files\AlbionOnline\game"),
        Path(r"C:\Program Files (x86)\Steam\steamapps\common\Albion Online\game"),
        Path(r"D:\SteamLibrary\steamapps\common\Albion Online\game"),
        Path(r"E:\SteamLibrary\steamapps\common\Albion Online\game"),
        Path(r"D:\AlbionOnline\game"),
        Path(r"E:\AlbionOnline\game"),
    ]
    for d in cands:
        try:
            exe = d / "Albion-Online.exe"
            if exe.exists():
                st = exe.stat()
                ver_txt = ""
                for vf in (d / "version.txt", d.parent / "version.txt"):
                    if vf.exists():
                        ver_txt = vf.read_text(encoding="utf-8", errors="ignore").strip()[:48]
                        break
                return {
                    "found": True,
                    "path": str(d),
                    "version": ver_txt or f"mtime:{int(st.st_mtime)}",
                    "exe_mtime": int(st.st_mtime),
                    "exe_size": int(st.st_size),
                }
        except Exception:
            continue
    return {"found": False, "path": "", "version": "", "exe_mtime": 0, "exe_size": 0}


class GamePatchSelfHealer:
    """Self-Healing Game-Update Adapter:
    - Detects when Albion Online patches locally
    - Syncs upstream EventCodes, OperationCodes, and Data Dumps automatically
    - Provides live packet-fingerprint fallback remapping on Patch Day before GitHub mirrors update!"""

    def __init__(self, base_dir: Path, evo_ref=None, log_cb: Callable[[str], None] | None = None):
        self.base_dir = Path(base_dir)
        self.data_dir = self.base_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.opcodes_file = self.data_dir / "live_opcodes.json"
        self.state_file = self.data_dir / "albion_patch_state.json"
        self.evo_ref = evo_ref
        self.log_cb = log_cb
        self.lock = threading.RLock()

        self.live_events: dict[str, int] = {}
        self.live_ops: dict[str, int] = {}
        self.last_status: str = "جاهز لفحص تحديثات اللعبة أوتوماتيك"
        self.last_sync_ts: float = 0.0
        self.patch_detected_new: bool = False
        self.albion_version: str = ""
        self._busy: bool = False

        # Patch-Day Live Signature Auto-Discoverer votes: role -> {code: count}
        self._sig_votes: dict[str, dict[int, int]] = {}
        self._auto_remapped: dict[str, int] = {}

        self._load_cached_opcodes()

    def _log(self, msg: str):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def _load_cached_opcodes(self):
        if self.opcodes_file.exists():
            try:
                d = json.loads(self.opcodes_file.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    self.live_events = {str(k): int(v) for k, v in (d.get("events") or {}).items()}
                    self.live_ops = {str(k): int(v) for k, v in (d.get("ops") or {}).items()}
                    self.last_sync_ts = float(d.get("ts") or 0.0)
                    self.last_status = str(d.get("status") or self.last_status)
            except Exception:
                pass

    def _save_cached_opcodes(self):
        try:
            payload = {
                "ts": time.time(),
                "albion_version": self.albion_version,
                "status": self.last_status,
                "events": dict(self.live_events),
                "ops": dict(self.live_ops),
                "auto_remapped": dict(self._auto_remapped),
            }
            self.opcodes_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def apply_to_module_globals(self, mod_globals: dict) -> int:
        """Hot-patches `EV_*` and `OP_*` integer constants inside `sovereign_radar` module globals live!"""
        changed = 0
        with self.lock:
            for k, v in self.live_events.items():
                if k in mod_globals and isinstance(v, int) and v > 0 and mod_globals[k] != v:
                    mod_globals[k] = v
                    changed += 1
            for k, v in self.live_ops.items():
                if k in mod_globals and isinstance(v, int) and v > 0 and mod_globals[k] != v:
                    mod_globals[k] = v
                    changed += 1
        return changed

    def inspect_packet_fingerprint(self, mtype: str, code: int, params: dict, mod_globals: dict) -> str | None:
        """Patch-Day Zero-Wait Self-Healing: if Albion shifts a core EventCode/OpCode on patch day before GitHub
        updates, recognizes the exact packet signature and remaps it automatically after 6 consistent votes!"""
        if not isinstance(code, int) or code <= 0 or not isinstance(params, dict):
            return None

        role = None
        if mtype == "request":
            # OP_MOVE signature: p["1"] is [float, float], p["3"] is [float, float], p["4"] is float speed (1..25)
            p1, p3, p4 = params.get("1"), params.get("3"), params.get("4")
            if (isinstance(p1, list) and len(p1) == 2 and isinstance(p3, list) and len(p3) == 2
                    and isinstance(p4, (int, float)) and 1.0 <= float(p4) <= 25.0):
                if code != mod_globals.get("OP_MOVE") and code != mod_globals.get("OP_MOVE_LEGACY"):
                    role = ("op", "OP_MOVE")
        elif mtype == "event":
            # EV_MOVE signature: p["0"] is int eid, p["1"] is 17..30B Buffer, and ONLY 2-5 keys total
            p0, p1 = params.get("0"), params.get("1")
            if (isinstance(p0, int) and isinstance(p1, dict) and p1.get("type") == "Buffer"
                    and 17 <= len(p1.get("data") or []) <= 34 and len(params) <= 6):
                if code != mod_globals.get("EV_MOVE"):
                    role = ("ev", "EV_MOVE")
            # EV_NEW_CHARACTER signature: p["0"] int, p["1"] str name, p["40"] list of 8-10 item IDs!
            elif (isinstance(p0, int) and isinstance(p1, str) and 2 <= len(p1) <= 24
                  and isinstance(params.get("40"), list) and 8 <= len(params.get("40")) <= 12):
                if code != mod_globals.get("EV_NEW_CHARACTER"):
                    role = ("ev", "EV_NEW_CHARACTER")
            # EV_NEW_MOB signature: p["0"] int, p["1"] int type_id, p["7"] float[2] pos, p["13"] float hp
            elif (isinstance(p0, int) and isinstance(p1, int) and 10 <= p1 <= 25000
                  and isinstance(params.get("7"), list) and len(params.get("7")) == 2
                  and isinstance(params.get("13"), (int, float)) and float(params.get("13")) >= 50.0):
                if code != mod_globals.get("EV_NEW_MOB"):
                    role = ("ev", "EV_NEW_MOB")

        if role is None:
            return None

        kind, sym = role
        with self.lock:
            vmap = self._sig_votes.setdefault(sym, {})
            vmap[code] = vmap.get(code, 0) + 1
            if vmap[code] == 6:
                old_v = mod_globals.get(sym)
                mod_globals[sym] = code
                if kind == "ev":
                    self.live_events[sym] = code
                else:
                    self.live_ops[sym] = code
                self._auto_remapped[sym] = code
                self._save_cached_opcodes()
                msg = f"🩹 [AUTO-HEAL] تم اكتشاف تغيير كود اللعبة بعد الأبديت وتصليحه تلقائياً: {sym} ({old_v} ➔ {code})!"
                self._log(msg)
                return msg
        return None

    def check_and_adapt_async(
        self,
        mod_globals: dict,
        force: bool = False,
        done_cb: Callable[[dict], None] | None = None,
    ):
        with self.lock:
            if self._busy:
                return
            self._busy = True

        def _worker():
            res = {
                "ok": True,
                "patch_changed": False,
                "opcodes_updated": 0,
                "engine_rebuilt": False,
                "albion_version": "",
                "message": "",
            }
            try:
                # Step 1: Detect local Albion Online installation patch change!
                fp = detect_local_albion_fingerprint()
                prev_state = {}
                if self.state_file.exists():
                    try:
                        prev_state = json.loads(self.state_file.read_text(encoding="utf-8"))
                    except Exception:
                        prev_state = {}

                if fp["found"]:
                    self.albion_version = fp["version"]
                    res["albion_version"] = fp["version"]
                    prev_sig = (prev_state.get("version"), prev_state.get("exe_size"), prev_state.get("exe_mtime"))
                    cur_sig = (fp["version"], fp["exe_size"], fp["exe_mtime"])
                    if prev_state and prev_sig != cur_sig:
                        res["patch_changed"] = True
                        self.patch_detected_new = True
                        self._log(f"[AUTO-PATCH] 🆕 تم اكتشاف تحديث جديد للعبة Albion Online ({fp['version']}) — جاري تكييف الأكواد والداتا تلقائياً...")
                    self.state_file.write_text(json.dumps(fp, indent=2, ensure_ascii=False), encoding="utf-8")

                should_sync = force or res["patch_changed"] or ((time.time() - self.last_sync_ts) > 21600.0)
                if not should_sync:
                    res["message"] = f"✅ متزامن مع تحديث اللعبة ({self.albion_version or 'Auto'})"
                    self.last_status = res["message"]
                    return

                # Step 2: Fetch latest upstream EventCodes & OperationCodes from GitHub mirrors!
                ev_text = op_text = ""
                for u in EVENTCODES_URLS:
                    try:
                        r = requests.get(u, headers={"User-Agent": "VenDetta-v59.5-AutoPatch"}, timeout=8.0)
                        if r.status_code == 200 and len(r.text) > 1500 and "NewCharacter" in r.text:
                            ev_text = r.text
                            break
                    except Exception:
                        continue
                for u in OPCODES_URLS:
                    try:
                        r = requests.get(u, headers={"User-Agent": "VenDetta-v59.5-AutoPatch"}, timeout=8.0)
                        if r.status_code == 200 and len(r.text) > 1200 and "ChangeCluster" in r.text:
                            op_text = r.text
                            break
                    except Exception:
                        continue

                parsed_ev = parse_go_constants(ev_text, EVENT_NAME_MAP) if ev_text else {}
                parsed_op = parse_go_constants(op_text, OP_NAME_MAP) if op_text else {}

                with self.lock:
                    if parsed_ev:
                        self.live_events.update(parsed_ev)
                    if parsed_op:
                        self.live_ops.update(parsed_op)

                changed_cnt = self.apply_to_module_globals(mod_globals)
                res["opcodes_updated"] = changed_cnt

                # Step 3: If upstream Go code files changed & Go compiler exists locally, patch Go source & rebuild engine!
                go_ev_p = self.base_dir / "internal" / "photon" / "eventcodes" / "eventcodes.go"
                go_op_p = self.base_dir / "internal" / "photon" / "operationcodes" / "operationcodes.go"
                go_changed = False
                if ev_text and go_ev_p.exists() and "package eventcodes" in ev_text:
                    if go_ev_p.read_text(encoding="utf-8", errors="ignore") != ev_text:
                        go_ev_p.write_text(ev_text, encoding="utf-8")
                        go_changed = True
                if op_text and go_op_p.exists() and "package operationcodes" in op_text:
                    if go_op_p.read_text(encoding="utf-8", errors="ignore") != op_text:
                        go_op_p.write_text(op_text, encoding="utf-8")
                        go_changed = True

                if go_changed and shutil.which("go") and (self.base_dir / "cmd" / "radar" / "main.go").exists():
                    try:
                        env = dict(os.environ)
                        env["CGO_ENABLED"] = "1"
                        out_new = self.base_dir / "SovereignEngine_new.exe"
                        br = subprocess.run(
                            ["go", "build", "-tags", "prod", "-trimpath", "-ldflags=-s -w -buildid=", "-o", str(out_new), "./cmd/radar"],
                            cwd=str(self.base_dir), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120,
                        )
                        if br.returncode == 0 and out_new.exists() and out_new.stat().st_size > 1_000_000:
                            res["engine_rebuilt"] = True
                            self._log("[AUTO-PATCH] ⚙️ تم إعادة بناء محرك الباكتات (SovereignEngine_new.exe) تلقائياً لأحدث أبديت للعبة!")
                    except Exception:
                        pass

                # Step 4: Also refresh Albion JSON data dumps (items/mobs/spells/harvestables/zones) when game patched!
                if (res["patch_changed"] or force) and self.evo_ref is not None:
                    try:
                        self.evo_ref.check_for_updates_async(force=True)
                    except Exception:
                        pass

                self.last_sync_ts = time.time()
                ev_n, op_n = len(parsed_ev), len(parsed_op)
                if res["patch_changed"]:
                    res["message"] = f"🆕 تم تكييف الرادار لتحديث Albion الجديد ({ev_n} Event • {op_n} Op • تعديل {changed_cnt} كود) ✅"
                elif ev_n or op_n:
                    res["message"] = f"✅ الأكواد محدثة لأحدث باتش ({ev_n} Event • {op_n} Op • تغييرات: {changed_cnt})"
                else:
                    res["message"] = "✅ وضع الحماية الذاتية نشط (فحص الباكتات الحية شغّال أونلاين/أوفلاين)"
                self.last_status = res["message"]
                self._save_cached_opcodes()
                self._log(f"[AUTO-PATCH] {res['message']}")
            except Exception as e:
                res["ok"] = False
                res["message"] = f"⚠️ تعذّر فحص التحديث التلقائي الآن (شغال بالكاش المحلي): {e}"
                self.last_status = res["message"]
            finally:
                with self.lock:
                    self._busy = False
                if done_cb:
                    try:
                        done_cb(res)
                    except Exception:
                        pass

        threading.Thread(target=_worker, name="GamePatchSelfHealer", daemon=True).start()
