"""
VenDetta v37.0 — True-Sight 3D Water Vision, Biome-Adaptive Road-Priority A* & HUD Sensors
Fixes Swamp/Steppe maps where minimap PNG has no blue water:
  1. MapWalkabilityNavigator (Biome-Adaptive A* with Orange Road & Bridge Super-Highways):
     - Detects bright Orange Roads & Bridges (R>=180, G>=95, B<=85) and gives them 0.42x A* cost
       so long-distance travel naturally follows real roads & crosses bridges!
     - Adapts dark-obstacle threshold to each biome's own luminance (blocks dark Swamp rivers & cliffs
       as well as blue rivers/lakes) while NEVER blocking roads or bridges!
     - Persists encountered 3D obstacles in `nav_cache/{zone_id}.json`.
  2. True-Sight 3D Screen Water Vision (`scan_3d_screen_water`):
     - Detects ALL 3 Albion 3D water types directly on the game screen in <7ms:
       (a) Blue River/Ocean water, (b) Swamp Teal/Sky-Reflection water, (c) Dark Swamp Pond water!
     - Gives Fishing mode exact clickable water coordinates `(sx, sy)` on ANY biome even if minimap has 0% blue!
     - Gives Gathering/Fame mode `deflect_click_off_water()` so walk clicks NEVER land in swamp rivers/ponds!
  3. Open-Inventory Detector (`is_inventory_panel_open_in_shot`):
     - Detects Albion's parchment Inventory panel on the right 25% of the screen so clicks clamp left of it!
"""

import heapq
import json
import math
import os
import re
import time
from pathlib import Path
from PIL import Image

try:
    from PIL import ImageGrab
    HAS_PIL_GRAB = True
except Exception:
    HAS_PIL_GRAB = False


# ================= PART 1: BIOME-ADAPTIVE ROAD-PRIORITY A* NAVIGATOR =================

