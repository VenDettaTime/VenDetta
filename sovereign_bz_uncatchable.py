"""
VenDetta v54.0 — Uncatchable Black Zone Manual Survival & Millions/Hr Intelligence (`sovereign_bz_uncatchable.py`)
Zero-Clicks, 100% Packet + Live Killboard Intelligence for Solo Manual Black Zone Gathering & Survival:
  1) Live Albion Europe Killboard Heat & Neighbor-Zone Gank Scanner (warns BEFORE gankers reach your map!)
  2) Zone DEFCON Meter (🟢 Quiet / 🟡 Active / 🔴 Hot Ganks — combines Killboard + Live KillFeed + Chests + Zergs)
  3) Trailing Scout / Stalker Detector (catches scouts shadowing you at 30-55m or repeatedly appearing)
  4) Fresh Trail / Depleted Footprint Tracker (shows where another player just gathered/fought <45s ago!)
  5) Zerg Blob Trajectory Tracker (computes live velocity vector & predicts if a Zerg is heading toward you!)
  6) Burned-Gate ('❌') & Pinch Analyzer (marks ganked/blocked gates & routes escape strictly to OPEN gates/Mists!)
  7) Pork Pie 30-Minute Food Timer (with 2-minute early warning so you NEVER go sudden overweight!)
  8) Zone Freshness & Millions/Hr Wealth Rating (tells you instantly when a BZ map is dry -> move for max Silver/hr!)
"""

import collections
import json
import math
import threading
import time
import urllib.request


EUROPE_KILLBOARD_URL = "https://gameinfo-ams.albiononline.com/api/gameinfo/events?limit=51&offset=0"
WEST_KILLBOARD_URL = "https://gameinfo.albiononline.com/api/gameinfo/events?limit=51&offset=0"
EAST_KILLBOARD_URL = "https://gameinfo-sgp.albiononline.com/api/gameinfo/events?limit=51&offset=0"


def _parse_iso_ts(iso_s: str) -> float:
    """Fast stdlib parser for Albion Killboard ISO timestamps like '2026-12-04T00:05:12.123456Z'."""
    if not iso_s:
        return 0.0
    try:
        from datetime import datetime, timezone
        s = str(iso_s).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        # Trim sub-microsecond 7-digit fractional seconds (.1234567 -> .123456)
        if "." in s:
            head, tail = s.split(".", 1)
            tz_i = tail.find("+")
            if tz_i < 0:
                tz_i = tail.find("-")
            if tz_i >= 0:
                frac, tzs = tail[:tz_i][:6], tail[tz_i:]
                s = f"{head}.{frac}{tzs}"
            else:
                s = f"{head}.{tail[:6]}+00:00"
        return datetime.fromisoformat(s).astimezone(timezone.utc).timestamp()
    except Exception:
        return 0.0


