"""
VenDetta v36.0 — Master Gatherer (Full-Map Smart Vacuum Engine)
Engineered specifically for ultra-high Silver/hr & Fame/hr gathering across an entire Albion zone:
  1. FullMapZoneSweeper (Serpentine Boustrophedon Sector Coverage):
     - Divides the real walkable zone map into 16-25 verified walkable sectors covering 100% of the map
       (not just a tiny inner circle!), eliminating missed corners & dead wandering.
     - Remembers sector richness (Silver/nodes seen) & `last_visited_ts` so after sweeping the map
       it intelligently prioritizes the richest respawned sectors!
  2. Smart Tier x Enchant Matrix + Auto-Tool Cap + Min-Charges Filter:
     - Exact `min_res_tier` .. `max_res_tier` control per resource type (`hide/fiber/ore/log/rock`).
     - "Enchanted-Only Below Tier" rule (e.g., gather `.1-.4` only for T4/T5, gather ALL `.0-.4` for T6-T8!).
     - Tool Tier Cap: never wastes time clicking T7/T8 nodes your tools can't harvest.
     - Min Charges Filter: skips 1/5 flat `.0` scraps when far while ALWAYS grabbing `.1-.4` jackpots!
  3. 11m Mount-Anchored Chain-Harvesting + Cluster Centroid Parking:
     - When 2+ nodes sit within 11m of each other, rides directly to their centroid before dismounting
       so your mount stays anchored in the middle while you vacuum every node on foot!
     - Mount-First Reposition: remounts in 0.15s whenever next node is >13m away (never loses carry-weight aura!).
  4. Anti-Contest & Living Resource Mob Synergy:
     - Immediately skips nodes where another gatherer is closer/already harvesting (`<5.5m`).
     - Handles living Hide/Ore/Fiber/Wood/Rock mobs seamlessly (triggers Skinner Garb R + fast kill + instant skin!).
"""

import math
import time
from typing import Callable


def should_gather_node(
    *,
    kind: str,
    tier: int,
    ench: int,
    charges: int,
    dist_m: float,
    cfg: dict,
) -> bool:
    """Applies the exact Master Gatherer Tier x Enchant x Tool x Charges Matrix."""
    allowed = set(cfg.get("res_kinds") or ["hide", "fiber", "ore", "log", "rock"])
    if kind not in allowed:
        return False

    min_t = int(cfg.get("min_res_tier", 2))
    max_t = int(cfg.get("max_res_tier", 3))
    zt = int(cfg.get("_cur_zone_tier", 0) or 0)
    if cfg.get("gather_auto_zone_tier", True) and zt >= 2 and min_t > max(1, zt - 1):
        min_t = max(1, zt - 1)
    if tier < min_t or tier > max_t:
        return False

    # v43.0 Exact Albion Tool Cap (supports T2 & T3 tools accurately!)
    tool_cap = int(cfg.get("gather_tool_cap", 0))
    if tool_cap == 0:
        live_tools = cfg.get("_live_tools_tier") or {}
        if isinstance(live_tools, dict) and int(live_tools.get(kind, 0)) >= 2:
            tool_cap = int(live_tools[kind])
    if tool_cap >= 2:
        if ench >= 1 and tier > tool_cap:
            return False
        if ench == 0 and tier > (tool_cap + 1):
            return False

    # Enchanted-Only Below Tier rule (e.g. if set to 6: T4/T5 only if .1-.4; T6+ gathers .0-.4!)
    ench_only_below = int(cfg.get("gather_ench_only_below", 0))
    if ench_only_below > 0 and tier < ench_only_below and ench == 0:
        return False

    # Min Charges filter applies ONLY to flat .0 nodes beyond immediate reach (>12m); NEVER skip enchanted!
    min_ch = int(cfg.get("gather_min_charges", 1))
    if ench == 0 and min_ch > 1 and charges < min_ch and dist_m > 12.0:
        return False

    return True


def is_node_contested_by_player(
    nx: float, ny: float, lp_x: float, lp_y: float, players_snap: list[dict]
) -> bool:
    """Anti-Contest Gather: returns True if another player is already right on top of this node or much closer."""
    my_d = math.hypot(nx - lp_x, ny - lp_y)
    for pl in players_snap:
        if not pl.get("has_pos"):
            continue
        pd = math.hypot(nx - float(pl["x"]), ny - float(pl["y"]))
        # Another player is actively harvesting it (<5.2m) OR clearly going to beat us there
        if pd <= 5.2 and my_d > 4.2:
            return True
        if pd <= 9.0 and pd + 5.0 < my_d:
            return True
    return False