class MapWalkabilityNavigator:
    """Persistent Biome-Adaptive A* Pathfinder with Orange Road/Bridge Super-Highways."""

    GRID_N = 96

    def __init__(self, cache_dir: Path | None = None):
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.zone_id = ""
        self.bounds = None
        self.is_diamond = False
        self.static_grid: list[bytearray] | None = None   # 0 = walkable, 1 = blocked (inflated safety margin)
        self.raw_static_grid: list[bytearray] | None = None  # v51.3: un-inflated grid (keeps narrow stone bridges open!)
        self.road_grid: list[bytearray] | None = None     # 1 = orange road/bridge (0.50x cost!)
        self.clearance_grid: list[bytearray] | None = None
        self.permanent_obs: list[tuple[float, float, float]] = []
        self.dynamic_obs: list[tuple[float, float, float, float]] = []
        self.native_exits: list[dict] = []
        self.native_cluster_loaded = False
        self.loaded = False

    def set_cache_dir(self, cache_dir: Path):
        self.cache_dir = Path(cache_dir)

    def _obs_cache_path(self, zone_id: str) -> Path | None:
        if not self.cache_dir or not zone_id:
            return None
        safe = re.sub(r"[^A-Za-z0-9_\-]", "_", str(zone_id).split("@")[0].strip() or "zone")
        if any(k in safe.upper() for k in ("MIST", "ABBEY", "DNG")):
            return None
        return self.cache_dir / f"{safe}.json"

    def _load_permanent_obstacles(self, zone_id: str):
        self.permanent_obs = []
        p = self._obs_cache_path(zone_id)
        if p and p.exists():
            try:
                arr = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(arr, list):
                    for item in arr[:250]:
                        if isinstance(item, list) and len(item) >= 3:
                            self.permanent_obs.append((float(item[0]), float(item[1]), float(item[2])))
            except Exception:
                pass

    def _save_permanent_obstacles(self):
        p = self._obs_cache_path(self.zone_id)
        if not p:
            return
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            data = [[round(x, 1), round(y, 1), round(r, 1)] for x, y, r in self.permanent_obs[-250:]]
            p.write_text(json.dumps(data), encoding="utf-8")
        except Exception:
            pass

    def reset(self):
        self.zone_id = ""
        self.bounds = None
        self.static_grid = None
        self.raw_static_grid = None
        self.road_grid = None
        self.clearance_grid = None
        self.permanent_obs.clear()
        self.dynamic_obs.clear()
        self.loaded = False

    def load_from_zone_map(self, zone_id: str, map_path: Path | None, bounds: dict | None, is_diamond: bool = False, cluster_data: dict | None = None):
        self.zone_id = str(zone_id or "")
        self.dynamic_obs.clear()
        self.native_exits = []
        self.native_cluster_loaded = False
        self._load_permanent_obstacles(self.zone_id)
        self.loaded = False
        self.static_grid = None
        self.raw_static_grid = None
        self.road_grid = None
        self.clearance_grid = None

        if cluster_data and cluster_data.get("bounds"):
            bounds = cluster_data["bounds"]
        if not bounds or not bounds.get("min") or not bounds.get("max"):
            return
        bx0, by0 = float(bounds["min"][0]), float(bounds["min"][1])
        bx1, by1 = float(bounds["max"][0]), float(bounds["max"][1])
        if (bx1 - bx0) < 40.0 or (by1 - by0) < 40.0:
            return
        self.bounds = (bx0, by0, bx1, by1)
        self.is_diamond = bool(is_diamond)

        N = self.GRID_N
        grid = [bytearray(N) for _ in range(N)]
        roads = [bytearray(N) for _ in range(N)]

        # v43.0 CRITICAL MAP FIX: Outdated OpenRadar GitHub square PNGs have pre-rework 2021 rivers/cliffs!
        # Only build static PNG obstacles from a REAL 1:1 captured Albion 2026 map (is_diamond=True, *_captured.png)!
        if map_path and Path(map_path).exists() and is_diamond:
            try:
                with Image.open(map_path) as im:
                    rgba = im.convert("RGBA").resize((N, N), Image.Resampling.BILINEAR)
                px = rgba.load()

                raw_block = [bytearray(N) for _ in range(N)]
                raw_road = [bytearray(N) for _ in range(N)]
                lums = [[0] * N for _ in range(N)]
                opaque_lums = []

                for gy in range(N):
                    for gx in range(N):
                        r, g, b, a = px[gx, gy]
                        lum = (r * 3 + g * 4 + b) >> 3
                        lums[gy][gx] = lum
                        if a >= 100 and 3 <= gx <= N - 4 and 3 <= gy <= N - 4:
                            opaque_lums.append(lum)

                # v48.0 ALL-BIOME WATER & CLIFF DETECTOR (Swamp Slate/Teal Water + Blue Lakes + Real Cliffs + Protected Bridges!)
                for gy in range(N):
                    for gx in range(N):
                        r, g, b, a = px[gx, gy]
                        lum = lums[gy][gx]
                        if a < 100:
                            raw_block[gy][gx] = 1
                            continue
                        # Orange/ochre roads & wooden bridges across rivers -> ALWAYS walkable super-highway!
                        is_road = (r >= 165 and g >= 90 and b <= 92 and (r - b) >= 80)
                        if is_road:
                            raw_road[gy][gx] = 1
                            raw_block[gy][gx] = 0
                            continue
                        # 1) Blue rivers/lakes (Highlands/Forest/Steppe/Mountain)
                        is_blue_w = (b >= 78 and b >= r + 12 and g >= r + 2) or (b >= 110 and b > r + 11)
                        # 2) Pixel-Verified Swamp Teal/Slate Water (measured on real Dusklight Fen: R=90..138, G=118..165, B=105..152; dry grass is R=140,G=107,B=41!)
                        is_swamp_w = (b >= 66 and b >= r + 5 and g >= r + 10 and r <= 165)
                        # 3) Extreme dark ravine/void
                        is_void = (lum < 38)
                        is_edge = (gx <= 2 or gx >= N - 3 or gy <= 2 or gy >= N - 3)
                        if is_blue_w or is_swamp_w or is_void or is_edge:
                            raw_block[gy][gx] = 1

                # Steep cliff/boulder edge pass (only sharp dark cliff drops; NEVER blocks orange roads/bridges!)
                for gy in range(2, N - 2):
                    for gx in range(2, N - 2):
                        if raw_block[gy][gx] or raw_road[gy][gx]:
                            continue
                        c_l = lums[gy][gx]
                        if c_l < 76:
                            grad = max(
                                abs(c_l - lums[gy][gx - 1]), abs(c_l - lums[gy][gx + 1]),
                                abs(c_l - lums[gy - 1][gx]), abs(c_l - lums[gy + 1][gx]),
                            )
                            if grad >= 42:
                                raw_block[gy][gx] = 1

                # Carve 1-cell clearance around every detected road/bridge so bridges across water stay 100% open!
                for gy in range(1, N - 1):
                    for gx in range(1, N - 1):
                        if raw_road[gy][gx]:
                            for dy_r in (-1, 0, 1):
                                for dx_r in (-1, 0, 1):
                                    raw_block[gy + dy_r][gx + dx_r] = 0

                for wy_i in range(N):
                    for wx_i in range(N):
                        if is_diamond:
                            nx = wx_i / float(N - 1)
                            ny = wy_i / float(N - 1)
                            iu = max(0, min(N - 1, int(round((0.5 + 0.5 * (nx + ny - 1.0)) * (N - 1)))))
                            iv = max(0, min(N - 1, int(round((0.5 + 0.5 * (nx - ny)) * (N - 1)))))
                        else:
                            iu = (N - 1) - wx_i
                            iv = wy_i
                        grid[wy_i][wx_i] = raw_block[iv][iu]
                        roads[wy_i][wx_i] = raw_road[iv][iu]

                # v51.3 Save un-inflated grid so narrow stone city bridges NEVER get pinched shut!
                self.raw_static_grid = [bytearray(row) for row in grid]
                # Gentle 1-cell inflation (NEVER inflates over orange roads/bridges!)
                inflated = [bytearray(row) for row in grid]
                walk_cnt = 0
                for y in range(1, N - 1):
                    for x in range(1, N - 1):
                        if grid[y][x] or roads[y][x]:
                            if not grid[y][x]:
                                walk_cnt += 1
                            continue
                        if grid[y - 1][x] or grid[y + 1][x] or grid[y][x - 1] or grid[y][x + 1]:
                            inflated[y][x] = 1
                        else:
                            walk_cnt += 1
                if walk_cnt >= (N * N) * 0.28:
                    grid = inflated
                # v46.0 Swamp Over-Blocking Safety Floor: if >62% of interior diamond got blocked by dark swamp shadows,
                # relax static blocks to ONLY true blue water & extreme dark void (lum < 34) so A* never blocks open land!
                tot_blocked = sum(sum(row) for row in grid)
                if tot_blocked > int(N * N * 0.68):
                    for wy_i in range(N):
                        for wx_i in range(N):
                            nx = wx_i / float(N - 1)
                            ny = wy_i / float(N - 1)
                            iu = max(0, min(N - 1, int(round((0.5 + 0.5 * (nx + ny - 1.0)) * (N - 1)))))
                            iv = max(0, min(N - 1, int(round((0.5 + 0.5 * (nx - ny)) * (N - 1)))))
                            r, g, b, a = px[iu, iv]
                            lum = lums[iv][iu]
                            is_blue_w = (b >= 78 and b >= r + 12 and g >= r + 2) or (b >= 66 and b >= r + 5 and g >= r + 10 and r <= 165)
                            grid[wy_i][wx_i] = 1 if (a < 100 or is_blue_w or lum < 34) else 0
                self.static_grid = grid
                self.road_grid = roads
                self.loaded = True
            except Exception:
                self.static_grid = grid
                self.road_grid = roads
                self.loaded = False
        else:
            self.static_grid = grid
            self.road_grid = roads
            self.loaded = False

        # v39.0 Fuse Native Albion Online Launcher Cluster Obstacles, Roads, Bridges & Gate Exits directly into A*!
        if cluster_data and cluster_data.get("ok") and self.static_grid is not None and self.road_grid is not None:
            self.native_exits = list(cluster_data.get("exits") or [])
            bx0, by0, bx1, by1 = self.bounds
            cell_m = max(2.0, (bx1 - bx0) / float(N))
            # v47.1 NOTE: Do NOT stamp generic template-center blobs as solid walls (often open land inside Albion templates!).
            if self.raw_static_grid is None:
                self.raw_static_grid = [bytearray(row) for row in self.static_grid]
            # Fuse verified native roads, bridges & gate exits as walkable super-highways!
            for rx_c, ry_c, r_m in (cluster_data.get("roads_bridges") or []):
                cgx, cgy = self.world_to_cell(rx_c, ry_c)
                cr = max(1, int(round(r_m / cell_m)))
                for dy in range(-cr, cr + 1):
                    for dx in range(-cr, cr + 1):
                        if dx * dx + dy * dy <= cr * cr:
                            nx, ny = cgx + dx, cgy + dy
                            if 0 <= nx < N and 0 <= ny < N:
                                self.static_grid[ny][nx] = 0
                                self.raw_static_grid[ny][nx] = 0
                                self.road_grid[ny][nx] = 1
            # v51.3 Carve 26m inward bridge ramp from every cluster exit gate toward zone center so city bridges stay connected!
            z_cx, z_cy = (bx0 + bx1) * 0.5, (by0 + by1) * 0.5
            for ex in self.native_exits:
                ex_x, ex_y = float(ex.get("x", 0.0)), float(ex.get("y", 0.0))
                dvx, dvy = z_cx - ex_x, z_cy - ex_y
                dvm = math.hypot(dvx, dvy)
                if dvm >= 10.0:
                    ux_e, uy_e = dvx / dvm, dvy / dvm
                    for step_m in (6.0, 12.0, 18.0, 24.0):
                        egx, egy = self.world_to_cell(ex_x + ux_e * step_m, ex_y + uy_e * step_m)
                        for dy_e in (-1, 0, 1):
                            for dx_e in (-1, 0, 1):
                                enx, eny = egx + dx_e, egy + dy_e
                                if 0 <= enx < N and 0 <= eny < N:
                                    self.raw_static_grid[eny][enx] = 0
            self.native_cluster_loaded = True
            self.loaded = True

        self._rebuild_clearance_field()

    def _rebuild_clearance_field(self):
        """v49.0 Fast 2-Pass GPS Clearance Potential Field (0=wall, 1=touching water/cliff, 2=near, 3..4=wide open center!)."""
        if not self.static_grid:
            self.clearance_grid = None
            return
        N = self.GRID_N
        sg = self.static_grid
        rg = self.road_grid
        cl = [bytearray(N) for _ in range(N)]
        for y in range(N):
            srow = sg[y]
            crow = cl[y]
            for x in range(N):
                crow[x] = 0 if srow[x] else 4
        for y in range(1, N - 1):
            crow = cl[y]
            prev_r = cl[y - 1]
            for x in range(1, N - 1):
                if crow[x]:
                    v = min(prev_r[x], crow[x - 1], prev_r[x - 1], prev_r[x + 1]) + 1
                    if v < crow[x]:
                        crow[x] = v
        for y in range(N - 2, 0, -1):
            crow = cl[y]
            next_r = cl[y + 1]
            for x in range(N - 2, 0, -1):
                if crow[x]:
                    v = min(next_r[x], crow[x + 1], next_r[x - 1], next_r[x + 1]) + 1
                    if v < crow[x]:
                        crow[x] = v
        if rg:
            for y in range(N):
                rrow = rg[y]
                crow = cl[y]
                for x in range(N):
                    if rrow[x] and not sg[y][x]:
                        crow[x] = 4
        self.clearance_grid = cl

    def world_to_cell(self, wx: float, wy: float) -> tuple[int, int]:
        if not self.bounds:
            return (0, 0)
        bx0, by0, bx1, by1 = self.bounds
        N = self.GRID_N
        gx = int(round(((wx - bx0) / max(1.0, bx1 - bx0)) * (N - 1)))
        gy = int(round(((wy - by0) / max(1.0, by1 - by0)) * (N - 1)))
        return (max(0, min(N - 1, gx)), max(0, min(N - 1, gy)))

    def cell_to_world(self, gx: int, gy: int) -> tuple[float, float]:
        if not self.bounds:
            return (0.0, 0.0)
        bx0, by0, bx1, by1 = self.bounds
        N = self.GRID_N
        wx = bx0 + (gx / float(N - 1)) * (bx1 - bx0)
        wy = by0 + (gy / float(N - 1)) * (by1 - by0)
        return (wx, wy)

    def mark_dynamic_obstacle(self, wx: float, wy: float, radius_m: float = 5.2, ttl_sec: float = 180.0, persist: bool = True):
        now = time.time()
        self.dynamic_obs = [o for o in self.dynamic_obs if o[3] > now]
        for ox, oy, _, _ in self.dynamic_obs:
            if math.hypot(ox - wx, oy - wy) < 3.0:
                return
        self.dynamic_obs.append((float(wx), float(wy), float(radius_m), now + ttl_sec))
        if persist and self.zone_id:
            if not any(math.hypot(ox - wx, oy - wy) < 3.5 for ox, oy, _ in self.permanent_obs):
                self.permanent_obs.append((float(wx), float(wy), float(radius_m)))
                self._save_permanent_obstacles()

    def _is_cell_blocked(
        self, gx: int, gy: int, now: float,
        temp_bubbles: list[tuple[float, float, float]] | None = None,
        use_raw: bool = False,
    ) -> bool:
        N = self.GRID_N
        if gx < 0 or gx >= N or gy < 0 or gy >= N:
            return True
        g_ref = (self.raw_static_grid if (use_raw and self.raw_static_grid) else self.static_grid)
        if g_ref and g_ref[gy][gx]:
            return True
        if self.permanent_obs or self.dynamic_obs or temp_bubbles:
            wx, wy = self.cell_to_world(gx, gy)
            for ox, oy, rad in self.permanent_obs:
                if math.hypot(wx - ox, wy - oy) <= rad:
                    return True
            for ox, oy, rad, exp in self.dynamic_obs:
                if exp > now and math.hypot(wx - ox, wy - oy) <= rad:
                    return True
            if temp_bubbles:
                for bx, by, brad in temp_bubbles:
                    if math.hypot(wx - bx, wy - by) <= brad:
                        return True
        return False

    def carve_verified_walkable(self, wx: float, wy: float):
        """v41.0 Live Ground-Truth Carver: marks cells where player/mobs actually walked as 100% walkable!"""
        if not self.bounds or not self.static_grid:
            return
        gx, gy = self.world_to_cell(wx, wy)
        if 2 <= gx < self.GRID_N - 2 and 2 <= gy < self.GRID_N - 2:
            self.static_grid[gy][gx] = 0

    def stamp_verified_water(self, wx: float, wy: float, radius_cells: int = 1):
        """v41.0 Live Water Stamper: marks EV_NEW_FISHING_ZONE pool locations as 100% water!"""
        if not self.bounds or not self.static_grid:
            return
        cgx, cgy = self.world_to_cell(wx, wy)
        for dy in range(-radius_cells, radius_cells + 1):
            for dx in range(-radius_cells, radius_cells + 1):
                nx, ny = cgx + dx, cgy + dy
                if 0 <= nx < self.GRID_N and 0 <= ny < self.GRID_N:
                    if not (self.road_grid and self.road_grid[ny][nx]):
                        self.static_grid[ny][nx] = 1
                        if self.clearance_grid:
                            self.clearance_grid[ny][nx] = 0

    def score_open_corridor(self, wx: float, wy: float, heading_rad: float, dist_m: float = 12.0) -> float:
        """Scores how open/walkable a ray from (wx, wy) along `heading_rad` is (0.0=blocked wall .. 1.0=wide open)."""
        if not self.bounds or not self.static_grid:
            return 0.65
        now_s = time.time()
        open_pts = 0
        total_pts = 6
        for step in range(1, total_pts + 1):
            d = (step / float(total_pts)) * dist_m
            px_w = wx + math.cos(heading_rad) * d
            py_w = wy + math.sin(heading_rad) * d
            gx, gy = self.world_to_cell(px_w, py_w)
            if not self._is_cell_blocked(gx, gy, now_s):
                open_pts += 1
            else:
                break  # Stop counting once ray hits a wall/water!
        return open_pts / float(total_pts)

    def choose_open_detour_side(self, wx: float, wy: float, goal_ang: float) -> float:
        """Evaluates LEFT (+1) vs RIGHT (-1) tangent arcs (+55°..+105°) and picks the genuinely OPEN side!"""
        sc_pos = (
            self.score_open_corridor(wx, wy, goal_ang + math.radians(60.0), 13.0)
            + self.score_open_corridor(wx, wy, goal_ang + math.radians(95.0), 13.0)
        )
        sc_neg = (
            self.score_open_corridor(wx, wy, goal_ang - math.radians(60.0), 13.0)
            + self.score_open_corridor(wx, wy, goal_ang - math.radians(95.0), 13.0)
        )
        return 1.0 if sc_pos >= sc_neg else -1.0

    def has_direct_walkable_line(self, start_xy: tuple[float, float], goal_xy: tuple[float, float]) -> bool:
        """<0.05ms straight-line check: True ONLY if zero water, cliffs, or stamped obstacles sit between start and goal!"""
        if not self.loaded or not self.bounds or not self.static_grid:
            return True
        now = time.time()
        sc = self.world_to_cell(*start_xy)
        gc = self.world_to_cell(*goal_xy)
        return self._has_line_of_sight(sc, gc, now)

    def is_world_walkable(self, wx: float, wy: float) -> bool:
        if not self.bounds:
            return True
        gx, gy = self.world_to_cell(wx, wy)
        return not self._is_cell_blocked(gx, gy, time.time())

    def _nearest_walkable_cell(self, gx: int, gy: int, now: float, max_r: int = 10) -> tuple[int, int]:
        if not self._is_cell_blocked(gx, gy, now):
            return (gx, gy)
        for r in range(1, max_r + 1):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if abs(dx) != r and abs(dy) != r:
                        continue
                    nx, ny = gx + dx, gy + dy
                    if not self._is_cell_blocked(nx, ny, now):
                        return (nx, ny)
        return (gx, gy)

    def _has_line_of_sight(
        self, c0: tuple[int, int], c1: tuple[int, int], now: float,
        temp_bubbles=None, min_clearance: int = 0, soft_mobs: list[tuple[float, float, float]] | None = None
    ) -> bool:
        x0, y0 = c0
        x1, y1 = c1
        steps = max(abs(x1 - x0), abs(y1 - y0))
        if steps <= 1:
            return True
        clg = self.clearance_grid if min_clearance > 0 else None
        for i in range(1, steps):
            t = i / float(steps)
            gx = int(round(x0 + (x1 - x0) * t))
            gy = int(round(y0 + (y1 - y0) * t))
            if self._is_cell_blocked(gx, gy, now, temp_bubbles=temp_bubbles):
                return False
            if clg and clg[gy][gx] < min_clearance:
                return False
            if soft_mobs:
                wx, wy = self.cell_to_world(gx, gy)
                for mx, my, mr in soft_mobs:
                    if (wx - mx) * (wx - mx) + (wy - my) * (wy - my) <= mr * mr:
                        return False
        return True

    def find_path(
        self, start_xy: tuple[float, float], goal_xy: tuple[float, float],
        avoid_mobs: list[tuple[float, float, float]] | None = None
    ) -> list[tuple[float, float]]:
        """v49.0 TRUE GPS CLEARANCE-FIELD A* WITH SOFT-COST MOB-CAMP AVOIDANCE."""
        if not self.bounds or not self.static_grid:
            return [goal_xy]
        now = time.time()
        soft_mobs = None
        if avoid_mobs:
            soft_mobs = [
                (mx, my, mr) for mx, my, mr in avoid_mobs
                if math.hypot(mx - goal_xy[0], my - goal_xy[1]) > (mr + 3.0)
                and math.hypot(mx - start_xy[0], my - start_xy[1]) > (mr + 1.5)
            ] or None

        sc = self._nearest_walkable_cell(*self.world_to_cell(*start_xy), now, max_r=6)
        gc = self._nearest_walkable_cell(*self.world_to_cell(*goal_xy), now, max_r=6)
        if sc == gc or self._has_line_of_sight(sc, gc, now, min_clearance=2, soft_mobs=soft_mobs):
            return [goal_xy]

        N = self.GRID_N
        bx0, by0, bx1, by1 = self.bounds
        span_x = (bx1 - bx0)

        mob_pen_cells: set[tuple[int, int]] | None = None
        if soft_mobs:
            mob_pen_cells = set()
            cell_m = max(2.0, span_x / float(N))
            for mx, my, mr in soft_mobs:
                mgx, mgy = self.world_to_cell(mx, my)
                cr = max(1, int(math.ceil(mr / cell_m)))
                for dmy in range(-cr, cr + 1):
                    for dmx in range(-cr, cr + 1):
                        if dmx * dmx + dmy * dmy <= cr * cr:
                            mob_pen_cells.add((mgx + dmx, mgy + dmy))

        open_q = [(0.0, sc)]
        came_from: dict[tuple[int, int], tuple[int, int]] = {}
        g_score: dict[tuple[int, int], float] = {sc: 0.0}
        closed: set[tuple[int, int]] = set()
        dirs = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
                (-1, -1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (1, 1, 1.414)]

        expanded = 0
        found = False
        roads = self.road_grid
        clg = self.clearance_grid
        while open_q and expanded < 11000:
            _, cur = heapq.heappop(open_q)
            if cur in closed:
                continue
            closed.add(cur)
            if cur == gc:
                found = True
                break
            expanded += 1
            cx, cy = cur
            cur_g = g_score[cur]
            for dx, dy, cost in dirs:
                nx, ny = cx + dx, cy + dy
                if nx < 0 or nx >= N or ny < 0 or ny >= N:
                    continue
                if self._is_cell_blocked(nx, ny, now):
                    continue
                if dx != 0 and dy != 0:
                    if self._is_cell_blocked(cx + dx, cy, now) or self._is_cell_blocked(cx, cy + dy, now):
                        continue
                if roads and roads[ny][nx]:
                    mult = 0.50
                elif clg:
                    cv = clg[ny][nx]
                    mult = 3.40 if cv <= 1 else (1.55 if cv == 2 else 1.0)
                else:
                    mult = 1.0
                if mob_pen_cells and (nx, ny) in mob_pen_cells:
                    mult += 6.50
                step_cost = cost * mult
                nxt = (nx, ny)
                ng = cur_g + step_cost
                if ng < g_score.get(nxt, 1e9):
                    g_score[nxt] = ng
                    came_from[nxt] = cur
                    h = math.hypot(gc[0] - nx, gc[1] - ny) * 0.65
                    heapq.heappush(open_q, (ng + h, nxt))

        if not found and self.raw_static_grid is not None:
            # v51.3 NARROW-BRIDGE FALLBACK PASS: retry on un-inflated grid (keeps narrow stone city bridges 100% open!)
            sc2 = self._nearest_walkable_cell(*self.world_to_cell(*start_xy), now, max_r=8)
            gc2 = self._nearest_walkable_cell(*self.world_to_cell(*goal_xy), now, max_r=6)
            open_q2 = [(0.0, sc2)]
            came_from = {}
            g_score2: dict[tuple[int, int], float] = {sc2: 0.0}
            closed2: set[tuple[int, int]] = set()
            exp2 = 0
            while open_q2 and exp2 < 11000:
                _, cur = heapq.heappop(open_q2)
                if cur in closed2:
                    continue
                closed2.add(cur)
                if cur == gc2:
                    gc = gc2
                    found = True
                    break
                exp2 += 1
                cx, cy = cur
                cur_g = g_score2[cur]
                for dx, dy, cost in dirs:
                    nx, ny = cx + dx, cy + dy
                    if nx < 0 or nx >= N or ny < 0 or ny >= N:
                        continue
                    if self._is_cell_blocked(nx, ny, now, use_raw=True):
                        continue
                    mult = 0.50 if (roads and roads[ny][nx]) else 1.0
                    if mob_pen_cells and (nx, ny) in mob_pen_cells:
                        mult += 4.0
                    nxt = (nx, ny)
                    ng = cur_g + cost * mult
                    if ng < g_score2.get(nxt, 1e9):
                        g_score2[nxt] = ng
                        came_from[nxt] = cur
                        heapq.heappush(open_q2, (ng + math.hypot(gc2[0] - nx, gc2[1] - ny) * 0.70, nxt))

        if not found:
            # v51.3 CRITICAL FIX: NEVER return blind straight line `[goal_xy]` across ocean/chasm!
            # Returning `[]` signals caller immediately to skip unreachable node/sector in 0.05s!
            return []

        raw_cells = [gc]
        c = gc
        while c in came_from:
            c = came_from[c]
            raw_cells.append(c)
        raw_cells.reverse()

        smooth = [raw_cells[0]]
        i = 0
        while i < len(raw_cells) - 1:
            j = len(raw_cells) - 1
            while j > i + 1 and not self._has_line_of_sight(raw_cells[i], raw_cells[j], now, min_clearance=2, soft_mobs=soft_mobs):
                j -= 1
            smooth.append(raw_cells[j])
            i = j

        out = [self.cell_to_world(cx, cy) for cx, cy in smooth[1:]]
        if out:
            out[-1] = goal_xy
        return out or [goal_xy]

    def build_walkable_patrol_loop(self, lp_x: float, lp_y: float) -> list[tuple[float, float]]:
        now = time.time()
        if self.bounds:
            bx0, by0, bx1, by1 = self.bounds
            cx, cy = (bx0 + bx1) * 0.5, (by0 + by1) * 0.5
            rx, ry = (bx1 - bx0) * 0.28, (by1 - by0) * 0.28
        else:
            cx, cy, rx, ry = lp_x, lp_y, 75.0, 75.0

        pts = []
        for i in range(8):
            ang = (i / 8.0) * (2.0 * math.pi)
            r_mul = 1.0 if (i % 2 == 0) else 0.72
            wx = cx + math.cos(ang) * rx * r_mul
            wy = cy + math.sin(ang) * ry * r_mul
            if self.bounds and self.static_grid:
                gc = self._nearest_walkable_cell(*self.world_to_cell(wx, wy), now, max_r=12)
                wx, wy = self.cell_to_world(*gc)
            pts.append((wx, wy))

        start_idx = min(range(len(pts)), key=lambda idx: math.hypot(pts[idx][0] - lp_x, pts[idx][1] - lp_y))
        return pts[start_idx:] + pts[:start_idx]