class UncatchableBZEngine:
    """Real-time Black Zone Uncatchable Manual Survival & Millions/Hr Wealth Engine."""

    def __init__(self):
        self.lock = threading.RLock()
        # 1) Killboard Heat State
        self._kb_last_poll_ts: float = 0.0
        self._kb_polling: bool = False
        self.kb_zone_kills: dict[str, list[dict]] = {}     # lower_zone_name -> recent kills
        self.kb_hot_killers: set[str] = set()              # lower killer names active nearby
        self.kb_hot_guilds: set[str] = set()               # lower killer guild names active nearby
        self.kb_last_error: str = ""
        self._kb_alerted_keys: dict[str, float] = {}

        # 2) Live In-Zone Heat (Kill Feed + Contested Chests)
        self.live_kill_events: collections.deque[float] = collections.deque(maxlen=30)
        self.live_chest_events: collections.deque[float] = collections.deque(maxlen=20)

        # 3) Fresh Footprints (other players depleting nodes or damaging mobs <45s ago)
        self.footprints: collections.deque[dict] = collections.deque(maxlen=36)

        # 4) Trailing Scout / Stalker Memory
        self._sight_history: dict[str, list[float]] = {}   # player_name_low -> sighting timestamps
        self._shadow_state: dict[str, dict] = {}           # player_name_low -> {since, last_ts, last_d}
        self._stalker_alert_ts: dict[str, float] = {}

        # 5) Zerg Blob Velocity Tracker
        self._prev_zergs: list[dict] = []                  # [{x, y, ts, vx, vy}]
        self._zerg_warn_ts: float = 0.0

        # 6) Pork Pie 30-Minute Food Timer
        self.pork_pie_until: float = 0.0
        self._pork_pie_warned_2m: bool = False
        self._pork_pie_warned_0m: bool = False

        # 7) Cached Summary Snapshot for UI & Radar
        self.last_summary: dict = {
            "defcon": 1,
            "defcon_label": "🟢 هادئ",
            "defcon_color": "#22C55E",
            "local_kb_kills": 0,
            "neighbor_hot_gates": {},
            "burned_gate_idxs": set(),
            "stalkers": set(),
            "freshness_pct": 100,
            "freshness_label": "🌿 طازة",
            "silver_per_hr": 0,
            "pork_pie_rem": 0.0,
        }

    def reset_zone(self):
        with self.lock:
            self.live_kill_events.clear()
            self.live_chest_events.clear()
            self.footprints.clear()
            self._prev_zergs.clear()
            self._shadow_state.clear()

    # ---------- PORK PIE 30-MIN FOOD TIMER ----------
    def start_pork_pie_timer(self, minutes: float = 30.0):
        with self.lock:
            self.pork_pie_until = time.time() + max(1.0, float(minutes)) * 60.0
            self._pork_pie_warned_2m = False
            self._pork_pie_warned_0m = False

    def stop_pork_pie_timer(self):
        with self.lock:
            self.pork_pie_until = 0.0
            self._pork_pie_warned_2m = False
            self._pork_pie_warned_0m = False

    def check_pork_pie_alerts(self, now: float | None = None) -> tuple[float, dict | None]:
        t = now if now is not None else time.time()
        with self.lock:
            if self.pork_pie_until <= 0.0:
                return (0.0, None)
            rem = self.pork_pie_until - t
            if rem <= 0.0:
                self.pork_pie_until = 0.0
                if not self._pork_pie_warned_0m:
                    self._pork_pie_warned_0m = True
                    return (0.0, {
                        "title": "🥧🚨 خلصت الـ Pork Pie! جدّدها فوراً عشان ما تبقاش Overweight!",
                        "detail": "انتبه! وزنك هيزيد فجأة لو نزلت من الماونت بدون Pork Pie!",
                        "color": "#DC2626", "freq": 960,
                        "voice": "Pork pie expired! Eat food now!",
                    })
                return (0.0, None)
            if rem <= 120.0 and not self._pork_pie_warned_2m:
                self._pork_pie_warned_2m = True
                return (rem, {
                    "title": f"🥧⚠️ الـ Pork Pie فاضلها {int(rem)} ثانية — جهّز واحدة جديدة!",
                    "detail": "جدّد الفود وأنت على الماونت قبل ما تخلص وتتعطل في البلاك زون!",
                    "color": "#F59E0B", "freq": 780,
                    "voice": "Pork pie ending in two minutes!",
                })
            return (rem, None)

    # ---------- FRESH FOOTPRINTS (OTHER PLAYERS <45s AGO) ----------
    def record_footprint(self, x: float, y: float, kind: str = "node", now: float | None = None):
        t = now if now is not None else time.time()
        with self.lock:
            for fp in self.footprints:
                if (t - fp["ts"]) <= 20.0 and math.hypot(fp["x"] - x, fp["y"] - y) <= 7.0:
                    fp["ts"] = t
                    return
            self.footprints.append({"x": float(x), "y": float(y), "kind": kind, "ts": t})

    def get_active_footprints(self, now: float | None = None) -> list[dict]:
        t = now if now is not None else time.time()
        with self.lock:
            return [dict(fp) for fp in self.footprints if (t - fp["ts"]) <= 45.0]

    def record_live_kill(self, now: float | None = None):
        with self.lock:
            self.live_kill_events.append(now if now is not None else time.time())

    def record_live_chest(self, now: float | None = None):
        with self.lock:
            self.live_chest_events.append(now if now is not None else time.time())

    # ---------- ZERG BLOB VELOCITY & TRAJECTORY ----------
    def update_zergs_with_velocity(self, raw_zergs: list[dict], now: float | None = None) -> list[dict]:
        t = now if now is not None else time.time()
        out: list[dict] = []
        with self.lock:
            prev = list(self._prev_zergs)
            for zg in raw_zergs:
                zx, zy = float(zg["x"]), float(zg["y"])
                vx, vy = 0.0, 0.0
                best_p = None
                best_d = 95.0
                for pz in prev:
                    dt = t - float(pz.get("ts", 0.0))
                    if 0.6 <= dt <= 25.0:
                        d = math.hypot(zx - float(pz["x"]), zy - float(pz["y"]))
                        if d < best_d:
                            best_d = d
                            best_p = (pz, dt)
                if best_p is not None:
                    pz, dt = best_p
                    vx = max(-14.0, min(14.0, (zx - float(pz["x"])) / dt))
                    vy = max(-14.0, min(14.0, (zy - float(pz["y"])) / dt))
                item = dict(zg, vx=vx, vy=vy, ts=t)
                out.append(item)
            self._prev_zergs = [dict(x) for x in out]
        return out

    # ---------- BACKGROUND ALBION KILLBOARD HEAT POLLING ----------
    def maybe_poll_killboard_async(self, server_tag: str, enabled: bool, eff_pvp: str):
        if (not enabled) or eff_pvp not in ("red", "black"):
            return
        now = time.time()
        with self.lock:
            if self._kb_polling or (now - self._kb_last_poll_ts) < 40.0:
                return
            self._kb_polling = True
            self._kb_last_poll_ts = now

        url = (
            EUROPE_KILLBOARD_URL if str(server_tag).upper() in ("EU", "EUROPE", "")
            else (EAST_KILLBOARD_URL if str(server_tag).upper() in ("EAST", "ASIA") else WEST_KILLBOARD_URL)
        )

        def _worker():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "VenDetta-BZ-Intel/54.0"})
                with urllib.request.urlopen(req, timeout=5.5) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                events = json.loads(raw)
                if not isinstance(events, list):
                    return
                t_now = time.time()
                by_zone: dict[str, list[dict]] = {}
                for ev in events:
                    if not isinstance(ev, dict):
                        continue
                    k_ts = _parse_iso_ts(ev.get("TimeStamp", ""))
                    if k_ts > 0 and (t_now - k_ts) > 780.0:  # Keep last 13 minutes of kills!
                        continue
                    loc = str(ev.get("KillArea") or ev.get("Location") or "").strip()
                    killer = ev.get("Killer") or {}
                    victim = ev.get("Victim") or {}
                    k_name = str(killer.get("Name") or "").strip()
                    k_guild = str(killer.get("GuildName") or "").strip()
                    k_ally = str(killer.get("AllianceName") or "").strip()
                    v_name = str(victim.get("Name") or "").strip()
                    # Extract zone name if present in Location/ClusterName
                    z_cl = str(ev.get("ClusterName") or ev.get("ZoneName") or loc).strip()
                    if not z_cl:
                        continue
                    by_zone.setdefault(z_cl.lower(), []).append({
                        "ts": k_ts or t_now,
                        "killer": k_name,
                        "guild": k_guild,
                        "alliance": k_ally,
                        "victim": v_name,
                        "group": int(ev.get("groupMemberCount") or 1),
                    })
                with self.lock:
                    self.kb_zone_kills = by_zone
                    self.kb_last_error = ""
            except Exception as exc:
                with self.lock:
                    self.kb_last_error = str(exc)[:80]
            finally:
                with self.lock:
                    self._kb_polling = False

        threading.Thread(target=_worker, name="BZKillboardHeat", daemon=True).start()

    # ---------- STALKER / TRAILING SCOUT DETECTOR ----------
    def update_stalkers(
        self, lp_x: float, lp_y: float, players_snap: list[dict], eff_pvp: str, now: float | None = None
    ) -> tuple[set[str], list[dict]]:
        t = now if now is not None else time.time()
        alerts: list[dict] = []
        active_stalkers: set[str] = set()
        if eff_pvp not in ("red", "black"):
            return (active_stalkers, alerts)

        with self.lock:
            seen_now = set()
            for pl in players_snap:
                v = pl.get("verdict", "neutral")
                if v not in ("ganker", "scout"):
                    continue
                # v59.3 CRITICAL FIX: NEVER fire fake `46m` Stalker warnings on encrypted players whose coordinates aren't decoded yet!
                if not pl.get("has_pos", False):
                    continue
                nm = str(pl.get("name") or "").strip()
                if not nm:
                    continue
                nl = nm.lower()
                seen_now.add(nl)
                d = math.hypot(float(pl["x"]) - lp_x, float(pl["y"]) - lp_y)

                # Track distinct sightings (>= 12s apart) over last 150s
                hist = [ts_h for ts_h in self._sight_history.get(nl, []) if (t - ts_h) <= 150.0]
                if (not hist) or (t - hist[-1]) >= 12.0:
                    hist.append(t)
                self._sight_history[nl] = hist

                # Track continuous shadowing in 22..56m band
                sh = self._shadow_state.get(nl)
                if 20.0 <= d <= 58.0:
                    if sh is None or (t - sh["last_ts"]) > 7.0:
                        sh = {"since": t, "last_ts": t, "last_d": d}
                    else:
                        sh["last_ts"] = t
                        sh["last_d"] = d
                    self._shadow_state[nl] = sh
                else:
                    self._shadow_state.pop(nl, None)
                    sh = None

                shadow_dur = (t - sh["since"]) if sh is not None else 0.0
                is_stalker = (len(hist) >= 2) or (shadow_dur >= 5.5)
                if is_stalker:
                    active_stalkers.add(nl)
                    if (t - self._stalker_alert_ts.get(nl, 0.0)) >= 14.0:
                        self._stalker_alert_ts[nl] = t
                        reason = f"ظهر {len(hist)} مرات" if len(hist) >= 2 else f"ماشي وراك {int(shadow_dur)}s"
                        alerts.append({
                            "kind": "stalker",
                            "title": f"🔭🚨 كشّاف بيتتبّعك (Stalker!): {nm[:14]} ({int(d)}m • {reason})!",
                            "detail": "بيدي مكانك لصحابه على ديسكورد — غيّر اتجاهك وادخل أقرب Mist أو بوابة مفتوحة فوراً!",
                            "color": "#EA580C", "freq": 1020,
                            "voice": f"Warning! Stalker {nm[:10]} shadowing you! Change direction!",
                        })

            # Prune old shadow entries not seen recently
            for k_s in list(self._shadow_state.keys()):
                if k_s not in seen_now and (t - self._shadow_state[k_s]["last_ts"]) > 7.5:
                    self._shadow_state.pop(k_s, None)

        return (active_stalkers, alerts)

    # ---------- BURNED-GATE & PINCH ANALYZER ----------
    def evaluate_burned_gates(
        self,
        lp_x: float,
        lp_y: float,
        zone_exits: list[dict],
        players_snap: list[dict],
        ghosts_snap: list[dict],
        zergs_snap: list[dict],
        zone_lookup_fn,
        now: float | None = None,
    ) -> tuple[set[int], dict[int, str]]:
        """Returns `(burned_gate_indices, gate_warnings_map)` so burned gates show a red ❌
        and Escape Arrows strictly avoid ganked/pinched exits!"""
        t = now if now is not None else time.time()
        burned: set[int] = set()
        gate_warns: dict[int, str] = {}
        if not zone_exits:
            return (burned, gate_warns)

        threats_xy: list[tuple[float, float]] = []
        for pl in players_snap:
            if pl.get("verdict") in ("ganker", "scout") and pl.get("has_pos", False):
                threats_xy.append((float(pl["x"]), float(pl["y"])))
        for gh in ghosts_snap:
            if gh.get("until", 0.0) > t:
                threats_xy.append((float(gh["x"]), float(gh["y"])))
        for zg in zergs_snap:
            if (t - float(zg.get("ts", 0.0))) <= 15.0:
                threats_xy.append((float(zg["x"]), float(zg["y"])))

        with self.lock:
            kb_map = dict(self.kb_zone_kills)

        for idx, ex in enumerate(zone_exits):
            ex_x, ex_y = float(ex["x"]), float(ex["y"])
            # 1) Direct threat sitting near the gate (<= 52m) OR blocking our direct vector toward the gate!
            dx_g, dy_g = ex_x - lp_x, ex_y - lp_y
            dg = max(1.0, math.hypot(dx_g, dy_g))
            ux_g, uy_g = dx_g / dg, dy_g / dg
            is_b = False
            for tx, ty in threats_xy:
                if math.hypot(tx - ex_x, ty - ex_y) <= 52.0:
                    is_b = True
                    gate_warns[idx] = "كمين بوابة!"
                    break
                # Check if threat sits directly between us and the gate within 26m corridor
                dt_me = math.hypot(tx - lp_x, ty - lp_y)
                if dt_me < dg and dt_me <= 65.0:
                    proj = (tx - lp_x) * ux_g + (ty - lp_y) * uy_g
                    if proj > 5.0:
                        perp = abs((tx - lp_x) * (-uy_g) + (ty - lp_y) * ux_g)
                        if perp <= 24.0:
                            is_b = True
                            gate_warns[idx] = "طريق مسدود!"
                            break
            # 2) Check Killboard kills in the connected neighbor zone behind this gate!
            tgt_id = str(ex.get("target") or "").split("@")[0].strip()
            if tgt_id and zone_lookup_fn is not None:
                nz_info = zone_lookup_fn(tgt_id) or {}
                nz_name = str(nz_info.get("name") or "").strip()
                if nz_name and nz_name.lower() in kb_map:
                    nkills = kb_map[nz_name.lower()]
                    if len(nkills) >= 1:
                        is_b = True
                        g_nm = nkills[0].get("guild") or nkills[0].get("killer") or "Gankers"
                        gate_warns[idx] = f"قتل في {nz_name[:12]} ({g_nm[:10]})"
            if is_b:
                burned.add(idx)

        return (burned, gate_warns)

    # ---------- FULL TICK ANALYZER ----------
    def analyze_tick(
        self,
        lp_x: float,
        lp_y: float,
        zone_name: str,
        eff_pvp: str,
        zone_exits: list[dict],
        players_snap: list[dict],
        ghosts_snap: list[dict],
        zergs_snap: list[dict],
        full_nodes_cnt: int,
        depleted_nodes_cnt: int,
        session_silver: int,
        session_start_ts: float,
        zone_lookup_fn,
        cfg: dict,
        now: float | None = None,
    ) -> tuple[dict, list[dict]]:
        t = now if now is not None else time.time()
        alerts: list[dict] = []

        # 1) Stalker check
        stalkers, st_alerts = self.update_stalkers(lp_x, lp_y, players_snap, eff_pvp, now=t)
        if cfg.get("bz_stalker_alert", True):
            alerts.extend(st_alerts)

        # 2) Pork Pie Food Timer check
        pie_rem, pie_alert = self.check_pork_pie_alerts(now=t)
        if pie_alert:
            alerts.append(pie_alert)

        # 3) Burned Gates & Neighbor Killboard Heat
        burned_idxs, gate_warns = self.evaluate_burned_gates(
            lp_x, lp_y, zone_exits, players_snap, ghosts_snap, zergs_snap, zone_lookup_fn, now=t
        )

        # 4) Current-Zone Killboard Heat + DEFCON Level
        z_low = str(zone_name or "").strip().lower()
        with self.lock:
            local_kb = list(self.kb_zone_kills.get(z_low, [])) if z_low else []
            recent_live_kills = sum(1 for ts_k in self.live_kill_events if (t - ts_k) <= 300.0)
            recent_chests = sum(1 for ts_c in self.live_chest_events if (t - ts_c) <= 180.0)
            # Update hot killer names from current & neighbor zones
            hot_k, hot_g = set(), set()
            for ev_k in local_kb:
                if ev_k.get("killer"):
                    hot_k.add(ev_k["killer"].lower())
                if ev_k.get("guild"):
                    hot_g.add(ev_k["guild"].lower())
            self.kb_hot_killers = hot_k
            self.kb_hot_guilds = hot_g

            # Alert once if Killboard reports fresh kill(s) in current BZ zone!
            if local_kb and eff_pvp in ("red", "black") and cfg.get("bz_killboard_heat", True):
                kb_k = f"local:{z_low}"
                if (t - self._kb_alerted_keys.get(kb_k, 0.0)) >= 90.0:
                    self._kb_alerted_keys[kb_k] = t
                    g_top = local_kb[0].get("guild") or local_kb[0].get("killer") or "Gankers"
                    alerts.append({
                        "kind": "kb_hot_zone",
                        "title": f"🔥 Killboard: {len(local_kb)} قتلة حديثة في {zone_name} ({g_top[:14]})!",
                        "detail": "الماب ساخن وفيه جانكرز نشطين دلوقتي — خليك حذر أو انقل لماب أهدى!",
                        "color": "#DC2626", "freq": 880,
                        "voice": f"Warning! Recent kills reported in {zone_name}!",
                    })

        # 5) Zerg Trajectory Heading-Toward-You Warning!
        if eff_pvp in ("red", "black") and zergs_snap:
            for zg in zergs_snap:
                vx_z, vy_z = float(zg.get("vx", 0.0)), float(zg.get("vy", 0.0))
                spd_z = math.hypot(vx_z, vy_z)
                dz_me = math.hypot(lp_x - float(zg["x"]), lp_y - float(zg["y"]))
                if spd_z >= 2.0 and 45.0 <= dz_me <= 260.0:
                    closing_z = ((lp_x - float(zg["x"])) * vx_z + (lp_y - float(zg["y"])) * vy_z) / max(1.0, dz_me)
                    if closing_z >= 2.2:
                        with self.lock:
                            can_zw = (t - self._zerg_warn_ts) >= 15.0
                            if can_zw:
                                self._zerg_warn_ts = t
                        if can_zw:
                            eta_s = int(dz_me / max(1.0, closing_z))
                            alerts.append({
                                "kind": "zerg_incoming",
                                "title": f"🔴➡️ Zerg Blob بيتحرك ناحيتك مباشرة! ({int(dz_me)}m • وصول ~{eta_s}s)",
                                "detail": "اتبع السهم الأخضر لبعيد عن مسار الزيرج قبل ما يوصلك!",
                                "color": "#B91C1C", "freq": 940,
                                "voice": f"Zerg blob moving toward you, {eta_s} seconds!",
                            })
                        break

        # 6) Compute Zone DEFCON (1=Quiet, 2=Active, 3=Hot!)
        live_hostiles = sum(1 for pl in players_snap if pl.get("verdict") in ("ganker", "scout")) + len(ghosts_snap)
        heat_score = len(local_kb) * 2 + recent_live_kills * 2 + recent_chests + len(zergs_snap) * 2 + live_hostiles * 3
        if heat_score >= 4 or live_hostiles >= 1 or len(local_kb) >= 2:
            defcon, d_lbl, d_col = 3, "🔴 ساخن", "#EF4444"
        elif heat_score >= 1 or bool(gate_warns):
            defcon, d_lbl, d_col = 2, "🟡 حذر", "#F59E0B"
        else:
            defcon, d_lbl, d_col = 1, "🟢 هادئ", "#22C55E"

        # 7) Zone Freshness & Millions/Hr Wealth Rate
        tot_n = full_nodes_cnt + depleted_nodes_cnt
        fresh_pct = int(round(100.0 * full_nodes_cnt / tot_n)) if tot_n >= 4 else 100
        if tot_n < 4:
            f_lbl = "🌿 بكر"
        elif fresh_pct >= 72:
            f_lbl = f"💎 طازة {fresh_pct}%"
        elif fresh_pct >= 45:
            f_lbl = f"🟡 متوسط {fresh_pct}%"
        else:
            f_lbl = f"⚠️ ممسوح {fresh_pct}%"

        elapsed_hr = max(0.05, (t - float(session_start_ts or t)) / 3600.0)
        silver_per_hr = int(session_silver / elapsed_hr) if session_silver > 0 else 0

        summary = {
            "defcon": defcon,
            "defcon_label": d_lbl,
            "defcon_color": d_col,
            "local_kb_kills": len(local_kb),
            "neighbor_hot_gates": gate_warns,
            "burned_gate_idxs": burned_idxs,
            "stalkers": stalkers,
            "freshness_pct": fresh_pct,
            "freshness_label": f_lbl,
            "silver_per_hr": silver_per_hr,
            "pork_pie_rem": pie_rem,
        }
        with self.lock:
            self.last_summary = summary
        return (summary, alerts)