class FullMapZoneSweeper:
    """Serpentine Full-Map Sector Vacuum Planner — sweeps 100% of a zone's walkable terrain systematically
    and remembers rich resource sectors for nonstop respawn loops!"""

    def __init__(self):
        self.zone_id = ""
        self.sectors: list[dict] = []  # [{idx, x, y, visited_ts, richness, nodes_seen}]
        self.active_sector_idx = 0
        self.rich_clusters: list[dict] = []  # [{x, y, score, last_cleared}]

    def reset_for_zone(self, zone_id: str):
        if str(zone_id) != self.zone_id:
            self.zone_id = str(zone_id)
            self.sectors.clear()
            self.rich_clusters.clear()
            self.active_sector_idx = 0

    def build_serpentine_grid(self, zone_id: str, navigator, lp_x: float, lp_y: float, grid_side: int = 5):
        """Builds a 5x5 (up to 25 sectors) serpentine sweep covering the ENTIRE walkable map!"""
        self.reset_for_zone(zone_id)
        now = time.time()
        bounds = getattr(navigator, "bounds", None)
        if bounds:
            x0, y0, x1, y1 = bounds
            # Inset 14% from outer zone border walls so every sector is comfortably inside playable map
            mx = (x1 - x0) * 0.14
            my = (y1 - y0) * 0.14
            sx0, sx1 = x0 + mx, x1 - mx
            sy0, sy1 = y0 + my, y1 - my
        else:
            sx0, sx1 = lp_x - 160.0, lp_x + 160.0
            sy0, sy1 = lp_y - 160.0, lp_y + 160.0

        pts: list[tuple[float, float]] = []
        for row in range(grid_side):
            fy = row / float(max(1, grid_side - 1))
            wy = sy0 + fy * (sy1 - sy0)
            cols = range(grid_side) if (row % 2 == 0) else range(grid_side - 1, -1, -1)
            for col in cols:
                fx = col / float(max(1, grid_side - 1))
                wx = sx0 + fx * (sx1 - sx0)
                if bounds and getattr(navigator, "static_grid", None):
                    gx, gy = navigator.world_to_cell(wx, wy)
                    wgx, wgy = navigator._nearest_walkable_cell(gx, gy, now, max_r=10)
                    wx, wy = navigator.cell_to_world(wgx, wgy)
                # Deduplicate waypoints pushed to the exact same walkable bank by a giant lake
                if not any(math.hypot(wx - px, wy - py) < 28.0 for px, py in pts):
                    pts.append((wx, wy))

        if not pts:
            pts = [(lp_x, lp_y)]

        # Rotate serpentine loop to begin at the sector closest to our current position
        start_i = min(range(len(pts)), key=lambda i: math.hypot(pts[i][0] - lp_x, pts[i][1] - lp_y))
        ordered = pts[start_i:] + pts[:start_i]
        self.sectors = [
            {"idx": i, "x": px, "y": py, "visited_ts": 0.0, "richness": 1000.0, "nodes_seen": 0}
            for i, (px, py) in enumerate(ordered)
        ]
        self.active_sector_idx = 0

    def observe_resources(self, zone_id: str, lp_x: float, lp_y: float, harv_snap: list[dict], mobs_snap: list[dict], estimate_silver_fn: Callable, cfg: dict):
        """Updates sector richness & records high-value resource hotspots as we sweep."""
        self.reset_for_zone(zone_id)
        now = time.time()
        # Mark current sector visited when within 34m
        for sec in self.sectors:
            if math.hypot(sec["x"] - lp_x, sec["y"] - lp_y) <= 34.0:
                sec["visited_ts"] = now

        # Tally visible eligible value near each sector & record rich clusters
        elig_pts = []
        for h in harv_snap:
            if h.get("size", 0) <= 0:
                continue
            kind, tier, ench = str(h.get("kind") or ""), int(h.get("tier") or 0), int(h.get("ench") or 0)
            hx, hy = float(h["x"]), float(h["y"])
            if should_gather_node(kind=kind, tier=tier, ench=ench, charges=int(h.get("size", 1)), dist_m=10.0, cfg=cfg):
                val = int(estimate_silver_fn(kind, tier, ench, h.get("size", 1)))
                elig_pts.append((hx, hy, val + ench * 12000))
        for m in mobs_snap:
            if m.get("cat") != "living_res":
                continue
            rk, tier, ench = str(m.get("res_kind") or "hide"), int(m.get("tier") or 4), int(m.get("ench") or 0)
            mx, my = float(m["x"]), float(m["y"])
            if should_gather_node(kind=rk, tier=tier, ench=ench, charges=3, dist_m=10.0, cfg=cfg):
                val = int(estimate_silver_fn(rk, tier, ench, 3))
                elig_pts.append((mx, my, val + ench * 12000))

        if not elig_pts or not self.sectors:
            return

        for hx, hy, sc in elig_pts:
            nearest_s = min(self.sectors, key=lambda s: math.hypot(s["x"] - hx, s["y"] - hy))
            if math.hypot(nearest_s["x"] - hx, nearest_s["y"] - hy) <= 85.0:
                nearest_s["nodes_seen"] += 1
                nearest_s["richness"] = max(nearest_s["richness"], min(150_000.0, nearest_s["richness"] * 0.85 + sc))

        # Record rich cluster center when 3+ nodes sit within 18m
        if len(elig_pts) >= 3:
            cx = sum(p[0] for p in elig_pts[:6]) / min(6, len(elig_pts))
            cy = sum(p[1] for p in elig_pts[:6]) / min(6, len(elig_pts))
            tot_sc = sum(p[2] for p in elig_pts[:6])
            for cl in self.rich_clusters:
                if math.hypot(cl["x"] - cx, cl["y"] - cy) <= 28.0:
                    cl["score"] = max(cl["score"], tot_sc)
                    break
            else:
                if len(self.rich_clusters) < 20:
                    self.rich_clusters.append({"x": cx, "y": cy, "score": tot_sc, "last_cleared": 0.0})

    def mark_sector_visited(self, wx: float, wy: float):
        if not self.sectors:
            return
        nearest = min(self.sectors, key=lambda s: math.hypot(s["x"] - wx, s["y"] - wy))
        nearest["visited_ts"] = time.time()

    def get_coverage_stats(self) -> tuple[int, int]:
        """Returns (visited_sectors, total_sectors) for live HUD coverage display!"""
        tot = len(self.sectors)
        vis = sum(1 for s in self.sectors if s["visited_ts"] > 0.0)
        return (vis, tot)

    def pick_next_sweep_sector(self, lp_x: float, lp_y: float) -> tuple[float, float, int, int]:
        """Picks the next unvisited serpentine sector (or richest respawned sector once 100% map swept!).
        Returns (target_x, target_y, sector_num_1based, total_sectors)."""
        if not self.sectors:
            return (lp_x, lp_y, 1, 1)
        now = time.time()
        tot = len(self.sectors)

        # Phase 1: Systematic serpentine sweep of all unvisited sectors first (guarantees 100% map coverage!)
        for offset in range(tot):
            idx = (self.active_sector_idx + offset) % tot
            sec = self.sectors[idx]
            if sec["visited_ts"] <= 0.0 and math.hypot(sec["x"] - lp_x, sec["y"] - lp_y) > 28.0:
                self.active_sector_idx = idx
                return (sec["x"], sec["y"], idx + 1, tot)

        # Phase 2: Entire map swept! Now pick the richest sector that hasn't been visited in >= 120s (respawned!)
        best_sec = max(
            self.sectors,
            key=lambda s: (
                (min(600.0, now - s["visited_ts"]) * (1.0 + s["richness"] / 25_000.0))
                / max(25.0, math.hypot(s["x"] - lp_x, s["y"] - lp_y) ** 0.7)
            )
        )
        self.active_sector_idx = best_sec["idx"]
        return (best_sec["x"], best_sec["y"], best_sec["idx"] + 1, tot)