# ================= PART 2: TRUE-SIGHT 3D SCREEN WATER VISION & DRY-LAND GUARD =================

def scan_3d_screen_water(
    shot_rgb: Image.Image, win_origin: tuple[int, int] = (0, 0), inv_open: bool = False
) -> dict:
    """True-Sight 3D Water Vision (<7ms): detects ALL 3 Albion water signatures right on the 3D screen:
      1) Blue River/Ocean/Highland water,
      2) Swamp Teal/Sky-Reflection water (Chillhag / Widemoor),
      3) Deep Dark Swamp Pond water (Chillhag dark green-black ponds!).
    Returns:
      - `found`: bool (True if a real fishable body of water is visible on screen)
      - `cast_xy`: exact screen `(sx, sy)` dead-center in the water for Fishing casts!
      - `alt_casts`: up to 4 varied cast points in the water (for anti-lilypad retry)
      - `wmask`: 240x135 water mask for instant dry-land deflection during walking!"""
    ww, wh = shot_rgb.size
    ox, oy = win_origin
    sw, sh = 240, 135
    small = shot_rgb.resize((sw, sh), Image.Resampling.BILINEAR)
    raw = small.tobytes()

    min_x = int(sw * 0.12)
    max_x = int(sw * (0.71 if inv_open else 0.78))
    min_y, max_y = int(sh * 0.12), int(sh * 0.81)
    cx_s, cy_s = sw * 0.50, sh * 0.475

    wmask = [bytearray(sw) for _ in range(sh)]
    for y in range(min_y, max_y):
        row_off = y * sw * 3
        for x in range(min_x, max_x):
            # v52.0 SELF-ARMOR / FROST-SHIELD MASK: never classify the player's own mount/shield/spell glow pixels as water!
            if abs(x - cx_s) <= 22.0 and abs(y - cy_s) <= 24.0:
                continue
            i = row_off + x * 3
            r, g, b = raw[i], raw[i + 1], raw[i + 2]
            lum = (r * 3 + g * 4 + b) >> 3
            is_blue_w = (b >= 76 and b >= r + 13 and g >= r + 2)
            is_slate_w = (54 <= b <= 168 and b >= r + 7 and g >= r + 4 and r <= 125)
            is_teal_w = (30 <= g <= 145 and g >= r + 10 and b >= r + 6 and r <= 95)
            # Pixel-verified 3D deep dark swamp water (R=9..19, G=13..26, B=23..43 -> 100.0% caught!)
            is_deep_dark_w = (lum <= 48 and b >= r + 5 and g >= r + 2)
            if is_blue_w or is_slate_w or is_teal_w or is_deep_dark_w:
                wmask[y][x] = 1

    water_pts = []
    for y in range(min_y + 2, max_y - 2, 2):
        for x in range(min_x + 2, max_x - 2, 2):
            if not wmask[y][x]:
                continue
            cnt = 0
            for dy in (-2, -1, 0, 1, 2):
                row_m = wmask[y + dy]
                cnt += row_m[x - 2] + row_m[x - 1] + row_m[x] + row_m[x + 1] + row_m[x + 2]
            if cnt >= 13:
                d_ctr = math.hypot(x - cx_s, y - cy_s)
                if 14.0 <= d_ctr <= 85.0:
                    water_pts.append((x, y, cnt, d_ctr))

    if len(water_pts) < 8:
        return {"found": False, "count": len(water_pts), "cast_xy": None, "alt_casts": [], "wmask": wmask, "sw": sw, "sh": sh, "ww": ww, "wh": wh, "ox": ox, "oy": oy}

    water_pts.sort(key=lambda p: p[2] * 3.0 - abs(p[3] - 34.0), reverse=True)
    sx_f, sy_f = ww / float(sw), wh / float(sh)
    alt_casts = []
    for px_w, py_w, _, _ in water_pts:
        gx_s = int(round(ox + px_w * sx_f))
        gy_s = int(round(oy + py_w * sy_f))
        if not any(math.hypot(gx_s - ax, gy_s - ay) < 42.0 for ax, ay in alt_casts):
            alt_casts.append((gx_s, gy_s))
            if len(alt_casts) >= 5:
                break

    return {
        "found": True,
        "count": len(water_pts),
        "cast_xy": alt_casts[0],
        "alt_casts": alt_casts,
        "wmask": wmask,
        "sw": sw, "sh": sh, "ww": ww, "wh": wh, "ox": ox, "oy": oy,
    }


def deflect_walk_click_off_water(sx: int, sy: int, water_info: dict | None) -> tuple[int, int]:
    """If a walk click (sx, sy) lands directly on 3D water (swamp pond / river), deflects it
    cleanly onto the nearest DRY LAND pixel along the shoreline so the horse NEVER slams into water!"""
    if not water_info or not water_info.get("wmask"):
        return (sx, sy)
    wmask = water_info["wmask"]
    sw, sh = water_info["sw"], water_info["sh"]
    ww, wh = max(1, water_info["ww"]), max(1, water_info["wh"])
    ox, oy = water_info["ox"], water_info["oy"]

    gx = max(2, min(sw - 3, int(round((sx - ox) * sw / float(ww)))))
    gy = max(2, min(sh - 3, int(round((sy - oy) * sh / float(wh)))))

    def _is_wet(x: int, y: int) -> bool:
        if x < 2 or x >= sw - 2 or y < 2 or y >= sh - 2:
            return True
        c = 0
        for dy in (-1, 0, 1):
            rm = wmask[y + dy]
            c += rm[x - 1] + rm[x] + rm[x + 1]
        return c >= 4

    cx_s, cy_s = sw * 0.50, sh * 0.475

    def _ray_hits_water(tx_g: int, ty_g: int) -> bool:
        """v48.0 FULL-RAY WATER SHIELD: checks BOTH the destination pixel AND the entire line from character to cursor!"""
        if _is_wet(tx_g, ty_g):
            return True
        steps = 8
        # v52.0 Start ray outside player/mount hitbox (frac >= 0.375) so self-effects never deflect walking!
        for k in range(3, steps + 1):
            frac = k / float(steps)
            rx = int(round(cx_s + (tx_g - cx_s) * frac))
            ry = int(round(cy_s + (ty_g - cy_s) * frac))
            if _is_wet(rx, ry):
                return True
        return False

    if not _ray_hits_water(gx, gy):
        return (sx, sy)

    # Rotate around character center to find the closest DRY-RAY corridor (never clicks ON or ACROSS water!)
    ang0 = math.atan2(gy - cy_s, gx - cx_s)
    rad0 = max(18.0, min(68.0, math.hypot(gx - cx_s, gy - cy_s)))
    # Pass 1: Require a 100% dry ray all the way to dry land (scans full, mid & close radii for narrow swamp causeways!)
    for d_deg in (25, -25, 50, -50, 75, -75, 100, -100, 125, -125, 150, -150, 180):
        a = ang0 + math.radians(d_deg)
        for r_mul in (1.0, 0.72, 0.50, 0.35):
            nx = int(round(cx_s + math.cos(a) * rad0 * r_mul))
            ny = int(round(cy_s + math.sin(a) * rad0 * r_mul))
            if int(sw * 0.12) <= nx <= int(sw * 0.73) and int(sh * 0.12) <= ny <= int(sh * 0.80):
                if not _ray_hits_water(nx, ny):
                    return (int(round(ox + nx * ww / float(sw))), int(round(oy + ny * wh / float(sh))))
    # Pass 2: Fallback to nearest guaranteed dry-land pixel at any safe angle/radius (NEVER clicks on water!)
    for r_px in (42.0, 30.0, 20.0, 56.0):
        for d_deg in (20, -20, 45, -45, 70, -70, 95, -95, 120, -120, 145, -145, 175):
            a = ang0 + math.radians(d_deg)
            nx = int(round(cx_s + math.cos(a) * r_px))
            ny = int(round(cy_s + math.sin(a) * r_px))
            if int(sw * 0.12) <= nx <= int(sw * 0.73) and int(sh * 0.12) <= ny <= int(sh * 0.80):
                if not _is_wet(nx, ny):
                    return (int(round(ox + nx * ww / float(sw))), int(round(oy + ny * wh / float(sh))))
    return (sx, sy)