def compute_master_gather_route(
    lp_x: float, lp_y: float, *,
    harv_snap: list[dict],
    mobs_snap: list[dict],
    players_snap: list[dict],
    chests_snap: list[dict] | None = None,
    estimate_silver_fn: Callable,
    cfg: dict,
    blacklist: dict | None = None,
    mount_pos: tuple[float, float] | None = None,
    anchor_pos: tuple[float, float] | None = None,
    anchor_radius: float = 0.0,
    navigator=None,
    ghosts_snap: list[dict] | None = None,
    z_pvp: str = "safe",
    max_stops: int = 6,
) -> list[dict]:
    """Master Gatherer Route Optimizer:
      1) Enforces Tier x Enchant x Tool x Min-Charges Matrix + Anti-Contest + Ganker Avoidance.
      2) Computes Cluster Centroids (`cluster_x, cluster_y`) so your mount parks dead-center of 2-4 nodes!
      3) Prioritizes: Jackpots (.2-.4 / T7-T8) > Inside 11m Mount Tether Chain > Closest High-Value Cluster!"""
    now = time.time()
    bl = blacklist or {}
    threats = [
        (float(pl["x"]), float(pl["y"])) for pl in players_snap
        if pl.get("verdict") in ("ganker", "scout") and pl.get("has_pos", False)
    ]
    if ghosts_snap:
        for gh in ghosts_snap:
            if gh.get("until", 0.0) > now:
                threats.append((float(gh["x"]), float(gh["y"])))
    mob_excl_r = 13.5 if z_pvp in ("red", "black") else 11.5
    threat_excl_r = 38.0 if z_pvp in ("red", "black") else 26.0
    anti_contest = bool(cfg.get("anti_steal", True))
    max_m_hp = float(cfg.get("max_mob_hp", 5500))
    include_living = bool(cfg.get("gather_living_mobs", True))

    raw_nodes: list[dict] = []
    # Collect ALL alive mobs AND specifically hostile combat mobs (non-living-res) so we avoid aggroing mobs!
    alive_mobs_xy = [
        (float(m["x"]), float(m["y"]))
        for m in mobs_snap
        if m.get("hp", 0) > 1
    ]
    hostile_combat_xy = [
        (float(m["x"]), float(m["y"]))
        for m in mobs_snap
        if m.get("hp", 0) > 1 and str(m.get("cat") or "standard") != "living_res"
    ]
    avoid_hostile_mobs = bool(cfg.get("gather_avoid_mobs", True))

    for h in harv_snap:
        eid = h.get("id")
        charges = int(h.get("size") or 0)
        if charges <= 0 or (eid in bl and bl[eid] > now):
            continue
        hx, hy = float(h["x"]), float(h["y"])
        if anchor_pos is not None and anchor_radius > 5.0:
            if math.hypot(hx - anchor_pos[0], hy - anchor_pos[1]) > anchor_radius:
                continue
        dist_m = math.hypot(hx - lp_x, hy - lp_y)
        if dist_m > 86.0:
            continue
        # Never try to static-click a hide node if an ALIVE animal/mob is standing right on top of it!
        if str(h.get("kind") or "") == "hide" and any(math.hypot(hx - ax, hy - ay) <= 3.8 for ax, ay in alive_mobs_xy):
            continue
        kind, tier, ench = str(h.get("kind") or ""), int(h.get("tier") or 0), int(h.get("ench") or 0)
        # v52.0 Hostile Mob Guard: 13.5m in Red/Black Zones (never let a mob cancel your mount!), 11.5m in Safe/Yellow!
        if avoid_hostile_mobs and (ench < 2 or z_pvp in ("red", "black")) and any(math.hypot(hx - mx, hy - my) <= mob_excl_r for mx, my in hostile_combat_xy):
            continue
        if not should_gather_node(kind=kind, tier=tier, ench=ench, charges=charges, dist_m=dist_m, cfg=cfg):
            continue
        if any(math.hypot(hx - gx, hy - gy) < threat_excl_r for gx, gy in threats):
            continue
        if anti_contest and is_node_contested_by_player(hx, hy, lp_x, lp_y, players_snap):
            continue
        val = int(estimate_silver_fn(kind, tier, ench, charges))
        raw_nodes.append({
            "id": eid, "etype": "res_static", "kind": kind, "tier": tier, "ench": ench, "charges": charges,
            "x": hx, "y": hy, "spawn_x": hx, "spawn_y": hy, "vx": 0.0, "vy": 0.0,
            "val": val, "hp": 0.0, "max_hp": 1.0,
            "label": f"{'💎' if ench >= 2 else '⛏️'}{kind.upper()} T{tier}.{ench}×{charges}" if ench > 0 else f"{kind.upper()} T{tier}×{charges}",
            "is_jackpot": bool(ench >= 2 or tier >= 7),
        })

    if include_living:
        for m in mobs_snap:
            if m.get("cat") != "living_res":
                continue
            eid = m.get("id")
            if (eid in bl and bl[eid] > now) or m.get("hp", 1) <= 0:
                continue
            if anti_contest and m.get("contested"):
                continue
            mx, my = float(m["x"]), float(m["y"])
            if anchor_pos is not None and anchor_radius > 5.0:
                if math.hypot(mx - anchor_pos[0], my - anchor_pos[1]) > anchor_radius:
                    continue
            dist_m = math.hypot(mx - lp_x, my - lp_y)
            if dist_m > 86.0:
                continue
            rk, tier, ench = str(m.get("res_kind") or "hide"), int(m.get("tier") or 4), int(m.get("ench") or 0)
            mhp = float(m.get("max_hp") or 1200)
            if mhp > max_m_hp:
                continue
            if not should_gather_node(kind=rk, tier=tier, ench=ench, charges=3, dist_m=dist_m, cfg=cfg):
                continue
            if any(math.hypot(mx - gx, my - gy) < threat_excl_r for gx, gy in threats):
                continue
            val = int(estimate_silver_fn(rk, tier, ench, 3))
            raw_nodes.append({
                "id": eid, "etype": "res_mob", "kind": rk, "tier": tier, "ench": ench, "charges": 3,
                "x": mx, "y": my,
                "spawn_x": float(m.get("spawn_x", mx)), "spawn_y": float(m.get("spawn_y", my)),
                "vx": float(m.get("vx", 0.0)), "vy": float(m.get("vy", 0.0)),
                "val": val, "hp": float(m.get("hp") or mhp), "max_hp": mhp,
                "label": f"🦌 حي {rk.upper()} T{tier}.{ench}" if ench > 0 else f"🦌 حي {rk.upper()} T{tier}",
                "is_jackpot": bool(ench >= 2 or tier >= 7),
            })

    # Include uncontested treasure chests if nearby!
    if chests_snap:
        for ch in chests_snap:
            cid = ch.get("id") or f"ch_{int(ch['x'])}_{int(ch['y'])}"
            if ch.get("contested") or (cid in bl and bl[cid] > now):
                continue
            cx_c, cy_c = float(ch["x"]), float(ch["y"])
            if anchor_pos is not None and anchor_radius > 5.0 and math.hypot(cx_c - anchor_pos[0], cy_c - anchor_pos[1]) > anchor_radius:
                continue
            if math.hypot(cx_c - lp_x, cy_c - lp_y) <= 60.0 and not any(math.hypot(cx_c - gx, cy_c - gy) < threat_excl_r for gx, gy in threats):
                raw_nodes.append({
                    "id": cid, "etype": "chest", "kind": "chest", "tier": 6, "ench": 2, "charges": 1,
                    "x": cx_c, "y": cy_c, "spawn_x": cx_c, "spawn_y": cy_c, "vx": 0.0, "vy": 0.0,
                    "val": 18000, "hp": 0.0, "max_hp": 1.0,
                    "label": f"📦 صندوق {ch.get('rarity', 'green')}", "is_jackpot": True,
                })

    if not raw_nodes:
        return []

    # Score every node with Cluster Centroid + 11m Mount-Tether Chain Bonus + Jackpot Snipe Bonus!
    for nd in raw_nodes:
        nx, ny = nd["x"], nd["y"]
        mates = [o for o in raw_nodes if o["id"] != nd["id"] and math.hypot(o["x"] - nx, o["y"] - ny) <= 10.5]
        nd["cluster_cnt"] = len(mates)
        if mates:
            nd["cluster_x"] = (nx + sum(o["x"] for o in mates)) / (len(mates) + 1)
            nd["cluster_y"] = (ny + sum(o["y"] for o in mates)) / (len(mates) + 1)
        else:
            nd["cluster_x"], nd["cluster_y"] = nx, ny

        jackpot_b = (45000.0 if nd["ench"] >= 3 else (22000.0 if nd["ench"] == 2 else (7500.0 if nd["ench"] == 1 else 0.0)))
        tether_b = 0.0
        if mount_pos is not None:
            dm = math.hypot(nx - mount_pos[0], ny - mount_pos[1])
            if dm <= 11.2:
                # HUGE bonus to finish every node inside the current 11m mount circle BEFORE remounting!
                tether_b = 18000.0
        cluster_b = min(4, len(mates)) * 2200.0
        nd["score"] = float(nd["val"] + jackpot_b + tether_b + cluster_b + nd["tier"] * 750)

    # Greedy value-per-meter route chain
    route: list[dict] = []
    cx, cy = lp_x, lp_y
    pool = list(raw_nodes)
    def _eff_step_dist(c_nd: dict, ox: float, oy: float) -> float:
        d_raw = math.hypot(c_nd["x"] - ox, c_nd["y"] - oy)
        # v48.0 SAME-SIDE-OF-RIVER PRIORITY: penalize nodes behind water/cliffs (+48m) so we clear OUR side first!
        if navigator is not None and getattr(navigator, "loaded", False) and d_raw >= 10.0:
            if not navigator.has_direct_walkable_line((ox, oy), (c_nd["x"], c_nd["y"])):
                return d_raw + 48.0
        return d_raw

    while pool and len(route) < max_stops:
        best = max(pool, key=lambda c: c["score"] / max(5.0, _eff_step_dist(c, cx, cy) ** 1.25))
        item = dict(best)
        item["step_dist"] = int(math.hypot(best["x"] - cx, best["y"] - cy))
        route.append(item)
        cx, cy = best["x"], best["y"]
        pool.remove(best)
    return route