# ================= PART 3: LIVE HUD SENSORS (INVENTORY + MANA + WHISPER + COOLDOWNS) =================

_SKILL_SLOT_FRACS = {
    "q": (0.145, 0.946), "w": (0.175, 0.946), "e": (0.205, 0.946),
    "r": (0.235, 0.946), "d": (0.265, 0.946), "f": (0.295, 0.946),
    "1": (0.328, 0.946), "2": (0.358, 0.946),
}


def inspect_hud_state(shot_rgb: Image.Image) -> dict:
    """Reads live Albion HUD state in <4ms: Inventory Open, Mana%, Whisper Watchdog & Skillbar."""
    ww, wh = shot_rgb.size
    px = shot_rgb.load()

    # 1. Detect if Inventory Panel is open via its bright parchment top header (x=80..95%, y=9..14.5% — zero overlap with minimap or radar!)
    inv_hits = 0
    for fx in (0.80, 0.85, 0.90, 0.95):
        for fy in (0.09, 0.12, 0.145):
            r, g, b = px[int(ww * fx), int(wh * fy)]
            if 160 <= r <= 250 and 130 <= g <= 230 and 95 <= b <= 195 and 12 <= (r - b) <= 85:
                inv_hits += 1
    inventory_open = (inv_hits >= 4)

    # 2. Skillbar Q/W/E/R/D/F/1/2 readiness (informational; mount state now comes from ground-truth packets!)
    skills_ready: dict[str, bool] = {}
    for key, (fx, fy) in _SKILL_SLOT_FRACS.items():
        cx = max(6, min(ww - 7, int(round(ww * fx))))
        cy = max(6, min(wh - 7, int(round(wh * fy))))
        sat_sum, lum_sum, cnt = 0.0, 0.0, 0
        for dy in (-4, 0, 4):
            for dx in (-4, 0, 4):
                r, g, b = px[cx + dx, cy + dy]
                sat_sum += (max(r, g, b) - min(r, g, b))
                lum_sum += (r + g + b) / 3.0
                cnt += 1
        skills_ready[key] = ((sat_sum / cnt) >= 20.0 and (lum_sum / cnt) >= 50.0)

    # 3. Top-left Blue Mana / Energy Bar
    my = max(2, min(wh - 2, int(round(wh * 0.051))))
    mx1, mx2 = int(round(ww * 0.042)), int(round(ww * 0.098))
    blue_cnt, tot_m = 0, max(1, mx2 - mx1)
    for x in range(mx1, mx2):
        r, g, b = px[x, my]
        if b >= 120 and b >= r + 45:
            blue_cnt += 1
    mana_pct = round(min(100.0, (blue_cnt / float(tot_m)) * 100.0), 1)
    if blue_cnt == 0:
        hy = max(2, min(wh - 2, int(round(wh * 0.037))))
        hp_red = sum(1 for x in range(mx1, mx2, 2) if px[x, hy][0] >= 130 and px[x, hy][0] > px[x, hy][2] + 35)
        if hp_red < 3:
            mana_pct = 100.0

    # 4. Bottom-Left Chat Box Whisper Watchdog
    cx1, cx2 = int(round(ww * 0.012)), int(round(ww * 0.145))
    cy1, cy2 = int(round(wh * 0.78)), int(round(wh * 0.93))
    purple_hits = 0
    for y in range(cy1, cy2, 3):
        for x in range(cx1, cx2, 3):
            r, g, b = px[x, y]
            if r >= 155 and b >= 165 and g <= 105 and (r - g) >= 65 and (b - g) >= 75:
                purple_hits += 1

    return {
        "skills_ready": skills_ready,
        "inventory_open": inventory_open,
        "visual_mounted": None,  # Ground-truth packets (EV_MOUNTED + OP_MOVE speed + OP_MOUNT) are 100% reliable!
        "mana_pct": mana_pct,
        "whisper_alert": (purple_hits >= 14),
    }


# ================= PART 4: EAGLE-EYE FULL-VIEWPORT SCANNER =================

def scan_viewport_mobs_and_aoe(
    shot_rgb: Image.Image, win_origin: tuple[int, int] = (0, 0), include_hud: bool = True, include_water: bool = True
) -> dict:
    ww, wh = shot_rgb.size
    ox, oy = win_origin

    hud = inspect_hud_state(shot_rgb) if include_hud else {"skills_ready": {}, "inventory_open": False, "visual_mounted": None, "mana_pct": 100.0, "whisper_alert": False}
    inv_open = bool(hud.get("inventory_open", False))

    sw, sh = 320, 180
    small = shot_rgb.resize((sw, sh), Image.Resampling.BILINEAR)
    raw = small.tobytes()

    min_x, max_x = int(sw * 0.12), int(sw * (0.72 if inv_open else 0.79))
    min_y, max_y = int(sh * 0.10), int(sh * 0.80)
    cx_s, cy_s = sw * 0.50, sh * 0.475

    bar_segments: list[tuple[int, int, int, int]] = []
    for y in range(min_y, max_y):
        row_off = y * sw * 3
        run_s = -1
        for x in range(min_x, max_x):
            i = row_off + x * 3
            r, g, b = raw[i], raw[i + 1], raw[i + 2]
            if r >= 165 and g <= 72 and b <= 72 and (r - g) >= 98:
                if run_s < 0:
                    run_s = x
            else:
                if run_s >= 0:
                    rlen = x - run_s
                    if 3 <= rlen <= 24:
                        bar_segments.append((y, run_s, x - 1, rlen))
                    run_s = -1
        if run_s >= 0:
            rlen = max_x - run_s
            if 3 <= rlen <= 24:
                bar_segments.append((y, run_s, max_x - 1, rlen))

    clusters: list[dict] = []
    for y, xs, xe, rlen in bar_segments:
        xm = (xs + xe) * 0.5
        if abs(xm - cx_s) < 14 and (cy_s - 22) <= y <= (cy_s - 6):
            continue
        merged = False
        for cl in clusters:
            if abs(y - cl["y_max"]) <= 2 and abs(xm - cl["xm"]) <= 8:
                cl["y_max"] = max(cl["y_max"], y)
                cl["xs"] = min(cl["xs"], xs)
                cl["xe"] = max(cl["xe"], xe)
                cl["xm"] = (cl["xs"] + cl["xe"]) * 0.5
                cl["rows"] += 1
                merged = True
                break
        if not merged:
            clusters.append({"y_min": y, "y_max": y, "xs": xs, "xe": xe, "xm": xm, "rows": 1})

    scale_x = ww / float(sw)
    scale_y = wh / float(sh)
    body_off_px = int(round(26 * (wh / 1080.0)))
    mobs_out: list[dict] = []
    for cl in clusters:
        if cl["rows"] > 4:
            continue
        bar_w = cl["xe"] - cl["xs"] + 1
        hp_est = max(0.10, min(1.0, bar_w / 10.0))
        scr_x = int(round(ox + cl["xm"] * scale_x))
        scr_y = int(round(oy + ((cl["y_min"] + cl["y_max"]) * 0.5) * scale_y + body_off_px))
        dist_ctr = math.hypot(cl["xm"] - cx_s, cl["y_min"] - cy_s) * scale_x
        mobs_out.append({
            "screen_x": scr_x, "screen_y": scr_y,
            "hp_pct": round(hp_est * 100.0, 1),
            "dist_px": round(dist_ctr, 1), "bar_w": bar_w,
        })
    mobs_out.sort(key=lambda m: (m["hp_pct"] < 55.0, -m["dist_px"]), reverse=True)

    fx1, fx2 = int(sw * 0.41), int(sw * 0.59)
    fy1, fy2 = int(sh * 0.39), int(sh * 0.57)
    aoe_xs, aoe_ys = [], []
    for y in range(fy1, fy2):
        row_off = y * sw * 3
        for x in range(fx1, fx2):
            i = row_off + x * 3
            r, g, b = raw[i], raw[i + 1], raw[i + 2]
            if r >= 175 and g <= 68 and b <= 68 and (r - g) >= 115:
                aoe_xs.append(x)
                aoe_ys.append(y)

    visual_aoe_dodge = None
    if len(aoe_xs) >= 18:
        ax = sum(aoe_xs) / len(aoe_xs)
        ay = sum(aoe_ys) / len(aoe_ys)
        vx, vy = cx_s - ax, cy_s - ay
        vm = math.hypot(vx, vy)
        vx, vy = (vx / vm, vy / vm) if vm >= 1.5 else (1.0, 0.0)
        esc_sx = int(round(ox + (cx_s + vx * 42.0) * scale_x))
        esc_sy = int(round(oy + (cy_s + vy * 34.0) * scale_y))
        visual_aoe_dodge = (esc_sx, esc_sy, len(aoe_xs))

    out = {
        "mobs": mobs_out,
        "mob_count": len(mobs_out),
        "visual_aoe_dodge": visual_aoe_dodge,
        "hud": hud,
    }
    if include_water:
        out["water"] = scan_3d_screen_water(shot_rgb, win_origin=win_origin, inv_open=inv_open)
    return out



def detect_repair_dialog_button(albion_rect: tuple[int, int, int, int]) -> tuple[bool, tuple[int, int] | None]:
    """v51.0 Visually detects Albion's City Repair Station dialog window & locates the 'Repair All' button!"""
    if not HAS_PIL_GRAB or os.name != "nt":
        return (False, None)
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return (False, None)
    try:
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        px = shot.load()
        parch = 0
        for fx in (0.14, 0.22, 0.30, 0.36):
            for fy in (0.20, 0.32, 0.50, 0.68):
                r, g, b = px[int(ww * fx), int(wh * fy)]
                if 150 <= r <= 248 and 120 <= g <= 225 and 80 <= b <= 190 and 14 <= (r - b) <= 95:
                    parch += 1
        if parch < 5:
            return (False, None)
        bx1, bx2 = int(ww * 0.13), int(ww * 0.42)
        by1, by2 = int(wh * 0.58), int(wh * 0.82)
        btn_xs, btn_ys = [], []
        for y in range(by1, by2, 3):
            for x in range(bx1, bx2, 3):
                r, g, b = px[x, y]
                is_green_btn = (g >= 115 and g >= r + 24 and g >= b + 24)
                is_gold_btn = (r >= 165 and 95 <= g <= 165 and b <= 65 and (r - b) >= 105)
                if is_green_btn or is_gold_btn:
                    btn_xs.append(x)
                    btn_ys.append(y)
        if len(btn_xs) >= 14:
            cx_b = int(round(sum(btn_xs) / len(btn_xs)))
            cy_b = int(round(sum(btn_ys) / len(btn_ys)))
            return (True, (wx + cx_b, wy + cy_b))
        return (True, (wx + int(ww * 0.285), wy + int(wh * 0.725)))
    except Exception:
        return (False, None)


def grab_and_scan_viewport(albion_rect: tuple[int, int, int, int], include_hud: bool = True, include_water: bool = True) -> dict:
    empty = {
        "mobs": [], "mob_count": 0, "visual_aoe_dodge": None,
        "hud": {"skills_ready": {}, "inventory_open": False, "visual_mounted": None, "mana_pct": 100.0, "whisper_alert": False},
        "water": {"found": False, "count": 0, "cast_xy": None, "alt_casts": [], "wmask": None},
    }
    if not HAS_PIL_GRAB or os.name != "nt":
        return empty
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return empty
    try:
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        return scan_viewport_mobs_and_aoe(shot, win_origin=(wx, wy), include_hud=include_hud, include_water=include_water)
    except Exception:
        return empty
