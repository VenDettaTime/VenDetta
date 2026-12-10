import ctypes
import json
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import requests
import websocket
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QPointF, QRect, QRectF
from PySide6.QtGui import (
    QColor, QFont, QIcon, QImage, QPainter, QPen, QBrush, QPixmap,
    QPainterPath, QPolygonF, QLinearGradient, QRadialGradient,
    QShortcut, QKeySequence, QTransform
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QFrame, QPlainTextEdit, QSizeGrip,
    QCheckBox, QSlider, QComboBox, QSpinBox, QScrollArea, QTabWidget,
    QLineEdit, QFileDialog, QProgressBar
)

from sovereign_audio import TacticalAudioEngine, compute_direction_label, compute_direction_en
from sovereign_evolution import SelfEvolvingEngine, MAP_BASE_URLS, webp_bytes_to_png_file
from sovereign_zone_advisor import SmartSoloZoneAdvisor, GOAL_OPTIONS, CITY_OPTIONS
from sovereign_updater import IncrementalOTAUpdater, APP_VERSION
from sovereign_plugins import PluginManager
from sovereign_trip_ledger import TripProfitLedger
import queue
import publish_update
import download_all_maps
from sovereign_superhero import SuperHeroBrain, ALL_BUILDS
from sovereign_market import LiveMarketRefiner
from sovereign_bidi import fix_bidi, install_qt_bidi_hook
from sovereign_profile_api import OfficialAccountProfileFetcher
from sovereign_map_hd import enhance_map_image, MAP_QUALITY_PRESETS
import difflib
from sovereign_screen_reader import scan_albion_screen_profile, quick_check_inventory_open, read_minimap_zone_and_char_ocr
from sovereign_auto_map import grab_and_capture_m_map, grab_window_shot, is_albion_m_map_open
from sovereign_ai_brain import SelfEvolvingAIBrain
from sovereign_diagnostics import DIAG
from sovereign_bz_uncatchable import UncatchableBZEngine
from sovereign_caerleon_bm import CAERLEON_ROUTES, ROYAL_CITIES, TRANSPORT_MOUNTS, CaerleonBMScanner, get_transport_gear_plan
from sovereign_xor_solver import PacketXorSolver, run_synthetic_xor_benchmark
from sovereign_patch_adapt import GamePatchSelfHealer
from sovereign_full_audit import run_deep_full_audit, auto_fix_detected_issues
from sovereign_map_calibrator import compute_map_affine_coeffs, calibrate_map_orientation_against_minimap
from sovereign_pvp_tactics import (
    WEAPON_PROFILES, UniqueEntityAlertTracker, AuthenticFullPacketDemo,
    compute_screen_angle_rad, estimate_gear_silver_fast, evaluate_pvp_counter, infer_weapon_family, run_full_self_tests,
)
from sovereign_faction_zvz import (
    FACTION_META,
    PRE_CLAP_SPELL_KEYWORDS,
    ROLE_BADGE,
    FactionZvZEngine,
    classify_zvz_role,
    is_hostile_faction_player,
    resolve_self_faction_id,
)
from sovereign_cleaner import clean_stale_update_data
from sovereign_game_files import FastGrowthAccelerator
from sovereign_autofarm import HumanAutoFarmEngine, DEFAULT_AUTOFARM_CFG
from sovereign_hacker_suite import StrategicIntelEngine

if getattr(sys, "frozen", False):
    BASE = Path(sys.executable).resolve().parent
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE)).resolve()
else:
    BASE = Path(__file__).resolve().parent
    BUNDLE_DIR = BASE

def _resolve_data_dir() -> Path:
    candidates = [
        BASE / "assets_data",
        BUNDLE_DIR / "assets_data",
        BASE / "_internal" / "assets_data",
        BASE / "web" / "ao-bin-dumps",
        BUNDLE_DIR / "web" / "ao-bin-dumps",
    ]
    for c in candidates:
        if (c / "zones.json").exists():
            return c
    for c in candidates:
        if c.exists():
            return c
    d = BASE / "assets_data"
    d.mkdir(exist_ok=True)
    return d

def _resolve_res_dir(data_dir: Path) -> Path:
    candidates = [
        data_dir / "Resources",
        BASE / "assets_data" / "Resources",
        BUNDLE_DIR / "assets_data" / "Resources",
        BASE / "_internal" / "assets_data" / "Resources",
        BASE / "web" / "images" / "Resources",
    ]
    for c in candidates:
        if c.exists() and any(c.iterdir()):
            return c
    return data_dir / "Resources"

def _resolve_asset_file(filename: str) -> Path:
    for c in (BASE / "assets" / filename, BUNDLE_DIR / "assets" / filename, BASE / "_internal" / "assets" / filename):
        if c.exists():
            return c
    return BASE / "assets" / filename

def _resolve_plugins_dir() -> Path:
    for c in (BASE / "plugins", BUNDLE_DIR / "plugins", BASE / "_internal" / "plugins"):
        if c.exists() and any(c.glob("*.py")):
            return c
    d = BASE / "plugins"
    d.mkdir(exist_ok=True)
    return d

ENGINE_PORT = 19777
ENGINE_EXE_NAME = "SovereignEngine.exe"
DATA_DIR = _resolve_data_dir()
RES_DIR = _resolve_res_dir(DATA_DIR)
MAPS_CACHE_DIR = BASE / "maps_cache"
MAPS_CACHE_DIR.mkdir(exist_ok=True)
ITEMS_CACHE_DIR = BASE / "items_cache"
ITEMS_CACHE_DIR.mkdir(exist_ok=True)
REPLAYS_DIR = BASE / "replays"
REPLAYS_DIR.mkdir(exist_ok=True)
ALBION_RENDER_ITEM_URL = "https://render.albiononline.com/v1/item/{name}.png?size=48"

HOTSPOTS_FILE = BASE / "hotspots_db.json"
AMBUSH_FILE = BASE / "ambush_db.json"
LAYOUT_FILE = BASE / "sovereign_layout.json"
SETTINGS_FILE = BASE / "sovereign_settings.json"

GANKER_KEYWORDS = (
    "BEARPAWS", "DOUBLEBLADED", "FIEND", "GRAVEGUARD", "CLAWPAIR",
    "BLOODLETTER", "CARVING", "DUALSWORD", "DUSKWEAVER", "DEATHGIVERS",
    "1H_DAGGER", "DAGGERPAIR", "QUARTERSTAFF", "FROSTSTAFF", "1H_CURSED",
    "WHISPERING", "WARBOW", "ASSASSIN_JACKET",
    "GRAILSEEKER", "PROWLING", "SWIFTCLAW", "DIREWOLF", "PANTHER", "HUSKY",
    "MORGANA_RAVEN", "SPECTER_SHOES", "UNDEAD", "POLEHAMMER", "SHAPESHIFTER",
    "TWIN_SLAYERS", "1H_FROST", "GLACIAL", "BLACKMONK", "CURSED"
)
GATHERER_KEYWORDS = (
    "GATHERER", "HARVESTER", "SKINNER", "QUARRIER", "LUMBERJACK", "MINER", "FISHERMAN",
    "BACKPACK_GATHERER", "MOUNT_OX", "MOUNT_BOAR", "MOUNT_BEAR", "MOUNT_STAG", "MOUNT_MOOSE",
    "SICKLE", "SKINNINGKNIFE", "PICKAXE", "WOODAXE", "STONEHAMMER"
)
PREY_KEYWORDS = ("MOUNT_MULE", "T3_", "T4_")
INVIS_SPELL_KEYWORDS = ("INVIS", "AMBUSH", "UNDEAD", "STEALTH", "VANISH")

# Key enemy cooldown keywords -> (short_tag, duration_seconds)
COOLDOWN_SPELLS = (
    ("PURGE", "Purge", 30.0),
    ("RETALIATE", "Reflect", 20.0),
    ("REFLECT", "Reflect", 20.0),
    ("FIEND_COWL", "Purge", 30.0),
    ("DISPEL", "Purge", 30.0),
    ("UNDEAD", "Undead", 90.0),
    ("SPRINT", "Boots", 25.0),
    ("WANDERLUST", "Boots", 45.0),
    ("FLEE", "Boots", 35.0),
    ("DASH", "Dash", 20.0),
    ("BEARPAWS", "E-Skill", 22.0),
    ("BLOODLETTER", "E-Skill", 24.0),
)

# Exact Albion Photon Operation & Event Codes (Verified against internal/photon/eventcodes.go)
OP_JOIN = 2
OP_MOVE = 22
OP_MOVE_LEGACY = 21
OP_CHANGE_CLUSTER = 41
OP_HARVEST_START = 52
OP_HARVEST_CANCEL = 53
OP_MOUNT = 199
OP_MOUNT_CANCEL = 200
OP_FISHING_START = 316
OP_FISHING_CASTING = 317
OP_FISHING_CAST = 318
OP_FISHING_CATCH = 319
OP_FISHING_FINISH = 322
OP_FISHING_CANCEL = 323
OP_AUCTION_GET_OFFERS = 81
OP_AUCTION_GET_REQUESTS = 82
OP_GOLD_MARKET_OPS = (240, 241, 242, 243, 248, 250)

EV_LEAVE = 1
EV_MOVE = 3
EV_TELEPORT = 4
EV_FORCED_MOVEMENT = 140
EV_FORCED_MOVEMENT_FIXED = 710
EV_TREASURE_CHEST_USING_START = 279
EV_HEALTH_UPDATE = 6
EV_HEALTH_UPDATES = 7
EV_ENERGY_UPDATE = 8
EV_ACTIVE_SPELL_EFFECTS_UPDATE = 11
EV_REGEN_HEALTH_CHANGED = 91
EV_REGEN_ENERGY_CHANGED = 92
EV_REGEN_MOUNT_HEALTH_CHANGED = 93
EV_REGEN_HEALTH_ENERGY_COMBO = 95
EV_SPELL_COOLDOWN_UPDATE = 249
EV_IN_COMBAT_STATE_UPDATE = 277
EV_MOUNT_HEALTH_UPDATE = 312
EV_OVERLOAD_MODE_UPDATE = 332
EV_CAST_START = 14
EV_CAST_CANCEL = 16
EV_CAST_FINISHED = 18
EV_CAST_SPELL = 19
EV_NEW_LOOT = 98
EV_NEW_SPELL_EFFECT_AREA = 113
EV_UPDATE_SPELL_EFFECT_AREA = 114
EV_CAST_HIT = 21
EV_CAST_HITS = 22
EV_INVENTORY_PUT = 26
EV_INVENTORY_DELETE = 27
EV_INVENTORY_STATE = 28
EV_NEW_CHARACTER = 29
EV_NEW_EQUIPMENT_ITEM = 30
EV_NEW_SIMPLE_ITEM = 32
EV_NEW_JOURNAL_ITEM = 35
EV_SIMPLE_HARVEST_SINGLE = 38
EV_TAKE_SILVER = 62
EV_CHANGE_EQUIPMENT = 5
EV_CRAFTING_FOCUS = 10
EV_INVENTORY_STATE = 28
EV_UPDATE_MONEY = 81
EV_UPDATE_FAME = 82
EV_UPDATE_LP = 83
EV_UPDATE_RESPEC = 84
EV_UPDATE_FACTION = 86
EV_DURABILITY_CHANGED = 97
EV_KNOCKED_DOWN = 165
EV_FISHING_START = 354
EV_FISHING_CAST = 355
EV_FISHING_CATCH = 356
EV_FISHING_FINISHED = 357
EV_FISHING_CANCEL = 358
EV_FISHING_MINIGAME = 361
EV_GUILD_PLAYER_UPDATED = 104
EV_CHARACTER_STATS = 142
EV_FULL_ACHIEVEMENTS = 150
EV_ACHIEVEMENT_PROGRESS = 152
EV_GOLD_PURCHASED = 289
EV_JOURNAL_FULL = 291
EV_EST_MARKET_VALUE = 465
EV_FACTION_ENLISTMENT = 482
EV_MIGHT_FAVOR = 496
EV_JOURNAL_CLAIMABLE = 601
EV_SAFE_RETURN_PORTAL = 607
EV_SIMPLE_HARVEST_LIST = 39
EV_NEW_HARVEST = 40
EV_NEW_BUILDING = 45
EV_HARVEST_CHANGE = 46
EV_REPAIR_BUILDING_INFO = 50
EV_MOB_CHANGE_STATE = 47
EV_HARVEST_START = 59
EV_HARVEST_CANCEL = 60
EV_HARVEST_FINISHED = 61
EV_EQUIP_CHANGED = 90
EV_NEW_TREASURE_CHEST = 117
EV_NEW_MOB = 123
EV_NEW_MATCH_CHEST = 135
EV_KILL_HISTORY = 143
EV_DEATH_HISTORY = 144
EV_KNOCKDOWN_HISTORY = 145
EV_MOUNTED = 210
EV_MOUNT_START = 211
EV_MOUNT_CANCEL = 212
EV_NEW_TRAVELPOINT = 213
EV_NEW_MOUNT_OBJECT = 311
EV_CHEST_USING_START = 279
EV_NEW_HELLGATE_EXIT = 250
EV_NEW_PORTAL_ENTRANCE = 322
EV_NEW_PORTAL_EXIT = 323
EV_NEW_DUNGEON_EXIT = 324
EV_NEW_TUNNEL_EXIT = 524
EV_MOVEMENT_RATE = 326
EV_MINIMAP_ZERGS = 328
EV_NEW_FISHING_ZONE = 360
EV_FLAG_CHANGE = 364
EV_MATCH_CHEST_START = 378
EV_NEW_LOOT_CHEST = 392
EV_LOOT_CHEST_OPENED = 394
EV_NEW_SHRINE = 396
EV_UPDATE_SHRINE = 397
EV_RED_ZONE_PLAYERS = 476
EV_MISTS_JOINED_INFO = 521
EV_MIST_EXITS = (520, 522, 523, 525, 527, 528, 537, 538)
EV_MISTS_WISP_STATE = 526
EV_MISTS_ENTRANCE_CHANGED = 531
EV_NEW_CAGED_OBJECT = 532
EV_CAGED_STATE_UPDATED = 533
EV_NEW_HUNT_TRACK = 558
EV_HUNT_TRACK_USED = 561
EV_MINIMAP_HUNT_TRACKS = 563
EV_LEAVE_PROTECTION = 670

DEFAULT_SETTINGS = {
    # Stream-Proof & Stealth
    "stream_proof": True,
    "stream_hide_dashboard": False,
    "stream_mute_audio": False,      # v15.0 FIX: Keep tactical audio alerts active!
    "smart_idle_fps": True,
    "zero_fps_drop_mode": True,      # v58.3: Zero-FPS-Drop Engine (30Hz radar, dirty-only full-screen arrows, below-normal CPU priority!)
    "notify_peaceful_passers": True, # v59.0: Calm info banner & soft voice for Gatherers ("Gatherer passing") & Passersby ("Player passing")!
    "show_smart_loot_route": True,   # v59.5: Golden numbered 1->2->3 shortest route connecting top high-value resources!
    "show_mob_aoe_leash": True,      # v59.5: Pre-visual AoE dodge circles + 26m Boss/Champion leash ring!
    "auto_adapt_game_patches": True, # v59.5: Auto-adapts EventCodes, OpCodes & DB dumps on every Albion Online update!
    "auto_hide_on_alttab": True,     # Auto-hide overlay when Albion Online is not foreground
    # Radar & Crystal-Clear 85m Tactical Scope (Zero Drift + 5.7x Visibility right above Minimap!)
    "shape": "square",               # Classic OpenRadar Rounded-Square (27% MORE visible map area!)
    "camera_mode": "player_center",  # Player locked dead-center -> 1:1 OpenRadar motion!
    "minimap_iso_squash": False,     # Pure 1:1 360° distances (auto-enabled only on F2 Full-Zone M-Map)
    "minimap_y_ratio": 0.727,
    "map_angle": 135,                # LOCKED Pure OpenRadar Core Matrix (+135° + flip_x=True: rx=(dx+dy)/√2, ry=(dx-dy)/√2)
    "flip_x": True,                  # Exact OpenRadar hX=-dx, hY=+dy rotated by -135° -> 1:1 Albion World Match!
    "flip_map_y": False,
    "map_bg_mode": "auto",           # v61.2: "auto" | "square" | "diamond" (48-state auto-calibrated!)
    "map_bg_rot_deg": 270,           # Static map rotation (0/90/180/270)
    "map_bg_flip_x": False,          # Optional horizontal mirror toggle
    "map_bg_scale": 1.0,             # v61.2: 0.85 / 1.00 / 1.20 bounds-scale calibration (fixes -415 vs -500 PNG packs!)
    "show_native_cluster_terrain": False, # v61.5: Optional cluster.bin overlay (off by default so clean HD maps stay crisp!)
    "glass_mode": False,             # Clean tactical lens with Real Albion Map Background!
    "show_ingame_side_hud": False,   # Zero Clutter on Screen 1 — full stats stay on Monitor 2!
    "map_brightness": 0.88,          # v53.2: Crisp balanced map contrast so resource icons pop off every biome!
    "map_quality": "ultra_vivid",    # v26.0: "ultra_vivid" | "crisp_classic" | "dark_tactical"
    "op_join_silver_key": "",        # v26.0: Auto-calibrated OP_JOIN Silver param key (future-proof!)
    "op_join_gold_key": "",          # v26.0: Auto-calibrated OP_JOIN Gold param key
    "show_motion_trail": False,
    "show_target_guide": True,
    "auto_sync_map_on_m": False,     # v62.5: Off by default so pressing N NEVER corrupts clean maps with 3D screenshots! (Use F12 if desired)
    "auto_sync_profile_on_i": True,  # v28.0: Pressing I (Inventory) in Albion auto-reads Name, IP, Silver, Gold & Bag!
    "builds_on_monitor2_only": True, # v30.0: Keep Screen 1 zero-clutter! Show full passing player builds on Monitor 2!
    "ui_rev": 640,
    "max_tier": 8,
    "monitor2_mode": False,          # v24.0: Keep radar permanently visible on Monitor 2 even on Alt+Tab!
    "focus_mode": "dual",            # v24.0: "dual" | "fame" (F6) | "money" (F7) | "mists" | "caerleon" (F5)
    "single_focus": "all",           # v24.0: "all" | "hide" | "fiber" | "ore" | "log" | "rock" | "mists" | "tracks"
    "calm_gatherer_callout": True,   # Reassures "Gatherer nearby, safe" instead of Ganker alarm!
    "mouse_heading_sync": False,     # Pure OpenRadar Fixed Center Dot (zero spinning confusion!)
    "auto_self_align": False,        # v53.2 LOCKED: Albion isometric camera is permanently 135° + flip_x=True (zero drift!)
    "vendetta_radar_sweep": False,   # Clean unobstructed view of the Real Albion Map!
    "show_resource_clusters": True,  # Glowing Silver Rings around nearby resource clusters!
    "show_tracks": True,             # Solo/Group Hunting Tracks (Tracking footprints EV 558)!
    "show_player_gear_icons": True,  # Visual Albion Gear Icons (Weapon/Armor/Mount) on Player Cards!
    "show_map_labels": False,        # v20.2: Crisp icon-first map (zero center label clutter; full Arabic stays in Target Bar!)
    "custom_maps_dir": "",           # Optional linked local OpenRadar Maps/ folder (auto-detected too!)
    "pro_sniper_mode": False,        # v29.0: Show ALL real resource icons clearly (T4+ & .1-.4) — NEVER hide nodes!
    "color_theme": "midnight_comfort",
    "zone_mode_override": "auto",
    "zoom": 0.88,                    # v20.2: OpenRadar golden tactical zoom (~3.0 px/m) — spreads icons cleanly!
    "icon_scale": 1.08,
    "opacity": 0.98,
    "show_map_bg": True,
    "show_grid": False,
    "show_zone_info": True,          # Crisp bottom Zone + Threat badge (just like Demo!)
    "auto_scale_filters": True,      # Auto-adapts Silver & Fame filters for T4-T5 vs T6-T8 zones!
    "show_compact_threat_strip": True,  # Compact 85m Ganker/Player ribbon under radar (works even when X/Y encrypted!)
    "show_legend": False,
    "show_living_resources": True,
    "show_res_names": False,
    "show_hotspots": True,
    "show_golden_route": False,
    "show_ambush_heatmap": True,
    "show_escape_route": True,
    "show_hitboxes": True,
    "show_intercept_arrows": True,
    "show_jackpot_laser": True,
    "show_respawn_rings": True,
    "show_zone_memory": False,       # v15.0 FIX: Never keep ghost/taken nodes outside 95m range!
    "show_count": True,
    "show_distance": False,
    "min_silver_value": 0,           # v29.0: 0 = show ALL resources of your chosen Tier (never drop valid nodes!)
    "anti_overlap": False,           # v53.2 PINPOINT EXACT: draw every resource at its exact (x,y) coordinate with zero merge shift!
    "premium_target_silver": 28000000,  # Europe Server Premium price (~28M Silver)
    # Solo Survival & Combat IQ (ZERO Guild Clutter!)
    "detect_players": True,
    "show_hostile": True,
    "show_faction": True,
    "show_passive": True,
    "show_ip": True,
    "show_hp_bars": True,
    "show_invis_ghost": True,
    "show_dismount_timer": True,
    "show_enemy_cooldowns": True,
    "show_zerg_blobs": True,
    "show_gate_camp_bubble": True,
    "show_chest_contested": True,
    "show_mount_up_alert": True,
    "show_dps_meter": True,
    "show_juicy_loot": True,
    "show_top_banner": True,
    "show_edge_flash": False,
    "sound_enabled": True,
    "voice_callouts": True,
    "my_ip": 1150,
    "my_ip_locked": False,           # v61.3: When True (manual or I-screen OCR), base-only gear math NEVER overwrites your real IP with Spec!
    "kos_blacklist": "",
    "bz_zero_trust": True,           # v52.0: In Black Zone / Lethal Mists / Roads, ANY non-ally player (incl. Naked Scouts!) = threat!
    "ally_whitelist": "",            # v52.0: Comma-separated friendly Guild / Alliance / Player names (never trigger BZ escape!)
    "bz_deadman_switch": True,       # v52.0: In Red/Black, instant stop+mount alarm if packets freeze >= 2.8s!
    "faction_zvz_enabled": False,    # v53.0: Faction ZvZ War-Room Mode (0-Clicks Radar + Bomb/Flank/Tank/Clump/3rd-Party!)
    "zvz_my_faction": "auto",        # "auto" | "martlock" | "lymhurst" | "bridgewatch" | "thetford" | "fort_sterling" | "caerleon"
    "zvz_bomb_alerts": True,         # Bomb Squad Fingerprint + Mass Invis Bomb + Pre-Clap Defensive Alert!
    "zvz_tank_rings": True,          # Draw 20m Engage Tank jump-range circles!
    "zvz_tactical_alerts": True,     # Mass Dismount Wave + Flank + Straggler + Clump + 3rd-Party + Loot-Rat Trap!
    "zvz_priority_only": True,       # Auto Priority-Only filtering when >=25 players are nearby!
    "zvz_hide_allies": True,         # Dim/hide normal friendly faction players (keep Healers visible!)
    "zvz_zero_lag_mode": True,       # Hide mobs/resources/trails automatically in 25+ player ZvZ fights!
    "zvz_transport_escort": False,   # Faction Heart Transport 55m forward choke-point ambush warning!
    "bz_killboard_heat": True,       # v54.0: Live Europe Killboard Heat & Neighbor-Zone Gank Squad Alerts!
    "bz_stalker_alert": True,        # v54.0: Trailing Scout / Stalker shadow detector (30-55m)!
    "bz_fresh_footprints": True,     # v54.0: Draw fresh depleted-node footprints (<45s) of passing players!
    "bz_panic_clean": True,          # v54.0: Auto-hide clutter & mobs the instant a BZ threat appears!
    "bz_mount_tether_ring": True,    # v54.0: Draw 9m safety circle around your dismounted horse (warns >7m)!
    "bz_mob_aggro_rings": False,     # v54.1: Optional 12m mob aggro rings (OFF in Clean Millions mode for zero clutter!)
    "voice_lang": "en",              # v57.0: 100% Offline English Voice (zero timeouts!)
    "weapon_profile": "auto",        # v57.0: Counter rules (auto / dualswords / bow / earthrune / carving / battleaxe / bloodletter)
    "bank_target_silver": 1500000,   # v57.0: Greed-Stop Bank Target (turns radar bar gold at 1.5M!)
    "low_hp_rat_alert": True,        # v57.0: Alerts once when a nearby player drops below 55% HP!
    "auto_sync_profile_on_i": False, # v57.0: Zero-Fake-Data! Never overwrite real packet Silver with buggy OCR!
    "silence_safe_zones": True,      # v58.0: HARD 100% silence in Cities, Blue Zones, Portals, Islands & Hideouts!
    "show_screen_arrows": True,      # v58.1: Full-screen game-edge directional arrows for EACH threat & escape!
    "show_jackpot_screen_arrows": True,
    "elevenlabs_api_key": "",        # v54.3: Optional free ElevenLabs API key for 100% real-human Cairo Egyptian voice!
    "elevenlabs_voice_id": "nPczCjzI2devNBz1zQrb",
    "calm_alerts_mode": True,        # v54.1: Soft chimes, no stressful flashing, chill anti-spam cooldowns!
    "clean_millions_mode": True,     # v54.1: ZERO clutter — shows ONLY Danger + High-Value Money Makers (.1-.4, T6-T8, Abbey, Chests)!
    "caerleon_escort_mode": False,   # v56.0: Dedicated Red-Zone Caerleon Transport Shield (hides resources/mobs, spotlights PKs/Gates/PK Counter!)
    "caerleon_capital": 500000,      # v56.0: Default 200K Silver starting budget for Black Market runs
    # Resources
    "min_tier": 4,
    "ench_0": True,
    "ench_1": True,
    "ench_2": True,
    "ench_3": True,
    "ench_4": True,
    "res_hide": True,
    "res_fiber": True,
    "res_ore": True,
    "res_log": True,
    "res_rock": True,
    "res_matrix": {
        "hide":  {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True},
        "log":   {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True},
        "fiber": {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True},
        "ore":   {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True},
        "rock":  {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True},
    },
    "show_fishing": True,
    # Smart Fame Farm Hunter
    "fame_hunter_mode": True,
    "show_mobs": True,
    "mob_normal": True,
    "mob_champion": True,
    "mob_miniboss": True,
    "mob_boss": True,
    "mob_mist_bosses": True,
    "mob_drones": True,
    "fame_min": 4500,
    "fame_max_hp": 14000,
    "show_fame_laser": True,
    "show_aoe_clusters": True,
    # Chests, Mists & Dungeons
    "show_chests": True,
    "chest_green": True,
    "chest_blue": True,
    "chest_rare": True,
    "chest_legendary": True,
    "show_mists": True,
    "show_abbey": True,
    "show_wisp_cages": True,
    "show_dungeons": True,
    "dung_solo": True,
    "dung_group": True,
    "dung_corrupt": True,
    "dung_hellgate": True,
    # Self-Evolution & Europe Market
    "auto_update_on_launch": True,
    "auto_sync_prices_launch": True,
    "auto_learn_unknowns": True,
    # Smart Solo Zone Advisor & Modular Plugins
    "advisor_goal": "zero_spec_hero",
    "advisor_city": "ALL",
    "disabled_plugins": [],
}

# ================= APEX OBSIDIAN LUXURY THEME =================
THEMES = {
    "midnight_comfort": {
        "name": "🌌 Midnight Comfort (أريح وأشيك تصميم للعين ✅)",
        "bg": "#0E131C", "shell_border": "#263348", "tb1": "#121926", "tb2": "#172030",
        "sb": "#111722", "card": "#151D2B", "card_border": "#253247",
        "kpi1": "#192334", "kpi2": "#121925", "kpi_border": "#334766",
        "text": "#F1F5F9", "muted": "#94A3B8", "accent": "#38BDF8", "accent_hi": "#7DD3FC",
        "accent_dark": "#0284C7", "tab_sel_txt": "#FFFFFF",
        "good": "#22C55E", "good_hi": "#4ADE80", "info": "#38BDF8",
        "input_bg": "#0C111A", "log_bg": "#0A0E16",
        "hud_bg": (14, 19, 28, 228), "hud_border": "#38BDF8",
    },
    "vendetta_crimson": {
        "name": "🎭 VenDetta Crimson Noir (الأصلي الخرافي 🔥)",
        "bg": "#07070B", "shell_border": "#B91C1C", "tb1": "#0B070C", "tb2": "#1D0910",
        "sb": "#0A090F", "card": "#100E16", "card_border": "#331620",
        "kpi1": "#180D14", "kpi2": "#0D0A10", "kpi_border": "#991B1B",
        "text": "#F8FAFC", "muted": "#D1C5CD", "accent": "#EF4444", "accent_hi": "#FF4D6D",
        "accent_dark": "#991B1B", "tab_sel_txt": "#FFFFFF",
        "good": "#22C55E", "good_hi": "#4ADE80", "info": "#FF4D6D",
        "input_bg": "#0C0A11", "log_bg": "#060509",
        "hud_bg": (11, 7, 12, 236), "hud_border": "#EF4444",
    },
    "graphite_pro": {
        "name": "🎨 Graphite Pro (الأوضح والأريح للعين ✅)",
        "bg": "#101318", "shell_border": "#2D3545", "tb1": "#151922", "tb2": "#1C222E",
        "sb": "#12161E", "card": "#171B24", "card_border": "#2A3242",
        "kpi1": "#1C222E", "kpi2": "#141820", "kpi_border": "#3B465C",
        "text": "#F8FAFC", "muted": "#CBD5E1", "accent": "#F59E0B", "accent_hi": "#FCD34D",
        "accent_dark": "#D97706", "tab_sel_txt": "#0F1218",
        "good": "#22C55E", "good_hi": "#4ADE80", "info": "#38BDF8",
        "input_bg": "#12161F", "log_bg": "#0D1016",
        "hud_bg": (16, 20, 28, 226), "hud_border": "#F59E0B",
    },
    "high_contrast": {
        "name": "⚡ High-Contrast Esports (تباين فائق أثناء القتال)",
        "bg": "#090B0E", "shell_border": "#475569", "tb1": "#0E1117", "tb2": "#161B26",
        "sb": "#0C0F14", "card": "#12161F", "card_border": "#384357",
        "kpi1": "#171D29", "kpi2": "#10141D", "kpi_border": "#F59E0B",
        "text": "#FFFFFF", "muted": "#E2E8F0", "accent": "#FACC15", "accent_hi": "#FEF08A",
        "accent_dark": "#EAB308", "tab_sel_txt": "#090B0E",
        "good": "#22C55E", "good_hi": "#86EFAC", "info": "#38BDF8",
        "input_bg": "#0B0E14", "log_bg": "#080A0F",
        "hud_bg": (10, 13, 18, 238), "hud_border": "#FACC15",
    },
    "royal_gold": {
        "name": "🏆 Albion Royal Gold (ذهبي ألبيون الكلاسيكي)",
        "bg": "#110E0B", "shell_border": "#574124", "tb1": "#1A140E", "tb2": "#251C12",
        "sb": "#14100B", "card": "#1B150F", "card_border": "#46351E",
        "kpi1": "#231B12", "kpi2": "#17120C", "kpi_border": "#7A5B2E",
        "text": "#FAF5EB", "muted": "#D8CBB8", "accent": "#E6B85C", "accent_hi": "#F5D58B",
        "accent_dark": "#C48A2C", "tab_sel_txt": "#120D08",
        "good": "#22C55E", "good_hi": "#4ADE80", "info": "#38BDF8",
        "input_bg": "#16110C", "log_bg": "#0E0B08",
        "hud_bg": (20, 15, 10, 228), "hud_border": "#E6B85C",
    },
}


def build_stylesheet(theme_key: str = "midnight_comfort") -> str:
    t = THEMES.get(theme_key, THEMES["midnight_comfort"])
    is_vd = (theme_key == "vendetta_crimson")
    btn_accent_bg = "rgba(220, 38, 38, 0.20)" if is_vd else "rgba(245, 158, 11, 0.18)"
    btn_accent_hover = "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #991B1B, stop:1 #EF4444)" if is_vd else t['accent']
    return f"""
QWidget {{
    background-color: {t['bg']};
    color: {t['text']};
    font-family: 'Segoe UI', Tahoma, sans-serif;
    font-size: 12.5px;
}}
QFrame#WindowShell {{
    background-color: {t['bg']};
    border: 1.5px solid {t['shell_border']};
    border-radius: 14px;
}}
QFrame#TitleBar {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['tb1']}, stop:0.35 {t['tb2']}, stop:0.75 {t['tb2']}, stop:1 {t['tb1']});
    border-bottom: 1.5px solid {t['shell_border']};
    border-top-left-radius: 14px;
    border-top-right-radius: 14px;
}}
QFrame#BrandHero {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t['tb2']}, stop:0.6 {t['kpi1']}, stop:1 {t['bg']});
    border: 1.5px solid {t['shell_border']};
    border-radius: 12px;
}}
QFrame#QuickBar {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['sb']}, stop:0.5 {t['card']}, stop:1 {t['sb']});
    border-bottom: 1px solid {t['card_border']};
}}
QPushButton#QuickPill {{
    background-color: {t['kpi1']};
    color: {t['muted']};
    border: 1px solid {t['card_border']};
    border-radius: 7px;
    padding: 4px 9px;
    font-weight: 800;
    font-size: 11px;
}}
QPushButton#QuickPill:hover {{
    border-color: {t['accent']};
    color: #FFFFFF;
}}
QPushButton#QuickPill:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent_dark']}, stop:1 {t['accent']});
    color: {t['tab_sel_txt']};
    border: 1px solid {t['accent_hi']};
}}
QFrame#UpdateTopStrip {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #14261D, stop:0.5 #173326, stop:1 #14261D);
    border-bottom: 1.5px solid #22C55E;
}}
QFrame#UpdateTopStripWorking {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #152132, stop:0.5 #1A2B42, stop:1 #152132);
    border-bottom: 1.5px solid #38BDF8;
}}
QFrame#Sidebar {{
    background-color: {t['sb']};
    border-right: 1px solid {t['card_border']};
}}
QFrame#Card {{
    background-color: {t['card']};
    border: 1px solid {t['card_border']};
    border-radius: 11px;
}}
QFrame#KpiCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t['kpi1']}, stop:1 {t['kpi2']});
    border: 1px solid {t['kpi_border']};
    border-radius: 11px;
}}
QFrame#PlayerCardGanker {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(220, 38, 38, 0.28), stop:1 rgba(127, 29, 29, 0.14));
    border: 1.5px solid #EF4444;
    border-radius: 10px;
}}
QFrame#PlayerCardJuicy {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(245, 158, 11, 0.26), stop:1 rgba(180, 83, 9, 0.12));
    border: 1.5px solid {t['accent']};
    border-radius: 10px;
}}
QFrame#PlayerCardPrey {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(34, 197, 94, 0.22), stop:1 rgba(21, 128, 61, 0.12));
    border: 1.5px solid #22C55E;
    border-radius: 10px;
}}
QFrame#PlayerCardNeutral {{
    background-color: {t['kpi1']};
    border: 1px solid {t['card_border']};
    border-radius: 10px;
}}
QTabWidget::pane {{
    border: 1px solid {t['card_border']};
    border-radius: 11px;
    background: {t['bg']};
    padding: 5px;
}}
QTabBar::tab {{
    background: {t['card']};
    color: {t['muted']};
    border: 1px solid {t['card_border']};
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 7px 11px;
    margin-right: 3px;
    font-weight: 800;
    font-size: 11.5px;
}}
QTabBar::tab:hover {{
    color: #FFFFFF;
    background: {t['kpi1']};
}}
QTabBar::tab:selected {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent_dark']}, stop:1 {t['accent']});
    color: {t['tab_sel_txt']};
    border-color: {t['accent_hi']};
}}
QProgressBar {{
    background-color: {t['input_bg']};
    border: 1px solid {t['kpi_border']};
    border-radius: 7px;
    text-align: center;
    color: #FFFFFF;
    font-weight: 900;
    font-size: 11px;
    min-height: 18px;
}}
QProgressBar::chunk {{
    border-radius: 6px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #16A34A, stop:0.5 #22C55E, stop:1 #4ADE80);
}}
QLabel#VerPillOk {{
    background-color: rgba(34, 197, 94, 0.18);
    color: #86EFAC;
    border: 1px solid #22C55E;
    border-radius: 10px;
    padding: 2px 9px;
    font-weight: 900;
    font-size: 11px;
}}
QLabel#VerPillUpdating {{
    background-color: rgba(56, 189, 248, 0.22);
    color: #7DD3FC;
    border: 1px solid #38BDF8;
    border-radius: 10px;
    padding: 2px 9px;
    font-weight: 900;
    font-size: 11px;
}}
QLabel#VerPillAvail {{
    background-color: rgba(245, 158, 11, 0.24);
    color: #FDE047;
    border: 1px solid #F59E0B;
    border-radius: 10px;
    padding: 2px 9px;
    font-weight: 900;
    font-size: 11px;
}}
QPushButton#StreamBtn {{
    background-color: {t['kpi1']};
    color: {t['muted']};
    border: 1px solid {t['kpi_border']};
    border-radius: 8px;
    padding: 5px 11px;
    font-weight: 900;
    font-size: 11px;
}}
QPushButton#StreamBtn:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #15803D, stop:1 #22C55E);
    color: #FFFFFF;
    border: 1px solid #86EFAC;
}}
QPushButton#MoveBtn {{
    background: {btn_accent_bg};
    color: #FFFFFF;
    border: 1.5px solid {t['accent']};
    border-radius: 9px;
    padding: 8px 10px;
    font-weight: 900;
}}
QPushButton#MoveBtn:hover {{
    background: {btn_accent_hover};
    border-color: {t['accent_hi']};
}}
QPushButton#MoveBtn:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #14532D, stop:1 #22C55E);
    color: #FFFFFF;
    border: 1.5px solid #86EFAC;
}}
QPushButton#GoldBtn {{
    background: {btn_accent_bg};
    color: {t['text']};
    border: 1px solid {t['accent']};
    border-radius: 8px;
    padding: 7px 10px;
    font-weight: 900;
}}
QPushButton#GoldBtn:hover {{ background: {btn_accent_hover}; color: {t['tab_sel_txt']}; border-color: {t['accent_hi']}; }}
QPushButton#CyanBtn {{
    background-color: rgba(34, 197, 94, 0.18);
    color: #86EFAC;
    border: 1px solid #22C55E;
    border-radius: 8px;
    padding: 6px 10px;
    font-weight: 900;
}}
QPushButton#CyanBtn:hover {{ background-color: #16A34A; color: #FFFFFF; }}
QPushButton#PresetBtn {{
    background-color: {t['kpi1']};
    color: {t['text']};
    border: 1px solid {t['kpi_border']};
    border-radius: 8px;
    padding: 6px 8px;
    font-weight: 800;
    font-size: 11px;
}}
QPushButton#PresetBtn:hover {{ background-color: {t['accent']}; border-color: {t['accent_hi']}; color: {t['tab_sel_txt']}; }}
QPushButton#DangerBtn {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #B91C1C, stop:1 #EF4444);
    color: #FFFFFF;
    border: 1px solid #FCA5A5;
    border-radius: 8px;
    padding: 7px 10px;
    font-weight: 900;
}}
QPushButton#SecBtn {{
    background-color: {t['kpi1']};
    color: {t['muted']};
    border: 1px solid {t['card_border']};
    border-radius: 8px;
    padding: 5px 10px;
    font-weight: 700;
    font-size: 11.5px;
}}
QPushButton#SecBtn:hover {{ border-color: {t['accent']}; color: #FFFFFF; }}
QPushButton#CopyBtn {{
    background-color: {btn_accent_bg};
    color: {t['accent_hi']};
    border: 1px solid {t['accent']};
    border-radius: 6px;
    padding: 3px 8px;
    font-weight: 800;
    font-size: 11px;
}}
QPushButton#CopyBtn:hover {{ background-color: {t['accent']}; color: {t['tab_sel_txt']}; }}
QPushButton#WinBtn, QPushButton#WinClose {{
    background: transparent; border: none; color: {t['muted']}; font-weight: 800; border-radius: 6px;
}}
QPushButton#WinBtn:hover {{ background: {t['kpi1']}; color: #FFFFFF; }}
QPushButton#WinClose:hover {{ background: #DC2626; color: #FFFFFF; }}
QComboBox, QSpinBox, QLineEdit {{
    background-color: {t['input_bg']}; color: {t['text']}; border: 1px solid {t['kpi_border']};
    border-radius: 7px; padding: 4px 10px; font-weight: 700; font-size: 11.5px; min-height: 26px;
}}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background-color: {t['card']}; color: {t['text']}; selection-background-color: {t['accent']};
    selection-color: {t['tab_sel_txt']}; border: 1px solid {t['kpi_border']};
}}
QCheckBox {{ font-size: 12px; font-weight: 700; color: {t['text']}; spacing: 7px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1.5px solid {t['kpi_border']}; background: {t['input_bg']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border: 1.5px solid {t['accent_hi']}; }}
QSlider::groove:horizontal {{ height: 6px; background: {t['card_border']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t['accent_dark']}, stop:1 {t['accent']}); border-radius: 3px; }}
QSlider::handle:horizontal {{ background: #FFFFFF; border: 2.5px solid {t['accent_hi']}; width: 14px; margin: -5px 0; border-radius: 8px; }}
QScrollBar:vertical {{ background: {t['bg']}; width: 8px; margin: 2px; border-radius: 4px; }}
QScrollBar::handle:vertical {{ background: {t['kpi_border']}; min-height: 28px; border-radius: 4px; }}
QScrollBar::handle:vertical:hover {{ background: {t['accent']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QPlainTextEdit#LogBox {{
    background-color: {t['log_bg']}; color: {t['muted']}; border: 1px solid {t['card_border']};
    border-radius: 9px; font-family: 'Consolas', monospace; font-size: 11.5px; padding: 6px;
}}
"""

STYLE = build_stylesheet("vendetta_crimson")


def set_win32_clickthrough(hwnd: int, enable: bool):
    if os.name != "nt" or not hwnd:
        return
    try:
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x80000
        WS_EX_TRANSPARENT = 0x20
        u32 = ctypes.windll.user32
        style = u32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style = (style | WS_EX_LAYERED | WS_EX_TRANSPARENT) if enable else (style & ~WS_EX_TRANSPARENT)
        u32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass


def set_win32_stream_proof(hwnd: int, enable: bool) -> bool:
    """True Windows 10/11 Stream-Proof Protection via SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)."""
    if os.name != "nt" or not hwnd:
        return False
    try:
        WDA_NONE = 0x00000000
        WDA_EXCLUDEFROMCAPTURE = 0x00000011
        res = ctypes.windll.user32.SetWindowDisplayAffinity(int(hwnd), WDA_EXCLUDEFROMCAPTURE if enable else WDA_NONE)
        return bool(res)
    except Exception:
        return False


def kill_old_engines():
    if os.name != "nt":
        return
    for proc_name in ("SovereignEngine.exe", "NetMonSvc.exe", "OpenRadar.exe", "OpenRadar-windows-amd64.exe"):
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", proc_name],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception:
            pass


def get_albion_window_rect() -> tuple[int, int, int, int] | None:
    """Finds Albion Online game window client rect (x, y, w, h) on Windows without touching memory."""
    if os.name != "nt":
        return None
    try:
        u32 = ctypes.windll.user32
        hwnd = u32.FindWindowW(None, "Albion Online Client")
        if not hwnd:
            hwnd = u32.FindWindowW("UnityWndClass", None)
        if not hwnd or not u32.IsWindowVisible(hwnd):
            return None

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        rc = RECT()
        if not u32.GetClientRect(hwnd, ctypes.byref(rc)):
            return None
        pt = POINT(rc.left, rc.top)
        u32.ClientToScreen(hwnd, ctypes.byref(pt))
        cw = rc.right - rc.left
        ch = rc.bottom - rc.top
        if cw >= 640 and ch >= 400:
            return (int(pt.x), int(pt.y), int(cw), int(ch))
    except Exception:
        pass
    return None


_FG_CACHE_TS: float = 0.0
_FG_CACHE_TITLE: str = ""


def set_low_cpu_priority():
    """Sets BELOW_NORMAL_PRIORITY_CLASS on Windows so Albion-Online.exe ALWAYS gets CPU priority first (0 FPS drops!)."""
    if os.name != "nt":
        return
    try:
        k32 = ctypes.windll.kernel32
        h = k32.GetCurrentProcess()
        k32.SetPriorityClass(h, 0x00004000)  # BELOW_NORMAL_PRIORITY_CLASS
    except Exception:
        pass


def is_albion_foreground(own_titles: tuple[str, ...] = ("VenDetta", "Sovereign")) -> bool:
    """v58.3 Cached Foreground Checker (350ms TTL -> cuts Win32 API calls by 80% across all overlays!)."""
    global _FG_CACHE_TS, _FG_CACHE_TITLE
    if os.name != "nt":
        return True
    try:
        now_f = time.monotonic()
        if (now_f - _FG_CACHE_TS) >= 0.35:
            u32 = ctypes.windll.user32
            hwnd = u32.GetForegroundWindow()
            if not hwnd:
                _FG_CACHE_TITLE = "albion"
            else:
                buf = ctypes.create_unicode_buffer(256)
                u32.GetWindowTextW(hwnd, buf, 256)
                _FG_CACHE_TITLE = (buf.value or "").lower()
            _FG_CACHE_TS = now_f
        t_low = _FG_CACHE_TITLE
        if "albion" in t_low:
            return True
        if own_titles and any(t.lower() in t_low for t in own_titles):
            return True
        return False
    except Exception:
        return True


def get_live_mouse_steer_angle() -> tuple[float | None, bool]:
    """Reads live cursor angle (radians, screen coords: 0=Right, +pi/2=Down) from Albion center to cursor.
    Works continuously on mouse HOVER (no click required!) — Pure Win32 cursor query, ZERO memory access!
    Returns (angle_rad, is_steering_button_down)."""
    if os.name != "nt":
        return (None, False)
    try:
        u32 = ctypes.windll.user32
        win = get_albion_window_rect()
        if not win:
            return (None, False)
        wx, wy, ww, wh = win

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = POINT()
        if not u32.GetCursorPos(ctypes.byref(pt)):
            return (None, False)

        # Cursor must be inside the Albion game window
        rx = pt.x - wx
        ry = pt.y - wy
        if rx < 0 or rx > ww or ry < 0 or ry > wh:
            return (None, False)

        dx = rx - (ww * 0.5)
        dy = ry - (wh * 0.5)
        if math.hypot(dx, dy) < 14.0:
            return (None, False)

        rbtn = bool(u32.GetAsyncKeyState(0x02) & 0x8000)
        lbtn = bool(u32.GetAsyncKeyState(0x01) & 0x8000)
        return (math.atan2(dy, dx), (rbtn or lbtn))
    except Exception:
        return (None, False)


def solve_best_albion_matrix_multi(segments: list[tuple[float, float, float]]) -> tuple[int, bool, float]:
    """Tests all 8 dihedral (angle, flip_x) matrices across 2+ non-collinear movement segments (L-turn).
    Eliminates reflection ambiguity 100% — ONLY the single true matrix has ~0 deg error on both segments!"""
    best = (-135, False, 9999.0)
    for flip_x in (False, True):
        for ang in (-135, -45, 45, 135):
            r = math.radians(ang)
            ca, sa = math.cos(r), math.sin(r)
            tot_err = 0.0
            for dx_w, dy_w, target_rad in segments:
                rx = dx_w * ca - dy_w * sa
                ry = dx_w * sa + dy_w * ca
                if flip_x:
                    rx = -rx
                got_deg = math.degrees(math.atan2(ry, rx))
                t_deg = math.degrees(target_rad)
                tot_err += abs((got_deg - t_deg + 180.0) % 360.0 - 180.0)
            avg_err = tot_err / max(1, len(segments))
            if avg_err < best[2]:
                best = (ang, flip_x, avg_err)
    return best


def eval_albion_matrix_error(segments: list[tuple[float, float, float]], ang: int, flip_x: bool) -> float:
    """Returns mean angular error (degrees) of matrix (ang, flip_x) across recorded (dx_w, dy_w, mouse_rad) segments."""
    r = math.radians(ang)
    ca, sa = math.cos(r), math.sin(r)
    tot = 0.0
    for dx_w, dy_w, target_rad in segments:
        rx = dx_w * ca - dy_w * sa
        ry = dx_w * sa + dy_w * ca
        if flip_x:
            rx = -rx
        got_deg = math.degrees(math.atan2(ry, rx))
        t_deg = math.degrees(target_rad)
        tot += abs((got_deg - t_deg + 180.0) % 360.0 - 180.0)
    return tot / max(1, len(segments))


def is_port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.1):
            return True
    except OSError:
        return False


class GameDatabases:
    """Offline + Self-Evolving Albion Database with Live Europe Market Prices."""

    def __init__(self, evo: SelfEvolvingEngine):
        self.evo = evo
        self.lock = threading.RLock()
        self.zones = {}
        self.items_by_idx = {}
        self.mobs_list = []
        self.spells_list = []
        self.respawn_table = {}
        self.resource_pixmaps = {}
        self.item_pixmaps = {}           # key -> QPixmap | None (negative-cached!)
        self._item_ready_files = {}      # key -> Path (loaded into QPixmap on GUI thread only!)
        self.map_pixmaps = {}            # cache_key -> (QPixmap, is_prerotated_diamond) | None
        self.session_map_entry = None    # (zone_id, QPixmap, is_diamond) for randomized Mists/Abbey!
        self.map_quality_preset = "ultra_vivid"
        self._map_ready_files = {}       # cache_key -> Path (loaded into QPixmap on GUI thread only!)
        self._map_file_index = {}        # normalized key -> Path (O(1) instant lookup across all map dirs!)
        self._map_last_status = "—"      # Live diagnostic text for current zone map
        self._downloading_maps = set()
        self.on_map_ready_cb = None
        self._failed_maps: dict[str, float] = {}
        self._downloading_items = set()
        self._item_q: queue.Queue = queue.Queue(maxsize=120)
        self.external_maps_dirs: list[Path] = []
        self.external_items_dirs: list[Path] = []
        self.mob_id_offset = 15
        self._mob_offset_votes: dict[int, int] = {}
        self._mob_offset_locked = False
        # v22.0: Index local maps_cache immediately (<5ms) + discover external folders in background!
        self._rebuild_map_index()
        threading.Thread(target=self._discover_local_openradar_assets, daemon=True).start()
        for _ in range(2):
            threading.Thread(target=self._item_icon_worker_loop, daemon=True).start()
        self.market_prices = {
            "T4_HIDE": 180, "T5_HIDE": 620, "T6_HIDE": 2100, "T7_HIDE": 7200, "T8_HIDE": 24000,
            "T4_FIBER": 150, "T5_FIBER": 550, "T6_FIBER": 1900, "T7_FIBER": 6500, "T8_FIBER": 21000,
            "T4_ORE": 170, "T5_ORE": 600, "T6_ORE": 2200, "T7_ORE": 7400, "T8_ORE": 23000,
            "T4_WOOD": 140, "T5_WOOD": 520, "T6_WOOD": 1800, "T7_WOOD": 6100, "T8_WOOD": 19500,
            "T4_ROCK": 130, "T5_ROCK": 480, "T6_ROCK": 1600, "T7_ROCK": 5200, "T8_ROCK": 16000,
        }
        cached_eu = self.evo.load_cached_market_prices()
        if cached_eu:
            self.market_prices.update(cached_eu)
        self.live_gold_price = int(self.market_prices.get("__GOLD_PRICE__", 0) or 0)
        self.live_premium_price = int(
            self.market_prices.get("__PREMIUM_PRICE__", 0)
            or (self.live_gold_price * 3750 if self.live_gold_price > 0 else 28_000_000)
        )
        self.load_databases()

    def update_market_prices(self, new_prices: dict):
        if not isinstance(new_prices, dict):
            return
        with self.lock:
            self.market_prices.update(new_prices)
            gp = int(new_prices.get("__GOLD_PRICE__", 0) or 0)
            if 1000 <= gp <= 50000:
                self.live_gold_price = gp
                self.live_premium_price = gp * 3750

    def load_databases(self):
        with self.lock:
            zpath = DATA_DIR / "zones.json"
            if not zpath.exists():
                for alt in (BUNDLE_DIR / "assets_data" / "zones.json", BASE / "web" / "ao-bin-dumps" / "zones.json"):
                    if alt.exists():
                        zpath = alt
                        break
            if zpath.exists():
                try:
                    self.zones = json.loads(zpath.read_text(encoding="utf-8"))
                except Exception:
                    pass

            ipath = DATA_DIR / "items.min.json"
            if ipath.exists():
                try:
                    raw = json.loads(ipath.read_text(encoding="utf-8"))
                    new_items = {}
                    if isinstance(raw, dict):
                        for k, v in raw.items():
                            try:
                                new_items[int(k)] = v
                            except Exception:
                                pass
                    elif isinstance(raw, list):
                        for idx, v in enumerate(raw):
                            if isinstance(v, dict):
                                new_items[int(v.get("id", idx))] = v
                    self.items_by_idx = new_items
                except Exception:
                    pass

            mpath = DATA_DIR / "mobs.min.json"
            if mpath.exists():
                try:
                    raw_m = json.loads(mpath.read_text(encoding="utf-8"))
                    if isinstance(raw_m, list):
                        self.mobs_list = raw_m
                except Exception:
                    pass

            spath = DATA_DIR / "spells.min.json"
            if spath.exists():
                try:
                    raw_s = json.loads(spath.read_text(encoding="utf-8"))
                    if isinstance(raw_s, list):
                        self.spells_list = raw_s
                except Exception:
                    pass

            hpath = DATA_DIR / "harvestables.min.json"
            if hpath.exists():
                try:
                    raw_h = json.loads(hpath.read_text(encoding="utf-8"))
                    kmap = {"WOOD": "log", "ROCK": "rock", "FIBER": "fiber", "HIDE": "hide", "ORE": "ore"}
                    if isinstance(raw_h, dict):
                        for k, arr in raw_h.items():
                            nk = kmap.get(k.upper(), k.lower())
                            if isinstance(arr, list):
                                for entry in arr:
                                    t = int(entry.get("tier", 0))
                                    rsp = int(entry.get("respawn", 0))
                                    if t > 0 and rsp > 0:
                                        self.respawn_table.setdefault((nk, t), rsp)
                except Exception:
                    pass

            self.evo.reconcile_with_official(len(self.mobs_list), self.items_by_idx, len(self.spells_list), self.zones)

    def get_counts(self) -> dict:
        with self.lock:
            return {
                "zones": len(self.zones), "items": len(self.items_by_idx),
                "mobs": len(self.mobs_list), "spells": len(self.spells_list),
            }

    def get_zone_info(self, zone_id: str) -> dict:
        if not zone_id:
            return {}
        raw = str(zone_id).strip()
        base_id = raw.split("@")[0].strip()
        candidates = [raw, base_id]
        if base_id.isdigit() and len(base_id) < 4:
            candidates.append(base_id.zfill(4))
        with self.lock:
            for k in candidates:
                z = self.zones.get(k)
                if z:
                    return z
        raw_u = raw.upper()
        if any(k in raw_u for k in ("MIST", "ABBEY")):
            if "ABBEY" in raw_u:
                return {"name": "Knightfall Abbey", "tier": 6, "bounds": {"min": [-200.0, -200.0], "max": [200.0, 200.0]}}
            return {"name": "The Mists", "tier": 6, "bounds": {"min": [-275.0, -275.0], "max": [275.0, 275.0]}}
        lz = self.evo.learned.get("zones", {}).get(str(zone_id))
        if lz and not any(k in raw_u for k in ("DNG", "CORRUPT", "HELLGATE", "@")):
            return {
                "name": lz.get("name", str(zone_id)),
                "tier": 0,
                "bounds": {"min": [lz["min_x"], lz["min_y"]], "max": [lz["max_x"], lz["max_y"]]},
            }
        return {}

    def find_zone_id_by_name(self, raw_ocr_text: str) -> tuple[str, str] | None:
        """v52.2 ZERO-GATE ZONE MATCHER: normalizes OCR letter/digit confusions (1->l, 0->o, 5->s, $->s)
        and matches Albion's bottom-right minimap label against all 1,502 zones!"""
        s = str(raw_ocr_text or "").strip()
        # Strip trailing clock (e.g. '18:30' / '09:13') BEFORE digit-to-letter normalization!
        s = re.sub(r"\b\d{1,2}\s*[:.;]\s*\d{2}\b", " ", s)
        s = re.sub(r"[^A-Za-z0-9 '$|\-]", " ", s).strip()
        s = re.sub(r"\s+", " ", s)
        s = re.sub(r"^(?:I|II|III|IV|V|VI|VII|VIII)\b\s*", "", s, flags=re.I).strip()
        if len(s) < 4:
            return None
        norm = s.lower().translate(str.maketrans({"1": "l", "0": "o", "5": "s", "$": "s", "|": "l"}))
        with self.lock:
            zmap = dict(self.zones)
        by_low: dict[str, tuple[str, str]] = {}
        for zid, info in zmap.items():
            nm = str(info.get("name") or "").strip()
            if not nm or "HellDen" in str(zid):
                continue
            nl = nm.lower()
            if nl not in by_low or len(str(zid)) < len(str(by_low[nl][0])):
                by_low[nl] = (str(zid), nm)
        if norm in by_low:
            return by_low[norm]
        # v60.4 CRITICAL PORTAL-OCR FIX: Fuzzy match BEFORE short-substring match!
        # Previously a 1-letter OCR typo ('Thetford Portol'/'Portai'/'Partal') fell into substring 'thetford' -> 0000!
        norm_ns = norm.replace(" ", "")
        by_ns = {nl.replace(" ", ""): pair for nl, pair in by_low.items()}
        if norm_ns in by_ns:
            return by_ns[norm_ns]
        # Explicit Portal-city hint: if OCR saw '<city>' + any 3+ char portal-like suffix ('port'/'part'/'prtl'/'p0rt')
        for _city_k in ("thetford", "lymhurst", "bridgewatch", "martlock", "fort sterling"):
            _ck_ns = _city_k.replace(" ", "")
            if _ck_ns in norm_ns and len(norm_ns) >= len(_ck_ns) + 3:
                _tail = norm_ns[norm_ns.find(_ck_ns) + len(_ck_ns):]
                if any(h in _tail for h in ("port", "part", "prtl", "orta", "rta", "tal", "toi", "tai")) and f"{_ck_ns}portal" in by_ns:
                    return by_ns[f"{_ck_ns}portal"]
        # Strip leading OCR player-count noise (e.g., '38 thetford portal' -> 'thetford portal')
        norm_clean = re.sub(r"^(?:[0-9]{1,3}|[lo]{1,2})\s+", "", norm).strip()
        for cand_txt in (norm_clean, norm):
            if cand_txt in by_low:
                return by_low[cand_txt]
            best_hi = difflib.get_close_matches(cand_txt, list(by_low.keys()), n=1, cutoff=0.78)
            if best_hi:
                return by_low[best_hi[0]]
        best_ns = difflib.get_close_matches(norm_ns, list(by_ns.keys()), n=1, cutoff=0.80)
        if best_ns:
            return by_ns[best_ns[0]]
        # Substring fallback ONLY when remaining unmatched text is small (never shrink 'thetford portol' -> 'thetford'!)
        for nl_ns, pair in sorted(by_ns.items(), key=lambda kv: -len(kv[0])):
            if len(nl_ns) >= 5 and nl_ns in norm_ns and (len(norm_ns) - len(nl_ns)) <= 3:
                return pair
        best = difflib.get_close_matches(norm_clean or norm, list(by_low.keys()), n=1, cutoff=0.70)
        if best:
            return by_low[best[0]]
        return None

    def get_item_info(self, item_id: int) -> tuple[str, int]:
        with self.lock:
            v = self.items_by_idx.get(item_id)
        if not v:
            return "", 0
        if isinstance(v, dict):
            name = str(v.get("n") or v.get("name") or v.get("uniqueName") or "")
            ip = int(v.get("p") or v.get("ip") or v.get("itempower") or 0)
            return name, ip
        return str(v), 0

    def _rebuild_map_index(self):
        """v22.0 O(1) Global Map File Index: indexes EVERY map file in maps_cache & external dirs
        by exact stem, _captured stem, 4-digit cluster ID, unpadded ID, and template name — then clears stale None cache!"""
        with self.lock:
            dirs = [MAPS_CACHE_DIR] + list(self.external_maps_dirs)
        idx: dict[str, Path] = {}
        # Scan external dirs first so local MAPS_CACHE_DIR (and _captured snapshots) ALWAYS take priority!
        for d in reversed(dirs):
            if not d or not d.is_dir():
                continue
            try:
                for fp in d.iterdir():
                    if not fp.is_file() or fp.suffix.lower() not in (".png", ".webp", ".jpg", ".jpeg"):
                        continue
                    try:
                        if fp.stat().st_size < 40:
                            continue
                    except Exception:
                        continue
                    st = fp.stem.lower()
                    # Prefer .png over .webp if same stem exists
                    prev = idx.get(st)
                    if prev is None or (prev.suffix.lower() != ".png" and fp.suffix.lower() == ".png") or d == MAPS_CACHE_DIR:
                        idx[st] = fp
                    base_st = st[:-9] if st.endswith("_captured") else st
                    if "_" in base_st:
                        p0, p1 = base_st.split("_", 1)
                        if p0.isdigit():
                            idx.setdefault(p0, fp)
                            idx.setdefault(p0.zfill(4), fp)
                            idx.setdefault(p0.lstrip("0") or "0", fp)
                    elif base_st.isdigit():
                        idx.setdefault(base_st.zfill(4), fp)
                        idx.setdefault(base_st.lstrip("0") or "0", fp)
            except Exception:
                continue
        with self.lock:
            self._map_file_index = idx
            # CRITICAL FIX: Clear stale negative-cached None entries & failed timers so newly discovered maps render IMMEDIATELY!
            for k in [kk for kk, vv in self.map_pixmaps.items() if vv is None]:
                self.map_pixmaps.pop(k, None)
            self._failed_maps.clear()

    def _lookup_map_file_locked(self, zone_id: str) -> Path | None:
        """Instant O(1) memory lookup across all indexed naming patterns (ZERO disk I/O!)."""
        z = self.get_zone_info(zone_id)
        fname = str(z.get("file") or "").strip().lower()
        zname = str(z.get("name") or "").strip().lower()
        clean_zid = str(zone_id).split("@")[0].strip().lower()
        # v58.2 CRITICAL EXACT-MAP FIX: NEVER match another zone sharing template suffix (`no_pref`)!
        cands = []
        for s in (
            f"{fname}_captured" if fname else "",
            fname,
            clean_zid,
            clean_zid.zfill(4) if clean_zid.isdigit() else "",
            clean_zid.lstrip("0") if clean_zid.isdigit() else "",
            zname,
        ):
            if s and s not in cands:
                cands.append(s)
        with self.lock:
            idx = self._map_file_index
            for s in cands:
                p = idx.get(s)
                if p is not None:
                    return p
        return None

    def _discover_local_openradar_assets(self, extra_dir: str = ""):
        """v22.0 Deep Local Map/Item Discovery (scans 2 levels deep + rebuilds O(1) index + clears stale cache!)."""
        roots = [BASE, BASE.parent, BASE.parent.parent]
        try:
            p3 = BASE.parent.parent.parent
            if p3 and p3.is_dir():
                for sib in p3.iterdir():
                    if sib.is_dir() and any(k in sib.name.lower() for k in ("vendetta", "sovereign", "openradar", "radar")):
                        roots.append(sib)
                        for sub_d in (sib / "dist" / "VenDetta", sib / "dist" / "VenDettaReal"):
                            if sub_d.is_dir():
                                roots.append(sub_d)
        except Exception:
            pass
        if extra_dir:
            p_ex = Path(extra_dir)
            if p_ex.exists():
                roots.insert(0, p_ex)
        home = Path.home()
        for sub in ("Downloads", "Desktop", "Documents"):
            sd = home / sub
            if sd.exists():
                try:
                    for ch in sd.iterdir():
                        if ch.is_dir() and any(k in ch.name.lower() for k in ("openradar", "zqradar", "albion", "radar", "vendetta", "sovereign")):
                            roots.append(ch)
                            # Also check 1 nested level (common after unzipping into folder/folder!)
                            try:
                                for sub2 in ch.iterdir():
                                    if sub2.is_dir() and any(k in sub2.name.lower() for k in ("openradar", "zqradar", "albion", "radar", "vendetta", "sovereign")):
                                        roots.append(sub2)
                            except Exception:
                                pass
                except Exception:
                    pass
        m_dirs, i_dirs = [], []
        seen_m, seen_i = set(), set()
        for r in roots:
            for cand in (r / "maps_cache", r / "web" / "images" / "Maps", r / "web" / "images" / "map", r / "images" / "Maps", r / "images" / "map", r / "Maps", r / "maps", r):
                try:
                    if not cand.is_dir():
                        continue
                    cres = str(cand.resolve())
                    if cres in seen_m or cres == str(MAPS_CACHE_DIR.resolve()):
                        continue
                    # Named map folders are trusted directly; generic root `r` must contain at least 3 map-like files
                    if cand.name.lower() in ("maps_cache", "maps", "map"):
                        if any(cand.glob("*.png")) or any(cand.glob("*.webp")) or any(cand.glob("*.jpg")):
                            seen_m.add(cres)
                            m_dirs.append(cand)
                    elif cand == r and extra_dir and str(r) == str(Path(extra_dir)):
                        seen_m.add(cres)
                        m_dirs.append(cand)
                except Exception:
                    pass
            for cand in (r / "items_cache", r / "web" / "images" / "Items", r / "images" / "Items", r / "Items", ITEMS_CACHE_DIR):
                try:
                    if cand.is_dir() and str(cand.resolve()) not in seen_i:
                        seen_i.add(str(cand.resolve()))
                        i_dirs.append(cand)
                except Exception:
                    pass
        with self.lock:
            self.external_maps_dirs = m_dirs
            self.external_items_dirs = i_dirs
        self._rebuild_map_index()

    def set_custom_maps_dir(self, folder: str) -> int:
        if not folder or not Path(folder).is_dir():
            return 0
        self._discover_local_openradar_assets(folder)
        with self.lock:
            self.map_pixmaps.clear()
        p = Path(folder)
        return sum(1 for f in p.iterdir() if f.suffix.lower() in (".png", ".webp"))

    def get_mob_info(self, type_id: int, live_max_hp: float = 0.0, ench: int = 0) -> tuple[dict | None, bool]:
        """v18.0 Self-Calibrating HP-Verified Mob Lookup (eliminates off-by-1 Tier 4 vs Tier 3 errors!).
        Returns (mob_dict, offset_just_changed)."""
        with self.lock:
            mlist = self.mobs_list
            n = len(mlist)
            cur_off = self.mob_id_offset

        if n == 0:
            return (None, False)

        offset_changed = False
        with self.lock:
            is_locked = bool(self._mob_offset_locked)
        # v60.3 CRITICAL FIX: Once mob_id_offset is HP-locked, ALWAYS trust `cur_off` unless HP is wildly off (>28%)!
        # Prevents adjacent mobs with similar HP (e.g., T5 Giant Snake 1162 HP vs T4 Monitor Lizard 1203 HP) from swapping tiers!
        if is_locked:
            lk_idx = type_id - cur_off
            if 0 <= lk_idx < n and isinstance(mlist[lk_idx], dict):
                lk_hp = float(mlist[lk_idx].get("hp") or 0)
                if ench > 0 or live_max_hp <= 40.0 or lk_hp <= 20.0 or (abs(lk_hp - live_max_hp) / max(live_max_hp, lk_hp) <= 0.28):
                    return (mlist[lk_idx], False)

        if live_max_hp > 40.0 and ench == 0:
            best_off = None
            best_err = 0.06  # Must match DB HP within +/- 6%
            for cand_off in (cur_off, 16, 15, 17, 14, 18, 13, 0):
                idx = type_id - cand_off
                if 0 <= idx < n and isinstance(mlist[idx], dict):
                    db_hp = float(mlist[idx].get("hp") or 0)
                    if db_hp > 20.0:
                        err = abs(db_hp - live_max_hp) / max(live_max_hp, db_hp)
                        if err < best_err:
                            best_err = err
                            best_off = cand_off
            if best_off is not None:
                with self.lock:
                    self._mob_offset_votes[best_off] = self._mob_offset_votes.get(best_off, 0) + 1
                    votes = self._mob_offset_votes[best_off]
                    cur_idx = type_id - self.mob_id_offset
                    cur_hp = float(mlist[cur_idx].get("hp") or 0) if (0 <= cur_idx < n and isinstance(mlist[cur_idx], dict)) else 0.0
                    cur_bad = (cur_hp <= 0) or (abs(cur_hp - live_max_hp) / max(live_max_hp, 1.0) > 0.12)
                    if best_off != self.mob_id_offset and (votes >= 2 or (cur_bad and best_err < 0.025)):
                        self.mob_id_offset = best_off
                        self._mob_offset_locked = (votes >= 3)
                        cur_off = best_off
                        offset_changed = True
                    elif best_off == self.mob_id_offset and votes >= 3:
                        self._mob_offset_locked = True
                idx_v = type_id - best_off
                return (mlist[idx_v], offset_changed)

        for idx in (type_id - cur_off, type_id - 16, type_id - 15, type_id):
            if 0 <= idx < n and isinstance(mlist[idx], dict):
                return (mlist[idx], offset_changed)
        return (None, False)

    def get_item_pixmap(self, unique_name: str, on_loaded_cb=None) -> QPixmap | None:
        """v20.0 ZERO-FREEZE: GUI-thread O(1) item icon lookup with bounded 2-worker background queue!"""
        if not unique_name:
            return None
        key = unique_name.strip().upper()
        with self.lock:
            ready_p = self._item_ready_files.pop(key, None)
            if ready_p is None and key in self.item_pixmaps:
                return self.item_pixmaps[key]
            ext_dirs = list(self.external_items_dirs)

        if ready_p is not None and ready_p.exists():
            pm = self._load_qpixmap_safe(ready_p)
            with self.lock:
                self.item_pixmaps[key] = pm
            return pm

        for d in [ITEMS_CACHE_DIR] + ext_dirs:
            for ext in (".png", ".webp"):
                p = d / f"{key}{ext}"
                if p.exists():
                    pm = self._load_qpixmap_safe(p)
                    if pm:
                        with self.lock:
                            self.item_pixmaps[key] = pm
                        return pm

        with self.lock:
            self.item_pixmaps[key] = None
            if key in self._downloading_items:
                return None
            self._downloading_items.add(key)
        try:
            self._item_q.put_nowait((key, on_loaded_cb))
        except queue.Full:
            with self.lock:
                self._downloading_items.discard(key)
        return None

    def _item_icon_worker_loop(self):
        sess = requests.Session()
        while True:
            key, on_loaded_cb = self._item_q.get()
            try:
                url = ALBION_RENDER_ITEM_URL.format(name=key)
                r = sess.get(url, headers={"User-Agent": "VenDetta-v20"}, timeout=7)
                if r.status_code == 200 and len(r.content) > 400:
                    out_p = ITEMS_CACHE_DIR / f"{key}.png"
                    out_p.write_bytes(r.content)
                    with self.lock:
                        self._item_ready_files[key] = out_p
                        self.item_pixmaps.pop(key, None)
                    if on_loaded_cb:
                        try:
                            on_loaded_cb()
                        except Exception:
                            pass
            except Exception:
                pass
            finally:
                with self.lock:
                    self._downloading_items.discard(key)

    def get_spell_name(self, spell_id: int) -> str:
        with self.lock:
            slist = self.spells_list
            if 0 <= spell_id < len(slist) and isinstance(slist[spell_id], dict):
                return str(slist[spell_id].get("n") or "")
        return ""

    def get_respawn_seconds(self, kind: str, tier: int, ench: int) -> int:
        base = self.respawn_table.get((kind, tier), 180 if tier <= 5 else (360 if tier == 6 else 600))
        return max(base, 480) if ench >= 2 else base

    def get_icon_pixmap(self, name: str) -> QPixmap | None:
        if name in self.resource_pixmaps and self.resource_pixmaps[name] is not None:
            return self.resource_pixmaps[name]
        for ext in (".png", ".webp"):
            p = RES_DIR / f"{name}{ext}"
            if p.exists():
                pm = self._load_qpixmap_safe(p)
                if pm:
                    self.resource_pixmaps[name] = pm
                    return pm
        if name not in self.resource_pixmaps:
            self.resource_pixmaps[name] = None
            self.evo.fetch_missing_icon_async(name)
        return None

    def get_resource_pixmap(self, kind: str, tier: int, ench: int) -> QPixmap | None:
        for candidate in (f"{kind}_{tier}_{ench}", f"{kind}_{tier}_0"):
            pm = self.get_icon_pixmap(candidate)
            if pm:
                return pm
        return None

    def set_map_quality(self, preset: str):
        with self.lock:
            if preset and preset != self.map_quality_preset:
                self.map_quality_preset = preset
                self.map_pixmaps.clear()

    def _load_enhanced_map_pixmap(self, p: Path) -> QPixmap | None:
        """v26.0 Crystal-HD 2.0 Map Loader: 1440px Lanczos Super-Resolution + Auto-Levels Haze Removal
        + Filmic S-Curve + Vivid Biome Color Grading + Dual-Stage Sharpening (0ms per frame once cached!)."""
        try:
            preset = str(getattr(self, "map_quality_preset", "ultra_vivid") or "ultra_vivid")
            out = enhance_map_image(p, preset=preset, target_min_px=860)
            raw = out.tobytes("raw", "RGBA")
            qimg = QImage(raw, out.width, out.height, out.width * 4, QImage.Format_RGBA8888)
            pm = QPixmap.fromImage(qimg.copy())
            if not pm.isNull():
                return pm
        except Exception:
            pass
        return self._load_qpixmap_safe(p)

    @staticmethod
    def _load_qpixmap_safe(p: Path) -> QPixmap | None:
        """v20.1 Universal QPixmap loader: tries native Qt first, then PIL->QImage fallback so WebP NEVER fails!"""
        try:
            pm = QPixmap(str(p))
            if not pm.isNull():
                return pm
        except Exception:
            pass
        try:
            from PIL import Image as _PILImage
            with _PILImage.open(p) as im:
                rgba = im.convert("RGBA")
                raw = rgba.tobytes("raw", "RGBA")
                qimg = QImage(raw, rgba.width, rgba.height, rgba.width * 4, QImage.Format_RGBA8888)
                pm2 = QPixmap.fromImage(qimg.copy())
                if not pm2.isNull():
                    return pm2
        except Exception:
            pass
        return None

    def prefetch_map_async(self, zone_id: str):
        """100% Thread-Safe map prefetcher (ZERO QPixmap/Qt GUI calls — safe from WebSocket background thread!)."""
        z = self.get_zone_info(zone_id)
        fname = z.get("file")
        clean_zid = str(zone_id).split("@")[0].strip()
        if not fname and not clean_zid:
            return
        cache_key = fname or clean_zid
        with self.lock:
            if cache_key in self.map_pixmaps and self.map_pixmaps[cache_key] is not None:
                return
            if cache_key in self._map_ready_files:
                return
        hit = self._lookup_map_file_locked(zone_id)
        if hit is not None and hit.exists():
            with self.lock:
                self._map_ready_files[cache_key] = hit
                self.map_pixmaps.pop(cache_key, None)
            return
        now_m = time.time()
        with self.lock:
            if cache_key in self._failed_maps and (now_m - self._failed_maps[cache_key]) < 20.0:
                return
            if cache_key in self._downloading_maps:
                return
            self._downloading_maps.add(cache_key)
        threading.Thread(target=self._fetch_map_bg, args=(fname or clean_zid, clean_zid, cache_key), daemon=True).start()

    def set_session_captured_map(self, zone_id: str, saved_png: Path):
        """Registers a session-scoped M-Map capture for randomized Mist/Abbey instances (never overwrites other Mists!)."""
        pm = self._load_enhanced_map_pixmap(saved_png)
        if pm:
            with self.lock:
                self.session_map_entry = (str(zone_id), pm, True)
                self._map_last_status = f"✅ خريطة الميست الحية ({saved_png.name})"

    def clear_session_captured_map(self):
        with self.lock:
            self.session_map_entry = None

    def has_captured_map_for_zone(self, zone_id: str) -> bool:
        with self.lock:
            if self.session_map_entry and self.session_map_entry[0] == str(zone_id):
                return True
        p = self._lookup_map_file_locked(zone_id)
        return bool(p is not None and p.stem.lower().endswith("_captured"))

    def get_zone_map_path(self, zone_id: str) -> tuple[Path | None, bool]:
        """v33.0 Returns (map_png_path, is_diamond_png) for MapWalkabilityNavigator A* pathfinding!"""
        with self.lock:
            p = self._lookup_map_file_locked(zone_id)
        if p and p.exists():
            is_dia = p.stem.lower().endswith("_captured")
            return (p, is_dia)
        mist_cap = MAPS_CACHE_DIR / "_active_mist_captured.png"
        if mist_cap.exists() and any(k in str(zone_id).upper() for k in ("MIST", "ABBEY")):
            return (mist_cap, True)
        return (None, False)

    def has_real_map_for_zone(self, zone_id: str) -> bool:
        with self.lock:
            if self.session_map_entry and self.session_map_entry[0] == str(zone_id):
                return True
        if self._lookup_map_file_locked(zone_id) is not None:
            return True
        return False

    def get_map_pixmap(self, zone_id: str) -> tuple[QPixmap, bool] | None:
        """v27.0 ZERO-FREEZE Instant O(1) Map Loader (session Mist capture -> memory cache -> O(1) index -> fetch)."""
        with self.lock:
            if self.session_map_entry and self.session_map_entry[0] == str(zone_id):
                return (self.session_map_entry[1], self.session_map_entry[2])
        z = self.get_zone_info(zone_id)
        fname = z.get("file")
        clean_zid = str(zone_id).split("@")[0].strip()
        if not fname and not clean_zid:
            return None
        cache_key = fname or clean_zid

        with self.lock:
            ready_p = self._map_ready_files.pop(cache_key, None)
            if ready_p is None and cache_key in self.map_pixmaps:
                return self.map_pixmaps[cache_key]

        # O(1) instant index hit on first frame (ZERO race condition, ZERO directory scanning!)
        if ready_p is None:
            ready_p = self._lookup_map_file_locked(zone_id)

        if ready_p is not None and ready_p.exists():
            pm = self._load_enhanced_map_pixmap(ready_p)
            if pm:
                # v59.8 CRITICAL MAP FIX: NEVER classify square OpenRadar/Portal PNGs with transparent corners as Diamond!
                # ONLY `_captured` N-Map snapshots or genuinely wide isometric diamonds (aspect >= 1.25) use Diamond mode!
                is_cap = ready_p.stem.lower().endswith("_captured")
                if not is_cap:
                    try:
                        pw_m, ph_m = pm.width(), pm.height()
                        if pw_m > 32 and ph_m > 32 and (pw_m / float(ph_m)) >= 1.25:
                            is_cap = True
                    except Exception:
                        pass
                entry = (pm, is_cap)
                with self.lock:
                    self.map_pixmaps[cache_key] = entry
                    self._map_last_status = f"✅ {z.get('name', clean_zid)} ({ready_p.name})"
                return entry
            else:
                with self.lock:
                    self._map_last_status = f"⚠️ فشل فك الصورة: {ready_p.name}"

        with self.lock:
            self.map_pixmaps[cache_key] = None
            self._map_last_status = f"❌ غير موجودة بالكاش: {fname or clean_zid}"
        threading.Thread(target=self.prefetch_map_async, args=(zone_id,), daemon=True).start()
        return None

    def clear_zone_map_cache(self, zone_id: str):
        """Deletes any stale/bad `_captured.png` for this zone and forces a clean fresh download!"""
        z = self.get_zone_info(zone_id)
        fname = str(z.get("file") or "").strip()
        clean_zid = str(zone_id).split("@")[0].strip()
        cache_key = fname or clean_zid
        for cand_name in (f"{fname}_captured.png" if fname else "", f"{clean_zid}_captured.png" if clean_zid else "", "_active_mist_captured.png"):
            if cand_name:
                fp = MAPS_CACHE_DIR / cand_name
                if fp.exists():
                    try:
                        fp.unlink()
                    except Exception:
                        pass
        self.clear_session_captured_map()
        self._rebuild_map_index()
        with self.lock:
            if cache_key:
                self.map_pixmaps.pop(cache_key, None)
                self._failed_maps.pop(cache_key, None)
                self._map_ready_files.pop(cache_key, None)
            self._cnt_maps_ts = 0.0
        if zone_id:
            self.prefetch_map_async(zone_id)

    def register_captured_map(self, zone_id: str, saved_png: Path):
        self._rebuild_map_index()
        z = self.get_zone_info(zone_id)
        clean_zid = str(zone_id).split("@")[0].strip()
        cache_key = z.get("file") or clean_zid
        if cache_key:
            with self.lock:
                self._failed_maps.pop(cache_key, None)
                self.map_pixmaps.pop(cache_key, None)
                self._map_ready_files[cache_key] = saved_png

    def _fetch_map_bg(self, fname: str, zid: str = "", cache_key: str = ""):
        key = cache_key or fname
        png_path = MAPS_CACHE_DIR / f"{fname}.png"
        webp_path = MAPS_CACHE_DIR / f"{fname}.webp"
        ok = False
        try:
            p5001_open = is_port_open(5001)
            p19777_open = is_port_open(19777)
            for tmpl in MAP_BASE_URLS:
                if "127.0.0.1:5001" in tmpl and not p5001_open:
                    continue
                if "127.0.0.1:19777" in tmpl and not p19777_open:
                    continue
                z_clean = (zid or fname.split("_")[0]).strip()
                z_4 = z_clean.zfill(4) if z_clean.isdigit() else z_clean
                z_raw = (z_clean.lstrip("0") or "0") if z_clean.isdigit() else z_clean
                url = tmpl.format(fname=fname, zid=z_4, zid_raw=z_raw)
                t_out = 0.8 if "127.0.0.1" in url else 6.0
                try:
                    r = requests.get(url, headers={"User-Agent": "VenDetta-v20"}, timeout=t_out)
                    if r.status_code == 200 and len(r.content) > 1200:
                        saved = png_path if webp_bytes_to_png_file(r.content, png_path) else webp_path
                        if saved == webp_path:
                            webp_path.write_bytes(r.content)
                        ok = True
                        self._rebuild_map_index()
                        with self.lock:
                            self._failed_maps.pop(key, None)
                            self._map_ready_files[key] = saved
                            self.map_pixmaps.pop(key, None)
                            self._cnt_maps_ts = 0.0
                        self.evo._log(f"[MAP] 🗺️ تم تحميل خريطة الماب الحقيقية: {fname}")
                        cb_r = getattr(self, "on_map_ready_cb", None)
                        if cb_r is not None:
                            try:
                                cb_r()
                            except Exception:
                                pass
                        break
                except Exception:
                    continue
            if not ok:
                with self.lock:
                    self._failed_maps[key] = time.time()
                self.evo._log(f"[MAP] ℹ️ خريطة {fname} غير محفوظة بعد — اضغط '📥 تحميل كل خرائط اللعبة' أو اضغط M ثم F12 لالتقاطها فوراً!")
        finally:
            with self.lock:
                self._downloading_maps.discard(key)

    def count_cached_maps(self) -> int:
        now_c = time.monotonic()
        if (now_c - getattr(self, "_cnt_maps_ts", 0.0)) < 30.0 and hasattr(self, "_cnt_maps_val"):
            return self._cnt_maps_val
        cnt = 0
        seen = set()
        for d in [MAPS_CACHE_DIR] + list(self.external_maps_dirs):
            try:
                if d.is_dir():
                    for p in d.iterdir():
                        if p.suffix.lower() in (".png", ".webp", ".jpg") and p.stem not in seen:
                            seen.add(p.stem)
                            cnt += 1
            except Exception:
                pass
        self._cnt_maps_val = cnt
        self._cnt_maps_ts = now_c
        return cnt

    def count_cached_items(self) -> int:
        now_c = time.monotonic()
        if (now_c - getattr(self, "_cnt_items_ts", 0.0)) < 30.0 and hasattr(self, "_cnt_items_val"):
            return self._cnt_items_val
        try:
            val = sum(1 for p in ITEMS_CACHE_DIR.iterdir() if p.suffix.lower() in (".png", ".webp"))
        except Exception:
            val = 0
        self._cnt_items_val = val
        self._cnt_items_ts = now_c
        return val

    def download_all_maps_pack_async(self, explicit_exe: str = "", progress_cb=None, done_cb=None):
        """v20.0: 1-Click Full Real Albion Maps Pack Installer (Local OpenRadar.exe OR Official GitHub Auto-Fetch!)."""
        def _worker():
            cnt, msg = download_all_maps.auto_download_full_maps_pack(
                zones=dict(self.zones),
                progress_cb=progress_cb,
                explicit_exe=explicit_exe,
            )
            self._rebuild_map_index()
            with self.lock:
                self._failed_maps.clear()
                self.map_pixmaps.clear()
            if done_cb:
                done_cb(cnt, msg)
        threading.Thread(target=_worker, daemon=True).start()

    def extract_maps_from_openradar_exe(self, exe_path: str, progress_cb=None, done_cb=None):
        """v19.1: Pulls ALL real Albion map images permanently from the user's OpenRadar.exe into maps_cache/!"""
        def _worker():
            proc = None
            pulled = 0
            try:
                ep = Path(exe_path)
                if not ep.exists():
                    if done_cb: done_cb(0, "ملف OpenRadar.exe غير موجود")
                    return
                if progress_cb: progress_cb(8, "🔄 جاري تشغيل سيرفر خرائط OpenRadar مؤقتاً في الخلفية...")
                # Check if port 5001 is already serving; if not, boot OpenRadar.exe silently
                already_up = is_port_open(5001)
                if not already_up:
                    proc = subprocess.Popen(
                        [str(ep)],
                        cwd=str(ep.parent),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
                    )
                    for _ in range(40):
                        if is_port_open(5001):
                            break
                        time.sleep(0.25)
                if not is_port_open(5001):
                    if done_cb: done_cb(0, "تعذّر فتح سيرفر OpenRadar على بورت 5001 — جرّب افتحه ثانية واحدة وكرر السحب")
                    return

                # Probe which URL pattern OpenRadar uses (/images/map/{file}.webp vs {zid}.webp vs /images/Maps/)
                sample_items = []
                with self.lock:
                    for zid_k, zv in self.zones.items():
                        fn = str(zv.get("file") or "")
                        if fn and any(tag in fn for tag in ("_WRL_", "_CTY_", "_RDS_", "_MST_", "_ABBEY_", "_TUNNEL_")):
                            sample_items.append((str(zid_k).split("@")[0], fn))

                # Detect working URL template using Pen Fenair (4217) or Lymhurst (1000) or first zone
                probe_list = [("4217", "4217_WRL_MN_AUTO_T5_KPR_ROY"), ("1000", "1000_CTY_FR_AUTO_T1_NON")] + sample_items[:5]
                cand_tmpls = [
                    "http://127.0.0.1:5001/images/map/{fname}.webp",
                    "http://127.0.0.1:5001/images/map/{zid}.webp",
                    "http://127.0.0.1:5001/images/Maps/{fname}.webp",
                    "http://127.0.0.1:5001/images/Maps/{zid}.webp",
                    "http://127.0.0.1:5001/images/map/{fname}.png",
                    "http://127.0.0.1:5001/images/Maps/{zid}.png",
                ]
                win_tmpl = None
                sess = requests.Session()
                for tmpl in cand_tmpls:
                    for pz, pf in probe_list[:3]:
                        try:
                            r = sess.get(tmpl.format(fname=pf, zid=pz), timeout=1.5)
                            if r.status_code == 200 and len(r.content) > 1200:
                                win_tmpl = tmpl
                                break
                        except Exception:
                            pass
                    if win_tmpl:
                        break

                if not win_tmpl:
                    if done_cb: done_cb(0, "نسخة OpenRadar دي مفيهاش صور خرائط مدمجة (جرّب ربط فولدر Maps يدوياً)")
                    return

                total = max(1, len(sample_items))
                for idx, (pz, pf) in enumerate(sample_items):
                    out_png = MAPS_CACHE_DIR / f"{pf}.png"
                    out_webp = MAPS_CACHE_DIR / f"{pf}.webp"
                    if out_png.exists() or out_webp.exists():
                        pulled += 1
                    else:
                        try:
                            r = sess.get(win_tmpl.format(fname=pf, zid=pz), timeout=1.5)
                            if r.status_code == 200 and len(r.content) > 1200:
                                if not webp_bytes_to_png_file(r.content, out_png):
                                    out_webp.write_bytes(r.content)
                                pulled += 1
                        except Exception:
                            pass
                    if progress_cb and (idx % 12 == 0 or idx == total - 1):
                        pct = 12 + int(85 * (idx + 1) / total)
                        progress_cb(pct, f"🗺️ جاري سحب خرائط ألبيون الحقيقية: {pulled} خريطة ({idx+1}/{total})...")

                with self.lock:
                    self._failed_maps.clear()
                    self.map_pixmaps.clear()
                if done_cb:
                    done_cb(pulled, f"✅ تم سحب {pulled} خريطة حقيقية لألبيون وحفظها أوفلاين للأبد!")
            except Exception as exc:
                if done_cb: done_cb(pulled, f"خطأ أثناء سحب الخرائط: {exc}")
            finally:
                if proc is not None:
                    try:
                        proc.terminate()
                        proc.wait(timeout=2.0)
                    except Exception:
                        try: proc.kill()
                        except Exception: pass
        threading.Thread(target=_worker, daemon=True).start()

    def estimate_silver(self, kind: str, tier: int, ench: int, size: int) -> int:
        kmap = {"log": "WOOD", "wood": "WOOD", "hide": "HIDE", "fiber": "FIBER", "ore": "ORE", "rock": "ROCK"}
        nk = kmap.get(kind, "HIDE")
        # v18.0 FIX: Never inflate T1-T3 resources to T4 prices!
        if tier <= 3:
            low_base = {1: 12, 2: 32, 3: 85}.get(int(tier), 40)
            return int(low_base * max(1, size))
        t = max(4, min(8, tier))
        with self.lock:
            if ench in (1, 2, 3):
                exact_key = f"T{t}_{nk}_LEVEL{ench}@{ench}"
                if exact_key in self.market_prices:
                    return int(self.market_prices[exact_key] * max(1, size))
            base = self.market_prices.get(f"T{t}_{nk}", 300)
        mult = (1, 2.6, 7.5, 22.0, 65.0)[min(4, max(0, ench))]
        return int(base * mult * max(1, size))


class HotspotManager:
    """Personal Solo Resource Hotspots + Gank Ambush Heatmap."""

    def __init__(self):
        self.data = self._load(HOTSPOTS_FILE)
        self.ambushes = self._load(AMBUSH_FILE)
        self.session_new_hotspots = 0

    def _load(self, path: Path) -> dict:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {}

    def save(self):
        try:
            HOTSPOTS_FILE.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
            AMBUSH_FILE.write_text(json.dumps(self.ambushes, indent=1), encoding="utf-8")
        except Exception:
            pass

    def record(self, zone_id: str, x: float, y: float, kind: str, tier: int, ench: int):
        if not zone_id or (tier < 6 and ench < 1):
            return
        zkey = str(zone_id)
        spots = self.data.setdefault(zkey, [])
        for s in spots:
            if math.hypot(s["x"] - x, s["y"] - y) < 12.0:
                s["hits"] = min(999, s.get("hits", 1) + 1)
                if ench > s.get("best_ench", 0) or tier > s.get("best_tier", 0):
                    s["best_tier"] = max(tier, s.get("best_tier", 0))
                    s["best_ench"] = max(ench, s.get("best_ench", 0))
                    s["kind"] = kind
                return
        spots.append({"x": round(x, 1), "y": round(y, 1), "kind": kind, "best_tier": tier, "best_ench": ench, "hits": 1})
        self.session_new_hotspots += 1
        if len(spots) > 120:
            spots.sort(key=lambda item: (item["best_ench"], item["best_tier"], item["hits"]), reverse=True)
            self.data[zkey] = spots[:120]
        self.save()

    def record_ambush(self, zone_id: str, x: float, y: float, tag: str = "Ganker"):
        if not zone_id:
            return
        zkey = str(zone_id)
        spots = self.ambushes.setdefault(zkey, [])
        for s in spots:
            if math.hypot(s["x"] - x, s["y"] - y) < 18.0:
                s["hits"] = min(999, s.get("hits", 1) + 1)
                s["ts"] = int(time.time())
                return
        spots.append({"x": round(x, 1), "y": round(y, 1), "tag": tag, "hits": 1, "ts": int(time.time())})
        if len(spots) > 80:
            spots.sort(key=lambda item: (item["hits"], item.get("ts", 0)), reverse=True)
            self.ambushes[zkey] = spots[:80]
        self.save()

    def get_zone_hotspots(self, zone_id: str) -> list[dict]:
        return self.data.get(str(zone_id), [])

    def get_zone_ambushes(self, zone_id: str) -> list[dict]:
        return self.ambushes.get(str(zone_id), [])

    def get_golden_route(self, zone_id: str, lp_x: float, lp_y: float) -> list[tuple[float, float]]:
        spots = self.get_zone_hotspots(zone_id)
        if len(spots) < 2:
            return []
        top = sorted(
            spots,
            key=lambda s: (s.get("best_ench", 0) * 10 + s.get("best_tier", 0), s.get("hits", 1)),
            reverse=True
        )[:18]
        unvisited = [(s["x"], s["y"]) for s in top]
        route = []
        cx, cy = lp_x, lp_y
        while unvisited:
            nearest = min(unvisited, key=lambda pt: (pt[0] - cx) ** 2 + (pt[1] - cy) ** 2)
            route.append(nearest)
            unvisited.remove(nearest)
            cx, cy = nearest
        return route


class RadarState(QObject):
    """Thread-safe 1000Hz Solo Zero-to-Hero Engine: Anti-Gank + Cooldowns + DPS + Juicy Loot + Fame Hunter + 60s Replay."""
    players_changed = Signal()
    instant_repaint_signal = Signal()
    zone_changed = Signal(str)
    log_signal = Signal(str)
    evolution_changed = Signal()
    killfeed_changed = Signal()
    ws_status_changed = Signal(str, str)
    update_progress_signal = Signal(int, str)
    update_finished_signal = Signal(dict)
    ota_checked_signal = Signal(dict)
    db_updated_signal = Signal(str, bool)
    market_updated_signal = Signal(str)
    caerleon_deals_signal = Signal(object, str)
    engine_built_signal = Signal(bool)
    demo_state_changed = Signal(bool)

    def __init__(self, db: GameDatabases, hotspots: HotspotManager, evo: SelfEvolvingEngine, audio: TacticalAudioEngine, plugin_mgr: PluginManager | None = None):
        super().__init__()
        self.db = db
        self.hotspots = hotspots
        self.evo = evo
        self.audio = audio
        self.plugin_mgr = plugin_mgr
        self.lock = threading.RLock()
        self._saved_real_zone = None

        self.cfg = dict(DEFAULT_SETTINGS)
        self._load_settings()

        self.zone_id = ""
        self.zone_name = ""
        self.zone_tier = 0
        self.zone_pvp = "unknown"  # "safe", "yellow", "red", "black", "unknown"
        self.lp_x = 0.0
        self.lp_y = 0.0
        self.lp_tx = 0.0
        self.lp_ty = 0.0
        self.lp_speed = 0.0
        self.lp_last_move_ts = 0.0
        self.lp_heading = 0.0
        self.lp_dir_x = 0.0
        self.lp_dir_y = 1.0
        self._raw_anchor_x = None
        self._raw_anchor_y = None
        self.live_screen_ang = None      # Smooth screen-space arrow angle (degrees, 0=UP, +90=RIGHT)
        self.live_mouse_ts = 0.0
        self.auto_align_active = False
        self.auto_align_start_pos = None
        self.auto_align_mouse_samples = []
        self.auto_align_segments = []    # [(dx_w, dy_w, mouse_rad), ...] for unique L-turn matrix lock!
        self.auto_align_until = 0.0
        self._passive_start_pos = None
        self._passive_mouse_samples = []
        self._passive_segments = []
        self._passive_verified = False
        self.draw_x = 0.0
        self.draw_y = 0.0
        self.motion_trail = deque(maxlen=28)
        self.ledger = TripProfitLedger(db, log_cb=lambda m: self.log_signal.emit(m))
        self.last_activity_ts = time.time()
        self.last_ws_pkt_ts = 0.0          # v52.0 Dead-Man Switch: exact wall-clock timestamp of last real Photon packet!
        self.last_hostile_seen_ts = 0.0    # v52.0 BZ Recall Lock: timestamp of last ganker/scout/ghost seen in lethal zone!

        # Bubble Shield & Gate-Camp
        self.bubble_until = 0.0
        self.zone_enter_ts = 0.0
        self.zone_enter_pos = (0.0, 0.0)

        # Live World Entities & Zone Freshness Tracker (بكر vs محلوقة)
        self.harvestables = {}
        self._dormant_harvestables = {}  # v59.7: Keeps depleted nodes so EV_HARVEST_CHANGE revives them when they regrow!
        self.zone_full_nodes_seen = set()
        self.zone_depleted_nodes_seen = set()
        self.respawns = {}
        self.players = {}
        self.ghosts = {}
        self.mobs = {}
        self.mists = {}
        self.dungeons = {}
        self.chests = {}
        self.cages = {}
        self.fishing = {}
        self.tracks = {}         # id -> {x, y, name, ts} (Hunting Tracks EV 558)
        self.safe_portal = None  # {x, y, ts} (v23.0 S.A.F.E. Return Portal EV 607!)
        self.zergs = []          # [{x, y, radius, ts}]
        # v25.1 TRUE LIVE MULTI-ACCOUNT PROFILE STATE + OFFICIAL EUROPE API + EQUIPMENT OBJECT RESOLVER
        self.market_refiner = LiveMarketRefiner(db)
        self.profile_fetcher = OfficialAccountProfileFetcher()
        self.ai_brain = SelfEvolvingAIBrain(BASE)
        self.in_mist = False
        self.in_abbey = False
        self.in_solo_dng = False
        self.mist_tier = 0
        self.mist_name = ""
        self.mist_lethal = False
        self.red_zone_hostiles = 0
        self.shrines = {}
        self.danger_zones = {}  # eid -> {x, y, radius, until} (Live red AoE circles & mob casts!)
        self.loot_drops = {}    # eid -> {x, y, ts} (Live dropped loot bags from EV_NEW_LOOT 98!)
        self.packet_stats = {"total": 0, "mists": 0, "mobs": 0, "res": 0, "chests": 0, "players": 0, "market": 0, "profile": 0}
        self._last_instant_emit_ts = 0.0
        self._last_players_emit_ts = 0.0
        self._last_ai_rec_ts = time.time()
        self._last_ai_silver = 0
        self._last_ai_fame = 0
        self.self_api_profile: dict | None = None
        self.self_server_tag = "EU"
        self.self_char_name = ""
        self.self_guild_name = ""
        self.self_alliance_name = ""
        self.self_faction_name = ""
        self.self_faction_id = 0
        self.zvz = FactionZvZEngine()
        self.bz_intel = UncatchableBZEngine()
        self.caerleon_bm = CaerleonBMScanner()
        self.pvp_tactics = UniqueEntityAlertTracker()
        self.xor_solver = PacketXorSolver()
        self.xor_solver.on_solved_cb = self._on_xor_key_solved
        self.patch_healer = GamePatchSelfHealer(BASE, evo_ref=self.evo, log_cb=lambda m: self.log_signal.emit(m))
        self.patch_healer.apply_to_module_globals(globals())
        self.active_fights: dict = {}
        self.competitor_depletions: list = []
        self.bank_alert_fired = False
        self.pkt_demo_active = False
        self.zone_live_verified = False
        self.db.on_map_ready_cb = lambda: self._emit_instant_repaint(urgent=True)
        self.self_entity_id = None
        self._self_eid_votes = {}         # v52.2 Zero-Gate SelfEID inference votes: eid -> count
        self._last_zerogate_ocr_ts = 0.0
        self.self_hp = 2000.0
        self.self_max_hp = 2000.0
        self.self_hp_pct = 100.0
        self.self_mana = 200.0
        self.self_max_mana = 200.0
        self.self_mana_pct = -1.0          # -1 until first EV_ENERGY_UPDATE / EV_REGEN_ENERGY arrives!
        self.self_mount_hp_pct = 100.0
        self.self_mount_max_hp = 1000.0
        self.self_in_combat_pve = False
        self.self_in_combat_pvp = False
        self.self_overloaded = False
        self.self_spell_cds = {}           # slot/spell_id -> ready_at_ts
        self.self_active_buffs = []
        self.self_mounted = False
        self.self_mount_event_ts = 0.0     # v46.0: Ground-truth timestamp of last EV_MOUNTED/HARVEST state change!
        self.xray_ev_counts = {}           # ev_code -> count
        self.xray_op_counts = {}           # op_code -> count
        self.xray_samples = {}             # key_name -> compact param keys/types sample
        self.ws_connected_ok = False
        self.self_mount_pos = None          # (mx, my) exact horse anchor recorded on dismount!
        self.self_mount_casting_until = 0.0
        self.last_combat_ts = 0.0
        self.last_dmg_taken_ts = 0.0       # v44.3: ONLY set on REAL EV_HEALTH_UPDATE damage (dmg <= -15), NEVER dismount HP drift!
        self.self_knockdown_until = 0.0
        self.self_min_durability_pct = 100.0
        self.self_item_durability = {}     # v52.1: item_id -> durability% (0..100)
        self.self_item_max_dur = {}        # v52.1: item_id -> max raw durability seen (normalizes 30000/90000/100 scales!)
        self.repair_stations = {}          # v51.0: eid -> {x, y, name} live Repair Stations detected from EV_45/EV_50!
        self.zone_exits = []
        self.zone_terrain = {"roads": [], "obstacles": []}
        self.zone_native_bounds = None               # v53.3: Native `.cluster.bin` Exit Gates loaded automatically for Manual BZ Play!
        self._last_guild_gang_alert = {}   # v53.3: guild_low -> last alert ts (Same-Guild Gank Squad detector)
        self._last_chase_alert_ts = 0.0    # v53.3: Fast Pursuit / Closing-In warning cooldown
        self.travel_points = {}            # v52.4: eid -> {x, y} Travel Planner NPCs (EV_213) to NEVER click by mistake!
        self.city_door_hazards = {}        # v52.4: eid -> {x, y, name} Bank/Market/Portal doors to NEVER walk into!
        self.last_enemy_cast_event = None
        self.fishing_state = "idle"
        self.fishing_cast_confirmed_ts = 0.0
        self.self_harvesting_active = False
        self.self_last_harvest_ts = 0.0
        self._last_op_mount_ts = 0.0
        self._last_op_harvest_ts = 0.0
        self._suppress_n_hotkey_until = 0.0
        self.intel = StrategicIntelEngine()
        self.last_fame_gain_ts = 0.0
        self.autofarm_ref = None
        self.self_profile_synced = False
        self.self_silver_known = False
        self.self_ip_known = False
        self.self_ip_source = "cfg"  # "manual" | "ocr" | "base_gear" | "cfg"
        self.self_silver = 0
        self.self_gold = 0
        self.self_total_fame = 0
        self.self_pve_fame = 0
        self.self_gather_fame = 0
        self.self_kill_fame = 0
        self.self_lp = 0
        self.self_respec = 0
        self.self_focus = 0
        self.self_might = 0
        self.self_bag_est = 0
        self.self_journal_claimable = 0
        self.self_own_ip = 0
        self.self_weapon_name = ""
        self.self_equip_ids: list = []
        self.equip_obj_map: dict[int, dict] = {}   # objectId -> {type_id, quality, ench}
        self._last_join_params: dict = {}
        self._last_join_ts: float = 0.0
        self.self_gear_unique_ids: list[str] = []  # Worn item unique names for Sidebar Gear Icons!
        self.self_tools_tier: dict[str, int] = {}
        self.self_has_journals = False
        self.self_achievements_seen = 0
        self.self_packets_read = 0
        self.kill_feed = deque(maxlen=25)  # [{ts, text, danger}]

        # Solo Session Analytics (Silver/hr, Fame/hr, Zone Profit Leaderboard)
        self.session_start_ts = time.time()
        self.session_silver = 0
        self.session_fame = 0
        self.zone_stats = {}     # zone_name -> {"silver": int, "fame": int, "nodes": int}

        # 60s Black-Box Tactical Replay Ring Buffer (120 frames @ 0.5s)
        self.replay_ring = deque(maxlen=120)
        self._last_ring_ts = 0.0
        self.replay_active = False
        self.replay_frames = []
        self.replay_idx = 0
        self._last_replay_step = 0.0

        self.demo_mode = False
        self.mini_pill_mode = False

        self.active_banner = ""
        self.active_banner_detail = ""
        self.active_banner_color = "#DC2626"
        self.active_banner_until = 0.0
        self.edge_flash_color = ""
        self.edge_flash_until = 0.0

    def _load_settings(self):
        if SETTINGS_FILE.exists():
            try:
                saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    saved.pop("guild_whitelist", None)
                    saved.pop("show_guild", None)
                    old_rev = int(saved.get("ui_rev", 0))
                    self.cfg.update(saved)
                    # Auto-upgrade v12.2 cluttered visual defaults -> v12.3 Ultra-Clean defaults once
                    if old_rev < 210:
                        self.cfg["ui_rev"] = 210
                        self.cfg["shape"] = "square"
                        self.cfg["camera_mode"] = "player_center"
                        self.cfg["minimap_iso_squash"] = False
                        self.cfg["glass_mode"] = False
                        self.cfg["map_angle"] = 135
                        self.cfg["flip_x"] = True
                        self.cfg["flip_map_y"] = False
                        self.cfg["auto_self_align"] = True
                        self.cfg["mouse_heading_sync"] = False
                        self.cfg["vendetta_radar_sweep"] = False
                        self.cfg["show_map_bg"] = True
                        self.cfg["show_resource_clusters"] = True
                        self.cfg["map_brightness"] = 0.96
                        self.cfg["zoom"] = 0.88
                        self.cfg["icon_scale"] = 1.0
                        self.cfg["opacity"] = 0.96
                        self.cfg["show_map_labels"] = False
                        self.cfg["show_res_names"] = False
                        self.cfg["voice_callouts"] = True
                        self.cfg["sound_enabled"] = True
                    if old_rev < 541:
                        self.cfg["ui_rev"] = 541
                        self.cfg["voice_lang"] = "en"
                        self.cfg["calm_alerts_mode"] = True
                        self.cfg["clean_millions_mode"] = True
                        self.cfg["show_edge_flash"] = False
                        self.cfg["show_ambush_heatmap"] = False
                        self.cfg["show_hotspots"] = False
                        self.cfg["show_respawn_rings"] = False
                        self.cfg["show_resource_clusters"] = False
                        self.cfg["bz_mob_aggro_rings"] = False
                        self.cfg["bz_fresh_footprints"] = False
                        self.cfg["calm_gatherer_callout"] = False
                        self.cfg["map_angle"] = 135
                        self.cfg["flip_x"] = True
                        self.cfg["auto_self_align"] = False
                        self.cfg["anti_overlap"] = False
                        try:
                            self.evo.purge_instanced_zone_bounds()
                        except Exception:
                            pass
                    self.audio.set_voice_lang(self.cfg.get("voice_lang", "eg"))
                    self.audio.set_calm_mode(bool(self.cfg.get("calm_alerts_mode", True)))
                    self.audio.set_elevenlabs(self.cfg.get("elevenlabs_api_key", ""), self.cfg.get("elevenlabs_voice_id", ""))
                    if old_rev < 532:
                        self.cfg["ui_rev"] = 532
                        self.cfg["map_angle"] = 135
                        self.cfg["flip_x"] = True
                        self.cfg["flip_map_y"] = False
                        self.cfg["auto_self_align"] = False
                        self.cfg["anti_overlap"] = False
                        self.cfg["icon_scale"] = max(1.06, float(self.cfg.get("icon_scale", 1.08)))
                        self.cfg["map_brightness"] = min(0.90, float(self.cfg.get("map_brightness", 0.88)))
                        try:
                            self.evo.purge_instanced_zone_bounds()
                        except Exception:
                            pass
                        self.cfg["pro_sniper_mode"] = True
                        self.cfg["color_theme"] = "midnight_comfort"
                        self.cfg["voice_lang"] = "en"
                        self.cfg["silence_safe_zones"] = True
                        self.cfg["auto_sync_profile_on_i"] = False
                        self.cfg.setdefault("calm_gatherer_callout", True)
                        self.cfg.setdefault("show_tracks", True)
                        self.cfg.setdefault("show_player_gear_icons", True)
                        self.cfg.setdefault("custom_maps_dir", "")
                        self.save_settings()
                    if old_rev < 290:
                        self.cfg["ui_rev"] = 290
                        self.cfg["map_brightness"] = 1.0
                        self.cfg["opacity"] = 0.98
                        self.cfg["pro_sniper_mode"] = False
                        self.cfg["min_silver_value"] = 0
                        self.cfg["min_tier"] = min(4, int(self.cfg.get("min_tier", 4)))
                        self.cfg.setdefault("map_quality", "ultra_vivid")
                        self.save_settings()
                    self.db.set_map_quality(str(self.cfg.get("map_quality", "ultra_vivid")))
                    if self.cfg.get("custom_maps_dir"):
                        self.db._discover_local_openradar_assets(str(self.cfg.get("custom_maps_dir")))
                    if old_rev < 625:
                        self.cfg["ui_rev"] = 625
                        self.cfg["map_bg_mode"] = "auto"
                        self.cfg["map_bg_rot_deg"] = 270
                        self.cfg["map_bg_flip_x"] = False
                        self.cfg["map_bg_scale"] = 1.0
                        self.cfg["glass_mode"] = False
                        self.cfg["show_native_cluster_terrain"] = False
                        self.cfg["auto_sync_map_on_m"] = False
                        if float(self.cfg.get("zoom", 0.65)) < 0.52:
                            self.cfg["zoom"] = 0.65
                        # v62.5: Purge ALL corrupted 3D `*_captured.png` snapshots so every map restores its crisp HD original!
                        try:
                            for _bad_cap in MAPS_CACHE_DIR.glob("*_captured.png"):
                                _bad_cap.unlink(missing_ok=True)
                            self.db._rebuild_map_index()
                        except Exception:
                            pass
                        self.cfg["map_angle"] = 135
                        self.cfg["flip_x"] = True
                        self.cfg["flip_map_y"] = False
                        self.cfg["auto_self_align"] = False
                        self.cfg["anti_overlap"] = False
                        self.cfg["voice_lang"] = "en"
                        self.cfg["silence_safe_zones"] = True
                        self.cfg["zero_fps_drop_mode"] = True
                        self.cfg["notify_peaceful_passers"] = True
                        self.cfg["auto_sync_profile_on_i"] = False
                        self.cfg["color_theme"] = "midnight_comfort"
                        self.save_settings()
                    self.cfg.setdefault("auto_self_align", False)
                    _rm_cur = self.cfg.get("res_matrix")
                    if not isinstance(_rm_cur, dict):
                        _rm_cur = {}
                    for _rk_d in ("hide", "log", "fiber", "ore", "rock"):
                        _r_row = _rm_cur.get(_rk_d)
                        if not isinstance(_r_row, dict):
                            _rm_cur[_rk_d] = {
                                "on": bool(self.cfg.get(f"res_{_rk_d}", True)),
                                "min_t": max(1, min(8, int(self.cfg.get("min_tier", 4)))),
                                "max_t": max(1, min(8, int(self.cfg.get("max_tier", 8)))),
                                "e0": bool(self.cfg.get("ench_0", True)),
                                "e1": bool(self.cfg.get("ench_1", True)),
                                "e2": bool(self.cfg.get("ench_2", True)),
                                "e3": bool(self.cfg.get("ench_3", True)),
                                "e4": bool(self.cfg.get("ench_4", True)),
                                "arrow": True,
                            }
                        else:
                            _r_row.setdefault("on", bool(self.cfg.get(f"res_{_rk_d}", True)))
                            _r_row.setdefault("min_t", 4)
                            _r_row.setdefault("max_t", 8)
                            for _ek_i in range(5):
                                _r_row.setdefault(f"e{_ek_i}", True)
                            _r_row.setdefault("arrow", True)
                    self.cfg["res_matrix"] = _rm_cur
                    # v59.1 EXACT-MAP STARTUP: Do NOT lock a stale `last_zone_id` as verified!
                    # Let live OP_JOIN OR Zero-Gate minimap OCR detect your ACTUAL current zone immediately!
                    if False:
                        if old_rev < 152:
                            self.cfg["shape"] = "circle"
                            self.cfg["camera_mode"] = "player_center"
                            self.cfg["minimap_iso_squash"] = False
                            self.cfg["glass_mode"] = False
                            self.cfg["zoom"] = 0.54
                            self.cfg["icon_scale"] = 1.08
                            self.cfg["opacity"] = 0.92
                            self.cfg["show_ingame_side_hud"] = False
                            self.cfg["show_zone_memory"] = False
                            self.cfg["show_zone_info"] = True
                            self.cfg["show_target_guide"] = True
                            self.cfg["auto_scale_filters"] = True
                            self.cfg["show_compact_threat_strip"] = True
                            self.cfg["show_motion_trail"] = False
                            self.cfg["stream_mute_audio"] = False
                            self.cfg["auto_hide_on_alttab"] = True
                            self.cfg["min_silver_value"] = 2500
                            self.cfg["anti_overlap"] = True
                            self.cfg["fame_min"] = max(4500, int(self.cfg.get("fame_min", 4500)))
                            self.cfg.setdefault("premium_target_silver", 28000000)
                            self.cfg.setdefault("color_theme", "graphite_pro")
                        self.cfg["ui_rev"] = 155
                        self.cfg["map_angle"] = -135
                        self.cfg["flip_x"] = False
                        self.cfg["flip_map_y"] = False
                        self.cfg["mouse_heading_sync"] = True
                        self.save_settings()
            except Exception:
                pass

    def save_settings(self):
        try:
            with self.lock:
                snap = json.dumps(dict(self.cfg), indent=2, ensure_ascii=False)
            tmp = SETTINGS_FILE.with_suffix(".tmp")
            tmp.write_text(snap, encoding="utf-8")
            tmp.replace(SETTINGS_FILE)
        except Exception:
            pass

    def reset_session_stats(self):
        with self.lock:
            self.session_start_ts = time.time()
            self.session_silver = 0
            self.session_fame = 0
            self.zone_stats.clear()
        self.ledger.start_new_trip()

    def _is_stream_muted(self) -> bool:
        return bool(self.cfg.get("stream_proof", True) and self.cfg.get("stream_mute_audio", True))

    def is_safe_audio_muted(self) -> bool:
        """v58.0 HARD SAFE-ZONE SILENCER: 100% ZERO voice & ZERO chimes in Cities, Blue Zones,
        Portal Cities, Hideouts, Islands, and before crossing your first gate (unless Demo is running!)."""
        if self.demo_mode:
            return False
        if not self.cfg.get("silence_safe_zones", True):
            return False
        return (self.zone_pvp in ("safe", "unknown", "")) or (self.get_effective_pvp() == "safe")

    def trigger_banner(self, text: str, color: str, beep_freq: int = 0, detail: str = "",
                       flash: bool = True, voice_phrase: str = "", priority: str = "normal",
                       chime_kind: str = "", voice_cat: str = "general"):
        now = time.time()
        self.active_banner = text
        self.active_banner_detail = detail
        self.active_banner_color = color
        self.active_banner_until = now + (6.0 if priority == "critical" else 4.8)
        is_test_cat = (voice_cat == "test")
        safe_muted = (not is_test_cat) and self.is_safe_audio_muted()
        muted = self._is_stream_muted() or safe_muted
        if flash and not safe_muted and self.cfg.get("show_edge_flash", False) and not self.cfg.get("calm_alerts_mode", True):
            self.edge_flash_color = color
            self.edge_flash_until = now + 2.8
        self.audio.set_calm_mode(bool(self.cfg.get("calm_alerts_mode", True)))
        if (chime_kind or beep_freq) and not muted:
            self.audio.play_tone(
                beep_freq or 740, 120,
                enabled=self.cfg.get("sound_enabled", True),
                stream_muted=muted, kind=chime_kind, priority=priority
            )
        if voice_phrase and not muted:
            self.audio.set_voice_lang("en")
            self.audio.speak_callout(
                voice_phrase,
                enabled=self.cfg.get("voice_callouts", True),
                stream_muted=muted, priority=priority, category=voice_cat
            )

    def _try_calibrate_join_keys(self, exact_silver: int | None = None, exact_gold: int | None = None):
        """v26.0 Self-Calibrating Future-Proof Packet Mapper:
        Matches verified Silver/Gold against the last OP_JOIN packet and permanently locks the exact param keys!"""
        changed = False
        with self.lock:
            jp = dict(self._last_join_params)
        if not jp:
            return
        if exact_silver is not None and exact_silver >= 10:
            for k, v in jp.items():
                ks = str(k)
                if ks in ("0", "2", "8", "9", "253"):
                    continue
                if isinstance(v, (int, float)) and v > 0:
                    if int(v // 10000) == exact_silver or int(v) == exact_silver:
                        with self.lock:
                            if self.cfg.get("op_join_silver_key") != ks:
                                self.cfg["op_join_silver_key"] = ks
                                changed = True
                        break
        if exact_gold is not None and exact_gold >= 1:
            for k, v in jp.items():
                ks = str(k)
                if ks in ("0", "2", "8", "9", "253", self.cfg.get("op_join_silver_key", "")):
                    continue
                if isinstance(v, (int, float)) and v > 0:
                    if int(v // 10000) == exact_gold or int(v) == exact_gold:
                        with self.lock:
                            if self.cfg.get("op_join_gold_key") != ks:
                                self.cfg["op_join_gold_key"] = ks
                                changed = True
                        break
        if changed:
            self.save_settings()
            self.log_signal.emit(f"[AUTO-CALIB] ✅ تم معايرة مفتاح قراءة السيلفر أوتوماتيك من OP_JOIN (Key #{self.cfg.get('op_join_silver_key')}) للأبد!")

    def _recompute_self_gear_from_ids(self, eq_list: list, allow_direct_type_id: bool = False):
        """v61.3 EXACT 6-SLOT ALBION EQUIPMENT & IP RESOLVER:
        - NEVER feeds raw inventory objectIds (>12500 or unmapped) as bogus itemTypeIds!
        - Includes Cape (slot 6) & doubles 2H Weapons (matching Albion official 6-slot Average IP formula!).
        - NEVER overwrites a manually locked or I-screen OCR exact IP (which includes Destiny Board Spec!)."""
        if not isinstance(eq_list, list) or not eq_list:
            return
        with self.lock:
            omap = dict(self.equip_obj_map)
            self.self_equip_ids = list(eq_list)
            ip_locked = bool(self.cfg.get("my_ip_locked", False)) or (self.self_ip_source in ("manual", "ocr"))

        slot_ips: dict[int, int] = {}
        slot_names: dict[int, str] = {}
        w_disp = ""
        unames = []
        q_bonus = {1: 0, 2: 20, 3: 40, 4: 60, 5: 100}
        wear_kws = ("_MAIN_", "_2H_", "_OFF_", "_HEAD_", "_ARMOR_", "_SHOES_", "_CAPE", "_BAG", "_MOUNT_")
        for s_i, raw_id in enumerate(eq_list[:10]):
            if not raw_id or not isinstance(raw_id, (int, float)) or int(raw_id) <= 0:
                continue
            rid = int(raw_id)
            meta = omap.get(rid)
            if meta:
                tid_r = int(meta["type_id"])
                extra_ip = int(meta.get("ench", 0)) * 100 + q_bonus.get(int(meta.get("quality", 1)), 0)
            elif allow_direct_type_id and 1 <= rid <= 12500:
                tid_r = rid
                extra_ip = 0
            else:
                continue
            unm_e, ip_v = self.db.get_item_info(tid_r)
            if unm_e:
                u_up = unm_e.upper()
                if (not meta) and (not any(wk in u_up for wk in wear_kws)):
                    continue
                slot_names[s_i] = unm_e
                if s_i in (0, 1, 2, 3, 4, 6):
                    unames.append(unm_e)
                    if ip_v > 0:
                        slot_ips[s_i] = int(ip_v) + extra_ip
                if s_i == 0:
                    w_disp = re.sub(r"^T(\d)_", r"T\1 ", unm_e).replace("_MAIN_", " ").replace("_2H_", " ").replace("_", " ").strip()[:24]

        ip_terms = []
        if 0 in slot_ips:
            ip_terms.append(slot_ips[0])
            is_2h = ("_2H_" in slot_names.get(0, "").upper()) or (1 not in slot_ips and (len(eq_list) < 2 or not eq_list[1]))
            if is_2h:
                ip_terms.append(slot_ips[0])
        if 1 in slot_ips:
            ip_terms.append(slot_ips[1])
        for cs in (2, 3, 4, 6):
            if cs in slot_ips:
                ip_terms.append(slot_ips[cs])

        if w_disp or ip_terms or unames:
            with self.lock:
                self.self_profile_synced = True
                self.self_packets_read += 1
                if unames:
                    self.self_gear_unique_ids = unames[:6]
                if w_disp:
                    self.self_weapon_name = w_disp
                if len(ip_terms) >= 3 and (not ip_locked):
                    self.self_own_ip = int(round(sum(ip_terms) / float(len(ip_terms))))
                    self.self_ip_known = True
                    self.self_ip_source = "base_gear"
                    self.cfg["my_ip"] = self.self_own_ip

    def _trigger_official_api_sync(self, char_name: str):
        clean = (char_name or "").strip()
        if not clean:
            return
        def _on_api_prof(prof: dict):
            with self.lock:
                if (self.self_char_name or "").lower() != (prof.get("name") or "").lower():
                    return
                self.self_api_profile = prof
                self.self_server_tag = str(prof.get("server") or "EU")
                if prof.get("guild"):
                    self.self_guild_name = prof["guild"]
                if prof.get("alliance"):
                    self.self_alliance_name = prof["alliance"]
                self.self_total_fame = max(self.self_total_fame, int(prof.get("total_fame") or 0))
                self.self_pve_fame = int(prof.get("pve_fame") or 0)
                self.self_gather_fame = int(prof.get("gather_fame") or 0)
                self.self_kill_fame = int(prof.get("kill_fame") or 0)
        self.profile_fetcher.fetch_async(clean, on_done=_on_api_prof)

    def apply_screen_profile(self, res: dict):
        """Applies verified data from Zero-Ban Native Windows OCR (I + F1) and auto-calibrates OP_JOIN keys!"""
        if not isinstance(res, dict) or not res.get("ok"):
            return
        cname = str(res.get("char_name") or "").strip()
        ip_v = res.get("ip")
        sil_v = res.get("silver")
        gld_v = res.get("gold")
        emv_v = res.get("est_market_value")
        with self.lock:
            self.self_profile_synced = True
            self.self_packets_read += 1
            if cname:
                if self.self_char_name and self.self_char_name.lower() != cname.lower():
                    self.self_guild_name = ""
                    self.self_alliance_name = ""
                    self.self_api_profile = None
                    self.self_total_fame = 0
                self.self_char_name = cname
            if isinstance(ip_v, int) and 150 <= ip_v <= 2600:
                self.self_own_ip = ip_v
                self.self_ip_known = True
                self.self_ip_source = "ocr"
                self.cfg["my_ip"] = ip_v
            if isinstance(sil_v, int) and sil_v >= 0:
                self.self_silver = sil_v
                self.self_silver_known = True
            if isinstance(gld_v, int) and gld_v >= 0:
                self.self_gold = gld_v
            if isinstance(emv_v, int) and emv_v >= 0:
                self.self_bag_est = emv_v
        if isinstance(ip_v, int) and 150 <= ip_v <= 2600:
            with self.lock:
                for pl_obj in self.players.values():
                    self._classify_player(pl_obj)
        if cname:
            self._trigger_official_api_sync(cname)
        self._try_calibrate_join_keys(exact_silver=sil_v, exact_gold=gld_v)

    def get_res_rule(self, kind: str) -> dict:
        """Returns the independent per-resource filter dict `{on, min_t, max_t, e0..e4, arrow}`."""
        k = str(kind or "hide").lower()
        rm = self.cfg.get("res_matrix")
        if isinstance(rm, dict) and isinstance(rm.get(k), dict):
            return rm[k]
        return {
            "on": bool(self.cfg.get(f"res_{k}", True)),
            "min_t": int(self.cfg.get("min_tier", 4)),
            "max_t": int(self.cfg.get("max_tier", 8)),
            "e0": bool(self.cfg.get("ench_0", True)),
            "e1": bool(self.cfg.get("ench_1", True)),
            "e2": bool(self.cfg.get("ench_2", True)),
            "e3": bool(self.cfg.get("ench_3", True)),
            "e4": bool(self.cfg.get("ench_4", True)),
            "arrow": True,
        }

    def matches_resource_filter(self, kind: str, tier: int, ench: int, for_arrow: bool = False) -> bool:
        """v61.4 UNIFIED PER-RESOURCE SPEC & ARROW FILTER:
        Obeyed identically by Radar Icons, Living Resource Mobs, Screen Direction Arrows, Offscreen Rim Tags & Audio!"""
        cfg = self.cfg
        fmode = str(cfg.get("focus_mode", "dual"))
        sfocus = str(cfg.get("single_focus", "all"))
        if fmode == "fame" or sfocus in ("mists", "tracks"):
            return False
        k = str(kind or "hide").lower()
        if sfocus in ("hide", "fiber", "ore", "log", "rock") and k != sfocus:
            return False
        t = int(tier or 0)
        e = max(0, min(4, int(ench or 0)))
        if fmode == "money" and e < 2 and t < 7:
            return False
        rule = self.get_res_rule(k)
        if not rule.get("on", True):
            return False
        if for_arrow and not rule.get("arrow", True):
            return False
        min_t = int(rule.get("min_t", 4))
        max_t = int(rule.get("max_t", 8))
        if t < min_t or t > max_t:
            return False
        if not bool(rule.get(f"e{e}", True)):
            return False
        return True

    @staticmethod
    def _classify_living_res_kind(up: str, loot_tag: str, cat: str = "") -> str:
        """v62.3 EXACT TOKEN-SAFE LIVING RESOURCE CLASSIFIER:
        Checks exact `loot_tag` prefix first, then underscore-delimited tokens — NEVER confuses `FOREST` with `ORE`!"""
        lt = str(loot_tag or "").upper().strip()
        if lt:
            if lt.startswith("FIBER"): return "fiber"
            if lt.startswith("WOOD"):  return "log"
            if lt.startswith("ORE"):   return "ore"
            if lt.startswith("ROCK"):  return "rock"
            if lt.startswith("HIDE"):  return "hide"
        toks = set(str(up or "").upper().split("_"))
        if "FIBER" in toks or "DRYAD" in toks: return "fiber"
        if "WOOD" in toks or "ENT" in toks or "TREANT" in toks: return "log"
        if "ORE" in toks or "OREGIANT" in toks: return "ore"
        if "ROCK" in toks or "ROCKGIANT" in toks or "EARTHELEMENTAL" in toks: return "rock"
        if "HIDE" in toks or str(cat or "").lower() == "hidemob": return "hide"
        return "hide"

    def _type_num_to_kind(self, tnum: int) -> str:
        if 0 <= tnum <= 5:
            return "log"
        if 6 <= tnum <= 10:
            return "rock"
        if 11 <= tnum <= 15:
            return "fiber"
        if 16 <= tnum <= 22:
            return "hide"
        if 23 <= tnum <= 27:
            return "ore"
        if self.cfg.get("auto_learn_unknowns", True):
            self.evo.learn_unknown_harvestable(tnum, 0)
        return "hide"

    def set_zone(self, new_zone_id: str, preserve_entities: bool = False):
        if not new_zone_id or str(new_zone_id) == self.zone_id:
            return
        now = time.time()
        with self.lock:
            prev_pvp = self.zone_pvp
            self.zone_id = str(new_zone_id)
            z = self.db.get_zone_info(self.zone_id)
            self.zone_name = z.get("name", self.zone_id)
            self.zone_tier = int(z.get("tier") or 0)
            raw_pvp = str(z.get("pvpType") or "yellow").lower()
            ztype_u = str(z.get("type") or "").upper()
            zfile_u = str(z.get("file") or "").upper()
            zid_u = self.zone_id.upper()
            # v17.0 FIX: Roads of Avalon (TUNNEL_*) are ALWAYS full-loot Black Zones (except Hideout interiors)!
            if ("TUNNEL_" in ztype_u or "TUNNEL_" in zfile_u) and "HIDEOUT" not in ztype_u and "HIDEOUT" not in zfile_u:
                raw_pvp = "black"
            # v27.0 COMPLETE MISTS & ABBEY INSTANCE DETECTION (works even when @MISTS_* is NOT in zones.json!)
            is_mist_z = any(k in zid_u or k in ztype_u or k in zfile_u for k in ("MIST", "ABBEY", "BRECILIEN"))
            is_abbey_z = ("ABBEY" in zid_u or "ABBEY" in ztype_u or "ABBEY" in zfile_u)
            is_random_inst = is_mist_z or ("DNG" in zid_u) or ("CORRUPT" in zid_u) or ("HELLGATE" in zid_u) or ("TUNNEL_" in zfile_u)
            self.in_mist = is_mist_z
            self.in_abbey = is_abbey_z
            is_solo_dng_z = bool(("RANDOMDUNGEON" in zid_u or "DNG" in zid_u) and (not is_mist_z) and ("CORRUPT" not in zid_u) and ("HELLGATE" not in zid_u))
            self.in_solo_dng = is_solo_dng_z
            self.red_zone_hostiles = 0
            self.pvp_tactics.reset()
            self.active_fights.clear()
            self.competitor_depletions.clear()
            self._dormant_harvestables.clear()
            _zb_z = z.get("bounds") or {}
            if not self.demo_mode:
                if not preserve_entities:
                    self.xor_solver.on_zone_change()
                self.xor_solver.set_zone_bounds(_zb_z.get("min"), _zb_z.get("max"))
            self.repair_stations.clear()
            self.travel_points.clear()
            self.city_door_hazards.clear()
            self.zone_exits = []
            self.zone_terrain = {"roads": [], "obstacles": []}
            self.zone_native_bounds = None
            try:
                af_ref_z = getattr(self, "autofarm_ref", None)
                gf_z = getattr(af_ref_z, "game_files", None) if af_ref_z is not None else None
                if gf_z is not None and self.zone_id and not is_random_inst:
                    cl_z = gf_z.load_cluster_data(self.zone_id, str(z.get("file") or ""))
                    if cl_z:
                        if cl_z.get("exits"):
                            self.zone_exits = [
                                {"x": float(e["x"]), "y": float(e["y"]), "name": str(e.get("name") or "Exit"), "target": str(e.get("target") or "")}
                                for e in cl_z["exits"] if e.get("x") is not None and e.get("y") is not None
                            ]
                        if cl_z.get("bounds") and cl_z["bounds"].get("min") and cl_z["bounds"].get("max"):
                            self.zone_native_bounds = cl_z["bounds"]
                            if not self.demo_mode:
                                self.xor_solver.set_zone_bounds(cl_z["bounds"]["min"], cl_z["bounds"]["max"])
                        self.zone_terrain = {
                            "roads": list(cl_z.get("roads_bridges") or [])[:420],
                            "obstacles": list(cl_z.get("obstacles") or [])[:420],
                        }
            except Exception:
                pass
            if not z:
                if is_mist_z:
                    self.zone_name = "Knightfall Abbey" if is_abbey_z else ("Lethal Mists" if prev_pvp in ("red", "black") else "Mists (Non-Lethal)")
                    if self.zone_tier <= 0:
                        self.zone_tier = 6 if prev_pvp in ("red", "black") else 5
                elif "RANDOMDUNGEON" in zid_u or "DNG" in zid_u:
                    self.zone_name = "دنجن سولو (Solo Dungeon)"
                elif "CORRUPT" in zid_u:
                    self.zone_name = "دنجن كوربتد (Corrupted)"
                elif "HELLGATE" in zid_u:
                    self.zone_name = "هيل جيت (Hellgate)"
                elif "HIDEOUT" in zid_u:
                    self.zone_name = "هايد أوت (Hideout)"
                elif "@" in self.zone_name or len(self.zone_name) > 28:
                    self.zone_name = "منطقة داخلية (Instance)"
            if is_mist_z and raw_pvp not in ("black", "red"):
                if prev_pvp in ("red", "black") or "LETHAL" in zid_u or is_abbey_z:
                    raw_pvp = "black"
                else:
                    raw_pvp = "yellow"
            elif is_solo_dng_z and raw_pvp not in ("black", "red") and prev_pvp in ("red", "black"):
                raw_pvp = prev_pvp
            self.mist_lethal = (raw_pvp in ("black", "red"))
            self.zone_pvp = raw_pvp
            self.zone_enter_ts = now
            self.bubble_until = (now + 10.0) if self.zone_pvp in ("red", "black") else 0.0
            if not preserve_entities:
                for mp in (self.harvestables, self.respawns, self.players, self.ghosts,
                           self.mobs, self.mists, self.dungeons, self.chests, self.cages, self.fishing, self.tracks, self.shrines,
                           self.danger_zones, self.loot_drops):
                    mp.clear()
                self.zergs.clear()
            self.safe_portal = None
            self.self_mount_pos = None
            self.fishing_state = "idle"
            self.intel.reset_zone()
            self.bz_intel.reset_zone()
            self.db.clear_session_captured_map()
            self.motion_trail.clear()
            self.zone_full_nodes_seen.clear()
            self.zone_depleted_nodes_seen.clear()
            self._raw_anchor_x = None
            self._raw_anchor_y = None
            self._passive_start_pos = None
            self._passive_mouse_samples = []
        if not self.demo_mode:
            with self.lock:
                self.zone_live_verified = True
                self.cfg["last_zone_id"] = self.zone_id
                self.cfg["last_zone_ts"] = now
            self.save_settings()
        self.ledger.on_zone_join()
        self.db.prefetch_map_async(self.zone_id)
        self.zone_changed.emit(self.zone_name)
        self.players_changed.emit()

    def _find_any_xy(self, params: dict, pref_keys=("1", "7", "2", "3", "4", "8")):
        for k in pref_keys:
            xy = self._extract_xy(params.get(k))
            if xy:
                return xy
        for k, v in params.items():
            if str(k) in ("0", "252", "253"):
                continue
            xy = self._extract_xy(v)
            if xy:
                return xy
        return None

    def _all_param_strings(self, params: dict) -> str:
        parts = []
        for v in params.values():
            if isinstance(v, str) and v:
                parts.append(v.upper())
        return " ".join(parts)

    def _extract_xy(self, val) -> tuple[float, float] | None:
        if isinstance(val, list) and len(val) >= 2:
            try:
                x, y = float(val[0]), float(val[1])
                if math.isfinite(x) and math.isfinite(y):
                    return x, y
            except Exception:
                return None
        elif isinstance(val, dict) and val.get("type") == "Buffer":
            b = bytes(val.get("data", []))
            if len(b) >= 8:
                x, y = struct.unpack("<ff", b[:8])
                if math.isfinite(x) and math.isfinite(y) and abs(x) <= 2000.0 and abs(y) <= 2000.0:
                    return x, y
        return None

    def _parse_ev_move_buffer(self, val) -> tuple[float, float, float | None, float | None, float | None] | None:
        """v41.0 OFFICIAL ALBION ONLINE `EV_MOVE (3)` BINARY BUFFER DECODER!
        Albion packs Event 3 param["1"] as:
          byte  0     : flags (bit 0 = speed present, bit 1 = newPosition present, bit 2 = ...)
          bytes 1..8  : timestamp (8 bytes)
          bytes 9..16 : current posX, posY (2x little-endian float32!)
          bytes 17+   : optional speed (float32 if flags&1), optional targetX, targetY (2x float32 if flags&2)!
        Returns (x, y, speed, tx, ty) or None."""
        b = None
        if isinstance(val, dict) and val.get("type") == "Buffer":
            b = bytes(val.get("data", []))
        elif isinstance(val, (bytes, bytearray)):
            b = bytes(val)
        elif isinstance(val, list) and len(val) >= 17 and all(isinstance(v, int) for v in val[:17]):
            b = bytes(val)
        elif isinstance(val, str) and len(val) >= 20:
            try:
                import base64 as _b64
                b = _b64.b64decode(val)
            except Exception:
                return None
        if not b or len(b) < 17:
            return None
        try:
            flags = b[0]
            x, y = struct.unpack("<ff", b[9:17])
            if not (math.isfinite(x) and math.isfinite(y) and -1500.0 <= x <= 1500.0 and -1500.0 <= y <= 1500.0):
                return None
            off = 17
            spd = None
            tx = ty = None
            if (flags & 1) and len(b) >= off + 4:
                s_v = struct.unpack("<f", b[off : off + 4])[0]
                if math.isfinite(s_v) and 0.0 <= s_v <= 40.0:
                    spd = float(s_v)
                off += 4
            if (flags & 2) and len(b) >= off + 8:
                tx_v, ty_v = struct.unpack("<ff", b[off : off + 8])
                if math.isfinite(tx_v) and math.isfinite(ty_v) and -1500.0 <= tx_v <= 1500.0 and -1500.0 <= ty_v <= 1500.0:
                    tx, ty = float(tx_v), float(ty_v)
                off += 8
            return (float(x), float(y), spd, tx, ty)
        except Exception:
            return None

    def _record_replay_frame(self, now: float):
        if self.replay_active or (now - self._last_ring_ts < 0.5):
            return
        self._last_ring_ts = now
        frame = {
            "ts": round(now, 2),
            "zone": self.zone_name,
            "lp": [round(self.lp_x, 1), round(self.lp_y, 1), round(self.lp_heading, 2)],
            "players": [
                {
                    "name": pl["name"], "verdict": pl["verdict"], "ip": pl.get("ip", 0),
                    "weapon": pl.get("weapon", ""), "x": round(pl["x"], 1), "y": round(pl["y"], 1),
                    "vx": round(pl.get("vx", 0.0), 1), "vy": round(pl.get("vy", 0.0), 1),
                    "juicy": pl.get("juicy_loot", False), "dps": pl.get("dps", 0)
                }
                for pl in self.players.values()
            ],
        }
        self.replay_ring.append(frame)

    def save_blackbox_replay(self) -> Path | None:
        with self.lock:
            frames = list(self.replay_ring)
        if len(frames) < 2:
            return None
        fname = f"replay_{time.strftime('%Y%m%d_%H%M%S')}.json"
        out = REPLAYS_DIR / fname
        out.write_text(json.dumps(frames, indent=1, ensure_ascii=False), encoding="utf-8")
        self.log_signal.emit(f"[BLACK-BOX] 🎬 تم حفظ آخر {len(frames)//2} ثانية في replays/{fname}")
        return out

    def start_blackbox_replay(self, frames: list | None = None) -> bool:
        with self.lock:
            src = frames if frames else list(self.replay_ring)
            if len(src) < 2:
                return False
            self.replay_frames = src
            self.replay_idx = 0
            self.replay_active = True
            self._last_replay_step = time.time()
            self.last_activity_ts = time.time()
        return True

    def _on_xor_key_solved(self):
        """Instantly populates `(x, y, dx, dy, tx, ty)` for ALL waiting players the millisecond XorCode solves!"""
        decoded = self.xor_solver.retro_decode_all(max_age_s=22.0)
        if not decoded:
            return
        now_r = time.time()
        changed = False
        with self.lock:
            for eid, rx, ry, rtx, rty in decoded:
                pl = self.players.get(eid)
                if pl is not None:
                    pl["x"], pl["y"], pl["px"], pl["py"] = rx, ry, rx, ry
                    pl["dx"], pl["dy"] = rx, ry
                    pl["vx"], pl["vy"] = 0.0, 0.0
                    pl["has_pos"] = True
                    pl["xor_decoded"] = True
                    pl["ts"] = now_r
                    pl["mv_ts"] = now_r
                    if rtx is not None and rty is not None:
                        pl["tx"], pl["ty"] = rtx, rty
                    else:
                        pl["tx"], pl["ty"] = None, None
                    changed = True
        if changed:
            self._emit_instant_repaint(urgent=True)

    def _emit_instant_repaint(self, urgent: bool = False):
        now_i = time.time()
        # v58.3 ZERO-FPS-DROP: Cap packet-triggered repaints so busy zones never starve Albion's FPS!
        z_lag = bool(self.cfg.get("zero_fps_drop_mode", True))
        min_gap = (0.036 if urgent else 0.065) if z_lag else (0.025 if urgent else 0.045)
        if (now_i - self._last_instant_emit_ts) >= min_gap:
            self._last_instant_emit_ts = now_i
            self.instant_repaint_signal.emit()

    def stop_blackbox_replay(self):
        with self.lock:
            self.replay_active = False

    def step_local_player_dead_reckoning(self, dt: float):
        now = time.time()
        if self.replay_active:
            with self.lock:
                if now - self._last_replay_step >= 0.25 and self.replay_frames:
                    self._last_replay_step = now
                    fr = self.replay_frames[self.replay_idx]
                    self.lp_x, self.lp_y, self.lp_heading = fr["lp"][0], fr["lp"][1], fr["lp"][2]
                    self.draw_x, self.draw_y = self.lp_x, self.lp_y
                    self.replay_idx = (self.replay_idx + 1) % len(self.replay_frames)
            return

        if self.demo_mode and not getattr(self, "pkt_demo_active", False):
            self._step_demo(dt)
            self._record_replay_frame(now)
            return

        with self.lock:
            if self.lp_speed > 0.1 and (now - self.lp_last_move_ts) < 2.0:
                dx = self.lp_tx - self.lp_x
                dy = self.lp_ty - self.lp_y
                dist = math.hypot(dx, dy)
                if dist > 0.2:
                    step = min(dist, self.lp_speed * dt)
                    self.lp_x += (dx / dist) * step
                    self.lp_y += (dy / dist) * step
                    self.last_activity_ts = now
            # v58.4 SILKY-SMOOTH EXPONENTIAL DAMPING (zero jitter / zero map shaking at 30Hz or 60Hz!)
            alpha = 1.0 - math.exp(-dt * 16.0)
            self.draw_x += (self.lp_x - self.draw_x) * alpha
            self.draw_y += (self.lp_y - self.draw_y) * alpha
            m_alpha = min(1.0, dt * 32.0)
            for mb in self.mobs.values():
                if "dx" in mb:
                    mb["dx"] += (mb["x"] - mb["dx"]) * m_alpha
                    mb["dy"] += (mb["y"] - mb["dy"]) * m_alpha
                else:
                    mb["dx"], mb["dy"] = mb["x"], mb["y"]
            # v60.5 ROCK-SOLID 1:1 GAME-LIKE WALKING & STANDING MOTION (ZERO FLYING, ZERO OVERSHOOT!)
            p_alpha = 1.0 - math.exp(-dt * 16.0)
            for pl_s in self.players.values():
                h_reg = float(pl_s.get("hp_regen", 0.0))
                if h_reg > 0.05:
                    mx_h_s = max(100.0, float(pl_s.get("max_hp", 2200.0)))
                    cur_h_s = float(pl_s.get("hp", mx_h_s))
                    if cur_h_s < mx_h_s:
                        cur_h_s = min(mx_h_s, cur_h_s + h_reg * dt)
                        pl_s["hp"] = cur_h_s
                        pl_s["hp_pct"] = max(0, min(100, int(round(100.0 * cur_h_s / mx_h_s))))
                        if cur_h_s >= mx_h_s - 0.5:
                            pl_s["hp_regen"] = 0.0
                if not pl_s.get("has_pos", False):
                    continue
                # v60.7 PURE 1:1 TRUE-POSITION GLIDE (ZERO `tx, ty` extrapolation flying — rock-solid like mobs!)
                rx_s, ry_s = float(pl_s["x"]), float(pl_s["y"])
                mv_age = now - float(pl_s.get("mv_ts", pl_s.get("ts", now)))
                if mv_age > 0.60:
                    pl_s["vx"], pl_s["vy"] = 0.0, 0.0
                pl_s["px"], pl_s["py"] = rx_s, ry_s
                if "dx" in pl_s and "dy" in pl_s:
                    if math.hypot(rx_s - pl_s["dx"], ry_s - pl_s["dy"]) > 20.0:
                        pl_s["dx"], pl_s["dy"] = rx_s, ry_s
                    else:
                        pl_s["dx"] += (rx_s - pl_s["dx"]) * p_alpha
                        pl_s["dy"] += (ry_s - pl_s["dy"]) * p_alpha
                else:
                    pl_s["dx"], pl_s["dy"] = rx_s, ry_s
            if self.players:
                self._record_replay_frame(now)
            # v18.0 GHOST-ENTITY KILLER: Prune out-of-range (>98m) resources, mobs, chests, mists & tracks!
            lp_x, lp_y = self.lp_x, self.lp_y
            if not self.cfg.get("show_zone_memory", False) and self.harvestables:
                # v43.1 CRITICAL FIX: NEVER time-expire nearby resources after 120s (Albion only sends EV_39/40 once on enter!)
                stale_ids = [
                    hid for hid, h in self.harvestables.items()
                    if h.get("size", 0) <= 0
                    or (math.hypot(h["x"] - lp_x, h["y"] - lp_y) > 108.0)
                ]
                for hid in stale_ids:
                    self.harvestables.pop(hid, None)
            if self.mobs:
                stale_m = [mid for mid, m in self.mobs.items() if math.hypot(m["x"] - lp_x, m["y"] - lp_y) > 110.0]
                for mid in stale_m:
                    self.mobs.pop(mid, None)
            for emap in (self.mists, self.dungeons, self.chests, self.cages, self.fishing, self.tracks, self.loot_drops):
                if emap:
                    stale_e = [k for k, v in emap.items() if math.hypot(v["x"] - lp_x, v["y"] - lp_y) > 120.0 or (emap is self.loot_drops and (now - v.get("ts", now)) > 45.0)]
                    for k in stale_e:
                        emap.pop(k, None)
            if self.danger_zones:
                exp_dz = [k for k, dz in self.danger_zones.items() if dz.get("until", 0.0) <= now]
                for k in exp_dz:
                    self.danger_zones.pop(k, None)
            # v53.2 BLACK ZONE PHANTOM-PLAYER & EXPIRED-GHOST PRUNER (fixes dropped EV_LEAVE UDP packets!)
            if self.players:
                stale_pl = []
                for pid_p, pl_p in self.players.items():
                    age_p = now - float(pl_p.get("ts", now))
                    if pl_p.get("has_pos", False):
                        if (math.hypot(float(pl_p["x"]) - lp_x, float(pl_p["y"]) - lp_y) > 118.0 and age_p > 5.0) or age_p > 120.0:
                            stale_pl.append(pid_p)
                    elif age_p > 90.0:
                        stale_pl.append(pid_p)
                for pid_p in stale_pl:
                    self.players.pop(pid_p, None)
            if self.ghosts:
                exp_gh = [gid_p for gid_p, gh_p in self.ghosts.items() if float(gh_p.get("until", 0.0)) <= now]
                for gid_p in exp_gh:
                    self.ghosts.pop(gid_p, None)

    def start_auto_align(self):
        """Starts 2-step L-Turn AI Auto-Align (eliminates reflection 100% mathematically!)."""
        with self.lock:
            self.auto_align_active = True
            self.auto_align_start_pos = None
            self.auto_align_mouse_samples = []
            self.auto_align_segments = []
            self.auto_align_until = time.time() + 20.0
        self.trigger_banner(
            "🧭 معايرة ذكية (خطوة 1/2): امشي بالماوس في اتجاه واحد ثانيتين!",
            "#0284C7", 620,
            detail="بعدها هيقولك تلف 90° وتمشي ثانيتين كمان عشان يمنع أي عكس 100%",
            flash=False
        )

    def get_zone_freshness(self) -> tuple[int, int, str]:
        """Computes live Zone Freshness % (Full vs Depleted nodes) + Gatherer competitor count."""
        with self.lock:
            full_c = len(self.zone_full_nodes_seen)
            dep_c = len(self.zone_depleted_nodes_seen)
            gath_c = sum(1 for pl in self.players.values() if pl.get("verdict") == "gatherer")
        tot = full_c + dep_c
        if tot < 3:
            return (-1, gath_c, f"🔍 فحص الماب... (⛏️ {gath_c} Gatherer)")
        pct = int(round((full_c / tot) * 100))
        if pct >= 70 and gath_c <= 1:
            return (pct, gath_c, f"🔥 ماب بكر {pct}% | ⛏️ {gath_c} منافس — كمّل فرم!")
        if pct >= 45:
            return (pct, gath_c, f"🟡 ماب متوسطة {pct}% | ⛏️ {gath_c} منافس")
        return (pct, gath_c, f"❄️ ماب محلوقة {pct}% | ⛏️ {gath_c} منافس — غيّر الماب!")

    def start_demo_mode(self, enable: bool):
        if not enable:
            try:
                with self.lock:
                    self.demo_mode = False
                    self.pkt_demo_active = False
                    self.replay_active = False
                    self.last_activity_ts = time.time()
                    for d in (self.players, self.mobs, self.harvestables, self.mists, self.chests,
                              self.ghosts, self.dungeons, self.cages, self.fishing, self.respawns):
                        try:
                            d.clear()
                        except Exception:
                            pass
                    try:
                        self.zergs.clear()
                        self.motion_trail.clear()
                        self.kill_feed.clear()
                    except Exception:
                        pass
                    self.active_banner = ""
                    self.active_banner_detail = ""
                    self.active_banner_until = 0.0
                    self.edge_flash_color = ""
                    self.edge_flash_until = 0.0
                    self.bubble_until = 0.0
                    self.hud_top_resource_line = ""
                    self.session_silver = 0
                    self.session_fame = 0
                    try:
                        self.zone_stats.clear()
                    except Exception:
                        pass
                    if self._saved_real_zone:
                        try:
                            self.zone_id, self.zone_name, self.zone_tier, self.zone_pvp, self.lp_x, self.lp_y = self._saved_real_zone
                            self.draw_x, self.draw_y = self.lp_x, self.lp_y
                        except Exception:
                            pass
                        self._saved_real_zone = None
                    else:
                        self.zone_id = ""
                        self.zone_name = ""
                        self.zone_tier = 0
                        self.zone_pvp = "unknown"
                try:
                    self.ledger.start_new_trip()
                except Exception:
                    pass
                try:
                    self.zone_changed.emit(self.zone_name or "اعبر بوابة لتحديد الماب")
                    self.players_changed.emit()
                    self.killfeed_changed.emit()
                    self.demo_state_changed.emit(False)
                except Exception:
                    pass
            except Exception:
                pass
            return

        with self.lock:
            if not self.demo_mode and self.zone_id and self.zone_id != "DEMO_BZ":
                self._saved_real_zone = (self.zone_id, self.zone_name, self.zone_tier, self.zone_pvp, self.lp_x, self.lp_y)
            self.demo_mode = True
            self.replay_active = False
            self.last_activity_ts = time.time()
            now = time.time()
            self.zone_id = "DEMO_BZ"
            self.zone_name = "Sunstrand Quicksands [APEX DEMO]"
            self.zone_tier = 7
            self.zone_pvp = "black"
            self.lp_x, self.lp_y = 0.0, 0.0
            self.draw_x, self.draw_y = 0.0, 0.0
            self.lp_heading = 0.4
            self.bubble_until = now + 9.5
            self.session_silver = 485000
            self.session_fame = 345000
            self.ledger.seed_demo_trip()
            self.zone_stats = {
                "Sunstrand Quicksands": {"silver": 310000, "fame": 410000, "nodes": 22},
                "Redtree Enclave": {"silver": 175000, "fame": 210000, "nodes": 14},
            }

            self.players = {
                9001: {
                    "id": 9001, "name": "ShadowClaw_PK", "faction": 255, "equip": [],
                    "mounted": False, "dismount_until": now + 4.8, "mount_start_until": 0.0,
                    "ip": 1460, "weapon": "BEARPAWS", "verdict": "ganker", "has_pos": True,
                    "x": 26.0, "y": -20.0, "vx": -3.0, "vy": 2.2, "hp": 2650, "max_hp": 2800,
                    "cooldowns": {"Purge": now + 24.0, "Boots": now + 18.0},
                    "dps": 485, "dmg_events": [], "juicy_loot": False, "move_rate": 5.5, "ts": now
                },
                9002: {
                    "id": 9002, "name": "FrostCatcher", "faction": 255, "equip": [],
                    "mounted": True, "dismount_until": 0.0, "mount_start_until": 0.0,
                    "ip": 1350, "weapon": "DOUBLEBLADED", "verdict": "ganker", "has_pos": True,
                    "x": 42.0, "y": -30.0, "vx": -3.5, "vy": 2.4, "hp": 2400, "max_hp": 2400,
                    "cooldowns": {"Boots": now + 12.0},
                    "dps": 180, "dmg_events": [], "juicy_loot": False, "move_rate": 11.0, "ts": now
                },
                9003: {
                    "id": 9003, "name": "HeavyOx_Rich", "faction": 0, "equip": [],
                    "mounted": False, "dismount_until": 0.0, "mount_start_until": now + 3.0,
                    "ip": 960, "weapon": "GATHERER", "verdict": "prey", "has_pos": True,
                    "x": -30.0, "y": -16.0, "vx": 0.8, "vy": -0.5, "hp": 1150, "max_hp": 2100,
                    "cooldowns": {}, "dps": 0, "dmg_events": [], "juicy_loot": True, "move_rate": 2.1, "ts": now
                },
            }
            self.zergs = [{"x": 58.0, "y": -52.0, "radius": 22.0, "ts": now}]
            self.ghosts = {9099: {"name": "BloodStealth", "x": 18.0, "y": 15.0, "until": now + 9.0, "spell": "AMBUSH_INVIS"}}
            self.harvestables = {
                8001: {"id": 8001, "kind": "hide", "tier": 8, "ench": 3, "size": 5, "x": -22.0, "y": 24.0, "ts": now},
                8002: {"id": 8002, "kind": "fiber", "tier": 7, "ench": 2, "size": 4, "x": -36.0, "y": 16.0, "ts": now},
                8003: {"id": 8003, "kind": "ore", "tier": 8, "ench": 1, "size": 6, "x": 12.0, "y": 32.0, "ts": now},
            }
            self.respawns = {8099: {"x": -14.0, "y": -26.0, "kind": "hide", "tier": 8, "ench": 2, "ready_at": now + 185, "total": 480}}
            self.mobs = {
                7001: {"id": 7001, "type_id": 100, "name": "T7 Champion", "tier": 7, "cat": "champion", "fame": 26500, "eff_fame": 53000, "hp": 4900, "max_hp": 5400, "ench": 1, "x": -16.0, "y": 36.0, "icon": "", "fame_score": 9.8, "grade": "S"},
                7002: {"id": 7002, "type_id": 101, "name": "T7 Roaming", "tier": 7, "cat": "standard", "fame": 6800, "eff_fame": 13600, "hp": 2100, "max_hp": 2100, "ench": 1, "x": -24.0, "y": 42.0, "icon": "", "fame_score": 6.4, "grade": "A"},
                7003: {"id": 7003, "type_id": 102, "name": "T7 Roaming", "tier": 7, "cat": "standard", "fame": 6400, "eff_fame": 6400, "hp": 2000, "max_hp": 2000, "ench": 0, "x": -12.0, "y": 44.0, "icon": "", "fame_score": 3.2, "grade": "A"},
                7004: {"id": 7004, "type_id": 103, "name": "T7 Roaming", "tier": 7, "cat": "standard", "fame": 7100, "eff_fame": 14200, "hp": 2200, "max_hp": 2200, "ench": 1, "x": -19.0, "y": 48.0, "icon": "", "fame_score": 6.4, "grade": "A"},
                7005: {"id": 7005, "type_id": 104, "name": "Crystal Spider", "tier": 8, "cat": "mist_boss", "fame": 145000, "eff_fame": 145000, "hp": 32000, "max_hp": 32000, "ench": 0, "x": 34.0, "y": 36.0, "icon": "CRYSTALSPIDER", "fame_score": 4.5, "grade": "S"},
            }
            self.mists = {
                6001: {"x": -44.0, "y": 30.0, "tag": "MIST_LEGENDARY", "ench": 4, "abbey": False},
                6002: {"x": 8.0, "y": -44.0, "tag": "KNIGHTFALL_ABBEY", "ench": 3, "abbey": True},
            }
            self.chests = {5001: {"x": -28.0, "y": -34.0, "name": "Legendary Chest", "rarity": "legendary", "contested": True}}
            self.dungeons = {4001: {"x": 38.0, "y": 8.0, "kind": "corrupt", "ench": 0}}
            self.fishing = {3001: {"x": -40.0, "y": -28.0}}
            self.cages = {2001: {"x": 22.0, "y": 44.0}}
            self.kill_feed.appendleft({"ts": time.strftime("%H:%M:%S"), "text": "☠️ ShadowClaw_PK (BEARPAWS) قتل SoloMiner في القطاع!", "danger": True})

        self.trigger_banner(
            "⚠️ جانكر يمينك 32m! ShadowClaw_PK [⚡485 DPS | Purge 24s]",
            "#DC2626", 840,
            detail="نزل من الماونت (4.8s قفل) | اتبع المسار البرتقالي نحو بوابة Mist!",
            voice_phrase="Ganker Right 32 meters, Dismounted"
        )
        self.zone_changed.emit(self.zone_name)
        self.players_changed.emit()
        self.killfeed_changed.emit()
        self.demo_state_changed.emit(True)

    def _step_demo(self, dt: float):
        now = time.time()
        with self.lock:
            t = now * 0.45
            nx = math.sin(t) * 16.0
            ny = math.cos(t * 0.7) * 14.0
            dx, dy = nx - self.lp_x, ny - self.lp_y
            if math.hypot(dx, dy) > 0.001:
                self.lp_dir_x, self.lp_dir_y = dx, dy
                self.lp_heading = math.atan2(dy, dx)
            self.lp_x, self.lp_y = nx, ny
            if not self.motion_trail or math.hypot(nx - self.motion_trail[-1][0], ny - self.motion_trail[-1][1]) >= 2.0:
                self.motion_trail.append((nx, ny))
            self.draw_x, self.draw_y = nx, ny
            self.last_activity_ts = now

            for p in self.players.values():
                p["x"] += p["vx"] * dt
                p["y"] += p["vy"] * dt
                if math.hypot(p["x"] - self.lp_x, p["y"] - self.lp_y) > 65:
                    p["vx"], p["vy"] = -p["vx"], -p["vy"]
                if p.get("verdict") == "ganker" and p.get("dismount_until", 0) < now:
                    p["dismount_until"] = now + 5.0
                if p.get("juicy_loot") and p.get("mount_start_until", 0) < now:
                    p["mount_start_until"] = now + 4.0
            for g in self.ghosts.values():
                if g["until"] < now:
                    g["until"] = now + 8.0

    def handle_ws_message(self, raw_text: str, allow_in_demo: bool = False):
        if self.replay_active:
            return
        if self.demo_mode and not allow_in_demo:
            # v58.5 CRITICAL BUG FIX: Use EXACT boundary regex so OP_MOVE ("253":22) NEVER matches OP_JOIN ("253":2) and kills Demo!
            if re.search(r'"(?:253|operationCode)"\s*:\s*(?:2|41)(?=[,}\s])', raw_text):
                self.start_demo_mode(False)
                if getattr(self, "_pkt_demo_ref", None) is not None:
                    self._pkt_demo_ref.stop()
            else:
                return
        try:
            data = json.loads(raw_text)
        except Exception:
            return
        msgs = data.get("messages", []) if data.get("type") == "batch" else [data]
        players_dirty = False
        visual_dirty = False
        urgent_dirty = False
        now = time.time()
        self.last_activity_ts = now
        if msgs:
            self.last_ws_pkt_ts = now
            if not allow_in_demo and not self.demo_mode:
                self.xor_solver.record_real_ws_batch(len(msgs), now)

        for msg in msgs:
            mtype = msg.get("code")
            d = msg.get("dictionary")
            if isinstance(d, str):
                try:
                    d = json.loads(d)
                except Exception:
                    continue
            if not isinstance(d, dict):
                continue
            params = d.get("parameters") or {}
            if not isinstance(params, dict):
                continue

            if mtype == "request":
                op = params.get("253") if params.get("253") is not None else d.get("operationCode")
                if isinstance(op, int):
                    self.xray_op_counts[op] = self.xray_op_counts.get(op, 0) + 1
                    if (not allow_in_demo) and (not self.demo_mode) and self.cfg.get("auto_adapt_game_patches", True):
                        self.patch_healer.inspect_packet_fingerprint("request", op, params, globals())
                    if op in (OP_MOVE, OP_MOVE_LEGACY) and "OP_MOVE" not in self.xray_samples:
                        self.xray_samples["OP_MOVE"] = {str(k): type(v).__name__ for k, v in list(params.items())[:10]}
                if op == OP_HARVEST_START:
                    with self.lock:
                        self._last_op_harvest_ts = now
                        self.self_harvesting_active = True
                        self.self_last_harvest_ts = now
                        self.self_mounted = False
                        self.self_mount_event_ts = now
                        self.lp_speed = 5.5
                elif op == OP_HARVEST_CANCEL:
                    with self.lock:
                        self.self_harvesting_active = False
                elif op == OP_MOUNT:
                    with self.lock:
                        self._last_op_mount_ts = now
                        self.self_mount_casting_until = now + 2.6
                        self.self_harvesting_active = False
                        self.fishing_state = "idle"
                elif op in (OP_FISHING_START, OP_FISHING_CASTING, OP_FISHING_CAST):
                    with self.lock:
                        self.fishing_state = "waiting"
                        self.fishing_cast_confirmed_ts = now
                        self.self_mounted = False
                elif op == OP_FISHING_CATCH:
                    with self.lock:
                        self.fishing_state = "minigame"
                elif op in (OP_FISHING_FINISH, OP_FISHING_CANCEL):
                    with self.lock:
                        prev_fs = str(getattr(self, "fishing_state", "idle"))
                        self.fishing_state = "caught" if (op == OP_FISHING_FINISH and prev_fs in ("minigame", "bite")) else "idle"
                elif op in (OP_MOVE, OP_MOVE_LEGACY):
                    xy = self._extract_xy(params.get("1"))
                    txy = self._extract_xy(params.get("3"))
                    spd = params.get("4")
                    if xy:
                        align_done_msg = None
                        visual_dirty = True
                        if not allow_in_demo and not self.demo_mode:
                            self.xor_solver.record_real_op_move(xy[0], xy[1])
                        with self.lock:
                            self.lp_x, self.lp_y = xy
                            if isinstance(spd, (int, float)):
                                sp_f = float(spd)
                                if sp_f >= 7.1:
                                    self.self_mounted = True
                                    self.self_mount_pos = None
                                    self.self_harvesting_active = False
                                    self.fishing_state = "idle"
                                elif 3.8 <= sp_f <= 6.2:
                                    self.self_mounted = False
                                    self.fishing_state = "idle"
                            # Use uncorrupted raw server anchor (untouched by dead-reckoning!) for true heading
                            if self._raw_anchor_x is None:
                                self._raw_anchor_x, self._raw_anchor_y = xy
                            raw_dx = xy[0] - self._raw_anchor_x
                            raw_dy = xy[1] - self._raw_anchor_y
                            if math.hypot(raw_dx, raw_dy) >= 0.75:
                                self.lp_dir_x, self.lp_dir_y = raw_dx, raw_dy
                                self.lp_heading = math.atan2(raw_dy, raw_dx)
                                self._raw_anchor_x, self._raw_anchor_y = xy
                            if txy:
                                self.lp_tx, self.lp_ty = txy
                                ddx, ddy = txy[0] - xy[0], txy[1] - xy[1]
                                if math.hypot(ddx, ddy) > 0.6:
                                    self.lp_dir_x, self.lp_dir_y = ddx, ddy
                                    self.lp_heading = math.atan2(ddy, ddx)
                            else:
                                self.lp_tx, self.lp_ty = xy

                            # 2-Step L-Turn AI Auto-Align solver: records 2 directions separated by >=35 deg -> unique matrix!
                            align_step1_done = False
                            if self.auto_align_active:
                                if now > self.auto_align_until:
                                    self.auto_align_active = False
                                else:
                                    if self.auto_align_start_pos is None:
                                        self.auto_align_start_pos = xy
                                    adx = xy[0] - self.auto_align_start_pos[0]
                                    ady = xy[1] - self.auto_align_start_pos[1]
                                    if math.hypot(adx, ady) >= 5.0 and len(self.auto_align_mouse_samples) >= 3:
                                        sx_m = sum(math.cos(a) for a in self.auto_align_mouse_samples)
                                        sy_m = sum(math.sin(a) for a in self.auto_align_mouse_samples)
                                        mean_m_rad = math.atan2(sy_m, sx_m)
                                        if not self.auto_align_segments:
                                            self.auto_align_segments.append((adx, ady, mean_m_rad))
                                            self.auto_align_start_pos = xy
                                            self.auto_align_mouse_samples = []
                                            align_step1_done = True
                                        else:
                                            prev_m = self.auto_align_segments[0][2]
                                            turn_deg = abs((math.degrees(mean_m_rad - prev_m) + 180.0) % 360.0 - 180.0)
                                            if turn_deg >= 35.0:
                                                self.auto_align_segments.append((adx, ady, mean_m_rad))
                                                best_ang, best_flip, best_err = solve_best_albion_matrix_multi(self.auto_align_segments)
                                                self.cfg["map_angle"] = best_ang
                                                self.cfg["flip_x"] = best_flip
                                                self.auto_align_active = False
                                                align_done_msg = (best_ang, best_flip, best_err)
                                            else:
                                                # Still walking same direction — keep waiting for a turn
                                                self.auto_align_start_pos = xy
                                                self.auto_align_mouse_samples = []
                            # v16.1 Passive Self-Lock: silently verifies direction during normal Right-Click riding!
                            if (not self.auto_align_active and not self._passive_verified
                                    and self.cfg.get("auto_self_align", True)
                                    and len(self._passive_mouse_samples) >= 4):
                                if self._passive_start_pos is None:
                                    self._passive_start_pos = xy
                                pdx = xy[0] - self._passive_start_pos[0]
                                pdy = xy[1] - self._passive_start_pos[1]
                                if math.hypot(pdx, pdy) >= 7.0:
                                    n_ms = len(self._passive_mouse_samples)
                                    sx_p = sum(math.cos(a) for a in self._passive_mouse_samples)
                                    sy_p = sum(math.sin(a) for a in self._passive_mouse_samples)
                                    r_conc = math.hypot(sx_p, sy_p) / n_ms
                                    if r_conc >= 0.95:
                                        mean_p = math.atan2(sy_p, sx_p)
                                        if not self._passive_segments:
                                            self._passive_segments.append((pdx, pdy, mean_p))
                                        else:
                                            prev_p = self._passive_segments[0][2]
                                            tdeg = abs((math.degrees(mean_p - prev_p) + 180.0) % 360.0 - 180.0)
                                            if tdeg >= 45.0:
                                                segs = [self._passive_segments[0], (pdx, pdy, mean_p)]
                                                cur_a = int(self.cfg.get("map_angle", 135))
                                                cur_f = bool(self.cfg.get("flip_x", True))
                                                cur_err = eval_albion_matrix_error(segs, cur_a, cur_f)
                                                best_a, best_f, best_err = solve_best_albion_matrix_multi(segs)
                                                if cur_err <= 25.0:
                                                    self._passive_verified = True
                                                elif best_err <= 16.0 and cur_err >= 55.0:
                                                    self.cfg["map_angle"] = best_a
                                                    self.cfg["flip_x"] = best_f
                                                    self._passive_verified = True
                                                    align_done_msg = (best_a, best_f, best_err)
                                                self._passive_segments = []
                                    self._passive_start_pos = xy
                                    self._passive_mouse_samples = []

                            if not self.motion_trail or math.hypot(xy[0] - self.motion_trail[-1][0], xy[1] - self.motion_trail[-1][1]) >= 2.2:
                                self.motion_trail.append((xy[0], xy[1]))
                            self.lp_speed = float(spd) if isinstance(spd, (int, float)) and spd > 0 else 5.5
                            self.lp_last_move_ts = now
                            if self.zone_id and self.zone_id not in self.db.zones and self.cfg.get("auto_learn_unknowns", True):
                                self.evo.learn_unknown_zone_pos(self.zone_id, xy[0], xy[1])
                        if txy:
                            af_r_mv = getattr(self, "autofarm_ref", None)
                            if af_r_mv is not None:
                                try:
                                    af_r_mv.feed_live_op_move_raycast(xy[0], xy[1], txy[0], txy[1])
                                except Exception:
                                    pass
                        if align_step1_done:
                            self.trigger_banner(
                                "✅ خطوة 1/2 تمت! دلوقتي لف يمين أو شمال 90° وامشي ثانيتين كمان!",
                                "#D97706", 740,
                                detail="عشان نمنع أي عكس في اليمين/الشمال أو فوق/تحت نهائياً!",
                                flash=False
                            )
                        elif align_done_msg:
                            ba, bf, be = align_done_msg
                            self.save_settings()
                            self.trigger_banner(
                                f"🎯 تم تطابق الاتجاه 100% بدون أي عكس! (زاوية {ba}° | عكس: {'نعم' if bf else 'لا'} | دقة {be:.1f}°)",
                                "#15803D", 920, flash=False
                            )

            elif mtype == "response":
                op = params.get("253") if params.get("253") is not None else d.get("operationCode")
                if op == OP_JOIN:
                    if not allow_in_demo and not self.demo_mode:
                        self.xor_solver.real_ev_join_count += 1
                    # v25.1 ZERO-FAKE-DATA OP_JOIN READER + OFFICIAL ALBION EUROPE API AUTO-SYNC!
                    cname = params.get("2")
                    ceid = params.get("0")
                    new_char_detected = ""
                    with self.lock:
                        self.self_profile_synced = True
                        self.self_packets_read += 1
                        if isinstance(cname, str) and cname.strip():
                            clean_cn = cname.strip()
                            if self.self_char_name and self.self_char_name != clean_cn:
                                # Switched account/character -> reset all account-specific fields cleanly!
                                self.self_silver = 0
                                self.self_silver_known = False
                                self.self_ip_known = False
                                self.self_gold = 0
                                self.self_total_fame = 0
                                self.self_pve_fame = 0
                                self.self_gather_fame = 0
                                self.self_kill_fame = 0
                                self.self_lp = 0
                                self.self_respec = 0
                                self.self_focus = 0
                                self.self_might = 0
                                self.self_bag_est = 0
                                self.self_own_ip = 0
                                self.self_weapon_name = ""
                                self.self_guild_name = ""
                                self.self_alliance_name = ""
                                self.self_faction_name = ""
                                self.self_api_profile = None
                                self.self_tools_tier.clear()
                                self.equip_obj_map.clear()
                            self.self_char_name = clean_cn
                            new_char_detected = clean_cn
                        if isinstance(ceid, int):
                            self.self_entity_id = ceid
                        self._last_join_params = dict(params)
                        self._last_join_ts = now
                        # Use auto-calibrated Silver & Gold keys if previously learned (future-proof!)
                        s_key = str(self.cfg.get("op_join_silver_key") or "")
                        if s_key and s_key in params and isinstance(params.get(s_key), (int, float)) and params[s_key] >= 0:
                            rv_s = params[s_key]
                            self.self_silver = int(rv_s // 10000) if rv_s >= 10000 else int(rv_s)
                            self.self_silver_known = True
                        g_key = str(self.cfg.get("op_join_gold_key") or "")
                        if g_key and g_key in params and isinstance(params.get(g_key), (int, float)) and params[g_key] >= 0:
                            rv_g = params[g_key]
                            self.self_gold = int(rv_g // 10000) if rv_g >= 10000 else int(rv_g)
                        for gk in ("57", "58", "38", "53"):
                            gv = params.get(gk)
                            if isinstance(gv, str) and 2 <= len(gv.strip()) <= 32 and gv.strip() != self.self_char_name and "_" not in gv:
                                self.self_guild_name = gv.strip()
                                break
                    # Check if OP_JOIN directly includes an equipment list (8-10 item IDs!)
                    for kv_v in params.values():
                        if isinstance(kv_v, list) and 8 <= len(kv_v) <= 10 and all(isinstance(x, (int, float)) for x in kv_v):
                            if any(self.db.get_item_info(int(x))[1] >= 300 for x in kv_v[:5] if int(x) > 0):
                                self._recompute_self_gear_from_ids(kv_v)
                                break
                    try:
                        logs_d = BASE / "logs"
                        logs_d.mkdir(exist_ok=True)
                        snap = {str(k): (v if isinstance(v, (int, float, str, bool)) else f"<{type(v).__name__}:{len(v) if hasattr(v,'__len__') else ''}>") for k, v in params.items()}
                        (logs_d / "last_join_debug.json").write_text(json.dumps(snap, indent=2, ensure_ascii=False), encoding="utf-8")
                    except Exception:
                        pass
                    if new_char_detected:
                        self._trigger_official_api_sync(new_char_detected)
                    z = params.get("8")
                    if isinstance(z, str) and z:
                        self.set_zone(z)
                    xy = self._extract_xy(params.get("9"))
                    if xy:
                        with self.lock:
                            self.lp_x, self.lp_y = xy
                            self.lp_tx, self.lp_ty = xy
                            self.draw_x, self.draw_y = xy
                            self.zone_enter_pos = xy
                elif op == OP_CHANGE_CLUSTER:
                    z = params.get("0") if isinstance(params.get("0"), str) and params.get("0") else params.get("1")
                    if isinstance(z, str) and z:
                        self.set_zone(z)
                elif (
                    op in (OP_AUCTION_GET_OFFERS, OP_AUCTION_GET_REQUESTS)
                    or any(
                        isinstance(pv_m, list) and pv_m and isinstance(pv_m[0], str)
                        and ("UnitPriceSilver" in pv_m[0] or "ItemTypeId" in pv_m[0])
                        for pv_m in params.values()
                    )
                ):
                    # v63.3 PATCH-PROOF AUTO-DETECT: Captures ALL Albion Marketplace responses even if opcodes shift!
                    self.market_refiner.handle_market_response(int(op or 0), params, zone_name=self.zone_name)
                    with self.lock:
                        self.packet_stats["market"] += 1
                        self.packet_stats["total"] += 1
                elif op in OP_GOLD_MARKET_OPS:
                    # v25.0 Live In-Game Gold Market Reader -> Instant Dynamic Premium Price (3,750 Gold)!
                    g_cands = []
                    for pv in params.values():
                        if isinstance(pv, (int, float)) and pv > 0:
                            gp = int(pv // 10000) if pv >= 10_000_000 else int(pv)
                            if 2000 <= gp <= 30000:
                                g_cands.append(gp)
                        elif isinstance(pv, list):
                            for item_g in pv[:6]:
                                if isinstance(item_g, (int, float)) and item_g > 0:
                                    gp = int(item_g // 10000) if item_g >= 10_000_000 else int(item_g)
                                    if 2000 <= gp <= 30000:
                                        g_cands.append(gp)
                    if g_cands:
                        gp_live = g_cands[0]
                        with self.db.lock:
                            self.db.live_gold_price = gp_live
                            self.db.live_premium_price = gp_live * 3750
                        with self.lock:
                            self.cfg["premium_target_silver"] = gp_live * 3750

            elif mtype == "event":
                ev = params.get("252") if params.get("252") is not None else d.get("code")
                if isinstance(ev, int) and (not allow_in_demo) and (not self.demo_mode) and self.cfg.get("auto_adapt_game_patches", True):
                    _h_msg = self.patch_healer.inspect_packet_fingerprint("event", ev, params, globals())
                    if _h_msg:
                        self.trigger_banner(_h_msg, "#0F766E", 0, flash=False)
                if isinstance(ev, int):
                    self.xray_ev_counts[ev] = self.xray_ev_counts.get(ev, 0) + 1
                    if ev in (EV_MOVE, EV_NEW_MOB, EV_NEW_HARVEST, EV_SIMPLE_HARVEST_LIST, EV_NEW_CHARACTER) and f"EV_{ev}" not in self.xray_samples:
                        self.xray_samples[f"EV_{ev}"] = {str(k): (type(v).__name__ if not isinstance(v, (int, float, str, bool)) else v) for k, v in list(params.items())[:10]}
                raw_eid = params.get("0")
                eid = raw_eid if isinstance(raw_eid, int) else None
                self.packet_stats["total"] = self.packet_stats.get("total", 0) + 1
                if self.plugin_mgr and isinstance(ev, int):
                    self.plugin_mgr.dispatch_event(self, ev, params)

                if ev == EV_LEAVE and eid is not None:
                    vanished_ghost_alert = None
                    with self.lock:
                        if eid in self.players:
                            pl_lv = self.players.pop(eid)
                            self.pvp_tactics.forget(eid)
                            players_dirty = True
                            eff_pvp_lv = self.get_effective_pvp()
                            v_lv = pl_lv.get("verdict", "neutral")
                            if v_lv != "ally" and pl_lv.get("has_pos", False):
                                d_lv = math.hypot(float(pl_lv["x"]) - self.lp_x, float(pl_lv["y"]) - self.lp_y)
                                # v52.0 GHOST INVIS GANKER CATCHER:
                                # Normal leave happens at network edge (~48-55m). Disappearing INSIDE <= 44m in Red/Black = INVIS / SHRINE / POTION!
                                if d_lv <= 46.0 and self.cfg.get("faction_zvz_enabled", False):
                                    self.zvz.record_invis_event(eid, pl_lv["x"], pl_lv["y"], int(pl_lv.get("faction") or 255), pl_lv.get("name", "Enemy"), "VANISH", now)
                                if d_lv <= 44.0 and (eff_pvp_lv in ("red", "black") or v_lv in ("ganker", "scout")):
                                    self.ghosts[eid] = {
                                        "name": pl_lv.get("name", "InvisGanker"),
                                        "x": float(pl_lv["x"]), "y": float(pl_lv["y"]),
                                        "vx": float(pl_lv.get("vx", 0.0)), "vy": float(pl_lv.get("vy", 0.0)),
                                        "ts": now, "until": now + 18.0,
                                        "spell": "INVIS_VANISH",
                                        "weapon": pl_lv.get("weapon", ""),
                                    }
                                    self.last_hostile_seen_ts = now
                                    urgent_dirty = True
                                    vanished_ghost_alert = (pl_lv.get("name", "Player"), int(d_lv), pl_lv.get("weapon", ""))
                    with self.lock:
                        mb = self.mobs.pop(eid, None)
                        if mb and mb.get("hp", 1) <= 10:
                            ef = mb.get("eff_fame", mb.get("fame", 0))
                            self.session_fame += ef
                            zs = self.zone_stats.setdefault(self.zone_name, {"silver": 0, "fame": 0, "nodes": 0})
                            zs["fame"] += ef
                        for mp in (self.harvestables, self.mists, self.dungeons, self.chests, self.cages, self.fishing, self.tracks, self.danger_zones, self.loot_drops):
                            mp.pop(eid, None)
                        self.danger_zones.pop(f"mobcast_{eid}", None)
                    if vanished_ghost_alert:
                        gnm, gd, gw = vanished_ghost_alert
                        DIAG.record_event("BZ_GHOST", f"👻 Sudden vanish inside {gd}m -> Ghost Invis tracked 18s: {gnm} ({gw})")
                        self.trigger_banner(
                            f"👻🚨 اختفاء مفاجئ (Invis Ganker!) على بُعد {gd}m: {gnm}",
                            "#7E22CE", 960,
                            detail="لاعب اختفى فجأة جوه النطاق (Invis Potion / Undead Cape / Shrine) — اهرب عكس اتجاهه فوراً!",
                            voice_phrase="Ganker invisible",
                            priority="critical", chime_kind="dismount", voice_cat="invis"
                        )

                elif ev == EV_MOVE and eid is not None:
                    # v59.2 CLEAN EV_MOVE + 100% PACKET-BASED MATHEMATICAL XORCODE DECODER (ZERO MEMORY TOUCH!)
                    nx = ny = None
                    was_xor_dec = False
                    p4, p5 = params.get("4"), params.get("5")
                    if isinstance(p4, (int, float)) and isinstance(p5, (int, float)) and math.isfinite(p4) and math.isfinite(p5):
                        nx, ny = float(p4), float(p5)
                    else:
                        dec_mv = self._parse_ev_move_buffer(params.get("1"))
                        if dec_mv is not None:
                            nx, ny = dec_mv[0], dec_mv[1]

                    with self.lock:
                        _pl_ref = self.players.get(eid)
                        _is_mob_e = eid in self.mobs
                        _is_other_e = (eid in self.harvestables) or (self.self_entity_id is not None and eid == self.self_entity_id)
                        _cur_lpx, _cur_lpy = self.lp_x, self.lp_y
                    # v62.4 ZERO-FAKE-PLAYERS FIX: NEVER auto-create fake `Player#55/#60` stubs from raw EV_MOVE buffers!
                    # Dungeon mobs, summons & critters also emit EV_MOVE packets -> real players ALWAYS come from EV_NEW_CHARACTER (29)!
                    if _pl_ref is not None:
                        _in_demo_mv = bool(allow_in_demo or self.demo_mode)
                        # v59.6 CRITICAL GLITCH FIX: In real Albion, ~17% of XOR-encrypted floats decode to tiny subnormals (~0.0)
                        # that falsely pass `dist <= 145m`! Once real encrypted traffic is seen (or raw float < 0.05), ALWAYS use XorCode!
                        _force_xor = (not _in_demo_mv) and (
                            self.xor_solver.solved
                            or self.xor_solver.real_ev_move_player_enc >= 3
                            or (nx is not None and ny is not None and (abs(nx) < 0.05 or abs(ny) < 0.05))
                        )
                        plain_valid = (
                            (not _force_xor)
                            and nx is not None and ny is not None
                            and abs(nx) <= 1500.0 and abs(ny) <= 1500.0
                            and math.hypot(nx - _cur_lpx, ny - _cur_lpy) <= 145.0
                        )
                        if plain_valid:
                            if not _in_demo_mv:
                                self.xor_solver.real_ev_move_player_plain += 1
                        else:
                            nx = ny = None
                            with self.lock:
                                if eid in self.players:
                                    self.players[eid]["ts"] = now
                            dec_xor = self.xor_solver.try_decode_player_move(
                                eid, _pl_ref.get("name", "Player"), params.get("1"),
                                _cur_lpx, _cur_lpy, now, is_demo=_in_demo_mv,
                            )
                            _xor_tx = _xor_ty = _xor_spd = None
                            if dec_xor is not None:
                                nx, ny, _xor_tx, _xor_ty, _xor_spd = dec_xor
                                was_xor_dec = True
                    elif _is_mob_e and not allow_in_demo and not self.demo_mode:
                        self.xor_solver.real_ev_move_mob_count += 1

                    if nx is not None and ny is not None and abs(nx) <= 1500.0 and abs(ny) <= 1500.0:
                        with self.lock:
                            if eid in self.players:
                                pl = self.players[eid]
                                was_had = bool(pl.get("has_pos", False))
                                prev_mv_ts = float(pl.get("mv_ts", 0.0))
                                dt_mv = max(0.06, now - prev_mv_ts) if prev_mv_ts > 0.0 else 0.35
                                step_m = math.hypot(nx - float(pl["x"]), ny - float(pl["y"])) if was_had else 0.0
                                # v60.9 STRICT ANTI-FLY GUARD: Blocks impossible teleports (>17.5 m/s) while allowing all real mounts!
                                if was_had and dt_mv < 2.2 and step_m > max(12.0, 17.5 * dt_mv + 3.5):
                                    pl["ts"] = now
                                elif math.hypot(nx - self.lp_x, ny - self.lp_y) <= 135.0:
                                    if not was_had:
                                        pl["has_pos"] = True
                                        pl["dx"], pl["dy"] = nx, ny
                                        pl["vx"], pl["vy"] = 0.0, 0.0
                                        pl["move_rate"] = float(_xor_spd) if (was_xor_dec and _xor_spd) else 6.0
                                    elif step_m < 0.18:
                                        pl["vx"], pl["vy"] = 0.0, 0.0
                                        pl["tx"], pl["ty"] = None, None
                                    else:
                                        inst_vx = max(-14.5, min(14.5, (nx - float(pl["x"])) / dt_mv))
                                        inst_vy = max(-14.5, min(14.5, (ny - float(pl["y"])) / dt_mv))
                                        pl["vx"] = float(pl.get("vx", 0.0)) * 0.45 + inst_vx * 0.55
                                        pl["vy"] = float(pl.get("vy", 0.0)) * 0.45 + inst_vy * 0.55
                                        pl["move_rate"] = float(_xor_spd) if (was_xor_dec and _xor_spd) else math.hypot(pl["vx"], pl["vy"])
                                    # v59.3 OVERWEIGHT DETECTOR
                                    if pl.get("mounted", True) and 2.0 <= float(pl.get("move_rate", 0.0)) <= 6.2 and dt_mv >= 0.25 and step_m >= 0.4:
                                        pl["_ow_hits"] = pl.get("_ow_hits", 0) + 1
                                        if pl["_ow_hits"] >= 3:
                                            pl["overweight"] = True
                                    elif float(pl.get("move_rate", 0.0)) >= 7.5:
                                        pl["_ow_hits"] = 0
                                        pl["overweight"] = False
                                    if was_xor_dec:
                                        pl["xor_decoded"] = True
                                        if _xor_tx is not None and _xor_ty is not None and (step_m >= 0.18 or not was_had):
                                            pl["tx"], pl["ty"] = _xor_tx, _xor_ty
                                        else:
                                            pl["tx"], pl["ty"] = None, None
                                    pl["x"], pl["y"], pl["px"], pl["py"] = nx, ny, nx, ny
                                    pl["ts"], pl["mv_ts"] = now, now
                                    urgent_dirty = True
                            elif eid in self.mobs:
                                mb_mv = self.mobs[eid]
                                dt_m = max(0.05, now - mb_mv.get("mv_ts", now - 0.2))
                                mb_mv["vx"] = max(-14.0, min(14.0, (nx - float(mb_mv["x"])) / dt_m))
                                mb_mv["vy"] = max(-14.0, min(14.0, (ny - float(mb_mv["y"])) / dt_m))
                                mb_mv["x"], mb_mv["y"], mb_mv["mv_ts"] = nx, ny, now
                            elif self.self_entity_id is None and (now - self.lp_last_move_ts) <= 2.5 and eid not in self.harvestables:
                                if math.hypot(nx - self.lp_x, ny - self.lp_y) <= 2.5:
                                    vc = self._self_eid_votes.get(eid, 0) + 1
                                    self._self_eid_votes[eid] = vc
                                    if vc >= 2:
                                        self.self_entity_id = eid
                                        DIAG.record_event("ZERO_GATE", f"✅ Auto-locked SelfEID={eid} via live movement (no gate needed!)")

                elif ev in (EV_TELEPORT, EV_FORCED_MOVEMENT, EV_FORCED_MOVEMENT_FIXED) and eid is not None:
                    # v59.5 FULL XORCODE DASH / BLINK / TELEPORT DECODER (Bear Paws E, Bloodletter E, Double-Bladed E, Frost Blink!)
                    with self.lock:
                        _pl_tp = self.players.get(eid)
                        _cur_lpx_t, _cur_lpy_t = self.lp_x, self.lp_y
                    if _pl_tp is not None and _pl_tp.get("has_pos", False):
                        _cur_px_t, _cur_py_t = float(_pl_tp["x"]), float(_pl_tp["y"])
                        _tp_xy = None
                        for _tk in ("1", "2", "3", "4"):
                            _cand_t = self._extract_xy(params.get(_tk))
                            if _cand_t and 1.0 <= math.hypot(_cand_t[0] - _cur_px_t, _cand_t[1] - _cur_py_t) <= 24.0:
                                _tp_xy = _cand_t
                                break
                            _dec_t = self.xor_solver.decode_xy_pair(params.get(_tk), _cur_lpx_t, _cur_lpy_t, max_dist=125.0)
                            if _dec_t is not None and 1.0 <= math.hypot(_dec_t[0] - _cur_px_t, _dec_t[1] - _cur_py_t) <= 24.0:
                                _tp_xy = _dec_t
                                break
                        if _tp_xy is not None:
                            _dash_warn = None
                            with self.lock:
                                pl = self.players.get(eid)
                                if pl is not None and pl.get("has_pos", False):
                                    old_d = math.hypot(pl["x"] - self.lp_x, pl["y"] - self.lp_y)
                                    new_d = math.hypot(_tp_xy[0] - self.lp_x, _tp_xy[1] - self.lp_y)
                                    pl["tx"], pl["ty"] = _tp_xy[0], _tp_xy[1]
                                    pl["x"], pl["y"], pl["px"], pl["py"] = _tp_xy[0], _tp_xy[1], _tp_xy[0], _tp_xy[1]
                                    pl["ts"], pl["mv_ts"] = now, now
                                    pl["dash_until"] = now + 2.2
                                    if (pl.get("verdict") in ("ganker", "scout") and new_d <= 30.0 and (old_d - new_d) >= 4.0
                                            and (not self.is_safe_audio_muted()) and self.get_effective_pvp() in ("red", "black")
                                            and (now - float(pl.get("_last_dash_al", 0.0))) >= 4.5):
                                        pl["_last_dash_al"] = now
                                        _dash_warn = (pl.get("name", "Ganker")[:12], int(new_d))
                            if _dash_warn:
                                self.trigger_banner(
                                    f"⚡🚨 داش عليك! {_dash_warn[0]} نط ناحيتك ({_dash_warn[1]}m)!",
                                    "#DC2626", 980, detail="اضرب Boots / Dodge / Invis فوراً!",
                                    voice_phrase="Dash incoming", priority="critical", chime_kind="dismount", voice_cat=f"dash_{eid}", flash=True,
                                )
                            urgent_dirty = True

                elif ev == EV_HEALTH_UPDATE and eid is not None:
                    hp = params.get("3")
                    dmg = params.get("2")
                    causer = params.get("6")
                    if isinstance(hp, (int, float)):
                        with self.lock:
                            if self.self_entity_id is not None and eid == self.self_entity_id:
                                hv = max(0.0, float(hp))
                                self.self_hp = hv
                                if hv > self.self_max_hp:
                                    self.self_max_hp = hv
                                self.self_hp_pct = max(0.0, min(100.0, (hv / max(100.0, self.self_max_hp)) * 100.0))
                                if isinstance(dmg, (int, float)) and dmg < 0:
                                    self.last_combat_ts = now
                                    if float(dmg) <= -15.0:
                                        self.last_dmg_taken_ts = now
                            elif eid in self.players:
                                _pl_h = self.players[eid]
                                _hv_p = max(0.0, float(hp))
                                _pl_h["hp"] = _hv_p
                                if _hv_p > float(_pl_h.get("max_hp", 0.0)):
                                    _pl_h["max_hp"] = _hv_p
                                _mx_p = max(100.0, float(_pl_h.get("max_hp", max(_hv_p, 2000.0))))
                                _hp_p = max(0, min(100, int(round(100.0 * _hv_p / _mx_p))))
                                _pl_h["hp_pct"] = _hp_p
                                if _hv_p >= _mx_p - 1.0:
                                    _pl_h["hp_regen"] = 0.0
                                if (self.cfg.get("low_hp_rat_alert", True) and (not self.is_safe_audio_muted())
                                        and self.get_effective_pvp() in ("red", "black")
                                        and _pl_h.get("verdict") != "ally" and 1 <= _hp_p <= 55):
                                    _low_al = self.pvp_tactics.on_low_hp(eid)
                                    if _low_al:
                                        self.trigger_banner(
                                            f"🩸 عدو دمه قليل ({_hp_p}% HP): {_pl_h.get('name','Player')[:12]} — فرصة Kill ولوت!",
                                            "#16A34A", 860, detail="دمه تحت 55% — تقدر تخلّص عليه!",
                                            voice_phrase=_low_al[1], priority="high", chime_kind="low_hp", voice_cat="low_hp", flash=False
                                        )
                                players_dirty = True
                            elif eid in self.mobs:
                                mb_r = self.mobs[eid]
                                old_hp = float(mb_r.get("hp", mb_r.get("max_hp", 1500)))
                                max_h = max(100.0, float(mb_r.get("max_hp", 1500)))
                                new_hp = max(0.0, float(hp))
                                mb_r["hp"] = new_hp
                                if old_hp < max_h * 0.65 and new_hp >= max_h * 0.95:
                                    mb_r["last_reset_ts"] = now
                                if self.self_entity_id is not None and causer == self.self_entity_id and isinstance(dmg, (int, float)) and dmg < 0:
                                    self.last_combat_ts = now
                                if (isinstance(causer, int) and causer in self.players
                                        and (self.self_entity_id is None or causer != self.self_entity_id)
                                        and isinstance(dmg, (int, float)) and dmg < 0):
                                    mb_r["contested"] = True
                                    # v59.3 KNOWN-ANCHOR: Player just hit this known-position mob -> instant XorCode anchor!
                                    self.xor_solver.record_known_anchor(
                                        causer, float(mb_r["x"]), float(mb_r["y"]), now, tol_m=12.0,
                                        is_demo=(allow_in_demo or self.demo_mode),
                                    )
                            # Track attacker DPS from damage delta
                            if isinstance(causer, int) and causer in self.players and isinstance(dmg, (int, float)) and dmg < 0:
                                pl = self.players[causer]
                                evs = pl.setdefault("dmg_events", [])
                                evs.append((now, abs(float(dmg))))
                                evs[:] = [(t0, d0) for t0, d0 in evs if now - t0 <= 4.0]
                                pl["dps"] = int(sum(d0 for _, d0 in evs) / 4.0)
                                # v59.3 ACTIVE PVP FIGHT DETECTOR (Player hitting another Player in 85m!)
                                if eid in self.players and eid != causer and float(dmg) <= -15.0:
                                    _vic = self.players[eid]
                                    _fk = tuple(sorted((int(causer), int(eid))))
                                    _prev_f = self.active_fights.get(_fk)
                                    self.active_fights[_fk] = {
                                        "a": pl.get("name", "?")[:10], "b": _vic.get("name", "?")[:10],
                                        "a_hp": int(pl.get("hp_pct", 100)), "b_hp": int(_vic.get("hp_pct", 100)),
                                        "ts": now,
                                    }
                                    if (_prev_f is None or (now - _prev_f["ts"]) > 15.0) and (not self.is_safe_audio_muted()) and self.get_effective_pvp() in ("red", "black"):
                                        self.trigger_banner(
                                            f"⚔️ فايت شغّال قريب منك: {pl.get('name','?')[:10]} ضد {_vic.get('name','?')[:10]} ({int(_vic.get('hp_pct',100))}% HP)!",
                                            "#7C3AED", 780, detail="لاعبان يتقاتلان في مدى 85m — تقدر تصطاد الكسبان أو تبعد!",
                                            voice_phrase="Fight nearby", priority="normal", chime_kind="info", voice_cat="pvp_fight", flash=False,
                                        )
                                players_dirty = True

                elif ev == EV_HEALTH_UPDATES and eid is not None:
                    # v60.1 CRITICAL FIX: Handle batch HealthUpdates (DoT bleeds, fire, poison, Nature/Merc heals, AoE combat!)
                    _hp_arr = params.get("3")
                    _hp_last = None
                    if isinstance(_hp_arr, list) and _hp_arr:
                        for _v_hu in reversed(_hp_arr):
                            if isinstance(_v_hu, (int, float)) and math.isfinite(_v_hu) and _v_hu >= 0:
                                _hp_last = float(_v_hu)
                                break
                    elif isinstance(_hp_arr, (int, float)) and math.isfinite(_hp_arr) and _hp_arr >= 0:
                        _hp_last = float(_hp_arr)
                    if _hp_last is not None:
                        with self.lock:
                            if self.self_entity_id is not None and eid == self.self_entity_id:
                                self.self_hp = max(0.0, _hp_last)
                                if self.self_hp > self.self_max_hp:
                                    self.self_max_hp = self.self_hp
                                self.self_hp_pct = max(0.0, min(100.0, (self.self_hp / max(100.0, self.self_max_hp)) * 100.0))
                            elif eid in self.players:
                                _pl_hb = self.players[eid]
                                _pl_hb["hp"] = max(0.0, _hp_last)
                                if _pl_hb["hp"] > float(_pl_hb.get("max_hp", 0.0)):
                                    _pl_hb["max_hp"] = _pl_hb["hp"]
                                _mx_hb = max(100.0, float(_pl_hb.get("max_hp", max(_pl_hb["hp"], 2000.0))))
                                _pl_hb["hp_pct"] = max(0, min(100, int(round(100.0 * _pl_hb["hp"] / _mx_hb))))
                                if _pl_hb["hp"] >= _mx_hb - 1.0:
                                    _pl_hb["hp_regen"] = 0.0
                                players_dirty = True
                            elif eid in self.mobs:
                                self.mobs[eid]["hp"] = max(0.0, _hp_last)

                elif ev in (EV_CAST_HIT, EV_CAST_HITS) and eid is not None:
                    raw_att = params.get("1")
                    att_ids = [raw_att] if isinstance(raw_att, int) else ([a for a in raw_att if isinstance(a, int)] if isinstance(raw_att, list) else [])
                    _hit_mob_xy = None
                    with self.lock:
                        _hm_t = self.mobs.get(eid)
                        if _hm_t is not None:
                            _hit_mob_xy = (float(_hm_t["x"]), float(_hm_t["y"]))
                    for attacker in att_ids:
                        if attacker in self.players:
                            with self.lock:
                                pl = self.players[attacker]
                                evs = pl.setdefault("dmg_events", [])
                                evs.append((now, 320.0))
                                evs[:] = [(t0, d0) for t0, d0 in evs if now - t0 <= 4.0]
                                pl["dps"] = max(pl.get("dps", 0), int(sum(d0 for _, d0 in evs) / 4.0))
                            if _hit_mob_xy is not None:
                                self.xor_solver.record_known_anchor(
                                    attacker, _hit_mob_xy[0], _hit_mob_xy[1], now,
                                    tol_m=14.0, is_demo=bool(allow_in_demo or self.demo_mode),
                                )

                elif ev == EV_MOVEMENT_RATE and eid is not None:
                    rate = params.get("1") or params.get("2")
                    if isinstance(rate, (int, float)) and self.self_entity_id is not None and eid == self.self_entity_id:
                        with self.lock:
                            if float(rate) >= 8.3:
                                self.self_mounted = True
                                self.self_mount_pos = None
                    if isinstance(rate, (int, float)) and eid in self.players:
                        juicy_alert = None
                        with self.lock:
                            pl = self.players[eid]
                            pl["move_rate"] = float(rate)
                            is_juicy = (0.3 < rate < 3.8 and not pl.get("mounted")) or (0.3 < rate < 6.0 and pl.get("mounted"))
                            if is_juicy and not pl.get("juicy_loot") and self.get_effective_pvp() in ("red", "black"):
                                pl["juicy_loot"] = True
                                if self.cfg.get("show_juicy_loot", True):
                                    has_p = bool(pl.get("has_pos", False))
                                    d_ar = compute_direction_label(pl["x"] - self.lp_x, pl["y"] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True)) if has_p else "في مدى 85m"
                                    d_en = compute_direction_en(pl["x"] - self.lp_x, pl["y"] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True)) if has_p else "nearby"
                                    juicy_alert = (pl["name"], d_ar, d_en, rate)
                            players_dirty = True
                        if juicy_alert:
                            nm, d_ar, d_en, rt_v = juicy_alert
                            self.trigger_banner(
                                f"💰 شنطة تقيلة (Juicy Loot): {nm} {d_ar}!",
                                "#CA8A04", 700,
                                detail=f"حمولته زائدة وبطيء ({rt_v:.1f} m/s) — فرصة لوت دسم!",
                                voice_phrase=f"Juicy loot {d_en}", priority="normal", chime_kind="jackpot", voice_cat="juicy"
                            )

                elif ev == EV_ENERGY_UPDATE and eid is not None:
                    en_v = params.get("2") if isinstance(params.get("2"), (int, float)) else params.get("1")
                    if isinstance(en_v, (int, float)) and en_v >= 0:
                        if self.self_entity_id is not None and eid == self.self_entity_id:
                            with self.lock:
                                self.self_mana = float(en_v)
                                if self.self_mana > self.self_max_mana:
                                    self.self_max_mana = self.self_mana
                                self.self_mana_pct = max(0.0, min(100.0, (self.self_mana / max(50.0, self.self_max_mana)) * 100.0))
                        else:
                            with self.lock:
                                _pl_en = self.players.get(eid)
                                if _pl_en is not None:
                                    _pl_en["mana"] = float(en_v)
                                    _mx_e = max(float(_pl_en.get("max_mana", 220.0)), float(en_v))
                                    _pl_en["max_mana"] = _mx_e
                                    _pl_en["mana_pct"] = int(round(100.0 * float(en_v) / max(50.0, _mx_e)))

                elif ev == EV_REGEN_HEALTH_CHANGED and eid is not None:
                    cur_h = params.get("2")
                    max_h = params.get("3")
                    reg_r = params.get("4")
                    if self.self_entity_id is not None and eid == self.self_entity_id:
                        with self.lock:
                            if isinstance(max_h, (int, float)) and max_h > 100:
                                self.self_max_hp = float(max_h)
                            if isinstance(cur_h, (int, float)) and cur_h >= 0:
                                self.self_hp = float(cur_h)
                                if self.self_hp > self.self_max_hp:
                                    self.self_max_hp = self.self_hp
                                self.self_hp_pct = max(0.0, min(100.0, (self.self_hp / max(100.0, self.self_max_hp)) * 100.0))
                            elif isinstance(max_h, (int, float)) and max_h > 100 and (reg_r is None or float(reg_r or 0) <= 0.01):
                                self.self_hp = float(max_h)
                                self.self_hp_pct = 100.0
                    else:
                        with self.lock:
                            _pl_rh = self.players.get(eid)
                            if _pl_rh is not None:
                                if isinstance(max_h, (int, float)) and max_h > 100:
                                    _pl_rh["max_hp"] = float(max_h)
                                if isinstance(reg_r, (int, float)) and math.isfinite(reg_r) and 0.0 <= float(reg_r) <= 1500.0:
                                    _pl_rh["hp_regen"] = float(reg_r)
                                elif reg_r is None:
                                    _pl_rh["hp_regen"] = 0.0
                                if isinstance(cur_h, (int, float)) and cur_h >= 0:
                                    _pl_rh["hp"] = max(0.0, float(cur_h))
                                    if _pl_rh["hp"] > float(_pl_rh.get("max_hp", 0.0)):
                                        _pl_rh["max_hp"] = _pl_rh["hp"]
                                elif isinstance(max_h, (int, float)) and max_h > 100 and float(_pl_rh.get("hp_regen", 0.0)) <= 0.01:
                                    _pl_rh["hp"] = float(max_h)
                                _mx_rh = max(100.0, float(_pl_rh.get("max_hp", 2000.0)))
                                _pl_rh["hp_pct"] = max(0, min(100, int(round(100.0 * float(_pl_rh.get("hp", _mx_rh)) / _mx_rh))))
                                players_dirty = True

                elif ev == EV_REGEN_ENERGY_CHANGED and eid is not None:
                    if self.self_entity_id is not None and eid == self.self_entity_id:
                        cur_e = params.get("2")
                        max_e = params.get("3")
                        with self.lock:
                            if isinstance(max_e, (int, float)) and max_e > 30:
                                self.self_max_mana = float(max_e)
                            if isinstance(cur_e, (int, float)) and cur_e >= 0:
                                self.self_mana = float(cur_e)
                                self.self_mana_pct = max(0.0, min(100.0, (self.self_mana / max(50.0, self.self_max_mana)) * 100.0))

                elif ev == EV_REGEN_HEALTH_ENERGY_COMBO and eid is not None:
                    if self.self_entity_id is not None and eid == self.self_entity_id:
                        with self.lock:
                            if isinstance(params.get("3"), (int, float)) and params["3"] > 100:
                                self.self_max_hp = float(params["3"])
                            if isinstance(params.get("2"), (int, float)) and params["2"] >= 0:
                                self.self_hp = float(params["2"])
                                self.self_hp_pct = max(0.0, min(100.0, (self.self_hp / max(100.0, self.self_max_hp)) * 100.0))
                            if isinstance(params.get("7"), (int, float)) and params["7"] > 30:
                                self.self_max_mana = float(params["7"])
                            if isinstance(params.get("6"), (int, float)) and params["6"] >= 0:
                                self.self_mana = float(params["6"])
                                self.self_mana_pct = max(0.0, min(100.0, (self.self_mana / max(50.0, self.self_max_mana)) * 100.0))
                    else:
                        with self.lock:
                            _pl_rc = self.players.get(eid)
                            if _pl_rc is not None:
                                _c_mx = params.get("3")
                                _c_hp = params.get("2")
                                _c_rg = params.get("4")
                                if isinstance(_c_mx, (int, float)) and _c_mx > 100:
                                    _pl_rc["max_hp"] = float(_c_mx)
                                if isinstance(_c_rg, (int, float)) and math.isfinite(_c_rg) and 0.0 <= float(_c_rg) <= 1500.0:
                                    _pl_rc["hp_regen"] = float(_c_rg)
                                elif _c_rg is None:
                                    _pl_rc["hp_regen"] = 0.0
                                if isinstance(_c_hp, (int, float)) and _c_hp >= 0:
                                    _pl_rc["hp"] = max(0.0, float(_c_hp))
                                    if _pl_rc["hp"] > float(_pl_rc.get("max_hp", 0.0)):
                                        _pl_rc["max_hp"] = _pl_rc["hp"]
                                elif isinstance(_c_mx, (int, float)) and _c_mx > 100 and float(_pl_rc.get("hp_regen", 0.0)) <= 0.01:
                                    _pl_rc["hp"] = float(_c_mx)
                                _mx_rc = max(100.0, float(_pl_rc.get("max_hp", 2000.0)))
                                _pl_rc["hp_pct"] = max(0, min(100, int(round(100.0 * float(_pl_rc.get("hp", _mx_rc)) / _mx_rc))))
                                if isinstance(params.get("7"), (int, float)) and params["7"] > 30:
                                    _pl_rc["max_mana"] = float(params["7"])
                                if isinstance(params.get("6"), (int, float)) and params["6"] >= 0:
                                    _pl_rc["mana"] = float(params["6"])
                                    _pl_rc["mana_pct"] = max(0, min(100, int(round(100.0 * float(params["6"]) / max(50.0, float(_pl_rc.get("max_mana", 220.0)))))))
                                players_dirty = True

                elif ev in (EV_REGEN_MOUNT_HEALTH_CHANGED, EV_MOUNT_HEALTH_UPDATE) and eid is not None:
                    if self.self_entity_id is not None and eid == self.self_entity_id:
                        m_cur = params.get("2") if isinstance(params.get("2"), (int, float)) else params.get("1")
                        m_max = params.get("3")
                        with self.lock:
                            if isinstance(m_max, (int, float)) and m_max > 50:
                                self.self_mount_max_hp = float(m_max)
                            if isinstance(m_cur, (int, float)) and m_cur >= 0:
                                if m_cur > self.self_mount_max_hp:
                                    self.self_mount_max_hp = float(m_cur)
                                self.self_mount_hp_pct = max(0.0, min(100.0, (float(m_cur) / max(50.0, self.self_mount_max_hp)) * 100.0))

                elif ev == EV_IN_COMBAT_STATE_UPDATE and eid is not None:
                    if self.self_entity_id is not None and eid == self.self_entity_id:
                        c_pve = bool(params.get("1", False))
                        c_pvp = bool(params.get("2", False))
                        with self.lock:
                            self.self_in_combat_pve = c_pve
                            self.self_in_combat_pvp = c_pvp
                            if c_pve or c_pvp:
                                self.last_combat_ts = now

                elif ev == EV_OVERLOAD_MODE_UPDATE:
                    ov_v = params.get("1") if params.get("1") is not None else params.get("0")
                    if isinstance(ov_v, (bool, int)):
                        with self.lock:
                            self.self_overloaded = bool(ov_v)

                elif ev == EV_SPELL_COOLDOWN_UPDATE:
                    sp_c = params.get("1")
                    cd_rem = params.get("2")
                    if isinstance(sp_c, int) and isinstance(cd_rem, (int, float)) and 0 < cd_rem <= 180:
                        with self.lock:
                            self.self_spell_cds[sp_c] = now + float(cd_rem)

                elif ev == EV_ACTIVE_SPELL_EFFECTS_UPDATE and eid is not None:
                    if self.self_entity_id is not None and eid == self.self_entity_id:
                        effs = params.get("1")
                        if isinstance(effs, list):
                            with self.lock:
                                self.self_active_buffs = list(effs[:16])

                elif ev == EV_KNOCKED_DOWN and eid is not None:
                    if self.self_entity_id is not None and eid == self.self_entity_id:
                        with self.lock:
                            self.self_knockdown_until = now + 15.5
                            self.self_mounted = False

                elif ev == EV_DURABILITY_CHANGED:
                    # v52.1 TRUE ALBION DURABILITY NORMALIZER (handles 0..100, 0..10000, AND 0..100000 raw durability + instant 0%!)
                    item_k = params.get("0") if isinstance(params.get("0"), int) else 0
                    raw_d = None
                    for dk in ("1", "2", "3"):
                        val_d = params.get(dk)
                        if isinstance(val_d, (int, float)) and not isinstance(val_d, bool) and val_d >= 0:
                            raw_d = float(val_d)
                            break
                    if raw_d is not None:
                        with self.lock:
                            ik = int(item_k)
                            if raw_d <= 0.5:
                                pct_d = 0.0
                            elif raw_d <= 100.0 and self.self_item_max_dur.get(ik, 100.0) <= 100.0:
                                pct_d = raw_d
                            else:
                                cur_max = max(self.self_item_max_dur.get(ik, 0.0), raw_d)
                                # Albion T2-T8 tools/gear have max raw durability in 10k-100k range; estimate floor at 30000 if first sample is small
                                if cur_max < 10000.0 and raw_d > 100.0:
                                    cur_max = max(cur_max, 10000.0)
                                self.self_item_max_dur[ik] = cur_max
                                pct_d = max(0.0, min(100.0, (raw_d / max(1.0, cur_max)) * 100.0))
                            self.self_item_durability[ik] = pct_d
                            self.self_min_durability_pct = min(self.self_item_durability.values()) if self.self_item_durability else pct_d
                        if pct_d <= 30.0:
                            DIAG.record_event("DURABILITY", f"🛠️ EV_97 item={item_k} raw={raw_d:.1f} -> {pct_d:.0f}% (min={self.self_min_durability_pct:.0f}%)")

                elif ev in (EV_NEW_BUILDING, EV_REPAIR_BUILDING_INFO) and eid is not None:
                    pos_b = self._find_any_xy(params, ("3", "2", "1", "4"))
                    all_b = self._all_param_strings(params)
                    bad_b = any(bk in all_b for bk in ("BANK", "MARKET", "AUCTION", "CHEST", "EXPEDITION", "ARENA", "TRAVEL", "REALMGATE", "PORTAL", "GUILD", "CRAFT", "FORGE", "LOOM", "SMELTER", "TANNER", "LUMBERMILL", "STONEMASON", "WEAVER", "COOK", "ALCHEM", "BUTCHER", "SADDLER"))
                    is_pure_rep = (ev == EV_REPAIR_BUILDING_INFO) or (any(k in all_b for k in ("REPAIR", "REPAIRSHOP")) and not bad_b)
                    is_anvil_rep = (not bad_b) and any(k in all_b for k in ("ANVIL", "BLACKSMITH"))
                    if (is_pure_rep or is_anvil_rep) and pos_b:
                        rep_tok = next((tok for tok in all_b.split() if any(k in tok for k in ("REPAIR", "ANVIL", "BLACKSMITH"))), all_b[:36])
                        with self.lock:
                            self.repair_stations[eid] = {
                                "id": eid,
                                "x": float(pos_b[0]), "y": float(pos_b[1]),
                                "name": rep_tok[:36] or "Repair Station",
                                "priority": 2 if is_pure_rep else 1,
                            }
                        visual_dirty = True
                    elif ev == EV_REPAIR_BUILDING_INFO:
                        with self.lock:
                            if eid in self.repair_stations:
                                self.repair_stations[eid]["confirmed"] = True
                                self.repair_stations[eid]["priority"] = 3
                    elif bad_b and pos_b and any(dk in all_b for dk in ("BANK", "MARKET", "AUCTION", "EXPEDITION", "ARENA", "PORTAL", "REALMGATE")):
                        with self.lock:
                            self.city_door_hazards[eid] = {"x": float(pos_b[0]), "y": float(pos_b[1]), "name": all_b[:32]}

                elif ev == EV_NEW_TRAVELPOINT and eid is not None:
                    pos_tp = self._find_any_xy(params, ("1", "2", "3", "4"))
                    if pos_tp:
                        with self.lock:
                            self.travel_points[eid] = {"x": float(pos_tp[0]), "y": float(pos_tp[1])}

                elif ev in (EV_FISHING_START, EV_FISHING_CAST, EV_FISHING_MINIGAME, EV_FISHING_CATCH, EV_FISHING_FINISHED, EV_FISHING_CANCEL):
                    # v51.4 CRITICAL FISHING FIX:
                    # 1) Albion fishing events can put EventId/BobberId in params["0"] and PlayerEID in params["1"] or params["2"]!
                    # 2) EV_FISHING_CATCH (356) = FISH BITE -> set "bite" so angler HOOKS immediately!
                    # 3) EV_FISHING_MINIGAME (361) = MINIGAME OPEN -> set "minigame"!
                    # 4) EV_FISHING_FINISHED (357) after minigame/bite = CAUGHT!
                    is_self_fish = (
                        self.self_entity_id is not None
                        and self.self_entity_id in (eid, params.get("1"), params.get("2"))
                    )
                    if is_self_fish:
                        with self.lock:
                            prev_fs = str(getattr(self, "fishing_state", "idle"))
                            if ev == EV_FISHING_MINIGAME:
                                self.fishing_state = "minigame"
                                self.fishing_cast_confirmed_ts = now
                                self.self_mounted = False
                            elif ev == EV_FISHING_CATCH:
                                if prev_fs != "minigame":
                                    self.fishing_state = "bite"
                            elif ev == EV_FISHING_FINISHED:
                                self.fishing_state = "caught" if prev_fs in ("minigame", "bite") else "idle"
                            elif ev == EV_FISHING_CANCEL:
                                self.fishing_state = "idle"
                            elif ev in (EV_FISHING_START, EV_FISHING_CAST):
                                # v51.5 CRITICAL FIX: ev=354 fires on EVERY minigame pull/give-line tick!
                                # NEVER overwrite "minigame" back to "waiting"!
                                if prev_fs != "minigame":
                                    self.fishing_state = "waiting"
                                self.fishing_cast_confirmed_ts = now
                                self.self_mounted = False
                            new_fs = self.fishing_state
                        if new_fs != prev_fs or ev in (EV_FISHING_MINIGAME, EV_FISHING_CATCH, EV_FISHING_FINISHED, EV_FISHING_CANCEL):
                            DIAG.record_event("FISH_PKT", f"ev={ev} ({prev_fs} -> {new_fs})")

                elif ev in (EV_CAST_CANCEL, EV_CAST_FINISHED) and eid is not None:
                    with self.lock:
                        self.danger_zones.pop(f"mobcast_{eid}", None)

                elif ev in (EV_NEW_SPELL_EFFECT_AREA, EV_UPDATE_SPELL_EFFECT_AREA) and eid is not None:
                    pos_dz = self._find_any_xy(params, ("1", "2", "3", "4"))
                    rad_raw = params.get("2") if isinstance(params.get("2"), (int, float)) else (params.get("3") if isinstance(params.get("3"), (int, float)) else 4.8)
                    rad_dz = max(2.2, min(14.0, float(rad_raw)))
                    if pos_dz:
                        with self.lock:
                            self.danger_zones[eid] = {"x": pos_dz[0], "y": pos_dz[1], "radius": rad_dz, "until": now + 3.2}
                        urgent_dirty = True

                elif ev == EV_NEW_LOOT and eid is not None:
                    pos_lt = self._find_any_xy(params, ("4", "1", "2", "3"))
                    if pos_lt:
                        with self.lock:
                            self.loot_drops[eid] = {"x": pos_lt[0], "y": pos_lt[1], "ts": now}
                        visual_dirty = True

                elif ev in (EV_CAST_START, EV_CAST_SPELL) and eid is not None:
                    # v32.0 Live Mob Telegraph Capture -> feeds Auto-Dodge BEFORE the red AoE hits!
                    with self.lock:
                        mb_cast = self.mobs.get(eid)
                    if mb_cast is not None:
                        t_xy = self._find_any_xy(params, ("4", "3", "2", "1"))
                        cx_d, cy_d = t_xy if t_xy else (float(mb_cast["x"]), float(mb_cast["y"]))
                        sp_id_m = params.get("5") or params.get("3") or params.get("2")
                        sp_nm_m = self.db.get_spell_name(int(sp_id_m)).upper() if isinstance(sp_id_m, int) and sp_id_m > 0 else ""
                        af_r = getattr(self, "autofarm_ref", None)
                        aoe_r_real = af_r.game_files.get_spell_aoe_radius(sp_nm_m, default_r=5.2) if (af_r and sp_nm_m) else 5.2
                        with self.lock:
                            self.danger_zones[f"mobcast_{eid}"] = {
                                "x": cx_d, "y": cy_d, "radius": aoe_r_real, "until": now + 2.5
                            }
                        urgent_dirty = True
                    sp_id = params.get("5") or params.get("3") or params.get("2")
                    if isinstance(sp_id, int) and sp_id > 0:
                        sp_name = self.db.get_spell_name(sp_id).upper()
                        if not sp_name and self.cfg.get("auto_learn_unknowns", True):
                            self.evo.learn_unknown_spell(sp_id)
                        if sp_name:
                            invis_alert = None
                            with self.lock:
                                pl = self.players.get(eid)
                                if pl:
                                    p_dist_c = math.hypot(pl["x"] - self.lp_x, pl["y"] - self.lp_y) if pl.get("has_pos") else 12.0
                                    p_hpr_c = float(pl.get("hp", 2000)) / max(100.0, float(pl.get("max_hp", 2000)))
                                    self.last_enemy_cast_event = {"spell": sp_name, "dist": p_dist_c, "hp_ratio": p_hpr_c, "ts": now}
                                    _sp_xy_plain = self._find_any_xy(params, ("4", "3", "2"))
                                    _sp_xy = _sp_xy_plain
                                    if _sp_xy_plain is not None and math.hypot(_sp_xy_plain[0] - self.lp_x, _sp_xy_plain[1] - self.lp_y) <= 95.0:
                                        self.xor_solver.record_known_anchor(
                                            eid, float(_sp_xy_plain[0]), float(_sp_xy_plain[1]), now,
                                            tol_m=15.0, is_demo=bool(allow_in_demo or self.demo_mode),
                                        )
                                    if _sp_xy is None:
                                        for _sk_c in ("4", "3", "2"):
                                            _sp_xy = self.xor_solver.decode_xy_pair(params.get(_sk_c), self.lp_x, self.lp_y, max_dist=110.0)
                                            if _sp_xy is not None:
                                                break
                                    if _sp_xy is not None:
                                        if pl.get("verdict") in ("ganker", "scout") and math.hypot(_sp_xy[0] - self.lp_x, _sp_xy[1] - self.lp_y) <= 28.0:
                                            self.danger_zones[f"plcast_{eid}"] = {"x": _sp_xy[0], "y": _sp_xy[1], "radius": 5.5, "until": now + 2.0, "src": "player"}
                                    if self.cfg.get("faction_zvz_enabled", False) and pl.get("has_pos", False):
                                        if any(k in sp_name for k in INVIS_SPELL_KEYWORDS):
                                            self.zvz.record_invis_event(eid, pl["x"], pl["y"], int(pl.get("faction") or 255), pl.get("name", "Enemy"), sp_name[:18], now)
                                        if any(k in sp_name for k in PRE_CLAP_SPELL_KEYWORDS):
                                            self.zvz.record_clap_buff_event(eid, pl["x"], pl["y"], int(pl.get("faction") or 255), sp_name[:18], now)
                                    if any(k in sp_name for k in INVIS_SPELL_KEYWORDS):
                                        eff_pvp_i = self.get_effective_pvp()
                                        pl_vi = pl.get("verdict", "neutral")
                                        # v53.2 BZ ZERO-TRUST INVIS: ANY non-ally casting Invis in Red/Black is a Ghost threat!
                                        is_real_invis_threat = (
                                            (eff_pvp_i in ("black", "red") and pl_vi != "ally")
                                            or (eff_pvp_i == "yellow" and pl_vi == "ganker")
                                        )
                                        if is_real_invis_threat:
                                            self.ghosts[eid] = {
                                                "name": pl["name"], "x": pl["x"], "y": pl["y"],
                                                "vx": float(pl.get("vx", 0.0)), "vy": float(pl.get("vy", 0.0)),
                                                "ts": now, "until": now + 15.0, "spell": sp_name[:20]
                                            }
                                            self.last_hostile_seen_ts = now
                                            if self.cfg.get("show_invis_ghost", True):
                                                has_p = bool(pl.get("has_pos", False))
                                                d_en = compute_direction_en(pl["x"] - self.lp_x, pl["y"] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True)) if has_p else "nearby"
                                                d_ar = compute_direction_label(pl["x"] - self.lp_x, pl["y"] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True)) if has_p else "قريب منك"
                                                if self.pvp_tactics.on_invis(eid):
                                                    invis_alert = (pl["name"], sp_name[:18], d_ar, d_en)
                                    # 2. Enemy Critical Skill Cooldown Timers (Purge, Boots, Undead Cape, E)
                                    if self.cfg.get("show_enemy_cooldowns", True):
                                        cds = pl.setdefault("cooldowns", {})
                                        for kw, label, dur in COOLDOWN_SPELLS:
                                            if kw in sp_name:
                                                cds[label] = now + dur
                                                players_dirty = True
                                                break
                            if invis_alert:
                                inm, isp, id_ar, id_en = invis_alert
                                self.trigger_banner(
                                    f"👻 اختفاء جانكر {id_ar}: {inm} فعّل {isp}!",
                                    "#9333EA", 920,
                                    detail="تحذير: خصم اختفى الآن — خليك على ماونتك!",
                                    voice_phrase="Enemy invisible",
                                    priority="critical", chime_kind="invis", voice_cat="invis"
                                )

                elif ev == EV_MOUNT_START and eid is not None:
                    with self.lock:
                        if self.self_entity_id is None and eid not in self.players and eid not in self.mobs and (now - self._last_op_mount_ts) <= 2.8:
                            self.self_entity_id = eid
                            DIAG.record_event("ZERO_GATE", f"✅ Auto-locked SelfEID={eid} via Mount Start")
                        if self.self_entity_id is not None and eid == self.self_entity_id:
                            self.self_mount_casting_until = now + 2.6
                    if eid in self.players and self.cfg.get("show_mount_up_alert", True):
                        mnt_alert = None
                        with self.lock:
                            pl = self.players[eid]
                            pl["mount_start_until"] = now + 3.5
                            if pl.get("verdict") == "prey" or pl.get("juicy_loot"):
                                mnt_alert = pl["name"]
                            players_dirty = True
                        if mnt_alert:
                            self.trigger_banner(
                                f"🐎 الفريسة {mnt_alert} بتجهّز الماونت — اقطعه الآن!",
                                "#059669", 680, flash=False, voice_phrase="Prey mounting up", voice_cat="prey"
                            )

                elif ev == EV_MOUNTED and eid is not None:
                    # v19.0 FIX: Detects dismount reliably even if player spawned already mounted!
                    raw_m = params.get("2")
                    is_m = bool(raw_m is not None and raw_m is not False and raw_m != 0)
                    dismount_alert = None
                    with self.lock:
                        if self.self_entity_id is None and eid not in self.players and eid not in self.mobs and (now - self._last_op_mount_ts) <= 3.2:
                            self.self_entity_id = eid
                        if self.self_entity_id is not None and eid == self.self_entity_id:
                            was_self_m = self.self_mounted
                            self.self_mounted = is_m
                            self.self_mount_event_ts = now
                            self.self_mount_casting_until = 0.0
                            # v46.0 CRITICAL FIX: Sync lp_speed immediately with EV_MOUNTED so stale 5.5/8.5 NEVER flips mount state!
                            self.lp_speed = 9.0 if is_m else 5.5
                            if is_m:
                                self.self_mount_pos = None
                            elif was_self_m or self.self_mount_pos is None:
                                self.self_mount_pos = (float(self.lp_x), float(self.lp_y))
                        if eid in self.players:
                            pl_ref = self.players[eid]
                            was_m = pl_ref.get("mounted", False)
                            pl_ref["mounted"] = is_m
                            pl_ref["confirmed_dismount"] = (not is_m)
                            pl_ref["mount_start_until"] = 0.0
                            self._classify_player(pl_ref)
                            if (was_m or pl_ref.get("has_mount_slot", False)) and not is_m:
                                if self.cfg.get("faction_zvz_enabled", False) and pl_ref.get("has_pos", False):
                                    self.zvz.record_dismount_event(eid, pl_ref["x"], pl_ref["y"], int(pl_ref.get("faction") or 255), pl_ref.get("name", "Enemy"), str(pl_ref.get("zvz_role") or "dps"), now)
                                eff_pvp = self.get_effective_pvp()
                                pl_v = pl_ref.get("verdict", "neutral")
                                if (eff_pvp == "black" and pl_v != "ally") or (eff_pvp in ("red", "yellow") and pl_v in ("ganker", "scout")):
                                    if eff_pvp == "black" and pl_v != "ally":
                                        pl_ref["verdict"] = "ganker"
                                        self.last_hostile_seen_ts = now
                                    pl_ref["dismount_until"] = now + 5.0
                                    pl_ref["has_mount_slot"] = False
                                    has_p = bool(pl_ref.get("has_pos", False))
                                    d_ar = compute_direction_label(pl_ref["x"] - self.lp_x, pl_ref["y"] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True)) if has_p else "في نطاق 85 متر"
                                    d_en = compute_direction_en(pl_ref["x"] - self.lp_x, pl_ref["y"] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True)) if has_p else "nearby"
                                    w_nm = pl_ref.get("weapon") or "Ganker"
                                    if self.pvp_tactics.on_dismount(eid, True):
                                        dismount_alert = (pl_ref.get("name", "Player"), w_nm, d_ar, d_en)
                            players_dirty = True
                    if dismount_alert:
                        nm, w_nm, d_ar, d_en = dismount_alert
                        self.trigger_banner(
                            f"🚨 جانكر نزل من الماونت {d_ar}: {nm} ({w_nm}) — 5.0s قفل!",
                            "#DC2626", 900,
                            detail="اهرب فوراً أو استغل الـ 5 ثواني قفل مهارات الماونت!",
                            voice_phrase="Ganker dismounted",
                            priority="critical", chime_kind="dismount", voice_cat="dismount"
                        )

                elif ev == EV_LEAVE_PROTECTION:
                    # Bubble Shield State Update
                    active = bool(params.get("1", True))
                    with self.lock:
                        self.bubble_until = (now + 10.0) if active else 0.0

                elif ev == EV_MINIMAP_ZERGS:
                    # Blob / Zerg Early Warning
                    xs = params.get("0") or params.get("1")
                    ys = params.get("1") or params.get("2")
                    new_z = []
                    if isinstance(xs, list) and isinstance(ys, list) and len(xs) == len(ys):
                        for zx, zy in zip(xs, ys):
                            if isinstance(zx, (int, float)) and isinstance(zy, (int, float)):
                                new_z.append({"x": float(zx), "y": float(zy), "radius": 24.0, "ts": now})
                    if new_z:
                        new_z = self.bz_intel.update_zergs_with_velocity(new_z, now=now)
                        with self.lock:
                            self.zergs = new_z
                        if self.cfg.get("show_zerg_blobs", True) and self.get_effective_pvp() in ("red", "black"):
                            self.trigger_banner(
                                f"🔴 تحذير Zerg Blob ({len(new_z)} تجمعات في الماب)!",
                                "#B91C1C", 860,
                                detail="ابتعد عن الدوائر الحمراء الضخمة على الرادار!",
                                voice_phrase="Zerg blob detected",
                                priority="high", chime_kind="ganker", voice_cat="zerg"
                            )

                elif ev in (EV_CHEST_USING_START, EV_MATCH_CHEST_START):
                    self.bz_intel.record_live_chest(now)
                    if self.cfg.get("show_chest_contested", True) and self.get_effective_pvp() != "safe":
                        self.trigger_banner(
                            "📦⚡ فيه لاعب بيفتح صندوق قريب منك الآن!",
                            "#F59E0B", 780,
                            detail="احذر من كمين أو الحق اقطعه قبل ما ياخد اللوت!",
                            voice_phrase="Chest contested",
                            priority="high", chime_kind="jackpot", voice_cat="chest"
                        )

                elif ev in (EV_KILL_HISTORY, EV_DEATH_HISTORY, EV_KNOCKDOWN_HISTORY):
                    self.bz_intel.record_live_kill(now)
                    killer = str(params.get("1") or params.get("2") or "Player")
                    victim = str(params.get("3") or params.get("4") or "Target")
                    txt = f"☠️ {killer} أسقط {victim} في الماب"
                    with self.lock:
                        self.kill_feed.appendleft({"ts": time.strftime("%H:%M:%S"), "text": txt, "danger": True})
                    self.killfeed_changed.emit()

                elif ev == EV_NEW_SIMPLE_ITEM:
                    self.ledger.handle_new_item_packet(params, self.zone_name)
                    tid_it = params.get("1")
                    if isinstance(tid_it, int) and tid_it > 0:
                        unm_it, _ = self.db.get_item_info(tid_it)
                        if unm_it and "JOURNAL" in unm_it.upper():
                            with self.lock:
                                self.self_has_journals = True

                elif ev == EV_NEW_JOURNAL_ITEM:
                    with self.lock:
                        self.self_has_journals = True

                elif ev == EV_INVENTORY_DELETE:
                    self.ledger.handle_inventory_delete(params)

                elif ev == EV_TAKE_SILVER:
                    self.ledger.handle_take_silver(params, self.zone_name)

                elif ev == EV_UPDATE_MONEY:
                    self.ledger.handle_update_money(params, self.zone_name)
                    raw_m = params.get("1")
                    if isinstance(raw_m, (int, float)) and raw_m >= 0:
                        real_s = int(raw_m // 10000)
                        with self.lock:
                            self.self_silver = real_s
                            self.self_silver_known = True
                            if not allow_in_demo and not self.demo_mode:
                                self.xor_solver.real_ev_money_count += 1
                            self.self_profile_synced = True
                            self.self_packets_read += 1
                        self._try_calibrate_join_keys(exact_silver=real_s)

                elif ev == EV_INVENTORY_STATE:
                    # v26.0 Reads player's equipped/inventory objectIds on zone load -> resolves real weapon & IP!
                    for cand_k in ("0", "1", "2"):
                        arr_eq = params.get(cand_k)
                        if isinstance(arr_eq, list) and 6 <= len(arr_eq) <= 12 and all(isinstance(x, (int, float)) for x in arr_eq):
                            self._recompute_self_gear_from_ids(arr_eq)
                            break

                elif ev == EV_NEW_EQUIPMENT_ITEM:
                    obj_id_e = params.get("0")
                    tid_e = params.get("1")
                    raw_q = params.get("4") if isinstance(params.get("4"), (int, float)) else params.get("3")
                    qual_e = int(raw_q) if isinstance(raw_q, (int, float)) else 1
                    raw_en = params.get("6")
                    ench_e = int(raw_en) if isinstance(raw_en, (int, float)) else 0
                    if isinstance(tid_e, int) and tid_e > 0:
                        if isinstance(obj_id_e, int) and obj_id_e > 0:
                            _need_recomp_eq = None
                            with self.lock:
                                self.equip_obj_map[obj_id_e] = {"type_id": tid_e, "quality": qual_e, "ench": ench_e}
                                if obj_id_e in (self.self_equip_ids or ()):
                                    _need_recomp_eq = list(self.self_equip_ids)
                            if _need_recomp_eq:
                                self._recompute_self_gear_from_ids(_need_recomp_eq, allow_direct_type_id=False)
                        unm_e, _ = self.db.get_item_info(tid_e)
                        if unm_e:
                            u_up = unm_e.upper()
                            if "_TOOL_" in u_up or any(tk in u_up for tk in ("SKINNINGKNIFE", "SICKLE", "PICKAXE", "WOODAXE", "STONEHAMMER", "FISHINGROD")):
                                t_m = int(u_up[1]) if len(u_up) > 2 and u_up[0] == "T" and u_up[1].isdigit() else 4
                                rk_t = ("hide" if ("SKINNING" in u_up or "KNIFE" in u_up) else
                                        "fiber" if "SICKLE" in u_up else
                                        "ore" if ("PICK" in u_up) else
                                        "log" if ("WOODAXE" in u_up or "TOOL_AXE" in u_up) else
                                        "fishing" if "FISHING" in u_up else "rock")
                                with self.lock:
                                    self.self_tools_tier[rk_t] = max(t_m, self.self_tools_tier.get(rk_t, 0))
                                    self.self_profile_synced = True
                                    self.self_packets_read += 1

                elif ev in (EV_FULL_ACHIEVEMENTS, EV_ACHIEVEMENT_PROGRESS, EV_CHARACTER_STATS):
                    with self.lock:
                        self.self_profile_synced = True
                        self.self_achievements_seen += 1
                        self.self_packets_read += 1

                elif ev == EV_FACTION_ENLISTMENT:
                    f_id = params.get("1")
                    f_map = {0: "", 1: "Fort Sterling", 2: "Lymhurst", 3: "Bridgewatch", 4: "Martlock", 5: "Thetford", 6: "Caerleon"}
                    if isinstance(f_id, int) and f_id in f_map:
                        with self.lock:
                            self.self_faction_name = f_map[f_id]
                            self.self_faction_id = int(f_id)

                elif ev == EV_UPDATE_LP:
                    raw_lp = params.get("1")
                    if isinstance(raw_lp, (int, float)) and raw_lp >= 0:
                        with self.lock:
                            self.self_lp = int(raw_lp / 10000) if raw_lp >= 10000 else int(raw_lp)

                elif ev == EV_UPDATE_RESPEC:
                    raw_rs = params.get("1")
                    if isinstance(raw_rs, (int, float)) and raw_rs >= 0:
                        with self.lock:
                            self.self_respec = int(raw_rs / 10000) if raw_rs >= 10000 else int(raw_rs)

                elif ev == EV_CRAFTING_FOCUS:
                    raw_f = params.get("1")
                    if isinstance(raw_f, (int, float)) and raw_f >= 0:
                        with self.lock:
                            self.self_focus = int(raw_f / 10000) if raw_f >= 10000 else int(raw_f)

                elif ev == EV_EST_MARKET_VALUE:
                    raw_v = params.get("1") or params.get("2")
                    if isinstance(raw_v, (int, float)) and raw_v >= 0:
                        with self.lock:
                            self.self_bag_est = int(raw_v / 10000) if raw_v >= 10000 else int(raw_v)

                elif ev == EV_MIGHT_FAVOR:
                    raw_mg = params.get("1") or params.get("2")
                    if isinstance(raw_mg, (int, float)) and raw_mg > 0:
                        with self.lock:
                            self.self_might += int(raw_mg / 10000) if raw_mg >= 10000 else int(raw_mg)

                elif ev == EV_JOURNAL_CLAIMABLE:
                    cnt_j = params.get("1")
                    with self.lock:
                        self.self_journal_claimable = int(cnt_j) if isinstance(cnt_j, (int, float)) else max(1, self.self_journal_claimable)

                elif ev == EV_JOURNAL_FULL:
                    self.trigger_banner("📒 جورنال التجميع اتملى! (أرباح +40% جاهزة في شنطتك)", "#15803D", 740, flash=False, chime_kind="info")

                elif ev == EV_SAFE_RETURN_PORTAL:
                    pos = self._find_any_xy(params, ("1", "2", "3", "4"))
                    if pos:
                        with self.lock:
                            self.safe_portal = {"x": pos[0], "y": pos[1], "ts": now}
                        self.trigger_banner("🟢 تم حفظ موقع بوابة الرجوع (S.A.F.E. Portal) على الخريطة!", "#15803D", 0, flash=False)

                elif ev == EV_UPDATE_FAME:
                    self.ledger.handle_update_fame(params, self.zone_name)
                    with self.lock:
                        self.last_fame_gain_ts = now
                    raw_tf = params.get("1")
                    if isinstance(raw_tf, (int, float)) and raw_tf > 0:
                        with self.lock:
                            self.self_total_fame = int(raw_tf // 10000) if raw_tf >= 10000 else int(raw_tf)
                            self.self_profile_synced = True
                            self.self_packets_read += 1

                elif ev == EV_HARVEST_START and eid is not None:
                    _h_oid = params.get("3") if isinstance(params.get("3"), int) else params.get("1")
                    with self.lock:
                        if eid in self.players and isinstance(_h_oid, int) and _h_oid in self.harvestables:
                            _hn = self.harvestables[_h_oid]
                            self.xor_solver.record_known_anchor(eid, float(_hn["x"]), float(_hn["y"]), now, tol_m=4.5, is_demo=(allow_in_demo or self.demo_mode))
                        if self.self_entity_id is None and eid not in self.players and eid not in self.mobs:
                            if (now - self._last_op_harvest_ts) <= 3.0:
                                self.self_entity_id = eid
                                DIAG.record_event("ZERO_GATE", f"✅ Auto-locked SelfEID={eid} via Harvest Start")
                            else:
                                vc = self._self_eid_votes.get(eid, 0) + 1
                                self._self_eid_votes[eid] = vc
                                if vc >= 2:
                                    self.self_entity_id = eid
                                    DIAG.record_event("ZERO_GATE", f"✅ Auto-locked SelfEID={eid} via repeated Harvest action")
                        if self.self_entity_id is not None and eid == self.self_entity_id:
                            self.self_harvesting_active = True
                            self.self_last_harvest_ts = now
                            self.self_mounted = False
                            self.self_mount_event_ts = now
                            self.lp_speed = 5.5
                elif ev == EV_HARVEST_CANCEL and eid is not None:
                    if self.self_entity_id is not None and eid == self.self_entity_id:
                        with self.lock:
                            self.self_harvesting_active = False
                elif ev == EV_NEW_MOUNT_OBJECT and eid is not None:
                    pos_m = self._extract_xy(params.get("3"))
                    if pos_m:
                        if math.hypot(pos_m[0] - self.lp_x, pos_m[1] - self.lp_y) <= 10.0:
                            with self.lock:
                                self.self_mount_pos = (float(pos_m[0]), float(pos_m[1]))
                                self.self_mounted = False
                                self.self_mount_event_ts = now
                                self.lp_speed = 5.5
                elif ev == EV_TREASURE_CHEST_USING_START and eid is not None:
                    _ch_id = params.get("1") if isinstance(params.get("1"), int) else params.get("2")
                    with self.lock:
                        if eid in self.players and isinstance(_ch_id, int) and _ch_id in self.chests:
                            _ch_o = self.chests[_ch_id]
                            self.xor_solver.record_known_anchor(eid, float(_ch_o["x"]), float(_ch_o["y"]), now, tol_m=5.0, is_demo=(allow_in_demo or self.demo_mode))
                elif ev == EV_HARVEST_FINISHED:
                    # FIXED: params["3"] is objectId (huge int!), actual yield is params["4"] + params["5"]
                    obj_id = params.get("3")
                    std_y = params.get("4")
                    bon_y = params.get("5")
                    cnt = 0
                    if isinstance(std_y, (int, float)) and 0 <= std_y <= 30:
                        cnt += int(std_y)
                    if isinstance(bon_y, (int, float)) and 0 <= bon_y <= 30:
                        cnt += int(bon_y)
                    cnt = max(1, min(15, cnt or 1))
                    with self.lock:
                        node = self.harvestables.get(obj_id)
                        kind = node["kind"] if node else "hide"
                        tier = node["tier"] if node else max(4, min(8, self.zone_tier or 5))
                        ench = node["ench"] if node else 0
                    with self.lock:
                        self.self_harvesting_active = False
                        self.self_last_harvest_ts = now
                        zs = self.zone_stats.setdefault(self.zone_name, {"silver": 0, "fame": 0, "nodes": 0})
                        zs["nodes"] += 1
                    # v16.0 FIX: Credit verified harvest gain directly to live Europe trip ledger!
                    self.ledger.record_harvest_gain(kind, tier, ench, cnt, self.zone_name)

                elif ev == EV_SIMPLE_HARVEST_LIST:
                    self._parse_batch_harvestables(params)
                    if not allow_in_demo and not self.demo_mode:
                        self.xor_solver.real_ev_harvest_count += 1
                    visual_dirty = True

                elif ev == EV_SIMPLE_HARVEST_SINGLE and eid is not None:
                    self._parse_single_simple_harvestable(eid, params)
                    if not allow_in_demo and not self.demo_mode:
                        self.xor_solver.real_ev_harvest_count += 1

                elif ev == EV_NEW_HARVEST and eid is not None:
                    self._parse_single_harvestable(eid, params)
                    if not allow_in_demo and not self.demo_mode:
                        self.xor_solver.real_ev_harvest_count += 1
                    visual_dirty = True

                elif ev == EV_HARVEST_CHANGE and eid is not None:
                    new_sz = params.get("1")
                    new_ench = params.get("2")
                    # v46.2 CRITICAL FIX: Photon omits default 0 values -> `params={"0": eid}` (new_sz is None & new_ench is None) means 0 CHARGES (DEPLETED)!
                    is_depleted = (isinstance(new_sz, (int, float)) and int(new_sz) <= 0) or (new_sz is None and new_ench is None)
                    with self.lock:
                        existing = self.harvestables.get(eid)
                        if is_depleted:
                            if existing and math.hypot(float(existing["x"]) - self.lp_x, float(existing["y"]) - self.lp_y) >= 11.0:
                                self.bz_intel.record_footprint(existing["x"], existing["y"], "node", now)
                                self.competitor_depletions.append((now, float(existing["x"]), float(existing["y"])))
                                self.competitor_depletions = [x for x in self.competitor_depletions if (now - x[0]) <= 45.0][-16:]
                            if existing and (existing["tier"] >= 6 or existing["ench"] >= 1):
                                rsp_sec = self.db.get_respawn_seconds(existing["kind"], existing["tier"], existing["ench"])
                                self.respawns[eid] = {
                                    "x": existing["x"], "y": existing["y"],
                                    "kind": existing["kind"], "tier": existing["tier"], "ench": existing["ench"],
                                    "ready_at": now + rsp_sec, "total": rsp_sec,
                                }
                                self.intel.record_rare_node_depleted(self.zone_id, eid, existing["kind"], existing["tier"], existing["ench"], existing["x"], existing["y"], rsp_sec)
                            self.zone_depleted_nodes_seen.add(eid)
                            self.zone_full_nodes_seen.discard(eid)
                            if existing:
                                self._dormant_harvestables[eid] = dict(existing, size=0)
                            self.harvestables.pop(eid, None)
                        elif existing:
                            if isinstance(new_sz, (int, float)) and int(new_sz) > 0:
                                existing["size"] = int(new_sz)
                            if isinstance(new_ench, (int, float)):
                                existing["ench"] = int(new_ench)
                        elif eid in self._dormant_harvestables and (
                            (isinstance(new_sz, (int, float)) and int(new_sz) > 0)
                            or (isinstance(new_ench, (int, float)) and int(new_ench) >= 1)
                        ):
                            # v61.3 REGROWTH & ENCHANT REVIVAL: Revives dormant node when charges OR enchantment appear!
                            rev = dict(self._dormant_harvestables.pop(eid))
                            rev["size"] = int(new_sz) if (isinstance(new_sz, (int, float)) and int(new_sz) > 0) else max(1, int(rev.get("size") or 1))
                            if isinstance(new_ench, (int, float)):
                                rev["ench"] = int(new_ench)
                            rev["ts"] = now
                            self.harvestables[eid] = rev
                            self.zone_full_nodes_seen.add(eid)
                            self.zone_depleted_nodes_seen.discard(eid)
                            visual_dirty = True

                elif ev == EV_NEW_CHARACTER and eid is not None:
                    self._parse_new_player(eid, params)
                    if not allow_in_demo and not self.demo_mode:
                        _p_nc = self.players.get(eid)
                        self.xor_solver.record_real_new_char(eid, (_p_nc or {}).get("name", "?"), params, bool((_p_nc or {}).get("has_pos", False)))
                    players_dirty = True
                    urgent_dirty = True

                elif ev in (EV_EQUIP_CHANGED, EV_CHANGE_EQUIPMENT):
                    eq = None
                    for ck in ("2", "1", "0"):
                        if isinstance(params.get(ck), list):
                            eq = params.get(ck)
                            break
                    if isinstance(eq, list):
                        is_self_eq = (ev == EV_CHANGE_EQUIPMENT) or (eid is not None and self.self_entity_id is not None and eid == self.self_entity_id)
                        if is_self_eq:
                            self._recompute_self_gear_from_ids(eq, allow_direct_type_id=True)
                        elif eid is not None and eid in self.players:
                            swap_warn = None
                            with self.lock:
                                self.players[eid]["equip"] = eq
                                self._classify_player(self.players[eid])
                                swap_warn = self.intel.check_gear_swap_trap(self.players[eid], self.get_effective_pvp())
                                players_dirty = True
                            if swap_warn:
                                self.trigger_banner(swap_warn, "#DC2626", 940, priority="critical", chime_kind="dismount", flash=True)

                elif ev == EV_FLAG_CHANGE and eid is not None:
                    fac = params.get("1")
                    with self.lock:
                        if eid in self.players and isinstance(fac, (int, float)):
                            self.players[eid]["faction"] = int(fac)
                            self._classify_player(self.players[eid])
                            players_dirty = True

                elif ev == EV_NEW_MOB and eid is not None:
                    self._parse_new_mob(eid, params)
                    visual_dirty = True

                elif ev == EV_MOB_CHANGE_STATE and eid is not None:
                    raw_me = params.get("1")
                    if not isinstance(raw_me, (int, float)):
                        raw_me = params.get("2")
                    if isinstance(raw_me, (int, float)) and 0 <= int(raw_me) <= 4:
                        new_me = int(raw_me)
                        _lr_up_alert = None
                        with self.lock:
                            if eid in self.mobs:
                                _mb_u = self.mobs[eid]
                                old_me = int(_mb_u.get("ench", 0))
                                _mb_u["ench"] = new_me
                                self._score_mob(_mb_u)
                                if _mb_u.get("cat") == "living_res" and new_me > old_me and (new_me >= 2 or (int(_mb_u.get("tier", 0)) >= 7 and new_me >= 1)):
                                    _lr_up_alert = (int(_mb_u.get("tier", 5)), new_me, str(_mb_u.get("res_kind") or "hide"), float(_mb_u["x"]), float(_mb_u["y"]))
                        visual_dirty = True
                        if _lr_up_alert is not None:
                            _ut, _ue, _urk, _ux, _uy = _lr_up_alert
                            if self.cfg.get("show_living_resources", True) and self.matches_resource_filter(_urk, _ut, _ue, for_arrow=False):
                                _ud = int(math.hypot(_ux - self.lp_x, _uy - self.lp_y))
                                _udar = compute_direction_label(_ux - self.lp_x, _uy - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
                                self.trigger_banner(
                                    f"💎 حيوان مورد نادر {_udar} ({_ud}m): T{_ut}.{_ue} {_urk.upper()}!",
                                    "#A855F7" if _ue >= 3 else "#38BDF8", 780,
                                    voice_phrase=f"Tier {_ut} {_urk}",
                                    priority="high", chime_kind="jackpot", voice_cat="resource", flash=(_ue >= 3),
                                )

                elif ev in (EV_NEW_PORTAL_ENTRANCE, EV_NEW_TUNNEL_EXIT) and eid is not None:
                    pos = self._find_any_xy(params, ("1", "2", "7", "3"))
                    all_s = self._all_param_strings(params)
                    if pos:
                        dkind = "avalon" if any(k in all_s for k in ("TUNNEL", "ROAD", "AVALON")) or ev == EV_NEW_TUNNEL_EXIT else "static"
                        with self.lock:
                            self.dungeons[eid] = {"x": pos[0], "y": pos[1], "kind": dkind, "ench": 0, "tag": all_s[:36] or "ROAD"}
                        visual_dirty = True

                elif ev == EV_NEW_HELLGATE_EXIT and eid is not None:
                    pos = self._find_any_xy(params, ("1", "2", "7"))
                    all_s = self._all_param_strings(params)
                    if pos:
                        with self.lock:
                            self.dungeons[eid] = {"x": pos[0], "y": pos[1], "kind": "hellgate", "ench": 0, "tag": all_s[:36] or "HELLGATE"}
                        visual_dirty = True

                elif ev == EV_NEW_DUNGEON_EXIT and eid is not None:
                    pos = self._find_any_xy(params, ("1", "2", "7"))
                    all_s = self._all_param_strings(params)
                    tag = str(params.get("16") or params.get("3") or params.get("4") or all_s or "").upper()
                    raw_e = params.get("6") if isinstance(params.get("6"), int) else (params.get("5") if isinstance(params.get("5"), int) else 0)
                    ench = max(0, min(4, int(raw_e or 0)))
                    if ench == 0:
                        if "LEGEND" in all_s: ench = 4
                        elif "EPIC" in all_s: ench = 3
                        elif "RARE" in all_s: ench = 2
                        elif "UNCOMMON" in all_s: ench = 1
                    if pos:
                        ab_alert = False
                        is_mist_like = any(k in all_s for k in ("MIST", "WISP", "ABBEY", "FEY", "BRECILIEN"))
                        with self.lock:
                            if is_mist_like:
                                is_abbey = "ABBEY" in all_s
                                ab_alert = is_abbey and (eid not in self.mists)
                                self.mists[eid] = {"x": pos[0], "y": pos[1], "tag": tag or "WISP", "ench": ench, "abbey": is_abbey, "duo": ("DUO" in all_s), "res_wisp": ("RESOURCE" in all_s)}
                                self.packet_stats["mists"] += 1
                            else:
                                # v30.1 EXACT ALBION ONLINE DUNGEON CLASSIFIER
                                # Albion names Blue Group Dungeons "..._STANDARD" / "..._VETERAN" / "GROUP" (NOT just "GROUP"!),
                                # while Green Solo Dungeons explicitly contain "SOLO"!
                                if "CORRUPT" in all_s:
                                    dkind = "corrupt"
                                elif "HELLGATE" in all_s:
                                    dkind = "hellgate"
                                elif "RAID" in all_s or ("AVALON" in all_s and "ELITE" in all_s):
                                    dkind = "raid"
                                elif "TUNNEL" in all_s or "ROAD" in all_s or "AVALON" in all_s:
                                    dkind = "avalon"
                                elif "STATIC" in all_s:
                                    dkind = "static"
                                elif "SOLO" in all_s and not any(k in all_s for k in ("GROUP", "VETERAN", "ELITE")):
                                    dkind = "solo"
                                elif any(k in all_s for k in ("STANDARD", "VETERAN", "GROUP", "BLUE", "ELITE", "LARGE", "MEDIUM", "PARTY")):
                                    dkind = "group"
                                else:
                                    # Check numeric dungeon-type hint if string was missing/unusual (e.g. params["4"] or params["5"])
                                    dkind = "solo"
                                self.dungeons[eid] = {"x": pos[0], "y": pos[1], "kind": dkind, "ench": ench, "tag": tag}
                                # Lightweight diagnostic log of last seen dungeon packet (zero performance cost)
                                try:
                                    ld = BASE / "logs"
                                    ld.mkdir(exist_ok=True)
                                    dsnap = {str(k): (v if isinstance(v, (int, float, str, bool)) else str(type(v).__name__)) for k, v in params.items()}
                                    dsnap["_classified_as"] = dkind
                                    dsnap["_ench"] = ench
                                    (ld / "last_dungeon_debug.json").write_text(json.dumps(dsnap, indent=2, ensure_ascii=False), encoding="utf-8")
                                except Exception:
                                    pass
                        urgent_dirty = True
                        if ab_alert:
                            self.trigger_banner(
                                "✨ بوابة Knightfall Abbey قريبة!", "#9333EA", 1040,
                                voice_phrase="Knightfall Abbey nearby", priority="high", chime_kind="mist_rare", voice_cat="mist"
                            )

                elif ev == EV_MISTS_JOINED_INFO:
                    # v27.0 Official Mists Instance Metadata (Name, Tier T5-T8, Lethal vs Non-Lethal!)
                    m_name = ""
                    m_tier = 0
                    m_lethal = None
                    for pk, pv in params.items():
                        if isinstance(pv, str) and len(pv.strip()) >= 3 and not pv.strip().isdigit():
                            if any(w in pv.upper() for w in ("MIST", "ABBEY", "BRECILIEN", "WISP", "FEY")):
                                m_name = pv.strip()
                        elif isinstance(pv, int) and 5 <= pv <= 8 and str(pk) in ("1", "2", "3", "4", "5"):
                            m_tier = pv
                        elif isinstance(pv, bool) and str(pk) in ("2", "3", "4", "5", "6"):
                            m_lethal = pv
                    with self.lock:
                        self.in_mist = True
                        self.packet_stats["mists"] += 1
                        if m_tier:
                            self.zone_tier = m_tier
                            self.mist_tier = m_tier
                        if m_name:
                            self.mist_name = m_name
                            if not self.zone_name or "@" in self.zone_name or self.zone_name.startswith("Mists"):
                                self.zone_name = m_name
                        if m_lethal is not None:
                            self.mist_lethal = m_lethal
                            self.zone_pvp = "black" if m_lethal else "yellow"
                    self.zone_changed.emit(self.zone_name or "Mists")
                    self.trigger_banner(
                        f"🌫️ دخلت {self.zone_name or 'Mists'} (T{self.zone_tier or 6} • {'Lethal BZ' if self.zone_pvp == 'black' else 'Non-Lethal'}) — اضغط N ثانية واحدة وهتتسحب خريطة الميست 1:1 أوتوماتيك!",
                        "#9333EA", 760, flash=False
                    )

                elif ev == EV_RED_ZONE_PLAYERS:
                    cnt_rz = params.get("0") if isinstance(params.get("0"), int) else (params.get("1") if isinstance(params.get("1"), int) else None)
                    if isinstance(cnt_rz, int) and 0 <= cnt_rz <= 200:
                        with self.lock:
                            prev_rz = self.red_zone_hostiles
                            self.red_zone_hostiles = cnt_rz
                        if cnt_rz > prev_rz and cnt_rz >= 3 and self.get_effective_pvp() == "red":
                            self.trigger_banner(f"🔴 تحذير Red Zone: عدد الأعداء ارتفع إلى {cnt_rz} PK في الماب!", "#DC2626", 840, flash=False)

                elif ev == EV_NEW_SHRINE and eid is not None:
                    pos = self._find_any_xy(params, ("1", "2", "3", "4"))
                    sname = str(params.get("3") or params.get("4") or "Shrine")
                    if pos:
                        with self.lock:
                            self.shrines[eid] = {"x": pos[0], "y": pos[1], "name": sname}

                elif ev == EV_CAGED_STATE_UPDATED and eid is not None:
                    st_c = params.get("1")
                    if isinstance(st_c, int) and st_c >= 2:
                        with self.lock:
                            self.cages.pop(eid, None)

                elif ev in (EV_MISTS_WISP_STATE, EV_MISTS_ENTRANCE_CHANGED) and eid is not None:
                    new_e = params.get("1") or params.get("2")
                    with self.lock:
                        if eid in self.mists and isinstance(new_e, int) and 0 <= new_e <= 4:
                            self.mists[eid]["ench"] = new_e

                elif ev in EV_MIST_EXITS and eid is not None:
                    pos = self._find_any_xy(params, ("1", "2", "7", "3", "4"))
                    all_s = self._all_param_strings(params)
                    tag = str(params.get("2") or params.get("3") or params.get("4") or all_s or "MIST").upper()
                    raw_e = 0
                    for ek in ("5", "6", "3", "4", "7", "8"):
                        v_e = params.get(ek)
                        if isinstance(v_e, int) and 1 <= v_e <= 4:
                            raw_e = v_e
                            break
                    ench = max(0, min(4, int(raw_e or 0)))
                    if ench == 0:
                        if "LEGEND" in all_s: ench = 4
                        elif "EPIC" in all_s: ench = 3
                        elif "RARE" in all_s: ench = 2
                        elif "UNCOMMON" in all_s: ench = 1
                    with self.lock:
                        self.packet_stats["mists"] += 1
                    if pos:
                        is_abbey = "ABBEY" in tag
                        is_new_mist = eid not in self.mists
                        with self.lock:
                            self.mists[eid] = {"x": pos[0], "y": pos[1], "tag": tag, "ench": ench, "abbey": is_abbey}
                        if is_new_mist:
                            mdist = int(math.hypot(pos[0] - self.lp_x, pos[1] - self.lp_y))
                            mdir_ar = compute_direction_label(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
                            mdir_en = compute_direction_en(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
                            if is_abbey:
                                self.trigger_banner(
                                    f"✨ بوابة Knightfall Abbey {mdir_ar} ({mdist}m) — كنز فيم وسيلفر!",
                                    "#9333EA", 1040,
                                    detail="أقوى دنجن سولو في اللعبة — ادخلها فوراً!",
                                    voice_phrase="Abbey nearby",
                                    priority="high", chime_kind="mist_rare", voice_cat="mist", flash=True
                                )
                            elif ench >= 2 and self.cfg.get("show_mists", True):
                                m_names_ar = {2: "نادرة زرقاء (.2)", 3: "ملحمية بنفسجية (.3)", 4: "أسطورية ذهبية (.4)"}
                                m_names_en = {2: "Rare Mist", 3: "Epic Mist", 4: "Legendary Mist"}
                                self.trigger_banner(
                                    f"🌫️ مست {m_names_ar.get(ench, f'.{ench}')} {mdir_ar} ({mdist}m)!",
                                    "#FACC15" if ench >= 4 else ("#A855F7" if ench == 3 else "#38BDF8"), 980,
                                    detail="موارد عالية جداً + وحوش فيم ضخمة بالداخل!",
                                    voice_phrase=f"{m_names_en.get(ench, 'Rare Mist')}",
                                    priority="high", chime_kind="mist_rare", voice_cat="mist", flash=(ench >= 3)
                                )

                elif ev == EV_NEW_CAGED_OBJECT and eid is not None:
                    pos = self._find_any_xy(params, ("1", "7", "2", "3"))
                    if pos:
                        with self.lock:
                            self.cages[eid] = {"x": pos[0], "y": pos[1]}

                elif ev == EV_NEW_FISHING_ZONE and eid is not None:
                    pos = self._find_any_xy(params, ("1", "2", "3", "4"))
                    if pos:
                        with self.lock:
                            self.fishing[eid] = {"x": pos[0], "y": pos[1]}

                elif ev == EV_NEW_HUNT_TRACK and eid is not None:
                    # v60.2 CRITICAL FIX: Use `_find_any_xy` so truthy non-pos params["1"] NEVER drops Tracking Trails!
                    pos = self._find_any_xy(params, ("1", "2", "3", "4", "5", "7"))
                    tname = ""
                    for _tk_s in ("3", "4", "5", "2", "1"):
                        if isinstance(params.get(_tk_s), str) and params.get(_tk_s).strip():
                            tname = str(params.get(_tk_s)).strip()
                            break
                    if pos:
                        with self.lock:
                            self.tracks[eid] = {"x": pos[0], "y": pos[1], "name": tname or "Track", "ts": now}
                            if "EV_558" not in self.xray_samples:
                                self.xray_samples["EV_558"] = {str(k): type(v).__name__ for k, v in list(params.items())[:10]}
                        visual_dirty = True

                elif ev == EV_HUNT_TRACK_USED and eid is not None:
                    with self.lock:
                        self.tracks.pop(eid, None)
                    visual_dirty = True

                elif ev == EV_MINIMAP_HUNT_TRACKS:
                    # v60.2 Minimap Hunt Track Markers (array of [x, y] pairs or parallel x/y arrays!)
                    _txs, _tys = params.get("0"), params.get("1")
                    _added_t = 0
                    if isinstance(_txs, list) and isinstance(_tys, list) and _txs and isinstance(_txs[0], (int, float)):
                        with self.lock:
                            for _ti in range(min(len(_txs), len(_tys))):
                                _x_t, _y_t = float(_txs[_ti]), float(_tys[_ti])
                                if math.isfinite(_x_t) and math.isfinite(_y_t) and (abs(_x_t) > 0.5 or abs(_y_t) > 0.5):
                                    self.tracks[f"mm_{_ti}_{int(_x_t)}_{int(_y_t)}"] = {"x": _x_t, "y": _y_t, "name": "Track", "ts": now}
                                    _added_t += 1
                    else:
                        _pos_mt = self._find_any_xy(params, ("1", "2", "0", "3"))
                        if _pos_mt:
                            with self.lock:
                                self.tracks[f"mm_{int(_pos_mt[0])}_{int(_pos_mt[1])}"] = {"x": _pos_mt[0], "y": _pos_mt[1], "name": "Track", "ts": now}
                                _added_t += 1
                    if _added_t:
                        visual_dirty = True

                elif ev in (EV_NEW_LOOT_CHEST, EV_NEW_TREASURE_CHEST, EV_NEW_MATCH_CHEST) and eid is not None:
                    pos = self._extract_xy(params.get("1"))
                    name = str(params.get("3") or "Chest")
                    up = name.upper()
                    rarity = "legendary" if "LEGEND" in up or "GOLD" in up else ("rare" if "RARE" in up or "PURPLE" in up else ("blue" if "UNCOMMON" in up or "BLUE" in up else "green"))
                    if pos:
                        with self.lock:
                            self.chests[eid] = {"x": pos[0], "y": pos[1], "name": name, "rarity": rarity, "contested": False}
                            self.packet_stats["chests"] += 1
                        if rarity in ("rare", "legendary") and self.cfg.get("show_chests", True):
                            cdist = int(math.hypot(pos[0] - self.lp_x, pos[1] - self.lp_y))
                            cdir_ar = compute_direction_label(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
                            cdir_en = compute_direction_en(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
                            rar_ar = "أسطوري ذهبي" if rarity == "legendary" else "نادر بنفسجي"
                            self.trigger_banner(
                                f"📦 صندوق {rar_ar} {cdir_ar} ({cdist}m)!",
                                "#FACC15" if rarity == "legendary" else "#A855F7", 720,
                                voice_phrase=f"{rarity} chest",
                                priority="high", chime_kind="jackpot", voice_cat="chest", flash=(rarity == "legendary")
                            )

                elif ev == EV_LOOT_CHEST_OPENED and eid is not None:
                    with self.lock:
                        self.chests.pop(eid, None)

        if players_dirty and (now - self._last_players_emit_ts) >= 0.42:
            self._last_players_emit_ts = now
            self.players_changed.emit()
        if urgent_dirty or players_dirty:
            self._emit_instant_repaint(urgent=True)
        elif visual_dirty:
            self._emit_instant_repaint(urgent=False)

    def _unwrap_arr(self, v):
        if isinstance(v, dict) and "data" in v:
            return v["data"]
        if isinstance(v, str) and v:
            try:
                import base64 as _b64
                return list(_b64.b64decode(v))
            except Exception:
                return None
        return v

    def _parse_single_simple_harvestable(self, eid, params: dict):
        tnum, tier, loc = params.get("1"), params.get("2"), self._extract_xy(params.get("3"))
        raw_sz = params.get("4")
        raw_en = params.get("5")
        ench = int(raw_en) if (isinstance(raw_en, (int, float)) and 0 <= int(raw_en) <= 4) else 0
        size = int(raw_sz) if isinstance(raw_sz, (int, float)) else 0
        if size <= 0:
            with self.lock:
                if isinstance(tnum, (int, float)) and isinstance(tier, (int, float)) and loc:
                    self._dormant_harvestables[eid] = {"id": eid, "kind": self._type_num_to_kind(int(tnum)), "tier": int(tier), "ench": ench, "size": 0, "x": loc[0], "y": loc[1], "ts": time.time()}
                self.harvestables.pop(eid, None)
                if isinstance(tier, (int, float)) and int(tier) >= 4:
                    self.zone_depleted_nodes_seen.add(eid)
                    self.zone_full_nodes_seen.discard(eid)
            return
        if not isinstance(tnum, (int, float)) or not isinstance(tier, (int, float)) or not loc:
            return
        tier = int(tier)
        kind = self._type_num_to_kind(int(tnum))
        with self.lock:
            self.harvestables[eid] = {"id": eid, "kind": kind, "tier": tier, "ench": ench, "size": size, "x": loc[0], "y": loc[1], "ts": time.time()}
            if tier >= 4:
                self.zone_full_nodes_seen.add(eid)
                self.zone_depleted_nodes_seen.discard(eid)
        if tier >= 6:
            self.hotspots.record(self.zone_id, loc[0], loc[1], kind, tier, 0)

    def _parse_batch_harvestables(self, params: dict):
        a0, a1, a2, a3, a4 = (
            self._unwrap_arr(params.get("0")), self._unwrap_arr(params.get("1")),
            self._unwrap_arr(params.get("2")), params.get("3"), self._unwrap_arr(params.get("4"))
        )
        if not all(isinstance(x, list) for x in (a0, a1, a2, a3)):
            return
        has_a4 = isinstance(a4, list)
        now = time.time()
        with self.lock:
            for i in range(len(a0)):
                if i >= len(a1) or i >= len(a2) or (i * 2 + 1) >= len(a3):
                    break
                hid, tnum, tier = a0[i], int(a1[i]), int(a2[i])
                size = int(a4[i]) if (has_a4 and i < len(a4)) else 1
                x, y = float(a3[i * 2]), float(a3[i * 2 + 1])
                kind = self._type_num_to_kind(tnum)
                if size <= 0:
                    self._dormant_harvestables[hid] = {"id": hid, "kind": kind, "tier": tier, "ench": 0, "size": 0, "x": x, "y": y, "ts": now}
                    self.harvestables.pop(hid, None)
                    if tier >= 4:
                        self.zone_depleted_nodes_seen.add(hid)
                        self.zone_full_nodes_seen.discard(hid)
                    continue
                self.harvestables[hid] = {"id": hid, "kind": kind, "tier": tier, "ench": 0, "size": size, "x": x, "y": y, "ts": now}
                self.packet_stats["res"] += 1
                if tier >= 4:
                    self.zone_full_nodes_seen.add(hid)
                    self.zone_depleted_nodes_seen.discard(hid)
                if tier >= 6:
                    self.hotspots.record(self.zone_id, x, y, kind, tier, 0)

    def _parse_single_harvestable(self, eid, params: dict):
        tnum, tier, loc = params.get("5"), params.get("7"), self._extract_xy(params.get("8"))
        raw_sz = params.get("10")
        raw_en_h = params.get("11")
        ench = int(raw_en_h) if (isinstance(raw_en_h, (int, float)) and 0 <= int(raw_en_h) <= 4) else 0
        if isinstance(raw_sz, (int, float)):
            size = int(raw_sz)
        elif isinstance(params.get("9"), int) and 1 <= int(params["9"]) <= 30 and ench >= 1:
            size = int(params["9"])
        else:
            size = 0
        with self.lock:
            if ench >= 1 and ("EV_40_ENCH" not in self.xray_samples):
                self.xray_samples["EV_40_ENCH"] = {str(k): v for k, v in list(params.items())[:14] if isinstance(v, (int, float, str, list))}
        if size <= 0:
            with self.lock:
                if isinstance(tnum, (int, float)) and isinstance(tier, (int, float)) and loc:
                    self._dormant_harvestables[eid] = {"id": eid, "kind": self._type_num_to_kind(int(tnum)), "tier": int(tier), "ench": ench, "size": 0, "x": loc[0], "y": loc[1], "ts": time.time()}
                self.harvestables.pop(eid, None)
                if isinstance(tier, (int, float)) and int(tier) >= 4:
                    self.zone_depleted_nodes_seen.add(eid)
                    self.zone_full_nodes_seen.discard(eid)
            return
        if not isinstance(tnum, (int, float)) or not isinstance(tier, (int, float)) or not loc:
            return
        tier = int(tier)
        x, y = loc
        kind = self._type_num_to_kind(int(tnum))
        with self.lock:
            self.harvestables[eid] = {"id": eid, "kind": kind, "tier": tier, "ench": ench, "size": size, "x": x, "y": y, "ts": time.time()}
            self.packet_stats["res"] += 1
            if tier >= 4:
                self.zone_full_nodes_seen.add(eid)
                self.zone_depleted_nodes_seen.discard(eid)
        if tier >= 6 or ench >= 1:
            self.hotspots.record(self.zone_id, x, y, kind, tier, ench)
        # Audio Sniper: crisp golden chime for high-value enchanted nodes matching your Per-Resource Matrix!
        if (ench >= 2 or (tier >= 7 and ench >= 1)) and self.matches_resource_filter(kind, tier, ench, for_arrow=False):
            val = self.db.estimate_silver(kind, tier, ench, size)
            rdist = int(math.hypot(x - self.lp_x, y - self.lp_y))
            dir_ar = compute_direction_label(x - self.lp_x, y - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            dir_en = compute_direction_en(x - self.lp_x, y - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            self.trigger_banner(
                f"💎 مورد كنز {dir_ar} ({rdist}m): T{tier}.{ench} {kind.upper()} ({size}× ~{val/1000:.1f}K Silver)!",
                "#FACC15" if ench >= 4 else ("#A855F7" if ench == 3 else "#38BDF8"), 780,
                voice_phrase=f"Tier {tier} {kind}",
                priority="high", chime_kind="jackpot", voice_cat="resource", flash=(ench >= 3)
            )

    def _parse_new_mob(self, eid, params: dict):
        type_id = params.get("1")
        pos = self._extract_xy(params.get("7")) or self._extract_xy(params.get("8"))
        if not isinstance(type_id, (int, float)) or not pos:
            return
        type_id = int(type_id)
        p13, p14 = params.get("13"), params.get("14")
        hp = float(p13) if isinstance(p13, (int, float)) else (float(p14) if isinstance(p14, (int, float)) else 0.0)
        raw_max_hp = float(p14) if isinstance(p14, (int, float)) else hp
        max_hp = raw_max_hp if raw_max_hp > 0 else 1500.0
        # v60.3 FIX: Check ALL mob enchantment keys (33, 34, 32, 35) for a valid 1..4 enchant so `p33=0` NEVER blocks `p34=2`!
        ench = 0
        for _ek_m in ("33", "34", "32", "35"):
            _ev_m = params.get(_ek_m)
            if isinstance(_ev_m, (int, float)) and not isinstance(_ev_m, bool) and 1 <= int(_ev_m) <= 4:
                ench = int(_ev_m)
                break

        minfo, off_changed = self.db.get_mob_info(type_id, live_max_hp=raw_max_hp, ench=ench)
        if off_changed:
            self._reidentify_active_mobs()
            self.log_signal.emit(f"[SYNC] ✅ تم ضبط إزاحة بيانات الوحوش والموارد الحية تلقائياً (Offset -{self.db.mob_id_offset}) من HP السيرفر الحقيقي!")
        if minfo:
            uname = str(minfo.get("u") or f"Mob#{type_id}")
            tier = int(minfo.get("t") or 3)
            cat = str(minfo.get("c") or "standard").lower()
            fame = int(minfo.get("fame") or 0)
            db_hp = float(minfo.get("hp") or max_hp or 1500)
            if max_hp <= 10:
                max_hp = db_hp
            if hp <= 0:
                hp = max_hp
        else:
            est_t = 2 if max_hp < 600 else (3 if max_hp < 920 else (4 if max_hp < 1280 else (5 if max_hp < 1500 else 6)))
            if self.cfg.get("auto_learn_unknowns", True):
                learned = self.evo.learn_unknown_mob(type_id, max_hp, enchant=ench)
                uname, tier, cat, fame = learned["name"], est_t, learned["category"], learned["est_fame"]
                self.evolution_changed.emit()
            else:
                uname, tier, cat, fame = f"Mob#{type_id}", est_t, "standard", int(max_hp * 1.4)

        up = uname.upper()
        loot_tag = str((minfo or {}).get("l") or "").upper()
        icon = ""
        res_kind = ""

        # v27.0 CRITICAL FIX: Intercept ALL Open-World Floating Mist Wisps (`MOB_UNIQUE_MISTS_PORTAL_WISP*`)
        # Previously these had hp=1, fame=0 and were silently hidden as trash mobs!!
        av_u = str((minfo or {}).get("avatar") or "").upper()
        is_wisp_mob = (
            "MISTS_PORTAL_WISP" in up
            or "PORTAL_WISP" in up
            or ("WISP" in up and (raw_max_hp <= 120 or "MIST" in up or "KEEPER" in av_u))
            or (av_u == "KEEPERWISP1" and raw_max_hp <= 120)
        )
        if is_wisp_mob:
            w_ench = max(0, min(4, int(ench or 0)))
            if "LEGENDARY" in up:
                w_ench = 4
            elif "EPIC" in up:
                w_ench = 3
            elif "RARE" in up:
                w_ench = 2
            elif "UNCOMMON" in up:
                w_ench = 1
            is_duo = "DUO" in up
            is_res_w = "RESOURCE" in up
            w_tag = "MIST_DUO" if is_duo else ("MIST_RES" if is_res_w else "MIST_SOLO")
            is_new_w = eid not in self.mists
            with self.lock:
                self.mists[eid] = {"x": pos[0], "y": pos[1], "tag": w_tag, "ench": w_ench, "abbey": False, "duo": is_duo, "res_wisp": is_res_w}
                self.packet_stats["mists"] += 1
            if is_new_w:
                mdist = int(math.hypot(pos[0] - self.lp_x, pos[1] - self.lp_y))
                mdir_ar = compute_direction_label(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
                mdir_en = compute_direction_en(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
                if w_ench >= 2 and self.cfg.get("show_mists", True):
                    m_ar = {2: "نادرة (.2 زرقاء)", 3: "ملحمية (.3 بنفسجية)", 4: "أسطورية (.4 ذهبية)"}
                    m_en = {2: "Rare Mist", 3: "Epic Mist", 4: "Legendary Mist"}
                    self.trigger_banner(
                        f"🌫️ بوابة Mist {m_ar.get(w_ench, f'.{w_ench}')} {mdir_ar} ({mdist}m)!",
                        "#FACC15" if w_ench >= 4 else ("#A855F7" if w_ench == 3 else "#38BDF8"), 980,
                        detail="ادخلها فوراً — موارد ومضاعفة فيم وAbbey بالداخل!",
                        voice_phrase=f"{m_en.get(w_ench, 'Rare Mist')}",
                        priority="high", chime_kind="mist_rare", voice_cat="mist", flash=(w_ench >= 3)
                    )
            return

        with self.lock:
            self.packet_stats["mobs"] += 1

        if "CRYSTALSPIDER" in up or "CRYSTAL_SPIDER" in up:
            icon, cat = "CRYSTALSPIDER", "mist_boss"
        elif "FAIRYDRAGON" in up or "FEY_DRAGON" in up:
            icon, cat = "FAIRYDRAGON", "mist_boss"
        elif "VEILWEAVER" in up:
            icon, cat = "VEILWEAVER", "mist_boss"
        elif "GRIFFIN" in up:
            icon, cat = "GRIFFIN", "mist_boss"
        elif cat in ("hidemob", "critter") or any(loot_tag.startswith(k) for k in ("HIDE", "FIBER", "ORE", "WOOD", "ROCK")):
            # v62.5 FIX: Classify ALL Living Resources (including `*_TREASURE_*` resource mobs/nodes!) BEFORE Treasure Drones!
            res_kind = self._classify_living_res_kind(up, loot_tag, cat)
            cat = "living_res"
            lt = int((minfo or {}).get("lt") or tier or 4)
            tier = max(1, min(8, lt))
        elif cat == "treasuredrones" or ("AVALON" in up and ("TREASURE_MINION" in up or "DRONE" in up)):
            icon, cat = "AVALONMINIONCHEST", "drone"

        clean_name = uname.replace("_MOB_", " ").replace("_", " ").strip()[:22]
        mob = {
            "id": eid, "type_id": type_id, "name": clean_name, "tier": tier,
            "cat": cat, "res_kind": res_kind, "fame": fame, "eff_fame": fame,
            "hp": hp, "max_hp": max(100.0, max_hp), "ench": ench,
            "x": pos[0], "y": pos[1], "dx": pos[0], "dy": pos[1],
            "spawn_x": pos[0], "spawn_y": pos[1], "contested": False, "last_reset_ts": 0.0,
            "icon": icon, "fame_score": 0.0, "grade": "B",
        }
        self._score_mob(mob)
        with self.lock:
            self.mobs[eid] = mob
            if cat == "living_res" and ("EV_MOB_HIDE" not in self.xray_samples or ench >= 1):
                self.xray_samples["EV_MOB_HIDE"] = {
                    "type_id": type_id, "uname": uname, "tier": tier, "ench": ench, "hp": int(max_hp),
                    "p32": params.get("32"), "p33": params.get("33"), "p34": params.get("34"), "p35": params.get("35"),
                }
        if cat == "mist_boss" and self.cfg.get("show_mobs", True):
            bdist = int(math.hypot(pos[0] - self.lp_x, pos[1] - self.lp_y))
            bdir_ar = compute_direction_label(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            bdir_en = compute_direction_en(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            self.trigger_banner(
                f"🐉 زعيم ميست نادر {bdir_ar} ({bdist}m): {icon} (+{mob['eff_fame']//1000}K Fame)!",
                "#F59E0B", 760,
                voice_phrase="Mist boss",
                priority="high", chime_kind="jackpot", voice_cat="boss", flash=True
            )
        elif cat == "drone" and self.cfg.get("show_mobs", True) and self.cfg.get("mob_drones", True):
            ddist = int(math.hypot(pos[0] - self.lp_x, pos[1] - self.lp_y))
            ddir_ar = compute_direction_label(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            ddir_en = compute_direction_en(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            self.trigger_banner(
                f"🤖 درون كنز (Treasure Drone) {ddir_ar} ({ddist}m) — لوت وفيم سريع!",
                "#FACC15", 780,
                voice_phrase="Treasure drone",
                priority="high", chime_kind="jackpot", voice_cat="boss", flash=False
            )
        elif cat != "living_res" and self.cfg.get("show_mobs", True) and (ench >= 2 or mob["eff_fame"] >= 20000) and mob["grade"] != "SKIP":
            mdist = int(math.hypot(pos[0] - self.lp_x, pos[1] - self.lp_y))
            mdir_ar = compute_direction_label(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            mdir_en = compute_direction_en(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            self.trigger_banner(
                f"🔥 وحش فيم ضخم {mdir_ar} ({mdist}m): +{mob['eff_fame']//1000}K Fame!",
                "#22C55E", 760,
                voice_phrase="",
                priority="high", chime_kind="jackpot", voice_cat="boss", flash=False
            )
        elif cat == "living_res" and self.cfg.get("show_living_resources", True) and (ench >= 2 or (tier >= 7 and ench >= 1)) and self.matches_resource_filter(res_kind, tier, ench, for_arrow=False):
            rdist = int(math.hypot(pos[0] - self.lp_x, pos[1] - self.lp_y))
            rdir_ar = compute_direction_label(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            rdir_en = compute_direction_en(pos[0] - self.lp_x, pos[1] - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            self.trigger_banner(
                f"💎 حيوان مورد نادر {rdir_ar} ({rdist}m): T{tier}.{ench} {res_kind.upper()}!",
                "#A855F7", 780,
                voice_phrase=f"Tier {tier} {res_kind}",
                priority="high", chime_kind="jackpot", voice_cat="resource", flash=(ench >= 3)
            )

    def _score_mob(self, mob: dict):
        ench_mult = (1.0, 2.0, 4.0, 8.0, 14.0)[min(4, max(0, mob.get("ench", 0)))]
        eff_fame = int(mob.get("fame", 0) * ench_mult)
        mob["eff_fame"] = eff_fame
        hp = max(300.0, float(mob.get("max_hp", 1500)))
        score = eff_fame / hp
        mob["fame_score"] = round(score, 2)
        max_solo_hp = self.cfg.get("fame_max_hp", 14000)
        if hp > max_solo_hp * 1.4 and mob["cat"] not in ("mist_boss", "drone"):
            mob["grade"] = "SKIP"
        elif score >= 4.2 or eff_fame >= 20000 or mob["cat"] in ("mist_boss", "drone"):
            mob["grade"] = "S"
        elif score >= 2.2 or eff_fame >= 5000:
            mob["grade"] = "A"
        else:
            mob["grade"] = "B"

    def _reidentify_active_mobs(self):
        """Retroactively re-classifies all live mobs once HP-verified mob_id_offset locks in!"""
        with self.lock:
            for mob in self.mobs.values():
                minfo, _ = self.db.get_mob_info(mob["type_id"], live_max_hp=mob.get("max_hp", 0), ench=mob.get("ench", 0))
                if not minfo:
                    continue
                uname = str(minfo.get("u") or mob["name"])
                cat = str(minfo.get("c") or "standard").lower()
                up = uname.upper()
                loot_tag = str(minfo.get("l") or "").upper()
                if cat in ("hidemob", "critter") or any(loot_tag.startswith(k) for k in ("HIDE", "FIBER", "ORE", "WOOD", "ROCK")):
                    cat = "living_res"
                    mob["tier"] = max(1, min(8, int(minfo.get("lt") or minfo.get("t") or 3)))
                    mob["res_kind"] = self._classify_living_res_kind(up, loot_tag, cat)
                else:
                    mob["tier"] = int(minfo.get("t") or mob["tier"])
                mob["cat"] = cat
                mob["fame"] = int(minfo.get("fame") or mob["fame"])
                mob["name"] = uname.replace("_MOB_", " ").replace("_", " ").strip()[:22]
                self._score_mob(mob)

    def _parse_new_player(self, eid, params: dict):
        name = str(params.get("1") or "Unknown")
        guild = str(params.get("8") or "")
        alliance = str(params.get("51") or "")
        raw_fac = params.get("53")
        faction = int(raw_fac) if isinstance(raw_fac, (int, float)) else 0
        equip = params.get("40") or []
        # v59.6 FIX: NEVER scan random 16-byte Player GUID buffers in EV_NEW_CHARACTER as coordinates!
        pos = self._extract_xy(params.get("14")) or self._extract_xy(params.get("15")) or self._extract_xy(params.get("12"))
        has_real_pos = bool(
            pos and not (abs(pos[0]) < 0.05 and abs(pos[1]) < 0.05)
            and math.hypot(pos[0] - self.lp_x, pos[1] - self.lp_y) <= 140.0
        )
        px, py = pos if has_real_pos else (self.lp_x, self.lp_y)
        # v60.1 SMOKING-GUN HP FIX: In Photon EV_NEW_CHARACTER (29), `p22` (currentHealth) is OMITTED when player is at 100% FULL HP!
        raw_p22 = params.get("22")
        raw_p23 = params.get("23")
        raw_p24 = params.get("24")
        has_p22 = isinstance(raw_p22, (int, float)) and math.isfinite(raw_p22) and float(raw_p22) > 50.0
        has_p23 = isinstance(raw_p23, (int, float)) and math.isfinite(raw_p23) and float(raw_p23) > 100.0
        if has_p22 and has_p23:
            hp = float(raw_p22)
            max_hp = max(hp, float(raw_p23))
        elif has_p23:
            max_hp = float(raw_p23)
            hp = max_hp
        elif has_p22:
            hp = float(raw_p22)
            max_hp = max(hp, 100.0)
        else:
            hp = 2200.0
            max_hp = 2200.0
        hp_regen_init = float(raw_p24) if (isinstance(raw_p24, (int, float)) and math.isfinite(raw_p24) and 0.0 <= float(raw_p24) <= 1500.0) else 0.0
        now = time.time()

        eq_safe = equip if isinstance(equip, list) else []
        has_mount_slot = bool(len(eq_safe) > 8 and isinstance(eq_safe[8], (int, float)) and int(eq_safe[8]) > 0)
        p = {
            "id": eid, "name": name, "guild": guild, "alliance": alliance, "faction": faction,
            "equip": eq_safe,
            "mounted": True, "confirmed_dismount": False, "has_mount_slot": has_mount_slot,
            "dismount_until": 0.0, "mount_start_until": 0.0,
            "ip": 0, "gear_silver": 0, "overweight": False, "weapon": "", "verdict": "neutral",
            "has_pos": has_real_pos, "x": px, "y": py, "vx": 0.0, "vy": 0.0,
            "hp": hp, "max_hp": max(100.0, max_hp), "hp_regen": hp_regen_init,
            "hp_pct": max(0, min(100, int(round(100.0 * hp / max(100.0, max_hp))))),
            "cooldowns": {}, "dps": 0, "dmg_events": [],
            "juicy_loot": False, "move_rate": 6.5, "ts": now, "mv_ts": 0.0
        }
        self._classify_player(p)
        with self.lock:
            _prev_auto = self.players.get(eid)
            if _prev_auto is not None and _prev_auto.get("has_pos", False) and (not has_real_pos):
                p["has_pos"] = True
                p["x"], p["y"] = float(_prev_auto["x"]), float(_prev_auto["y"])
                p["dx"], p["dy"] = float(_prev_auto.get("dx", p["x"])), float(_prev_auto.get("dy", p["y"]))
                p["px"], p["py"] = float(_prev_auto.get("px", p["x"])), float(_prev_auto.get("py", p["y"]))
                p["vx"], p["vy"] = float(_prev_auto.get("vx", 0.0)), float(_prev_auto.get("vy", 0.0))
                p["mv_ts"] = float(_prev_auto.get("mv_ts", now))
                p["xor_decoded"] = bool(_prev_auto.get("xor_decoded", False))
            self.players[eid] = p
            g_count = sum(1 for pl in self.players.values() if pl.get("verdict") == "ganker")

        eff_pvp = self.get_effective_pvp()
        if has_real_pos:
            dist = int(math.hypot(px - self.lp_x, py - self.lp_y))
            dir_ar = compute_direction_label(px - self.lp_x, py - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            dir_en = compute_direction_en(px - self.lp_x, py - self.lp_y, self.cfg.get("map_angle", 135), self.cfg.get("flip_x", True))
            loc_ar = f"{dir_ar} ({dist}m)"
            loc_en = f"{dir_en}, {dist} meters"
        else:
            dist = 85
            loc_ar = "في نطاق 85m"
            loc_en = "nearby"

        # v53.3 SAME-GUILD / ALLIANCE GANK SQUAD DETECTOR (Manual BZ Survival!)
        if eff_pvp in ("red", "black") and p["verdict"] in ("ganker", "scout"):
            g_tag = (guild or alliance).strip()
            if g_tag:
                gl_k = g_tag.lower()
                with self.lock:
                    same_g = [
                        pl_g for pl_g in self.players.values()
                        if pl_g.get("verdict") in ("ganker", "scout")
                        and ((pl_g.get("guild") or "").strip().lower() == gl_k or (pl_g.get("alliance") or "").strip().lower() == gl_k)
                    ]
                    can_alert_gg = (len(same_g) >= 2 and (now - self._last_guild_gang_alert.get(gl_k, 0.0)) >= 12.0)
                    if can_alert_gg:
                        self._last_guild_gang_alert[gl_k] = now
                if can_alert_gg and not self.is_safe_audio_muted():
                    # Banner ONLY — single clean English voice comes from `pvp_tactics` below (zero double-speaking!)
                    self.trigger_banner(
                        f"🚨☠️ عصابة جانك من نفس الجيلد [{g_tag[:16]}] ({len(same_g)} لاعبين) {loc_ar}!",
                        "#B91C1C", 0,
                        detail="دول فريق جانك منظم (مش لاعب فردي) — اركب الحصان وامشي ناحية أقرب مخرج فوراً!",
                        priority="critical",
                    )

        # Gate-Camp Detection ONLY in real Lethal zones (not Demo)!
        if (not self.demo_mode) and (not self.is_safe_audio_muted()) and eff_pvp in ("red", "black") and self.cfg.get("show_gate_camp_bubble", True) and (now - self.zone_enter_ts) <= 12.0 and g_count >= 2:
            self.trigger_banner(
                f"🚨 كمين بوابة (Gate-Camp)! {g_count} جانكرز حول المدخل — ارجع بالـ Bubble فوراً!",
                "#B91C1C", 960,
                detail="متضيعش الدرع! ارجع البوابة اللي دخلت منها فوراً!",
                voice_phrase="Gate camp, turn back",
                priority="critical", chime_kind="dismount", voice_cat="gatecamp"
            )
            return

        # v59.0 SMART 5-ROLE PER-ENTITY DISPATCH (Exact Ganker Count + Calm Gatherer/Passerby Info + Zero Spam!)
        pvp_m = p.get("pvp_match") or {"tier": "passerby", "badge": "🐎 معدي عادي", "short": "معدي عادي", "color": "#94A3B8", "speak_tag": "", "is_danger": False}
        if (not self.is_safe_audio_muted()) and eff_pvp in ("red", "black", "yellow"):
            with self.lock:
                g_tot = sum(1 for pl_d in self.players.values() if (pl_d.get("pvp_match") or {}).get("tier") == "run")
                g_key = (guild or alliance).strip().lower()
                sg_sq = bool(g_key and sum(1 for pl_g in self.players.values() if ((pl_g.get("guild") or "").strip().lower() == g_key or (pl_g.get("alliance") or "").strip().lower() == g_key)) >= 2)
                if pvp_m.get("is_danger"):
                    self.last_hostile_seen_ts = now
                once_al = self.pvp_tactics.on_player_enter(
                    eid, pvp_m, max(1, g_tot), sg_sq,
                    notify_peaceful=bool(self.cfg.get("notify_peaceful_passers", True)),
                )
            if has_real_pos and eff_pvp in ("red", "black") and pvp_m.get("is_danger"):
                self.hotspots.record_ambush(self.zone_id, px, py, name)
            if once_al:
                ch_k, v_phrase, prio_al = once_al
                w_clean = (p["weapon"] or "Player").replace("_", " ")
                tier_al = pvp_m.get("tier")
                if tier_al == "run":
                    b_col = "#DC2626"
                    b_tit = f"🔴 {'عصابة ' if sg_sq else ''}جانكر ({g_tot}) • {name} [{p['ip'] or '?'} IP] • {w_clean} ({loc_ar})"
                    b_det = f"🔴 عدد الجانكرز حولك الآن: {g_tot} — اركب حصانك واهرب عكس اتجاههم!"
                    b_fl = True
                elif tier_al == "counter":
                    b_col = "#CA8A04"
                    b_tit = f"🟡 لاعب بكاونتر ({pvp_m.get('short','Counter')}) • {name} [{p['ip'] or '?'} IP] • {w_clean} ({loc_ar})"
                    b_det = f"🟡 معاه {pvp_m.get('short','Counter')} ضد سلاحك — خليك حذر واستناه يضربه!"
                    b_fl = False
                elif tier_al == "gatherer":
                    b_col = "#0284C7"
                    b_tit = f"⛏️ جازرينج معدي (مش جانكر) • {name} [{p['ip'] or '?'} IP] ({loc_ar})"
                    b_det = "🔵 لابس لبس تجميع وراكب ماونت — أمان ومش خطر عليك!"
                    b_fl = False
                else:
                    b_col = "#334155"
                    b_tit = f"🐎 لاعب معدي عادي (مش جانكر) • {name} [{p['ip'] or '?'} IP] • {w_clean} ({loc_ar})"
                    b_det = "⚪ راكب ومعدي عادي بدون لبس جانك — خليك منتبه بس بدون قلق!"
                    b_fl = False
                self.trigger_banner(
                    b_tit, b_col, 860 if tier_al == "run" else (720 if tier_al == "counter" else 0),
                    detail=b_det, voice_phrase=v_phrase, priority=prio_al,
                    chime_kind=ch_k, voice_cat=f"pl_{eid}", flash=b_fl,
                )
        elif p["verdict"] == "gatherer" and eff_pvp in ("red", "black") and self.cfg.get("calm_gatherer_callout", False) and not self.cfg.get("clean_millions_mode", True):
            self.trigger_banner(
                f"⛏️ جازرر مسالم {loc_ar}: {name} — أمان متقلقش",
                "#0284C7", 0,
                detail="لابس لبس تجميع (Gatherer) — مش جانكر!",
                flash=False,
                voice_phrase="Gatherer nearby, safe",
                priority="normal", voice_cat="gatherer"
            )
        elif p["verdict"] == "prey" and eff_pvp in ("red", "black"):
            self.trigger_banner(
                f"🎯 صيدة سولوا {loc_ar}: {name} (IP {p['ip']})",
                "#059669", 520, flash=False, priority="normal", chime_kind="info", voice_cat="prey"
            )

    def get_effective_pvp(self) -> str:
        ov = str(self.cfg.get("zone_mode_override") or "auto").lower()
        if ov in ("safe", "yellow", "red", "black"):
            return ov
        # v58.0 SAFE-FIRST: Before crossing a gate, default to "safe" so opening mid-city NEVER spams alerts!
        return self.zone_pvp if self.zone_pvp in ("safe", "yellow", "red", "black") else "safe"

    def reclassify_all_players(self):
        with self.lock:
            for pl in self.players.values():
                self._classify_player(pl)
        self.players_changed.emit()

    def _classify_player(self, p: dict):
        bl = [x.strip().lower() for x in self.cfg.get("kos_blacklist", "").split(",") if x.strip()]
        allies = [x.strip().lower() for x in str(self.cfg.get("ally_whitelist", "") or "").split(",") if x.strip()]
        n_low = p.get("name", "").lower()
        g_low = p.get("guild", "").lower()
        a_low = p.get("alliance", "").lower()
        if allies and (n_low in allies or (g_low and g_low in allies) or (a_low and a_low in allies)):
            p["verdict"] = "ally"
            return

        equip = p.get("equip") or []
        names, ips, build_slots = [], [], []
        show_slot_order = (0, 1, 2, 3, 4, 7)
        for idx, item_id in enumerate(equip):
            if not item_id or item_id <= 0:
                continue
            nm, ip = self.db.get_item_info(int(item_id))
            if nm:
                u_nm = nm.upper()
                names.append(u_nm)
                clean_short = re.sub(r"^T\d_", "", u_nm)
                clean_short = re.sub(r"^(MAIN|2H|OFF|HEAD|ARMOR|SHOES|CAPE|CAPEITEM|MOUNT)_", "", clean_short)
                clean_short = clean_short.replace("_SET1", "").replace("_SET2", "").replace("_SET3", "").replace("_", " ").title().strip()[:14]
                if idx == 0:
                    p["weapon"] = clean_short or nm.split("_")[-1]
                if idx in show_slot_order:
                    build_slots.append((idx, u_nm, clean_short))
            elif self.cfg.get("auto_learn_unknowns", True):
                self.evo.learn_unknown_item(int(item_id), idx)
            if idx <= 4 and ip > 0:
                ips.append(ip)
        p["build_slots"] = build_slots

        avg_ip = int(sum(ips) / len(ips)) if ips else 0
        p["ip"] = avg_ip
        z_role, z_bscore = classify_zvz_role(names, avg_ip)
        p["zvz_role"] = z_role
        p["zvz_bomb_score"] = z_bscore
        joined = " ".join(names)
        p["gear_joined"] = joined
        eff_pvp = self.get_effective_pvp()
        # v57.0 Compute Weapon Counter Matchup (`🟢 FIGHT` / `🟡 COUNTER` / `🔴 RUN`)!
        _w_pref = str(self.cfg.get("weapon_profile") or "auto").lower()
        _my_wep = infer_weapon_family(self.self_weapon_name) if _w_pref == "auto" else _w_pref
        _my_ip = int(self.self_own_ip) if getattr(self, "self_own_ip", 0) >= 400 else int(self.cfg.get("my_ip", 1150))
        _gk_p = (p.get("guild") or p.get("alliance") or "").strip().lower()
        _sg_cnt = sum(1 for x in self.players.values() if _gk_p and ((x.get("guild") or "").strip().lower() == _gk_p or (x.get("alliance") or "").strip().lower() == _gk_p)) if _gk_p else 1
        _comb_cnt = max(1, sum(1 for x in self.players.values() if x.get("verdict") not in ("ally", "gatherer")))
        p["gear_silver"] = estimate_gear_silver_fast(names, avg_ip)
        _pm_v59 = evaluate_pvp_counter(
            joined, avg_ip, _my_wep, _my_ip, _comb_cnt, _sg_cnt, eff_pvp,
            is_ally=False, is_pk_flagged=(p.get("faction") == 255), mounted=(not bool(p.get("confirmed_dismount", False))),
        )
        p["pvp_match"] = _pm_v59
        # v59.0 SMART VERDICT SYNC: Gatherers & Mounted Passersby stay calm (NEVER false-alarm red ganker!)
        if eff_pvp == "black":
            if _pm_v59["tier"] == "run":
                p["verdict"] = "ganker"
            elif _pm_v59["tier"] == "gatherer":
                p["verdict"] = "gatherer"
            elif _pm_v59["tier"] == "fight":
                p["verdict"] = "prey"
            elif _pm_v59["tier"] == "passerby":
                p["verdict"] = "neutral"
            elif _pm_v59["tier"] == "counter":
                p["verdict"] = "scout"
            return
        is_pk_flagged = (p.get("faction") == 255)

        # Count exact gathering gear pieces (Armor/Cap/Shoes/Backpack/Ox/Boar/Tool)
        gath_hits = sum(1 for nm in names if any(k in nm for k in GATHERER_KEYWORDS))
        is_gatherer = gath_hits >= 1
        is_dedicated_gatherer = gath_hits >= 2 or any(k in joined for k in ("HARVESTER", "SKINNER", "QUARRIER", "LUMBERJACK", "MINER", "FISHERMAN", "MOUNT_OX", "BACKPACK_GATHERER"))

        # TRUE ALBION ZONE RULES (Zero False Alarms + True Gatherer vs Ganker Separation):
        # 1. Safe Zone (Blue / City / Island): ZERO PvP POSSIBLE!
        if eff_pvp == "safe":
            p["verdict"] = "gatherer" if is_gatherer else "neutral"
            return

        # 2. Yellow Zone (Non-Lethal): ONLY explicitly PK-flagged (faction==255) players are hostile!
        if eff_pvp == "yellow":
            if is_pk_flagged:
                p["verdict"] = "ganker"
            elif is_gatherer:
                p["verdict"] = "gatherer"
            else:
                p["verdict"] = "neutral"
            return

        # 3. Red Zone (Lethal Royal): Only PK-flagged (faction==255) or KOS players are gankers!
        if eff_pvp == "red":
            if is_pk_flagged or (bl and n_low in bl):
                p["verdict"] = "ganker"
            elif is_gatherer:
                p["verdict"] = "gatherer"
            else:
                p["verdict"] = "neutral"
            return

        # 4. v52.0 BLACK ZONE / LETHAL MISTS / ROADS SOVEREIGN CLASSIFICATION:
        bz_zt = bool(self.cfg.get("bz_zero_trust", True))
        is_naked_scout = (avg_ip == 0 or avg_ip < 880) and (not is_dedicated_gatherer)
        is_kb_hot = (n_low in self.bz_intel.kb_hot_killers) or (g_low and g_low in self.bz_intel.kb_hot_guilds)
        if (bl and n_low in bl) or is_kb_hot:
            p["verdict"] = "ganker"
        elif any(k in joined for k in GANKER_KEYWORDS) or is_pk_flagged or (not p.get("mounted", True)):
            p["verdict"] = "ganker"
        elif is_naked_scout:
            p["verdict"] = "scout" if bz_zt else "neutral"
        elif is_dedicated_gatherer:
            p["verdict"] = "gatherer"
        elif bz_zt:
            p["verdict"] = "ganker"
        elif is_gatherer:
            p["verdict"] = "gatherer"
        elif any(k in joined for k in PREY_KEYWORDS) or (0 < avg_ip <= self.cfg.get("my_ip", 1150) - 120):
            p["verdict"] = "prey"
        else:
            p["verdict"] = "ganker" if avg_ip >= 1100 else "neutral"

    def compute_escape_route(
        self, lp_x: float, lp_y: float, players_snap: list, mists_snap: list,
        ghosts_snap: list | None = None, zergs_snap: list | None = None,
        navigator=None, native_exits: list | None = None,
        burned_gate_idxs: set[int] | None = None,
    ) -> list[tuple[float, float]]:
        """v52.0 BLACK ZONE MULTI-THREAT PINCH-PROOF ESCAPE SOLVER:
        Combines live gankers, scouts, predicted Invis Ghosts, and Zerg blobs -> scores 12 walkable
        escape corridors (360°) with bonus alignment toward safe Zone Exits / Mists Portals!"""
        now_e = time.time()
        threats: list[tuple[float, float, float]] = []
        for pl in players_snap:
            v = pl.get("verdict")
            if v in ("ganker", "scout") and pl.get("has_pos", False):
                w_m = 1.6 if (not pl.get("mounted", True)) else (1.2 if v == "ganker" else 0.9)
                threats.append((float(pl["x"]), float(pl["y"]), w_m))
        for gh in (ghosts_snap or []):
            if gh.get("until", 0.0) > now_e:
                el = max(0.0, min(6.0, now_e - float(gh.get("ts", now_e))))
                threats.append((float(gh["x"]) + float(gh.get("vx", 0.0)) * el, float(gh["y"]) + float(gh.get("vy", 0.0)) * el, 1.8))
        for zg in (zergs_snap or []):
            if (now_e - float(zg.get("ts", 0.0))) <= 12.0 and math.hypot(float(zg["x"]) - lp_x, float(zg["y"]) - lp_y) <= 85.0:
                threats.append((float(zg["x"]), float(zg["y"]), 2.2))

        if not threats:
            return []

        rx, ry = 0.0, 0.0
        for gx, gy, wm in threats:
            dx, dy = lp_x - gx, lp_y - gy
            d = max(4.0, math.hypot(dx, dy))
            w = wm / (d * d)
            rx += (dx / d) * w
            ry += (dy / d) * w
        mag = math.hypot(rx, ry)
        rx, ry = (rx / mag, ry / mag) if mag > 1e-6 else (0.707, 0.707)

        safe_goals = [(float(m["x"]), float(m["y"]), 1.0) for m in (mists_snap or [])]
        b_idxs = burned_gate_idxs or set()
        for ex_i, ex in enumerate(native_exits or []):
            if ex_i in b_idxs:
                continue
            if ex.get("x") is not None and ex.get("y") is not None:
                safe_goals.append((float(ex["x"]), float(ex["y"]), 1.15))

        best_goal, best_gsc = None, -9999.0
        for gx_s, gy_s, bonus_m in safe_goals:
            mdx, mdy = gx_s - lp_x, gy_s - lp_y
            md = max(1.0, math.hypot(mdx, mdy))
            align = (mdx / md) * rx + (mdy / md) * ry
            if align > 0.30 and md < 160.0:
                sc = (align * 110.0 - md * 0.32) * bonus_m
                if sc > best_gsc:
                    best_gsc, best_goal = sc, (gx_s, gy_s)
        if best_goal:
            mx, my = best_goal
            return [(lp_x + (mx - lp_x) * (i / 4.0), lp_y + (my - lp_y) * (i / 4.0)) for i in range(1, 5)]

        best_dir = (rx, ry)
        best_dir_sc = -1e9
        for deg in range(0, 360, 30):
            rad_a = math.radians(deg)
            ux_d, uy_d = math.cos(rad_a), math.sin(rad_a)
            cand_x, cand_y = lp_x + ux_d * 34.0, lp_y + uy_d * 34.0
            walk_pen = 0.0
            if navigator is not None and getattr(navigator, "loaded", False):
                if not navigator.is_world_walkable(cand_x, cand_y):
                    walk_pen -= 140.0
                elif not navigator.has_direct_walkable_line((lp_x, lp_y), (cand_x, cand_y)):
                    walk_pen -= 55.0
            min_thr_d = min(math.hypot(cand_x - tx_t, cand_y - ty_t) for tx_t, ty_t, _ in threats)
            align_sc = (ux_d * rx + uy_d * ry) * 45.0
            sc = min(70.0, min_thr_d) + align_sc + walk_pen
            if sc > best_dir_sc:
                best_dir_sc = sc
                best_dir = (ux_d, uy_d)

        ux_f, uy_f = best_dir
        return [(lp_x + ux_f * (i * 16.0), lp_y + uy_f * (i * 16.0)) for i in range(1, 5)]

    def compute_fame_clusters(self, mobs_snap: list, players_snap: list) -> tuple[dict | None, list[dict], str]:
        gankers = [pl for pl in players_snap if pl.get("verdict") == "ganker" and pl.get("has_pos", False)]
        min_fame = self.cfg.get("fame_min", 1500)
        max_hp = self.cfg.get("fame_max_hp", 14000)

        eligible, total_fame, s_count = [], 0, 0
        for m in mobs_snap:
            if m.get("cat") == "living_res":
                continue
            ef = m.get("eff_fame", m.get("fame", 0))
            if ef < min_fame:
                continue
            if m.get("grade") == "SKIP" and m.get("cat") not in ("mist_boss", "drone"):
                continue
            if any(math.hypot(m["x"] - g["x"], m["y"] - g["y"]) < 26.0 for g in gankers):
                continue
            eligible.append(m)
            total_fame += ef
            if m.get("grade") == "S":
                s_count += 1

        best_target = None
        if eligible:
            best_target = max(
                eligible,
                key=lambda m: (m.get("fame_score", 0) * 1200 + m.get("eff_fame", 0)) / max(12.0, math.hypot(m["x"] - self.lp_x, m["y"] - self.lp_y))
            )

        solo_mobs = [m for m in eligible if m.get("max_hp", 99999) <= max_hp]
        used, clusters = set(), []
        for m in solo_mobs:
            if m["id"] in used:
                continue
            grp = [o for o in solo_mobs if o["id"] not in used and math.hypot(o["x"] - m["x"], o["y"] - m["y"]) <= 18.0]
            if len(grp) >= 3:
                cx = sum(o["x"] for o in grp) / len(grp)
                cy = sum(o["y"] for o in grp) / len(grp)
                cfame = sum(o.get("eff_fame", 0) for o in grp)
                clusters.append({"x": cx, "y": cy, "count": len(grp), "fame": cfame})
                for o in grp:
                    used.add(o["id"])

        if s_count >= 2 or total_fame >= 45000:
            density = "🔥 ماب دسم — كمّل فارم!"
        elif total_fame >= 15000:
            density = "⚡ ماب متوسط — فيم كويس"
        else:
            density = "❄️ ماب ناشف — غيّر ماب أو Mist"

        return best_target, clusters, density


class InGameTacticalHud(QWidget):
    """Stream-Proof Full-Screen Transparent Click-Through Banner, Edge Flash, Bubble Shield & Mini Pill."""

    def __init__(self, state: RadarState):
        super().__init__()
        self.state = state
        self.setWindowTitle("VenDetta Game HUD")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        geo = QApplication.primaryScreen().geometry()
        hud_w, hud_h = min(780, geo.width() - 40), 156
        self.setGeometry(geo.x() + (geo.width() - hud_w) // 2, geo.y() + 2, hud_w, hud_h)
        self.hide()
        set_win32_clickthrough(int(self.winId()), True)
        set_win32_stream_proof(int(self.winId()), bool(self.state.cfg.get("stream_proof", True)))

        self._hud_was_drawn = False
        self._hud_alttab_hidden = False
        self._hud_last_fg = 0.0
        self._last_hud_sig = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick_hud)
        self.timer.start(160)

    def _tick_hud(self):
        now = time.time()
        with self.state.lock:
            has_content = bool(
                (now < self.state.active_banner_until and self.state.active_banner)
                or (self.state.bubble_until - now > 0.2)
                or self.state.mini_pill_mode
                or self.state.replay_active
            )
            auto_h = bool(self.state.cfg.get("auto_hide_on_alttab", True))
            m2_on = bool(self.state.cfg.get("monitor2_mode", False))
            demo_on = self.state.demo_mode or self.state.replay_active

        if not has_content:
            if self.isVisible():
                self.hide()
            self._hud_was_drawn = False
            return

        if auto_h and not m2_on and not demo_on and not is_albion_foreground():
            if self.isVisible():
                self.hide()
            return

        sig = (
            self.state.active_banner if now < self.state.active_banner_until else "",
            int(max(0.0, self.state.bubble_until - now) * 5.0),
            bool(self.state.mini_pill_mode),
            bool(self.state.replay_active),
            len(self.state.players) if self.state.mini_pill_mode else 0,
        )
        just_shown = False
        if not self.isVisible():
            self.show()
            set_win32_clickthrough(int(self.winId()), True)
            just_shown = True
        self._hud_was_drawn = True
        if just_shown or sig != self._last_hud_sig:
            self._last_hud_sig = sig
            self.update()

    def apply_stream_proof(self, enabled: bool):
        set_win32_stream_proof(int(self.winId()), enabled)

    def paintEvent(self, ev):
        now = time.time()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()

        with self.state.lock:
            cfg = self.state.cfg
            show_banner = cfg.get("show_top_banner", True)
            show_flash = cfg.get("show_edge_flash", True)
            banner_txt = self.state.active_banner
            banner_det = self.state.active_banner_detail
            banner_col = self.state.active_banner_color
            banner_active = bool(banner_txt) and now < self.state.active_banner_until
            flash_col = self.state.edge_flash_color
            flash_active = bool(flash_col) and now < self.state.edge_flash_until
            mini_pill = self.state.mini_pill_mode
            zname = self.state.zone_name
            lp_x, lp_y = self.state.lp_x, self.state.lp_y
            bubble_rem = max(0.0, self.state.bubble_until - now) if cfg.get("show_gate_camp_bubble", True) else 0.0
            stream_on = cfg.get("stream_proof", True)
            replay_on = self.state.replay_active
            players = list(self.state.players.values())
            mobs = list(self.state.mobs.values())

        gankers = [pl for pl in players if pl.get("verdict") == "ganker"]
        nearest_g = min((math.hypot(g["x"] - lp_x, g["y"] - lp_y) for g in gankers), default=999.0)

        # 1. Full-Screen Tactical Edge Flash
        if show_flash and (flash_active or (len(gankers) > 0 and nearest_g <= 48.0)):
            pulse = 0.5 + 0.5 * math.sin(now * 9.0)
            col = QColor("#EF4444" if (len(gankers) > 0 and nearest_g <= 48.0) else flash_col)
            col.setAlpha(int(65 + pulse * 105))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(col, 6.0))
            p.drawRect(QRectF(3, 3, w - 6, h - 6))

        # 2. Mini Threat-Pill Mode (F10)
        if mini_pill:
            _, _, density = self.state.compute_fame_clusters(mobs, players)
            ng_txt = f"{int(nearest_g)}m" if gankers else "أمان"
            sp_txt = "🛡️SP" if stream_on else ""
            pill = f"  ◆ {zname}  |  👥 {len(players)}  |  ⚠️ {len(gankers)} ({ng_txt})  |  {density}  {sp_txt}  "
            p.setFont(QFont("Segoe UI", 10, QFont.Bold))
            pw = p.fontMetrics().horizontalAdvance(pill) + 26
            rect = QRectF((w - pw) / 2, 10, pw, 28)
            p.setBrush(QColor(8, 12, 20, 230))
            p.setPen(QPen(QColor("#EF4444") if gankers else QColor("#F59E0B"), 1.6))
            p.drawRoundedRect(rect, 14, 14)
            p.setPen(QColor("#F8FAFC"))
            p.drawText(rect, Qt.AlignCenter, pill)

        # 3. Bubble Shield Countdown Pill (When entering zone)
        if bubble_rem > 0.2:
            btxt = f"🫧 درع البوابة (Bubble): {bubble_rem:.1f}s"
            p.setFont(QFont("Segoe UI", 10, QFont.Bold))
            bw = p.fontMetrics().horizontalAdvance(btxt) + 24
            by = 46 if mini_pill else 14
            brect = QRectF((w - bw) / 2, by, bw, 26)
            p.setBrush(QColor(8, 47, 73, 225))
            p.setPen(QPen(QColor("#38BDF8"), 1.6))
            p.drawRoundedRect(brect, 13, 13)
            p.setPen(QColor("#E0F2FE"))
            p.drawText(brect, Qt.AlignCenter, btxt)

        # 4. Giant In-Game Warning Banner
        if show_banner and (banner_active or replay_on):
            txt = "🎬 جاري تشغيل إعادة الصندوق الأسود (60s Black-Box Replay)..." if replay_on else banner_txt
            det = "اضغط إيقاف الإعادة من لوحة التحكم للعودة للبث الحي" if replay_on else banner_det
            col = "#0284C7" if replay_on else banner_col

            p.setFont(QFont("Segoe UI", 13, QFont.Bold))
            tw = max(460, p.fontMetrics().horizontalAdvance(txt) + 48)
            bh = 56 if det else 38
            by = 46 if bubble_rem > 0.2 else (44 if mini_pill else 10)
            rect = QRectF((w - tw) / 2, by, tw, bh)

            bg = QColor(col)
            bg.setAlpha(235)
            p.setBrush(bg)
            p.setPen(QPen(QColor("#FDE047"), 2.2))
            p.drawRoundedRect(rect, 11, 11)

            p.setPen(QColor("#FFFFFF"))
            if det:
                p.drawText(QRectF(rect.x(), rect.y() + 4, rect.width(), 28), Qt.AlignCenter, txt)
                p.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
                p.setPen(QColor("#FEF08A"))
                p.drawText(QRectF(rect.x(), rect.y() + 30, rect.width(), 22), Qt.AlignCenter, det)
            else:
                p.drawText(rect, Qt.AlignCenter, txt)

        # 5. ON-SCREEN MONITOR-1 TACTICAL SIDE PANEL (Auto-hides if Dashboard is open on same monitor!)
        dash = getattr(self, "dashboard_ref", None)
        dash_blocking = False
        if dash and dash.isVisible() and not dash.isMinimized():
            try:
                if dash.geometry().intersects(self.geometry()):
                    dash_blocking = True
            except Exception:
                pass
        # v58.2 FIX: Disabled legacy duplicate 4B ribbon inside 96px top banner (prevented covering the banner!
        # Live 85m player strip is cleanly rendered by `IncomingPlayerBuildStrip` below radar + `ScreenDirectionArrowsOverlay`).
        if False and (cfg.get("show_compact_threat_strip", True) and not cfg.get("show_ingame_side_hud", False)
                and not mini_pill and not dash_blocking and players):
            eff_pvp = self.state.get_effective_pvp()
            # In Safe Zone (Blue/City): NEVER show alarming proximity strips!
            if eff_pvp != "safe":
                tracked = [
                    pl for pl in players
                    if pl.get("verdict") == "ganker"
                    or (eff_pvp in ("red", "black"))
                ]
                if tracked:
                    ov = getattr(self, "overlay_ref", None)
                    if ov and ov.isVisible() and ov.windowOpacity() > 0.1:
                        og = ov.geometry()
                        rw = max(270, min(375, og.width()))
                        rx = max(12, min(w - rw - 12, og.center().x() - rw // 2))
                        ry = min(h - 115, og.bottom() + 4)
                        prio_ord = {"ganker": 0, "prey": 1, "neutral": 2, "gatherer": 3}
                        tracked.sort(key=lambda x: (prio_ord.get(x.get("verdict", "neutral"), 2), -x.get("ip", 0)))
                        shown = tracked[:3]
                        has_g = any(pl.get("verdict") == "ganker" for pl in shown)
                        only_gath = all(pl.get("verdict") == "gatherer" for pl in shown)
                        rh = 20 + len(shown) * 19
                        rrect = QRectF(rx, ry, rw, rh)
                        if has_g:
                            p.setBrush(QColor(38, 10, 14, 238))
                            p.setPen(QPen(QColor("#EF4444"), 1.7))
                            hdr_col = QColor("#FCA5A5")
                            hdr = f"🚨 خطر جانكر في مدى 85m ({len(tracked)} لاعب)"
                        elif only_gath:
                            p.setBrush(QColor(8, 24, 34, 224))
                            p.setPen(QPen(QColor("#38BDF8"), 1.3))
                            hdr_col = QColor("#7DD3FC")
                            hdr = f"⛏️ جازرر مسالم حولك — أمان ({len(tracked)})"
                        else:
                            p.setBrush(QColor(14, 18, 28, 226))
                            p.setPen(QPen(QColor("#F59E0B"), 1.4))
                            hdr_col = QColor("#FDE047")
                            hdr = f"👥 حولك في مدى 85m ({len(tracked)} لاعب)"
                        p.drawRoundedRect(rrect, 8, 8)
                        p.setFont(QFont("Segoe UI", 8.2, QFont.Bold))
                        p.setPen(hdr_col)
                        p.drawText(QRectF(rx + 8, ry + 2, rw - 16, 16), Qt.AlignRight | Qt.AlignVCenter, hdr)
                        ty = ry + 19
                        p.setFont(QFont("Segoe UI", 8.0, QFont.Bold))
                        for pl in shown:
                            v = pl.get("verdict", "neutral")
                            if v == "ganker":
                                ic, col_t = "🚨", QColor("#FCA5A5")
                            elif v == "gatherer":
                                ic, col_t = "⛏️", QColor("#7DD3FC")
                            elif v == "prey":
                                ic, col_t = "🎯", QColor("#86EFAC")
                            else:
                                ic, col_t = "👤", QColor("#F8FAFC")
                            w_nm = pl.get("weapon") or ("تجميع" if v == "gatherer" else "PvP")
                            ip_v = pl.get("ip") or "?"
                            mr = float(pl.get("move_rate", 5.5))
                            if pl.get("dismount_until", 0.0) > now:
                                state_s = f"🦶نزل {pl['dismount_until']-now:.1f}s"
                            elif pl.get("mount_start_until", 0.0) > now:
                                state_s = "🐎يركب"
                            elif pl.get("juicy_loot"):
                                state_s = "💰تقيل"
                            elif (not pl.get("mounted") and mr > 7.2):
                                state_s = "⚡يجري"
                            else:
                                state_s = "🐎راكب" if pl.get("mounted") else "🦶نازل"
                            cds = [f"{k}:{int(te - now)}s" for k, te in (pl.get("cooldowns") or {}).items() if te > now]
                            cd_s = f" {' '.join(cds[:1])}" if cds else ""
                            p.setPen(col_t)
                            p.drawText(QRectF(rx + 8, ty, rw - 16, 17), Qt.AlignRight | Qt.AlignVCenter,
                                       f"{ic} {pl['name'][:11]} [{ip_v}] {w_nm[:9]} {state_s}{cd_s}")
                            ty += 19

        if cfg.get("show_ingame_side_hud", True) and not mini_pill and not dash_blocking:
            panel_w = 278
            # Anchor cleanly to the LEFT of the radar overlay (or top-right if overlay not attached yet)
            ov = getattr(self, "overlay_ref", None)
            if ov and ov.isVisible():
                og = ov.geometry()
                px = max(12, og.left() - panel_w - 10)
                py = max(12, og.top() + 8)
            else:
                px = w - panel_w - 18
                py = 80

            # Card A: Live Trip Profit & Best Resource / Fame Target (Always clear on Monitor 1!)
            lsum = self.state.ledger.get_summary()
            trip_s = lsum["trip_total_silver"]
            bag_s = lsum["bag_value"]
            trip_f = lsum["trip_fame"]
            fmtk = lambda v: f"{v/1000:.1f}K" if v >= 1000 else str(v)

            card_h = 62
            t_pal = THEMES.get(cfg.get("color_theme", "vendetta_crimson"), THEMES["vendetta_crimson"])
            crect = QRectF(px, py, panel_w, card_h)
            p.setBrush(QColor(*t_pal["hud_bg"]))
            p.setPen(QPen(QColor(t_pal["hud_border"]), 1.6))
            p.drawRoundedRect(crect, 10, 10)

            p.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
            p.setPen(QColor("#4ADE80"))
            p.drawText(QRectF(px + 10, py + 5, panel_w - 20, 18), Qt.AlignRight | Qt.AlignVCenter,
                       f"💰 مكسب الطلعة: +{fmtk(trip_s)} Silver")
            p.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
            p.setPen(QColor("#F5D58B"))
            p.drawText(QRectF(px + 10, py + 24, panel_w - 20, 16), Qt.AlignRight | Qt.AlignVCenter,
                       f"🎒 شنطتك: {fmtk(bag_s)}   |   ⚡ فيم: +{fmtk(trip_f)}")

            # Show #1 Zone-Wide Top Resource right on Monitor 1!
            top_res_txt = getattr(self.state, "hud_top_resource_line", "")
            p.setFont(QFont("Segoe UI", 8.2, QFont.Bold))
            p.setPen(QColor("#E8DEC8"))
            p.drawText(QRectF(px + 10, py + 42, panel_w - 20, 16), Qt.AlignRight | Qt.AlignVCenter,
                       top_res_txt or "💎 مسح الموارد النشط (نطاق 85m كامل)")

            # Card B: Live Detected Players in 85m Sphere (Even when Albion encrypts X/Y!)
            if players:
                py2 = py + card_h + 7
                shown = sorted(players, key=lambda x: (x.get("verdict") != "ganker", not x.get("juicy_loot", False), -x.get("ip", 0)))[:5]
                ph2 = 24 + len(shown) * 22
                prect = QRectF(px, py2, panel_w, ph2)
                has_g = any(pl.get("verdict") == "ganker" for pl in shown)
                p.setBrush(QColor(28, 12, 14, 236) if has_g else QColor(*t_pal["hud_bg"]))
                p.setPen(QPen(QColor("#EF4444") if has_g else QColor(t_pal["hud_border"]), 1.6))
                p.drawRoundedRect(prect, 9, 9)

                p.setFont(QFont("Segoe UI", 8.8, QFont.Bold))
                p.setPen(QColor("#FCA5A5") if has_g else QColor("#F5D58B"))
                p.drawText(QRectF(px + 10, py2 + 4, panel_w - 20, 18), Qt.AlignRight | Qt.AlignVCenter,
                           f"👥 حولك في نطاق 85m ({len(players)} لاعب)")

                row_y = py2 + 23
                p.setFont(QFont("Segoe UI", 8.3, QFont.Bold))
                for pl in shown:
                    v = pl.get("verdict", "neutral")
                    tag = "⚠️" if v == "ganker" else ("💰" if pl.get("juicy_loot") else ("🎯" if v == "prey" else "👤"))
                    col_t = QColor("#FCA5A5") if v == "ganker" else (QColor("#FDE047") if pl.get("juicy_loot") else (QColor("#86EFAC") if v == "prey" else QColor("#F5EFE6")))
                    w_nm = pl.get("weapon") or "—"
                    ip_v = pl.get("ip") or "?"
                    m_ic = "🐎" if pl.get("mounted") else "🦶"
                    drem = pl.get("dismount_until", 0.0) - now
                    extra = f" ⏱{drem:.0f}s" if drem > 0 else ""
                    line = f"{tag} {pl['name'][:11]} [{ip_v}] {w_nm[:9]} {m_ic}{extra}"
                    p.setPen(col_t)
                    p.drawText(QRectF(px + 9, row_y, panel_w - 18, 19), Qt.AlignRight | Qt.AlignVCenter, line)
                    row_y += 22




class ScreenDirectionArrowsOverlay(QWidget):
    """v58.2 SMART, ULTRA-CLEAN FULL-SCREEN DIRECTIONAL ARROWS OVERLAY!
    - On-Screen Auto-Hide: Any object within `<= 24m` is already visible on your game screen -> arrow disappears automatically!
      (Exception: `👻 مختفي` Invis Ghosts stay visible even close by!)
    - Zero Clutter Cap: MAX 4 arrows during danger (Danger + 1 Green Escape ONLY), MAX 3 arrows when safe (Top Treasures!).
    - Real Black Zone Support:
        * Unencrypted entities (T7-T8 / .2-.4 Resources, Aspect Hide, Abbey, Mist .2-.4, Chests, Bosses, Exits, S.A.F.E., Zergs, Invis, Unencrypted Players) -> Exact directional arrows + exact meters!
        * Encrypted 85m Players (`XorCode`, `has_pos == False`) -> Clean non-overlapping Top Alert Bar showing exact count, Counter & Dismount (NEVER fakes wrong direction!).
    - Radar-Box Avoidance: Never draws an arrow on top of the radar widget!"""

    ON_SCREEN_HIDE_M = 24.0   # <= 24m is already visible on 1920x1080 Albion camera -> hide edge arrow!

    def __init__(self, state: RadarState, overlay_ref=None):
        super().__init__()
        self.state = state
        self.overlay_ref = overlay_ref
        self.setWindowTitle("VenDetta Screen Direction Arrows")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        geo = QApplication.primaryScreen().geometry()
        self.setGeometry(geo)
        self.hide()
        set_win32_clickthrough(int(self.winId()), True)
        set_win32_stream_proof(int(self.winId()), bool(self.state.cfg.get("stream_proof", True)))

        self._items_to_draw: list[dict] = []
        self._hidden_pos_enemies: list[dict] = []
        self._last_arrow_sig = None
        self._smooth_angs: dict[str, float] = {}
        self._last_arr_tick = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick_arrows)
        self.timer.start(120)  # v59.7 Adaptive: 33ms (30 FPS smooth) when visible, 120ms idle when hidden!

    def apply_stream_proof(self, enabled: bool):
        set_win32_stream_proof(int(self.winId()), enabled)

    def _collect_markers(self) -> tuple[list[dict], list[dict]]:
        now = time.time()
        with self.state.lock:
            cfg = self.state.cfg
            if not cfg.get("show_screen_arrows", True):
                return ([], [])
            demo_on = bool(self.state.demo_mode)
            eff_pvp = self.state.get_effective_pvp()
            if (not demo_on) and (eff_pvp in ("safe", "unknown", "") or self.state.is_safe_audio_muted()):
                return ([], [])
            lp_x, lp_y = self.state.draw_x, self.state.draw_y
            ang_deg = float(cfg.get("map_angle", 135))
            flip_x = bool(cfg.get("flip_x", True))
            players = list(self.state.players.values())
            ghosts = [g for g in self.state.ghosts.values() if g.get("until", 0.0) > now]
            zergs = [z for z in self.state.zergs if (now - float(z.get("ts", 0.0))) <= 20.0]
            mists = list(self.state.mists.values())
            chests = list(self.state.chests.values())
            tracks = list(self.state.tracks.values())
            mobs = list(self.state.mobs.values())
            harvs = list(self.state.harvestables.values())
            safe_p = dict(self.state.safe_portal) if self.state.safe_portal else None
            exits = list(getattr(self.state, "zone_exits", []) or [])
            show_jacks = bool(cfg.get("show_jackpot_screen_arrows", True))

        hide_m = float(cfg.get("arrow_hide_dist_m", self.ON_SCREEN_HIDE_M))
        danger_markers: list[dict] = []
        treasure_markers: list[dict] = []
        hidden_enemies: list[dict] = []
        has_danger = False

        # 1. Players (Individual arrow ONLY if off-screen > hide_m AND coordinates known; else clean 85m bar!)
        for pl in players:
            if pl.get("verdict") == "ally":
                continue
            pm = pl.get("pvp_match") or {}
            tier = pm.get("tier") or ("run" if pl.get("verdict") in ("ganker", "scout") else "safe")
            hp_pct = int(pl.get("hp_pct", 100))
            is_low_hp = (1 <= hp_pct <= 55)
            is_danger = bool(pm.get("is_danger", pl.get("verdict") in ("ganker", "scout")))
            if not is_danger and not is_low_hp:
                # v59.0: Still show peaceful Gatherers & Passersby cleanly in the calm 85m info bar (NEVER as red arrows!)
                if (not pl.get("has_pos", False)) and tier in ("gatherer", "passerby", "fight"):
                    hidden_enemies.append({
                        "name": pl.get("name", "لاعب")[:10],
                        "tag": "جازرينج" if tier == "gatherer" else ("ضعيف" if tier == "fight" else "معدي عادي"),
                        "color": "#38BDF8" if tier == "gatherer" else ("#22C55E" if tier == "fight" else "#94A3B8"),
                        "is_danger": False,
                    })
                continue
            if is_danger:
                has_danger = True

            drem = max(0.0, float(pl.get("dismount_until", 0.0)) - now)
            short_c = str(pm.get("short") or "").replace("CTR:", "").replace("GANK/", "").replace("MULTI/", "")

            if not pl.get("has_pos", False):
                hidden_enemies.append({
                    "name": pl.get("name", "جانكر")[:10],
                    "tag": f"نزل {drem:.1f}s" if drem > 0 else (f"دم {hp_pct}%" if is_low_hp else (short_c or "جانكر")),
                    "color": "#EF4444" if tier == "run" else ("#FACC15" if tier == "counter" else "#22C55E"),
                    "is_danger": bool(is_danger),
                })
                continue

            dx, dy = float(pl.get("dx", pl["x"])) - lp_x, float(pl.get("dy", pl["y"])) - lp_y
            dist = int(math.hypot(dx, dy))
            # AUTO-HIDE once player is already visible on your game screen (<= 24m)!
            if dist <= hide_m or dist > 115:
                continue
            rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
            if is_low_hp and not is_danger:
                col, prio, lbl = "#22C55E", 2, f"🩸 دم {hp_pct}% · {dist}m"
            elif tier == "run":
                col, prio = "#EF4444", 0
                if drem > 0:
                    lbl = f"🔴 نزل {drem:.1f}s · {dist}m"
                elif "SQUAD" in short_c:
                    lbl = f"🔴 عصابة · {dist}m"
                else:
                    lbl = f"🔴 عدو · {dist}m"
            else:
                col, prio = "#FACC15", 1
                lbl = f"🟡 {short_c or 'حذر'} · {dist}m"
            danger_markers.append({
                "ang": rad_a, "color": col, "label": lbl, "prio": prio,
                "dist": dist, "pulse": (prio == 0), "size": 1.15 if prio == 0 else 1.0,
            })

        # 2. Invis Ghosts (ALWAYS shown even if <= 24m because invisible enemies are NOT visible on screen!)
        for gh in ghosts:
            has_danger = True
            dx, dy = float(gh["x"]) - lp_x, float(gh["y"]) - lp_y
            dist = int(math.hypot(dx, dy))
            rem = max(0.0, float(gh.get("until", now)) - now)
            rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
            danger_markers.append({
                "ang": rad_a, "color": "#C084FC",
                "label": f"👻 مختفي {rem:.0f}s · {dist}m",
                "prio": 0, "dist": dist, "pulse": True, "size": 1.15,
            })

        # 3. Zerg Blobs (Off-screen > hide_m)
        for zg in zergs:
            has_danger = True
            dx, dy = float(zg["x"]) - lp_x, float(zg["y"]) - lp_y
            dist = int(math.hypot(dx, dy))
            if hide_m < dist <= 135:
                rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
                danger_markers.append({
                    "ang": rad_a, "color": "#DC2626",
                    "label": f"☠️ زيرج · {dist}m",
                    "prio": 0, "dist": dist, "pulse": True, "size": 1.2,
                })

        # 4. Escape Arrow (S.A.F.E. Portal OR nearest Open Exit Gate > hide_m) ONLY when Danger is active!
        if has_danger:
            esc_xy = None
            esc_name = "اهرب"
            if safe_p:
                esc_xy = (float(safe_p["x"]), float(safe_p["y"]))
                esc_name = "اهرب SAFE"
            elif exits:
                best_ex = min(exits, key=lambda e: math.hypot(float(e["x"]) - lp_x, float(e["y"]) - lp_y))
                esc_xy = (float(best_ex["x"]), float(best_ex["y"]))
                esc_name = "بوابة خروج"
            if esc_xy:
                dx, dy = esc_xy[0] - lp_x, esc_xy[1] - lp_y
                dist = int(math.hypot(dx, dy))
                if dist > hide_m:
                    rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
                    danger_markers.append({
                        "ang": rad_a, "color": "#10B981",
                        "label": f"🛡️ {esc_name} · {dist}m",
                        "prio": 1, "dist": dist, "pulse": True, "size": 1.12,
                    })

        # 5. HIGH-VALUE OFF-SCREEN TREASURES (> 24m ONLY — hidden when danger is active to keep screen 100% clean!)
        if show_jacks and not has_danger:
            res_arrow_hide_m = min(hide_m, 14.0)
            rk_ar = {"hide": "جلد", "fiber": "فايبر", "ore": "أور", "log": "خشب", "rock": "حجر"}
            for ms in (mists if cfg.get("show_mists", True) else []):
                is_ab = bool(ms.get("abbey", False))
                en = int(ms.get("ench", 0))
                # v58.5 IMPORTANT ONLY: Abbey or Epic (.3) / Legendary (.4) Mists ONLY on screen edges!
                if not is_ab and en < 3:
                    continue
                dx, dy = float(ms["x"]) - lp_x, float(ms["y"]) - lp_y
                dist = int(math.hypot(dx, dy))
                if dist <= hide_m or dist > 120:
                    continue
                rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
                treasure_markers.append({
                    "ang": rad_a,
                    "color": "#E879F9" if is_ab else ("#FACC15" if en >= 4 else ("#A855F7" if en == 3 else "#38BDF8")),
                    "label": f"{'✨ Abbey' if is_ab else f'🌫️ Mist .{en}'} · {dist}m",
                    "prio": 0 if is_ab else (1 if en >= 3 else 3), "dist": dist, "pulse": False, "size": 0.95,
                })
            if cfg.get("show_tracks", True):
                for tr_a in tracks:
                    dx, dy = float(tr_a["x"]) - lp_x, float(tr_a["y"]) - lp_y
                    dist = int(math.hypot(dx, dy))
                    if dist <= hide_m or dist > 115:
                        continue
                    rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
                    treasure_markers.append({
                        "ang": rad_a, "dist": dist, "color": "#38BDF8",
                        "label": f"🐾 تتبع · {dist}m", "prio": 68, "urgent": False,
                    })
            for ch in (chests if cfg.get("show_chests", True) else []):
                rar = str(ch.get("rarity", "")).lower()
                if rar not in ("rare", "legendary"):
                    continue
                dx, dy = float(ch["x"]) - lp_x, float(ch["y"]) - lp_y
                dist = int(math.hypot(dx, dy))
                if dist <= hide_m or dist > 120:
                    continue
                rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
                treasure_markers.append({
                    "ang": rad_a,
                    "color": "#FACC15" if rar == "legendary" else "#C084FC",
                    "label": f"📦 {'أسطوري' if rar == 'legendary' else 'صندوق'} · {dist}m",
                    "prio": 1 if rar == "legendary" else 2, "dist": dist, "pulse": False, "size": 0.95,
                })
            # v61.4 SMART PER-RESOURCE DIRECTION ARROWS (Living Resource Mobs + Static Nodes obey your exact Matrix!)
            for m in mobs:
                cat = str(m.get("cat") or "")
                _m_en = int(m.get("ench", 0))
                _m_tr = int(m.get("tier", 4))
                _m_rk = str(m.get("res_kind") or "hide")
                is_boss_m = cat in ("mist_boss", "drone") and cfg.get("show_mobs", True)
                is_sel_lr = (
                    cat == "living_res"
                    and cfg.get("show_living_resources", True)
                    and self.state.matches_resource_filter(_m_rk, _m_tr, _m_en, for_arrow=True)
                )
                if is_boss_m or is_sel_lr:
                    dx, dy = float(m.get("dx", m["x"])) - lp_x, float(m.get("dy", m["y"])) - lp_y
                    dist = int(math.hypot(dx, dy))
                    min_d_m = hide_m if is_boss_m else res_arrow_hide_m
                    if dist <= min_d_m or dist > 110:
                        continue
                    rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
                    _lr_ar = rk_ar.get(_m_rk, "جلد")
                    lbl_m = "🐉 بوس" if cat == "mist_boss" else ("🤖 درون" if cat == "drone" else (f"🦌 {_lr_ar} {_m_tr}.{_m_en}" if _m_en > 0 else f"🦌 {_lr_ar} T{_m_tr}"))
                    _m_col = (
                        "#FACC15" if (is_boss_m or _m_en >= 4) else
                        "#C084FC" if _m_en == 3 else
                        "#38BDF8" if _m_en == 2 else
                        "#22C55E" if _m_en == 1 else "#FDE047"
                    )
                    _m_prio = 1 if is_boss_m else (1 if _m_en >= 4 else (2 if _m_en == 3 else (3 if _m_en == 2 else (4 if _m_en == 1 else (5 if _m_tr >= 7 else 6)))))
                    treasure_markers.append({
                        "ang": rad_a, "color": _m_col, "label": f"{lbl_m} · {dist}m",
                        "prio": _m_prio, "dist": dist, "pulse": False, "size": 0.92,
                    })
            for h in harvs:
                if h.get("size", 0) <= 0:
                    continue
                k_h = str(h.get("kind") or "hide")
                t_h, e_h = int(h.get("tier", 0)), int(h.get("ench", 0))
                if not self.state.matches_resource_filter(k_h, t_h, e_h, for_arrow=True):
                    continue
                dx, dy = float(h["x"]) - lp_x, float(h["y"]) - lp_y
                dist = int(math.hypot(dx, dy))
                if dist <= res_arrow_hide_m or dist > 108:
                    continue
                rad_a = compute_screen_angle_rad(dx, dy, ang_deg, flip_x)
                rcol = (
                    "#FACC15" if e_h >= 4 else
                    "#C084FC" if e_h == 3 else
                    "#38BDF8" if e_h == 2 else
                    "#22C55E" if e_h == 1 else "#FDE047"
                )
                r_lbl = f"💎 {rk_ar.get(k_h, k_h)} {t_h}.{e_h}" if e_h > 0 else f"⛏️ {rk_ar.get(k_h, k_h)} T{t_h}"
                r_prio = 1 if e_h >= 4 else (2 if e_h == 3 else (3 if e_h == 2 else (4 if e_h == 1 else (5 if t_h >= 7 else 6))))
                treasure_markers.append({
                    "ang": rad_a, "color": rcol,
                    "label": f"{r_lbl} · {dist}m",
                    "prio": r_prio, "dist": dist, "pulse": False, "size": 0.90,
                })

        if has_danger:
            danger_markers.sort(key=lambda m: (m["prio"], m["dist"]))
            chosen = danger_markers[:3]   # MAX 3 crisp arrows during danger (zero clutter!)
        else:
            treasure_markers.sort(key=lambda m: (m["prio"], m["dist"]))
            chosen = treasure_markers[:3] # MAX 3 crisp directional arrows to your highest-priority selected resources!

        # Anti-overlap angle spacing
        used_angles: list[float] = []
        for mk in chosen:
            a = mk["ang"]
            for _ in range(6):
                if not any(abs((a - ua + math.pi) % (2.0 * math.pi) - math.pi) < 0.28 for ua in used_angles):
                    break
                a += 0.30
            mk["ang"] = a
            used_angles.append(a)

        return (chosen, hidden_enemies)

    def _tick_arrows(self):
        with self.state.lock:
            auto_h = bool(self.state.cfg.get("auto_hide_on_alttab", True))
            m2_on = bool(self.state.cfg.get("monitor2_mode", False))
            demo_on = bool(self.state.demo_mode)
            en_ov = bool(self.state.cfg.get("show_screen_arrows", True))

        if not en_ov:
            if self.isVisible():
                self.hide()
            return
        if auto_h and not m2_on and not demo_on and not is_albion_foreground():
            if self.isVisible():
                self.hide()
            return

        markers, hidden_en = self._collect_markers()
        self._items_to_draw = markers
        self._hidden_pos_enemies = hidden_en

        if not markers and not hidden_en:
            if self.isVisible():
                self.hide()
            self._smooth_angs.clear()
            if self.timer.interval() != 120:
                self.timer.setInterval(120)
            return

        # v59.7 SILKY-SMOOTH 30 FPS ADAPTIVE ENGINE + EXPONENTIAL ANGLE GLIDE!
        if self.timer.interval() != 33:
            self.timer.setInterval(33)
        now_m = time.monotonic()
        dt_a = min(0.10, max(0.01, now_m - self._last_arr_tick))
        self._last_arr_tick = now_m
        a_blend = 1.0 - math.exp(-dt_a * 16.0)
        new_sm: dict[str, float] = {}
        for idx_m, mk in enumerate(markers):
            k_m = f"{mk['color']}_{mk['label'].split('·')[0].strip()}_{idx_m}"
            tgt_a = float(mk["ang"])
            if k_m in self._smooth_angs:
                prev_a = self._smooth_angs[k_m]
                diff_a = (tgt_a - prev_a + math.pi) % (2.0 * math.pi) - math.pi
                sm_a = prev_a + diff_a * a_blend
            else:
                sm_a = tgt_a
            mk["ang"] = sm_a
            new_sm[k_m] = sm_a
        self._smooth_angs = new_sm

        sig = (
            tuple((round(m["ang"], 3), m["label"], m["color"]) for m in markers),
            tuple((h["name"], h["tag"], h["color"]) for h in hidden_en),
        )
        geo = QApplication.primaryScreen().geometry()
        geom_changed = (self.geometry() != geo)
        if geom_changed:
            self.setGeometry(geo)
        just_shown = False
        if not self.isVisible():
            self.show()
            set_win32_clickthrough(int(self.winId()), True)
            set_win32_stream_proof(int(self.winId()), bool(self.state.cfg.get("stream_proof", True)))
            just_shown = True
        if just_shown or geom_changed or sig != self._last_arrow_sig:
            self._last_arrow_sig = sig
            self.update()

    def paintEvent(self, ev):
        if not self._items_to_draw and not self._hidden_pos_enemies:
            return
        now = time.time()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        rx, ry = w * 0.41, h * 0.37

        ov_rect = None
        if self.overlay_ref and self.overlay_ref.isVisible():
            try:
                ov_rect = self.overlay_ref.geometry().adjusted(-24, -24, 24, 24)
            except Exception:
                ov_rect = None

        for mk in self._items_to_draw:
            ang = mk["ang"]
            col = QColor(mk["color"])
            sc = float(mk.get("size", 1.0))
            # v58.3 Zero-FPS-Drop: solid vivid alpha avoids continuous full-screen DWM software repaints!

            ax = max(96.0, min(w - 96.0, cx + math.cos(ang) * rx))
            ay = max(116.0, min(h - 92.0, cy + math.sin(ang) * ry))

            # Keep arrow cleanly outside the radar box so they NEVER overlap!
            if ov_rect is not None and ov_rect.contains(int(ax), int(ay)):
                if abs(ax - ov_rect.left()) < abs(ax - ov_rect.right()):
                    ax = max(96.0, float(ov_rect.left() - 26))
                else:
                    ay = min(float(h - 92), float(ov_rect.bottom() + 34))

            p.save()
            p.translate(ax, ay)
            p.rotate(math.degrees(ang) + 90.0)
            glow = QColor(mk["color"])
            glow.setAlpha(70)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(0, 0), 20.0 * sc, 20.0 * sc)
            tri = QPolygonF([
                QPointF(0.0, -15.5 * sc),
                QPointF(12.0 * sc, 9.0 * sc),
                QPointF(0.0, 3.8 * sc),
                QPointF(-12.0 * sc, 9.0 * sc),
            ])
            p.setBrush(col)
            p.setPen(QPen(QColor("#0B0E14"), 2.0))
            p.drawPolygon(tri)
            p.restore()

            # Clean simple badge tucked inward from chevron
            lx = ax - math.cos(ang) * 42.0
            ly = ay - math.sin(ang) * 32.0
            p.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
            txt = mk["label"]
            tw = p.fontMetrics().horizontalAdvance(txt) + 18
            th = 24.0
            lx = max(tw / 2.0 + 12.0, min(w - tw / 2.0 - 12.0, lx))
            ly = max(112.0, min(h - 86.0, ly))
            rect = QRectF(lx - tw / 2.0, ly - th / 2.0, tw, th)
            p.setBrush(QColor(10, 14, 22, 236))
            p.setPen(QPen(QColor(mk["color"]), 1.7))
            p.drawRoundedRect(rect, 7, 7)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(rect, Qt.AlignCenter, txt)

        # Clean Non-Overlapping Top Bar for real 2026 Black Zone XOR-encrypted 85m players (Gankers vs Calm Gatherer/Passerby!)
        if self._hidden_pos_enemies:
            d_list = [he for he in self._hidden_pos_enemies if he.get("is_danger")]
            p_list = [he for he in self._hidden_pos_enemies if not he.get("is_danger")]
            if d_list:
                bits = [f"{he['name']} ({he['tag']})" for he in d_list[:3]]
                strip_txt = f"🔴 {len(d_list)} {'جانكر' if len(d_list) == 1 else 'جانكرز'} في 85m:  " + "  •  ".join(bits)
                bg_c, bd_c, tx_c = QColor(34, 12, 16, 240), QColor("#EF4444"), QColor("#FEF08A")
            else:
                bits = [f"{he['name']} ({he['tag']})" for he in p_list[:3]]
                strip_txt = f"⛏️ {len(p_list)} معدي في 85m (مش جانكر):  " + "  •  ".join(bits)
                bg_c, bd_c, tx_c = QColor(12, 24, 36, 232), QColor("#38BDF8"), QColor("#E0F2FE")
            p.setFont(QFont("Segoe UI", 10.0, QFont.Bold))
            sw = min(w - 100, p.fontMetrics().horizontalAdvance(strip_txt) + 32)
            _b_act = bool(self.state.active_banner and now < self.state.active_banner_until)
            _s_top = 114.0 if _b_act else 16.0
            srect = QRectF((w - sw) / 2.0, _s_top, sw, 28.0)
            p.setBrush(bg_c)
            p.setPen(QPen(bd_c, 1.8))
            p.drawRoundedRect(srect, 8, 8)
            p.setPen(tx_c)
            p.drawText(srect, Qt.AlignCenter, strip_txt)

class IncomingPlayerBuildStrip(QWidget):
    """v30.0 Zero-Clutter Smart On-Screen Threat Pill / Single-Threat Card (Docked right below Radar!).
    - Stays 100% hidden (0% CPU/GPU) when safe or clear.
    - When `builds_on_monitor2_only` is ON (default for 2-monitor play) OR when a crowd (3+ players) passes by:
      automatically collapses into ONE ultra-slim 28px pill so Screen 1 NEVER gets cluttered,
      while Screen 2 (Dashboard) displays EVERY passing player's full 6-slot visual build!"""

    def __init__(self, state: RadarState, overlay_ref=None):
        super().__init__()
        self.state = state
        self.overlay_ref = overlay_ref
        self.setWindowTitle("VenDetta Threat Pill")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.hide()
        set_win32_clickthrough(int(self.winId()), True)
        set_win32_stream_proof(int(self.winId()), bool(self.state.cfg.get("stream_proof", True)))

        self._last_strip_sig = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_strip)
        self.timer.start(150)

    def apply_stream_proof(self, enabled: bool):
        set_win32_stream_proof(int(self.winId()), enabled)

    def instant_refresh(self):
        self.refresh_strip(force=True)

    def _get_tracked_players(self) -> tuple[list[dict], bool, str]:
        with self.state.lock:
            cfg = self.state.cfg
            if not cfg.get("detect_players", True) or not cfg.get("show_compact_threat_strip", True):
                return ([], True, "safe")
            if self.state.mini_pill_mode or self.state.replay_active:
                return ([], True, "safe")
            eff_pvp = self.state.get_effective_pvp()
            m2_only = bool(cfg.get("builds_on_monitor2_only", True))
            if eff_pvp == "safe" and not self.state.demo_mode:
                return ([], m2_only, eff_pvp)
            pls = list(self.state.players.values())
        if not pls:
            return ([], m2_only, eff_pvp)
        # In Yellow zone with Monitor-2 mode ON, only alert on Screen 1 if someone is PK-flagged (ganker) or crowd >= 3!
        tracked = [
            pl for pl in pls
            if pl.get("verdict") == "ganker"
            or pl.get("juicy_loot")
            or eff_pvp in ("red", "black")
            or (not m2_only)
        ]
        if not tracked:
            return ([], m2_only, eff_pvp)
        prio = {"ganker": 0, "prey": 1, "neutral": 2, "gatherer": 3}
        tracked.sort(key=lambda x: (prio.get(x.get("verdict", "neutral"), 2), not bool(x.get("juicy_loot")), -int(x.get("ip") or 0)))
        return (tracked, m2_only, eff_pvp)

    def refresh_strip(self, force: bool = False):
        tracked, m2_only, eff_pvp = self._get_tracked_players()
        if not tracked:
            if self.isVisible():
                self.hide()
            return

        with self.state.lock:
            auto_h = bool(self.state.cfg.get("auto_hide_on_alttab", True))
            m2_rad = bool(self.state.cfg.get("monitor2_mode", False))
            demo_on = self.state.demo_mode
        if auto_h and not m2_rad and not demo_on and not is_albion_foreground():
            if self.isVisible():
                self.hide()
            return

        ov = self.overlay_ref
        if not ov or not ov.isVisible() or ov.windowOpacity() < 0.1:
            if self.isVisible():
                self.hide()
            return

        # Smart Anti-Clutter Collapse:
        # - If Monitor-2 Builds Only is ON OR Crowd (>= 3 players) -> 1 ultra-slim 30px Pill!
        # - Otherwise (1-monitor mode with 1-2 players) -> 1 compact #1 Threat Build Card (76px)!
        compact_pill = m2_only or (len(tracked) >= 3)
        og = ov.geometry()
        scr = (ov.screen() or QApplication.primaryScreen()).availableGeometry()
        rw = max(290, min(385, og.width()))
        rh = 30 if compact_pill else 78
        rx = max(scr.x() + 6, min(scr.right() - rw - 6, og.center().x() - rw // 2))
        ry = og.bottom() + 4
        if ry + rh > scr.bottom() - 6:
            ry = max(scr.y() + 6, og.top() - rh - 4)

        geo_new = QRect(rx, ry, rw, rh)
        geo_ch = (self.geometry() != geo_new)
        if geo_ch:
            self.setGeometry(geo_new)
        just_sh = False
        if not self.isVisible():
            self.show()
            set_win32_clickthrough(int(self.winId()), True)
            just_sh = True
        t_sig = (
            len(tracked), compact_pill, eff_pvp,
            tuple((x.get("name"), x.get("verdict"), x.get("ip"), x.get("mounted"), int(max(0.0, x.get("dismount_until", 0.0) - time.time()) * 2)) for x in tracked[:3]),
        )
        if force or just_sh or geo_ch or t_sig != self._last_strip_sig:
            self._last_strip_sig = t_sig
            self.update()

    def paintEvent(self, ev):
        tracked, m2_only, eff_pvp = self._get_tracked_players()
        if not tracked:
            return
        now = time.time()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)  # Required for smooth non-shaking rotated isometric map!
        w, h = self.width(), self.height()

        with self.state.lock:
            my_ip = int(self.state.self_own_ip or self.state.cfg.get("my_ip", 0) or 0)
            lp_x, lp_y = self.state.draw_x, self.state.draw_y
            ang = float(self.state.cfg.get("map_angle", 135))
            flp = bool(self.state.cfg.get("flip_x", True))

        hostiles = sum(1 for pl in tracked if pl.get("verdict") != "gatherer")
        top = tracked[0]
        verd = SelfEvolvingAIBrain.evaluate_player_threat(top, my_ip, hostiles, eff_pvp)
        compact_pill = m2_only or (len(tracked) >= 3)

        if compact_pill:
            # v59.0 SMART CLEAR 1-LINE PILL: Exact Ganker Count vs Calm Gatherer / Passerby (Zero false panic!)
            g_pls = [x for x in tracked if (x.get("pvp_match") or {}).get("tier") == "run"]
            c_pls = [x for x in tracked if (x.get("pvp_match") or {}).get("tier") == "counter"]
            top_pm = top.get("pvp_match") or {}
            ip_s = f"[{top.get('ip') or '?'}]"
            w_s = (top.get("weapon") or "")[:10]
            if g_pls:
                bd_col, bg_col = QColor("#EF4444"), QColor(36, 9, 14, 240)
                t_g = g_pls[0]
                txt = f"🔴 {len(g_pls)} {'جانكر' if len(g_pls)==1 else 'جانكرز'} • {t_g.get('name','?')[:9]} [{t_g.get('ip') or '?'}] {(t_g.get('weapon') or '')[:10]}"
            elif c_pls:
                bd_col, bg_col = QColor("#FACC15"), QColor(30, 24, 10, 236)
                t_c = c_pls[0]
                txt = f"🟡 كاونتر ({(t_c.get('pvp_match') or {}).get('short','')}) • {t_c.get('name','?')[:9]} [{t_c.get('ip') or '?'}]"
            elif top_pm.get("tier") == "gatherer":
                bd_col, bg_col = QColor("#38BDF8"), QColor(10, 22, 34, 232)
                txt = f"⛏️ جازرينج معدي ({len(tracked)}) • {top.get('name','?')[:10]} {ip_s} (مش جانكر)"
            elif top_pm.get("tier") == "fight":
                bd_col, bg_col = QColor("#22C55E"), QColor(10, 26, 16, 232)
                txt = f"🟢 لاعب ضعيف • {top.get('name','?')[:10]} {ip_s} {w_s} (تقدر تقتله)"
            else:
                bd_col, bg_col = QColor("#94A3B8"), QColor(14, 18, 28, 232)
                txt = f"🐎 معدي عادي ({len(tracked)}) • {top.get('name','?')[:10]} {ip_s} (مش جانكر)"
            p.setBrush(bg_col)
            p.setPen(QPen(bd_col, 1.7))
            p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)
            p.setFont(QFont("Segoe UI", 8.2, QFont.Bold))
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(8, 2, w - 16, h - 4), Qt.AlignCenter, txt)
            return

        # 1-Monitor Mode: Single Ultra-Clean #1 Threat Card (6 visual gear icons + Billion-IQ verdict)
        bd_col = QColor(verd["color"])
        p.setBrush(QColor(22, 10, 14, 238) if verd["risk"] >= 70 else QColor(12, 16, 26, 236))
        p.setPen(QPen(bd_col, 1.8))
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 9, 9)

        ip_v = int(top.get("ip") or 0)
        ip_s = f"{ip_v} ({'+' if ip_v >= my_ip else ''}{ip_v - my_ip})" if (ip_v > 0 and my_ip > 150) else (f"{ip_v} IP" if ip_v > 0 else "? IP")
        st_s = f"⏱نزل {top['dismount_until']-now:.1f}s!" if top.get("dismount_until", 0.0) > now else ("🐎راكب" if top.get("mounted") else "🦶نازل")
        loc_s = f"{int(math.hypot(top['x']-lp_x, top['y']-lp_y))}m {compute_direction_label(top['x']-lp_x, top['y']-lp_y, ang, flp)}" if top.get("has_pos") else "85m"
        p.setFont(QFont("Segoe UI", 8.2, QFont.Bold))
        p.setPen(bd_col)
        p.drawText(QRectF(10, 4, w - 20, 17), Qt.AlignLeft | Qt.AlignVCenter, f"{verd['action']} • {top.get('name', '?')[:11]} • {ip_s}")
        p.setFont(QFont("Segoe UI", 7.6, QFont.Bold))
        p.setPen(QColor("#CBD5E1"))
        extra_s = f" (+{len(tracked)-1} آخرين)" if len(tracked) > 1 else ""
        p.drawText(QRectF(10, 21, w - 20, 15), Qt.AlignLeft | Qt.AlignVCenter, f"{st_s} • {loc_s} • {top.get('weapon') or '—'}{extra_s}")

        bslots = top.get("build_slots") or []
        ix, iy, ic_sz = 10, 40, 28
        for s_idx, uid, short_nm in bslots[:6]:
            box_r = QRectF(ix, iy, ic_sz, ic_sz)
            p.setBrush(QColor(8, 10, 16, 225))
            p.setPen(QPen(QColor("#FACC15") if s_idx == 0 else QColor(148, 163, 184, 140), 1.1))
            p.drawRoundedRect(box_r, 4, 4)
            pm = self.state.db.get_item_pixmap(uid)
            if pm:
                p.drawPixmap(QRectF(ix + 2, iy + 2, ic_sz - 4, ic_sz - 4), pm, QRectF(pm.rect()))
            else:
                p.setFont(QFont("Segoe UI", 6.5, QFont.Bold))
                p.setPen(QColor("#CBD5E1"))
                p.drawText(box_r, Qt.AlignCenter, short_nm[:3])
            ix += ic_sz + 5


class AlbionDiamondOverlay(QWidget):
    """144 FPS Stream-Proof Native GPU Albion Radar Overlay + Smart Idle FPS Throttler + Replay Renderer."""

    def __init__(self, state: RadarState, on_lock_cb=None, on_zoom_cb=None):
        super().__init__()
        self.state = state
        self.on_lock_cb = on_lock_cb
        self.on_zoom_cb = on_zoom_cb
        self._f_micro = QFont("Segoe UI", 7.1, QFont.Bold)
        self._f_pill = QFont("Segoe UI", 7.8, QFont.Bold)
        self._f_badge = QFont("Segoe UI", 8.2, QFont.Bold)
        self._auto_grab_tried_zones: set[str] = set()
        self._auto_grab_busy: bool = False
        self._n_cap_busy: bool = False
        self.locked = False
        self._drag_pos = None
        self.is_idle_eco = False

        self.setWindowTitle("VenDetta v64.0 CaerleonBM")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(200, 160)
        self._alttab_hidden = False
        self._last_fg_check = 0.0

        scr = QApplication.primaryScreen().geometry()
        sw, sh = scr.width(), scr.height()
        # Classic Spacious 385x385 Rounded-Square OpenRadar Canvas (27% wider view than circle!)
        w = max(340, int(round(sh * 0.355)))
        h = w
        x = sw - w - int(round(sw * 0.012))
        y = int(round(sh * 0.075))
        try:
            if LAYOUT_FILE.exists():
                d = json.loads(LAYOUT_FILE.read_text(encoding="utf-8"))
                if d.get("v") in (152, 170):
                    x, y, w, h = d.get("x", x), d.get("y", y), d.get("w", w), d.get("h", h)
        except Exception:
            pass
        self.setGeometry(x, y, w, h)

        # v16.2 Minimal VenDetta Drag Bar (Zero calibration clutter — Pure OpenRadar Core!)
        self.drag_bar = QFrame(self)
        self.drag_bar.setGeometry(max(8, w // 2 - 114), 4, 228, 24)
        self.drag_bar.setStyleSheet("background: rgba(11, 6, 12, 0.96); border: 1.3px solid #EF4444; border-radius: 8px;")
        dl = QHBoxLayout(self.drag_bar)
        dl.setContentsMargins(8, 0, 5, 0)
        dl.setSpacing(5)
        lbl = QLabel("🎭 VenDetta • اسحب")
        lbl.setStyleSheet("color: #FF4D6D; font-size: 9.8px; font-weight: 900; background: transparent;")
        dl.addWidget(lbl)
        dl.addStretch()

        self.btn_stop_demo_ov = QPushButton("⏹️")
        self.btn_stop_demo_ov.setToolTip("إيقاف Demo [F3]")
        self.btn_stop_demo_ov.setFixedSize(22, 18)
        self.btn_stop_demo_ov.setVisible(False)
        self.btn_stop_demo_ov.setStyleSheet("background: #DC2626; color: #FFFFFF; border: none; border-radius: 4px; font-size: 9.5px; font-weight: 900;")
        self.btn_stop_demo_ov.clicked.connect(lambda: self.state.start_demo_mode(False))
        dl.addWidget(self.btn_stop_demo_ov)

        b_zm_m = QPushButton("−")
        b_zm_m.setToolTip("تصغير الزوم (أو بكرة الماوس مباشرة!)")
        b_zm_m.setFixedSize(20, 18)
        b_zm_m.setStyleSheet("background: #1E293B; color: #E2E8F0; border: 1px solid #475569; border-radius: 4px; font-size: 11px; font-weight: 900;")
        b_zm_m.clicked.connect(lambda: self._step_zoom(-0.08))
        dl.addWidget(b_zm_m)

        b_zm_p = QPushButton("+")
        b_zm_p.setToolTip("تكبير الزوم (أو بكرة الماوس مباشرة!)")
        b_zm_p.setFixedSize(20, 18)
        b_zm_p.setStyleSheet("background: #1E293B; color: #E2E8F0; border: 1px solid #475569; border-radius: 4px; font-size: 11px; font-weight: 900;")
        b_zm_p.clicked.connect(lambda: self._step_zoom(0.08))
        dl.addWidget(b_zm_p)

        btn = QPushButton("🔒 F8")
        btn.setToolTip("قفل الرادار وإخفاء الشريط العلوي للعب [F8]")
        btn.setFixedHeight(18)
        btn.setStyleSheet("background: #15803D; color: #fff; border: none; border-radius: 4px; font-size: 9.2px; font-weight: 900; padding: 0 7px;")
        btn.clicked.connect(lambda: self.set_locked(True))
        dl.addWidget(btn)

        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(16, 16)

        self._last_tick = time.time()
        self._last_paint_ts = 0.0
        self._last_bz_tick_ts = 0.0
        self._cached_bz_sum = None
        self._last_esc_tick_ts = 0.0
        self._cached_esc_route = []
        self._last_idle_paint_sig = None
        self.render_timer = QTimer(self)
        self.render_timer.timeout.connect(self._tick_render)
        self.render_timer.start(33 if self.state.cfg.get("zero_fps_drop_mode", True) else 16)  # v58.3: Smooth 30 FPS = 0 game FPS drop!

    def apply_stream_proof(self, enabled: bool):
        set_win32_stream_proof(int(self.winId()), enabled)

    def _quick_rotate_90(self):
        with self.state.lock:
            cur = int(self.state.cfg.get("map_angle", 135))
            nxt = ((cur + 90 + 180) % 360) - 180
            self.state.cfg["map_angle"] = nxt
        self.state.save_settings()
        self.state.trigger_banner(f"🔄 زاوية الخريطة الآن: {nxt}°", "#B47B2B", 0, flash=False)

    def _quick_flip_x(self):
        with self.state.lock:
            nv = not bool(self.state.cfg.get("flip_x", True))
            self.state.cfg["flip_x"] = nv
        self.state.save_settings()
        self.state.trigger_banner(f"⇄ عكس المحور الأفقي: {'مفعّل' if nv else 'متوقف'}", "#B47B2B", 0, flash=False)

    def _quick_toggle_glass(self):
        with self.state.lock:
            nv = not bool(self.state.cfg.get("glass_mode", False))
            self.state.cfg["glass_mode"] = nv
        self.state.save_settings()
        self.state.trigger_banner("🪟 وضع الدمج الشفاف فوق مينيماب اللعبة: " + ("مفعّل ✅" if nv else "متوقف"), "#15803D", 0, flash=False)

    def _ai_detect_minimap_geometry(self) -> tuple[int, int, int, int, float, str]:
        """AI Visual + Win32 Detector: locates Albion's exact bottom-right minimap diamond without reading memory!"""
        win = get_albion_window_rect()
        if win:
            wx, wy, ww, wh = win
        else:
            scr = QApplication.primaryScreen().geometry()
            wx, wy, ww, wh = scr.x(), scr.y(), scr.width(), scr.height()

        cx = wx + int(round(ww * (1741.5 / 1920.0)))
        cy = wy + int(round(wh * (946.3 / 1080.0)))
        dw = max(210, int(round(ww * (356.0 / 1920.0))))
        dh = max(165, int(round(wh * (262.0 / 1080.0))))
        ratio = 0.727
        method = "معايرة 1920×1080 الدقيقة"

        try:
            was_vis = self.isVisible()
            if was_vis:
                self.hide()
                QApplication.processEvents()
            screen = QApplication.primaryScreen()
            rx = wx + int(ww * 0.76)
            ry = wy + int(wh * 0.68)
            rw = ww - int(ww * 0.76)
            rh = wh - int(wh * 0.68)
            pm = screen.grabWindow(0, rx, ry, rw, rh)
            if was_vis:
                self.show()
            if not pm.isNull():
                qimg = pm.toImage()
                iw, ih = qimg.width(), qimg.height()
                bar_y = None
                for yy in range(ih - 6, int(ih * 0.65), -2):
                    tan_cnt = 0
                    for xx in range(int(iw * 0.15), int(iw * 0.96), 4):
                        c = qimg.pixelColor(xx, yy)
                        if c.red() > 175 and c.green() > 135 and 80 < c.blue() < 165 and (c.red() - c.blue()) > 40:
                            tan_cnt += 1
                    if tan_cnt >= max(18, int((iw * 0.32) / 4)):
                        bar_y = yy
                        break
                if bar_y is not None:
                    best_w, best_row, best_x1, best_x2 = 0, None, 0, 0
                    for yy in range(max(10, bar_y - int(ih * 0.62)), max(12, bar_y - 14), 3):
                        xs = []
                        for xx in range(4, iw - 4, 3):
                            c = qimg.pixelColor(xx, yy)
                            lum = (c.red() + c.green() + c.blue()) / 3.0
                            if lum > 88:
                                xs.append(xx)
                        if len(xs) > 20:
                            span = xs[-1] - xs[0]
                            if span > best_w and span < int(iw * 0.92):
                                best_w, best_row, best_x1, best_x2 = span, yy, xs[0], xs[-1]
                    if best_row is not None and 160 <= best_w <= int(ww * 0.30):
                        det_cx = rx + (best_x1 + best_x2) // 2
                        det_cy = ry + best_row
                        det_dw = int(best_w + 12)
                        det_dh = int(round(best_w * 0.727)) + 12
                        if abs(det_cx - cx) < int(ww * 0.08) and abs(det_cy - cy) < int(wh * 0.08):
                            cx, cy, dw, dh = det_cx, det_cy, det_dw, det_dh
                            method = "الذكاء البصري التلقائي AI"
        except Exception:
            pass

        return (cx - dw // 2, cy - dh // 2, dw, dh, ratio, method)

    def snap_over_albion_minimap(self):
        """AI Auto-Locks radar 1:1 over Albion's exact bottom-right minimap with 0.727 isometric ratio!"""
        x, y, dw, dh, ratio, method = self._ai_detect_minimap_geometry()
        with self.state.lock:
            self.state.cfg["shape"] = "diamond"
            self.state.cfg["camera_mode"] = "fixed_map"
            self.state.cfg["minimap_iso_squash"] = True
            self.state.cfg["minimap_y_ratio"] = ratio
            self.state.cfg["glass_mode"] = True
            self.state.cfg["show_zone_info"] = False
            self.state.cfg["show_motion_trail"] = False
            self.state.cfg["show_target_guide"] = False
            self.state.cfg["map_angle"] = 135
            self.state.cfg["flip_x"] = True
            self.state.cfg["zoom"] = 0.42
        self.state.save_settings()
        self.setMinimumSize(200, 160)
        self.setGeometry(x, y, dw, dh)
        self.save_layout()
        self.state.trigger_banner(
            f"🤖 تم التطابق 1:1 فوق المينيماب ({method}) — اضغط F8 للقفل وإخفاء السهم المكرر!",
            "#15803D", 0, flash=False
        )

    def restore_classic_square(self):
        """v17.0 Classic OpenRadar Spacious Rounded-Square View (27% MORE map area, 1:1 OpenRadar Core!)."""
        scr = QApplication.primaryScreen().geometry()
        sw, sh = scr.width(), scr.height()
        sz = max(340, int(round(sh * 0.355)))
        x = sw - sz - int(round(sw * 0.012))
        y = int(round(sh * 0.075))
        with self.state.lock:
            self.state.cfg["shape"] = "square"
            self.state.cfg["camera_mode"] = "player_center"
            self.state.cfg["minimap_iso_squash"] = False
            self.state.cfg["glass_mode"] = False
            self.state.cfg["show_zone_info"] = True
            self.state.cfg["show_target_guide"] = True
            self.state.cfg["show_map_bg"] = True
            self.state.cfg["map_angle"] = 135
            self.state.cfg["flip_x"] = True
            self.state.cfg["zoom"] = 0.88
            self.state.cfg["icon_scale"] = 1.0
        self.state.save_settings()
        self.setMinimumSize(220, 220)
        self.setGeometry(x, y, sz, sz)
        self.save_layout()
        self.state.trigger_banner("⬜ وضع VenDetta الكلاسيك المربع (مساحة رؤية أكبر 27% + تطابق 1:1!)", "#15803D", 0, flash=False)

    # v61.2: Auto-pressing `N` on zone exit permanently removed (zero synthetic key presses!)

    def capture_current_zone_map_from_game(self, auto_mode: bool = False, force_refresh: bool = False, shot_before=None):
        """v27.0 Smart Real Game Map Snapshotter (Auto on 'M' key OR Manual 'F12'):
        - Uses DPI-safe Pillow capture + visual M-Map verification when in auto_mode (ignores typing 'm' in chat!).
        - Session-scoped for randomized Mist/Abbey instances so EVERY new Mist gets its OWN exact 1:1 map!
        - Permanent save into maps_cache/ for static Open World zones!"""
        with self.state.lock:
            zid = self.state.zone_id
            zname = self.state.zone_name
            is_inst = self.state.in_mist or self.state.in_abbey or any(k in str(zid).upper() for k in ("MIST", "ABBEY", "DNG", "CORRUPT", "HELLGATE"))
        if not zid:
            if not auto_mode:
                self.state.trigger_banner("ℹ️ اعبر بوابة ماب أولاً ليتم تحديد اسم الماب قبل التقاطها!", "#D97706", 0, flash=False)
            return
        now_cap = time.time()
        if auto_mode and force_refresh and (now_cap - getattr(self, "_last_n_cap_ts", 0.0)) < 3.0:
            return
        if auto_mode and (not force_refresh) and not is_inst and self.state.db.has_captured_map_for_zone(zid):
            return
        if auto_mode and self.state.get_effective_pvp() == "safe" and not is_inst:
            return
        if auto_mode and (not force_refresh) and is_inst:
            with self.state.db.lock:
                if self.state.db.session_map_entry and self.state.db.session_map_entry[0] == str(zid):
                    return

        win = get_albion_window_rect()
        if not win:
            if not auto_mode:
                self.state.trigger_banner("⚠️ شغّل نافذة لعبة Albion Online أولاً ثم اضغط M ثم F12!", "#D97706", 0, flash=False)
            return

        zinfo = self.state.db.get_zone_info(zid)
        safe_zid = re.sub(r"[^A-Za-z0-9_\-]", "_", str(zid).split("@")[0].strip() or "zone")
        fname = zinfo.get("file") or safe_zid
        out_png = (MAPS_CACHE_DIR / "_active_mist_captured.png") if is_inst else (MAPS_CACHE_DIR / f"{fname}_captured.png")

        if getattr(self, "_n_cap_busy", False):
            return
        self._n_cap_busy = True
        with self.state.lock:
            _cap_lp = (float(self.state.lp_x), float(self.state.lp_y))
            _cap_b_d = getattr(self.state, "zone_native_bounds", None) or zinfo.get("bounds") or {}
        _cap_bounds = (_cap_b_d.get("min"), _cap_b_d.get("max")) if (_cap_b_d.get("min") and _cap_b_d.get("max")) else None

        # v61.6 ZERO-HANG BACKGROUND N-MAP WORKER: Runs screenshot + Self-Arrow Pin + Lanczos PNG off the GUI thread!
        def _bg_cap_worker():
            try:
                ok, reason = grab_and_capture_m_map(
                    win, out_png, require_verify=auto_mode, shot_before=shot_before,
                    is_mist=is_inst, lp_xy=(None if is_inst else _cap_lp), bounds=(None if is_inst else _cap_bounds),
                )
                if not ok:
                    if not auto_mode and reason != "not_open":
                        self.state.trigger_banner(f"⚠️ {reason}", "#D97706", 0, flash=False)
                    return
                self._last_n_cap_ts = time.time()
                _pin_note = " 🎯(معايرة السهم الأزرق 1:1)" if "self_pin" in str(reason) else " (1:1)"
                if is_inst:
                    self.state.db.set_session_captured_map(zid, out_png)
                    af_r_m = getattr(self.state, "autofarm_ref", None)
                    if af_r_m is not None:
                        af_r_m.navigator.zone_id = ""
                    self.state.trigger_banner(f"📸 تم حفظ خريطة {zname or 'Mists'} المحدّثة من N{_pin_note}!", "#15803D", 0, flash=False)
                else:
                    self.state.db.register_captured_map(zid, out_png)
                    af_r_m = getattr(self.state, "autofarm_ref", None)
                    if af_r_m is not None:
                        af_r_m.navigator.zone_id = ""
                    self.state.trigger_banner(f"📸 تم حفظ خريطة {zname or fname} المحدّثة مرة واحدة للأبد{_pin_note}!", "#15803D", 0, flash=False)
                self.state._emit_instant_repaint(urgent=True)
            except Exception as e:
                if not auto_mode:
                    self.state.trigger_banner(f"⚠️ خطأ أثناء التقاط الخريطة: {e}", "#DC2626", 0, flash=False)
            finally:
                self._n_cap_busy = False

        threading.Thread(target=_bg_cap_worker, name="NMapCaptureBG", daemon=True).start()

    def toggle_monitor2_mode(self, enabled: bool):
        """v24.0 1-Click Monitor 2 Detach: places a large crystal-clear radar on Screen 2 (always visible!)."""
        with self.state.lock:
            self.state.cfg["monitor2_mode"] = bool(enabled)
            if enabled:
                self.state.cfg["glass_mode"] = False
                self.state.cfg["shape"] = "square"
                self.state.cfg["show_map_bg"] = True
        self.state.save_settings()
        screens = QApplication.screens()
        if enabled:
            self._alttab_hidden = False
            self.setWindowOpacity(self.state.cfg.get("opacity", 0.96))
            if len(screens) >= 2:
                g2 = screens[1].availableGeometry()
                sz = min(520, int(g2.height() * 0.62))
                self.setGeometry(g2.x() + g2.width() - sz - 24, g2.y() + 40, sz, sz)
                self.save_layout()
                self.state.trigger_banner("📺 تم نقل الرادار بأعلى جودة إلى الشاشة التانية (ثابت دايماً)!", "#0284C7", 0, flash=False)
            else:
                self.state.trigger_banner("📺 وضع العرض الدائم مفعّل (لو وصلت شاشة تانية هينقل عليها تلقائياً)!", "#0284C7", 0, flash=False)
        else:
            self.restore_classic_square()
            self.state.trigger_banner("🎮 رجّعنا الرادار فوق اللعبة (يختفي تلقائياً لو رحت Google/Chrome)!", "#15803D", 0, flash=False)
        self.update()

    def restore_standalone_360(self):
        """Restores 360° Circle Scope in top-right (Pure OpenRadar Core 1:1)."""
        scr = QApplication.primaryScreen().geometry()
        sw, sh = scr.width(), scr.height()
        sz = max(320, int(round(sh * 0.335)))
        x = sw - sz - int(round(sw * 0.012))
        y = int(round(sh * 0.075))
        with self.state.lock:
            self.state.cfg["shape"] = "circle"
            self.state.cfg["camera_mode"] = "player_center"
            self.state.cfg["minimap_iso_squash"] = False
            self.state.cfg["glass_mode"] = False
            self.state.cfg["show_zone_info"] = True
            self.state.cfg["show_target_guide"] = True
            self.state.cfg["map_angle"] = 135
            self.state.cfg["flip_x"] = True
            self.state.cfg["zoom"] = 0.88
            self.state.cfg["icon_scale"] = 1.0
        self.state.save_settings()
        self.setMinimumSize(200, 200)
        self.setGeometry(x, y, sz, sz)
        self.save_layout()
        self.state.trigger_banner("⭕ وضع الدائرة 360° (تطابق OpenRadar 1:1!)", "#15803D", 0, flash=False)

    def toggle_full_zone_m_map(self):
        """F2: Toggles a large centered Full-Zone transparent overlay matching Albion's M-key map!"""
        scr = QApplication.primaryScreen().geometry()
        sw, sh = scr.width(), scr.height()
        is_full = (self.state.cfg.get("camera_mode") == "fixed_map" and self.width() >= int(sh * 0.65))
        if is_full:
            self.restore_standalone_360()
            return
        fw = int(sh * 0.96)
        fh = int(round(fw * 0.727))
        x = (sw - fw) // 2
        y = (sh - fh) // 2
        with self.state.lock:
            self.state.cfg["shape"] = "diamond"
            self.state.cfg["camera_mode"] = "fixed_map"
            self.state.cfg["minimap_iso_squash"] = True
            self.state.cfg["glass_mode"] = True
            self.state.cfg["show_zone_info"] = False
            self.state.cfg["map_angle"] = 135
            self.state.cfg["flip_x"] = True
            self.state.cfg["zoom"] = 0.42
        self.state.save_settings()
        self.setGeometry(x, y, fw, fh)
        self.state.trigger_banner("🗺️ وضع الخريطة الكبيرة [F2] — اضغط M في اللعبة وF2 للرجوع للرادار الواضح!", "#15803D", 0, flash=False)

    def keyPressEvent(self, ev):
        if not self.locked:
            k = ev.key()
            step = 1 if (ev.modifiers() & Qt.ShiftModifier) else 3
            if k == Qt.Key_Left:
                self.move(self.x() - step, self.y()); self.save_layout(); return
            if k == Qt.Key_Right:
                self.move(self.x() + step, self.y()); self.save_layout(); return
            if k == Qt.Key_Up:
                self.move(self.x(), self.y() - step); self.save_layout(); return
            if k == Qt.Key_Down:
                self.move(self.x(), self.y() + step); self.save_layout(); return
            if k in (Qt.Key_Plus, Qt.Key_Equal):
                self.state.cfg["zoom"] = min(2.4, round(self.state.cfg.get("zoom", 0.6) + 0.03, 2))
                self.state.save_settings(); return
            if k == Qt.Key_Minus:
                self.state.cfg["zoom"] = max(0.35, round(self.state.cfg.get("zoom", 0.6) - 0.03, 2))
                self.state.save_settings(); return
        super().keyPressEvent(ev)

    def resizeEvent(self, ev):
        w, h = self.width(), self.height()
        bw = min(236, max(185, w - 16))
        self.drag_bar.setGeometry(max(8, (w - bw) // 2), 4, bw, 24)
        self.grip.move(w - 18, h - 18)
        super().resizeEvent(ev)

    def set_locked(self, locked: bool):
        self.locked = locked
        self.drag_bar.setVisible(not locked)
        self.grip.setVisible(not locked)
        if locked:
            self.save_layout()
        self.setAttribute(Qt.WA_TransparentForMouseEvents, locked)
        set_win32_clickthrough(int(self.winId()), locked)
        if self.on_lock_cb:
            self.on_lock_cb(locked)
        self.update()

    def save_layout(self):
        try:
            g = self.geometry()
            LAYOUT_FILE.write_text(json.dumps({"v": 152, "x": g.x(), "y": g.y(), "w": g.width(), "h": g.height()}), encoding="utf-8")
        except Exception:
            pass

    def mousePressEvent(self, ev):
        if not self.locked and ev.button() == Qt.LeftButton:
            self._drag_pos = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
            ev.accept()

    def mouseMoveEvent(self, ev):
        if not self.locked and self._drag_pos is not None and ev.buttons() == Qt.LeftButton:
            self.move(ev.globalPosition().toPoint() - self._drag_pos)
            ev.accept()

    def mouseReleaseEvent(self, ev):
        if self._drag_pos is not None:
            self._drag_pos = None
            self.save_layout()

    def _step_zoom(self, delta: float):
        nz = max(0.42, min(2.4, round(float(self.state.cfg.get("zoom", 0.65)) + delta, 2)))
        self.state.cfg["zoom"] = nz
        self.state.save_settings()
        if self.on_zoom_cb:
            try:
                self.on_zoom_cb(int(round(nz * 100)))
            except Exception:
                pass
        self.update()

    def wheelEvent(self, ev):
        # v60.8 EASY DIRECT SCROLL-WHEEL ZOOM (no Ctrl needed!)
        if not self.locked:
            delta = 0.08 if ev.angleDelta().y() > 0 else -0.08
            self._step_zoom(delta)
            ev.accept()

    def _active_interval_ms(self) -> int:
        return 33 if self.state.cfg.get("zero_fps_drop_mode", True) else 18

    def instant_wake_repaint(self):
        # v60.8 ZERO-LAG: Only wake render_timer out of idle eco mode — NEVER double-paint on every packet in crowds!
        if self._alttab_hidden or not self.isVisible():
            return
        if self.is_idle_eco:
            self.is_idle_eco = False
            self.render_timer.setInterval(self._active_interval_ms())

    def _tick_render(self):
        now = time.time()
        dt = min(0.12, max(0.004, now - self._last_tick))
        self._last_tick = now

        # v58.3 ZERO-FPS-DROP THROTTLER: 30 FPS active (zero DWM/AMD lag!), 8 FPS idle > 6s, 0 FPS hidden!
        idle = (
            self.state.cfg.get("smart_idle_fps", True)
            and not self.state.demo_mode
            and not self.state.replay_active
            and (now - self.state.last_activity_ts > 6.0)
        )
        target_ms = 125 if idle else self._active_interval_ms()
        if self.render_timer.interval() != target_ms:
            self.is_idle_eco = idle
            self.render_timer.setInterval(target_ms)

        # v58.3 TRUE `.hide()` ON ALT+TAB (releases DWM layered surface completely so AMD MPO stays active!)
        if now - self._last_fg_check >= 0.35:
            self._last_fg_check = now
            m2_on = bool(self.state.cfg.get("monitor2_mode", False))
            if (self.state.cfg.get("auto_hide_on_alttab", True) and not m2_on
                    and not self._drag_pos and not self.state.demo_mode and not self.state.replay_active):
                fg_ok = is_albion_foreground()
                if not fg_ok and not self._alttab_hidden:
                    self._alttab_hidden = True
                    self.hide()
                elif fg_ok and self._alttab_hidden:
                    self._alttab_hidden = False
                    if not self.state.mini_pill_mode:
                        self.show()
                        self.setWindowOpacity(self.state.cfg.get("opacity", 0.96))
            elif self._alttab_hidden:
                self._alttab_hidden = False
                if not self.state.mini_pill_mode:
                    self.show()
                    self.setWindowOpacity(self.state.cfg.get("opacity", 0.96))

        # v21.0 Decoupled Silent Auto-Sync Sampler (runs automatically even with Fixed Center Dot!)
        if not self.state.demo_mode and not self.state.replay_active:
            need_mouse = (
                self.state.cfg.get("mouse_heading_sync", False)
                or self.state.auto_align_active
                or (not self.state._passive_verified and self.state.cfg.get("auto_self_align", True))
            )
            if need_mouse:
                m_rad, m_down = get_live_mouse_steer_angle()
                if m_rad is not None:
                    with self.state.lock:
                        if self.state.cfg.get("mouse_heading_sync", False):
                            target_deg = math.degrees(m_rad) + 90.0
                            if self.state.live_screen_ang is None:
                                self.state.live_screen_ang = target_deg
                            else:
                                diff = (target_deg - self.state.live_screen_ang + 180.0) % 360.0 - 180.0
                                self.state.live_screen_ang += diff * min(1.0, dt * 26.0)
                            self.state.live_mouse_ts = now
                        if self.state.auto_align_active and m_down:
                            self.state.auto_align_mouse_samples.append(m_rad)
                            if len(self.state.auto_align_mouse_samples) > 40:
                                self.state.auto_align_mouse_samples = self.state.auto_align_mouse_samples[-40:]
                        elif (not self.state._passive_verified and self.state.cfg.get("auto_self_align", True)):
                            if m_down:
                                self.state._passive_mouse_samples.append(m_rad)
                                if len(self.state._passive_mouse_samples) > 35:
                                    self.state._passive_mouse_samples = self.state._passive_mouse_samples[-35:]
                            else:
                                self.state._passive_start_pos = None
                                self.state._passive_mouse_samples = []

        self.state.step_local_player_dead_reckoning(dt)
        if self._alttab_hidden or not self.isVisible():
            return
        # Skip redundant repaints when standing still & nothing changed (0% GPU/CPU overhead in cities!)
        if idle:
            idle_sig = (round(self.state.draw_x, 1), round(self.state.draw_y, 1), len(self.state.players), len(self.state.harvestables), self.state.zone_id)
            if idle_sig == self._last_idle_paint_sig:
                return
            self._last_idle_paint_sig = idle_sig
        self._last_paint_ts = now
        self.update()

    def _world_to_screen(self, wx: float, wy: float, ref_x: float, ref_y: float,
                         cx: float, cy: float, scale: float, angle_deg: float, flip_x: bool = False,
                         y_squash: float = 1.0) -> tuple[float, float]:
        """EXACT Official Albion Online Isometric Transform + 0.727 Minimap Vertical Squash!"""
        dx = (wx - ref_x) * scale
        dy = (wy - ref_y) * scale
        rad = math.radians(angle_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        rx = dx * ca - dy * sa
        ry = (dx * sa + dy * ca) * y_squash
        if flip_x:
            rx = -rx
        return cx + rx, cy + ry

    def _inside_clip(self, sx: float, sy: float, cx: float, cy: float, rad: float, shape: str,
                     half_w: float = 0.0, half_h: float = 0.0) -> bool:
        if shape == "circle":
            return math.hypot(sx - cx, sy - cy) <= (rad - 10)
        if shape == "square":
            return abs(sx - cx) <= (rad - 10) and abs(sy - cy) <= (rad - 10)
        hw = max(20.0, (half_w if half_w > 0 else rad) - 8.0)
        hh = max(20.0, (half_h if half_h > 0 else rad) - 8.0)
        return (abs(sx - cx) / hw + abs(sy - cy) / hh) <= 1.0

    def paintEvent(self, ev):
        now = time.time()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        rad = min(w, h) / 2.0 - 10.0

        with self.state.lock:
            cfg = dict(self.state.cfg)
            zid = self.state.zone_id
            zname = self.state.zone_name
            lp_x, lp_y = self.state.draw_x, self.state.draw_y
            lp_dir_x, lp_dir_y = self.state.lp_dir_x, self.state.lp_dir_y
            trail_snap = list(self.state.motion_trail)
            replay_on = self.state.replay_active
            if replay_on and self.state.replay_frames:
                fr = self.state.replay_frames[self.state.replay_idx]
                players_snap = [
                    {
                        "name": rp["name"], "verdict": rp["verdict"], "ip": rp.get("ip", 0),
                        "weapon": rp.get("weapon", ""), "x": rp["x"], "y": rp["y"],
                        "vx": rp.get("vx", 0.0), "vy": rp.get("vy", 0.0),
                        "juicy_loot": rp.get("juicy", False), "dps": rp.get("dps", 0),
                        "cooldowns": {}, "dismount_until": 0.0, "mount_start_until": 0.0,
                        "hp": 100, "max_hp": 100, "faction": 255 if rp["verdict"] == "ganker" else 0
                    }
                    for rp in fr.get("players", [])
                ]
                zname = f"🎬 REPLAY ({self.state.replay_idx+1}/{len(self.state.replay_frames)})"
                harv_snap, respawn_snap, mobs_snap, mists_snap, dung_snap, chests_snap, cages_snap, fish_snap, tracks_snap, ghosts_snap, zergs_snap = [], [], [], [], [], [], [], [], [], [], []
                safe_p_snap = None
            else:
                harv_snap = list(self.state.harvestables.values())
                respawn_snap = [r for r in self.state.respawns.values() if r["ready_at"] > now]
                mobs_snap = list(self.state.mobs.values())
                mists_snap = list(self.state.mists.values())
                dung_snap = list(self.state.dungeons.values())
                chests_snap = list(self.state.chests.values())
                cages_snap = list(self.state.cages.values())
                fish_snap = list(self.state.fishing.values())
                tracks_snap = list(self.state.tracks.values())
                safe_p_snap = dict(self.state.safe_portal) if self.state.safe_portal else None
                players_snap = list(self.state.players.values())
                ghosts_snap = [g for g in self.state.ghosts.values() if g["until"] > now]
                zergs_snap = [z for z in self.state.zergs if now - z["ts"] < 20.0]

        shape = cfg.get("shape", "diamond")
        angle_deg = float(cfg.get("map_angle", 135))
        flip_x = bool(cfg.get("flip_x", True))
        glass_mode = bool(cfg.get("glass_mode", True))
        zoom = float(cfg.get("zoom", 0.42))
        icon_sc = float(cfg.get("icon_scale", 0.92))

        iso_squash = bool(cfg.get("minimap_iso_squash", True)) and shape == "diamond"
        y_squash = float(cfg.get("minimap_y_ratio", 0.727)) if iso_squash else 1.0

        if iso_squash:
            half_w = w / 2.0 - 6.0
            half_h = min(h / 2.0 - 6.0, half_w * y_squash)
            half_w = half_h / max(0.4, y_squash)
        else:
            half_w = rad
            half_h = rad

        zinfo = self.state.db.get_zone_info(zid)
        bounds = getattr(self.state, "zone_native_bounds", None) or zinfo.get("bounds") or {}
        af_nav_ref = getattr(getattr(self.state, "autofarm_ref", None), "navigator", None)
        if af_nav_ref is not None and getattr(af_nav_ref, "loaded", False) and str(getattr(af_nav_ref, "zone_id", "")) == str(zid):
            nb = getattr(af_nav_ref, "bounds", None)
            if nb and len(nb) == 4 and (nb[2] - nb[0]) >= 60.0 and (nb[3] - nb[1]) >= 60.0:
                bounds = {"min": [float(nb[0]), float(nb[1])], "max": [float(nb[2]), float(nb[3])]}
        has_real_bounds = bool(bounds.get("min") and bounds.get("max"))
        if not has_real_bounds and (self.state.in_mist or self.state.in_abbey):
            if self.state.in_abbey:
                bmin, bmax = [-200.0, -200.0], [200.0, 200.0]
            else:
                bmin, bmax = [-275.0, -275.0], [275.0, 275.0]
            has_real_bounds = True
        else:
            bmin = bounds.get("min", [-415, -415])
            bmax = bounds.get("max", [415, 415])
        mc_x, mc_y = (bmin[0] + bmax[0]) / 2.0, (bmin[1] + bmax[1]) / 2.0

        cam_fixed = (cfg.get("camera_mode") == "fixed_map") and has_real_bounds
        if cam_fixed:
            extent = max(85.0, max(bmax[0] - bmin[0], bmax[1] - bmin[1]))
            base_fit_scale = (half_w * 0.94) / (extent * 0.70710678)
            z_mult = max(0.55, min(3.2, zoom / 0.42))
            scale = base_fit_scale * z_mult
            # v23.0 SMART PLAYER-FOLLOWING ZOOM: When zoomed in on fixed_map, smoothly zoom onto & follow the player!
            if z_mult > 1.05:
                blend = min(1.0, (z_mult - 1.05) / 0.45)
                ref_x = mc_x + (lp_x - mc_x) * blend
                ref_y = mc_y + (lp_y - mc_y) * blend
            else:
                ref_x, ref_y = mc_x, mc_y
        else:
            ref_x, ref_y = lp_x, lp_y
            z_span = max(bmax[0] - bmin[0], bmax[1] - bmin[1]) if has_real_bounds else 830.0
            interior_boost = 1.65 if z_span <= 160.0 else (1.18 if z_span <= 620.0 else 1.0)
            scale = 4.2 * zoom * interior_boost * (min(w, h) / 460.0)

        def w2s(wx: float, wy: float) -> tuple[float, float]:
            return self._world_to_screen(wx, wy, ref_x, ref_y, cx, cy, scale, angle_deg, flip_x, y_squash)

        def in_clip(sx: float, sy: float) -> bool:
            return self._inside_clip(sx, sy, cx, cy, rad, shape, half_w, half_h)

        clip_path = QPainterPath()
        frame_poly = None
        if shape == "circle":
            clip_path.addEllipse(QPointF(cx, cy), rad, rad)
        elif shape == "square":
            sq_rect = QRectF(cx - rad, cy - rad, rad * 2.0, rad * 2.0)
            clip_path.addRoundedRect(sq_rect, 16.0, 16.0)
            frame_poly = QPolygonF([QPointF(cx - rad, cy - rad), QPointF(cx + rad, cy - rad),
                                    QPointF(cx + rad, cy + rad), QPointF(cx - rad, cy + rad)])
        else:
            frame_poly = QPolygonF([QPointF(cx, cy - half_h), QPointF(cx + half_w, cy),
                                    QPointF(cx, cy + half_h), QPointF(cx - half_w, cy)])
            clip_path.addPolygon(frame_poly)

        p.save()
        p.setClipPath(clip_path)

        is_vendetta_theme = (cfg.get("color_theme", "vendetta_crimson") == "vendetta_crimson")
        if not glass_mode:
            if is_vendetta_theme:
                # VenDetta Crimson Noir Tactical Lens (ultra-deep obsidian + subtle scarlet core so every icon POPS!)
                bg_grad = QRadialGradient(cx, cy, rad)
                bg_grad.setColorAt(0.0, QColor(28, 11, 18, 236))
                bg_grad.setColorAt(0.55, QColor(12, 9, 15, 240))
                bg_grad.setColorAt(1.0, QColor(6, 5, 9, 248))
                p.fillPath(clip_path, QBrush(bg_grad))

                # Subtle etched VenDetta "V" signature watermark in center (zero clutter, pure style!)
                p.save()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(239, 68, 68, 18))
                vr = rad * 0.44
                v_poly = QPolygonF([
                    QPointF(cx - vr * 0.72, cy - vr * 0.62),
                    QPointF(cx - vr * 0.36, cy - vr * 0.62),
                    QPointF(cx, cy + vr * 0.34),
                    QPointF(cx + vr * 0.36, cy - vr * 0.62),
                    QPointF(cx + vr * 0.72, cy - vr * 0.62),
                    QPointF(cx, cy + vr * 0.86),
                ])
                p.drawPolygon(v_poly)
                p.setPen(QPen(QColor(255, 77, 109, 26), 1.0))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), vr * 0.92, vr * 0.92)
                p.restore()
            else:
                zfile = str(zinfo.get("file") or "")
                if "_SW_" in zfile:
                    b_c1, b_c2 = QColor(42, 46, 30, 232), QColor(24, 26, 18, 240)
                elif "_ST_" in zfile:
                    b_c1, b_c2 = QColor(64, 52, 32, 232), QColor(36, 28, 18, 240)
                elif "_FR_" in zfile:
                    b_c1, b_c2 = QColor(32, 48, 30, 232), QColor(18, 28, 17, 240)
                elif "_MN_" in zfile:
                    b_c1, b_c2 = QColor(46, 52, 60, 232), QColor(24, 28, 34, 240)
                elif "_HL_" in zfile:
                    b_c1, b_c2 = QColor(52, 48, 40, 232), QColor(28, 26, 22, 240)
                else:
                    b_c1, b_c2 = QColor(34, 28, 20, 232), QColor(18, 15, 11, 240)
                bg_grad = QRadialGradient(cx, cy, rad)
                bg_grad.setColorAt(0.0, b_c1)
                bg_grad.setColorAt(1.0, b_c2)
                p.fillPath(clip_path, QBrush(bg_grad))

            # v28.0 EXACT 1:1 COUPLED AFFINE MAP RENDERER (Fixes 180° static PNG orientation + Exact N-Map Diamond!)
            map_entry = self.state.db.get_map_pixmap(zid) if cfg.get("show_map_bg", True) else None
            if map_entry:
                map_pm, is_diamond_png = map_entry
                iw = max(1.0, float(map_pm.width()))
                ih = max(1.0, float(map_pm.height()))
                # v61.2 UNIFIED 48-STATE EXACT AFFINE MAP RENDERER (Square/Diamond x 4 Rots x 2 Flips x Bounds Scale!)
                if is_diamond_png:
                    eff_mode, eff_rot, eff_fx, eff_sc = "diamond", 0, False, 1.0
                else:
                    cfg_m = str(cfg.get("map_bg_mode", "auto")).lower()
                    eff_mode = cfg_m if cfg_m in ("square", "diamond") else "square"
                    eff_rot = int(cfg.get("map_bg_rot_deg", 270)) % 360
                    eff_fx = bool(cfg.get("map_bg_flip_x", False))
                    eff_sc = float(cfg.get("map_bg_scale", 1.0))
                m11, m12, m21, m22, tdx, tdy = compute_map_affine_coeffs(
                    iw, ih, bmin, bmax, w2s, mode=eff_mode, rot_deg=eff_rot, flip_x=eff_fx, scale_mult=eff_sc
                )
                if abs(m11 * m22 - m12 * m21) > 1e-6:
                    p.save()
                    p.setOpacity(float(cfg.get("map_brightness", 1.0)))
                    p.setWorldTransform(QTransform(m11, m12, m21, m22, tdx, tdy), combine=True)
                    p.drawPixmap(QRectF(0.0, 0.0, iw, ih), map_pm, QRectF(map_pm.rect()))
                    p.restore()
                    # v26.0 Subtle Tactical Rim Vignette (keeps center 100% vivid HD, frames border cleanly!)
                    vig = QRadialGradient(cx, cy, rad * 1.08)
                    vig.setColorAt(0.0, QColor(0, 0, 0, 0))
                    vig.setColorAt(0.76, QColor(0, 0, 0, 0))
                    vig.setColorAt(1.0, QColor(6, 4, 10, 88))
                    p.fillPath(clip_path, QBrush(vig))
            # v61.2 NATIVE LIVE `cluster.bin` TERRAIN OVERLAY (100% current-patch roads, water & cliffs directly from installed Albion files!)
            if cfg.get("show_native_cluster_terrain", True) and not glass_mode:
                _nter = getattr(self.state, "zone_terrain", None) or {}
                _nobs = _nter.get("obstacles") or []
                _nrds = _nter.get("roads") or []
                if _nobs or _nrds:
                    _has_bg_img = bool(map_entry)
                    _wat_col = QColor(32, 140, 195, 78 if _has_bg_img else 145)
                    _clf_col = QColor(30, 26, 22, 72 if _has_bg_img else 135)
                    _rd_col = QColor(232, 196, 128, 68 if _has_bg_img else 130)
                    p.setPen(Qt.NoPen)
                    for _ox, _oy, _orad, _okind in _nobs:
                        if abs(_ox - ref_x) > 220.0 or abs(_oy - ref_y) > 220.0:
                            continue
                        _osx, _osy = w2s(_ox, _oy)
                        if in_clip(_osx, _osy):
                            _pr = max(3.5, min(38.0, float(_orad) * scale * 0.72))
                            p.setBrush(_wat_col if _okind == "water" else _clf_col)
                            p.drawEllipse(QPointF(_osx, _osy), _pr, _pr)
                    p.setBrush(_rd_col)
                    for _rx, _ry, _rrad in _nrds:
                        if abs(_rx - ref_x) > 220.0 or abs(_ry - ref_y) > 220.0:
                            continue
                        _rsx, _rsy = w2s(_rx, _ry)
                        if in_clip(_rsx, _rsy):
                            _pr2 = max(3.0, min(26.0, float(_rrad) * scale * 0.65))
                            p.drawEllipse(QPointF(_rsx, _rsy), _pr2, _pr2)

            if (not map_entry) and has_real_bounds:
                zfile_b = str(zinfo.get("file") or "")
                b_tint = (
                    QColor(56, 78, 96, 48) if "_MN_" in zfile_b else
                    QColor(42, 74, 42, 48) if "_FR_" in zfile_b else
                    QColor(96, 76, 42, 48) if "_ST_" in zfile_b else
                    QColor(62, 68, 38, 48) if "_SW_" in zfile_b else
                    QColor(74, 68, 56, 48) if "_HL_" in zfile_b else
                    QColor(76, 42, 92, 44)
                )
                c1 = QPointF(*w2s(bmin[0], bmax[1]))
                c2 = QPointF(*w2s(bmax[0], bmax[1]))
                c3 = QPointF(*w2s(bmax[0], bmin[1]))
                c4 = QPointF(*w2s(bmin[0], bmin[1]))
                zone_poly = QPolygonF([c1, c2, c3, c4])
                p.setBrush(b_tint)
                p.setPen(QPen(QColor(255, 77, 109, 120) if is_vendetta_theme else QColor(230, 184, 92, 120), 1.6, Qt.DashLine))
                p.drawPolygon(zone_poly)

        # v53.0 FACTION ZvZ REAL-TIME TACTICAL ANALYSIS (<1.5ms even in 150-player Bandit!)
        zvz_on = bool(cfg.get("faction_zvz_enabled", False))
        zvz_snap = None
        zvz_zero_lag = False
        if zvz_on:
            self_fid_z = resolve_self_faction_id(cfg.get("zvz_my_faction", "auto"), getattr(self.state, "self_faction_name", ""))
            with self.state.lock:
                lt_zvz = [dict(lt) for lt in self.state.loot_drops.values() if (now - lt.get("ts", 0)) < 45.0]
                sm_zvz = bool(getattr(self.state, "self_mounted", True))
            zvz_snap = self.state.zvz.analyze(
                lp_x=lp_x, lp_y=lp_y, lp_dir_x=lp_dir_x, lp_dir_y=lp_dir_y,
                self_mounted=sm_zvz, self_faction_id=self_fid_z, eff_pvp=self.state.get_effective_pvp(),
                players_snap=players_snap, ghosts_snap=ghosts_snap, loot_snap=lt_zvz, zergs_snap=zergs_snap,
                cfg=cfg,
                dir_ar_fn=lambda dx_z, dy_z: compute_direction_label(dx_z, dy_z, angle_deg, flip_x),
                dir_en_fn=lambda dx_z, dy_z: compute_direction_en(dx_z, dy_z, angle_deg, flip_x),
                now=now,
            )
            zvz_zero_lag = bool(zvz_snap.get("crowded_zvz", False))
            for al_z in (zvz_snap.get("alerts") or []):
                self.state.trigger_banner(
                    al_z["title"], al_z["color"], al_z["freq"],
                    detail=al_z["detail"], voice_phrase=al_z["voice"],
                    priority="critical", chime_kind="dismount", voice_cat=f"zvz_{al_z['kind']}",
                )

        # Smooth Golden Motion Trail (auto-disabled in Zero-Lag ZvZ 25+ fights!)
        if cfg.get("show_motion_trail", True) and (not zvz_zero_lag) and len(trail_snap) >= 2:
            for ti in range(len(trail_snap) - 1):
                tx1, ty1 = w2s(trail_snap[ti][0], trail_snap[ti][1])
                tx2, ty2 = w2s(trail_snap[ti + 1][0], trail_snap[ti + 1][1])
                alpha_t = int(35 + 150 * ((ti + 1) / len(trail_snap)))
                p.setPen(QPen(QColor(230, 184, 92, alpha_t), 2.2))
                p.drawLine(QPointF(tx1, ty1), QPointF(tx2, ty2))

        # Moving Coordinate Grid
        if cfg.get("show_grid", True) and not glass_mode:
            p.setPen(QPen(QColor(148, 163, 184, 22), 1.0))
            step_w = 20.0
            base_gx = math.floor(ref_x / step_w) * step_w
            base_gy = math.floor(ref_y / step_w) * step_w
            span = int(120 / max(0.4, zoom))
            for i in range(-span, span + 1, int(step_w)):
                gx = base_gx + i
                x1, y1 = w2s(gx, base_gy - span)
                x2, y2 = w2s(gx, base_gy + span)
                p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
                gy = base_gy + i
                x3, y3 = w2s(base_gx - span, gy)
                x4, y4 = w2s(base_gx + span, gy)
                p.drawLine(QPointF(x3, y3), QPointF(x4, y4))

        # v54.1 CLEAN MILLIONS SNIPER FLAG (zero clutter — Danger + High-Value Money ONLY!)
        clean_mil = bool(cfg.get("clean_millions_mode", True))

        # v54.0 UNCATCHABLE BZ INTELLIGENCE TICK + LIVE KILLBOARD HEAT + BURNED GATES + PANIC CLEAN-SCREEN!
        eff_pvp_bz = self.state.get_effective_pvp()
        live_exits_z = list(getattr(self.state, "zone_exits", []) or [])
        if (not live_exits_z) and af_nav_ref is not None and getattr(af_nav_ref, "native_exits", None):
            live_exits_z = list(af_nav_ref.native_exits)
        is_inst_kb = ("@" in str(zid)) or ("RANDOMDUNGEON" in str(zid).upper()) or self.state.in_mist or self.state.in_abbey
        if not is_inst_kb:
            self.state.bz_intel.maybe_poll_killboard_async(
                getattr(self.state, "self_server_tag", "EU"),
                bool(cfg.get("bz_killboard_heat", True)),
                eff_pvp_bz,
            )
        with self.state.lock:
            fn_cnt = len(self.state.zone_full_nodes_seen)
            dn_cnt = len(self.state.zone_depleted_nodes_seen)
            ss_val = int(self.state.session_silver)
            ss_ts = float(self.state.session_start_ts)
            mnt_pos_s = self.state.self_mount_pos
            self_mnt_s = bool(getattr(self.state, "self_mounted", True))
            bub_rem_s = max(0.0, float(getattr(self.state, "bubble_until", 0.0)) - now)
            cmb_rem_s = max(0.0, 15.0 - (now - float(getattr(self.state, "last_combat_ts", 0.0)))) if (now - float(getattr(self.state, "last_combat_ts", 0.0))) < 15.0 else 0.0
        # v58.3 ZERO-FPS-DROP: Throttle BZ intelligence tick to 4 Hz (250ms) instead of running every frame!
        if self._cached_bz_sum is None or (now - self._last_bz_tick_ts) >= 0.25:
            self._last_bz_tick_ts = now
            bz_sum, bz_alerts = self.state.bz_intel.analyze_tick(
                lp_x=lp_x, lp_y=lp_y, zone_name=zname, eff_pvp=eff_pvp_bz,
                zone_exits=live_exits_z, players_snap=players_snap, ghosts_snap=ghosts_snap, zergs_snap=zergs_snap,
                full_nodes_cnt=fn_cnt, depleted_nodes_cnt=dn_cnt,
                session_silver=ss_val, session_start_ts=ss_ts,
                zone_lookup_fn=self.state.db.get_zone_info, cfg=cfg, now=now,
            )
            self._cached_bz_sum = bz_sum
        else:
            bz_sum, bz_alerts = self._cached_bz_sum, []
        for bal in bz_alerts:
            self.state.trigger_banner(
                bal["title"], bal["color"], bal["freq"],
                detail=bal["detail"], voice_phrase=bal["voice"],
                priority="critical", chime_kind="dismount", voice_cat=f"bz_{bal['kind']}",
            )
        caerleon_escort = bool(cfg.get("caerleon_escort_mode", False))
        bz_panic_clean = bool(
            caerleon_escort or (
                cfg.get("bz_panic_clean", True) and eff_pvp_bz in ("red", "black")
                and (any(pl.get("verdict") in ("ganker", "scout") for pl in players_snap) or bool(ghosts_snap))
            )
        )

        # Zerg Blobs Early Warning + 40s Live Velocity Trajectory Arrows!
        if cfg.get("show_zerg_blobs", True):
            for zb in zergs_snap:
                zx, zy = w2s(zb["x"], zb["y"])
                zr = zb.get("radius", 24.0) * scale
                p.setBrush(QColor(220, 38, 38, 55))
                p.setPen(QPen(QColor("#EF4444"), 2.0, Qt.DashLine))
                p.drawEllipse(QPointF(zx, zy), zr, zr)
                zvx, zvy = float(zb.get("vx", 0.0)), float(zb.get("vy", 0.0))
                if math.hypot(zvx, zvy) >= 1.5:
                    ztx, zty = w2s(float(zb["x"]) + zvx * 12.0, float(zb["y"]) + zvy * 12.0)
                    p.setPen(QPen(QColor("#FDE047"), 2.6, Qt.DashLine))
                    p.drawLine(QPointF(zx, zy), QPointF(ztx, zty))
                self._draw_pill(p, zx, zy, "🔴 ZERG BLOB", QColor("#EF4444"))

        # v54.0 Fresh Trail Footprints (shows where another player just gathered <45s ago!)
        if cfg.get("bz_fresh_footprints", True) and eff_pvp_bz in ("red", "black") and not glass_mode:
            for fp in self.state.bz_intel.get_active_footprints(now=now):
                fpx, fpy = w2s(fp["x"], fp["y"])
                if in_clip(fpx, fpy):
                    age_fp = max(0.0, now - fp["ts"])
                    a_fp = int(max(65, 220 * (1.0 - age_fp / 45.0)))
                    p.setBrush(QColor(245, 158, 11, a_fp))
                    p.setPen(QPen(QColor("#FEF08A"), 1.0))
                    p.drawEllipse(QPointF(fpx, fpy), 4.2, 4.2)

        # v54.0 Dismounted Horse Mount-Tether 9m Safety Ring (green safe -> pulsing red if >7m away!)
        if cfg.get("bz_mount_tether_ring", True) and (not self_mnt_s) and mnt_pos_s is not None and not glass_mode:
            mx_h, my_h = float(mnt_pos_s[0]), float(mnt_pos_s[1])
            d_horse = math.hypot(mx_h - lp_x, my_h - lp_y)
            if d_horse <= 18.0:
                hsx_m, hsy_m = w2s(mx_h, my_h)
                hr_px = max(12.0, 9.0 * scale)
                far_h = (d_horse > 7.0)
                p.setBrush(QColor(239, 68, 68, 36) if far_h else QColor(34, 197, 94, 24))
                p.setPen(QPen(QColor("#EF4444") if far_h else QColor("#22C55E"), 2.0 if far_h else 1.4, Qt.DashLine))
                p.drawEllipse(QPointF(hsx_m, hsy_m), hr_px, hr_px)
                if far_h:
                    self._draw_pill(p, hsx_m, hsy_m - hr_px - 6, f"🐎 حصانك {int(d_horse)}m!", QColor("#EF4444"))

        # Ambush Heatmap (hidden in Clean Millions Mode for zero radar clutter!)
        if cfg.get("show_ambush_heatmap", False) and (not clean_mil) and zid and not replay_on:
            for amb in self.state.hotspots.get_zone_ambushes(zid):
                ax, ay = w2s(amb["x"], amb["y"])
                if 0 <= ax <= w and 0 <= ay <= h:
                    rg = QRadialGradient(ax, ay, 28)
                    rg.setColorAt(0.0, QColor(239, 68, 68, 125))
                    rg.setColorAt(1.0, QColor(239, 68, 68, 0))
                    p.setPen(Qt.NoPen)
                    p.setBrush(QBrush(rg))
                    p.drawEllipse(QPointF(ax, ay), 28, 28)

        # Personal Resource Hotspots & Golden Route (hidden in Clean Millions Mode!)
        if cfg.get("show_hotspots", False) and (not clean_mil) and zid and not replay_on:
            spots = [
                _hs for _hs in self.state.hotspots.get_zone_hotspots(zid)
                if self.state.matches_resource_filter(_hs.get("kind", "hide"), int(_hs.get("best_tier", 6)), int(_hs.get("best_ench", 0)), for_arrow=False)
            ]
            for s in spots:
                sx, sy = w2s(s["x"], s["y"])
                if 0 <= sx <= w and 0 <= sy <= h:
                    rg = QRadialGradient(sx, sy, 22)
                    rg.setColorAt(0.0, QColor(250, 204, 21, 115))
                    rg.setColorAt(1.0, QColor(234, 179, 8, 0))
                    p.setPen(Qt.NoPen)
                    p.setBrush(QBrush(rg))
                    p.drawEllipse(QPointF(sx, sy), 22, 22)
            if cfg.get("show_golden_route", True) and len(spots) >= 2:
                route = self.state.hotspots.get_golden_route(zid, lp_x, lp_y)
                if len(route) >= 2:
                    p.setPen(QPen(QColor(250, 204, 21, 155), 1.8, Qt.DashLine))
                    pts = [QPointF(*w2s(rx, ry)) for rx, ry in route]
                    for i in range(len(pts) - 1):
                        p.drawLine(pts[i], pts[i + 1])

        pl_sx, pl_sy = w2s(lp_x, lp_y)

        p.setBrush(Qt.NoBrush)
        if glass_mode:
            rr85 = 85.0 * scale
            p.setPen(QPen(QColor(245, 158, 11, 90), 1.0, Qt.DotLine))
            p.drawEllipse(QPointF(pl_sx, pl_sy), rr85, rr85 * y_squash)
        else:
            if is_vendetta_theme and cfg.get("vendetta_radar_sweep", True) and shape == "circle":
                # Subtle animated Crimson Scanner Beam (pure tactical aesthetics, zero obstruction)
                sw_deg = (now * 52.0) % 360.0
                p.save()
                p.translate(pl_sx, pl_sy)
                p.rotate(sw_deg)
                sw_path = QPainterPath()
                sw_path.moveTo(0, 0)
                sw_path.arcTo(QRectF(-rad, -rad, rad * 2, rad * 2), 90.0, 34.0)
                sw_path.closeSubpath()
                sg = QLinearGradient(0, 0, -rad * 0.45, -rad * 0.85)
                sg.setColorAt(0.0, QColor(255, 42, 75, 32))
                sg.setColorAt(1.0, QColor(255, 42, 75, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(sg))
                p.drawPath(sw_path)
                p.setPen(QPen(QColor(255, 77, 109, 55), 1.1))
                p.drawLine(QPointF(0, 0), QPointF(0, -rad))
                p.restore()
                # Subtle tactical crosshairs
                p.setPen(QPen(QColor(255, 77, 109, 24), 0.9, Qt.DotLine))
                p.drawLine(QPointF(pl_sx - rad, pl_sy), QPointF(pl_sx + rad, pl_sy))
                p.drawLine(QPointF(pl_sx, pl_sy - rad), QPointF(pl_sx, pl_sy + rad))

            # v20.2 Clean Range Rings: when real map is loaded, show ONLY subtle 45m & 85m player-detection hairlines!
            has_real_map_now = bool(map_entry) if not glass_mode else False
            if has_real_map_now:
                ring_spec = (
                    (45.0, (255, 255, 255, 42), Qt.DotLine),
                    (85.0, (255, 77, 109, 95) if is_vendetta_theme else (239, 68, 68, 95), Qt.DashLine),
                )
            elif is_vendetta_theme:
                ring_spec = (
                    (45.0, (248, 250, 252, 42), Qt.DotLine),
                    (85.0, (239, 68, 68, 110), Qt.DashLine),
                )
            else:
                ring_spec = (
                    (45.0, (230, 184, 92, 55), Qt.DotLine),
                    (85.0, (239, 68, 68, 100), Qt.DashLine),
                )
            for meters, col_rgba, dash in ring_spec:
                rr = meters * scale
                if rr <= rad * 1.38:
                    p.setPen(QPen(QColor(*col_rgba), 1.1, dash))
                    p.drawEllipse(QPointF(pl_sx, pl_sy), rr, rr)
                    if rr < rad - 16:
                        p.setFont(QFont("Segoe UI", 6.6, QFont.Bold))
                        p.setPen(QColor(col_rgba[0], col_rgba[1], col_rgba[2], 150))
                        p.drawText(QRectF(pl_sx - 16, pl_sy - rr + 2, 32, 10), Qt.AlignCenter, f"{int(meters)}m")

        # v31.0 Glowing Smart Auto-Farm / Safe Visual Co-Pilot Route (① -> ② -> ③ -> ④ -> ⑤)
        af_eng = getattr(self.state, "autofarm_ref", None)
        if af_eng is not None and not replay_on:
            af_snap = af_eng.get_snapshot()
            af_route = af_snap.get("route") or []
            af_astar = af_snap.get("astar_path") or []
            # Draw smooth A* walkable terrain path (bright sky-blue solid path around lakes/cliffs!)
            # v39.0 Draw Native Albion Game-File Zone Exit Gates (`🚪`) on Radar!
            for ex_g in (af_snap.get("native_exits") or []):
                esx, esy = w2s(ex_g["x"], ex_g["y"])
                if in_clip(esx, esy):
                    p.setBrush(QColor(14, 165, 233, 185))
                    p.setPen(QPen(QColor("#E0F2FE"), 1.3))
                    p.drawEllipse(QPointF(esx, esy), 7.5, 7.5)
                    p.setFont(QFont("Segoe UI", 7.2, QFont.Bold))
                    p.setPen(QColor("#FFFFFF"))
                    p.drawText(QRectF(esx - 7, esy - 7, 14, 14), Qt.AlignCenter, "🚪")
            # v38.0 Draw Glowing Gold Stationary Anchor Ring (`📍 Anchor Spot`) on Radar!
            anc_p = af_snap.get("anchor_pos")
            if af_snap.get("running") and anc_p:
                asx, asy = w2s(anc_p[0], anc_p[1])
                ar_px = max(18.0, float(af_snap.get("anchor_radius", 32.0)) * scale)
                p.setBrush(QColor(250, 204, 21, 16))
                p.setPen(QPen(QColor(250, 204, 21, 185), 1.8, Qt.DashLine))
                p.drawEllipse(QPointF(asx, asy), ar_px, ar_px)
                if in_clip(asx, asy):
                    p.setFont(QFont("Segoe UI", 8.0, QFont.Bold))
                    p.setPen(QColor("#FDE047"))
                    p.drawText(QRectF(asx - 10, asy - 10, 20, 20), Qt.AlignCenter, "📍")
            # v36.0 Draw Full-Map Gatherer Sector Progress Dots (Green = cleared, Gold = pending!)
            if af_snap.get("running") and af_snap.get("mode") == "gather":
                for sec in (af_snap.get("sweep_sectors") or []):
                    ssx, ssy = w2s(sec["x"], sec["y"])
                    if in_clip(ssx, ssy):
                        scol = QColor(74, 222, 128, 160) if sec.get("visited_ts", 0) > 0 else QColor(250, 204, 21, 145)
                        p.setBrush(scol)
                        p.setPen(QPen(QColor(8, 10, 16, 180), 0.9))
                        p.drawEllipse(QPointF(ssx, ssy), 3.6, 3.6)
            if af_snap.get("running") and len(af_astar) >= 1:
                apts = [QPointF(pl_sx, pl_sy)] + [QPointF(*w2s(ax_w, ay_w)) for ax_w, ay_w in af_astar]
                # v49.0 Glowing Google-Maps GPS Route Polyline + Live Pure-Pursuit Carrot Dot!
                p.setPen(QPen(QColor(14, 165, 233, 120), 5.2, Qt.SolidLine, Qt.RoundCap))
                for idx_a in range(len(apts) - 1):
                    p.drawLine(apts[idx_a], apts[idx_a + 1])
                p.setPen(QPen(QColor(125, 249, 255, 240), 2.2, Qt.SolidLine, Qt.RoundCap))
                for idx_a in range(len(apts) - 1):
                    p.drawLine(apts[idx_a], apts[idx_a + 1])
                gps_c = af_snap.get("gps_carrot")
                if gps_c:
                    gcx, gcy = w2s(gps_c[0], gps_c[1])
                    p.setBrush(QColor(56, 255, 248, 245))
                    p.setPen(QPen(QColor(15, 23, 42), 1.4))
                    p.drawEllipse(QPointF(gcx, gcy), 4.2, 4.2)
            if af_snap.get("running") and af_route:
                route_col = QColor("#22D3EE") if af_snap.get("mode") == "visual_route" else QColor("#4ADE80")
                p.setPen(QPen(QColor(route_col.red(), route_col.green(), route_col.blue(), 195), 2.4, Qt.DashLine))
                prev_pt = QPointF(pl_sx, pl_sy)
                for r_i, stop in enumerate(af_route[:5], 1):
                    rx_s, ry_s = w2s(stop["x"], stop["y"])
                    cur_pt = QPointF(rx_s, ry_s)
                    p.drawLine(prev_pt, cur_pt)
                    if in_clip(rx_s, ry_s):
                        if r_i == 1:
                            pr_af = 13.0 + 2.5 * math.sin(now * 8.0)
                            p.setBrush(Qt.NoBrush)
                            p.setPen(QPen(route_col, 2.2))
                            p.drawEllipse(cur_pt, pr_af, pr_af)
                        p.setBrush(QColor(8, 12, 20, 235))
                        p.setPen(QPen(route_col, 1.5))
                        p.drawEllipse(cur_pt, 8.5, 8.5)
                        p.setFont(QFont("Segoe UI", 7.8, QFont.Black))
                        p.setPen(QColor("#FFFFFF"))
                        p.drawText(QRectF(rx_s - 8, ry_s - 8, 16, 16), Qt.AlignCenter, str(r_i))
                        p.setPen(QPen(QColor(route_col.red(), route_col.green(), route_col.blue(), 195), 2.4, Qt.DashLine))
                    prev_pt = cur_pt

        # v34.0 Live 12m Mount Anchor Tether Ring on Radar (shows exact safe combat circle around your horse!)
        with self.state.lock:
            m_pos_draw = self.state.self_mount_pos if (not self.state.self_mounted) else None
        if m_pos_draw and not replay_on:
            msx, msy = w2s(m_pos_draw[0], m_pos_draw[1])
            if in_clip(msx, msy):
                mr_px = max(14.0, 12.0 * scale)
                p.setBrush(QColor(34, 211, 238, 18))
                p.setPen(QPen(QColor(34, 211, 238, 165), 1.4, Qt.DotLine))
                p.drawEllipse(QPointF(msx, msy), mr_px, mr_px)
                p.setFont(QFont("Segoe UI", 8.0, QFont.Bold))
                p.setPen(QColor("#67E8F9"))
                p.drawText(QRectF(msx - 9, msy - 9, 18, 18), Qt.AlignCenter, "🐎")

        # v32.0 Live Red Mob AoE Danger Circles & Dropped Loot Bags on Radar
        with self.state.lock:
            dz_snap = [dict(dz) for dz in self.state.danger_zones.values() if dz.get("until", 0) > now]
            lt_snap = [dict(lt) for lt in self.state.loot_drops.values() if (now - lt.get("ts", 0)) < 45.0]
            rep_snap = [dict(rs) for rs in getattr(self.state, "repair_stations", {}).values()]
        for rs_b in rep_snap:
            rsx, rsy = w2s(rs_b["x"], rs_b["y"])
            if in_clip(rsx, rsy):
                p.setBrush(QColor(250, 204, 21, 225))
                p.setPen(QPen(QColor(15, 23, 42), 1.5))
                p.drawEllipse(QPointF(rsx, rsy), 7.5, 7.5)
                p.setFont(QFont("Segoe UI", 7.4, QFont.Bold))
                p.setPen(QColor(15, 23, 42))
                p.drawText(QRectF(rsx - 8, rsy - 8, 16, 16), Qt.AlignCenter, "🔧")
        for dz in dz_snap:
            dsx, dsy = w2s(dz["x"], dz["y"])
            if in_clip(dsx, dsy):
                dr_px = max(10.0, float(dz.get("radius", 4.5)) * scale)
                p.setBrush(QColor(239, 68, 68, 52))
                p.setPen(QPen(QColor("#FF2A4B"), 1.8, Qt.DashLine))
                p.drawEllipse(QPointF(dsx, dsy), dr_px, dr_px)
        for lt in lt_snap:
            lsx, lsy = w2s(lt["x"], lt["y"])
            if in_clip(lsx, lsy):
                p.setBrush(QColor(20, 16, 6, 220))
                p.setPen(QPen(QColor("#FACC15"), 1.3))
                p.drawEllipse(QPointF(lsx, lsy), 7.0, 7.0)
                p.setFont(QFont("Segoe UI", 7.2, QFont.Bold))
                p.setPen(QColor("#FDE047"))
                p.drawText(QRectF(lsx - 7, lsy - 7, 14, 14), Qt.AlignCenter, "💰")

        # v54.0 BURNED-GATE-AWARE MULTI-THREAT ESCAPE ARROW!
        burned_g_set = bz_sum.get("burned_gate_idxs") or set()
        gate_warn_map = bz_sum.get("neighbor_hot_gates") or {}
        if cfg.get("show_escape_route", True):
            if (now - self._last_esc_tick_ts) >= 0.22:
                self._last_esc_tick_ts = now
                self._cached_esc_route = self.state.compute_escape_route(
                    lp_x, lp_y, players_snap, mists_snap,
                    ghosts_snap=ghosts_snap, zergs_snap=zergs_snap,
                    navigator=af_nav_ref, native_exits=live_exits_z,
                    burned_gate_idxs=burned_g_set,
                )
            esc = self._cached_esc_route
            if esc:
                p.setPen(QPen(QColor(16, 185, 129, 245), 4.2, Qt.DashLine))
                prev = QPointF(pl_sx, pl_sy)
                for ex, ey in esc:
                    nxt = QPointF(*w2s(ex, ey))
                    p.drawLine(prev, nxt)
                    prev = nxt
                p.setBrush(QColor("#10B981"))
                p.setPen(QPen(QColor("#FFFFFF"), 1.8))
                p.drawEllipse(prev, 7.5, 7.5)
                p.setFont(QFont("Segoe UI", 8.2, QFont.Bold))
                p.setPen(QColor("#34D399"))
                p.drawText(QRectF(prev.x() - 52, prev.y() - 22, 104, 15), Qt.AlignCenter, "🛡️ اهرب هنا!")

        # v59.5 RARE RESPAWN MEMORY RINGS (Always shows countdown for depleted T7.1+/T8/.2-.4 jackpots!)
        _vis_respawns = [
            _r for _r in respawn_snap
            if self.state.matches_resource_filter(_r.get("kind", "hide"), int(_r.get("tier", 4)), int(_r.get("ench", 0)), for_arrow=False)
        ] if respawn_snap else []
        if _vis_respawns and (cfg.get("show_respawn_rings", False) or any(r.get("ench", 0) >= 2 or r.get("tier", 0) >= 7 for r in _vis_respawns)):
            for rsp in _vis_respawns:
                sx, sy = w2s(rsp["x"], rsp["y"])
                if in_clip(sx, sy):
                    rem = int(rsp["ready_at"] - now)
                    p.setBrush(QColor(15, 23, 42, 185))
                    p.setPen(QPen(QColor("#38BDF8"), 1.5, Qt.DotLine))
                    p.drawEllipse(QPointF(sx, sy), 11, 11)
                    p.setFont(QFont("Segoe UI", 7, QFont.Bold))
                    p.setPen(QColor("#7DD3FC"))
                    p.drawText(QRectF(sx - 24, sy - 7, 48, 14), Qt.AlignCenter, f"⏱{rem}s")

        placed_label_rects: list[QRectF] = [QRectF(pl_sx - 11, pl_sy - 11, 22, 22)]

        def _draw_micro_tag(px: float, py: float, text: str, border_col: QColor, text_col: str = "#FFFFFF", force: bool = False):
            """v20.2 Smart Anti-Collision Micro-Pill: nudges or skips overlapping labels so icons stay crystal-clear!"""
            p.setFont(self._f_micro)
            tw = p.fontMetrics().horizontalAdvance(text) + 6
            th = 12.0
            chosen = None
            for dy_try in (0.0, -24.0, 12.0):
                cand = QRectF(px - tw / 2.0, py + dy_try - th / 2.0, tw, th)
                # Keep cleanly inside frame and away from bottom footer bar
                if cand.left() < cx - rad + 4 or cand.right() > cx + rad - 4:
                    continue
                if cand.top() < cy - rad + 6 or cand.bottom() > h - 46:
                    continue
                if not any(cand.intersects(r_old) for r_old in placed_label_rects):
                    chosen = cand
                    break
            if chosen is None:
                if not force:
                    return
                chosen = QRectF(px - tw / 2.0, py - th / 2.0, tw, th)
            placed_label_rects.append(chosen.adjusted(-1, -1, 1, 1))
            p.setBrush(QColor(8, 10, 16, 224))
            p.setPen(QPen(border_col, 1.0))
            p.drawRoundedRect(chosen, 3, 3)
            p.setPen(QColor(text_col))
            p.drawText(chosen, Qt.AlignCenter, text)

        def _draw_fallback_res_badge(rx: float, ry: float, kind: str, rcol: QColor, sz: float):
            k_bg = {"hide": QColor("#9A3412"), "fiber": QColor("#166534"), "ore": QColor("#334155"),
                    "log": QColor("#713F12"), "rock": QColor("#475569")}.get(kind, QColor("#1E293B"))
            k_ltr = {"hide": "H", "fiber": "F", "ore": "O", "log": "W", "rock": "R"}.get(kind, "•")
            p.setBrush(k_bg)
            p.setPen(QPen(rcol, 1.6))
            p.drawRoundedRect(QRectF(rx - sz/2, ry - sz/2, sz, sz), 5, 5)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(QFont("Segoe UI", 8, QFont.Bold))
            p.drawText(QRectF(rx - sz/2, ry - sz/2, sz, sz), Qt.AlignCenter, k_ltr)

        res_ar_names = {"hide": "جلد", "fiber": "فايبر", "ore": "أور", "log": "خشب", "rock": "حجر"}
        show_res_names = bool(cfg.get("show_res_names", False))

        # v54.2 CRITICAL BLACK ZONE FIX: Initialize `offscreen_tags` BEFORE Exit Gates & S.A.F.E. Portal (fixes UnboundLocalError!)
        offscreen_tags = []

        # v54.0 BURNED-GATE ('❌') & OPEN-GATE ('🚪') RADAR MARKERS!
        if live_exits_z and not glass_mode:
            nearest_ex_rim = None
            for ex_idx, ex_g in enumerate(live_exits_z):
                ex_x, ex_y = float(ex_g["x"]), float(ex_g["y"])
                esx, esy = w2s(ex_x, ex_y)
                ed_m = int(math.hypot(ex_x - lp_x, ex_y - lp_y))
                is_burned_g = (ex_idx in burned_g_set)
                gw_txt = gate_warn_map.get(ex_idx, "")
                if in_clip(esx, esy):
                    p.setBrush(QColor(220, 38, 38, 230) if is_burned_g else QColor(14, 165, 233, 215))
                    p.setPen(QPen(QColor("#FEF08A") if is_burned_g else QColor("#E0F2FE"), 1.9))
                    p.drawRoundedRect(QRectF(esx - 9.5, esy - 9.5, 19, 19), 4, 4)
                    p.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
                    p.setPen(QColor("#FFFFFF"))
                    p.drawText(QRectF(esx - 9.5, esy - 9.5, 19, 19), Qt.AlignCenter, "❌" if is_burned_g else "🚪")
                    g_lbl = f"❌ {gw_txt or 'محروقة!'}" if is_burned_g else f"بوابة {ed_m}m"
                    _draw_micro_tag(esx, esy + 15, g_lbl, QColor("#EF4444") if is_burned_g else QColor("#38BDF8"), "#FEF08A" if is_burned_g else "#E0F2FE", force=is_burned_g)
                elif (not is_burned_g) and (nearest_ex_rim is None or ed_m < nearest_ex_rim[4]):
                    nearest_ex_rim = (esx, esy, "🚪بوابة آمنة", QColor("#38BDF8"), ed_m)
            if nearest_ex_rim is not None and eff_pvp_bz in ("red", "black"):
                offscreen_tags.append(nearest_ex_rim)

        # v23.0 S.A.F.E. Return Portal Beacon (Green Home Shield!)
        if safe_p_snap and not glass_mode:
            spx, spy = w2s(safe_p_snap["x"], safe_p_snap["y"])
            spd = int(math.hypot(safe_p_snap["x"] - lp_x, safe_p_snap["y"] - lp_y))
            if in_clip(spx, spy):
                p.setBrush(QColor(16, 185, 129, 210))
                p.setPen(QPen(QColor("#D1FAE5"), 2.0))
                p.drawEllipse(QPointF(spx, spy), 10.5, 10.5)
                p.setFont(QFont("Segoe UI", 8.5, QFont.Bold))
                p.setPen(QColor("#FFFFFF"))
                p.drawText(QRectF(spx - 10, spy - 10, 20, 20), Qt.AlignCenter, "🏠")
                _draw_micro_tag(spx, spy + 15, f"S.A.F.E {spd}m", QColor("#10B981"), "#D1FAE5", force=True)
            else:
                offscreen_tags.append((spx, spy, "🏠SAFE", QColor("#10B981"), spd))

        # v23.0 Surgical Focus Mode Flags
        fmode = str(cfg.get("focus_mode", "dual"))
        sfocus = str(cfg.get("single_focus", "all"))
        hide_all_res = (fmode == "fame") or (sfocus in ("mists", "tracks"))

        # 1. HARVESTABLES (v53.2: PINPOINT EXACT POSITIONS + ULTRA-CLEAR HIGH-CONTRAST RESOURCE ICONS!)
        icon_px = int((17 if glass_mode else 25) * icon_sc)
        rarity_colors = [QColor("#E2E8F0"), QColor("#22C55E"), QColor("#38BDF8"), QColor("#C084FC"), QColor("#FACC15")]
        res_kind_rim = {
            "hide":  QColor("#F97316"),
            "fiber": QColor("#4ADE80"),
            "ore":   QColor("#94A3B8"),
            "log":   QColor("#F59E0B"),
            "rock":  QColor("#E2E8F0"),
        }
        best_res, best_res_val = None, 0
        visible_res_cnt = 0
        raw_min_silver = int(cfg.get("min_silver_value", 0))
        eff_pvp_live = self.state.get_effective_pvp()
        zt_live = int(self.state.zone_tier or 5)
        min_silver = 0 if raw_min_silver <= 0 else (min(raw_min_silver, 150) if (cfg.get("auto_scale_filters", True) and not self.state.demo_mode and zt_live <= 5) else raw_min_silver)
        use_anti_overlap = bool(cfg.get("anti_overlap", False))

        filtered_harv = []
        for hitem in ([] if (hide_all_res or zvz_zero_lag) else harv_snap):
            if bz_panic_clean and hitem.get("ench", 0) < 2 and hitem.get("tier", 0) < 7:
                continue
            if hitem.get("size", 0) <= 0:
                continue
            if sfocus in ("hide", "fiber", "ore", "log", "rock") and hitem["kind"] != sfocus:
                continue
            if fmode == "money" and hitem["ench"] < 2 and hitem["tier"] < 7:
                continue
            kind, tier, ench = hitem["kind"], hitem["tier"], hitem["ench"]
            # v59.7 CRITICAL FIX: Apply AutoFarm gather cap ONLY while AutoFarm is ACTIVELY RUNNING (never silently hide T4-T8 when playing manually!)
            if af_eng is not None and getattr(af_eng, "running", False) and af_eng.cfg.get("sync_radar_with_gather", False) and af_eng.cfg.get("mode") == "gather":
                g_kinds = af_eng.cfg.get("res_kinds") or ["hide", "fiber", "ore", "log", "rock"]
                g_min = int(af_eng.cfg.get("min_res_tier", 2))
                g_max = int(af_eng.cfg.get("max_res_tier", 8))
                if kind not in g_kinds or tier < g_min or tier > g_max:
                    continue
                t_cap = int(af_eng.cfg.get("gather_tool_cap", 0))
                if t_cap >= 2 and ((ench >= 1 and tier > t_cap) or (ench == 0 and tier > t_cap + 1)):
                    continue
            else:
                if not self.state.matches_resource_filter(kind, tier, ench, for_arrow=False):
                    continue
            dist_m = math.hypot(hitem["x"] - lp_x, hitem["y"] - lp_y)
            if not cfg.get("show_zone_memory", False) and dist_m > 95:
                continue
            val = self.state.db.estimate_silver(kind, tier, ench, hitem["size"])
            if min_silver > 0 and val < min_silver and ench < 2 and tier < 7:
                continue
            sx, sy = w2s(hitem["x"], hitem["y"])
            priority_score = (val * (1.0 + ench * 0.85)) / max(12.0, dist_m)
            if priority_score > best_res_val:
                best_res_val, best_res = priority_score, dict(hitem, est_val=val, dist_m=int(dist_m))
            filtered_harv.append((val, ench, tier, dist_m, sx, sy, hitem))

        filtered_harv.sort(key=lambda t: (t[1], t[0]), reverse=True)
        placed_clusters = []
        merge_px = 4.5 if use_anti_overlap else 0.0

        for val, ench, tier, dist_m, sx, sy, hitem in filtered_harv:
            if not in_clip(sx, sy):
                if self.state.matches_resource_filter(hitem["kind"], tier, ench, for_arrow=True):
                    r_ar = res_ar_names.get(hitem["kind"], hitem["kind"])
                    offscreen_tags.append((sx, sy, f"💎{r_ar} {tier}.{ench}" if ench > 0 else f"⛏️{r_ar} T{tier}", rarity_colors[min(4, ench)], int(dist_m)))
                continue
            merged = False
            if merge_px > 0:
                for cl in placed_clusters:
                    if math.hypot(sx - cl["sx"], sy - cl["sy"]) < merge_px:
                        cl["cnt"] += 1
                        cl["val"] += val
                        merged = True
                        break
            if not merged:
                placed_clusters.append({"sx": sx, "sy": sy, "val": val, "cnt": 1, "ench": ench, "tier": tier, "hitem": hitem})

        # v17.0 GLOWING RESOURCE CLUSTER RINGS (Shows grouped resource hotspots + total Europe Silver!)
        if cfg.get("show_resource_clusters", False) and (not clean_mil) and not glass_mode:
            for cl in placed_clusters:
                if cl["cnt"] >= 2 and (cl["ench"] >= 1 or cl["tier"] >= 5 or cl["val"] >= 2000):
                    csx, csy = cl["sx"], cl["sy"]
                    c_col = rarity_colors[min(4, cl["ench"])]
                    c_fill = QColor(c_col)
                    c_fill.setAlpha(30)
                    c_rim = QColor(c_col)
                    c_rim.setAlpha(155)
                    p.setBrush(c_fill)
                    p.setPen(QPen(c_rim, 1.4, Qt.DashLine))
                    c_rad = max(20.0, icon_px * 0.95)
                    p.drawEllipse(QPointF(csx, csy), c_rad, c_rad)

        pro_sniper = bool(cfg.get("pro_sniper_mode", False))
        for cl in reversed(placed_clusters):
            sx, sy, hitem = cl["sx"], cl["sy"], cl["hitem"]
            kind, tier, ench = hitem["kind"], hitem["tier"], hitem["ench"]
            cl_val = int(cl["val"])
            visible_res_cnt += 1
            rcol = rarity_colors[min(4, ench)]

            # v53.2 ULTRA-CLEAR PINPOINT RESOURCES: High-contrast obsidian halo + exact ground pin + crisp icon!
            is_jackpot = (ench >= 1) or (tier >= 6) or (cl_val >= 2500)
            near_center = math.hypot(sx - pl_sx, sy - pl_sy) < 12.0
            cur_px = int(icon_px * (1.24 if ench >= 2 else (1.14 if ench == 1 else (0.76 if (pro_sniper and not is_jackpot) else 1.02))))
            rim_col = rcol if ench >= 1 else res_kind_rim.get(kind, QColor("#E2E8F0"))
            if ench >= 1:
                aura_c = QColor(rcol)
                aura_c.setAlpha(58 if ench >= 2 else 36)
                p.setPen(Qt.NoPen)
                p.setBrush(aura_c)
                p.drawEllipse(QPointF(sx, sy), cur_px * 0.80, cur_px * 0.80)
                ph = 18 + ench * 5
                lg = QLinearGradient(sx, sy, sx, sy - ph)
                c0, c1 = QColor(rcol), QColor(rcol)
                c0.setAlpha(205)
                c1.setAlpha(0)
                lg.setColorAt(0.0, c0)
                lg.setColorAt(1.0, c1)
                p.setBrush(QBrush(lg))
                p.drawRect(QRectF(sx - 2.6, sy - ph, 5.2, ph))
                p.setBrush(QColor(6, 8, 14, 238))
                p.setPen(QPen(rcol, 2.5 if ench >= 2 else 1.9))
                p.drawEllipse(QPointF(sx, sy), cur_px * 0.60, cur_px * 0.60)
            else:
                p.setBrush(QColor(6, 8, 14, 224))
                p.setPen(QPen(rim_col, 1.65))
                p.drawEllipse(QPointF(sx, sy), cur_px * 0.54, cur_px * 0.54)

            pm = self.state.db.get_resource_pixmap(kind, tier, ench)
            if pm:
                p.drawPixmap(QRectF(sx - cur_px / 2, sy - cur_px / 2, cur_px, cur_px), pm, QRectF(pm.rect()))
            else:
                _draw_fallback_res_badge(sx, sy, kind, rim_col, cur_px * 0.9)

            p.setBrush(rim_col)
            p.setPen(QPen(QColor("#020617"), 0.9))
            p.drawEllipse(QPointF(sx, sy), 2.1, 2.1)

            # Skip tag if sitting right on top of player's center arrow
            if near_center and ench < 2:
                continue

            if cl["cnt"] > 1:
                base_c = f"{tier}.{ench}×{cl['cnt']}" if ench > 0 else f"T{tier}×{cl['cnt']}"
                t_txt = f"{base_c}•{cl_val//1000}K" if (cl_val >= 2000 and not glass_mode) else base_c
            else:
                t_txt = f"{tier}.{ench}" if ench > 0 else f"T{tier}"
                if show_res_names:
                    t_txt = f"{res_ar_names.get(kind, '')} {t_txt}"
                if cl_val >= 4000 and not glass_mode:
                    t_txt += f"•{cl_val//1000}K"
                elif cfg.get("show_count", True) and hitem["size"] > 1 and not glass_mode:
                    t_txt += f"×{hitem['size']}"
            if (not glass_mode) or ench >= 1 or tier >= 6 or cl["cnt"] > 1:
                _draw_micro_tag(sx, sy + cur_px / 2 + 5, t_txt, rcol, "#FFFFFF", force=(ench >= 1))

        # v60.3 INCLUDE LIVING RESOURCES (T5.2 / T6.2 / T7 / T8 HIDE ANIMALS!) in Golden Laser (`best_res`) & Smart Loot Route!
        _top_living_res_draw: list[dict] = []
        if cfg.get("show_living_resources", True) and not hide_all_res and not zvz_zero_lag:
            for _lm in mobs_snap:
                if _lm.get("cat") != "living_res":
                    continue
                _lrk = str(_lm.get("res_kind") or "hide")
                _lt = int(_lm.get("tier") or 4)
                _le = int(_lm.get("ench") or 0)
                if not self.state.matches_resource_filter(_lrk, _lt, _le, for_arrow=False):
                    continue
                _lx, _ly = float(_lm.get("dx", _lm["x"])), float(_lm.get("dy", _lm["y"]))
                _ld = math.hypot(_lx - lp_x, _ly - lp_y)
                if _ld > 95.0:
                    continue
                _est_sz = 10 if float(_lm.get("max_hp", 0)) >= 4000 else 5
                _lval = self.state.db.estimate_silver(_lrk, _lt, _le, _est_sz)
                _lsx, _lsy = w2s(_lx, _ly)
                _lprio = (_lval * (1.0 + _le * 1.1)) / max(10.0, _ld)
                if _lprio > best_res_val:
                    best_res_val = _lprio
                    best_res = {"kind": _lrk, "tier": _lt, "ench": _le, "x": _lx, "y": _ly, "size": _est_sz, "est_val": _lval, "dist_m": int(_ld), "living": True}
                if _le >= 1 or _lt >= 7:
                    filtered_harv.append((_lval, _le, _lt, _ld, _lsx, _lsy, {"kind": _lrk, "tier": _lt, "ench": _le, "x": _lx, "y": _ly, "size": _est_sz}))
                    _top_living_res_draw.append({"m": _lm, "rk": _lrk, "tier": _lt, "ench": _le, "sx": _lsx, "sy": _lsy, "dist": int(_ld), "val": _lval})

        # v59.5 SMART LOOT ROUTE (1 -> 2 -> 3 Golden Loop across top high-value nodes!) + Safe-to-Dismount Indicator!
        if cfg.get("show_smart_loot_route", True) and not bz_panic_clean and len(filtered_harv) >= 2:
            top_nodes = [h_t for h_t in filtered_harv if h_t[1] >= 1 or h_t[2] >= 7 or h_t[0] >= 5000][:6]
            if len(top_nodes) >= 2:
                route_pts = []
                rem_pts = list(top_nodes)
                cur_x, cur_y = lp_x, lp_y
                for _step_i in range(min(3, len(rem_pts))):
                    best_idx = min(range(len(rem_pts)), key=lambda ii: math.hypot(rem_pts[ii][6]["x"] - cur_x, rem_pts[ii][6]["y"] - cur_y))
                    chosen_n = rem_pts.pop(best_idx)
                    route_pts.append(chosen_n)
                    cur_x, cur_y = chosen_n[6]["x"], chosen_n[6]["y"]
                prev_pt = QPointF(pl_sx, pl_sy)
                p.setPen(QPen(QColor(250, 204, 21, 185), 2.1, Qt.DashLine))
                for step_num, (_, _, _, _, rsx, rsy, _) in enumerate(route_pts, 1):
                    nxt_pt = QPointF(rsx, rsy)
                    p.drawLine(prev_pt, nxt_pt)
                    if in_clip(rsx, rsy):
                        p.setBrush(QColor("#FACC15"))
                        p.setPen(QPen(QColor("#0F172A"), 1.3))
                        p.drawEllipse(QPointF(rsx + 10, rsy - 10), 6.5, 6.5)
                        p.setFont(QFont("Segoe UI", 6.8, QFont.Black))
                        p.drawText(QRectF(rsx + 3.5, rsy - 16.5, 13, 13), Qt.AlignCenter, str(step_num))
                    prev_pt = nxt_pt

        if cfg.get("show_jackpot_laser", True) and best_res and not bz_panic_clean:
            bx, by = w2s(best_res["x"], best_res["y"])
            p.setPen(QPen(QColor(250, 204, 21, 225), 2.3, Qt.DashLine))
            p.drawLine(QPointF(pl_sx, pl_sy), QPointF(bx, by))
            pulse_r = icon_px * 0.72 + 2.5 * math.sin(now * 6.0)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#F5D58B"), 2.0))
            p.drawEllipse(QPointF(bx, by), pulse_r, pulse_r)
            safe_dism_lbl = "✅آمن تنزل" if (not players_snap and not ghosts_snap) else f"⚠️{len(players_snap)} في 85m"
            if in_clip(bx, by):
                _draw_micro_tag(bx, by - 16, safe_dism_lbl, QColor("#22C55E") if not players_snap else QColor("#F59E0B"), "#DCFCE7" if not players_snap else "#FEF08A")
            r_ar_b = res_ar_names.get(best_res["kind"], best_res["kind"])
            rt_b = f"T{best_res['tier']}.{best_res['ench']}" if best_res["ench"] > 0 else f"T{best_res['tier']}"
            rdir_b = compute_direction_label(best_res["x"] - lp_x, best_res["y"] - lp_y, angle_deg, flip_x)
            self.state.hud_top_resource_line = f"💎 أهم مورد: {r_ar_b} {rt_b} ({best_res.get('dist_m', 0)}m {rdir_b}) • {safe_dism_lbl}"

        with self.state.lock:
            _c_deps = [cd for cd in getattr(self.state, "competitor_depletions", []) if (now - cd[0]) <= 40.0]
        if len(_c_deps) >= 3 and eff_pvp_bz in ("red", "black") and not bz_panic_clean:
            ax_d = sum(c[1] for c in _c_deps) / len(_c_deps)
            ay_d = sum(c[2] for c in _c_deps) / len(_c_deps)
            opp_x, opp_y = lp_x - (ax_d - lp_x), lp_y - (ay_d - lp_y)
            osx, osy = w2s(opp_x, opp_y)
            p.setPen(QPen(QColor("#F59E0B"), 2.0, Qt.DotLine))
            p.drawLine(QPointF(pl_sx, pl_sy), QPointF(osx, osy))
            if in_clip(osx, osy):
                _draw_micro_tag(osx, osy, "⛏️منافس وراك•لف هنا", QColor("#F59E0B"), "#FEF08A")
        elif zid:
            # v61.6 STRICT PER-RESOURCE MATRIX FILTER: NEVER show a saved Hotspot (like ⭐T6.1) above your selected tier/spec!
            z_spots = [
                _zs for _zs in self.state.hotspots.get_zone_hotspots(zid)
                if self.state.matches_resource_filter(_zs.get("kind", "hide"), int(_zs.get("best_tier", 6)), int(_zs.get("best_ench", 0)), for_arrow=True)
            ]
            if z_spots:
                top_hs = max(z_spots, key=lambda s: (s.get("best_ench", 0) * 10 + s.get("best_tier", 0), -math.hypot(s["x"] - lp_x, s["y"] - lp_y)))
                hd = int(math.hypot(top_hs["x"] - lp_x, top_hs["y"] - lp_y))
                hdir = compute_direction_label(top_hs["x"] - lp_x, top_hs["y"] - lp_y, angle_deg, flip_x)
                hsx, hsy = w2s(top_hs["x"], top_hs["y"])
                _hs_ar = res_ar_names.get(top_hs.get("kind", "hide"), "")
                offscreen_tags.append((hsx, hsy, f"⭐{_hs_ar} {top_hs.get('best_tier',6)}.{top_hs.get('best_ench',0)}", QColor("#F5D58B"), hd))
                self.state.hud_top_resource_line = f"⭐ Hotspot: {_hs_ar} T{top_hs.get('best_tier',6)}.{top_hs.get('best_ench',0)} ({hd}m {hdir})"

        # 2. LIVING RESOURCE MOBS (v59.7: Always shown when resources active, even if combat mobs are hidden!)
        if cfg.get("show_living_resources", True):
            for m in mobs_snap:
                if m.get("cat") != "living_res":
                    continue
                rk = m.get("res_kind") or "hide"
                tier = int(m.get("tier") or 4)
                ench = int(m.get("ench") or 0)
                if ench >= 1 or tier >= 7:
                    continue  # Drawn ON TOP of Mists/Dungeons/Mobs with glowing pillar in v60.3!
                if not self.state.matches_resource_filter(rk, tier, ench, for_arrow=False):
                    continue
                mx_d, my_d = m.get("dx", m["x"]), m.get("dy", m["y"])
                sx, sy = w2s(mx_d, my_d)
                if not in_clip(sx, sy):
                    if self.state.matches_resource_filter(rk, tier, ench, for_arrow=True):
                        r_ar_l = res_ar_names.get(rk, rk)
                        offscreen_tags.append((sx, sy, f"🦌{r_ar_l} T{tier}", rarity_colors[min(4, ench)], int(math.hypot(m["x"] - lp_x, m["y"] - lp_y))))
                    continue
                visible_res_cnt += 1
                rcol = rarity_colors[min(4, ench)]
                l_rim = rcol if ench >= 1 else res_kind_rim.get(rk, QColor("#F97316"))
                p.setBrush(QColor(6, 8, 14, 228))
                p.setPen(QPen(l_rim, 2.0 if ench >= 1 else 1.7, Qt.DashLine))
                p.drawEllipse(QPointF(sx, sy), icon_px * 0.60, icon_px * 0.60)
                pm = self.state.db.get_resource_pixmap(rk, tier, ench)
                if pm:
                    p.drawPixmap(QRectF(sx - icon_px / 2, sy - icon_px / 2, icon_px, icon_px), pm, QRectF(pm.rect()))
                else:
                    _draw_fallback_res_badge(sx, sy, rk, l_rim, icon_px * 0.9)
                p.setBrush(l_rim)
                p.setPen(QPen(QColor("#020617"), 0.9))
                p.drawEllipse(QPointF(sx, sy), 2.1, 2.1)
                r_ar_l = res_ar_names.get(rk, "") if cfg.get("show_map_labels", True) else ""
                t_txt = f"{r_ar_l} {tier}.{ench}".strip() if ench > 0 else f"{r_ar_l} T{tier}".strip()
                _draw_micro_tag(sx, sy + icon_px / 2 + 5, t_txt, rcol)

        # 3. FISHING, CAGES, MISTS (Long-Range Beacon!), DUNGEONS, CHESTS (100% Clear Arabic Labels!)
        show_lbls = bool(cfg.get("show_map_labels", True)) and not glass_mode
        best_special = None  # (priority_score, text, color) for Active Target Lock!

        if cfg.get("show_fishing", True):
            fpm = self.state.db.get_icon_pixmap("fish")
            for fz in fish_snap:
                sx, sy = w2s(fz["x"], fz["y"])
                if in_clip(sx, sy):
                    if fpm:
                        p.drawPixmap(QRectF(sx - 12, sy - 12, 24, 24), fpm, QRectF(fpm.rect()))
                    if show_lbls:
                        _draw_micro_tag(sx, sy + 15, "🐟 سمك", QColor("#38BDF8"), "#BAE6FD")

        if cfg.get("show_wisp_cages", True):
            cpm = self.state.db.get_icon_pixmap("cage")
            for cg in cages_snap:
                sx, sy = w2s(cg["x"], cg["y"])
                if in_clip(sx, sy):
                    if cpm:
                        p.drawPixmap(QRectF(sx - 12, sy - 12, 24, 24), cpm, QRectF(cpm.rect()))
                    if show_lbls:
                        _draw_micro_tag(sx, sy + 15, "🧚 قفص ويسب", QColor("#A855F7"), "#E9D5FF")

        if cfg.get("show_mists", True):
            mist_meta = {
                0: ("🌫️ ميست", QColor("#E2E8F0")),
                1: ("🌫️ ميست .1", QColor("#22C55E")),
                2: ("🌫️ ميست نادرة .2", QColor("#38BDF8")),
                3: ("🌫️ ميست ملحمية .3", QColor("#C084FC")),
                4: ("🌫️ ميست أسطورية .4", QColor("#FACC15")),
            }
            for m in mists_snap:
                is_ab = bool(m.get("abbey"))
                if is_ab and not cfg.get("show_abbey", True):
                    continue
                men = min(4, max(0, int(m.get("ench", 0))))
                if is_ab:
                    mlbl, mcol = ("✨ Knightfall Abbey", QColor("#FACC15"))
                else:
                    base_m, mcol = mist_meta[men]
                    sub_m = " ديو" if m.get("duo") else (" موارد" if m.get("res_wisp") else " سولو")
                    mlbl = f"{base_m}{sub_m}"
                mdist = int(math.hypot(m["x"] - lp_x, m["y"] - lp_y))
                sx, sy = w2s(m["x"], m["y"])

                # Track best Abbey / Rare-Epic-Legendary Mist for Active Target Lock!
                if is_ab or men >= 2:
                    m_sc = 500000 if is_ab else (120000 + men * 60000 - mdist * 200)
                    if not best_special or m_sc > best_special[0]:
                        mdir_l = compute_direction_label(m["x"] - lp_x, m["y"] - lp_y, angle_deg, flip_x)
                        best_special = (m_sc, f"✨ {mlbl} ({mdist}m {mdir_l})", mcol)

                if not in_clip(sx, sy):
                    if is_ab or men >= 1:
                        offscreen_tags.append((sx, sy, "✨ABBEY" if is_ab else f"🌫️مست.{men}", mcol, mdist))
                    continue

                # Glowing beacon line from center for Abbey or Epic/Legendary Mist (.3/.4)!
                if is_ab or men >= 3:
                    p.setPen(QPen(mcol, 2.0, Qt.DashLine))
                    p.drawLine(QPointF(pl_sx, pl_sy), QPointF(sx, sy))
                    pr = 18.0 + 3.0 * math.sin(now * 6.5)
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(mcol, 2.0))
                    p.drawEllipse(QPointF(sx, sy), pr, pr)

                iname = "mists_abbey" if is_ab else f"mist_{men}"
                mpm = self.state.db.get_icon_pixmap(iname)
                if mpm:
                    p.drawPixmap(QRectF(sx - 16, sy - 16, 32, 32), mpm, QRectF(mpm.rect()))
                _draw_micro_tag(sx, sy + 19, mlbl, mcol, "#FFFFFF")

        if cfg.get("show_dungeons", True):
            dung_meta = {
                "solo":     ("🟢 سولو دنجن",  QColor("#22C55E")),
                "group":    ("🔵 جروب دنجن",  QColor("#38BDF8")),
                "corrupt":  ("🔥 كورابتد 1v1", QColor("#F97316")),
                "hellgate": ("👹 هيلجيت",     QColor("#EF4444")),
                "static":   ("🏛️ دنجن ثابت",  QColor("#EAB308")),
                "avalon":   ("🌀 طريق أفالون", QColor("#06B6D4")),
                "raid":     ("⚔️ أفالون ريد", QColor("#FACC15")),
            }
            for dg in dung_snap:
                dk = dg.get("kind", "solo")
                if dk in ("solo", "group", "corrupt", "hellgate") and not cfg.get(f"dung_{dk}", True):
                    continue
                den = min(4, max(0, int(dg.get("ench", 0))))
                base_lbl, base_col = dung_meta.get(dk, ("⚔️ دنجن", QColor("#22C55E")))
                # v30.1: Keep Group Dungeon ring unmistakably BLUE (#38BDF8) even at .1 (never green like Solo!),
                # only tinting the ring purple/gold for .3/.4 epic/legendary!
                if dk == "group":
                    dcol = rarity_colors[den] if den >= 3 else base_col
                elif dk == "solo":
                    dcol = rarity_colors[den] if den >= 2 else base_col
                else:
                    dcol = base_col
                sx, sy = w2s(dg["x"], dg["y"])
                if not in_clip(sx, sy):
                    if den >= 2 or dk in ("avalon", "raid", "hellgate"):
                        offscreen_tags.append((sx, sy, f"{base_lbl}.{den}" if den > 0 else base_lbl, dcol, int(math.hypot(dg["x"] - lp_x, dg["y"] - lp_y))))
                    continue
                p.setBrush(QColor(8, 10, 16, 200))
                p.setPen(QPen(dcol, 2.0))
                p.drawEllipse(QPointF(sx, sy), 14.5, 14.5)
                ename = "corrupt" if dk == "corrupt" else ("hellgate" if dk == "hellgate" else (f"group_{den}" if dk == "group" else (f"dungeon_{den}" if dk == "solo" else "")))
                dpm = self.state.db.get_icon_pixmap(ename) if ename else None
                if dpm:
                    p.drawPixmap(QRectF(sx - 13, sy - 13, 26, 26), dpm, QRectF(dpm.rect()))
                else:
                    p.setFont(QFont("Segoe UI", 10, QFont.Bold))
                    p.setPen(dcol)
                    emj = "🌀" if dk == "avalon" else ("🏛️" if dk == "static" else "⚔️")
                    p.drawText(QRectF(sx - 13, sy - 13, 26, 26), Qt.AlignCenter, emj)
                dlbl = f"{base_lbl} .{den}" if den > 0 else base_lbl
                _draw_micro_tag(sx, sy + 18, dlbl, dcol, force=True)

        if cfg.get("show_chests", True):
            chest_meta = {
                "green": ("📦 صندوق أخضر", QColor("#22C55E")),
                "blue": ("📦 صندوق أزرق", QColor("#38BDF8")),
                "rare": ("📦 صندوق نادر", QColor("#C084FC")),
                "legendary": ("📦 صندوق أسطوري", QColor("#FACC15")),
            }
            for ch in chests_snap:
                rar = ch.get("rarity", "green")
                if not cfg.get(f"chest_{rar}", True):
                    continue
                clbl, ccol = chest_meta.get(rar, ("📦 صندوق", QColor("#22C55E")))
                cdist = int(math.hypot(ch["x"] - lp_x, ch["y"] - lp_y))
                sx, sy = w2s(ch["x"], ch["y"])

                if rar in ("rare", "legendary"):
                    c_sc = 320000 if rar == "legendary" else 180000
                    if not best_special or c_sc > best_special[0]:
                        cdir_l = compute_direction_label(ch["x"] - lp_x, ch["y"] - lp_y, angle_deg, flip_x)
                        best_special = (c_sc, f"{clbl} ({cdist}m {cdir_l})", ccol)

                if not in_clip(sx, sy):
                    offscreen_tags.append((sx, sy, "📦أسطوري" if rar == "legendary" else ("📦نادر" if rar == "rare" else "📦صندوق"), ccol, cdist))
                    continue
                chpm = self.state.db.get_icon_pixmap(rar)
                if chpm:
                    p.drawPixmap(QRectF(sx - 16, sy - 16, 32, 32), chpm, QRectF(chpm.rect()))
                tag_c = f"{clbl} ⚡مفتوح" if ch.get("contested") else clbl
                if show_lbls or ch.get("contested") or rar in ("rare", "legendary"):
                    _draw_micro_tag(sx, sy + 19, tag_c, QColor("#EF4444") if ch.get("contested") else ccol)

        # 4. COMBAT MOBS & BOSSES (Drawn CLEANLY ON TOP with distinct unmistakable shapes!)
        visible_mob_cnt = 0
        if cfg.get("show_mobs", True) and not zvz_zero_lag and not bz_panic_clean:
            best_fame_mob, clusters, _ = self.state.compute_fame_clusters(mobs_snap, players_snap)
            if cfg.get("fame_hunter_mode", True) and cfg.get("show_aoe_clusters", True):
                for cl in clusters:
                    csx, csy = w2s(cl["x"], cl["y"])
                    if in_clip(csx, csy):
                        r_cl = max(20.0, 16 * scale * 0.52)
                        p.setBrush(QColor(34, 197, 94, 26))
                        p.setPen(QPen(QColor("#4ADE80"), 1.5, Qt.DashLine))
                        p.drawEllipse(QPointF(csx, csy), r_cl, r_cl)
                        _draw_micro_tag(csx, csy - r_cl - 6, f"⚡{cl['count']}•{cl['fame']//1000}K", QColor("#4ADE80"), "#BBF7D0")

            if cfg.get("fame_hunter_mode", True) and cfg.get("show_fame_laser", True) and best_fame_mob and best_fame_mob.get("eff_fame", 0) >= 900:
                fx, fy = w2s(best_fame_mob["x"], best_fame_mob["y"])
                p.setPen(QPen(QColor(74, 222, 128, 175), 1.8, Qt.DashDotLine))
                p.drawLine(QPointF(pl_sx, pl_sy), QPointF(fx, fy))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor("#4ADE80"), 1.8))
                p.drawEllipse(QPointF(fx, fy), 13.5, 13.5)

            for m in mobs_snap:
                cat = m.get("cat", "standard")
                if cat == "living_res":
                    continue
                if (cat == "mist_boss" and not cfg.get("mob_mist_bosses", True)) or (cat == "drone" and not cfg.get("mob_drones", True)):
                    continue
                if (cat == "boss" and not cfg.get("mob_boss", True)) or (cat == "miniboss" and not cfg.get("mob_miniboss", True)):
                    continue
                if (cat == "champion" and not cfg.get("mob_champion", True)) or (cat not in ("mist_boss", "drone", "boss", "miniboss", "champion") and not cfg.get("mob_normal", True)):
                    continue
                ef = m.get("eff_fame", 0)
                raw_fmin = int(cfg.get("fame_min", 4500))
                af_active_fame = bool(af_eng is not None and af_eng.running and af_eng.cfg.get("mode") in ("fame", "hybrid", "visual_route"))
                # v32.0: NEVER hide Yellow-Zone / Safe-Zone mobs (or any Auto-Farm targets) behind a 350 fame cutoff!
                if af_active_fame or (cfg.get("auto_scale_filters", True) and not self.state.demo_mode and (eff_pvp_live in ("safe", "yellow") or zt_live <= 5)):
                    eff_fmin = 0
                else:
                    eff_fmin = raw_fmin
                if clean_mil and (af_eng is None or not af_eng.running) and cat not in ("mist_boss", "drone", "boss", "miniboss", "champion") and m.get("ench", 0) < 1 and ef < 3500:
                    continue
                if cfg.get("fame_hunter_mode", True) and eff_fmin > 0 and ef < eff_fmin and cat not in ("mist_boss", "drone", "boss", "miniboss", "champion"):
                    continue

                mx_d, my_d = m.get("dx", m["x"]), m.get("dy", m["y"])
                sx, sy = w2s(mx_d, my_d)
                dist_m = int(math.hypot(m["x"] - lp_x, m["y"] - lp_y))
                if not in_clip(sx, sy):
                    if cat in ("mist_boss", "boss") or ef >= 15000:
                        offscreen_tags.append((sx, sy, f"🔥{ef//1000}K", QColor("#FACC15"), dist_m))
                    continue

                visible_mob_cnt += 1
                # v54.0 12m Hostile Mob Aggro Ring in Red/Black (never pull mob combat while gathering .2/.3!)
                if cfg.get("bz_mob_aggro_rings", True) and eff_pvp_bz in ("red", "black") and not glass_mode and dist_m <= 42:
                    ar_px = max(10.0, 12.0 * scale)
                    p.setBrush(QColor(239, 68, 68, 16))
                    p.setPen(QPen(QColor(239, 68, 68, 88), 1.0, Qt.DotLine))
                    p.drawEllipse(QPointF(sx, sy), ar_px, ar_px)
                is_boss = cat in ("boss", "miniboss")
                is_champ = cat == "champion" or m.get("ench", 0) >= 1 or ef >= 8000

                mpm = self.state.db.get_icon_pixmap(m["icon"]) if m.get("icon") else None
                if mpm:
                    sz = int(28 * icon_sc)
                    p.drawPixmap(QRectF(sx - sz / 2, sy - sz / 2, sz, sz), mpm, QRectF(mpm.rect()))
                    _draw_micro_tag(sx, sy + sz / 2 + 6, f"🐉{ef//1000}K", QColor("#FACC15"), "#FDE047")
                elif is_boss:
                    p.setBrush(QColor("#991B1B"))
                    p.setPen(QPen(QColor("#FCA5A5"), 1.8))
                    p.drawEllipse(QPointF(sx, sy), 9.5, 9.5)
                    p.setPen(QColor("#FFFFFF"))
                    p.setFont(QFont("Segoe UI", 8, QFont.Bold))
                    p.drawText(QRectF(sx - 9, sy - 9, 18, 18), Qt.AlignCenter, "💀")
                    _draw_micro_tag(sx, sy + 14, f"بوس {ef//1000}K", QColor("#EF4444"), "#FCA5A5")
                elif is_champ:
                    poly = QPolygonF([QPointF(sx, sy - 9), QPointF(sx + 8, sy), QPointF(sx, sy + 9), QPointF(sx - 8, sy)])
                    p.setBrush(QColor("#D97706"))
                    p.setPen(QPen(QColor("#FEF08A"), 1.6))
                    p.drawPolygon(poly)
                    if ef >= 1000:
                        _draw_micro_tag(sx, sy + 13, f"★{ef//1000}K", QColor("#FACC15"), "#FEF08A")
                elif ef >= 900:
                    # Good-Fame Combat Mob (Clear Emerald Sword Badge + Exact Fame!)
                    p.setBrush(QColor(22, 34, 24, 230))
                    p.setPen(QPen(QColor("#4ADE80"), 1.6))
                    p.drawEllipse(QPointF(sx, sy), 8.0, 8.0)
                    p.setPen(QColor("#86EFAC"))
                    p.setFont(QFont("Segoe UI", 8, QFont.Bold))
                    p.drawText(QRectF(sx - 8, sy - 8, 16, 16), Qt.AlignCenter, "⚔")
                    _draw_micro_tag(sx, sy + 12, f"+{ef/1000:.1f}K" if ef < 10000 else f"+{ef//1000}K", QColor("#22C55E"), "#BBF7D0")
                else:
                    # Low-Fame Trash Mob: subtle muted dot so it NEVER distracts from real Fame!
                    p.setBrush(QColor(130, 115, 100, 145))
                    p.setPen(QPen(QColor(50, 42, 34, 180), 1.0))
                    p.drawEllipse(QPointF(sx, sy), 3.6, 3.6)

                if cfg.get("show_hp_bars", True) and (is_boss or is_champ) and m.get("max_hp", 0) > 0:
                    self._draw_hp_bar(p, sx, sy - 13, 22, m.get("hp", 0) / m["max_hp"], QColor("#F59E0B"))
                if m.get("contested"):
                    _draw_micro_tag(sx, sy - 18, "⚠️مضروب!", QColor("#EF4444"), "#FCA5A5", force=True)
                if (cfg.get("show_mob_aoe_leash", True) and (is_boss or is_champ or cat == "mist_boss")
                        and m.get("max_hp", 0) > 0 and m.get("hp", m["max_hp"]) < m["max_hp"] * 0.96):
                    sp_sx, sp_sy = w2s(float(m.get("spawn_x", m["x"])), float(m.get("spawn_y", m["y"])))
                    lr_px = max(24.0, 26.0 * scale)
                    p.setBrush(Qt.NoBrush)
                    p.setPen(QPen(QColor(56, 189, 248, 125), 1.4, Qt.DashLine))
                    p.drawEllipse(QPointF(sp_sx, sp_sy), lr_px, lr_px)

        # v59.5 PRE-VISUAL AoE DANGER CIRCLES (Mob & Enemy Casts BEFORE red ground telegraph hits!)
        if cfg.get("show_mob_aoe_leash", True):
            with self.state.lock:
                _dz_snap = [dict(dz) for dz in self.state.danger_zones.values() if dz.get("until", 0.0) > now]
            for dz in _dz_snap:
                dzx, dzy = w2s(float(dz["x"]), float(dz["y"]))
                dzr = max(10.0, float(dz.get("radius", 5.2)) * scale)
                if in_clip(dzx, dzy):
                    p.setBrush(QColor(239, 68, 68, 62))
                    p.setPen(QPen(QColor("#FF2A4B"), 2.2))
                    p.drawEllipse(QPointF(dzx, dzy), dzr, dzr)
                    if math.hypot(float(dz["x"]) - lp_x, float(dz["y"]) - lp_y) <= float(dz.get("radius", 5.2)) + 3.5:
                        _draw_micro_tag(dzx, dzy - dzr - 6, "⚡تفادى!", QColor("#EF4444"), "#FEF08A", force=True)

        # v60.3 HIGH-PRIORITY ENCHANTED & T7-T8 LIVING RESOURCES (Hide T5.2 / T6.2 / T7+ Drawn ON TOP with Light Pillar & Forced Label!)
        if _top_living_res_draw and not bz_panic_clean:
            for _tlr in _top_living_res_draw:
                sx, sy = _tlr["sx"], _tlr["sy"]
                rk, tier, ench = _tlr["rk"], _tlr["tier"], _tlr["ench"]
                rcol = rarity_colors[min(4, ench)]
                if not in_clip(sx, sy):
                    if self.state.matches_resource_filter(rk, tier, ench, for_arrow=True):
                        r_ar_l = res_ar_names.get(rk, rk)
                        offscreen_tags.append((sx, sy, f"🦌{r_ar_l} {tier}.{ench}" if ench > 0 else f"🦌{r_ar_l} T{tier}", rcol, _tlr["dist"]))
                    continue
                visible_res_cnt += 1
                cur_px_l = int(icon_px * (1.30 if ench >= 2 else 1.18))
                aura_l = QColor(rcol)
                aura_l.setAlpha(72 if ench >= 2 else 46)
                p.setPen(Qt.NoPen)
                p.setBrush(aura_l)
                p.drawEllipse(QPointF(sx, sy), cur_px_l * 0.86, cur_px_l * 0.86)
                ph_l = 20 + ench * 6
                lg_l = QLinearGradient(sx, sy, sx, sy - ph_l)
                c0_l, c1_l = QColor(rcol), QColor(rcol)
                c0_l.setAlpha(225)
                c1_l.setAlpha(0)
                lg_l.setColorAt(0.0, c0_l)
                lg_l.setColorAt(1.0, c1_l)
                p.setBrush(QBrush(lg_l))
                p.drawRect(QRectF(sx - 3.0, sy - ph_l, 6.0, ph_l))
                p.setBrush(QColor(6, 8, 14, 242))
                p.setPen(QPen(rcol, 2.6 if ench >= 2 else 2.0))
                p.drawEllipse(QPointF(sx, sy), cur_px_l * 0.62, cur_px_l * 0.62)
                pm_l = self.state.db.get_resource_pixmap(rk, tier, ench)
                if pm_l:
                    p.drawPixmap(QRectF(sx - cur_px_l / 2, sy - cur_px_l / 2, cur_px_l, cur_px_l), pm_l, QRectF(pm_l.rect()))
                else:
                    _draw_fallback_res_badge(sx, sy, rk, rcol, cur_px_l * 0.9)
                r_ar_l = res_ar_names.get(rk, "جلد")
                t_txt_l = f"🦌{r_ar_l} {tier}.{ench}" if ench > 0 else f"🦌{r_ar_l} T{tier}"
                _draw_micro_tag(sx, sy + cur_px_l / 2 + 6, t_txt_l, rcol, "#FFFFFF", force=True)

        # v60.2 HIGH-VISIBILITY SOLO/GROUP TRACKING TRAILS (EV_NEW_HUNT_TRACK 558 + EV 563)
        if cfg.get("show_tracks", True) and tracks_snap and not bz_panic_clean:
            for tr in tracks_snap:
                sx, sy = w2s(tr["x"], tr["y"])
                tr_dist = int(math.hypot(float(tr["x"]) - lp_x, float(tr["y"]) - lp_y))
                if in_clip(sx, sy):
                    p.setBrush(QColor(56, 189, 248, 52))
                    p.setPen(Qt.NoPen)
                    p.drawEllipse(QPointF(sx, sy), 15.0, 15.0)
                    p.setBrush(QColor(12, 26, 44, 235))
                    p.setPen(QPen(QColor("#38BDF8"), 2.0))
                    p.drawEllipse(QPointF(sx, sy), 10.5, 10.5)
                    p.setFont(QFont("Segoe UI", 9.0, QFont.Bold))
                    p.setPen(QColor("#E0F2FE"))
                    p.drawText(QRectF(sx - 10, sy - 10, 20, 20), Qt.AlignCenter, "🐾")
                    _draw_micro_tag(sx, sy + 16, f"🐾 تتبع {tr_dist}m", QColor("#38BDF8"), "#BAE6FD", force=True)
                elif tr_dist <= 115:
                    offscreen_tags.append((sx, sy, "🐾تتبع", QColor("#38BDF8"), tr_dist))

        # v35.0 Invisibility Ghosts + Live Stealth Prediction Cone!
        if cfg.get("show_invis_ghost", True):
            for gh in ghosts_snap:
                elapsed_g = max(0.0, min(6.0, now - float(gh.get("ts", now))))
                pred_x = float(gh["x"]) + float(gh.get("vx", 0.0)) * elapsed_g
                pred_y = float(gh["y"]) + float(gh.get("vy", 0.0)) * elapsed_g
                sx, sy = w2s(gh["x"], gh["y"])
                px_s, py_s = w2s(pred_x, pred_y)
                rem = max(0.0, gh["until"] - now)
                gh_dist = int(math.hypot(pred_x - lp_x, pred_y - lp_y))
                if in_clip(sx, sy) or in_clip(px_s, py_s):
                    # Draw purple warning beam from player -> predicted invis ghost!
                    p.setPen(QPen(QColor(192, 132, 252, 210), 2.2, Qt.DashLine))
                    p.drawLine(QPointF(pl_sx, pl_sy), QPointF(px_s, py_s))
                    cone_r = max(12.0, (4.0 + elapsed_g * 3.8) * scale)
                    p.setBrush(QColor(168, 85, 247, 62))
                    p.setPen(QPen(QColor("#E879F9"), 1.8, Qt.DashLine))
                    p.drawEllipse(QPointF(px_s, py_s), cone_r, cone_r)
                    p.drawLine(QPointF(sx, sy), QPointF(px_s, py_s))
                    p.setBrush(QColor(168, 85, 247, 220))
                    p.setPen(QPen(QColor("#F3E8FF"), 1.8))
                    p.drawEllipse(QPointF(sx, sy), 8.5, 8.5)
                    self._draw_pill(p, px_s, py_s + 16, f"👻INVIS {gh['name'][:10]} {rem:.1f}s", QColor("#C084FC"))
                else:
                    offscreen_tags.append((px_s, py_s, "👻INVIS", QColor("#C084FC"), gh_dist))

        # v53.0 FACTION ZvZ TACTICAL OVERLAYS (Bomb Squads, Flanks, Straggler Return Arrow, Clump Spread Arrow!)
        if zvz_on and zvz_snap:
            ac_z = zvz_snap.get("ally_centroid")
            if ac_z and zvz_snap.get("straggler_dist", 0.0) >= 35.0:
                ax_s, ay_s = w2s(ac_z[0], ac_z[1])
                p.setPen(QPen(QColor("#22C55E"), 3.0, Qt.DashLine))
                p.drawLine(QPointF(pl_sx, pl_sy), QPointF(ax_s, ay_s))
                self._draw_pill(p, (pl_sx + ax_s) * 0.5, (pl_sy + ay_s) * 0.5 - 10, f"🛡️ الزيرج {int(zvz_snap['straggler_dist'])}m", QColor("#16A34A"))
            ce_z = zvz_snap.get("clump_escape_xy")
            if zvz_snap.get("clump_danger") and ce_z:
                cex_s, cey_s = w2s(ce_z[0], ce_z[1])
                p.setPen(QPen(QColor("#FACC15"), 3.2))
                p.drawLine(QPointF(pl_sx, pl_sy), QPointF(cex_s, cey_s))
                self._draw_pill(p, cex_s, cey_s - 10, "⚡ وسّع هنا!", QColor("#DC2626"))
            for bs_z in (zvz_snap.get("bomb_squads") or []):
                bsx, bsy = w2s(bs_z["x"], bs_z["y"])
                if in_clip(bsx, bsy):
                    br_px = max(18.0, 14.0 * scale) + 3.0 * math.sin(now * 12.0)
                    p.setBrush(QColor(220, 38, 38, 62))
                    p.setPen(QPen(QColor("#FF2A4B"), 2.4, Qt.DashLine))
                    p.drawEllipse(QPointF(bsx, bsy), br_px, br_px)
                    if math.hypot(bs_z["vx"], bs_z["vy"]) >= 0.8:
                        bvx, bvy = w2s(bs_z["x"] + bs_z["vx"] * 2.5, bs_z["y"] + bs_z["vy"] * 2.5)
                        p.setPen(QPen(QColor("#FDE047"), 2.4))
                        p.drawLine(QPointF(bsx, bsy), QPointF(bvx, bvy))
                    self._draw_pill(p, bsx, bsy - br_px - 8, f"💣 BOMB ×{bs_z['count']} ({int(bs_z['dist'])}m)", QColor("#DC2626"))
            for fl_z in (zvz_snap.get("flank_squads") or []):
                flx, fly = w2s(fl_z["x"], fl_z["y"])
                if in_clip(flx, fly):
                    p.setBrush(QColor(245, 158, 11, 55))
                    p.setPen(QPen(QColor("#F59E0B"), 2.0, Qt.DashLine))
                    p.drawEllipse(QPointF(flx, fly), max(16.0, 12.0 * scale), max(16.0, 12.0 * scale))
                    self._draw_pill(p, flx, fly - 18, f"⚠️ FLANK ×{fl_z['count']}", QColor("#D97706"))

        # SOLO LIVE PLAYERS & FACTION ZvZ ROLE RADAR (v60.7 ZERO-MISS: Shows Undecoded 85m Ring + ALL Decoded Players!)
        _pending_nopos_pill = None
        if cfg.get("detect_players", True):
            _pos_players = [pl_x for pl_x in players_snap if pl_x.get("has_pos", False)]
            _nopos_players = [pl_x for pl_x in players_snap if not pl_x.get("has_pos", False)]
            if _nopos_players and (eff_pvp_bz in ("red", "black", "yellow") or not _pos_players):
                # Draw subtle pulsing 45m proximity ring + exact role/weapon pill so NOBODY walking next to you is ever invisible!
                _has_np_gank = any((x.get("pvp_match") or {}).get("tier") in ("run", "counter") or x.get("verdict") in ("ganker", "scout") for x in _nopos_players)
                _np_col = QColor("#EF4444") if _has_np_gank else QColor("#F59E0B")
                _ring_r = min(rad * 0.72, max(28.0, 42.0 * scale))
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(_np_col.red(), _np_col.green(), _np_col.blue(), 150), 1.8, Qt.DashLine))
                p.drawEllipse(QPointF(pl_sx, pl_sy), _ring_r, _ring_r)
                _np_tags = []
                for _np_p in _nopos_players[:2]:
                    _pm_np = _np_p.get("pvp_match") or {}
                    _np_tags.append(f"{_pm_np.get('short') or _np_p.get('weapon') or _np_p.get('name','لاعب')[:9]}")
                _np_more = f" +{len(_nopos_players)-2}" if len(_nopos_players) > 2 else ""
                _pending_nopos_pill = (f"📡 {len(_nopos_players)} في 85m: {' · '.join(_np_tags)}{_np_more}", _np_col)
            _crowd_mode = (len(_pos_players) >= 7)
            _prio_label_ids = set()
            if _crowd_mode:
                _ranked_pl = sorted(
                    _pos_players,
                    key=lambda x: (
                        0 if (x.get("pvp_match") or {}).get("tier") == "run" else (1 if (x.get("pvp_match") or {}).get("tier") == "counter" else 2),
                        math.hypot(float(x.get("dx", x["x"])) - lp_x, float(x.get("dy", x["y"])) - lp_y),
                    ),
                )
                _prio_label_ids = {x["id"] for x in _ranked_pl[:4]}

            _guild_groups: dict[str, list[tuple[float, float]]] = {}
            for _pl_g in _pos_players:
                if (_pl_g.get("pvp_match") or {}).get("tier") in ("run", "counter"):
                    _gk = (_pl_g.get("guild") or _pl_g.get("alliance") or "").strip().lower()
                    if _gk:
                        _guild_groups.setdefault(_gk, []).append((float(_pl_g.get("dx", _pl_g["x"])), float(_pl_g.get("dy", _pl_g["y"]))))
            for _gk, _gpts in _guild_groups.items():
                if len(_gpts) >= 3:
                    _gcx = sum(pt[0] for pt in _gpts) / len(_gpts)
                    _gcy = sum(pt[1] for pt in _gpts) / len(_gpts)
                    _grad = max(14.0, max(math.hypot(pt[0] - _gcx, pt[1] - _gcy) for pt in _gpts) + 7.0)
                    _gsx, _gsy = w2s(_gcx, _gcy)
                    if in_clip(_gsx, _gsy):
                        p.setBrush(QColor(220, 38, 38, 30))
                        p.setPen(QPen(QColor("#EF4444"), 2.0, Qt.DashLine))
                        p.drawEllipse(QPointF(_gsx, _gsy), _grad * scale, _grad * scale)
                        self._draw_pill(p, _gsx, _gsy - _grad * scale - 8, f"☠️ عصابة {len(_gpts)}", QColor("#DC2626"))

            for pl in players_snap:
                if not pl.get("has_pos", False):
                    continue
                v = pl.get("verdict", "neutral")
                juicy = bool(pl.get("juicy_loot", False))
                if v == "ganker" and not cfg.get("show_hostile", True):
                    continue
                if v == "neutral" and pl.get("faction", 0) > 0 and not cfg.get("show_faction", True):
                    continue
                if v == "neutral" and pl.get("faction", 0) == 0 and not cfg.get("show_passive", True):
                    continue

                pl_rx = float(pl.get("dx", pl["x"]))
                pl_ry = float(pl.get("dy", pl["y"]))
                if has_real_bounds:
                    _z_sp_p = max(bmax[0] - bmin[0], bmax[1] - bmin[1])
                    if _z_sp_p <= 260.0:
                        # Portal / small city circular wall clamp: NEVER draw players in the outer black void!
                        if pl_rx < bmin[0] or pl_rx > bmax[0] or pl_ry < bmin[1] or pl_ry > bmax[1] or math.hypot(pl_rx - mc_x, pl_ry - mc_y) > (_z_sp_p * 0.48):
                            continue
                    elif pl_rx < bmin[0] - 35.0 or pl_rx > bmax[0] + 35.0 or pl_ry < bmin[1] - 35.0 or pl_ry > bmax[1] + 35.0:
                        continue
                sx, sy = w2s(pl_rx, pl_ry)
                dist_m = int(math.hypot(pl_rx - lp_x, pl_ry - lp_y))
                if zvz_on and zvz_snap:
                    is_en_z, is_al_z = is_hostile_faction_player(pl, zvz_snap["self_faction_id"], self.state.get_effective_pvp())
                    z_role = str(pl.get("zvz_role") or "dps")
                    if is_al_z:
                        if cfg.get("zvz_hide_allies", True) and z_role != "healer":
                            if in_clip(sx, sy) and not zvz_zero_lag:
                                p.setBrush(QColor(56, 189, 248, 70))
                                p.setPen(Qt.NoPen)
                                p.drawEllipse(QPointF(sx, sy), 2.5, 2.5)
                            continue
                        if in_clip(sx, sy):
                            p.setBrush(QColor("#22C55E") if z_role == "healer" else QColor("#38BDF8"))
                            p.setPen(QPen(QColor("#0F172A"), 1.0))
                            p.drawEllipse(QPointF(sx, sy), 4.8 if z_role == "healer" else 3.2, 4.8 if z_role == "healer" else 3.2)
                        continue
                    if is_en_z and cfg.get("zvz_priority_only", True) and zvz_zero_lag and z_role not in ("bomb", "tank", "support", "rat", "high_ip"):
                        if in_clip(sx, sy):
                            f_col_s = QColor(FACTION_META.get(int(pl.get("faction") or 255), {"color": "#EF4444"})["color"])
                            f_col_s.setAlpha(135)
                            p.setBrush(f_col_s)
                            p.setPen(Qt.NoPen)
                            p.drawEllipse(QPointF(sx, sy), 3.0, 3.0)
                        continue
                    if is_en_z and z_role == "tank" and cfg.get("zvz_tank_rings", True) and in_clip(sx, sy):
                        tr_px = max(14.0, 20.0 * scale)
                        p.setBrush(QColor(249, 115, 22, 34))
                        p.setPen(QPen(QColor("#F97316"), 1.6, Qt.DashLine))
                        p.drawEllipse(QPointF(sx, sy), tr_px, tr_px)
                    if is_en_z and in_clip(sx, sy) and z_role in ("bomb", "tank", "support", "rat", "high_ip"):
                        r_ico, r_hex, _ = ROLE_BADGE[z_role]
                        f_hex = FACTION_META.get(int(pl.get("faction") or 255), {"color": r_hex})["color"]
                        p.setBrush(QColor(f_hex))
                        p.setPen(QPen(QColor("#FDE047") if z_role in ("bomb", "tank") else QColor("#FFFFFF"), 1.8))
                        p.drawEllipse(QPointF(sx, sy), 9.0 if z_role in ("bomb", "tank") else 7.2, 9.0 if z_role in ("bomb", "tank") else 7.2)
                        self._draw_pill(p, sx, sy + 16, f"{r_ico}{pl['name'][:9]} {dist_m}m", QColor(r_hex))
                        continue

                if v == "ally":
                    if in_clip(sx, sy):
                        p.setBrush(QColor("#38BDF8"))
                        p.setPen(QPen(QColor("#E0F2FE"), 1.4))
                        p.drawEllipse(QPointF(sx, sy), 6.0, 6.0)
                        self._draw_pill(p, sx, sy + 14, f"🛡️{pl['name'][:10]}", QColor("#0284C7"))
                    continue

                if v == "gatherer":
                    if in_clip(sx, sy):
                        p.setBrush(QColor(148, 163, 184, 175))
                        p.setPen(QPen(QColor("#0F172A"), 1.0))
                        p.drawEllipse(QPointF(sx, sy), 4.0, 4.0)
                    continue

                # v59.3 CRYSTAL-CLEAR 5-ROLE MAP DIFFERENTIATION (ZERO CONFUSION, ZERO STRESS!)
                # 🔴 Red Diamond = Ganker | 🟡 Yellow Triangle = Counter | ⛏️ Blue Square = Gatherer | 🐎 Gray Circle = Passerby | 🟢 Green Circle = Weak/Fight
                _pm_r = pl.get("pvp_match") or {}
                _tier_r = str(_pm_r.get("tier") or ("run" if v == "ganker" else ("counter" if v == "scout" else ("gatherer" if v == "gatherer" else ("fight" if v == "prey" else "passerby")))))
                is_ganker_r = (_tier_r == "run")
                is_counter_r = (_tier_r == "counter")
                is_gath_r = (_tier_r == "gatherer")
                is_fight_r = (_tier_r == "fight")
                is_bz_hostile = (is_ganker_r or is_counter_r)
                pcol = (
                    QColor("#EF4444") if is_ganker_r else
                    QColor("#FACC15") if is_counter_r else
                    QColor("#38BDF8") if is_gath_r else
                    QColor("#22C55E") if is_fight_r else
                    QColor("#FACC15") if juicy else
                    QColor("#94A3B8")
                )

                if not in_clip(sx, sy):
                    if is_ganker_r:
                        offscreen_tags.append((sx, sy, "🔴جانكر", QColor("#EF4444"), dist_m))
                    elif is_counter_r:
                        offscreen_tags.append((sx, sy, f"🟡{_pm_r.get('short','كاونتر')}", QColor("#FACC15"), dist_m))
                    elif juicy and cfg.get("show_juicy_loot", True):
                        offscreen_tags.append((sx, sy, "💰LOOT", QColor("#FACC15"), dist_m))
                    continue

                if cfg.get("show_hitboxes", True) and is_ganker_r:
                    p.setBrush(QColor(239, 68, 68, 26))
                    p.setPen(QPen(QColor(239, 68, 68, 125), 1.3))
                    p.drawEllipse(QPointF(sx, sy), 15.0 * scale, 15.0 * scale)

                closing = 0.0
                if cfg.get("show_intercept_arrows", True) and is_bz_hostile:
                    vx, vy = pl.get("vx", 0.0), pl.get("vy", 0.0)
                    tx_d, ty_d = pl.get("tx"), pl.get("ty")
                    if tx_d is not None and ty_d is not None and math.hypot(tx_d - pl["x"], ty_d - pl["y"]) >= 2.0:
                        fx, fy = w2s(tx_d, ty_d)
                        p.setPen(QPen(QColor("#FDE047"), 2.0, Qt.DotLine))
                        p.drawLine(QPointF(sx, sy), QPointF(fx, fy))
                    if math.hypot(vx, vy) > 0.6:
                        fx, fy = w2s(pl["x"] + vx * 2.0, pl["y"] + vy * 2.0)
                        to_me_x, to_me_y = lp_x - pl["x"], lp_y - pl["y"]
                        dme = max(0.1, math.hypot(to_me_x, to_me_y))
                        closing = (vx * to_me_x + vy * to_me_y) / dme
                        chasing_fast = (closing >= 5.0 and dme <= 45.0)
                        if closing > 1.2 or dme <= 36.0:
                            p.setPen(QPen(QColor("#FF2A4B") if chasing_fast else QColor("#FDE047"), 2.6 if chasing_fast else 1.8))
                            p.drawLine(QPointF(sx, sy), QPointF(fx, fy))
                            if closing > 1.5:
                                eta_lbl = f"⚡جاي عليك {dme / closing:.1f}s" if chasing_fast else f"ETA {dme / closing:.1f}s"
                                self._draw_pill(p, fx, fy - 10, eta_lbl, QColor("#DC2626") if chasing_fast else QColor("#EF4444"))

                if is_ganker_r:
                    if closing > 1.2 or dist_m <= 38:
                        p.setPen(QPen(QColor(239, 68, 68, 200), 2.1, Qt.DashLine))
                        p.drawLine(QPointF(pl_sx, pl_sy), QPointF(sx, sy))
                    p.setBrush(QColor(239, 68, 68, 45))
                    p.setPen(QPen(QColor("#FF2A4B"), 1.6))
                    p.drawEllipse(QPointF(sx, sy), 13.0, 13.0)
                    poly = QPolygonF([QPointF(sx, sy - 10), QPointF(sx + 10, sy), QPointF(sx, sy + 10), QPointF(sx - 10, sy)])
                    p.setBrush(pcol)
                    p.setPen(QPen(QColor("#FDE047"), 1.8))
                    p.drawPolygon(poly)
                elif is_counter_r:
                    tri = QPolygonF([QPointF(sx, sy - 9.5), QPointF(sx + 9.0, sy + 7.5), QPointF(sx - 9.0, sy + 7.5)])
                    p.setBrush(pcol)
                    p.setPen(QPen(QColor("#0F172A"), 1.7))
                    p.drawPolygon(tri)
                elif is_gath_r:
                    p.setBrush(pcol)
                    p.setPen(QPen(QColor("#E0F2FE"), 1.6))
                    p.drawRoundedRect(QRectF(sx - 7.0, sy - 7.0, 14.0, 14.0), 3.0, 3.0)
                elif is_fight_r:
                    p.setBrush(pcol)
                    p.setPen(QPen(QColor("#DCFCE7"), 1.6))
                    p.drawEllipse(QPointF(sx, sy), 7.5, 7.5)
                else:
                    p.setBrush(pcol)
                    p.setPen(QPen(QColor("#E2E8F0"), 1.3))
                    p.drawEllipse(QPointF(sx, sy), 6.2, 6.2)

                # Top Tactical Tag: Dismount 5s | Mounting Up | Active Cooldowns (Purge/Boots/Undead)
                top_y = sy - 18
                drem = pl.get("dismount_until", 0.0) - now
                mrem = pl.get("mount_start_until", 0.0) - now
                if cfg.get("show_dismount_timer", True) and drem > 0:
                    self._draw_pill(p, sx, top_y, f"⏱ {drem:.1f}s قفل", QColor("#DC2626"))
                    top_y -= 15
                elif cfg.get("show_mount_up_alert", True) and mrem > 0:
                    self._draw_pill(p, sx, top_y, f"🐎 يركب {mrem:.1f}s", QColor("#10B981"))
                    top_y -= 15
                elif cfg.get("show_hp_bars", True) and pl.get("max_hp", 0) > 0:
                    _hp_r_draw = max(0.0, min(1.0, float(pl.get("hp", 0)) / max(100.0, float(pl["max_hp"]))))
                    _hp_bar_c = QColor("#EF4444") if _hp_r_draw <= 0.40 else (QColor("#F59E0B") if _hp_r_draw <= 0.70 else pcol)
                    self._draw_hp_bar(p, sx, sy - 14, 28, _hp_r_draw, _hp_bar_c)

                if cfg.get("show_enemy_cooldowns", True):
                    cds = pl.get("cooldowns") or {}
                    active_cd = [f"{k} {int(t_end - now)}s" for k, t_end in cds.items() if t_end > now]
                    if active_cd:
                        self._draw_pill(p, sx, top_y, " | ".join(active_cd[:2]), QColor("#38BDF8"))

                # v59.3 ULTRA-CLEAR ROLE-FIRST TAG ON MAP (Zero stress — 0.2s instant reading!)
                _hp_o = int(pl.get("hp_pct", 100))
                _gs_o = int(pl.get("gear_silver", 0))
                _gv_s = f" 💰{_gs_o/1e6:.1f}M" if _gs_o >= 1_000_000 else (f" 💰{_gs_o//1000}K" if _gs_o >= 350_000 else "")
                _ow_s = " ⚖️تقيل" if pl.get("overweight") else ""
                _is_low_hp_p = (1 <= _hp_o <= 60)
                if is_ganker_r:
                    m_ico = "🩸" if _is_low_hp_p else ("🦶" if pl.get("confirmed_dismount") else "🔴")
                    lbl = f"{m_ico}{_pm_r.get('short','جانكر')}{f' {_hp_o}%' if _is_low_hp_p else ''}{_gv_s} {dist_m}m"
                elif is_counter_r:
                    lbl = f"{'🩸' if _is_low_hp_p else '🟡'}{_pm_r.get('short','كاونتر')}{f' {_hp_o}%' if _is_low_hp_p else ''}{_gv_s} {dist_m}m"
                elif is_gath_r:
                    lbl = f"{'🩸' if _is_low_hp_p else '⛏️'}جازرر{f' {_hp_o}%' if _is_low_hp_p else ''}{_ow_s} {dist_m}m"
                elif is_fight_r:
                    lbl = f"🩸ضعيف {_hp_o}%{_gv_s} {dist_m}m" if _is_low_hp_p else f"🟢ضعيف{_gv_s} {dist_m}m"
                else:
                    lbl = f"🩸دم قليل {_hp_o}% {dist_m}m" if _is_low_hp_p else f"🐎عادي{_ow_s} {dist_m}m"
                if 1 <= int(pl.get("mana_pct", 100)) <= 20:
                    lbl += " 🔋"
                if (not _crowd_mode) or (pl.get("id") in _prio_label_ids) or is_ganker_r or _is_low_hp_p:
                    self._draw_pill(p, sx, sy + 17, lbl, QColor("#EF4444") if _is_low_hp_p else pcol)

        if glass_mode and self.locked:
            pass
        elif glass_mode and not self.locked:
            p.setPen(QPen(QColor("#38BDF8"), 1.6))
            p.drawLine(QPointF(pl_sx - 8, pl_sy), QPointF(pl_sx + 8, pl_sy))
            p.drawLine(QPointF(pl_sx, pl_sy - 8), QPointF(pl_sx, pl_sy + 8))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(pl_sx, pl_sy), 5.5, 5.5)
        else:
            # v16.2 Pure OpenRadar Fixed Center Dot (clean, iconic, zero spinning confusion!)
            p.save()
            p.translate(pl_sx, pl_sy)
            # Subtle tactical crosshair ticks around center dot
            p.setPen(QPen(QColor(255, 77, 109, 130) if is_vendetta_theme else QColor(56, 189, 248, 130), 1.1))
            p.drawLine(QPointF(-11, 0), QPointF(-6.5, 0))
            p.drawLine(QPointF(6.5, 0), QPointF(11, 0))
            p.drawLine(QPointF(0, -11), QPointF(0, -6.5))
            p.drawLine(QPointF(0, 6.5), QPointF(0, 11))
            # Soft outer glow ring
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 42, 75, 70) if is_vendetta_theme else QColor(56, 189, 248, 70))
            p.drawEllipse(QPointF(0, 0), 9.5, 9.5)
            # Sharp center player dot (Pure White core + Neon Crimson / Cyan rim)
            p.setBrush(QColor("#FFFFFF"))
            p.setPen(QPen(QColor("#FF2A4B") if is_vendetta_theme else QColor("#38BDF8"), 2.4))
            p.drawEllipse(QPointF(0, 0), 5.2, 5.2)
            p.restore()

        if self.state.plugin_mgr:
            self.state.plugin_mgr.dispatch_paint(p, self, self.state)

        p.restore()

        # v17.0 Signature Beveled Frame + LIVE PULSING RED THREAT BORDER when Ganker/Hostile is in 85m!
        p.setBrush(Qt.NoBrush)
        has_live_ghost = bool(ghosts_snap)
        has_live_threat = any(pl.get("verdict") in ("ganker", "scout") for pl in players_snap) or has_live_ghost
        if has_live_threat and not replay_on:
            pulse = 0.5 + 0.5 * math.sin(now * 10.0)
            border_col = QColor(192, int(60 + 50 * pulse), 255) if (has_live_ghost and not any(pl.get("verdict") == "ganker" for pl in players_snap)) else QColor(255, int(28 + 38 * pulse), int(48 + 30 * pulse))
            b_width = 3.4 + 2.0 * pulse
        elif replay_on:
            border_col, b_width = QColor("#4ADE80"), 2.6
        else:
            # v24.0 Dynamic Tactical Border Color by Trip Mode (instant visual recognition!)
            cur_fm = str(cfg.get("focus_mode", "dual"))
            cur_sf = str(cfg.get("single_focus", "all"))
            cur_pvp_b = self.state.get_effective_pvp()
            if cur_sf != "all":
                border_col = QColor("#38BDF8")  # Electric Cyan (Single Focus)
            elif cur_fm == "fame":
                border_col = QColor("#22C55E")  # Emerald Neon (Fame Rocket F6)
            elif cur_fm == "money":
                border_col = QColor("#FACC15")  # Royal Gold (Silver & Premium F7)
            elif cur_fm == "mists":
                border_col = QColor("#A855F7")  # Arcane Purple (Mists & Abbey)
            elif cur_fm == "caerleon":
                border_col = QColor("#EF4444")  # Crimson Danger (Caerleon Run F5)
            elif cur_pvp_b == "safe":
                border_col = QColor("#60A5FA")  # Calm Ice Blue (Safe Zone)
            else:
                border_col = QColor("#EF4444") if is_vendetta_theme else QColor("#D9A44E")
            b_width = 1.8 if glass_mode else 2.6

        if shape == "circle":
            if not glass_mode:
                p.setPen(QPen(QColor("#1A060B") if is_vendetta_theme else QColor("#1B140C"), 6.5))
                p.drawEllipse(QPointF(cx, cy), rad, rad)
                if is_vendetta_theme:
                    p.setPen(QPen(QColor(255, 77, 109, 95), 1.0))
                    p.drawEllipse(QPointF(cx, cy), rad - 4.0, rad - 4.0)
                    for deg_t in range(0, 360, 15):
                        if deg_t % 90 == 0:
                            continue
                        rt = math.radians(deg_t)
                        tlen = 6.0 if (deg_t % 45 == 0) else 3.2
                        p.setPen(QPen(QColor(255, 77, 109, 145 if deg_t % 45 == 0 else 75), 1.1))
                        p.drawLine(
                            QPointF(cx + math.cos(rt) * (rad - tlen), cy + math.sin(rt) * (rad - tlen)),
                            QPointF(cx + math.cos(rt) * (rad - 1.0), cy + math.sin(rt) * (rad - 1.0))
                        )
            p.setPen(QPen(border_col, b_width))
            p.drawEllipse(QPointF(cx, cy), rad, rad)
        elif shape == "square":
            sq_rect = QRectF(cx - rad, cy - rad, rad * 2.0, rad * 2.0)
            if not glass_mode:
                p.setPen(QPen(QColor("#1A060B") if is_vendetta_theme else QColor("#1B140C"), 6.5))
                p.drawRoundedRect(sq_rect, 16.0, 16.0)
                if is_vendetta_theme:
                    inner_sq = QRectF(cx - rad + 4.0, cy - rad + 4.0, rad * 2.0 - 8.0, rad * 2.0 - 8.0)
                    p.setPen(QPen(QColor(255, 77, 109, 70), 1.0))
                    p.drawRoundedRect(inner_sq, 13.0, 13.0)
            p.setPen(QPen(border_col, b_width))
            p.drawRoundedRect(sq_rect, 16.0, 16.0)
        else:
            if not glass_mode:
                p.setPen(QPen(QColor("#1B140C"), 5.5))
                p.drawPolygon(frame_poly)
            if glass_mode and self.locked:
                sub_col = QColor(border_col)
                sub_col.setAlpha(42)
                p.setPen(QPen(sub_col, 1.0))
            else:
                p.setPen(QPen(border_col, b_width))
            p.drawPolygon(frame_poly)

        def _edge_prio(t):
            tg = t[2]
            if "INVIS" in tg or "PK" in tg or "SCOUT" in tg: return 0
            if "بوابة" in tg: return 1
            if "ABBEY" in tg: return 2
            if "مست" in tg or "أسطوري" in tg: return 3
            if "📦" in tg or "🔥" in tg: return 4
            return 5
        # v61.7 ZERO-OVERLAP HUD STACKING MANAGER:
        # 1) Draw Top Tactical HUD Pill cleanly BELOW drag_bar (y=36 unlocked / y=16 locked)
        # 2) Stack `📡 في 85m` pill cleanly BELOW Top HUD Pill (+17px gap — NEVER collides!)
        # 3) Clamp all offscreen rim pills strictly inside `[top_safe_y, h - 54]` with anti-overlap check!
        top_cursor_y = 36.0 if not self.locked else 16.0
        _top_drew = False
        if zvz_on and zvz_snap and zvz_snap.get("balance_text"):
            zvz_hdr = f"⚔️ {zvz_snap['balance_text']}" + (" ⚡0-LAG" if zvz_zero_lag else "")
            self._draw_pill(p, cx, top_cursor_y, zvz_hdr, QColor("#DC2626") if zvz_snap.get("bomb_squads") else QColor("#7C3AED"))
            _top_drew = True
        elif not glass_mode and caerleon_escort:
            rz_pks = int(getattr(self.state, "red_zone_hostiles", 0))
            esc_col = QColor("#DC2626") if rz_pks >= 3 else (QColor("#F59E0B") if rz_pks >= 1 else QColor("#15803D"))
            self._draw_pill(p, cx, top_cursor_y, f"🔴 درع كيرليون · PKs بالماب: {rz_pks} · {bz_sum['defcon_label']}", esc_col)
            _top_drew = True
        elif not glass_mode and bool(getattr(self.state, "in_solo_dng", False)):
            _dng_elapsed = max(0.0, now - float(getattr(self.state, "zone_enter_ts", now)))
            _dng_rem = max(0, int(round(90.0 - _dng_elapsed)))
            if _dng_rem > 0:
                self._draw_pill(p, cx, top_cursor_y, f"⏳ بوابة الدنجن تقفل خلال {_dng_rem}s (انتبه لو حد دخل!)", QColor("#F59E0B"))
            else:
                self._draw_pill(p, cx, top_cursor_y, "🔒 الدنجن مقفول تماماً (آمن 100% من الـ Divers!)", QColor("#15803D"))
            _top_drew = True
        elif not glass_mode and eff_pvp_bz in ("red", "black", "yellow"):
            hud_bits = [bz_sum["defcon_label"], bz_sum["freshness_label"]]
            sph = int(bz_sum.get("silver_per_hr", 0))
            if sph >= 10000:
                sph_s = f"{sph/1e6:.2f}M/h" if sph >= 1_000_000 else f"{sph//1000}K/h"
                hud_bits.append(f"💰{sph_s}")
            if bub_rem_s > 0.3:
                hud_bits.append(f"🫧{bub_rem_s:.0f}s")
            elif cmb_rem_s > 0.3:
                hud_bits.append(f"⚔️{cmb_rem_s:.0f}s")
            pr_s = float(bz_sum.get("pork_pie_rem", 0.0))
            if pr_s > 0.0:
                hud_bits.append(f"🥧{int(pr_s//60)}:{int(pr_s%60):02d}")
            if getattr(self.state, "xor_solver", None) and self.state.xor_solver.solved:
                hud_bits.append("🔓XOR")
            _ls_r = self.state.ledger.get_summary()
            _bag_r = int(_ls_r.get("bag_value", 0))
            if _bag_r >= 150_000 and eff_pvp_bz in ("red", "black"):
                _jb_est = max(6_000, int(_bag_r * 0.018))
                hud_bits.append(f"🎒{_bag_r//1000}K (R~{_jb_est//1000}K)")
            _btgt = int(cfg.get("bank_target_silver") or 1_500_000)
            _sbag = int(getattr(self.state, "session_silver_est", 0))
            if _btgt > 0 and _sbag >= _btgt:
                self._draw_pill(p, cx, top_cursor_y, f"💰 BANK NOW · {_sbag/1e6:.2f}M · Follow S.A.F.E.", QColor("#FACC15"))
            else:
                self._draw_pill(p, cx, top_cursor_y, " · ".join(hud_bits), QColor(bz_sum["defcon_color"]))
            _top_drew = True

        if _top_drew:
            top_cursor_y += 17.0
        if _pending_nopos_pill is not None:
            self._draw_pill(p, cx, top_cursor_y, _pending_nopos_pill[0], _pending_nopos_pill[1])
            top_cursor_y += 17.0

        # Offscreen Rim Tags (strictly clamped below `top_cursor_y` and above bottom zone/threat bars — ZERO overlap!)
        offscreen_tags.sort(key=lambda t: (_edge_prio(t), t[4]))
        max_edge = 2 if glass_mode else (3 if clean_mil else 4)
        rx_rim = (half_w * 0.84) if shape == "diamond" else (rad * 0.88)
        ry_rim = (half_h * 0.84) if shape == "diamond" else (rad * 0.88)
        rim_safe_top = top_cursor_y + 9.0
        rim_safe_bot = float(h) - 56.0
        placed_rim_rects: list[QRectF] = []
        for osx, osy, tag, col, dist_m in offscreen_tags[:max_edge]:
            ang = math.atan2(osy - cy, osx - cx)
            ax = cx + math.cos(ang) * rx_rim
            ay = cy + math.sin(ang) * ry_rim
            # Keep triangle + label strictly outside top HUD pills & bottom bars!
            lbl_y = max(rim_safe_top, min(rim_safe_bot, ay + 12.0))
            lbl_x = max(cx - rad + 42.0, min(cx + rad - 42.0, ax))
            cand_r = QRectF(lbl_x - 42.0, lbl_y - 7.0, 84.0, 15.0)
            if any(cand_r.intersects(pr) for pr in placed_rim_rects):
                lbl_y = min(rim_safe_bot, lbl_y + 16.0)
                cand_r = QRectF(lbl_x - 42.0, lbl_y - 7.0, 84.0, 15.0)
                if any(cand_r.intersects(pr) for pr in placed_rim_rects):
                    continue
            placed_rim_rects.append(cand_r)
            p.save()
            p.translate(ax, max(rim_safe_top - 6.0, min(rim_safe_bot + 4.0, ay)))
            p.rotate(math.degrees(ang) + 90.0)
            arr = QPolygonF([QPointF(0, -7), QPointF(5.5, 5), QPointF(-5.5, 5)])
            p.setBrush(col)
            p.setPen(QPen(QColor("#120D08"), 1.3))
            p.drawPolygon(arr)
            p.restore()
            self._draw_pill(p, lbl_x, lbl_y, f"{tag} {dist_m}m", col)

        # v20.2 Crisp Framed Compass Badges (tucked cleanly INSIDE border — ZERO clipping!)
        if not glass_mode:
            def _draw_compass_chip(lx: float, ly: float, ch: str, hi: bool = False):
                cr = QRectF(lx - 8.5, ly - 7.5, 17, 15)
                p.setBrush(QColor(10, 7, 13, 215))
                p.setPen(QPen(QColor("#FF2A4B") if hi else QColor(148, 163, 184, 130), 1.0))
                p.drawRoundedRect(cr, 4, 4)
                p.setFont(QFont("Segoe UI", 8.0, QFont.Black if hi else QFont.Bold))
                p.setPen(QColor("#FF4D6D") if hi else QColor("#E2E8F0"))
                p.drawText(cr, Qt.AlignCenter, ch)

            if self.locked and not _top_drew:
                _draw_compass_chip(cx, cy - rad + 12, "N", hi=True)
            _draw_compass_chip(cx + rad - 13, cy, "E")
            _draw_compass_chip(cx - rad + 13, cy, "W")

        # Sleek Minimal Bottom Zone Pill (Zero Clutter!)
        if cfg.get("show_zone_info", True):
            p_cnt = len(players_snap)
            g_cnt = sum(1 for pl in players_snap if pl.get("verdict") in ("ganker", "scout")) + len(ghosts_snap)
            eff_pvp = self.state.get_effective_pvp()
            pvp_dot = {"safe": "🔵", "yellow": "🟡", "red": "🔴", "black": "⚫"}.get(eff_pvp, "🟡")
            sp_tag = "🛡️ " if cfg.get("stream_proof", True) else ""

            if zname:
                zt_tag = f" T{self.state.zone_tier}" if self.state.zone_tier > 0 else ""
                base_txt = f"{sp_tag}{pvp_dot} {zname}{zt_tag}"
            else:
                base_txt = f"{sp_tag}{pvp_dot} اعبر بوابة لتحديد الماب"

            if g_cnt > 0:
                badge_txt = f" {base_txt}  •  ⚠️ {g_cnt} "
                b_col = QColor("#EF4444")
            elif eff_pvp in ("red", "black") and p_cnt > 0:
                badge_txt = f" {base_txt}  •  👥 {p_cnt} "
                b_col = QColor("#F59E0B")
            else:
                badge_txt = f" {base_txt} "
                b_col = (
                    QColor("#38BDF8") if eff_pvp == "safe" else
                    QColor("#EAB308") if eff_pvp == "yellow" else
                    QColor("#EF4444") if eff_pvp == "red" else
                    QColor("#A855F7")
                )

            p.setFont(QFont("Segoe UI", 8.2, QFont.Bold))
            bw = min(w - 16, p.fontMetrics().horizontalAdvance(badge_txt) + 12)
            brect = QRectF(cx - bw / 2, h - 22, bw, 18)
            p.setBrush(QColor(8, 12, 20, 235))
            p.setPen(QPen(b_col, 1.3))
            p.drawRoundedRect(brect, 6, 6)
            p.setPen(QColor("#F8FAFC"))
            p.drawText(brect, Qt.AlignCenter, badge_txt)

        # v19.0 APEX PREDATOR ACTIVE TARGET LOCK
        # Priority: 1) Active Ganker / Dismount Warning -> 2) Abbey / Rare-Legendary Mist / Chest -> 3) #1 Resource or High-Fame Mob!
        if cfg.get("show_target_guide", True) and not replay_on and not glass_mode:
            dir_arrows = {
                "فوقك": "⬆️", "فوق يمين": "↗️", "يمينك": "➡️", "تحت يمين": "↘️",
                "تحتك": "⬇️", "تحت شمال": "↙️", "شمالك": "⬅️", "فوق شمال": "↖️",
            }
            winner = None
            live_gankers = [pl for pl in players_snap if pl.get("verdict") in ("ganker", "scout")]
            if ghosts_snap and not live_gankers:
                gh0 = min(ghosts_snap, key=lambda g: math.hypot(float(g["x"]) - lp_x, float(g["y"]) - lp_y))
                gdist = int(math.hypot(float(gh0["x"]) - lp_x, float(gh0["y"]) - lp_y))
                gdir = compute_direction_label(float(gh0["x"]) - lp_x, float(gh0["y"]) - lp_y, angle_deg, flip_x)
                garr = dir_arrows.get(gdir, "👻")
                grem = max(0.0, float(gh0.get("until", now)) - now)
                winner = (9_999_999, f"👻🚨 جانكر مختفي {garr} {gdist}m • {gh0['name'][:10]} ({grem:.0f}s)", QColor("#C084FC"))
            elif live_gankers:
                g0 = sorted(live_gankers, key=lambda x: (x.get("verdict") != "ganker", not x.get("has_pos", False), math.hypot(x["x"] - lp_x, x["y"] - lp_y)))[0]
                drem = g0.get("dismount_until", 0.0) - now
                w_lbl = (g0.get("weapon") or ("Scout" if g0.get("verdict") == "scout" else "Hostile"))[:10]
                ip_lbl = g0.get("ip") or "?"
                m_s = "🐎" if g0.get("mounted", True) else "🦶"
                if g0.get("has_pos", False):
                    gdist = int(math.hypot(g0["x"] - lp_x, g0["y"] - lp_y))
                    gdir = compute_direction_label(g0["x"] - lp_x, g0["y"] - lp_y, angle_deg, flip_x)
                    garr = dir_arrows.get(gdir, "🚨")
                    loc_s = f"{garr} {gdist}m"
                else:
                    loc_s = "نطاق 85m"
                d_s = f" ⏱نزل {drem:.1f}s!" if drem > 0 else ""
                t_ico = "🔭 كشّاف" if g0.get("verdict") == "scout" else "🚨 جانكر"
                g_badge_c = QColor("#EF4444") if g0.get("verdict") == "ganker" else QColor("#F59E0B")
                winner = (9_999_999, f"{t_ico} {loc_s} • {m_s}{g0['name'][:10]} [{ip_lbl}] {w_lbl}{d_s}", g_badge_c)

            if not winner and best_special:
                winner = best_special

            if not winner:
                cand_res = None
                if best_res:
                    rv = int(best_res.get("est_val", 0))
                    ren = int(best_res.get("ench", 0))
                    rdist = int(best_res.get("dist_m", 0))
                    if ren >= 1 or best_res.get("tier", 0) >= 6 or rv >= 1500:
                        r_ar = res_ar_names.get(best_res["kind"], best_res["kind"])
                        rt = f"T{best_res['tier']}.{ren}" if ren > 0 else f"T{best_res['tier']}"
                        rdir = compute_direction_label(best_res["x"] - lp_x, best_res["y"] - lp_y, angle_deg, flip_x)
                        rarr = dir_arrows.get(rdir, "🎯")
                        v_str = f"~{rv/1000:.1f}K" if rv >= 1000 else f"~{rv}"
                        r_score = rv + ren * 12000
                        cand_res = (r_score, f"🎯 {rarr} {rdist}m • 💎 {r_ar} {rt} ({v_str})", QColor("#FACC15" if ren >= 2 else "#38BDF8"))

                cand_fame = None
                if cfg.get("show_mobs", True) and best_fame_mob and best_fame_mob.get("eff_fame", 0) >= 1200:
                    ef = int(best_fame_mob["eff_fame"])
                    fdist = int(math.hypot(best_fame_mob["x"] - lp_x, best_fame_mob["y"] - lp_y))
                    fdir = compute_direction_label(best_fame_mob["x"] - lp_x, best_fame_mob["y"] - lp_y, angle_deg, flip_x)
                    farr = dir_arrows.get(fdir, "⚔️")
                    f_score = ef * 1.4
                    cand_fame = (f_score, f"🔥 {farr} {fdist}m • +{ef/1000:.1f}K فيم", QColor("#4ADE80"))

                if cand_res and cand_fame:
                    winner = cand_res if cand_res[0] >= cand_fame[0] else cand_fame
                else:
                    winner = cand_res or cand_fame

            if winner:
                _, gtxt, gcol = winner
                p.setFont(QFont("Segoe UI", 8.2, QFont.Bold))
                gw = min(w - 10, p.fontMetrics().horizontalAdvance(gtxt) + 18)
                grect = QRectF(cx - gw / 2, h - 43, gw, 19)
                is_crit = (gcol == QColor("#EF4444"))
                p.setBrush(QColor(68, 12, 18, 245) if is_crit else (QColor(11, 7, 13, 240) if is_vendetta_theme else QColor(12, 16, 24, 238)))
                p.setPen(QPen(gcol, 1.6 if is_crit else 1.3))
                p.drawRoundedRect(grect, 6, 6)
                p.setPen(QColor("#FFFFFF"))
                p.drawText(grect, Qt.AlignCenter, gtxt)

        # Optional Legend (OFF by default for maximum cleanliness!)
        if cfg.get("show_legend", False):
            leg = " 🟢.1 🔵.2 🟣.3 🟡.4 | 🔺وحش ★مطور 💀بوس "
            p.setFont(QFont("Segoe UI", 7.2, QFont.Bold))
            lw = min(w - 20, p.fontMetrics().horizontalAdvance(leg) + 10)
            lrect = QRectF(cx - lw / 2, h - 39, lw, 14)
            p.setBrush(QColor(6, 9, 16, 215))
            p.setPen(QPen(QColor("#334155"), 1.0))
            p.drawRoundedRect(lrect, 4, 4)
            p.setPen(QColor("#CBD5E1"))
            p.drawText(lrect, Qt.AlignCenter, leg)

    def _draw_pill(self, p: QPainter, x: float, y: float, text: str, border_col: QColor):
        p.setFont(self._f_pill)
        tw = p.fontMetrics().horizontalAdvance(text) + 8
        rect = QRectF(x - tw / 2, y - 6.5, tw, 13)
        p.setBrush(QColor(6, 9, 16, 226))
        p.setPen(QPen(border_col, 1.0))
        p.drawRoundedRect(rect, 3, 3)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(rect, Qt.AlignCenter, text)

    def _draw_hp_bar(self, p: QPainter, x: float, y: float, width: float, ratio: float, col: QColor):
        ratio = max(0.0, min(1.0, ratio))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 23, 42, 220))
        p.drawRect(QRectF(x - width / 2, y, width, 4))
        p.setBrush(col)
        p.drawRect(QRectF(x - width / 2, y, width * ratio, 4))


class SovereignCommandCenter(QMainWindow):
    """APEX OBSIDIAN 5-Tab Solo Zero-to-Hero Command Center (Stream-Proof, Zero Guild Clutter)."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("VenDetta v64.0 — Caerleon Zero-Transport Black Market Sniper (0 Risk!)")
        ico = _resolve_asset_file("icon.ico")
        if ico.exists():
            self.setWindowIcon(QIcon(str(ico)))

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(860, 620)
        self._is_max = False
        self._normal_geo = None
        self.setStyleSheet(STYLE)

        screens = QApplication.screens()
        scr = screens[1].availableGeometry() if len(screens) >= 2 else QApplication.primaryScreen().availableGeometry()
        w, h = min(1160, scr.width() - 48), min(800, scr.height() - 48)
        self.resize(w, h)
        self.move(scr.center().x() - w // 2, scr.center().y() - h // 2)

        self.audio = TacticalAudioEngine()
        self.evo = SelfEvolvingEngine(
            BASE, DATA_DIR, MAPS_CACHE_DIR,
            log_cb=self._emit_log_safe,
            reload_cb=self._hot_reload_dbs,
            prices_cb=self._on_prices_updated,
        )
        self.db = GameDatabases(self.evo)
        self.hotspots = HotspotManager()
        self.plugin_mgr = PluginManager(_resolve_plugins_dir(), log_cb=self._emit_log_safe)
        self.updater = IncrementalOTAUpdater(BASE, log_cb=self._emit_log_safe)
        self.advisor = SmartSoloZoneAdvisor(self.db, self.hotspots)
        self.state = RadarState(self.db, self.hotspots, self.evo, self.audio, plugin_mgr=self.plugin_mgr)
        self.plugin_mgr.load_all(self.state.cfg.get("disabled_plugins", []))
        self._players_ui_dirty = False
        self.state.players_changed.connect(self._mark_players_dirty)
        self._players_throttle_timer = QTimer(self)
        self._players_throttle_timer.timeout.connect(self._flush_players_ui)
        self._players_throttle_timer.start(480)
        self._last_players_ui_sig = None
        self.state.zone_changed.connect(self.on_zone_changed)
        self.state.log_signal.connect(self.append_log)
        self.state.evolution_changed.connect(self.refresh_evolution_stats)
        self.state.killfeed_changed.connect(self.refresh_killfeed_ui)
        self.state.ws_status_changed.connect(self._on_ws_status)
        self.state.update_progress_signal.connect(self._on_update_progress)
        self.state.update_finished_signal.connect(self._on_update_finished)
        self.state.ota_checked_signal.connect(self._on_ota_checked)
        self.state.db_updated_signal.connect(self._on_db_upd_done)
        self.state.market_updated_signal.connect(self._on_market_done)
        self.state.caerleon_deals_signal.connect(self._render_caerleon_deals)
        self._nexus_win = None
        self.state.engine_built_signal.connect(self._on_engine_built)
        self.state.demo_state_changed.connect(self._sync_demo_ui)
        self.setStyleSheet(build_stylesheet(self.state.cfg.get("color_theme", "graphite_pro")))

        self.autofarm = HumanAutoFarmEngine(
            self.state, get_albion_window_rect, log_cb=self._emit_log_safe,
            base_dir=BASE, on_gamedata_ready=self._on_native_gamedata_ready,
        )
        self.state.autofarm_ref = self.autofarm
        self.hud_banner = InGameTacticalHud(self.state)
        self.overlay = AlbionDiamondOverlay(self.state, on_lock_cb=self._sync_lock_btn, on_zoom_cb=self._sync_zoom_slider_from_overlay)
        self.screen_arrows = ScreenDirectionArrowsOverlay(self.state, overlay_ref=self.overlay)
        self.build_strip = IncomingPlayerBuildStrip(self.state, overlay_ref=self.overlay)
        self.hud_banner.overlay_ref = self.overlay
        self.hud_banner.dashboard_ref = self
        self.state.instant_repaint_signal.connect(self.overlay.instant_wake_repaint)

        self.engine_proc = None
        self.ws_app = None
        self.ws_running = False
        self.pie_end = None
        self._drag_pos = None
        self._chk_map = {}

        # ================= SHELL =================
        shell = QFrame()
        shell.setObjectName("WindowShell")
        self.setCentralWidget(shell)
        self.win_grip = QSizeGrip(self)
        self.win_grip.setFixedSize(16, 16)
        self.win_grip.raise_()
        sv = QVBoxLayout(shell)
        sv.setContentsMargins(1, 1, 1, 1)
        sv.setSpacing(0)

        # Title Bar
        tb = QFrame()
        tb.setObjectName("TitleBar")
        tb.setFixedHeight(44)
        tl = QHBoxLayout(tb)
        tl.setContentsMargins(14, 0, 10, 0)
        tl.setSpacing(7)
        emblem_path = _resolve_asset_file("vendetta_emblem.png")
        if emblem_path.exists():
            emb_lbl = QLabel()
            emb_lbl.setStyleSheet("background: transparent;")
            emb_lbl.setPixmap(QPixmap(str(emblem_path)).scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            tl.addWidget(emb_lbl)
        self.title_lbl = QLabel(f"VENDETTA  v{self.updater.get_local_version()}  //  APEX OS")
        self.title_lbl.setStyleSheet("font-weight: 900; font-size: 13.5px; letter-spacing: 1.4px; color: #FF4D6D; background: transparent;")
        tl.addWidget(self.title_lbl)

        self.ver_pill = QLabel(f"✅ محدّث v{self.updater.get_local_version()}")
        self.ver_pill.setObjectName("VerPillOk")
        tl.addWidget(self.ver_pill)
        tl.addStretch()

        self.btn_stream = QPushButton("🛡️ ستريم مود [F11]")
        self.btn_stream.setObjectName("StreamBtn")
        self.btn_stream.setCheckable(True)
        self.btn_stream.setChecked(bool(self.state.cfg.get("stream_proof", True)))
        self.btn_stream.clicked.connect(self.toggle_stream_proof)
        tl.addWidget(self.btn_stream)

        self.btn_demo = QPushButton("🧪 تجربة حية")
        self.btn_demo.setObjectName("CyanBtn")
        self.btn_demo.setCheckable(True)
        self.btn_demo.clicked.connect(self.toggle_demo)
        tl.addWidget(self.btn_demo)

        self.btn_mon2 = QPushButton("📺 شاشة تانية")
        self.btn_mon2.setObjectName("SecBtn")
        self.btn_mon2.setCheckable(True)
        self.btn_mon2.setChecked(bool(self.state.cfg.get("monitor2_mode", False)))
        self.btn_mon2.setToolTip("افصل الرادار بأعلى جودة على الشاشة التانية (أو خليه فوق اللعبة يختفي مع Google Chrome)")
        self.btn_mon2.toggled.connect(self.overlay.toggle_monitor2_mode)
        tl.addWidget(self.btn_mon2)

        self.btn_pill = QPushButton("📌 مصغّر [F10]")
        self.btn_pill.setObjectName("SecBtn")
        self.btn_pill.setCheckable(True)
        self.btn_pill.clicked.connect(self.toggle_mini_pill)
        tl.addWidget(self.btn_pill)

        self.btn_vis = QPushButton("👁️ إخفاء [Ins]")
        self.btn_vis.setObjectName("SecBtn")
        self.btn_vis.setCheckable(True)
        self.btn_vis.clicked.connect(self.toggle_overlay)
        tl.addWidget(self.btn_vis)

        self.btn_max = QPushButton("☐")
        self.btn_max.setObjectName("WinBtn")
        self.btn_max.setToolTip("تكبير / تصغير نافذة النظام على كامل الشاشة")
        self.btn_max.setFixedSize(28, 22)
        self.btn_max.clicked.connect(self.toggle_maximize_window)

        b_min = QPushButton("─")
        b_min.setObjectName("WinBtn")
        b_min.setFixedSize(28, 22)
        b_min.clicked.connect(self.showMinimized)

        b_cls = QPushButton("✕")
        b_cls.setObjectName("WinClose")
        b_cls.setFixedSize(28, 22)
        b_cls.clicked.connect(self.close)

        tl.addWidget(b_min)
        tl.addWidget(self.btn_max)
        tl.addWidget(b_cls)
        sv.addWidget(tb)

        # GLOBAL ANIMATED UPDATE PROGRESS & CONFIRMATION BAR (Always visible across all tabs when updating!)
        self.global_upd_bar = QFrame()
        self.global_upd_bar.setObjectName("UpdateTopStripWorking")
        self.global_upd_bar.setVisible(False)
        gul = QHBoxLayout(self.global_upd_bar)
        gul.setContentsMargins(14, 6, 12, 6)
        gul.setSpacing(10)
        self.global_upd_lbl = QLabel("🔄 جاري التحديث...")
        self.global_upd_lbl.setStyleSheet("font-weight: 900; color: #F8FAFC; background: transparent;")
        gul.addWidget(self.global_upd_lbl, 1)
        self.global_upd_pbar = QProgressBar()
        self.global_upd_pbar.setRange(0, 100)
        self.global_upd_pbar.setValue(0)
        self.global_upd_pbar.setFixedWidth(210)
        gul.addWidget(self.global_upd_pbar)
        self.btn_global_restart = QPushButton("🔄 إعادة تشغيل الآن للتفعيل")
        self.btn_global_restart.setObjectName("GoldBtn")
        self.btn_global_restart.setVisible(False)
        self.btn_global_restart.clicked.connect(self._restart_now)
        gul.addWidget(self.btn_global_restart)
        b_hide_strip = QPushButton("✕")
        b_hide_strip.setObjectName("WinBtn")
        b_hide_strip.setFixedSize(24, 22)
        b_hide_strip.clicked.connect(lambda: self.global_upd_bar.setVisible(False))
        gul.addWidget(b_hide_strip)
        sv.addWidget(self.global_upd_bar)

        # v29.0 CLEAN 1-ROW COMMAND STRIP (Zero Clutter!)
        qbar = QFrame()
        qbar.setObjectName("QuickBar")
        qbar.setFixedHeight(38)
        ql = QHBoxLayout(qbar)
        ql.setContentsMargins(12, 4, 12, 4)
        ql.setSpacing(7)

        b_sh_fame = QPushButton("🟢 فيم فقط [F6]")
        b_sh_fame.setStyleSheet("background:#14532D; color:#FFFFFF; border:1px solid #22C55E; border-radius:6px; padding:4px 10px; font-weight:900; font-size:11px;")
        b_sh_fame.clicked.connect(lambda: self.apply_preset("fame"))
        b_sh_money = QPushButton("🟡 فلوس وبريميم [F7]")
        b_sh_money.setStyleSheet("background:#713F12; color:#FEF08A; border:1px solid #FACC15; border-radius:6px; padding:4px 10px; font-weight:900; font-size:11px;")
        b_sh_money.clicked.connect(lambda: self.apply_preset("gather"))
        b_sh_mist = QPushButton("🟣 Mists & Abbey")
        b_sh_mist.setStyleSheet("background:#4C1D95; color:#F3E8FF; border:1px solid #A855F7; border-radius:6px; padding:4px 10px; font-weight:900; font-size:11px;")
        b_sh_mist.clicked.connect(lambda: self.apply_preset("mists"))
        b_sh_caer = QPushButton("🔴 Caerleon [F5]")
        b_sh_caer.setStyleSheet("background:#7F1D1D; color:#FEE2E2; border:1px solid #EF4444; border-radius:6px; padding:4px 10px; font-weight:900; font-size:11px;")
        b_sh_caer.clicked.connect(lambda: self.apply_preset("caerleon"))
        self.b_quick_af = QPushButton("🤖 أوتو فارم: متوقف")
        self.b_quick_af.setStyleSheet("background:#0F172A; color:#38BDF8; border:1px solid #0284C7; border-radius:6px; padding:4px 10px; font-weight:900; font-size:11px;")
        self.b_quick_af.setToolTip("تشغيل / إيقاف سريع للأوتو فارم الذكي (يعمل داخل Albion Online فقط • END للإيقاف الفوري)")
        self.b_quick_af.clicked.connect(self.toggle_autofarm)
        for bt in (b_sh_fame, b_sh_money, b_sh_mist, b_sh_caer, self.b_quick_af):
            ql.addWidget(bt)

        self.cb_sfocus = QComboBox()
        self.cb_sfocus.setFixedHeight(26)
        self.cb_sfocus.setStyleSheet("background:#15121B; color:#F8FAFC; border:1px solid #334155; border-radius:6px; padding:2px 8px; font-weight:800; font-size:11px;")
        self._sfocus_keys = ["all", "hide", "fiber", "ore", "log", "rock", "mists", "tracks"]
        self.cb_sfocus.addItems(["🎯 الكل (موارد + وحوش)", "🦌 جلد فقط", "🌿 فايبر فقط", "⛏️ أور فقط", "🪵 خشب فقط", "🪨 حجر فقط", "🌫️ ميست/Abbey", "🐾 تتبّع فقط"])
        cur_sf = str(self.state.cfg.get("single_focus", "all"))
        if cur_sf in self._sfocus_keys:
            self.cb_sfocus.setCurrentIndex(self._sfocus_keys.index(cur_sf))
        self.cb_sfocus.currentIndexChanged.connect(lambda i: self._set_single_focus(self._sfocus_keys[i]))
        ql.addWidget(self.cb_sfocus)

        self.cb_map_q = QComboBox()
        self.cb_map_q.setFixedHeight(26)
        self.cb_map_q.setStyleSheet("background:#15121B; color:#FACC15; border:1px solid #854D0E; border-radius:6px; padding:2px 8px; font-weight:800; font-size:10.5px;")
        self._map_q_keys = [k for k, _ in MAP_QUALITY_PRESETS]
        self.cb_map_q.addItems([lbl for _, lbl in MAP_QUALITY_PRESETS])
        cur_mq = str(self.state.cfg.get("map_quality", "ultra_vivid"))
        if cur_mq in self._map_q_keys:
            self.cb_map_q.setCurrentIndex(self._map_q_keys.index(cur_mq))
        self.cb_map_q.currentIndexChanged.connect(lambda i: self._on_map_quality_changed(self._map_q_keys[i]))
        ql.addWidget(self.cb_map_q)

        ql.addStretch()

        def _bump_zoom(delta: float):
            nz = max(0.30, min(2.0, round(float(self.state.cfg.get("zoom", 0.54)) + delta, 2)))
            self._set_cfg("zoom", nz)
            if hasattr(self, "z_lbl"):
                self.z_lbl.setText(f"🔍 الزوم: {int(nz * 100)}%")

        b_zm_out = QPushButton("🔍 −")
        b_zm_out.setObjectName("QuickPill")
        b_zm_out.setFixedWidth(44)
        b_zm_out.clicked.connect(lambda: _bump_zoom(-0.08))
        b_zm_in = QPushButton("🔍 +")
        b_zm_in.setObjectName("QuickPill")
        b_zm_in.setFixedWidth(44)
        b_zm_in.clicked.connect(lambda: _bump_zoom(+0.08))
        ql.addWidget(b_zm_out)
        ql.addWidget(b_zm_in)
        sv.addWidget(qbar)

        body = QWidget()
        bl = QHBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        sv.addWidget(body, 1)

        # ================= SLEEK LEFT SOLO LAUNCH RAIL =================
        sb_frame = QFrame()
        self._radar_sb_frame = sb_frame
        sb_frame.setObjectName("Sidebar")
        sb_frame.setFixedWidth(292)
        sb = QVBoxLayout(sb_frame)
        sb.setContentsMargins(10, 10, 10, 10)
        sb.setSpacing(8)

        # VenDetta Signature Brand Hero Card at top of Sidebar
        hero = QFrame()
        hero.setObjectName("BrandHero")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(10, 8, 10, 8)
        hl.setSpacing(9)
        if emblem_path.exists():
            h_ico = QLabel()
            h_ico.setStyleSheet("background: transparent;")
            h_ico.setPixmap(QPixmap(str(emblem_path)).scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            hl.addWidget(h_ico)
        hv = QVBoxLayout()
        hv.setSpacing(1)
        h_name = QLabel("VENDETTA")
        h_name.setStyleSheet("font-size: 15px; font-weight: 900; letter-spacing: 2.2px; color: #FFFFFF; background: transparent;")
        h_sub = QLabel("APEX COMFORT • ZERO NOISE")
        h_sub.setStyleSheet("font-size: 9.5px; font-weight: 800; letter-spacing: 1.0px; color: #38BDF8; background: transparent;")
        hv.addWidget(h_name)
        hv.addWidget(h_sub)
        hl.addLayout(hv, 1)
        sb.addWidget(hero)

        self.btn_lock = QPushButton("🔓 تحريك الرادار [F8]")
        self.btn_lock.setObjectName("MoveBtn")
        self.btn_lock.setCheckable(True)
        self.btn_lock.clicked.connect(lambda: self.overlay.set_locked(self.btn_lock.isChecked()))
        sb.addWidget(self.btn_lock)

        snap_row = QHBoxLayout()
        b_sq_sb = QPushButton("⬜ كلاسيك مربع ✅")
        b_sq_sb.setObjectName("CyanBtn")
        b_sq_sb.setToolTip("الشكل الكلاسيكي الواسع (مساحة أكبر 27% + خريطة حقيقية)")
        b_sq_sb.clicked.connect(self.overlay.restore_classic_square)
        b_360_sb = QPushButton("⭕ دائري 360°")
        b_360_sb.setObjectName("SecBtn")
        b_360_sb.clicked.connect(self.overlay.restore_standalone_360)
        snap_row.addWidget(b_sq_sb)
        snap_row.addWidget(b_360_sb)
        sb.addLayout(snap_row)

        # v29.0 Removed duplicate sidebar presets -> Profile Card fits cleanly with ZERO clipping!

        self.pie_btn = QPushButton("🥧 تايمر Pork Pie [F9]: 30:00")
        self.pie_btn.setObjectName("GoldBtn")
        self.pie_btn.clicked.connect(self.start_pie)
        sb.addWidget(self.pie_btn)

        # v25.0 LIVE OPENED-ACCOUNT PROFILE CARD ON SIDEBAR (Shows exact live account data read from Albion!)
        dc = QFrame()
        dc.setObjectName("KpiCard")
        dl = QVBoxLayout(dc)
        dl.setContentsMargins(10, 9, 10, 9)
        dl.setSpacing(4)

        self.prof_sync_lbl = QLabel("🟡 اعبر بوابة ماب لقراءة بروفيلك Live")
        self.prof_sync_lbl.setAlignment(Qt.AlignCenter)
        self.prof_sync_lbl.setStyleSheet(
            "background: rgba(245, 158, 11, 0.16); color: #FDE68A; border: 1px solid #F59E0B; "
            "border-radius: 6px; padding: 3px 5px; font-weight: 900; font-size: 10.2px;"
        )
        dl.addWidget(self.prof_sync_lbl)

        nm_row = QHBoxLayout()
        nm_row.setSpacing(4)
        self.prof_name_lbl = QLabel("👤 البروفيل: بانتظار الدخول...")
        self.prof_name_lbl.setWordWrap(True)
        self.prof_name_lbl.setStyleSheet("color: #FFFFFF; font-weight: 900; font-size: 13px; padding-top: 2px;")
        nm_row.addWidget(self.prof_name_lbl, 1)
        b_edit_nm = QPushButton("✏️")
        b_edit_nm.setFixedSize(24, 22)
        b_edit_nm.setObjectName("SecBtn")
        b_edit_nm.setToolTip("اكتب اسم شخصيتك الصحيح في ألبيون لسحب بياناتك الرسمية فوراً")
        def _prompt_char_name():
            from PySide6.QtWidgets import QInputDialog
            cur_n = str(self.state.self_char_name or self.state.cfg.get("manual_char_name") or "")
            val_n, ok_n = QInputDialog.getText(self, "اسم شخصيتك في ألبيون", "اكتب اسم شخصيتك بالظبط (مثال: Draith):", text=cur_n)
            if ok_n and val_n.strip():
                cn = val_n.strip()
                with self.state.lock:
                    self.state.self_char_name = cn
                    self.state.cfg["manual_char_name"] = cn
                self.state.save_settings()
                self.prof_name_lbl.setText(f"👤 {cn}")
                try:
                    self.state.profile_api.fetch_async(cn, self.state.self_server_tag or "EU")
                except Exception:
                    pass
        b_edit_nm.clicked.connect(_prompt_char_name)
        nm_row.addWidget(b_edit_nm)
        dl.addLayout(nm_row)

        self.prof_verify_lbl = QLabel("⏳ الاسم • ⏳ API • ⏳ IP • ⏳ السيلفر")
        self.prof_verify_lbl.setWordWrap(True)
        self.prof_verify_lbl.setStyleSheet("color: #94A3B8; font-weight: 800; font-size: 9.8px; background: rgba(15,23,42,0.55); border-radius: 5px; padding: 3px 5px;")
        dl.addWidget(self.prof_verify_lbl)

        w_row = QHBoxLayout()
        w_row.setSpacing(4)
        self.prof_wallet_lbl = QLabel("🪙 السيلفر: بانتظار حركة كوين")
        self.prof_wallet_lbl.setWordWrap(True)
        self.prof_wallet_lbl.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 11.4px;")
        w_row.addWidget(self.prof_wallet_lbl, 1)
        b_edit_sil = QPushButton("✏️")
        b_edit_sil.setFixedSize(24, 22)
        b_edit_sil.setObjectName("SecBtn")
        b_edit_sil.setToolTip("اكتب رصيد السيلفر الحالي يدوياً (أو التقط 1 سيلفر في اللعبة وهيتقرأ أوتوماتيك)")
        b_edit_sil.clicked.connect(self._prompt_manual_silver)
        w_row.addWidget(b_edit_sil)
        dl.addLayout(w_row)

        self.prof_gear_lbl = QLabel("⚔️ السلاح: —  |  IP: —")
        self.prof_gear_lbl.setWordWrap(True)
        self.prof_gear_lbl.setStyleSheet("color: #38BDF8; font-weight: 800; font-size: 11px;")
        dl.addWidget(self.prof_gear_lbl)

        self.prof_fame_tot_lbl = QLabel("⭐ فيم الأكونت: —  |  ⛏️ أدوات: —")
        self.prof_fame_tot_lbl.setWordWrap(True)
        self.prof_fame_tot_lbl.setStyleSheet("color: #E2E8F0; font-weight: 800; font-size: 10.8px;")
        dl.addWidget(self.prof_fame_tot_lbl)

        self.prof_pts_lbl = QLabel("📘 LP: —  •  🔥 Focus: —  •  🛡️ Might: —")
        self.prof_pts_lbl.setWordWrap(True)
        self.prof_pts_lbl.setStyleSheet("color: #C4B5FD; font-weight: 800; font-size: 10.5px;")
        dl.addWidget(self.prof_pts_lbl)

        self.kpi_bag_lbl = QLabel("🎒 الشنطة: 0  |  💰 الطلعة: +0")
        self.kpi_bag_lbl.setStyleSheet("color: #F5D58B; font-weight: 800; font-size: 11px;")
        dl.addWidget(self.kpi_bag_lbl)

        self.kpi_prem_lbl = QLabel("👑 Premium الحي (3750g): جاري التحديث...")
        self.kpi_prem_lbl.setWordWrap(True)
        self.kpi_prem_lbl.setStyleSheet("color: #FACC15; font-weight: 900; font-size: 10.8px;")
        dl.addWidget(self.kpi_prem_lbl)

        self.kpi_fresh_lbl = QLabel("🔍 الماب: بانتظار البيانات...")
        self.kpi_fresh_lbl.setWordWrap(True)
        self.kpi_fresh_lbl.setStyleSheet("color: #7DD3FC; font-weight: 800; font-size: 10.4px;")
        dl.addWidget(self.kpi_fresh_lbl)

        # Hidden compatibility labels so analytics/other methods never break
        self.kpi_trip_lbl = QLabel("")
        self.kpi_trip_lbl.setVisible(False)
        self.kpi_fame_lbl = QLabel("")
        self.kpi_fame_lbl.setVisible(False)
        self.kpi_silver_lbl = QLabel("")
        self.kpi_silver_lbl.setVisible(False)
        self.kpi_refine_lbl = QLabel("")
        self.kpi_refine_lbl.setVisible(False)
        self.density_lbl = QLabel("")
        self.density_lbl.setVisible(False)

        b_scan_prof = QPushButton("📸 تحديث البروفيل [F1 / I]")
        b_scan_prof.setObjectName("CyanBtn")
        b_scan_prof.setFixedHeight(27)
        b_scan_prof.setToolTip("افتح الشنطة بحرف I في اللعبة واضغط هنا أو F1 لقراءة اسمك والـ IP والسيلفر والذهب فوراً بدقة 100%!")
        b_scan_prof.clicked.connect(self.trigger_screen_profile_scan)
        dl.addWidget(b_scan_prof)

        b_new_trip = QPushButton("🔄 تصفير عدّاد الطلعة")
        b_new_trip.setObjectName("SecBtn")
        b_new_trip.setFixedHeight(24)
        b_new_trip.clicked.connect(self._reset_session)
        dl.addWidget(b_new_trip)
        sb.addWidget(dc)

        sb.addStretch()

        # Engine Status Card
        sc = QFrame()
        sc.setObjectName("Card")
        sl = QVBoxLayout(sc)
        sl.setContentsMargins(9, 8, 9, 8)
        sl.setSpacing(5)
        self.status_lbl = QLabel("🟡 جاري تشغيل المحرك...")
        self.status_lbl.setStyleSheet("color: #FACC15; font-weight: 900;")
        self.fps_lbl = QLabel("⚙️ الأداء: 144 FPS Active")
        self.fps_lbl.setStyleSheet("color: #94A3B8; font-size: 10.5px; font-weight: 700;")
        sl.addWidget(self.status_lbl)
        sl.addWidget(self.fps_lbl)
        self.btn_build_eng = QPushButton("🔨 بناء المحرك تلقائياً الآن")
        self.btn_build_eng.setObjectName("CyanBtn")
        self.btn_build_eng.setVisible(False)
        self.btn_build_eng.clicked.connect(self.build_engine_in_app)
        sl.addWidget(self.btn_build_eng)

        btn_rst = QPushButton("⚡ إعادة تشغيل نظيفة")
        btn_rst.setObjectName("DangerBtn")
        btn_rst.clicked.connect(self.restart_engine)
        sl.addWidget(btn_rst)
        sb.addWidget(sc)
        bl.addWidget(sb_frame)

        # ================= RIGHT AREA: KPI STRIP + 5 CLEAN TABS =================
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(10, 10, 10, 8)
        rl.setSpacing(8)

        top_card = QFrame()
        self._radar_top_card = top_card
        top_card.setObjectName("KpiCard")
        th = QHBoxLayout(top_card)
        th.setContentsMargins(12, 8, 12, 8)
        self.zone_lbl = QLabel("📍 الخريطة: اعبر أي بوابة لتحديد الماب تلقائياً...")
        self.zone_lbl.setStyleSheet("font-size: 13px; font-weight: 900; color: #FDE047;")
        self.stats_lbl = QLabel("🗺️ Hotspots: 0  |  💰 الرزق حولك: 0 Silver")
        self.stats_lbl.setStyleSheet("font-size: 11.5px; font-weight: 800; color: #34D399;")
        th.addWidget(self.zone_lbl)
        th.addStretch()
        th.addWidget(self.stats_lbl)
        rl.addWidget(top_card)

        # Quick Best-Zone-Right-Now Strip (1-Click Copy for Solo Progression!)
        adv_strip = QFrame()
        self._radar_adv_strip = adv_strip
        adv_strip.setObjectName("Card")
        ash = QHBoxLayout(adv_strip)
        ash.setContentsMargins(10, 5, 10, 5)
        ash.setSpacing(8)
        self.best_zone_strip_lbl = QLabel("🎯 أحسن ماب دلوقتي: جاري الحساب...")
        self.best_zone_strip_lbl.setStyleSheet("font-size: 12px; font-weight: 900; color: #F5D58B; background: transparent;")
        ash.addWidget(self.best_zone_strip_lbl, 1)
        self._top_rec_zone_name = ""
        b_copy_best = QPushButton("📋 نسخ اسم الماب")
        b_copy_best.setObjectName("CopyBtn")
        b_copy_best.clicked.connect(lambda: self.copy_ping(self._top_rec_zone_name) if self._top_rec_zone_name else None)
        ash.addWidget(b_copy_best)
        b_open_adv = QPushButton("🧭 عرض أفضل 6 مابات")
        b_open_adv.setObjectName("SecBtn")
        b_open_adv.clicked.connect(lambda: self._open_extra_subtab(1))
        ash.addWidget(b_open_adv)
        rl.addWidget(adv_strip)

        # v61.7 ULTRA-CLEAN 6-TAB ARCHITECTURE (Direct 1-Click Albion Profit Nexus × Caerleon BM Tab!)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(False)

        self._tab_main = self._build_tab_superhero()
        self._tab_caerleon = self._build_tab_unified_profit_nexus()
        self._tab_map = self._build_tab_live_map()
        self._tab_safety = self._build_tab_survival_stream()

        # Tab 5 (index 4): Unified System Doctor + Live Truth/Demo (2 clean sub-tabs)
        self._diag_subtabs = QTabWidget()
        self._tab_doctor_inner = self._build_tab_full_doctor()
        self._tab_truth_inner = self._build_tab_test_and_demo()
        self._diag_subtabs.addTab(self._tab_doctor_inner, "🩺 الفحص الشامل (13 قسم)")
        self._diag_subtabs.addTab(self._tab_truth_inner, "🧪 فحص الباكتات والديمو")

        # Tab 6 (index 5): Extra Power Tools (cleanly tucked away so main bar stays minimal!)
        self._extra_subtabs = QTabWidget()
        self._extra_subtabs.addTab(self._build_tab_fame_resources(), "⚡ الفيم والموارد")
        self._extra_subtabs.addTab(self._build_tab_zone_advisor(), "🧭 أحسن ماب")
        self._extra_subtabs.addTab(self._build_tab_armory_market(), "🛒 البيلدات والسوق")
        self._extra_subtabs.addTab(self._build_tab_faction_zvz(), "⚔️ حرب الفاكشن")
        self._extra_subtabs.addTab(self._build_tab_autofarm(), "🤖 الأوتو فارم")
        self._extra_subtabs.addTab(self._build_tab_analytics_replay(), "📊 الأرباح")
        self._extra_subtabs.addTab(self._build_tab_evolution(), "🚀 التحديثات")

        self.tabs.addTab(self._tab_main, "🎯 التركيز والقيادة")
        self.tabs.addTab(self._tab_caerleon, "💰 Profit Nexus & كيرليون")
        self.tabs.addTab(self._tab_map, "📡 الخريطة والرادار")
        self.tabs.addTab(self._tab_safety, "🛡️ الأمان والصوت")
        self.tabs.addTab(self._diag_subtabs, "🩺 فحص النظام")
        self.tabs.addTab(self._extra_subtabs, "⚙️ أدوات إضافية")
        self._profit_chrome_pinned = False
        self.tabs.currentChanged.connect(self._on_main_tab_changed)
        rl.addWidget(self.tabs, 1)

        bl.addWidget(right, 1)

        # Hotkeys (F4 disabled to prevent accidental map hide!)
        QShortcut(QKeySequence(Qt.Key_F2), self).activated.connect(self.overlay.toggle_full_zone_m_map)
        QShortcut(QKeySequence(Qt.Key_F3), self).activated.connect(self.btn_demo.click)
        QShortcut(QKeySequence(Qt.Key_F5), self).activated.connect(lambda: self.apply_preset("caerleon"))
        QShortcut(QKeySequence(Qt.Key_F6), self).activated.connect(lambda: self.apply_preset("fame"))
        QShortcut(QKeySequence(Qt.Key_F7), self).activated.connect(lambda: self.apply_preset("gather"))
        QShortcut(QKeySequence(Qt.Key_F8), self).activated.connect(self.btn_lock.click)
        QShortcut(QKeySequence(Qt.Key_F9), self).activated.connect(self.start_pie)
        QShortcut(QKeySequence(Qt.Key_F10), self).activated.connect(self.btn_pill.click)
        QShortcut(QKeySequence(Qt.Key_F11), self).activated.connect(self.btn_stream.click)
        QShortcut(QKeySequence(Qt.Key_Insert), self).activated.connect(self.btn_vis.click)

        self._hk_prev = {}
        if os.name == "nt":
            self.hk_timer = QTimer(self)
            self.hk_timer.timeout.connect(self._poll_hotkeys)
            self.hk_timer.start(120)

        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self._tick_ui)
        self.ui_timer.start(1000)

        self.overlay.show()
        self.overlay.setWindowOpacity(self.state.cfg.get("opacity", 0.95))
        self.apply_stream_proof_all()
        self.refresh_players_ui()
        self.refresh_killfeed_ui()
        self.refresh_evolution_stats()
        self.start_clean_engine()

        if self.state.cfg.get("auto_update_on_launch", True):
            QTimer.singleShot(1600, lambda: self.trigger_auto_update(force=False))
        if self.state.cfg.get("auto_adapt_game_patches", True):
            QTimer.singleShot(3800, lambda: self.state.patch_healer.check_and_adapt_async(globals(), force=False))
        self.refresh_zone_advisor()
        self.refresh_plugins_ui()
        if self.state.cfg.get("auto_sync_prices_launch", True):
            QTimer.singleShot(3000, self.trigger_market_sync)
        just_upd = self.updater.consume_just_updated()
        if just_upd:
            v_to = just_upd.get("to", self.updater.get_local_version())
            v_from = just_upd.get("from", "")
            cnt = just_upd.get("count", 0)
            self.global_upd_bar.setObjectName("UpdateTopStrip")
            self.global_upd_bar.setVisible(True)
            self.global_upd_pbar.setValue(100)
            self.global_upd_lbl.setText(f"🎉 تم تفعيل التحديث بنجاح: v{v_from} ➔ v{v_to} ({cnt} ملفات محدثة) ✅")
            self._set_ver_pill(f"✨ محدّث v{v_to}", "VerPillOk")
            self.state.trigger_banner(
                f"🎉 تم التحديث بنجاح إلى الإصدار v{v_to}!",
                "#15803D", 700,
                detail=f"تم دمج {cnt} ملفات بنجاح مع الحفاظ الكامل على إعداداتك!",
                flash=False
            )
        if self.updater.config.get("auto_check_ota", True) and self.updater.config.get("manifest_url"):
            QTimer.singleShot(4200, self.trigger_ota_check)
        QTimer.singleShot(3500, self._auto_sync_local_maps_on_boot)

    def _emit_log_safe(self, msg: str):
        try:
            self.state.log_signal.emit(msg)
        except Exception:
            pass

    def _hot_reload_dbs(self):
        self.db.load_databases()
        self.state.evolution_changed.emit()

    def _on_prices_updated(self, prices: dict):
        self.db.update_market_prices(prices)
        self.state.evolution_changed.emit()

    def _mk_chk(self, key: str, label: str, extra_cb=None) -> QCheckBox:
        cb = QCheckBox(label)
        cb.setChecked(bool(self.state.cfg.get(key, True)))
        def _handler(st, k=key):
            self._set_cfg(k, bool(st))
            if extra_cb:
                extra_cb(bool(st))
        cb.stateChanged.connect(_handler)
        self._chk_map[key] = cb
        return cb

    def _set_cfg(self, key: str, val):
        with self.state.lock:
            self.state.cfg[key] = val
            rm = self.state.cfg.setdefault("res_matrix", {})
            if key in ("res_hide", "res_log", "res_fiber", "res_ore", "res_rock"):
                rk_s = key[4:]
                row_s = rm.setdefault(rk_s, {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True})
                row_s["on"] = bool(val)
            elif key == "min_tier":
                mt_v = max(1, min(8, int(val)))
                for rk_s in ("hide", "log", "fiber", "ore", "rock"):
                    row_s = rm.setdefault(rk_s, {"on": True, "min_t": mt_v, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True})
                    row_s["min_t"] = mt_v
                    if int(row_s.get("max_t", 8)) < mt_v:
                        row_s["max_t"] = mt_v
            elif key in ("ench_0", "ench_1", "ench_2", "ench_3", "ench_4"):
                ek_s = "e" + key[-1]
                for rk_s in ("hide", "log", "fiber", "ore", "rock"):
                    row_s = rm.setdefault(rk_s, {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True})
                    row_s[ek_s] = bool(val)
        mw = getattr(self, "_res_mat_widgets", None)
        if isinstance(mw, dict):
            if key in ("res_hide", "res_log", "res_fiber", "res_ore", "res_rock") and key[4:] in mw:
                cb_w = mw[key[4:]]["on"]
                cb_w.blockSignals(True); cb_w.setChecked(bool(val)); cb_w.blockSignals(False)
            elif key == "min_tier":
                ix_m = max(0, min(7, int(val) - 1))
                for wd in mw.values():
                    wd["min_t"].blockSignals(True); wd["min_t"].setCurrentIndex(ix_m); wd["min_t"].blockSignals(False)
            elif key in ("ench_0", "ench_1", "ench_2", "ench_3", "ench_4"):
                ek_w = "e" + key[-1]
                for wd in mw.values():
                    wd[ek_w].blockSignals(True); wd[ek_w].setChecked(bool(val)); wd[ek_w].blockSignals(False)
        self.state.save_settings()

    # ================= TAB 1: LIVE RADAR & SOLO THREAT CARDS =================
    def _set_single_focus(self, sf: str):
        self._set_cfg("single_focus", sf)
        if sf == "all":
            self._set_cfg("focus_mode", "dual")
            self.state.trigger_banner("🎯 تم تفعيل عرض الكل (الوضع المزدوج)", "#0891B2", 0, flash=False)
        else:
            self._set_cfg("focus_mode", "dual")
            self.state.trigger_banner(f"🎯 وضع التركيز الجراحي: {sf.upper()} فقط!", "#7C3AED", 0, flash=False)
        self.overlay.update()

    def _build_tab_full_doctor(self) -> QWidget:
        """v59.8 Dedicated All-In-One Deep System & Map Doctor Tab:
        Inspects EVERY subsystem live (Engine, OP_MOVE, Map file/size/shape/rotation/bounds, XorCode,
        Resources & hidden filters, Mobs, HUD/Arrows, FPS, Audio, Auto-Patch, DBs, Runtime Errors)
        + 1-Click Auto-Fix + 1-Click Copy/Save Report!"""
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)

        c_doc = QFrame()
        c_doc.setObjectName("Card")
        dl = QVBoxLayout(c_doc)
        dl.setContentsMargins(12, 10, 12, 10)
        dl.setSpacing(8)

        dh = QLabel("🩺 مركز الفحص الشامل لكل النظام والخريطة (يطلّع أي خطأ مخفي بالاسم والسبب ويصلّحه بضغطة)")
        dh.setStyleSheet("color: #38BDF8; font-weight: 900; font-size: 13.5px;")
        dl.addWidget(dh)

        self.doc_summary_lbl = QLabel("⏳ اضغط «🩺 فحص شامل لكل حاجة الآن» لفحص الخريطة والمحرك والباكتات والموارد والتشفير وسجل الأخطاء...")
        self.doc_summary_lbl.setWordWrap(True)
        self.doc_summary_lbl.setStyleSheet(
            "background: rgba(56, 189, 248, 0.14); color: #E0F2FE; border: 1.4px solid #38BDF8; "
            "border-radius: 8px; padding: 8px 12px; font-weight: 900; font-size: 12.2px;"
        )
        dl.addWidget(self.doc_summary_lbl)

        br = QHBoxLayout()
        b_scan = QPushButton("🩺 فحص شامل لكل حاجة الآن (13 قسم)")
        b_scan.setStyleSheet("background: #0284C7; color: #FFFFFF; border: 1.5px solid #38BDF8; border-radius: 7px; padding: 9px 12px; font-weight: 900; font-size: 12px;")
        b_scan.clicked.connect(lambda: self._run_full_system_doctor(run_math=True))

        b_fix = QPushButton("🛠️ إصلاح تلقائي لكل الأخطاء (الخريطة + الموارد + التشفير)")
        b_fix.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 7px; padding: 9px 12px; font-weight: 900; font-size: 12px;")
        b_fix.clicked.connect(self._run_auto_fix_all)

        b_cp = QPushButton("📋 نسخ التقرير كامل")
        b_cp.setObjectName("CopyBtn")
        def _copy_doc_rep():
            QApplication.clipboard().setText(self.doc_report_box.toPlainText())
            self.state.trigger_banner("📋 تم نسخ تقرير الفحص الشامل كامل للحافظة — ابعتهولي لو في أي خطأ!", "#0284C7", 0, flash=False)
        b_cp.clicked.connect(_copy_doc_rep)

        b_save = QPushButton("💾 حفظ في ملف logs")
        b_save.setObjectName("SecBtn")
        def _save_doc_rep():
            try:
                lp = BASE / "logs"
                lp.mkdir(exist_ok=True)
                out_f = lp / "full_system_audit.txt"
                out_f.write_text(self.doc_report_box.toPlainText(), encoding="utf-8")
                self.state.trigger_banner(f"💾 تم حفظ التقرير في logs/{out_f.name} ✅", "#15803D", 0, flash=False)
            except Exception as _se:
                self.state.trigger_banner(f"⚠️ فشل حفظ التقرير: {_se}", "#DC2626", 0, flash=False)
        b_save.clicked.connect(_save_doc_rep)

        br.addWidget(b_scan, 2)
        br.addWidget(b_fix, 2)
        br.addWidget(b_cp, 1)
        br.addWidget(b_save, 1)
        dl.addLayout(br)

        # Quick Map Emergency Controls right inside the Doctor tab!
        mr = QHBoxLayout()
        b_m_lock = QPushButton("🔍 قفل الماب الحالية من اللعبة")
        b_m_lock.setObjectName("CyanBtn")
        b_m_lock.clicked.connect(lambda: (self._maybe_zero_gate_zone_sync(force=True), QTimer.singleShot(1400, lambda: self._run_full_system_doctor(run_math=False))))
        b_m_rot = QPushButton("🔄 لف الخريطة 90°")
        b_m_rot.setObjectName("SecBtn")
        def _doc_rot_bg():
            nr = (int(self.state.cfg.get("map_bg_rot_deg", 270)) + 90) % 360
            self._set_cfg("map_bg_rot_deg", nr)
            self.overlay.update()
            self._run_full_system_doctor(run_math=False)
        b_m_rot.clicked.connect(_doc_rot_bg)
        b_m_flp = QPushButton("🪞 عكس الخريطة")
        b_m_flp.setObjectName("SecBtn")
        def _doc_flp_bg():
            self._set_cfg("map_bg_flip_x", not bool(self.state.cfg.get("map_bg_flip_x", False)))
            self.overlay.update()
            self._run_full_system_doctor(run_math=False)
        b_m_flp.clicked.connect(_doc_flp_bg)
        b_m_rel = QPushButton("🗑️ مسح كاش الماب الحالية وإعادة تحميلها")
        b_m_rel.setObjectName("SecBtn")
        def _doc_rel_map():
            if self.state.zone_id:
                self.db.clear_zone_map_cache(self.state.zone_id)
                self.overlay.update()
                QTimer.singleShot(1200, lambda: self._run_full_system_doctor(run_math=False))
        b_m_rel.clicked.connect(_doc_rel_map)
        mr.addWidget(b_m_lock, 1)
        mr.addWidget(b_m_rot, 1)
        mr.addWidget(b_m_flp, 1)
        mr.addWidget(b_m_rel, 1)
        dl.addLayout(mr)

        # v61.2 MASTER 48-STATE MAP CONTROLS (Auto-hides Dashboard to photograph real Minimap + Scale Toggle + Native cluster.bin!)
        mr2 = QHBoxLayout()
        b_m_cal16 = QPushButton("🎯 معايرة تلقائية للخريطة من المينيماب (48 احتمال — يُخفي اللوحة لحظة)")
        b_m_cal16.setStyleSheet("background: #7C3AED; color: #FFFFFF; border: 1.4px solid #C4B5FD; border-radius: 7px; padding: 7px 10px; font-weight: 900;")
        b_m_cal16.clicked.connect(self._run_auto_calibrate_map_16)

        b_m_mode = QPushButton(f"💠 شكل: {str(self.state.cfg.get('map_bg_mode', 'auto')).upper()}")
        b_m_mode.setObjectName("SecBtn")
        def _doc_cycle_mode():
            cur_m = str(self.state.cfg.get("map_bg_mode", "auto")).lower()
            nxt_m = "diamond" if cur_m in ("auto", "square") else "square"
            self._set_cfg("map_bg_mode", nxt_m)
            b_m_mode.setText(f"💠 شكل: {nxt_m.upper()}")
            self.overlay.update()
            self._run_full_system_doctor(run_math=False)
        b_m_mode.clicked.connect(_doc_cycle_mode)

        b_m_sc = QPushButton(f"📐 مقياس الصورة: {float(self.state.cfg.get('map_bg_scale', 1.0)):.2f}x")
        b_m_sc.setObjectName("SecBtn")
        def _doc_cycle_scale():
            cur_sc = round(float(self.state.cfg.get("map_bg_scale", 1.0)), 2)
            order = [1.0, 1.20, 0.85]
            nxt_sc = order[(order.index(cur_sc) + 1) % len(order)] if cur_sc in order else 1.0
            self._set_cfg("map_bg_scale", nxt_sc)
            b_m_sc.setText(f"📐 مقياس الصورة: {nxt_sc:.2f}x")
            self.overlay.update()
            self._run_full_system_doctor(run_math=False)
        b_m_sc.clicked.connect(_doc_cycle_scale)

        mr2.addWidget(b_m_cal16, 2)
        mr2.addWidget(b_m_mode, 1)
        mr2.addWidget(b_m_sc, 1)
        dl.addLayout(mr2)

        self.doc_report_box = QPlainTextEdit()
        self.doc_report_box.setReadOnly(True)
        self.doc_report_box.setMinimumHeight(420)
        dl.addWidget(self.doc_report_box, 1)
        lay.addWidget(c_doc, 1)

        # Auto-refresh quick audit every 2.5s ONLY while Doctor tab is visible!
        self._doc_live_timer = QTimer(self)
        self._doc_live_timer.setInterval(2500)
        self._doc_live_timer.timeout.connect(
            lambda: self._run_full_system_doctor(run_math=False)
            if (self.isVisible() and not self.isMinimized() and self.tabs.currentIndex() == 4 and self._diag_subtabs.currentIndex() == 0) else None
        )
        self._doc_live_timer.start()
        QTimer.singleShot(1100, lambda: self._run_full_system_doctor(run_math=True))

        sc.setWidget(w)
        return sc

    def _run_full_system_doctor(self, run_math: bool = True):
        if not hasattr(self, "doc_report_box"):
            return
        res = run_deep_full_audit(
            state=self.state,
            db=self.db,
            overlay=getattr(self, "overlay", None),
            screen_arrows=getattr(self, "screen_arrows", None),
            hud_banner=getattr(self, "hud_banner", None),
            build_strip=getattr(self, "build_strip", None),
            diag_ref=DIAG,
            base_dir=BASE,
            get_albion_rect_fn=get_albion_window_rect,
            is_port_open_fn=is_port_open,
            engine_port=ENGINE_PORT,
            run_math_proof=run_math,
        )
        fc, wc = res["fail_cnt"], res["warn_cnt"]
        if fc > 0:
            self.doc_summary_lbl.setStyleSheet(
                "background: rgba(239, 68, 68, 0.18); color: #FEE2E2; border: 1.5px solid #EF4444; "
                "border-radius: 8px; padding: 8px 12px; font-weight: 900; font-size: 12.2px;"
            )
        elif wc > 0:
            self.doc_summary_lbl.setStyleSheet(
                "background: rgba(245, 158, 11, 0.16); color: #FEF08A; border: 1.4px solid #F59E0B; "
                "border-radius: 8px; padding: 8px 12px; font-weight: 900; font-size: 12.2px;"
            )
        else:
            self.doc_summary_lbl.setStyleSheet(
                "background: rgba(34, 197, 94, 0.18); color: #DCFCE7; border: 1.5px solid #22C55E; "
                "border-radius: 8px; padding: 8px 12px; font-weight: 900; font-size: 12.2px;"
            )
        self.doc_summary_lbl.setText(f"🩺 نتيجة الفحص الشامل: {res['summary']}")
        if self.doc_report_box.toPlainText() != res["report_text"]:
            self.doc_report_box.setPlainText(res["report_text"])

    def _run_auto_calibrate_map_16(self):
        """v61.2 Temporarily hides Dashboard for 240ms so it NEVER photographs itself, then tests ALL 48 orientations
        (square/diamond x 0/90/180/270 x flip x 0.85/1.0/1.20 scale) against Albion's real bottom-right Minimap!"""
        with self.state.lock:
            zid = str(self.state.zone_id or "")
            lp_x, lp_y = float(self.state.lp_x), float(self.state.lp_y)
        if not zid:
            self.state.trigger_banner("⚠️ لم يتم تحديد الماب بعد — اضغط «قفل الماب الحالية» أو اعبر بوابة!", "#D97706", 0, flash=False)
            return
        win_r = get_albion_window_rect()
        if not win_r:
            self.state.trigger_banner("⚠️ افتح نافذة لعبة Albion Online أولاً ثم اضغط معايرة!", "#D97706", 0, flash=False)
            return
        mp, is_dia = self.db.get_zone_map_path(zid)
        if mp is None or not mp.exists():
            self.state.trigger_banner("⚠️ صورة الماب غير موجودة في الكاش بعد — اضغط «تحميل كل خرائط اللعبة»!", "#D97706", 0, flash=False)
            return
        if is_dia:
            self.db.clear_zone_map_cache(zid)
            self.state.trigger_banner("🗑️ تم مسح صورة `_captured` واستعادة صورة الماب الأصلية — اضغط معايرة مرة أخرى!", "#0284C7", 0, flash=False)
            return
        zinfo = self.db.get_zone_info(zid)
        bounds = getattr(self.state, "zone_native_bounds", None) or zinfo.get("bounds") or {}
        bmin = bounds.get("min", [-415.0, -415.0])
        bmax = bounds.get("max", [415.0, 415.0])

        was_dash_vis = self.isVisible()
        if was_dash_vis:
            self.hide()

        def _do_cal():
            try:
                res = calibrate_map_orientation_against_minimap(mp, bmin, bmax, lp_x, lp_y, albion_rect=win_r)
            finally:
                if was_dash_vis:
                    self.show()
            if not res.get("ok"):
                self.state.trigger_banner(f"⚠️ {res.get('reason', 'فشلت المعايرة')}", "#D97706", 0, flash=False)
                return
            self._set_cfg("map_bg_mode", res["mode"])
            self._set_cfg("map_bg_rot_deg", int(res["rot_deg"]))
            self._set_cfg("map_bg_flip_x", bool(res["flip_x"]))
            self._set_cfg("map_bg_scale", float(res.get("scale_mult", 1.0)))
            self.overlay.update()
            msg = f"🎯 تم ضبط الخريطة تلقائياً 1:1 -> {res['mode'].upper()} • {res['rot_deg']}° • Flip={res['flip_x']} • Scale={res.get('scale_mult',1.0):.2f}x (تطابق {int(res['score']*100)}%)!"
            self.state.trigger_banner(msg, "#15803D", 0, flash=False)
            self.append_log(f"[MAP-CAL48] {msg} | top3={res.get('top3')}")
            QTimer.singleShot(300, lambda: self._run_full_system_doctor(run_math=False))

        QTimer.singleShot(260, _do_cal)

    def _run_auto_fix_all(self):
        fixed = auto_fix_detected_issues(
            state=self.state,
            db=self.db,
            overlay=getattr(self, "overlay", None),
            zero_gate_fn=self._maybe_zero_gate_zone_sync,
        )
        if hasattr(self, "z_slider"):
            z_pct = max(35, min(240, int(round(float(self.state.cfg.get("zoom", 0.65)) * 100))))
            self.z_slider.blockSignals(True)
            self.z_slider.setValue(z_pct)
            self.z_slider.blockSignals(False)
            if hasattr(self, "z_lbl"):
                self.z_lbl.setText(f"🔍 الزوم: {z_pct}%")
        self.state.trigger_banner(f"🛠️ تم إصلاح {len(fixed)} إعدادات تلقائياً — جاري إعادة الفحص!", "#15803D", 0, flash=False)
        self.append_log("[DOCTOR AUTO-FIX] " + " | ".join(fixed))
        QTimer.singleShot(450, lambda: self._run_full_system_doctor(run_math=True))

    def _build_tab_test_and_demo(self) -> QWidget:
        """v57.0 Dedicated Diagnostics (12 Automated Self-Tests + Error Reader) & Authentic 12-Stage Packet Live Demo!"""
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)

        # Card 0 (v59.2): LIVE REAL-VS-FAKE PACKET TRUTH VERIFIER & MATHEMATICAL XORCODE SOLVER!
        c_truth = QFrame()
        c_truth.setObjectName("Card")
        trl = QVBoxLayout(c_truth)
        trl.setContentsMargins(12, 10, 12, 10)
        trl.setSpacing(7)
        th_l = QLabel("🔍 اختبار الحقيقة المباشر (هل البرنامج قاري بيانات حقيقية فعلاً؟ + فك تشفير XorCode من الباكتات بدون BattlEye)")
        th_l.setStyleSheet("color: #38BDF8; font-weight: 900; font-size: 13px;")
        trl.addWidget(th_l)

        self.truth_verdict_lbl = QLabel("⏳ جاري فحص الباكتات الحقيقية الواصلة من SovereignEngine.exe...")
        self.truth_verdict_lbl.setWordWrap(True)
        self.truth_verdict_lbl.setStyleSheet("background: rgba(56, 189, 248, 0.12); color: #E0F2FE; border: 1.2px solid #38BDF8; border-radius: 7px; padding: 7px 10px; font-weight: 900; font-size: 11.8px;")
        trl.addWidget(self.truth_verdict_lbl)

        self.xor_status_lbl = QLabel("🔓 حالة فك تشفير XorCode: بانتظار حركة لاعبين حقيقية (اقف ثانيتين في البورتال أو البلاك زون)...")
        self.xor_status_lbl.setWordWrap(True)
        self.xor_status_lbl.setStyleSheet("color: #FDE047; font-weight: 800; font-size: 11.5px;")
        trl.addWidget(self.xor_status_lbl)

        tb_r = QHBoxLayout()
        b_truth_now = QPushButton("🔍 فحص الحقيقة الآن (Live Proof)")
        b_truth_now.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 7px; padding: 7px 10px; font-weight: 900;")
        b_truth_now.clicked.connect(self._refresh_live_truth_panel)

        b_xor_solve = QPushButton("🔓 فك XorCode من الباكتات الآن")
        b_xor_solve.setStyleSheet("background: #0369A1; color: #FFFFFF; border: 1.5px solid #38BDF8; border-radius: 7px; padding: 7px 10px; font-weight: 900;")
        def _on_manual_xor_solve():
            ok_x, msg_x = self.state.xor_solver.attempt_solve()
            self.xor_status_lbl.setText(msg_x)
            self._refresh_live_truth_panel()
        b_xor_solve.clicked.connect(_on_manual_xor_solve)

        b_xor_bench = QPushButton("🧪 اختبار خوارزمية XOR (Proof)")
        b_xor_bench.setObjectName("GoldBtn")
        def _on_run_xor_bench():
            res_b = run_synthetic_xor_benchmark()
            ver = "✅ الخوارزمية سليمة 100%!" if res_b["ok"] else "⚠️ أعد المحاولة"
            self.truth_box.setPlainText(
                f"=== اختبار خوارزمية فك XorCode (Synthetic Benchmark — ليس داتا حية) ===\n"
                f"النتيجة: {ver}\n"
                f"المفتاح الحقيقي السري : {res_b['true_key']}\n"
                f"المفتاح اللي فكّيناه  : {res_b['solved_key']}\n"
                f"متوسط خطأ المسافة     : {res_b['avg_err_m']} متر (أقصى خطأ: {res_b['max_err_m']} متر)\n"
                f"وقت الحل              : {res_b['ms']} ms\n"
                f"اختبار رفض التشفير العشوائي (AES Noise): {'✅ تم الرفض (0 بيانات وهمية!)' if res_b['noise_rejected'] else '❌ فشل'}\n"
            )
        b_xor_bench.clicked.connect(_on_run_xor_bench)

        b_xor_rst = QPushButton("🔄 تصفير المفتاح")
        b_xor_rst.setObjectName("SecBtn")
        b_xor_rst.clicked.connect(lambda: (self.state.xor_solver.reset_key(clear_samples=False), self._refresh_live_truth_panel()))

        b_cp_raw = QPushButton("📋 نسخ الباكتات الخام")
        b_cp_raw.setObjectName("CopyBtn")
        b_cp_raw.clicked.connect(lambda: (QApplication.clipboard().setText(self.truth_box.toPlainText()), self.state.trigger_banner("📋 تم نسخ تقرير الباكتات الخام للحافظة!", "#0284C7", 0, flash=False)))

        tb_r.addWidget(b_truth_now, 2)
        tb_r.addWidget(b_xor_solve, 2)
        tb_r.addWidget(b_xor_bench, 2)
        b_auto_patch = QPushButton("🩹 تكييف أبديت اللعبة الآن")
        b_auto_patch.setStyleSheet("background: #6D28D9; color: #FFFFFF; border: 1.5px solid #C4B5FD; border-radius: 7px; padding: 7px 10px; font-weight: 900;")
        def _on_auto_patch_click():
            self.xor_status_lbl.setText("⏳ جاري فحص تحديثات Albion Online ومزامنة الـ EventCodes والـ OpCodes والداتا...")
            self.state.patch_healer.check_and_adapt_async(
                globals(), force=True,
                done_cb=lambda res: QTimer.singleShot(0, lambda r=res: (
                    self.xor_status_lbl.setText(f"🩹 Auto-Patch: {r.get('message', 'Done')}"),
                    self.state.trigger_banner(r.get("message", "✅ تم التحديث"), "#6D28D9", 0, flash=False),
                )),
            )
        b_auto_patch.clicked.connect(_on_auto_patch_click)
        tb_r.addWidget(b_auto_patch, 2)
        tb_r.addWidget(b_xor_rst, 1)
        tb_r.addWidget(b_cp_raw, 1)
        trl.addLayout(tb_r)

        self.truth_box = QPlainTextEdit()
        self.truth_box.setReadOnly(True)
        self.truth_box.setMinimumHeight(155)
        self.truth_box.setMaximumHeight(200)
        trl.addWidget(self.truth_box)
        lay.addWidget(c_truth)

        self._truth_ui_timer = QTimer(self)
        self._truth_ui_timer.setInterval(1200)
        self._truth_ui_timer.timeout.connect(lambda: self._refresh_live_truth_panel() if (self.isVisible() and not self.isMinimized() and self.tabs.currentIndex() == 4 and self._diag_subtabs.currentIndex() == 1) else None)
        self._truth_ui_timer.start()

        # Card 1: Authentic 12-Stage Live Packet Demo
        c_demo = QFrame()
        c_demo.setObjectName("Card")
        dl = QVBoxLayout(c_demo)
        dl.setContentsMargins(12, 10, 12, 10)
        dl.setSpacing(8)
        dh = QLabel("🎬 ديمو حي حقيقي 100% (بيحقن باكتات Photon حقيقية جوه نفس محرك البلاك زون والميست!)")
        dh.setStyleSheet("color: #FDE047; font-weight: 900; font-size: 13px;")
        dl.addWidget(dh)

        self.pkt_demo = AuthenticFullPacketDemo(self.state, log_cb=self._append_v57_demo_log)
        self.state._pkt_demo_ref = self.pkt_demo
        self._pkt_demo_timer = QTimer(self)
        self._pkt_demo_timer.setInterval(140)
        def _on_pkt_demo_tick():
            if self.pkt_demo.running:
                self.pkt_demo.tick(0.14)
            else:
                self._pkt_demo_timer.stop()
        self._pkt_demo_timer.timeout.connect(_on_pkt_demo_tick)

        dr = QHBoxLayout()
        b_dstart = QPushButton("▶ شغّل الديمو الكامل (12 موقف حي)")
        b_dstart.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 7px; padding: 8px 12px; font-weight: 900;")
        b_dstart.clicked.connect(lambda: (self.overlay.show(), self.pkt_demo.start_guided_run(), self._pkt_demo_timer.start()))
        b_darr = QPushButton("👥 تجربة تفريق الأدوار على الخريطة (5 حالات + فايت)")
        b_darr.setStyleSheet("background: #0369A1; color: #FFFFFF; border: 1.5px solid #38BDF8; border-radius: 7px; padding: 8px 12px; font-weight: 900;")
        b_darr.clicked.connect(lambda: (self.overlay.show(), self.pkt_demo.trigger_all_roles_map_showcase()))
        b_dstop = QPushButton("⏹ إيقاف الديمو")
        b_dstop.setStyleSheet("background: #991B1B; color: #FFFFFF; border: 1.5px solid #FCA5A5; border-radius: 7px; padding: 8px 12px; font-weight: 900;")
        b_dstop.clicked.connect(self.pkt_demo.stop)
        b_dclr = QPushButton("🧹 تفريغ الرادار")
        b_dclr.setObjectName("SecBtn")
        b_dclr.clicked.connect(lambda: (self.pkt_demo.stop(), self.state.start_demo_mode(False)))
        b_dnear = QPushButton("🚶 اقتراب (<24m يخفي السهم)")
        b_dnear.setObjectName("SecBtn")
        b_dnear.clicked.connect(self.pkt_demo.trigger_walk_closer_hide_arrow)
        dr.addWidget(b_dstart, 2)
        dr.addWidget(b_darr, 2)
        dr.addWidget(b_dnear, 1)
        dr.addWidget(b_dstop, 1)
        dr.addWidget(b_dclr, 1)
        dl.addLayout(dr)

        dg = QGridLayout()
        dg.setSpacing(6)
        sc_btns = [
            ("1. دخول T6 BZ + سلاح وسيلفر", self.pkt_demo.trigger_enter_bz),
            ("2. ظهور T7.2 + Aspect Hide", self.pkt_demo.trigger_spawn_jackpots),
            ("3. ظهور Abbey + Epic Mist", self.pkt_demo.trigger_spawn_mists_abbey),
            ("4. دايرة الحصان 9m + تجميع", self.pkt_demo.trigger_dismount_and_harvest),
            ("5. لاعب ضعيف 🟢 FIGHT (صامت)", self.pkt_demo.trigger_spawn_weak_fight),
            ("6. عدو بكاونتر 🟡 PURGE", self.pkt_demo.trigger_spawn_counter_and_purge),
            ("7. مطاردة (0 سبام) + كولداون", self.pkt_demo.trigger_counter_chase_and_cast),
            ("8. جينكر تاني 🔴 SQUAD", self.pkt_demo.trigger_spawn_second_ganker),
            ("9. نزول 5s + سهم هروب", self.pkt_demo.trigger_dismount_5s),
            ("10. اختفاء 👻 + 🩸 Low HP", lambda: (self.pkt_demo.trigger_invis_ghost(), self.pkt_demo.trigger_low_hp_rat())),
            ("11. هدف البنك 💰 + Zerg", self.pkt_demo.trigger_bank_target_and_zerg),
            ("12. تنبيه أكل Pork Pie", lambda: self.state.audio.speak_callout("Food two minutes", enabled=True, category="test")),
        ]
        for idx, (lb, fn) in enumerate(sc_btns):
            b = QPushButton(lb)
            b.setObjectName("SecBtn")
            b.clicked.connect(fn)
            dg.addWidget(b, idx // 3, idx % 3)
        dl.addLayout(dg)

        self.v57_demo_log = QPlainTextEdit()
        self.v57_demo_log.setReadOnly(True)
        self.v57_demo_log.setMaximumHeight(115)
        self.v57_demo_log.setPlaceholderText("اضغط ▶ شغّل الديمو الكامل وشوف كل خطوة بتحصل لايف على الرادار وبالصوت الإنجليزي...")
        dl.addWidget(self.v57_demo_log)
        lay.addWidget(c_demo)

        # Card 2: Automated 12-Test System Check & Real-Time Error Reader
        c_tst = QFrame()
        c_tst.setObjectName("Card")
        tl = QVBoxLayout(c_tst)
        tl.setContentsMargins(12, 10, 12, 10)
        tl.setSpacing(8)
        tr = QHBoxLayout()
        self.v57_test_hdr = QLabel("🧪 فحص الأخطاء التلقائي (15 اختبار شامل + Auto-Patch + XOR):")
        self.v57_test_hdr.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 13px;")
        tr.addWidget(self.v57_test_hdr, 1)
        b_run_t = QPushButton("🧪 فحص كل الأنظمة الآن (15 Test)")
        b_run_t.setObjectName("CyanBtn")
        b_run_t.clicked.connect(self._run_v57_self_tests)
        b_cp_t = QPushButton("📋 نسخ التقرير")
        b_cp_t.setObjectName("CopyBtn")
        b_cp_t.clicked.connect(lambda: QApplication.clipboard().setText(self.v57_test_out.toPlainText()))
        tr.addWidget(b_run_t)
        tr.addWidget(b_cp_t)
        tl.addLayout(tr)

        self.v57_test_out = QPlainTextEdit()
        self.v57_test_out.setReadOnly(True)
        self.v57_test_out.setMinimumHeight(210)
        tl.addWidget(self.v57_test_out)
        lay.addWidget(c_tst)

        lay.addStretch(1)
        sc.setWidget(w)
        QTimer.singleShot(800, self._run_v57_self_tests)
        return sc

    def _append_v57_demo_log(self, line: str):
        if hasattr(self, "v57_demo_log"):
            self.v57_demo_log.appendPlainText(line)

    def _refresh_live_truth_panel(self):
        if not hasattr(self, "truth_box"):
            return
        with self.state.lock:
            ws_ok = bool(getattr(self.state, "ws_connected_ok", False))
            zn, zid = self.state.zone_name, self.state.zone_id
            lpx, lpy = self.state.lp_x, self.state.lp_y
            sil, sil_ok = self.state.self_silver, self.state.self_silver_known
            in_demo = bool(self.state.demo_mode)
        sn = self.state.xor_solver.get_truth_snapshot(ws_ok, zn, zid, lpx, lpy, sil, sil_ok)

        if in_demo:
            self.truth_verdict_lbl.setText("🎬 تنبيه: وضع الديمو شغّال حالياً! اضغط «⏹ إيقاف الديمو» وامشِ خطوتين في اللعبة لرؤية إثبات البيانات الحقيقية 100%.")
            self.truth_verdict_lbl.setStyleSheet("background: rgba(245, 158, 11, 0.16); color: #FEF08A; border: 1.3px solid #F59E0B; border-radius: 7px; padding: 7px 10px; font-weight: 900; font-size: 11.8px;")
        elif sn["ws_batches"] > 0 and sn["op_move_count"] > 0:
            self.truth_verdict_lbl.setText(
                f"✅ مؤكد 100% — البيانات حقيقية ومباشرة من سيرفر Albion! | "
                f"سرعة الباكتات: {sn['pps']}/s (آخر باكت منذ {sn['last_pkt_age_s']}s) | "
                f"إحداثياتك الحية: ({sn['lp_x']}, {sn['lp_y']}) [تحركت {sn['moved_dist_m']}m] | "
                f"لاعبين: {sn['ev_new_char_count']} • موارد: {sn['ev_harvest_count']}"
            )
            self.truth_verdict_lbl.setStyleSheet("background: rgba(34, 197, 94, 0.16); color: #DCFCE7; border: 1.3px solid #22C55E; border-radius: 7px; padding: 7px 10px; font-weight: 900; font-size: 11.8px;")
        elif sn["ws_connected"]:
            self.truth_verdict_lbl.setText(
                f"🟡 المحرك متصل (Port {ENGINE_PORT}) لكن لم تصل خطوة حركة (OP_MOVE) بعد — "
                f"امشِ خطوتين جوه اللعبة دلوقتي وشوف الرقم بيتحدث لحظياً! (باكتات واصلة: {sn['ws_batches']})"
            )
            self.truth_verdict_lbl.setStyleSheet("background: rgba(245, 158, 11, 0.16); color: #FEF08A; border: 1.3px solid #F59E0B; border-radius: 7px; padding: 7px 10px; font-weight: 900; font-size: 11.8px;")
        else:
            self.truth_verdict_lbl.setText("🔴 غير متصل بمحرك الباكتات (SovereignEngine.exe) — تأكد إنه موجود في الفولدر وإن Npcap متثبّت!")
            self.truth_verdict_lbl.setStyleSheet("background: rgba(239, 68, 68, 0.16); color: #FEE2E2; border: 1.3px solid #EF4444; border-radius: 7px; padding: 7px 10px; font-weight: 900; font-size: 11.8px;")

        xcol = "#4ADE80" if sn["xor_solved"] else ("#F87171" if sn["xor_status"] == "non_fixed_xor" else "#FDE047")
        self.xor_status_lbl.setStyleSheet(f"color: {xcol}; font-weight: 900; font-size: 11.5px;")
        self.xor_status_lbl.setText(f"🔓 XorCode Solver: {sn['xor_detail']}")

        sil_str = f"{sn['self_silver']:,} ✅" if sn["self_silver_known"] else "بانتظار أول حركة كوين/ماركت"
        lines = [
            "=== 1) إثبات قراءة البيانات الحقيقية (Real Albion Packets — 0 Demo) ===",
            f"• WebSocket (19777): {'🟢 متصل' if sn['ws_connected'] else '🔴 مفصول'} | حزم واصلة: {sn['ws_batches']:,} | السرعة: {sn['pps']} pkt/s",
            f"• حركة شخصيتك (OP_MOVE): {sn['op_move_count']:,} مرة | مكانك: ({sn['lp_x']}, {sn['lp_y']}) | مسافة تحركتها: {sn['moved_dist_m']}m",
            f"• الماب الحالية: {sn['zone_name'] or '—'} ({sn['zone_id'] or '—'}) | السيلفر الحقيقي (EV_81): {sil_str}",
            f"• باكتات العالم: دخول لاعبين={sn['ev_new_char_count']} | حركة وحوش={sn['ev_move_mob_count']} | موارد={sn['ev_harvest_count']}",
            f"• حركة اللاعبين (EV_MOVE 3): مفتوحة={sn['ev_move_player_plain']} | مشفّرة={sn['ev_move_player_enc']} | عينات={sn['xor_samples_cnt']} | Known-Anchors={sn['known_anchor_hits']}",
            f"• حالة المفتاح: {sn['xor_status'].upper()} | المفتاح: {sn['xor_key_hex']} | الثقة: {sn['xor_conf']}%",
        ]
        nc = sn["last_new_char_raw"]
        if nc:
            lines.append(f"• آخر باكت لاعب (EV_29) [{nc['ts']}] {nc['name']}: plain={nc['has_plain_pos']} | p14={nc['p14']} | p15={nc['p15']}")
        if sn["last_decoded_players"]:
            lines.append("\n=== 2) آخر لاعبين تم فك إحداثياتهم لايف (قارن المسافة والاتجاه باللعبة!) ===")
            for dp in reversed(sn["last_decoded_players"]):
                lines.append(f"  ✅ [{dp['ts']}] {dp['name']:12s} | Hex={dp['hex']} -> ({dp['x']}, {dp['y']}) | المسافة منك: {dp['dist']}m")
        elif sn["last_enc_move_hex"]:
            lines.append("\n=== 2) آخر باكتات حركة مشفّرة خام (EV_MOVE params['1'] bytes 9..17) ===")
            for eh in reversed(sn["last_enc_move_hex"]):
                lines.append(f"  🔒 [{eh['ts']}] {eh['name']:12s} (len={eh['len']}B, flags={eh['flags']}) | HexXY={eh['hex_xy']} | LP={eh['lp']}")
        self.truth_box.setPlainText("\n".join(lines))

    def _run_v57_self_tests(self):
        if not hasattr(self, "v57_test_out"):
            return
        res = run_full_self_tests(self.state, DIAG, BASE, ENGINE_PORT)
        np_ = sum(1 for r in res if r["status"] == "PASS")
        nw_ = sum(1 for r in res if r["status"] == "WARN")
        nf_ = sum(1 for r in res if r["status"] == "FAIL")
        self.v57_test_hdr.setText(f"🧪 نتيجة الفحص: ✅ {np_} نجح  |  ⚠️ {nw_} تحذير  |  ❌ {nf_} خطأ")
        self.v57_test_hdr.setStyleSheet(f"color: {'#4ADE80' if nf_ == 0 else '#F87171'}; font-weight: 900; font-size: 13px;")
        lines = [f"{'✅' if r['status']=='PASS' else ('⚠️' if r['status']=='WARN' else '❌')} [{r['status']:4s}] {r['name']} — {r['detail']}" for r in res]
        self.v57_test_out.setPlainText("\n".join(lines))

    def _on_main_tab_changed(self, idx_t: int):
        """v62.9 AUTO-WIDE WORKSPACE: Gives Profit Nexus 95% of the screen automatically & restores Radar chrome on other tabs!"""
        is_profit = (idx_t == 1)
        show_chrome = (not is_profit) or bool(getattr(self, "_profit_chrome_pinned", False))
        for _attr in ("_radar_sb_frame", "_radar_top_card", "_radar_adv_strip"):
            w = getattr(self, _attr, None)
            if w is not None:
                w.setVisible(show_chrome)
        if is_profit and getattr(self, "_nexus_win", None) is not None:
            self._nexus_win.sync_live_from_radar()

    def _toggle_profit_radar_chrome(self):
        self._profit_chrome_pinned = not bool(getattr(self, "_profit_chrome_pinned", False))
        self._on_main_tab_changed(self.tabs.currentIndex())

    def _build_tab_unified_profit_nexus(self) -> QWidget:
        """v62.1 TRUE SINGLE-WINDOW UNIFIED TAB:
        Embeds the COMPLETE Albion Profit Nexus v34.1 + 5 Algorithmic Quant Engines directly INSIDE VenDetta (ZERO second window!),
        with a crisp toggle sub-tab for Quick Caerleon BM Escort Shield!"""
        sub = QTabWidget()
        try:
            from nexus.ui import Main as _ProfitNexusMain
            dash_ref = self

            class _VenDettaUnifiedBridge:
                def toggle_radar_chrome(self):
                    dash_ref._toggle_profit_radar_chrome()

                def get_live_market_rows(self) -> list[dict]:
                    return dash_ref.state.market_refiner.export_nexus_live_rows()

                def get_order_book_depth(self) -> dict:
                    return dash_ref.state.market_refiner.export_order_book_depth()

                def get_live_market_diag(self) -> dict:
                    d_m = dash_ref.state.market_refiner.get_live_diag()
                    d_m["ws_ok"] = bool(getattr(dash_ref.state, "ws_connected_ok", False))
                    d_m["zone_name"] = str(getattr(dash_ref.state, "zone_name", "") or "")
                    return d_m

                def set_preferred_city(self, city: str):
                    dash_ref.state.market_refiner.set_preferred_city(city)

                def invalidate_market_items(self, item_ids: list[str]):
                    dash_ref.state.market_refiner.invalidate_items(item_ids)

                def get_live_account_snapshot(self) -> dict:
                    with dash_ref.state.lock:
                        sil = int(dash_ref.state.self_silver or 0)
                        plr = str(dash_ref.state.self_char_name or "")
                        zn = str(dash_ref.state.zone_name or "")
                    city_m = ""
                    for _cn in ("Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling", "Caerleon"):
                        if _cn.lower() in zn.lower():
                            city_m = _cn
                            break
                    return {
                        "silver": sil,
                        "player": plr,
                        "city": city_m,
                        "live_market_pkts": len(dash_ref.state.market_refiner.live_nexus_quotes),
                    }

                def on_mission_accepted(self, mission: dict):
                    txt_m = f"{mission.get('title','')} {mission.get('route','')} {mission.get('sell_city','')} {mission.get('type','')}".lower()
                    if any(k in txt_m for k in ("caerleon", "black market", "بلاك ماركت", "كيرليون")):
                        if hasattr(dash_ref, "btn_caer_escort") and not dash_ref.btn_caer_escort.isChecked():
                            dash_ref.btn_caer_escort.setChecked(True)
                        dash_ref.apply_preset("caerleon")
                        dash_ref.state.trigger_banner(
                            f"🔴 Profit Nexus → تفعيل درع نقل كيرليون [F5] تلقائياً: {str(mission.get('item') or mission.get('title',''))[:34]}!",
                            "#15803D", 0, flash=False,
                        )
                    else:
                        dash_ref.state.trigger_banner(
                            f"💎 Profit Nexus: تم تفعيل مهمة {str(mission.get('item') or mission.get('title',''))[:36]}!",
                            "#0284C7", 0, flash=False,
                        )

            self._nexus_win = _ProfitNexusMain(BASE, embedded_mode=True, live_bridge=_VenDettaUnifiedBridge())
            self._nexus_win.switch_page(13)  # Open directly on Quant Lab + 500K Experiment!
            sub.addTab(self._nexus_win, "🧠 Profit Nexus الكامل + محرّك الكمّي (500K)")
        except Exception as exc:
            err_w = QLabel(f"⚠️ تعذّر دمج واجهة Profit Nexus: {exc}")
            err_w.setStyleSheet("color: #FCA5A5; font-weight: 800; padding: 16px;")
            sub.addTab(err_w, "🧠 Profit Nexus")

        sub.addTab(self._build_tab_caerleon_bm(), "🔴 درع نقل كيرليون السريع")
        return sub

    def _build_tab_caerleon_bm(self) -> QWidget:
        """v56.0 Dedicated Caerleon Black Market 200K+ Profit Scanner, Route Guide & Escort Shield!"""
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(10)

        # Card 1: Capital & City Controls + 1-Click Escort Shield!
        top_c = QFrame()
        top_c.setObjectName("Card")
        tl = QVBoxLayout(top_c)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(8)
        h_l = QLabel("💰 Albion Profit Nexus v34.1 × VenDetta Radar (ربح فوري + باكتات سوق حية + درع الرادار [F5])")
        h_l.setStyleSheet("color: #FDE047; font-size: 13.5px; font-weight: 900;")
        tl.addWidget(h_l)

        # v62.1: Full Profit Nexus v34.1 + Quant Lab is embedded directly in the primary sub-tab above (ZERO second window!)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("💰 رأس مالك:"))
        self.bm_cap_spin = QSpinBox()
        self.bm_cap_spin.setRange(50_000, 50_000_000)
        self.bm_cap_spin.setSingleStep(100_000)
        self.bm_cap_spin.setValue(int(self.state.cfg.get("caerleon_capital", 500_000)))
        self.bm_cap_spin.setSuffix(" Silver")
        self.bm_cap_spin.valueChanged.connect(lambda v: (self._set_cfg("caerleon_capital", int(v)), self._refresh_caerleon_route_card()))
        r1.addWidget(self.bm_cap_spin)

        r1.addWidget(QLabel("🏙️ المدينة:"))
        self.bm_city_cb = QComboBox()
        self._bm_city_keys = ["ALL"] + list(ROYAL_CITIES)
        self.bm_city_cb.addItems(["كل المدن (أعلى ربح)", "Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling"])
        self.bm_city_cb.currentIndexChanged.connect(self._refresh_caerleon_route_card)
        r1.addWidget(self.bm_city_cb)

        r1.addWidget(QLabel("🐎 الماونت:"))
        self.bm_mount_cb = QComboBox()
        self._bm_mount_keys = [m[0] for m in TRANSPORT_MOUNTS]
        self.bm_mount_cb.addItems([m[1] for m in TRANSPORT_MOUNTS])
        self.bm_mount_cb.currentIndexChanged.connect(self._refresh_caerleon_route_card)
        r1.addWidget(self.bm_mount_cb)
        tl.addLayout(r1)

        r1b = QHBoxLayout()
        self.bm_chk_noprem = QCheckBox("بدون بريميم (خصم 8% ضريبة)")
        self.bm_chk_noprem.setChecked(True)
        r1b.addWidget(self.bm_chk_noprem)

        self.bm_chk_instant = QCheckBox("⚡ بيع فوري فقط (Instant Cash على Buy Orders البلاك ماركت — صفر انتظار!)")
        self.bm_chk_instant.setChecked(True)
        self.bm_chk_instant.setStyleSheet("color: #4ADE80; font-weight: 800;")
        r1b.addWidget(self.bm_chk_instant)
        r1b.addStretch()
        tl.addLayout(r1b)

        r2 = QHBoxLayout()
        self.btn_bm_scan = QPushButton("🔍 فحص 58 قطعة + تجميع أفضل شحنة لكرليون (Live Europe)")
        self.btn_bm_scan.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 8px; padding: 9px 14px; font-weight: 900; font-size: 12.2px;")
        self.btn_bm_scan.clicked.connect(self._run_caerleon_bm_scan)
        r2.addWidget(self.btn_bm_scan, 2)

        self.btn_caer_escort = QPushButton("🔴 تفعيل درع نقل كيرليون [F5] (PKs + أسهم هروب)")
        self.btn_caer_escort.setCheckable(True)
        self.btn_caer_escort.setChecked(bool(self.state.cfg.get("caerleon_escort_mode", False)))
        self.btn_caer_escort.setStyleSheet("background: #991B1B; color: #FFFFFF; border: 1.5px solid #FCA5A5; border-radius: 8px; padding: 9px 14px; font-weight: 900; font-size: 12.2px;")
        def _on_toggle_escort(ch: bool):
            with self.state.lock:
                self.state.cfg["caerleon_escort_mode"] = ch
                self.state.cfg["zvz_transport_escort"] = ch
            self.state.save_settings()
            self.btn_caer_escort.setText("🟢 درع نقل كيرليون شغّال الآن (اضغط للإيقاف)" if ch else "🔴 تفعيل درع نقل كيرليون [F5] (PKs + أسهم هروب)")
            self.btn_caer_escort.setStyleSheet(
                ("background: #15803D; border: 1.5px solid #4ADE80;" if ch else "background: #991B1B; border: 1.5px solid #FCA5A5;")
                + " color: #FFFFFF; border-radius: 8px; padding: 9px 14px; font-weight: 900; font-size: 12.2px;"
            )
            self.overlay.update()
        self.btn_caer_escort.toggled.connect(_on_toggle_escort)
        r2.addWidget(self.btn_caer_escort, 2)
        tl.addLayout(r2)

        self.bm_status_lbl = QLabel("اضغط «فحص 58 قطعة + تجميع أفضل شحنة» ليطلعلك خطة شراء جاهزة على قد وزن ماونتك ورأس مالك!")
        self.bm_status_lbl.setStyleSheet("color: #7DD3FC; font-weight: 800; font-size: 11.5px;")
        tl.addWidget(self.bm_status_lbl)
        lay.addWidget(top_c)

        # Card 2: Albion Profit Nexus Active Cargo Bundle & Mission Checklist!
        self.bm_bundle_card = QFrame()
        self.bm_bundle_card.setObjectName("KpiCard")
        bl_n = QVBoxLayout(self.bm_bundle_card)
        bl_n.setContentsMargins(14, 10, 14, 10)
        bl_n.setSpacing(6)
        self.bm_bundle_hdr = QLabel("📦 مُجمّع الشحنة الذكي (Cargo Bundler — ميزة Profit Nexus):")
        self.bm_bundle_hdr.setStyleSheet("color: #FACC15; font-size: 12.5px; font-weight: 900;")
        bl_n.addWidget(self.bm_bundle_hdr)
        self.bm_bundle_body = QLabel("اضغط «فحص 58 قطعة» فوق ليجهّزلك سلة شراء من 3–5 قطع سريعة البيع من مدينة واحدة تناسب وزن الماونت بتاعك!")
        self.bm_bundle_body.setWordWrap(True)
        self.bm_bundle_body.setStyleSheet("color: #E2E8F0; font-size: 11.5px; font-weight: 700; line-height: 1.45;")
        bl_n.addWidget(self.bm_bundle_body)

        bm_act_row = QHBoxLayout()
        self.btn_bm_start_run = QPushButton("🚀 قبول الشحنة وبدء الطلعة (يفعّل درع الرادار F5)")
        self.btn_bm_start_run.setStyleSheet("background: #0284C7; color: #FFFFFF; border: 1.4px solid #7DD3FC; border-radius: 7px; padding: 7px 10px; font-weight: 900;")
        self.btn_bm_start_run.setEnabled(False)
        self.btn_bm_start_run.clicked.connect(self._accept_caerleon_bundle_mission)
        bm_act_row.addWidget(self.btn_bm_start_run, 2)

        self.btn_bm_done_run = QPushButton("✅ تم البيع في Black Market (+تسجيل الربح)")
        self.btn_bm_done_run.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1.4px solid #4ADE80; border-radius: 7px; padding: 7px 10px; font-weight: 900;")
        self.btn_bm_done_run.setEnabled(False)
        self.btn_bm_done_run.clicked.connect(self._complete_caerleon_mission)
        bm_act_row.addWidget(self.btn_bm_done_run, 2)
        bl_n.addLayout(bm_act_row)

        self._bm_mission_steps: list[QCheckBox] = []
        mchk_row = QHBoxLayout()
        for _st_t in ("1️⃣ شراء القطع", "2️⃣ طقم النجاة + Invis", "3️⃣ عبور الـ Red Zones", "4️⃣ البيع في Black Market"):
            _cbm = QCheckBox(_st_t)
            _cbm.setStyleSheet("color: #CBD5E1; font-size: 10.8px; font-weight: 800;")
            mchk_row.addWidget(_cbm)
            self._bm_mission_steps.append(_cbm)
        mchk_row.addStretch()
        bl_n.addLayout(mchk_row)
        self._active_bm_mission: dict | None = None
        lay.addWidget(self.bm_bundle_card)

        # Card 3: Exact Safest Route & Dynamic Survival Gear Advisor
        rt_c = QFrame()
        rt_c.setObjectName("Card")
        rtl = QVBoxLayout(rt_c)
        rtl.setContentsMargins(14, 10, 14, 10)
        rtl.setSpacing(5)
        self.bm_route_lbl = QLabel("")
        self.bm_route_lbl.setWordWrap(True)
        self.bm_route_lbl.setStyleSheet("color: #F8FAFC; font-size: 11.8px; font-weight: 800; line-height: 1.45;")
        rtl.addWidget(self.bm_route_lbl)
        self.bm_gear_lbl = QLabel("")
        self.bm_gear_lbl.setWordWrap(True)
        self.bm_gear_lbl.setStyleSheet("color: #86EFAC; font-size: 11.2px; font-weight: 700; line-height: 1.45;")
        rtl.addWidget(self.bm_gear_lbl)
        lay.addWidget(rt_c)

        # Card 4: Live Individual Profitable Deals (with Instant-Cash Badge + 1-Click Copy + 1-Click Mission!)
        deals_c = QFrame()
        deals_c.setObjectName("Card")
        dl_l = QVBoxLayout(deals_c)
        dl_l.setContentsMargins(12, 10, 12, 10)
        dl_l.setSpacing(6)
        dl_l.addWidget(QLabel("💎 أفضل الصفقات الفردية دلوقتي (اضغط «نسخ الاسم» والزقه في الماركت مباشرة):"))
        self.bm_deals_box = QVBoxLayout()
        self.bm_deals_box.setSpacing(5)
        dl_l.addLayout(self.bm_deals_box)
        lay.addWidget(deals_c)

        lay.addStretch(1)
        sc.setWidget(w)
        self._refresh_caerleon_route_card()
        return sc

    def _refresh_caerleon_route_card(self, *_):
        if not hasattr(self, "bm_route_lbl"):
            return
        ck = self._bm_city_keys[self.bm_city_cb.currentIndex()] if hasattr(self, "bm_city_cb") else "ALL"
        city = "Lymhurst" if ck == "ALL" else ck
        info = CAERLEON_ROUTES.get(city, CAERLEON_ROUTES["Lymhurst"])
        self.bm_route_lbl.setText(
            f"🧭 <b>أأمن طريق من {city} إلى Caerleon ({info['red_count']} مابات Red Zone فقط):</b><br>"
            f"📍 <b>{info['path']}</b><br>"
            f"💡 {info['tip']}"
        )
        if hasattr(self, "bm_gear_lbl"):
            mk = self._bm_mount_keys[self.bm_mount_cb.currentIndex()] if hasattr(self, "bm_mount_cb") else "armored_t5"
            cap = int(self.bm_cap_spin.value()) if hasattr(self, "bm_cap_spin") else 500_000
            self.bm_gear_lbl.setText(get_transport_gear_plan(cap, mk))

    def _accept_caerleon_bundle_mission(self):
        b = getattr(self.state.caerleon_bm, "last_bundle", None)
        if not b:
            return
        self._active_bm_mission = dict(b)
        for cb_s in self._bm_mission_steps:
            cb_s.setChecked(False)
        self.btn_bm_done_run.setEnabled(True)
        if not self.btn_caer_escort.isChecked():
            self.btn_caer_escort.setChecked(True)
        self.apply_preset("caerleon")
        self.state.trigger_banner(
            f"🚀 بدأت مهمة نقل {b['city']} → Caerleon (+{b['total_profit']:,} Silver صافي • {b['total_weight']}kg) — درع الرادار مفعّل!",
            "#0284C7", 0, flash=False,
        )

    def _complete_caerleon_mission(self):
        m = self._active_bm_mission
        if not m:
            return
        prof = int(m.get("total_profit", 0))
        with self.state.lock:
            self.state.session_silver_est = int(getattr(self.state, "session_silver_est", 0)) + prof
        for cb_s in self._bm_mission_steps:
            cb_s.setChecked(True)
        self._active_bm_mission = None
        self.btn_bm_done_run.setEnabled(False)
        self.state.trigger_banner(f"🎉 عاش يا بطل! تم تسجيل صافي ربح +{prof:,} Silver من طلعة Caerleon Black Market!", "#15803D", 0, flash=False)

    def open_profit_nexus_terminal(self):
        """v62.1 Switches directly to the unified in-window Profit Nexus & Quant Lab tab (ZERO second window!)."""
        self.tabs.setCurrentIndex(1)
        if getattr(self, "_nexus_win", None) is not None:
            self._nexus_win.sync_live_from_radar()

    def _run_caerleon_bm_scan(self):
        self.btn_bm_scan.setEnabled(False)
        self.bm_status_lbl.setText("⏳ جاري فحص 58 قطعة حية على سيرفر أوروبا + باكتات السوق الحية...")
        cap = int(self.bm_cap_spin.value())
        cf = self._bm_city_keys[self.bm_city_cb.currentIndex()]
        np_flag = self.bm_chk_noprem.isChecked()
        inst_only = self.bm_chk_instant.isChecked()
        m_idx = self.bm_mount_cb.currentIndex() if hasattr(self, "bm_mount_cb") else 0
        max_wt = float(TRANSPORT_MOUNTS[max(0, min(len(TRANSPORT_MOUNTS) - 1, m_idx))][2])
        live_pkts = self.state.market_refiner.export_nexus_live_rows()

        def _w():
            try:
                deals, msg = self.state.caerleon_bm.scan_live_deals(
                    capital=cap, city_filter=cf, no_premium=np_flag,
                    max_weight_kg=max_wt, instant_only=inst_only, live_packet_rows=live_pkts,
                )
            except Exception as exc:
                deals, msg = [], f"⚠️ خطأ أثناء فحص السوق: {exc}"
            # v62.0 FIX: Emit proper Qt Signal (NEVER QTimer.singleShot from raw Python thread!)
            self.state.caerleon_deals_signal.emit(deals, msg)

        threading.Thread(target=_w, name="CaerleonBMScan", daemon=True).start()

    def _render_caerleon_deals(self, deals: list[dict], msg: str):
        self.btn_bm_scan.setEnabled(True)
        self.bm_status_lbl.setText(msg)
        while self.bm_deals_box.count() > 0:
            it = self.bm_deals_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        bundle = getattr(self.state.caerleon_bm, "last_bundle", None)
        if bundle and bundle.get("items"):
            lines = []
            for idx_b, it_b in enumerate(bundle["items"], 1):
                tag_m = "⚡فوري" if it_b["sale_mode"] == "INSTANT" else "📋أوردر"
                lines.append(
                    f"{idx_b}) <b>{it_b['name']}</b> ×<b>{it_b['qty']}</b> "
                    f"(شراء {it_b['buy_price']:,} → BM {it_b['bm_price']:,} • {tag_m} • "
                    f"<span style='color:#4ADE80;'>+{it_b['profit']:,}</span>)"
                )
            self.bm_bundle_hdr.setText(
                f"📦 أفضل شحنة جاهزة من {bundle['city']} → Caerleon BM  |  "
                f"الربح الصافي: +{bundle['total_profit']:,} Silver (+{bundle['roi']}%)  •  الوزن: {bundle['total_weight']}kg"
            )
            self.bm_bundle_body.setText("<br>".join(lines))
            self.btn_bm_start_run.setEnabled(True)
            if bundle["city"] in self._bm_city_keys:
                self.bm_city_cb.blockSignals(True)
                self.bm_city_cb.setCurrentIndex(self._bm_city_keys.index(bundle["city"]))
                self.bm_city_cb.blockSignals(False)
                self._refresh_caerleon_route_card()
        else:
            self.bm_bundle_hdr.setText("📦 مُجمّع الشحنة الذكي (Cargo Bundler):")
            self.bm_bundle_body.setText("⚠️ لم تتوفر صفقات فورية كافية حالياً — جرّب إلغاء «بيع فوري فقط» أو اختيار «كل المدن».")
            self.btn_bm_start_run.setEnabled(False)

        if not deals:
            el = QLabel("⚠️ مفيش صفقات حديثة بالميزانية دي في المدينة المختارة دلوقتي — جرّب «كل المدن» أو حدّث بعد دقيقتين.")
            el.setStyleSheet("color: #FCA5A5; font-weight: 700; padding: 8px;")
            self.bm_deals_box.addWidget(el)
            return

        for dl in deals[:12]:
            row_f = QFrame()
            row_f.setStyleSheet("background: #0F172A; border: 1px solid #334155; border-radius: 7px;")
            rl = QHBoxLayout(row_f)
            rl.setContentsMargins(10, 6, 10, 6)
            m_badge = "<span style='color:#4ADE80;font-weight:900;'>⚡ بيع فوري</span>" if dl.get("sale_mode") == "INSTANT" else "<span style='color:#FACC15;font-weight:900;'>📋 أوردر بيع</span>"
            txt = (
                f"<b style='color:#FDE047;'>{dl['name']}</b>  •  {m_badge}  •  "
                f"اشترِ من <b>{dl['buy_city']}</b> بـ <b>{dl['buy_price']:,}</b> → BM بـ <b>{dl['bm_price']:,}</b><br>"
                f"📦 الكمية للطلعة: <b>{dl['qty']} قطعة</b> (التكلفة: {dl['total_cost']:,} • الوزن: {dl['total_weight']}kg)  |  "
                f"<b style='color:#4ADE80;'>صافي الربح: +{dl['total_profit']:,} Silver (+{dl['roi']}%)</b>"
            )
            lbl = QLabel(txt)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("background: transparent; font-size: 11.4px;")
            rl.addWidget(lbl, 1)
            clean_search = dl["name"].split("(")[0].strip()
            b_cp = QPushButton("📋 نسخ الاسم")
            b_cp.setObjectName("CopyBtn")
            b_cp.clicked.connect(lambda _=False, s=clean_search: self.copy_ping(s))
            rl.addWidget(b_cp)
            self.bm_deals_box.addWidget(row_f)

    def _build_tab_superhero(self) -> QWidget:
        """v24.0 APEX OS Command Center — Custom Hero Banner + Egyptian Peer Coach + 5 Tactical Color Modes!"""
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)

        # Custom Bespoke HD APEX Hero Banner
        ban_path = _resolve_asset_file("apex_hero_banner.png")
        if ban_path.exists():
            ban_card = QFrame()
            ban_card.setStyleSheet("border: 1.5px solid #991B1B; border-radius: 12px; background: #0A070E;")
            bh = QHBoxLayout(ban_card)
            bh.setContentsMargins(0, 0, 14, 0)
            b_img = QLabel()
            bpm = QPixmap(str(ban_path))
            if not bpm.isNull():
                b_img.setPixmap(bpm.scaledToHeight(74, Qt.SmoothTransformation))
            bh.addWidget(b_img)
            b_txt = QLabel(
                "<span style='font-size:15px;font-weight:900;color:#FFFFFF;'>VENDETTA APEX OS v64.0</span><br>"
                "<span style='font-size:11.5px;color:#FACC15;font-weight:800;'>ذكاء مليار IQ • شاشة 1 نظيفة 0 زحمة • بيلدات الشاشة التانية • 1ms Native-Sync</span>"
            )
            b_txt.setStyleSheet("background: transparent;")
            bh.addWidget(b_txt, 1)
            lay.addWidget(ban_card)

        # v61.3 DEDICATED 1-CLICK FOCUS & FILTER HUB ("🎯 هتركّز على إيه دلوقتي؟") + EXACT MY-IP BAR!
        foc_card = QFrame()
        foc_card.setObjectName("Card")
        fl = QVBoxLayout(foc_card)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(8)

        fh_row = QHBoxLayout()
        fh_lbl = QLabel("🎯 هتركّز على إيه دلوقتي؟ (حدّد هدفك في ضغطة — يخفي الباقي عشان الشاشة تفضل نضيفة 100%)")
        fh_lbl.setStyleSheet("color: #38BDF8; font-weight: 900; font-size: 12.5px;")
        fh_row.addWidget(fh_lbl, 1)
        fl.addLayout(fh_row)

        m_row = QHBoxLayout()
        m_row.setSpacing(6)
        b_f_gath = QPushButton("⛏️ تجميع موارد (بدون تتبّع)")
        b_f_gath.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1.4px solid #4ADE80; border-radius: 7px; padding: 7px 8px; font-weight: 900; font-size: 11.2px;")
        b_f_gath.clicked.connect(lambda: self.apply_preset("gather"))

        b_f_rare = QPushButton("💎 موارد نادرة (.1–.4 / T7+)")
        b_f_rare.setStyleSheet("background: #0369A1; color: #FFFFFF; border: 1.4px solid #38BDF8; border-radius: 7px; padding: 7px 8px; font-weight: 900; font-size: 11.2px;")
        b_f_rare.clicked.connect(lambda: self.apply_preset("rare_gather"))

        b_f_trk = QPushButton("🐾 تتبّع فقط (Tracking)")
        b_f_trk.setStyleSheet("background: #0F766E; color: #FFFFFF; border: 1.4px solid #5EEAD4; border-radius: 7px; padding: 7px 8px; font-weight: 900; font-size: 11.2px;")
        b_f_trk.clicked.connect(lambda: self.apply_preset("tracking"))

        b_f_fame = QPushButton("⚡ فيم ووحوش (Fame)")
        b_f_fame.setStyleSheet("background: #B45309; color: #FFFFFF; border: 1.4px solid #FDE047; border-radius: 7px; padding: 7px 8px; font-weight: 900; font-size: 11.2px;")
        b_f_fame.clicked.connect(lambda: self.apply_preset("fame"))

        b_f_all = QPushButton("🌐 عرض الكل")
        b_f_all.setObjectName("SecBtn")
        b_f_all.clicked.connect(lambda: self.apply_preset("all"))

        for _bf in (b_f_gath, b_f_rare, b_f_trk, b_f_fame, b_f_all):
            m_row.addWidget(_bf, 1)
        fl.addLayout(m_row)

        self._hub_chks: dict[str, QCheckBox] = {}
        def _make_hub_chk(cfg_key: str, text: str) -> QCheckBox:
            cb = QCheckBox(text)
            cb.setChecked(bool(self.state.cfg.get(cfg_key, True)))
            def _on_t(st, ck=cfg_key):
                val = (st == Qt.Checked)
                self._set_cfg(ck, val)
                if ck in self._chk_map:
                    self._chk_map[ck].blockSignals(True)
                    self._chk_map[ck].setChecked(val)
                    self._chk_map[ck].blockSignals(False)
                self.overlay.update()
            cb.stateChanged.connect(_on_t)
            self._hub_chks[cfg_key] = cb
            return cb

        # v61.4 PER-RESOURCE SPEC & DIRECTION-ARROW MATRIX (Independent Min/Max Tier + Enchants + Arrow per Resource!)
        mat_box = QFrame()
        mat_box.setStyleSheet("background: rgba(15, 23, 42, 0.72); border: 1px solid #334155; border-radius: 8px; padding: 4px;")
        mg = QGridLayout(mat_box)
        mg.setContentsMargins(8, 6, 8, 6)
        mg.setHorizontalSpacing(8)
        mg.setVerticalSpacing(4)

        for col_i, h_txt in enumerate(("المورد (تفعيل)", "من تير", "إلى تير", ".0", ".1", ".2", ".3", ".4", "🎯 سهم الشاشة")):
            hl = QLabel(f"<b>{h_txt}</b>")
            hl.setStyleSheet("color: #94A3B8; font-size: 10.5px; background: transparent;")
            mg.addWidget(hl, 0, col_i, Qt.AlignCenter if col_i >= 3 else Qt.AlignLeft)

        self._res_mat_widgets: dict[str, dict] = {}
        def _upd_mat(rk: str, field: str, val):
            with self.state.lock:
                rm = self.state.cfg.setdefault("res_matrix", {})
                row = rm.setdefault(rk, {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True})
                row[field] = val
                if field == "on":
                    self.state.cfg[f"res_{rk}"] = bool(val)
                    _leg_cb = getattr(self, "_chk_map", {}).get(f"res_{rk}")
                    if _leg_cb is not None:
                        _leg_cb.blockSignals(True); _leg_cb.setChecked(bool(val)); _leg_cb.blockSignals(False)
                if field == "min_t" and int(row["min_t"]) > int(row["max_t"]):
                    row["max_t"] = int(row["min_t"])
                    if rk in self._res_mat_widgets:
                        cb_mx = self._res_mat_widgets[rk]["max_t"]
                        cb_mx.blockSignals(True)
                        cb_mx.setCurrentIndex(int(row["max_t"]) - 1)
                        cb_mx.blockSignals(False)
                elif field == "max_t" and int(row["max_t"]) < int(row["min_t"]):
                    row["min_t"] = int(row["max_t"])
                    if rk in self._res_mat_widgets:
                        cb_mn = self._res_mat_widgets[rk]["min_t"]
                        cb_mn.blockSignals(True)
                        cb_mn.setCurrentIndex(int(row["min_t"]) - 1)
                        cb_mn.blockSignals(False)
            self.state.save_settings()
            self.overlay.update()
            if hasattr(self, "screen_arrows"):
                self.screen_arrows.update()

        _res_rows_meta = (
            ("hide",  "🦌 الجلد (Hide)",  "#F97316"),
            ("log",   "🪵 الخشب (Wood)",  "#F59E0B"),
            ("fiber", "🌿 الفايبر (Fiber)", "#4ADE80"),
            ("ore",   "⛏️ الأور (Ore)",   "#94A3B8"),
            ("rock",  "🪨 الحجر (Rock)",  "#CBD5E1"),
        )
        for row_idx, (_rk, _rtitle, _rhex) in enumerate(_res_rows_meta, start=1):
            cur_r = self.state.get_res_rule(_rk)
            wdict = {}

            cb_on = QCheckBox(_rtitle)
            cb_on.setChecked(bool(cur_r.get("on", True)))
            cb_on.setStyleSheet(f"color: {_rhex}; font-weight: 900; font-size: 11px;")
            cb_on.stateChanged.connect(lambda st, k=_rk: _upd_mat(k, "on", st == Qt.Checked))
            mg.addWidget(cb_on, row_idx, 0)
            wdict["on"] = cb_on

            cb_min = QComboBox()
            cb_min.addItems([f"T{t}" for t in range(1, 9)])
            cb_min.setCurrentIndex(max(0, min(7, int(cur_r.get("min_t", 4)) - 1)))
            cb_min.setFixedWidth(56)
            cb_min.currentIndexChanged.connect(lambda ix, k=_rk: _upd_mat(k, "min_t", ix + 1))
            mg.addWidget(cb_min, row_idx, 1)
            wdict["min_t"] = cb_min

            cb_max = QComboBox()
            cb_max.addItems([f"T{t}" for t in range(1, 9)])
            cb_max.setCurrentIndex(max(0, min(7, int(cur_r.get("max_t", 8)) - 1)))
            cb_max.setFixedWidth(56)
            cb_max.currentIndexChanged.connect(lambda ix, k=_rk: _upd_mat(k, "max_t", ix + 1))
            mg.addWidget(cb_max, row_idx, 2)
            wdict["max_t"] = cb_max

            for _ei in range(5):
                cb_e = QCheckBox("")
                cb_e.setChecked(bool(cur_r.get(f"e{_ei}", True)))
                cb_e.stateChanged.connect(lambda st, k=_rk, ek=f"e{_ei}": _upd_mat(k, ek, st == Qt.Checked))
                mg.addWidget(cb_e, row_idx, 3 + _ei, Qt.AlignCenter)
                wdict[f"e{_ei}"] = cb_e

            cb_arr = QCheckBox("سهم")
            cb_arr.setChecked(bool(cur_r.get("arrow", True)))
            cb_arr.setStyleSheet("color: #38BDF8; font-weight: 800; font-size: 10.5px;")
            cb_arr.stateChanged.connect(lambda st, k=_rk: _upd_mat(k, "arrow", st == Qt.Checked))
            mg.addWidget(cb_arr, row_idx, 8, Qt.AlignCenter)
            wdict["arrow"] = cb_arr

            self._res_mat_widgets[_rk] = wdict

        fl.addWidget(mat_box)

        r_liv = QHBoxLayout()
        r_liv.setSpacing(8)
        r_liv.addWidget(_make_hub_chk("show_living_resources", "🐾 إظهار حيوانات الجلد والموارد الحية (تتبع نفس جدول الموارد فوق)"))
        r_liv.addWidget(_make_hub_chk("show_screen_arrows", "🎯 تفعيل أسهم الاتجاه على الشاشة"))
        r_liv.addWidget(_make_hub_chk("show_jackpot_screen_arrows", "💎 أسهم الموارد على الشاشة"))
        r_liv.addStretch()
        fl.addLayout(r_liv)

        r_ext = QHBoxLayout()
        r_ext.setSpacing(8)
        r_ext.addWidget(QLabel("<b>عناصر أخرى:</b>"))
        for _ek, _elbl in (
            ("show_tracks", "🐾 التتبّع (Tracking)"),
            ("show_mobs", "⚔️ الوحوش"),
            ("show_mists", "🌫️ الميست"),
            ("show_chests", "📦 الصناديق"),
            ("show_dungeons", "🕳️ الدنجنز"),
            ("show_fishing", "🐟 الصيد"),
        ):
            r_ext.addWidget(_make_hub_chk(_ek, _elbl))
        r_ext.addStretch()
        fl.addLayout(r_ext)

        r_ip = QHBoxLayout()
        r_ip.setSpacing(8)
        ip_lbl = QLabel("<b>⚔️ الـ IP الحقيقي بتاعك (بالسبيك):</b>")
        ip_lbl.setStyleSheet("color: #FDE047;")
        r_ip.addWidget(ip_lbl)
        self.hub_ip_spin = QSpinBox()
        self.hub_ip_spin.setRange(300, 2600)
        self.hub_ip_spin.setSingleStep(25)
        self.hub_ip_spin.setValue(int(self.state.self_own_ip or self.state.cfg.get("my_ip", 1150) or 1150))
        self.hub_ip_spin.setFixedWidth(90)
        r_ip.addWidget(self.hub_ip_spin)

        b_ip_lock = QPushButton("💾 تثبيت الـ IP الحقيقي")
        b_ip_lock.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1px solid #4ADE80; border-radius: 6px; padding: 5px 10px; font-weight: 900;")
        def _on_save_exact_ip():
            v_ip = int(self.hub_ip_spin.value())
            with self.state.lock:
                self.state.self_own_ip = v_ip
                self.state.self_ip_known = True
                self.state.self_ip_source = "manual"
                self.state.cfg["my_ip"] = v_ip
                self.state.cfg["my_ip_locked"] = True
                for _pl_ip in self.state.players.values():
                    self.state._classify_player(_pl_ip)
            self.state.save_settings()
            self.state.trigger_banner(f"✅ تم تثبيت الـ IP الحقيقي بتاعك على {v_ip} IP (لن يتغيّر بالخطأ أبداً)!", "#15803D", 0, flash=False)
        b_ip_lock.clicked.connect(_on_save_exact_ip)
        r_ip.addWidget(b_ip_lock)

        b_ip_ocr = QPushButton("📸 قراءة الـ IP من شاشة I [F1]")
        b_ip_ocr.setObjectName("CyanBtn")
        b_ip_ocr.setToolTip("افتح الشنطة (I) في اللعبة واضغط F1 ليقرأ الـ IP الحقيقي مع السبيك تلقائياً!")
        b_ip_ocr.clicked.connect(lambda: self.trigger_screen_profile_scan(auto_mode=False, hud_only=False))
        r_ip.addWidget(b_ip_ocr)
        r_ip.addStretch()
        fl.addLayout(r_ip)

        lay.addWidget(foc_card)

        # v54.1 CLEAN MILLIONS + CALM ALERTS + EGYPTIAN VOICE QUICK BAR (ZERO CLUTTER!)
        qm_card = QFrame()
        qm_card.setObjectName("Card")
        qml = QHBoxLayout(qm_card)
        qml.setContentsMargins(10, 8, 10, 8)
        qml.setSpacing(7)

        self.btn_clean_mil = QPushButton("💎 وضع الملايين الصافي (0 زحمة) ✅" if self.state.cfg.get("clean_millions_mode", True) else "💎 تفعيل وضع الملايين الصافي")
        self.btn_clean_mil.setCheckable(True)
        self.btn_clean_mil.setChecked(bool(self.state.cfg.get("clean_millions_mode", True)))
        self.btn_clean_mil.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 8px; padding: 7px 10px; font-weight: 900; font-size: 11.5px;")
        def _on_toggle_clean_mil(checked: bool):
            self._set_cfg("clean_millions_mode", checked)
            self.btn_clean_mil.setText("💎 وضع الملايين الصافي (0 زحمة) ✅" if checked else "💎 وضع الكل (عرض كل التفاصيل)")
            self.btn_clean_mil.setStyleSheet(
                ("background: #15803D; border: 1.5px solid #4ADE80;" if checked else "background: #334155; border: 1.5px solid #64748B;")
                + " color: #FFFFFF; border-radius: 8px; padding: 7px 10px; font-weight: 900; font-size: 11.5px;"
            )
            self.overlay.update()
        self.btn_clean_mil.toggled.connect(_on_toggle_clean_mil)
        qml.addWidget(self.btn_clean_mil, 2)

        self.btn_calm_al = QPushButton("😌 تنبيهات هادية ✅" if self.state.cfg.get("calm_alerts_mode", True) else "🔔 تنبيهات قوية")
        self.btn_calm_al.setCheckable(True)
        self.btn_calm_al.setChecked(bool(self.state.cfg.get("calm_alerts_mode", True)))
        self.btn_calm_al.setStyleSheet("background: #0F766E; color: #FFFFFF; border: 1.5px solid #5EEAD4; border-radius: 8px; padding: 7px 10px; font-weight: 900; font-size: 11.5px;")
        def _on_toggle_calm_al(checked: bool):
            self._set_cfg("calm_alerts_mode", checked)
            self._set_cfg("show_edge_flash", not checked)
            self.state.audio.set_calm_mode(checked)
            self.btn_calm_al.setText("😌 تنبيهات هادية ✅" if checked else "🔔 تنبيهات قوية")
            self.btn_calm_al.setStyleSheet(
                ("background: #0F766E; border: 1.5px solid #5EEAD4;" if checked else "background: #B45309; border: 1.5px solid #FDE047;")
                + " color: #FFFFFF; border-radius: 8px; padding: 7px 10px; font-weight: 900; font-size: 11.5px;"
            )
        self.btn_calm_al.toggled.connect(_on_toggle_calm_al)
        qml.addWidget(self.btn_calm_al, 1)

        self.cb_wep_counter = QComboBox()
        self._wep_keys = list(WEAPON_PROFILES.keys())
        self.cb_wep_counter.addItems([f"⚔️ {WEAPON_PROFILES[k]}" for k in self._wep_keys])
        _cw = str(self.state.cfg.get("weapon_profile", "auto"))
        self.cb_wep_counter.setCurrentIndex(self._wep_keys.index(_cw) if _cw in self._wep_keys else 0)
        self.cb_wep_counter.setStyleSheet("background: #0369A1; color: #FFFFFF; border: 1.5px solid #38BDF8; border-radius: 8px; padding: 6px 10px; font-weight: 900; font-size: 11px;")
        self.cb_wep_counter.setToolTip("اختر سلاحك لتفعيل تنبيهات الكاونتر (Purge / Reflect / Gap-Close) تلقائياً!")
        self.cb_wep_counter.currentIndexChanged.connect(lambda i: (self._set_cfg("weapon_profile", self._wep_keys[i]), self.state.reclassify_all_players()))
        qml.addWidget(self.cb_wep_counter, 1)

        btn_test_v = QPushButton("🔊 Test English Voice")
        btn_test_v.setObjectName("SecBtn")
        btn_test_v.setFixedHeight(33)
        btn_test_v.clicked.connect(lambda: (
            self.state.audio.play_chime("counter", enabled=True, priority="critical"),
            self.state.audio.speak_callout("One enemy nearby, purge", enabled=True, priority="critical", category="test"),
        ))
        qml.addWidget(btn_test_v)

        self.voice_eng_lbl = QLabel("✅ English Offline (0 Errors)")
        self.voice_eng_lbl.setStyleSheet("color: #4ADE80; font-size: 10.5px; font-weight: 800;")
        qml.addWidget(self.voice_eng_lbl)
        lay.addWidget(qm_card)

        # v58.0 CRYSTAL-CLEAR LIVE STATUS BAR (tells you in plain Arabic + English EXACTLY what is happening right now!)
        self.live_clarity_bar = QLabel("🔵 أنت في منطقة آمنة (المدينة) — الصوت مكتوم تلقائياً لراحتك • اعبر أي بوابة بلاك زون أو ميست وسيبدأ الرصد فوراً")
        self.live_clarity_bar.setWordWrap(True)
        self.live_clarity_bar.setStyleSheet("background: rgba(56, 189, 248, 0.12); color: #E0F2FE; border: 1.2px solid #38BDF8; border-radius: 9px; padding: 8px 12px; font-weight: 900; font-size: 12px;")
        lay.addWidget(self.live_clarity_bar)

        # v55.0 LIVE X-RAY NEARBY JACKPOTS & MILLIONS FEED (Top 6 Highest-Value Spawns Around You RIGHT NOW!)
        c_jack = QFrame()
        c_jack.setObjectName("KpiCard")
        jl = QVBoxLayout(c_jack)
        jl.setContentsMargins(14, 10, 14, 10)
        jl.setSpacing(5)
        jh = QHBoxLayout()
        self.xray_jackpots_hdr = QLabel("💎 أقرب كنوز وملايين حولك دلوقتي (X-Ray حي — 0 كليكات)")
        self.xray_jackpots_hdr.setStyleSheet("color: #FACC15; font-weight: 900; font-size: 13px;")
        jh.addWidget(self.xray_jackpots_hdr, 1)
        self.xray_rate_pill = QLabel("💰 0 / ساعة  •  🌿 بانتظار الماب")
        self.xray_rate_pill.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 11.5px; background: rgba(21,128,61,0.22); border: 1px solid #22C55E; border-radius: 6px; padding: 3px 8px;")
        jh.addWidget(self.xray_rate_pill)
        jl.addLayout(jh)
        self.xray_jackpots_lbl = QLabel("🔍 امشي في الماب — أول ما يظهر أي مورد مطوّر (.1–.4) أو T6–T8 أو Mist نادر أو Abbey أو صندوق أو بوس هيظهر هنا فوراً بالسعر والاتجاه!")
        self.xray_jackpots_lbl.setWordWrap(True)
        self.xray_jackpots_lbl.setStyleSheet("color: #F8FAFC; font-size: 12px; font-weight: 800; line-height: 1.5; padding: 4px 2px;")
        jl.addWidget(self.xray_jackpots_lbl)
        lay.addWidget(c_jack)

        # Card 1: #1 Action Right Now (Friendly Egyptian Peer Coach!)
        self.sh_action_card = QFrame()
        self.sh_action_card.setObjectName("Card")
        al = QVBoxLayout(self.sh_action_card)
        al.setContentsMargins(14, 12, 14, 12)
        al.setSpacing(6)
        al_t = QLabel("🧠 اعمل إيه دلوقتي؟ (تحليل حي لحسابك لحظة بلحظة)")
        al_t.setStyleSheet("color: #FACC15; font-weight: 900; font-size: 13px;")
        al.addWidget(al_t)
        self.sh_headline_lbl = QLabel("👋 أهلاً يا بطل — اعبر أي بوابة ماب وهظبطلك كل حاجة أوتوماتيك!")
        self.sh_headline_lbl.setWordWrap(True)
        self.sh_headline_lbl.setStyleSheet("color: #FFFFFF; font-weight: 900; font-size: 14.5px; padding: 4px 0;")
        al.addWidget(self.sh_headline_lbl)
        self.sh_detail_lbl = QLabel("اختار هدف طلعتك تحت، والرادار هيقرأ سيلفرك ولبسك وأدواتك أوتوماتيك ويقولك أحسن ماب وبيلد.")
        self.sh_detail_lbl.setWordWrap(True)
        self.sh_detail_lbl.setStyleSheet("color: #E2E8F0; font-size: 12px;")
        al.addWidget(self.sh_detail_lbl)
        self.sh_eta_lbl = QLabel("⚡ 100 Spec: —  |  👑 Premium: —")
        self.sh_eta_lbl.setWordWrap(True)
        self.sh_eta_lbl.setStyleSheet("color: #86EFAC; font-weight: 800; font-size: 11.5px;")
        al.addWidget(self.sh_eta_lbl)
        self.sh_lp_lbl = QLabel("🪪 LP & Focus: —")
        self.sh_lp_lbl.setWordWrap(True)
        self.sh_lp_lbl.setStyleSheet("color: #7DD3FC; font-weight: 800; font-size: 11.5px;")
        al.addWidget(self.sh_lp_lbl)
        self.sh_eff_lbl = QLabel("🧠 كفاءة الـ AI: بانتظار بداية الطلعة...")
        self.sh_eff_lbl.setWordWrap(True)
        self.sh_eff_lbl.setStyleSheet("color: #FACC15; font-weight: 900; font-size: 11.5px; background: rgba(250,204,21,0.10); border: 1px solid #854D0E; border-radius: 6px; padding: 4px 8px;")
        al.addWidget(self.sh_eff_lbl)
        self.sh_fun_lbl = QLabel("")
        self.sh_fun_lbl.setWordWrap(True)
        self.sh_fun_lbl.setVisible(False)
        self.sh_fun_lbl.setStyleSheet("color: #F472B6; font-weight: 800; font-size: 11.5px; padding-top: 3px;")
        al.addWidget(self.sh_fun_lbl)
        lay.addWidget(self.sh_action_card)

        # Card 1A: v30.0 MONITOR-2 LIVE PASSING PLAYERS & FULL 6-SLOT VISUAL BUILDS ROSTER (ZERO CLUTTER ON GAME SCREEN!)
        c_live_p = QFrame()
        c_live_p.setObjectName("Card")
        lpl = QVBoxLayout(c_live_p)
        lpl.setContentsMargins(14, 10, 14, 10)
        lpl.setSpacing(6)
        lph = QHBoxLayout()
        self.m2_players_hdr = QLabel("👥 مين بيعدّي عليك دلوقتي؟ (الشاشة التانية — 0 زحمة على اللعبة)")
        self.m2_players_hdr.setStyleSheet("color: #38BDF8; font-weight: 900; font-size: 12.8px;")
        lph.addWidget(self.m2_players_hdr, 1)
        self.btn_m2_builds_only = QPushButton("📺 البيلدات هنا بس (0 زحمة على اللعبة) ✅" if self.state.cfg.get("builds_on_monitor2_only", True) else "🎮 عرض #1 بيلد على اللعبة")
        self.btn_m2_builds_only.setObjectName("QuickPill")
        self.btn_m2_builds_only.setCheckable(True)
        self.btn_m2_builds_only.setChecked(bool(self.state.cfg.get("builds_on_monitor2_only", True)))
        self.btn_m2_builds_only.toggled.connect(self._toggle_builds_monitor2_only)
        lph.addWidget(self.btn_m2_builds_only)
        lpl.addLayout(lph)

        self.m2_players_box = QVBoxLayout()
        self.m2_players_box.setSpacing(5)
        self.m2_players_empty = QLabel("✅ الطريق فاضي وأمان — أي لاعب يدخل مدى 85m هيظهر هنا فوراً بصور بيلده الكامل وقرار الـ AI!")
        self.m2_players_empty.setStyleSheet("color: #94A3B8; font-size: 11.5px; font-weight: 700; padding: 6px;")
        self.m2_players_box.addWidget(self.m2_players_empty)
        lpl.addLayout(self.m2_players_box)
        lay.addWidget(c_live_p)

        # Card 1B: v27.0 Autonomous Self-Evolving AI Wealth Milestone & 3-Step Roadmap!
        c_ms = QFrame()
        c_ms.setObjectName("Card")
        msl = QVBoxLayout(c_ms)
        msl.setContentsMargins(14, 10, 14, 10)
        msl.setSpacing(5)
        self.ai_ms_title = QLabel("🚀 خريطة طريق اختصار الوقت (AI Milestone)")
        self.ai_ms_title.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 13px;")
        msl.addWidget(self.ai_ms_title)
        self.ai_ms_bar = QProgressBar()
        self.ai_ms_bar.setRange(0, 100)
        self.ai_ms_bar.setValue(0)
        self.ai_ms_bar.setFixedHeight(16)
        self.ai_ms_bar.setFormat("%p% للهدف القادم")
        msl.addWidget(self.ai_ms_bar)
        self.ai_ms_steps = QLabel("1) اعبر بوابة ماب أو اضغط I + F1 عشان الـ AI يحددلك خطتك الدقيقة بالملّي.")
        self.ai_ms_steps.setWordWrap(True)
        self.ai_ms_steps.setStyleSheet("color: #F8FAFC; font-size: 11.8px; font-weight: 700; line-height: 1.4;")
        msl.addWidget(self.ai_ms_steps)
        self.ai_learned_lbl = QLabel("🧠 ذاكرة الـ AI: بتتعلّم أحسن ماب ونشاط مخصوص لأكونتك مع كل دقيقة لعب...")
        self.ai_learned_lbl.setWordWrap(True)
        self.ai_learned_lbl.setStyleSheet("color: #C4B5FD; font-size: 11px; font-weight: 800;")
        msl.addWidget(self.ai_learned_lbl)
        self.pkt_health_lbl = QLabel("📡 قراءة حزم اللعبة: 🌫️ Mists: 0 • ⚔️ Mobs: 0 • 🪓 Res: 0 • 📦 Chests: 0 • 📈 Market: 0")
        self.pkt_health_lbl.setWordWrap(True)
        self.pkt_health_lbl.setStyleSheet("color: #7DD3FC; font-size: 10.5px; font-weight: 800;")
        msl.addWidget(self.pkt_health_lbl)
        c_ms.setVisible(False)
        lay.addWidget(c_ms)

        # Card 1C: v42.0 Native Game-Files Fast-Growth Accelerator + 1-Click Clean-Slate Purge!
        c_fg = QFrame()
        c_fg.setObjectName("Card")
        fgl = QVBoxLayout(c_fg)
        fgl.setContentsMargins(14, 10, 14, 10)
        fgl.setSpacing(6)
        fgh = QHBoxLayout()
        fg_t = QLabel("🚀 مسرّع التطليع السريع (مبني 100% على ملفات اللعبة الأصلية)")
        fg_t.setStyleSheet("color: #38BDF8; font-weight: 900; font-size: 13px;")
        fgh.addWidget(fg_t, 1)
        b_xray = QPushButton("🔬 نسخ تقرير الفحص الشامل")
        b_xray.setObjectName("QuickPill")
        b_xray.setToolTip("يجمع حالة المحرك والباكيتات وملفات اللعبة وينسخ التقرير تلقائياً للحافظة عشان تبعتهولي")
        b_xray.clicked.connect(self._export_full_xray_report)
        fgh.addWidget(b_xray)
        b_clean_now = QPushButton("🧹 تنظيف القديم")
        b_clean_now.setObjectName("QuickPill")
        b_clean_now.setToolTip("يمسح الكاش والبيانات القديمة فوراً بدون حذف خرائطك أو إعداداتك الشخصية")
        b_clean_now.clicked.connect(self._run_manual_clean_slate)
        fgh.addWidget(b_clean_now)
        fgl.addLayout(fgh)
        self.sh_xray_strip = QLabel("🔬 فحص الاتصال الحي: ⏳ بانتظار الباكيتات...")
        self.sh_xray_strip.setWordWrap(True)
        self.sh_xray_strip.setStyleSheet("color: #FDE047; font-size: 11px; font-weight: 900; background: rgba(15,23,42,0.55); border-radius: 6px; padding: 4px 8px;")
        fgl.addWidget(self.sh_xray_strip)
        self.sh_fast_growth_lbl = QLabel("⏳ جاري قراءة كل قواعد بيانات Albion الأصلية (mobs / spells / items / harvestables / world)...")
        self.sh_fast_growth_lbl.setWordWrap(True)
        self.sh_fast_growth_lbl.setStyleSheet("color: #E2E8F0; font-size: 11.4px; font-weight: 700; line-height: 1.45;")
        fgl.addWidget(self.sh_fast_growth_lbl)
        c_fg.setVisible(False)
        lay.addWidget(c_fg)

        btn_adv_cards = QPushButton("🔬 عرض/إخفاء خارطة الأهداف وتقرير الفحص المتقدم")
        btn_adv_cards.setObjectName("SecBtn")
        btn_adv_cards.setCheckable(True)
        lay.addWidget(btn_adv_cards)

        # v29.0 Clean Zero-Duplication Cockpit
        self.sh_char_lbl = QLabel("")
        self.sh_char_lbl.setVisible(False)

        # Card 4: Quick Summary of Best Build For Your Silver (+ jump button to Full Visual Armory)
        c_bld = QFrame()
        c_bld.setObjectName("Card")
        bl = QVBoxLayout(c_bld)
        bl.setContentsMargins(14, 10, 14, 10)
        bl.setSpacing(5)
        bhdr = QHBoxLayout()
        self.sh_build_title = QLabel("🛡️ أفضل بيلد لفلوسك دلوقتي")
        self.sh_build_title.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 13px;")
        bhdr.addWidget(self.sh_build_title, 1)
        b_open_arm = QPushButton("🛒 افتح كل الأسلحة والصور →")
        b_open_arm.setObjectName("CyanBtn")
        b_open_arm.clicked.connect(lambda: self._open_extra_subtab(2))
        bhdr.addWidget(b_open_arm)
        bl.addLayout(bhdr)
        self.sh_build_gear = QLabel("—")
        self.sh_build_gear.setWordWrap(True)
        self.sh_build_gear.setStyleSheet("color: #FFFFFF; font-weight: 800; font-size: 12px;")
        bl.addWidget(self.sh_build_gear)
        self.sh_build_why = QLabel("—")
        self.sh_build_why.setWordWrap(True)
        self.sh_build_why.setStyleSheet("color: #CBD5E1; font-size: 11.5px;")
        bl.addWidget(self.sh_build_why)
        lay.addWidget(c_bld)
        btn_adv_cards.toggled.connect(lambda ch: (c_ms.setVisible(ch), c_fg.setVisible(ch)))

        lay.addStretch()
        sc.setWidget(w)
        return sc

    def _build_tab_faction_zvz(self) -> QWidget:
        """v53.0 Dedicated Faction Warfare & Bandit Assault ZvZ War-Room Tab (0-Clicks Tactical Radar!)."""
        w = QWidget()
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        top_c = QFrame()
        top_c.setObjectName("Card")
        tl = QVBoxLayout(top_c)
        tl.setContentsMargins(14, 12, 14, 12)
        tl.setSpacing(8)
        h_lbl = QLabel("⚔️ غرفة عمليات حرب الفاكشن (Red Zone & Bandit ZvZ — 0 كليكات • آمن 100%)")
        h_lbl.setStyleSheet("color: #FDE047; font-size: 14px; font-weight: 900;")
        tl.addWidget(h_lbl)

        self.zvz_live_bar_lbl = QLabel("⚖️ موازين القوى الحية: فعّل وضع الفاكشن لمتابعة الحلفاء والهيلرز والبومب سكواد لحظياً")
        self.zvz_live_bar_lbl.setStyleSheet("color: #38BDF8; font-size: 12.2px; font-weight: 800; background: #0B1120; border: 1px solid #1E293B; border-radius: 7px; padding: 8px;")
        tl.addWidget(self.zvz_live_bar_lbl)

        btn_row = QHBoxLayout()
        self.btn_zvz_toggle = QPushButton("⚔️ تفعيل وضع حرب الفاكشن ZvZ (0 كليكات)")
        self.btn_zvz_toggle.setStyleSheet("background: #B91C1C; color: #FFFFFF; border: 1.5px solid #FCA5A5; border-radius: 9px; padding: 10px 16px; font-weight: 900; font-size: 13px;")
        self.btn_zvz_toggle.clicked.connect(self._toggle_faction_zvz_war_mode)
        btn_row.addWidget(self.btn_zvz_toggle, 2)

        self.zvz_fac_cb = QComboBox()
        self._zvz_fac_keys = ["auto", "martlock", "lymhurst", "bridgewatch", "thetford", "fort_sterling", "caerleon"]
        self.zvz_fac_cb.addItems([
            "🏴 فاكشنك: تلقائي من اللعبة",
            "🔵 Martlock",
            "🟢 Lymhurst",
            "🟠 Bridgewatch",
            "🟣 Thetford",
            "⚪ Fort Sterling",
            "🔴 Caerleon (Bandit)",
        ])
        cur_fk = str(self.state.cfg.get("zvz_my_faction", "auto"))
        self.zvz_fac_cb.setCurrentIndex(self._zvz_fac_keys.index(cur_fk) if cur_fk in self._zvz_fac_keys else 0)
        self.zvz_fac_cb.currentIndexChanged.connect(self._sync_zvz_cfg)
        btn_row.addWidget(self.zvz_fac_cb, 1)
        tl.addLayout(btn_row)
        lay.addWidget(top_c)

        c1 = QFrame()
        c1.setObjectName("Card")
        c1l = QVBoxLayout(c1)
        c1l.setContentsMargins(14, 10, 14, 10)
        c1l.setSpacing(6)
        c1l.addWidget(QLabel("💣 درع كشف البومب سكواد والكمين (Red Zone & Bandit Survival):"))

        self.zvz_chk_bomb = QCheckBox("💣👻 كشف الـ Bomb Squad + البومب المختفي (Mass Invis) + إنذار Defensive قبل الـ Clap بـ 2 ثانية")
        self.zvz_chk_bomb.setChecked(bool(self.state.cfg.get("zvz_bomb_alerts", True)))
        self.zvz_chk_bomb.setStyleSheet("color: #FCA5A5; font-weight: 800;")
        self.zvz_chk_bomb.toggled.connect(self._sync_zvz_cfg)
        c1l.addWidget(self.zvz_chk_bomb)

        self.zvz_chk_tanks = QCheckBox("🪝 رسم دوائر مدى القفزة (20m) حوالين تانكات الـ Engage (Camlann / HoJ / Grovekeeper / Earthrune)")
        self.zvz_chk_tanks.setChecked(bool(self.state.cfg.get("zvz_tank_rings", True)))
        self.zvz_chk_tanks.toggled.connect(self._sync_zvz_cfg)
        c1l.addWidget(self.zvz_chk_tanks)

        self.zvz_chk_tact = QCheckBox("🚨 إنذارات تكتيكية (موجة النزول من الحصنة + Flank الضهر + العزلة عن الزيرج + خطر الـ Clump + Third-Party + فخ اللوت)")
        self.zvz_chk_tact.setChecked(bool(self.state.cfg.get("zvz_tactical_alerts", True)))
        self.zvz_chk_tact.toggled.connect(self._sync_zvz_cfg)
        c1l.addWidget(self.zvz_chk_tact)

        self.zvz_chk_transport = QCheckBox("❤️ وضع حراسة نقل القلوب (Faction Hearts Escort — كشف كمائن الطرق والكباري قدّامك على بُعد 55m)")
        self.zvz_chk_transport.setChecked(bool(self.state.cfg.get("zvz_transport_escort", False)))
        self.zvz_chk_transport.setStyleSheet("color: #FDE047; font-weight: 800;")
        self.zvz_chk_transport.toggled.connect(self._sync_zvz_cfg)
        c1l.addWidget(self.zvz_chk_transport)
        lay.addWidget(c1)

        c2 = QFrame()
        c2.setObjectName("Card")
        c2l = QVBoxLayout(c2)
        c2l.setContentsMargins(14, 10, 14, 10)
        c2l.setSpacing(6)
        c2l.addWidget(QLabel("⚡ تصفية الزحمة والأداء العالي (100v100 Zero-Lag ZvZ):"))

        self.zvz_chk_prio = QCheckBox("🎯 عرض التهديدات الحرجة فقط وقت الزحمة (25+ لاعب: يبرز 💣 Bomb / 🪝 Tank / 🟣 Locus / 🐀 Rat / 👑 T8.3+)")
        self.zvz_chk_prio.setChecked(bool(self.state.cfg.get("zvz_priority_only", True)))
        self.zvz_chk_prio.toggled.connect(self._sync_zvz_cfg)
        c2l.addWidget(self.zvz_chk_prio)

        self.zvz_chk_hide_al = QCheckBox("🧹 تبهيت حلفاء الفاكشن العاديين (يسيب الهيلرز 💚 والـ Party بس واضحين لمنع زحمة الرادار)")
        self.zvz_chk_hide_al.setChecked(bool(self.state.cfg.get("zvz_hide_allies", True)))
        self.zvz_chk_hide_al.toggled.connect(self._sync_zvz_cfg)
        c2l.addWidget(self.zvz_chk_hide_al)

        self.zvz_chk_zerolag = QCheckBox("🚀 وضع Zero-Lag التلقائي (يطفي رسم الموارد والوحوش والذيل لما يعدّي 25 لاعب لثبات الـ FPS)")
        self.zvz_chk_zerolag.setChecked(bool(self.state.cfg.get("zvz_zero_lag_mode", True)))
        self.zvz_chk_zerolag.toggled.connect(self._sync_zvz_cfg)
        c2l.addWidget(self.zvz_chk_zerolag)
        lay.addWidget(c2)

        leg = QLabel("دليل رموز الـ ZvZ على الرادار:  💣 Bomb Squad   •   🪝 Engage Tank (+دائرة 20m)   •   🟣 Purge/Locus   •   💚 Healer   •   🐀 Caerleon Rat   •   👑 High-IP T8.3+")
        leg.setStyleSheet("color: #94A3B8; font-size: 11.2px; font-weight: 700; padding: 6px;")
        leg.setWordWrap(True)
        lay.addWidget(leg)
        lay.addStretch(1)

        sc.setWidget(inner)
        wl = QVBoxLayout(w)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.addWidget(sc)
        self._refresh_zvz_ui_state()
        return w

    def _sync_zvz_cfg(self, *_):
        if not hasattr(self, "zvz_fac_cb"):
            return
        with self.state.lock:
            self.state.cfg["zvz_my_faction"] = self._zvz_fac_keys[self.zvz_fac_cb.currentIndex()]
            self.state.cfg["zvz_bomb_alerts"] = self.zvz_chk_bomb.isChecked()
            self.state.cfg["zvz_tank_rings"] = self.zvz_chk_tanks.isChecked()
            self.state.cfg["zvz_tactical_alerts"] = self.zvz_chk_tact.isChecked()
            self.state.cfg["zvz_priority_only"] = self.zvz_chk_prio.isChecked()
            self.state.cfg["zvz_hide_allies"] = self.zvz_chk_hide_al.isChecked()
            self.state.cfg["zvz_zero_lag_mode"] = self.zvz_chk_zerolag.isChecked()
            self.state.cfg["zvz_transport_escort"] = self.zvz_chk_transport.isChecked()
        self.state.save_settings()

    def _toggle_faction_zvz_war_mode(self):
        with self.state.lock:
            new_on = not bool(self.state.cfg.get("faction_zvz_enabled", False))
            self.state.cfg["faction_zvz_enabled"] = new_on
        if new_on and hasattr(self, "autofarm") and self.autofarm.running:
            self.autofarm.stop("⚔️ تم التبديل لوضع حرب الفاكشن ZvZ (0 كليكات)")
        self._sync_zvz_cfg()
        self._refresh_zvz_ui_state()
        if new_on:
            self.state.trigger_banner(
                "⚔️ تم تفعيل وضع حرب الفاكشن ZvZ! (Bomb Squad + Mass Invis + Engage Tanks + Balance HUD)",
                "#7C3AED", 880, voice_phrase="Faction ZvZ War Room activated!", priority="high"
            )
            DIAG.record_event("FACTION_ZVZ", "⚔️ Faction ZvZ War-Room Mode ACTIVATED (0-Clicks Radar + Tactical Alerts)")
        else:
            self.state.trigger_banner("⚪ تم إيقاف وضع حرب الفاكشن ZvZ", "#334155", 640)

    def _refresh_zvz_ui_state(self):
        if not hasattr(self, "btn_zvz_toggle"):
            return
        on = bool(self.state.cfg.get("faction_zvz_enabled", False))
        if on:
            self.btn_zvz_toggle.setText("🟢 وضع حرب الفاكشن ZvZ شغّال الآن (اضغط للإيقاف)")
            self.btn_zvz_toggle.setStyleSheet("background: #15803D; color: #FFFFFF; border: 1.5px solid #4ADE80; border-radius: 9px; padding: 10px 16px; font-weight: 900; font-size: 13px;")
        else:
            self.btn_zvz_toggle.setText("⚔️ تفعيل وضع حرب الفاكشن ZvZ (0 كليكات • آمن 100%)")
            self.btn_zvz_toggle.setStyleSheet("background: #B91C1C; color: #FFFFFF; border: 1.5px solid #FCA5A5; border-radius: 9px; padding: 10px 16px; font-weight: 900; font-size: 13px;")
        zs = getattr(self.state.zvz, "last_snapshot", {}) or {}
        if on and zs.get("balance_text"):
            bs_n = len(zs.get("bomb_squads") or [])
            fl_n = len(zs.get("flank_squads") or [])
            self.zvz_live_bar_lbl.setText(f"⚖️ الحي الآن: {zs['balance_text']}   |   💣 بومب سكواد: {bs_n}   •   ⚠️ التفاف: {fl_n}")

    def _build_tab_autofarm(self) -> QWidget:
        """v36.0 Clean 4-Subtab Automation Command Center:
        [⛏️ Master Gatherer] | [🎣 Master Angler] | [⚔️ Fame Farm] | [⚡ Pro Scripts & Safety]"""
        root_w = QWidget()
        lay = QVBoxLayout(root_w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)

        # Master Top Control & Live Telemetry Bar (Always visible across all 4 subtabs!)
        c_top = QFrame()
        c_top.setObjectName("Card")
        tl = QVBoxLayout(c_top)
        tl.setContentsMargins(12, 9, 12, 9)
        tl.setSpacing(6)

        hdr = QHBoxLayout()
        t_lbl = QLabel("🤖 مركز الهكر والأتمتة v64.0 (قفل صارم على Albion Online فقط • [END] طوارئ)")
        t_lbl.setStyleSheet("color: #38BDF8; font-weight: 900; font-size: 13px;")
        hdr.addWidget(t_lbl, 1)
        self.btn_af_start = QPushButton("▶️ تشغيل")
        self.btn_af_start.setStyleSheet("background:#15803D; color:#FFFFFF; border:1.5px solid #4ADE80; border-radius:8px; padding:6px 16px; font-weight:900; font-size:12.5px;")
        self.btn_af_start.clicked.connect(self.toggle_autofarm)
        hdr.addWidget(self.btn_af_start)
        b_af_kill = QPushButton("🛑 إيقاف طوارئ [END]")
        b_af_kill.setObjectName("DangerBtn")
        b_af_kill.clicked.connect(lambda: self.stop_autofarm("🛑 تم الإيقاف يدوياً"))
        hdr.addWidget(b_af_kill)
        tl.addLayout(hdr)

        self.af_status_lbl = QLabel("⚪ متوقف — اختار القسم تحت واضغط تشغيل (الماوس لا يتحرك أبداً بره اللعبة)")
        self.af_status_lbl.setWordWrap(True)
        self.af_status_lbl.setStyleSheet("color: #FACC15; font-weight: 900; font-size: 12px; background: rgba(15,23,42,0.65); border: 1px solid #334155; border-radius: 7px; padding: 6px 10px;")
        tl.addWidget(self.af_status_lbl)

        self.af_stats_lbl = QLabel("[IDLE] ⛏️ 0 (0/hr) • 🌪️ مسح: 0% • 🎣 0 (0/hr) • ⚔️ 0 • ⚡ دودج: 0 • ❤️ 100% • 💧 100% • ⏱️ 00:00")
        self.af_stats_lbl.setWordWrap(True)
        self.af_stats_lbl.setStyleSheet("color: #86EFAC; font-weight: 800; font-size: 11.2px;")
        tl.addWidget(self.af_stats_lbl)
        lay.addWidget(c_top)

        # Active Mode Selector (synced with 1-click launch buttons inside each subtab)
        self._af_mode_keys = ["gather", "fishing", "fame", "hybrid", "semi_auto", "visual_route"]
        self.af_mode_cb = QComboBox()
        self.af_mode_cb.addItems([
            "⛏️ Master Gatherer (مسح الخريطة 100% + تجميع متسلسل)",
            "🎣 Master Angler (تمشيط الشواطئ + PID Minigame)",
            "⚔️ Combat Fame Farm (6-State FSM + Anti-Leash)",
            "🔥 Hybrid (موارد مطوّرة .1–.4 + وحوش فيم عالية)",
            "⚡ Pro Scripts الهجين (العب بإيدك في BZ + Auto-Dodge/Reflect/Purge)",
            "🧭 توجيه بصري آمن 100% (خط مسار A* بدون لمس الماوس)",
        ])
        self.af_mode_cb.setCurrentIndex(0)  # Default: Master Gatherer!
        self.af_mode_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        m_row = QHBoxLayout()
        m_row.addWidget(QLabel("🎯 الوضع النشط:"))
        m_row.addWidget(self.af_mode_cb, 2)
        lay.addLayout(m_row)

        # v38.0 Stationary Anchor Spot vs Full-Map Sweep Bar!
        sc_row = QHBoxLayout()
        sc_row.addWidget(QLabel("📍 نطاق الحركة:"))
        self.af_scope_cb = QComboBox()
        self._af_scope_keys = ["full_map", "anchor"]
        self.af_scope_cb.addItems([
            "🌪️ مسح الخريطة بالكامل (Full-Map Sweep — يلف الماب كلها يلم المورد اللي اخترته بدون توقف!)",
            "📍 الثبات في بقعتي (Anchor Spot — يلم في دائرة مكانك فقط)",
        ])
        self.af_scope_cb.setCurrentIndex(0)
        self.af_scope_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        sc_row.addWidget(self.af_scope_cb, 2)

        sc_row.addWidget(QLabel("نصف القطر:"))
        self.af_anchor_rad_cb = QComboBox()
        self._af_anchor_rad_vals = [18.0, 32.0, 45.0, 65.0]
        self.af_anchor_rad_cb.addItems(["18m (ضيق)", "32m (بقعة — موصى به)", "45m (واسع)", "65m (منطقة كبيرة)"])
        self.af_anchor_rad_cb.setCurrentIndex(1)
        self.af_anchor_rad_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        sc_row.addWidget(self.af_anchor_rad_cb, 1)

        b_pin_anc = QPushButton("📌 ثبّت مكاني الآن")
        b_pin_anc.setObjectName("QuickPill")
        b_pin_anc.clicked.connect(lambda: (self.autofarm.set_anchor_here(), self._update_autofarm_ui()))
        sc_row.addWidget(b_pin_anc)
        lay.addLayout(sc_row)

        # Clean 4-Subtab Automation Panel
        self.af_subtabs = QTabWidget()

        # ================= SUBTAB 1: ⛏️ MASTER GATHERER (FULL-MAP VACUUM) =================
        sc_g = QScrollArea()
        sc_g.setWidgetResizable(True)
        wg = QWidget()
        gl = QVBoxLayout(wg)
        gl.setSpacing(8)

        rg_top = QHBoxLayout()
        b_go_gath = QPushButton("⚡🌪️ تشغيل التجميع الصاروخي (Turbo Gather) الآن")
        b_go_gath.setStyleSheet("background:#15803D; color:#FFFFFF; border:1.5px solid #4ADE80; border-radius:8px; padding:8px; font-weight:900; font-size:12.5px;")
        b_go_gath.clicked.connect(lambda: self._launch_autofarm_mode("gather"))
        b_snap_map = QPushButton("📸 التقط الخريطة الأصلية 1:1")
        b_snap_map.setStyleSheet("background:#0369A1; color:#FFFFFF; border:1.5px solid #38BDF8; border-radius:8px; padding:8px 12px; font-weight:900; font-size:11.5px;")
        b_snap_map.setToolTip("افتح خريطة اللعبة بزر N واضغط هنا لسحب شكل الخريطة الحقيقية 1:1 فوراً!")
        b_snap_map.clicked.connect(lambda: self.overlay.capture_current_zone_map_from_game(auto_mode=False))
        rg_top.addWidget(b_go_gath, 2)
        rg_top.addWidget(b_snap_map, 1)
        gl.addLayout(rg_top)

        cg1 = QFrame()
        cg1.setObjectName("Card")
        g1l = QVBoxLayout(cg1)
        g1l.setContentsMargins(12, 9, 12, 9)
        g1l.setSpacing(7)
        g1l.addWidget(QLabel("🎯 تركيز فوري على مورد واحد بس بضغطة (أسرع لفة تجميع ممكنة!):"))

        rg_one = QHBoxLayout()
        for fk, flbl in (("fiber", "🌿 فايبر بس"), ("hide", "🦌 جلد بس"), ("log", "🪵 خشب بس"), ("ore", "⛏️ أور بس"), ("rock", "🪨 حجر بس"), ("all", "🔥 الكل")):
            bf = QPushButton(flbl)
            bf.setObjectName("QuickPill")
            bf.clicked.connect(lambda _=False, k=fk: self._focus_single_resource(k))
            rg_one.addWidget(bf)
        g1l.addLayout(rg_one)

        rg_res = QHBoxLayout()
        self._af_res_chks = {}
        for rk, rlbl in (("hide", "🦌 جلد Hide"), ("fiber", "🌿 فايبر Fiber"), ("ore", "⛏️ أور Ore"), ("log", "🪵 خشب Wood"), ("rock", "🪨 حجر Rock")):
            cb = QCheckBox(rlbl)
            cb.setChecked(True)
            cb.toggled.connect(self._sync_autofarm_cfg)
            self._af_res_chks[rk] = cb
            rg_res.addWidget(cb)
        g1l.addLayout(rg_res)

        rg_tier = QHBoxLayout()
        rg_tier.addWidget(QLabel("يبدأ من:"))
        self.af_tier_cb = QComboBox()
        self._af_min_tier_vals = [1, 2, 3, 4, 5, 6, 7, 8]
        self.af_tier_cb.addItems([f"T{t}" for t in self._af_min_tier_vals])
        self.af_tier_cb.setCurrentIndex(1)  # T2 default
        self.af_tier_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rg_tier.addWidget(self.af_tier_cb)

        rg_tier.addWidget(QLabel("أقصى تير:"))
        self.af_max_tier_cb = QComboBox()
        self._af_max_tier_vals = [2, 3, 4, 5, 6, 7, 8]
        self.af_max_tier_cb.addItems([f"T{t}" for t in self._af_max_tier_vals])
        self.af_max_tier_cb.setCurrentIndex(1)  # v43.0: T3 default so T2/T3 players NEVER click T4/T5!
        self.af_max_tier_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rg_tier.addWidget(self.af_max_tier_cb)

        rg_tier.addWidget(QLabel("سقف أداتك:"))
        self.af_tool_cap_cb = QComboBox()
        self._af_tool_cap_vals = [0, 2, 3, 4, 5, 6, 7, 8]
        self.af_tool_cap_cb.addItems([
            "تلقائي من الشنطة",
            "أداة T2 (يلم T1–T3.0 فقط)",
            "أداة T3 (يلم T1–T4.0 فقط)",
            "أداة T4", "أداة T5", "أداة T6", "أداة T7", "أداة T8",
        ])
        self.af_tool_cap_cb.setCurrentIndex(1)
        self.af_tool_cap_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rg_tier.addWidget(self.af_tool_cap_cb, 1)
        g1l.addLayout(rg_tier)

        rg_ench = QHBoxLayout()
        rg_ench.addWidget(QLabel("قاعدة المطوّر (.1–.4):"))
        self.af_ench_below_cb = QComboBox()
        self._af_ench_below_vals = [0, 5, 6, 7, 9]
        self.af_ench_below_cb.addItems([
            "لمّ الكل (.0 إلى .4) من أول تير البداية",
            "تحت T5: مطوّر فقط (.1–.4) • T5+ الكل",
            "تحت T6: مطوّر فقط (.1–.4) • T6+ الكل (أعلى سيلفر!)",
            "تحت T7: مطوّر فقط (.1–.4) • T7+ الكل",
            "قنّاص مطوّر فقط (.1–.4 لكل التير)",
        ])
        self.af_ench_below_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rg_ench.addWidget(self.af_ench_below_cb, 2)

        rg_ench.addWidget(QLabel("أقل شحنات (.0):"))
        self.af_min_ch_cb = QComboBox()
        self._af_min_ch_vals = [1, 2, 3]
        self.af_min_ch_cb.addItems(["الكل (1+)", "2+ شحنات", "3+ شحنات (مليان)"])
        self.af_min_ch_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rg_ench.addWidget(self.af_min_ch_cb, 1)
        g1l.addLayout(rg_ench)
        gl.addWidget(cg1)

        cg2 = QFrame()
        cg2.setObjectName("Card")
        g2l = QVBoxLayout(cg2)
        g2l.setContentsMargins(12, 9, 12, 9)
        g2l.setSpacing(6)
        g2l.addWidget(QLabel("🌪️ ذكاء مسح الخريطة والتجميع الصاروخي (Vacuum Engine):"))

        self.af_chk_sync_radar = QCheckBox("🔗 مطابقة الرادار مع فلتر التجميع (يخفي باقي الموارد والتير من الرادار — يظهر ويلم اللي محدده بس!)")
        self.af_chk_sync_radar.setChecked(True)
        self.af_chk_sync_radar.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_sync_radar)

        self.af_chk_avoid_mobs = QCheckBox("🏃 هروب ذكي من الوحوش أثناء التجميع (يتفادى الموارد المحاطة بوحوش، ولو وحش ضربك يخرج 28m بره النطاق!)")
        self.af_chk_avoid_mobs.setChecked(True)
        self.af_chk_avoid_mobs.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_avoid_mobs)

        self.af_chk_turbo_gath = QCheckBox("⚡ وضع التجميع الصاروخي (Turbo Speed — ركوب لحد المورد + صفر بُعد عن الحصان + استجابة 35ms)")
        self.af_chk_turbo_gath.setChecked(True)
        self.af_chk_turbo_gath.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_turbo_gath)

        self.af_chk_auto_n_map = QCheckBox("📸 التقاط تلقائي لخريطة اللعبة الحقيقية 1:1 بزر N (0.3s مرة واحدة لكل ماب — ينهي غلط الخريطة للأبد!)")
        self.af_chk_auto_n_map.setChecked(True)
        self.af_chk_auto_n_map.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_auto_n_map)

        self.af_chk_auto_zt = QCheckBox("🧠 تكيّف تلقائي لأقل تير حسب الماب (Auto Zone-Tier — مع الالتزام الصارم بأقصى تير اخترته)")
        self.af_chk_auto_zt.setChecked(True)
        self.af_chk_auto_zt.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_auto_zt)

        self.af_chk_full_sweep = QCheckBox("🌪️ مسح الخريطة بالكامل بنظام 25 قطاع + طرق وجسور A* + كليك شمال مباشر للموارد (<= 16m)")
        self.af_chk_full_sweep.setChecked(True)
        self.af_chk_full_sweep.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_full_sweep)

        self.af_chk_gather_living = QCheckBox("🦌 صيد وسلخ الموارد الحية (Stag / Cougar / Direwolf / Ore & Fiber Mobs) تلقائياً")
        self.af_chk_gather_living.setChecked(True)
        self.af_chk_gather_living.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_gather_living)

        self.af_chk_skinner_r = QCheckBox("🧪 تفعيل Skinner Garb (زرار R — Hide Animal Poison) تلقائياً لقتل حيوانات الجلد في ثانيتين")
        self.af_chk_skinner_r.setChecked(True)
        self.af_chk_skinner_r.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_skinner_r)

        self.af_chk_overweight = QCheckBox("⚖️ حساس الوزن التقيل (Overweight Auto-Recall — يرجعك المدينة بـ R أوتوماتيك أول ما الشنطة تتقل)")
        self.af_chk_overweight.setChecked(True)
        self.af_chk_overweight.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_overweight)

        self.af_chk_food = QCheckBox("🥧 أكل Pork Pie / Seaweed Salad تلقائي (زرار 2) كل 29.5 دقيقة (+15% موارد +30% وزن)")
        self.af_chk_food.setChecked(True)
        self.af_chk_food.toggled.connect(self._sync_autofarm_cfg)
        g2l.addWidget(self.af_chk_food)
        gl.addWidget(cg2)
        gl.addStretch()
        sc_g.setWidget(wg)
        self.af_subtabs.addTab(sc_g, "⛏️ التجميع الاحترافي")

        # ================= SUBTAB 2: 🎣 MASTER ANGLER (SHORELINE + PID) =================
        sc_f = QScrollArea()
        sc_f.setWidgetResizable(True)
        wf = QWidget()
        fl = QVBoxLayout(wf)
        fl.setSpacing(8)

        b_go_fish = QPushButton("🎣 تشغيل الصيد الذكي على الشواطئ الآن (Master Angler)")
        b_go_fish.setStyleSheet("background:#0369A1; color:#FFFFFF; border:1.5px solid #38BDF8; border-radius:8px; padding:8px; font-weight:900; font-size:12.5px;")
        b_go_fish.clicked.connect(lambda: self._launch_autofarm_mode("fishing"))
        fl.addWidget(b_go_fish)

        cf1 = QFrame()
        cf1.setObjectName("Card")
        f1l = QVBoxLayout(cf1)
        f1l.setContentsMargins(12, 9, 12, 9)
        f1l.setSpacing(6)
        f1l.addWidget(QLabel("🌊 إعدادات الصيّاد الهكر (Shoreline Sweeper + Vision PID Minigame):"))

        self.af_chk_fish_stay = QCheckBox("📍 الصيد في مكاني على الشط (موصى به 100% — يلف الرميات في الميّه قدامك بدون ما يمشي ويتوه!)")
        self.af_chk_fish_stay.setChecked(True)
        self.af_chk_fish_stay.toggled.connect(self._sync_autofarm_cfg)
        f1l.addWidget(self.af_chk_fish_stay)

        self.af_chk_shore = QCheckBox("🗺️ تمشيط الشواطئ راكب (لو قفلت وضع الثبات فوق — ينتقل بين نقاط الشط ودوائر السمك)")
        self.af_chk_shore.setChecked(False)
        self.af_chk_shore.toggled.connect(self._sync_autofarm_cfg)
        f1l.addWidget(self.af_chk_shore)

        rf_str = QHBoxLayout()
        rf_str.addWidget(QLabel("قوة الشد في الصيد (Soft-PWM):"))
        self.af_fish_str_cb = QComboBox()
        self._af_fish_str_keys = ["soft", "medium", "heavy"]
        self.af_fish_str_cb.addItems([
            "🟢 ناعم جداً Soft (نبضات خفيفة — مستحيل يقطع الخيط! — موصى به)",
            "🟡 متوازن Medium (لأسماك T5–T6)",
            "🔴 قوي Heavy (لأسماك T7–T8 الثقيلة)",
        ])
        self.af_fish_str_cb.setCurrentIndex(0)
        self.af_fish_str_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rf_str.addWidget(self.af_fish_str_cb, 1)
        f1l.addLayout(rf_str)

        self.af_chk_pid = QCheckBox("🎯 قراءة أيقونة العوّامة الحقيقية + شد بنبضات ناعمة Soft-PWM (بدون خطأ اللون الأخضر!)")
        self.af_chk_pid.setChecked(True)
        self.af_chk_pid.toggled.connect(self._sync_autofarm_cfg)
        f1l.addWidget(self.af_chk_pid)

        self.af_chk_bait = QCheckBox("🪱 تلقيم الطُعم تلقائياً (Fishing Bait — زرار 1) كل 10 رميات لتسريع الغطسة الضعف")
        self.af_chk_bait.setChecked(True)
        self.af_chk_bait.toggled.connect(self._sync_autofarm_cfg)
        f1l.addWidget(self.af_chk_bait)

        rf_c = QHBoxLayout()
        rf_c.addWidget(QLabel("مضاد نفاد السمك (تغيير مكان الشط بعد):"))
        self.af_fish_casts_cb = QComboBox()
        self._af_fish_casts_vals = [4, 6, 8, 10]
        self.af_fish_casts_cb.addItems(["4 رميات (سريع)", "6 رميات (متوازن — موصى به)", "8 رميات", "10 رميات"])
        self.af_fish_casts_cb.setCurrentIndex(1)
        self.af_fish_casts_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rf_c.addWidget(self.af_fish_casts_cb, 1)
        f1l.addLayout(rf_c)

        fish_tip = QLabel("💡 نصيحة صيد: حط طُعم الصيد (Bait) في خانة (1) و Seaweed Salad أو Pork Pie في خانة (2)، واطلع أي Yellow Zone فيها ميّه (زي مناطق Lymhurst أو Bridgewatch) وشغّل الصيد!")
        fish_tip.setWordWrap(True)
        fish_tip.setStyleSheet("color: #7DD3FC; font-size: 11px; font-weight: 700; padding-top: 4px;")
        f1l.addWidget(fish_tip)
        fl.addWidget(cf1)
        fl.addStretch()
        sc_f.setWidget(wf)
        self.af_subtabs.addTab(sc_f, "🎣 الصيد الذكي")

        # ================= SUBTAB 3: ⚔️ COMBAT FAME FARM =================
        sc_c = QScrollArea()
        sc_c.setWidgetResizable(True)
        wc = QWidget()
        cl = QVBoxLayout(wc)
        cl.setSpacing(8)

        rc_go = QHBoxLayout()
        b_go_fame = QPushButton("⚔️ تشغيل الفيم فارم الآن (Fame)")
        b_go_fame.setStyleSheet("background:#7E22CE; color:#FFFFFF; border:1.5px solid #C084FC; border-radius:8px; padding:8px; font-weight:900; font-size:12px;")
        b_go_fame.clicked.connect(lambda: self._launch_autofarm_mode("fame"))
        b_go_hyb = QPushButton("🔥 تشغيل المزدوج (موارد .1–.4 + وحوش)")
        b_go_hyb.setStyleSheet("background:#B45309; color:#FFFFFF; border:1.5px solid #FACC15; border-radius:8px; padding:8px; font-weight:900; font-size:12px;")
        b_go_hyb.clicked.connect(lambda: self._launch_autofarm_mode("hybrid"))
        rc_go.addWidget(b_go_fame, 1)
        rc_go.addWidget(b_go_hyb, 1)
        cl.addLayout(rc_go)

        cc1 = QFrame()
        cc1.setObjectName("Card")
        c1l = QVBoxLayout(cc1)
        c1l.setContentsMargins(12, 9, 12, 9)
        c1l.setSpacing(7)

        r_wp = QHBoxLayout()
        r_wp.addWidget(QLabel("🧠 عقل السلاح (Weapon AI):"))
        self.af_wep_cb = QComboBox()
        self._af_wep_keys = ["auto", "battleaxe", "bow", "swords", "nature"]
        self.af_wep_cb.addItems([
            "🤖 تلقائي ذكي (Auto Adaptive)",
            "🪓 Battleaxe / Axes (3x Q Bleed -> E + R Bloodlust)",
            "🏹 Bows (Ranged Orbital Kite + Pack E)",
            "⚔️ Dual Swords / Carving (3x Heroic Q -> E Cleave)",
            "🌿 Nature / Druidic Staff (Thorns Q + Self-Heal E)",
        ])
        self.af_wep_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        r_wp.addWidget(self.af_wep_cb, 1)
        c1l.addLayout(r_wp)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("أسلوب القتال:"))
        self.af_style_cb = QComboBox()
        self._af_style_keys = ["ranged", "melee"]
        self.af_style_cb.addItems(["🏹 Ranged (Bow / Staff — 12m)", "⚔️ Melee (Battleaxe / Swords — 5.2m)"])
        self.af_style_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        r2.addWidget(self.af_style_cb, 1)

        r2.addWidget(QLabel("أقصى دم وحش:"))
        self.af_hp_cb = QComboBox()
        self._af_hp_vals = [3000, 5500, 9000, 16000]
        self.af_hp_cb.addItems(["3,000 (مبتدئ)", "5,500 (متوسط)", "9,000 (قوي)", "16,000 (Pro)"])
        self.af_hp_cb.setCurrentIndex(1)
        self.af_hp_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        r2.addWidget(self.af_hp_cb, 1)
        c1l.addLayout(r2)

        self.af_chk_mount_tether = QCheckBox("🐎 مرساة الماونت (Mount Tether 12m + ركوب فوري 0.15s بعد كل مخيم/تجمع)")
        self.af_chk_mount_tether.setChecked(True)
        self.af_chk_mount_tether.toggled.connect(self._sync_autofarm_cfg)
        c1l.addWidget(self.af_chk_mount_tether)

        self.af_chk_anti_leash = QCheckBox("🛡️ مانع ريسيت الوحوش (حفظ نقطة الميلاد + دودج دائري ±85° عشان الوحش عمره ما يريسيت)")
        self.af_chk_anti_leash.setChecked(True)
        self.af_chk_anti_leash.toggled.connect(self._sync_autofarm_cfg)
        c1l.addWidget(self.af_chk_anti_leash)

        self.af_chk_hotspot = QCheckBox("🔥 ذاكرة المخيمات الدسمة + قنص المطوّر (.1–.4 / Drones / Chests)")
        self.af_chk_hotspot.setChecked(True)
        self.af_chk_hotspot.toggled.connect(self._sync_autofarm_cfg)
        c1l.addWidget(self.af_chk_hotspot)

        self.af_chk_dodge = QCheckBox("⚡ Auto-Dodge دائري ذكي (تفادي الدوائر الحمراء بالباكيتات + رؤية الشاشة)")
        self.af_chk_dodge.setChecked(True)
        self.af_chk_dodge.toggled.connect(self._sync_autofarm_cfg)
        c1l.addWidget(self.af_chk_dodge)

        self.af_chk_loot = QCheckBox("💰 التقاط تلقائي للسيلفر وشنط اللوت (Guaranteed Loot Vacuum)")
        self.af_chk_loot.setChecked(True)
        self.af_chk_loot.toggled.connect(self._sync_autofarm_cfg)
        c1l.addWidget(self.af_chk_loot)
        cl.addWidget(cc1)
        cl.addStretch()
        sc_c.setWidget(wc)
        self.af_subtabs.addTab(sc_c, "⚔️ الفيم فارم")

        # ================= SUBTAB 4: ⚡ PRO SCRIPTS, SAFETY & HARDWARE =================
        sc_s = QScrollArea()
        sc_s.setWidgetResizable(True)
        ws = QWidget()
        sl = QVBoxLayout(ws)
        sl.setSpacing(7)

        rs_go = QHBoxLayout()
        b_go_scr = QPushButton("⚡ تشغيل Pro Scripts الهجين (للعب بإيدك في BZ)")
        b_go_scr.setStyleSheet("background:#9333EA; color:#FFFFFF; border:1.5px solid #D8B4FE; border-radius:8px; padding:7px; font-weight:900; font-size:11.8px;")
        b_go_scr.clicked.connect(lambda: self._launch_autofarm_mode("semi_auto"))
        b_go_vis = QPushButton("🛡️ رادار بلاك زون فقط (إنذار وهروب يدوي • 0 كليكات)")
        b_go_vis.setStyleSheet("background:#0F766E; color:#FFFFFF; border:1.5px solid #5EEAD4; border-radius:8px; padding:7px; font-weight:900; font-size:11.5px;")
        b_go_vis.setToolTip("الأأمن للـ Black Zone: رادار + كشف الـ Ghost Invis + تنبيهات صوتية + سهم هروب بدون أي كليك آلي!")
        b_go_vis.clicked.connect(lambda: self._launch_autofarm_mode("visual_route"))
        rs_go.addWidget(b_go_scr, 1)
        rs_go.addWidget(b_go_vis, 1)
        sl.addLayout(rs_go)

        cs1 = QFrame()
        cs1.setObjectName("Card")
        s1l = QVBoxLayout(cs1)
        s1l.setContentsMargins(12, 9, 12, 9)
        s1l.setSpacing(6)

        self.af_chk_safe_only = QCheckBox("🛡️ قفل أمان Blue/Yellow Zone فقط (شيل الصح لو عايز تجمّع أوتو في Red/Black Zone)")
        self.af_chk_safe_only.setChecked(True)
        self.af_chk_safe_only.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_safe_only)

        self.af_chk_bz_zt = QCheckBox("☠️ بلاك زون Zero-Trust + Ghost Invis (أي لاعب غير حليف = خطر فوري + كشف الـ Scouts والاختفاء)")
        self.af_chk_bz_zt.setChecked(True)
        self.af_chk_bz_zt.setStyleSheet("color: #FCA5A5; font-weight: 800;")
        self.af_chk_bz_zt.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_bz_zt)

        self.af_chk_deadman = QCheckBox("🚨 Dead-Man Switch للبلاك زون (إيقاف وركوب فوري لو الباكتات أو الـ Engine وقفت 2.8 ثانية)")
        self.af_chk_deadman.setChecked(True)
        self.af_chk_deadman.setStyleSheet("color: #FDE047; font-weight: 800;")
        self.af_chk_deadman.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_deadman)

        ally_row = QHBoxLayout()
        ally_row.addWidget(QLabel("🏰 حلفاء آمنين (اسم الجيلد / التحالف):"))
        self.af_ally_ed = QLineEdit()
        self.af_ally_ed.setPlaceholderText("مثال: WHITEbeard, AllyTag (مفصول بفاصلة — مش هيهرب منهم في البلاك زون)")
        self.af_ally_ed.setText(str(self.state.cfg.get("ally_whitelist", "")))
        self.af_ally_ed.textChanged.connect(self._sync_autofarm_cfg)
        ally_row.addWidget(self.af_ally_ed, 1)
        s1l.addLayout(ally_row)

        self.af_chk_astar = QCheckBox("🗺️ ملاحة A* الدائمة (تفادي المياه والصخور + حفظ أي عائق 3D للأبد في nav_cache)")
        self.af_chk_astar.setChecked(True)
        self.af_chk_astar.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_astar)

        self.af_chk_hpsnap = QCheckBox("👁️ رؤية Eagle-Eye الحية للشاشة (قراءة الماونت + الكولدون + المانا + الوحوش + AoE)")
        self.af_chk_hpsnap.setChecked(True)
        self.af_chk_hpsnap.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_hpsnap)

        self.af_chk_hold_steer = QCheckBox("🖱️ مشي بضغطة مستمرة (Hold-to-Steer — اتركه مغلقاً للمشي البشري Unity 3D NavMesh اللي بيلف حول كل الصخور والجذوع!)")
        self.af_chk_hold_steer.setChecked(False)
        self.af_chk_hold_steer.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_hold_steer)

        self.af_chk_scripts = QCheckBox("⚡ سكربتات PvP الذكية (Auto-Reflect + Auto-Purge + Auto-Interrupt ضد ضربات الخصوم)")
        self.af_chk_scripts.setChecked(True)
        self.af_chk_scripts.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_scripts)

        self.af_chk_whisper = QCheckBox("💬 حارس الشات (إيقاف فوري لو حد بعتلك Whisper — اختياري، أغلقه لو شاتك شفاف)")
        self.af_chk_whisper.setChecked(False)
        self.af_chk_whisper.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_whisper)

        self.af_chk_recall = QCheckBox("🏠 أمان 24/7 (Recall تلقائي للمدينة لو الوزن تقيل أو قبل الصيانة)")
        self.af_chk_recall.setChecked(True)
        self.af_chk_recall.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_recall)

        rep_row = QHBoxLayout()
        self.af_chk_auto_repair = QCheckBox("🔧 تصليح تلقائي للأداة حسب المدينة:")
        self.af_chk_auto_repair.setChecked(True)
        self.af_chk_auto_repair.setStyleSheet("color: #FDE047; font-weight: 800;")
        self.af_chk_auto_repair.toggled.connect(self._sync_autofarm_cfg)
        rep_row.addWidget(self.af_chk_auto_repair)

        self.af_repair_city_cb = QComboBox()
        self._af_repair_city_keys = ["auto", "lymhurst", "martlock", "bridgewatch", "thetford", "fort_sterling", "caerleon", "brecilien"]
        self.af_repair_city_cb.addItems([
            "🌍 تلقائي (أقرب مدينة)",
            "🌿 Lymhurst",
            "🏔️ Martlock",
            "🏜️ Bridgewatch",
            "🐸 Thetford",
            "❄️ Fort Sterling",
            "⚔️ Caerleon",
            "🌫️ Brecilien",
        ])
        self.af_repair_city_cb.setCurrentIndex(0)
        self.af_repair_city_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rep_row.addWidget(self.af_repair_city_cb, 1)

        self.af_repair_thr_cb = QComboBox()
        self._af_repair_thr_vals = [25, 35, 15, 45]
        self.af_repair_thr_cb.addItems(["متانة < 25%", "متانة < 35%", "متانة < 15%", "متانة < 45%"])
        self.af_repair_thr_cb.setCurrentIndex(0)
        self.af_repair_thr_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        rep_row.addWidget(self.af_repair_thr_cb)
        s1l.addLayout(rep_row)

        self.af_chk_witness = QCheckBox("👀 توقف بشري تلقائي لو لاعب واقف جنبك بيراقبك (Anti-Witness)")
        self.af_chk_witness.setChecked(True)
        self.af_chk_witness.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_witness)

        self.af_chk_mount = QCheckBox("🐎 ركوب ماونت تلقائي للتنقل السريع بين القطاعات والمخيمات")
        self.af_chk_mount.setChecked(True)
        self.af_chk_mount.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_mount)

        self.af_chk_vm = QCheckBox("🖥️ وضع VM / جهاز مخصص فقط (يسمح بالتشغيل المتواصل داخل VMware — سيبه مطفي على جهازك الأساسي)")
        self.af_chk_vm.setChecked(False)
        self.af_chk_vm.toggled.connect(self._sync_autofarm_cfg)
        s1l.addWidget(self.af_chk_vm)

        r4 = QHBoxLayout()
        r4.addWidget(QLabel("زرار المشي:"))
        self.af_btn_cb = QComboBox()
        self._af_btn_keys = ["right", "left"]
        self.af_btn_cb.addItems(["🖱️ كليك يمين (Classic)", "🖱️ كليك شمال (RTS)"])
        self.af_btn_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        r4.addWidget(self.af_btn_cb)

        r4.addWidget(QLabel("مدة الجلسة:"))
        self.af_lim_cb = QComboBox()
        self._af_lim_vals = [30, 45, 60, 90, 0]
        self.af_lim_cb.addItems(["30 دقيقة", "45 دقيقة", "60 دقيقة", "90 دقيقة", "مفتوح"])
        self.af_lim_cb.setCurrentIndex(2)
        self.af_lim_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        r4.addWidget(self.af_lim_cb)

        r4.addWidget(QLabel("سرعة الماوس:"))
        self.af_spd_cb = QComboBox()
        self._af_spd_vals = [0.85, 1.15, 1.45]
        self.af_spd_cb.addItems(["🐢 هادي", "👤 متوازن", "⚡ Pro سريع"])
        self.af_spd_cb.setCurrentIndex(2)
        self.af_spd_cb.currentIndexChanged.connect(self._sync_autofarm_cfg)
        r4.addWidget(self.af_spd_cb)
        s1l.addLayout(r4)

        r_gf = QHBoxLayout()
        r_gf.addWidget(QLabel("📂 ملفات اللعبة الأصلية (Launcher):"))
        self.af_gdir_ed = QLineEdit()
        self.af_gdir_ed.setPlaceholderText("تلقائي: C:\Program Files (x86)\AlbionOnline\game (أو اختار الفولدر)")
        self.af_gdir_ed.editingFinished.connect(self._sync_autofarm_cfg)
        r_gf.addWidget(self.af_gdir_ed, 2)
        b_pick_gd = QPushButton("📁 اختيار")
        b_pick_gd.setObjectName("QuickPill")
        b_pick_gd.clicked.connect(self._browse_albion_game_dir)
        b_scan_gd = QPushButton("🔍 فحص الآن")
        b_scan_gd.setObjectName("QuickPill")
        b_scan_gd.clicked.connect(self._rescan_albion_game_files)
        r_gf.addWidget(b_pick_gd)
        r_gf.addWidget(b_scan_gd)
        s1l.addLayout(r_gf)
        self.af_gfiles_lbl = QLabel("📂 فحص تلقائي لفولدر Albion Online Launcher جاري في الخلفية...")
        self.af_gfiles_lbl.setWordWrap(True)
        self.af_gfiles_lbl.setStyleSheet("color: #7DD3FC; font-size: 10.8px; font-weight: 800;")
        s1l.addWidget(self.af_gfiles_lbl)

        r_hw = QHBoxLayout()
        r_hw.addWidget(QLabel("📡 Discord Webhook:"))
        self.af_discord_ed = QLineEdit()
        self.af_discord_ed.setPlaceholderText("اختياري: رابط Webhook لتقارير الموبايل والتنبيهات...")
        self.af_discord_ed.editingFinished.connect(self._sync_autofarm_cfg)
        r_hw.addWidget(self.af_discord_ed, 2)
        r_hw.addWidget(QLabel("🔌 Arduino HID:"))
        self.af_com_ed = QLineEdit()
        self.af_com_ed.setPlaceholderText("مثال: COM5")
        self.af_com_ed.setFixedWidth(110)
        self.af_com_ed.editingFinished.connect(self._sync_autofarm_cfg)
        r_hw.addWidget(self.af_com_ed)
        s1l.addLayout(r_hw)
        sl.addWidget(cs1)
        sl.addStretch()
        sc_s.setWidget(ws)
        self.af_subtabs.addTab(sc_s, "⚡ Pro Scripts & الأمان")

        # ================= SUBTAB 5: 🪲 LIVE ERROR & FLIGHT-RECORDER HUB =================
        w_err = QWidget()
        el = QVBoxLayout(w_err)
        el.setContentsMargins(10, 10, 10, 10)
        el.setSpacing(8)

        eh = QHBoxLayout()
        self.af_err_summary_lbl = QLabel("🪲 سجل الأخطاء وحركة البوت الحية (Flight Recorder — 0 أخطاء)")
        self.af_err_summary_lbl.setStyleSheet("color: #FDE047; font-weight: 900; font-size: 12.2px;")
        eh.addWidget(self.af_err_summary_lbl, 1)
        b_copy_err = QPushButton("📋 نسخ تقرير الأخطاء والتشخيص كامل (Copy-Paste)")
        b_copy_err.setStyleSheet("background:#0284C7; color:#FFFFFF; border:1.5px solid #38BDF8; border-radius:7px; padding:6px 14px; font-weight:900; font-size:11.8px;")
        b_copy_err.clicked.connect(self._export_full_xray_report)
        eh.addWidget(b_copy_err)
        b_clr_err = QPushButton("🧹 مسح السجل")
        b_clr_err.setObjectName("QuickPill")
        b_clr_err.clicked.connect(lambda: (DIAG.clear(), self._refresh_diag_console()))
        eh.addWidget(b_clr_err)
        el.addLayout(eh)

        self.af_diag_console = QPlainTextEdit()
        self.af_diag_console.setReadOnly(True)
        self.af_diag_console.setStyleSheet("background:#0B1120; color:#E2E8F0; border:1px solid #334155; border-radius:8px; font-family: Consolas, monospace; font-size: 11px; padding: 6px;")
        self.af_diag_console.setPlaceholderText("هنا هيظهر أي خطأ في البرنامج + كل حركة بيعملها الأوتو فارم والخريطة والماونت بالثانية عشان تعمل Copy-Paste وتبعتهولي...")
        el.addWidget(self.af_diag_console, 1)

        self.af_subtabs.addTab(w_err, "🪲 سجل الأخطاء والتقارير")

        lay.addWidget(self.af_subtabs, 1)
        return root_w

    def _on_native_gamedata_ready(self, gf_reader):
        """Injects decoded native Albion harvestable respawn timers into live GameDatabases (zero UI block!)."""
        try:
            if gf_reader.harvestables_meta:
                with self.db.lock:
                    for item in gf_reader.harvestables_meta.values():
                        rk, tr, rsp = item.get("kind"), int(item.get("tier") or 0), float(item.get("respawn_sec") or 0)
                        if rk and tr >= 2 and rsp >= 20.0:
                            self.db.respawn_table[(rk, tr)] = rsp
            self._emit_log_safe(f"[GAME-DATA] {gf_reader.status_text}")
        except Exception:
            pass

    def _export_full_xray_report(self):
        """Generates a crisp, pasteable 100% diagnostic X-Ray report (saves to logs/ AND copies to clipboard!)."""
        try:
            with self.state.lock:
                top_evs = sorted(self.state.xray_ev_counts.items(), key=lambda kv: kv[1], reverse=True)[:12]
                top_ops = sorted(self.state.xray_op_counts.items(), key=lambda kv: kv[1], reverse=True)[:10]
                tot_p = int(self.state.packet_stats.get("total", 0))
                z_str = f"{self.state.zone_name} ({self.state.zone_id}, T{self.state.zone_tier}, {self.state.zone_pvp})"
                lp_str = f"({self.state.lp_x:.1f}, {self.state.lp_y:.1f}) spd={self.state.lp_speed:.1f} mounted={self.state.self_mounted}"
                cnt_str = f"mobs={len(self.state.mobs)} res={len(self.state.harvestables)} players={len(self.state.players)} fish={len(self.state.fishing)}"
                eid_s = str(self.state.self_entity_id)
                ws_ok = bool(self.state.ws_connected_ok)
                samples = dict(self.state.xray_samples)
            af_snap = self.autofarm.get_snapshot() if hasattr(self, "autofarm") else {}
            gf = self.autofarm.game_files if hasattr(self, "autofarm") else None
            win_r = get_albion_window_rect()
            lines = [
                f"=== VENDETTA v{APP_VERSION} X-RAY DIAGNOSTIC ===",
                f"BASE={BASE} | Frozen={getattr(sys, 'frozen', False)}",
                f"EnginePort({ENGINE_PORT})={is_port_open(ENGINE_PORT)} | WS_OK={ws_ok} | TotalPkts={tot_p}",
                f"AlbionWin={win_r} | SelfEID={eid_s} | Zone={z_str}",
                f"LP={lp_str} | MinDur={getattr(self.state, 'self_min_durability_pct', 100.0):.0f}% | RepairStations={len(getattr(self.state, 'repair_stations', {}))} | LiveEntities: {cnt_str}",
                f"AutoFarm: run={af_snap.get('running')} mode={af_snap.get('mode')} fsm={af_snap.get('fsm_state')} A*={af_snap.get('astar_loaded')} cal={af_snap.get('raycast_calibrated')}({af_snap.get('raycast_err_px')}px)",
                f"GameFiles: dir={gf.game_dir if gf else None} | clusters={gf.indexed_count if gf else 0} | mobs={len(gf.mobs_meta) if gf else 0} spells={len(gf.spells_meta) if gf else 0} items={len(gf.items_meta) if gf else 0}",
                f"DecodeDiag: {json.dumps(gf.decode_diag if gf else {}, ensure_ascii=False)}",
                f"TopOpCodes: {top_ops}",
                f"TopEvCodes: {top_evs}",
                f"PacketSamples: {json.dumps(samples, ensure_ascii=False)}",
            ]
            rep_txt = DIAG.format_full_report(header_lines=lines, max_ev=45, max_err=25)
            (BASE / "logs").mkdir(exist_ok=True)
            out_p = BASE / "logs" / "VENDETTA_XRAY_REPORT.txt"
            out_p.write_text(rep_txt, encoding="utf-8")
            QApplication.clipboard().setText(rep_txt)
            self.append_log(f"[X-RAY] ✅ تم نسخ تقرير الفحص والأخطاء الكامل للحافظة وحفظه في: {out_p}")
            self.state.trigger_banner("📋 تم نسخ تقرير الأخطاء والـ Flight Recorder للحافظة! اعمل Ctrl+V وابعتهولي!", "#0284C7", 920, flash=False)
        except Exception as e:
            DIAG.record_error("XRAY_EXPORT", str(e))
            self.append_log(f"[X-RAY] ❌ خطأ: {e}")

    def _maybe_zero_gate_zone_sync(self, force: bool = False):
        """v59.1 ZERO-GATE EXACT ZONE DETECTOR: if user opened VenDetta mid-map (Portal or Black Zone)
        without crossing a gate yet, reads Albion's bottom-right minimap zone label and locks the exact map!"""
        now_zg = time.time()
        with self.state.lock:
            if self.state.demo_mode and not force:
                return
            need_z = force or (not bool(self.state.zone_live_verified))
            last_t = float(getattr(self.state, "_last_zerogate_ocr_ts", 0.0))
        if (not need_z) or ((not force) and (now_zg - last_t) < 6.0) or getattr(self, "_zg_sync_busy", False):
            return
        if (not force) and (not is_albion_foreground(own_titles=())):
            return
        win_r = get_albion_window_rect()
        if not win_r:
            if force:
                self.state.trigger_banner("⚠️ افتح نافذة لعبة Albion Online أولاً ثم اضغط تحديث الماب!", "#D97706", 0, flash=False)
            return
        with self.state.lock:
            self.state._last_zerogate_ocr_ts = now_zg
        self._zg_sync_busy = True

        def _zg_worker(rect, is_f):
            try:
                res = read_minimap_zone_and_char_ocr(rect)
                z_txt = res.get("zone_text", "")
                if z_txt:
                    matched = self.state.db.find_zone_id_by_name(z_txt)
                    if matched:
                        mz_id, mz_nm = matched
                        with self.state.lock:
                            still_needed = is_f or (not bool(self.state.zone_live_verified))
                        if still_needed:
                            if is_f and self.state.demo_mode:
                                self.state.start_demo_mode(False)
                            self.state.set_zone(mz_id, preserve_entities=True)
                            DIAG.record_event("ZERO_GATE", f"✅ Exact zone locked '{mz_nm}' ({mz_id}) from minimap ('{z_txt}')")
                            self.state.log_signal.emit(f"[ZERO-GATE] ✅ تم التعرف تلقائياً على الماب '{mz_nm}' ({mz_id})!")
                            if is_f:
                                self.state.trigger_banner(f"🗺️ تم قفل الماب الحقيقية: {mz_nm} ({mz_id}) 1:1 ✅", "#15803D", 0, flash=False)
                    elif is_f:
                        self.state.trigger_banner(f"⚠️ لم نتمكن من مطابقة اسم الماب ('{z_txt}') — اعبر بوابة ماب ليتم قفلها 100%", "#D97706", 0, flash=False)
                elif is_f:
                    self.state.trigger_banner("⚠️ تأكد إن المينيماب أسفل يمين اللعبة ظاهر بوضوح ثم جرب تاني!", "#D97706", 0, flash=False)
            except Exception as zg_e:
                DIAG.capture_exc("ZERO_GATE_OCR", zg_e)
            finally:
                self._zg_sync_busy = False

        threading.Thread(target=_zg_worker, args=(win_r, force), name="ZeroGateOCR", daemon=True).start()

    def _refresh_diag_console(self):
        if not hasattr(self, "af_diag_console"):
            return
        snap_d = DIAG.get_snapshot()
        ec = snap_d["error_count"]
        evs = snap_d["events"]
        if hasattr(self, "af_err_summary_lbl"):
            col_e = "#F87171" if ec > 0 else "#4ADE80"
            self.af_err_summary_lbl.setStyleSheet(f"color: {col_e}; font-weight: 900; font-size: 12.2px;")
            self.af_err_summary_lbl.setText(f"🪲 سجل الأخطاء وحركة البوت الحية — الأخطاء: {ec} • الأحداث المسجلة: {len(evs)}")
        txt_d = "\n".join(evs[-60:]) if evs else "✅ لا توجد أخطاء حتى الآن — شغّل التجميع أو اضغط N وهتشوف كل خطوة بتتسجل هنا لحظياً."
        if self.af_diag_console.toPlainText() != txt_d:
            self.af_diag_console.setPlainText(txt_d)
            sb = self.af_diag_console.verticalScrollBar()
            if sb:
                sb.setValue(sb.maximum())
        try:
            pass
        except Exception as e:
            self.append_log(f"[X-RAY] ❌ خطأ: {e}")

    def _run_manual_clean_slate(self):
        if hasattr(self, "autofarm") and self.autofarm.running:
            self.autofarm.stop("تنظيف شامل")
        res = clean_stale_update_data(BASE, target_version=APP_VERSION, force=True, preserve_user_prefs=True, clean_build_artifacts=True)
        if hasattr(self, "autofarm"):
            self.autofarm.raycast_cal.reset()
            self.autofarm.navigator.reset()
            self._rescan_albion_game_files()
        msg = f"🧹 تم تنظيف {res.get('removed_count', 0)} ملف/كاش قديم بنجاح — البرنامج الآن نظيف 100% وجاري إعادة قراءة ملفات اللعبة!"
        self.append_log(f"[CLEANER] {msg}")
        self.state.trigger_banner(msg, "#0284C7", 860, flash=False)

    def _browse_albion_game_dir(self):
        d = QFileDialog.getExistingDirectory(self, "اختر فولدر لعبة Albion Online (اللي جواه Albion-Online_Data)")
        if d:
            self.af_gdir_ed.setText(d)
            self._rescan_albion_game_files()

    def _rescan_albion_game_files(self):
        if not hasattr(self, "autofarm"):
            return
        gd = self.af_gdir_ed.text().strip() if hasattr(self, "af_gdir_ed") else ""
        if hasattr(self, "af_gfiles_lbl"):
            self.af_gfiles_lbl.setText("⏳ جاري فحص فولدر اللعبة في الخلفية (بدون تجميد)...")
        def _bg_scan():
            res = self.autofarm.game_files.scan_game_installation(gd)
            self.autofarm.navigator.zone_id = ""
            if res.get("found") and res.get("game_dir") and not gd:
                QTimer.singleShot(10, lambda p=res["game_dir"]: self.af_gdir_ed.setText(p) if hasattr(self, "af_gdir_ed") else None)
        threading.Thread(target=_bg_scan, daemon=True).start()

    def _focus_single_resource(self, kind_key: str):
        for rk, cb in self._af_res_chks.items():
            cb.blockSignals(True)
            cb.setChecked(True if kind_key == "all" else (rk == kind_key))
            cb.blockSignals(False)
        if hasattr(self, "af_chk_gather_living"):
            self.af_chk_gather_living.blockSignals(True)
            self.af_chk_gather_living.setChecked(kind_key in ("hide", "all"))
            self.af_chk_gather_living.blockSignals(False)
        self._sync_autofarm_cfg()
        lbl_m = {"fiber": "🌿 فايبر بس", "hide": "🦌 جلد بس", "log": "🪵 خشب بس", "ore": "⛏️ أور بس", "rock": "🪨 حجر بس", "all": "🔥 كل الموارد"}.get(kind_key, kind_key)
        self.state.trigger_banner(f"⚡ تركيز تجميع سريع: {lbl_m} — جاهز للانطلاق!", "#15803D", 720, flash=False)

    def _launch_autofarm_mode(self, mode_key: str):
        if mode_key in self._af_mode_keys:
            self.af_mode_cb.setCurrentIndex(self._af_mode_keys.index(mode_key))
        self._sync_autofarm_cfg()
        if hasattr(self, "autofarm"):
            if self.autofarm.running:
                self.autofarm.stop("تبديل الوضع")
            self.autofarm.start()
            self._update_autofarm_ui()

    def _sync_autofarm_cfg(self, *_):
        if not hasattr(self, "autofarm") or not hasattr(self, "af_mode_cb"):
            return
        kinds = [k for k, cb in self._af_res_chks.items() if cb.isChecked()] or ["hide", "fiber", "ore", "log", "rock"]
        min_t = self._af_min_tier_vals[self.af_tier_cb.currentIndex()]
        max_t = max(min_t, self._af_max_tier_vals[self.af_max_tier_cb.currentIndex()])
        self.autofarm.update_cfg(
            mode=self._af_mode_keys[self.af_mode_cb.currentIndex()],
            farm_scope=self._af_scope_keys[self.af_scope_cb.currentIndex()],
            anchor_radius=self._af_anchor_rad_vals[self.af_anchor_rad_cb.currentIndex()],
            angler_stationary=self.af_chk_fish_stay.isChecked(),
            angler_pull_strength=self._af_fish_str_keys[self.af_fish_str_cb.currentIndex()],
            albion_game_dir=self.af_gdir_ed.text().strip(),
            weapon_profile=self._af_wep_keys[self.af_wep_cb.currentIndex()],
            combat_style=self._af_style_keys[self.af_style_cb.currentIndex()],
            move_button=self._af_btn_keys[self.af_btn_cb.currentIndex()],
            res_kinds=kinds,
            min_res_tier=min_t,
            max_res_tier=max_t,
            gather_tool_cap=self._af_tool_cap_vals[self.af_tool_cap_cb.currentIndex()],
            gather_ench_only_below=self._af_ench_below_vals[self.af_ench_below_cb.currentIndex()],
            gather_min_charges=self._af_min_ch_vals[self.af_min_ch_cb.currentIndex()],
            gather_auto_zone_tier=self.af_chk_auto_zt.isChecked(),
            gather_turbo_speed=self.af_chk_turbo_gath.isChecked(),
            gather_avoid_mobs=self.af_chk_avoid_mobs.isChecked(),
            sync_radar_with_gather=self.af_chk_sync_radar.isChecked(),
            auto_capture_real_map=self.af_chk_auto_n_map.isChecked(),
            gather_full_map_sweep=self.af_chk_full_sweep.isChecked(),
            gather_living_mobs=self.af_chk_gather_living.isChecked(),
            gather_skinner_r=self.af_chk_skinner_r.isChecked(),
            gather_overweight_recall=self.af_chk_overweight.isChecked(),
            angler_shore_sweep=self.af_chk_shore.isChecked(),
            angler_pid_minigame=self.af_chk_pid.isChecked(),
            angler_auto_bait=self.af_chk_bait.isChecked(),
            angler_max_casts_spot=self._af_fish_casts_vals[self.af_fish_casts_cb.currentIndex()],
            allow_lethal_zones=not self.af_chk_safe_only.isChecked(),
            bz_zero_trust=self.af_chk_bz_zt.isChecked(),
            bz_deadman_switch=self.af_chk_deadman.isChecked(),
            mount_tether=self.af_chk_mount_tether.isChecked(),
            anti_leash=self.af_chk_anti_leash.isChecked(),
            hotspot_loop=self.af_chk_hotspot.isChecked(),
            hold_to_steer=self.af_chk_hold_steer.isChecked(),
            anti_steal=True,
            auto_dodge=self.af_chk_dodge.isChecked(),
            hp_bar_snap=self.af_chk_hpsnap.isChecked(),
            map_astar_nav=self.af_chk_astar.isChecked(),
            auto_loot=self.af_chk_loot.isChecked(),
            script_auto_reflect=self.af_chk_scripts.isChecked(),
            script_auto_purge=self.af_chk_scripts.isChecked(),
            script_auto_interrupt=self.af_chk_scripts.isChecked(),
            whisper_watchdog=self.af_chk_whisper.isChecked(),
            auto_recall_safety=self.af_chk_recall.isChecked(),
            auto_repair_enabled=self.af_chk_auto_repair.isChecked(),
            repair_city=self._af_repair_city_keys[self.af_repair_city_cb.currentIndex()],
            repair_durability_pct=self._af_repair_thr_vals[self.af_repair_thr_cb.currentIndex()],
            vm_mode=self.af_chk_vm.isChecked(),
            anti_witness_pause=self.af_chk_witness.isChecked(),
            auto_mount_far=self.af_chk_mount.isChecked(),
            auto_eat_food=self.af_chk_food.isChecked(),
            session_limit_min=self._af_lim_vals[self.af_lim_cb.currentIndex()],
            human_speed=self._af_spd_vals[self.af_spd_cb.currentIndex()],
            max_mob_hp=self._af_hp_vals[self.af_hp_cb.currentIndex()],
            discord_webhook=self.af_discord_ed.text().strip(),
            arduino_com_port=self.af_com_ed.text().strip(),
        )
        # Immediately mirror Gatherer tier & resource filter onto Radar overlay when sync is ON!
        with self.state.lock:
            self.state.cfg["bz_zero_trust"] = self.af_chk_bz_zt.isChecked()
            self.state.cfg["bz_deadman_switch"] = self.af_chk_deadman.isChecked()
            self.state.cfg["ally_whitelist"] = self.af_ally_ed.text().strip()
        if self.af_chk_sync_radar.isChecked() and self._af_mode_keys[self.af_mode_cb.currentIndex()] == "gather":
            with self.state.lock:
                self.state.cfg["min_tier"] = min_t
                self.state.cfg["max_tier"] = max_t
                for rk_s in ("hide", "fiber", "ore", "log", "rock"):
                    self.state.cfg[f"res_{rk_s}"] = (rk_s in kinds)
            if hasattr(self, "overlay"):
                self.overlay.update()

    def toggle_autofarm(self):
        if not hasattr(self, "autofarm"):
            return
        self._sync_autofarm_cfg()
        if self.autofarm.running:
            self.stop_autofarm("تم الإيقاف")
        else:
            self.autofarm.start()
            self._update_autofarm_ui()

    def stop_autofarm(self, reason: str = "تم الإيقاف"):
        if hasattr(self, "autofarm"):
            self.autofarm.stop(reason)
            self._update_autofarm_ui()

    def _update_autofarm_ui(self):
        if not hasattr(self, "autofarm") or not hasattr(self, "af_status_lbl"):
            return
        snap = self.autofarm.get_snapshot()
        run = snap["running"]
        self.af_status_lbl.setText(snap["status"])
        st = snap["stats"]
        em, es = divmod(snap["elapsed_sec"], 60)
        hp_p = int(getattr(self.state, "self_hp_pct", 100.0))
        fsm_s = snap.get("fsm_state", "IDLE")
        mp_p = int(snap.get("mana_pct", 100.0))
        m_st = "🐎راكب" if snap.get("true_mounted") else "🦶نازل"
        cov_p = snap.get("sweep_pct", 0)
        n_hr = snap.get("nodes_per_hr", 0)
        f_hr = snap.get("fish_per_hr", 0)
        hid_s = " • 🔌HID✅" if snap.get("hid_connected") else ""
        gf_s = " • 📂GameFiles✅" if snap.get("game_files_found") else ""
        cal_s = f" • 🎯دقة:{snap.get('raycast_err_px', 0):.0f}px✅" if snap.get("raycast_calibrated") else f" • 🎯معايرة:{snap.get('raycast_samples', 0)}/6"
        if hasattr(self, "af_gfiles_lbl") and snap.get("game_files_status"):
            self.af_gfiles_lbl.setText(snap["game_files_status"])
        r_seen = snap.get("res_seen", 0)
        r_mat = snap.get("res_matched", 0)
        w_ic = "🌊ميّه✅" if snap.get("water_on_screen") else "🌊—"
        mp_srv = int(self.state.self_mana_pct if getattr(self.state, "self_mana_pct", -1) >= 0 else snap.get("mana_pct", 100))
        mhp_p = int(getattr(self.state, "self_mount_hp_pct", 100.0))
        cbt_s = "🔥قتال" if (getattr(self.state, "self_in_combat_pve", False) or getattr(self.state, "self_in_combat_pvp", False)) else "🟢هادئ"
        tools_m = getattr(self.state, "self_tools_tier", {}) or {}
        t_str = (" • 🛠️" + "/".join(f"{k[0].upper()}{v}" for k, v in sorted(tools_m.items()) if v)) if tools_m else ""
        err_n = DIAG.error_count
        err_tag = f" • ❌أخطاء:{err_n}" if err_n > 0 else ""
        self.af_stats_lbl.setText(
            f"[{fsm_s}] ⛏️ {st['nodes']} ({n_hr}/hr • {r_mat}/{r_seen}) • 🎣 {st.get('fish', 0)} ({w_ic}) • ⚔️ {st['kills']} • {m_st}({mhp_p}%) • {cbt_s} • ❤️ {hp_p}% 💧 {mp_srv}%{t_str}{cal_s}{gf_s}{err_tag}{hid_s} • ⏱️ {em:02d}:{es:02d}"
        )
        self._refresh_diag_console()
        self._maybe_zero_gate_zone_sync()
        self._refresh_zvz_ui_state()
        # v53.2 UNIVERSAL BZ RADAR DEAD-MAN ALARM (works even when AutoFarm is OFF / Radar-Only Mode!)
        if self.state.cfg.get("bz_deadman_switch", True) and not self.state.demo_mode:
            now_dm = time.time()
            with self.state.lock:
                eff_dm = self.state.get_effective_pvp()
                ws_dm = bool(getattr(self.state, "ws_connected_ok", False))
                lpkt_dm = float(getattr(self.state, "last_ws_pkt_ts", 0.0))
            zone_age_dm = now_dm - float(getattr(self.state, "zone_enter_ts", 0.0))
            if eff_dm in ("red", "black") and lpkt_dm > 0.0 and zone_age_dm >= 12.0 and ((not ws_dm) or (now_dm - lpkt_dm) >= 15.0):
                if (now_dm - getattr(self, "_last_radar_deadman_ts", 0.0)) >= 20.0:
                    self._last_radar_deadman_ts = now_dm
                    self.state.trigger_banner(
                        "🚨 تنبيه مهم: اتصال الرادار فصل ثواني — خليك على حصانك!",
                        "#DC2626", 920, detail="افحص SovereignEngine لو الاتصال مارجعش أخضر!",
                        voice_phrase="Radar disconnected, stay mounted",
                        priority="critical", chime_kind="dismount", voice_cat="deadman",
                    )
        if run:
            self.btn_af_start.setText("⏹️ إيقاف [END]")
            self.btn_af_start.setStyleSheet("background:#991B1B; color:#FFFFFF; border:1.5px solid #EF4444; border-radius:8px; padding:6px 16px; font-weight:900; font-size:12.5px;")
            self.b_quick_af.setText("🤖 أوتو فارم: شغّال 🟢")
            self.b_quick_af.setStyleSheet("background:#14532D; color:#FFFFFF; border:1px solid #4ADE80; border-radius:6px; padding:4px 10px; font-weight:900; font-size:11px;")
        else:
            self.btn_af_start.setText("▶️ تشغيل")
            self.btn_af_start.setStyleSheet("background:#15803D; color:#FFFFFF; border:1.5px solid #4ADE80; border-radius:8px; padding:6px 16px; font-weight:900; font-size:12.5px;")
            self.b_quick_af.setText("🤖 أوتو فارم: متوقف")
            self.b_quick_af.setStyleSheet("background:#0F172A; color:#38BDF8; border:1px solid #0284C7; border-radius:6px; padding:4px 10px; font-weight:900; font-size:11px;")

    def _build_tab_armory_market(self) -> QWidget:
        """v24.0 Visual Builds Armory (REAL Albion Item Icons + Skills + Passives + Market Copy) + Live Refining Sniper!"""
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)

        # Top Section: Live In-Game Market & Refining Sniper
        c_mk = QFrame()
        c_mk.setObjectName("Card")
        ml = QVBoxLayout(c_mk)
        ml.setContentsMargins(14, 10, 14, 10)
        mh = QHBoxLayout()
        mt = QLabel("📈 قنّاص السوق والتكرير الحي (يلقط أسعار الماركت أوتوماتيك أول ما تفتحه في اللعبة)")
        mt.setStyleSheet("color: #FACC15; font-weight: 900; font-size: 12.5px;")
        mh.addWidget(mt, 1)
        b_ref_mk = QPushButton("🔄 تحديث الأسعار")
        b_ref_mk.setObjectName("SecBtn")
        b_ref_mk.clicked.connect(self.refresh_armory_and_market_ui)
        mh.addWidget(b_ref_mk)
        ml.addLayout(mh)
        self.mk_summary_lbl = QLabel("جاري تجهيز تحليل السوق والتكرير...")
        self.mk_summary_lbl.setWordWrap(True)
        self.mk_summary_lbl.setStyleSheet("color: #E2E8F0; font-size: 11.5px; font-weight: 700;")
        ml.addWidget(self.mk_summary_lbl)
        lay.addWidget(c_mk)

        # Armory Filter Bar
        c_flt = QFrame()
        c_flt.setObjectName("Card")
        fl = QHBoxLayout(c_flt)
        fl.setContentsMargins(12, 8, 12, 8)
        fl.addWidget(QLabel("⚔️ مكتبة أسلحة وبيلدات ألبيون (بصور القطع + Skills + Passives):"))
        self.arm_filter_cb = QComboBox()
        self.arm_filter_cb.setMinimumHeight(28)
        self._arm_filter_keys = ["auto", "fame", "mists", "gather", "pvp", "all"]
        self.arm_filter_cb.addItems([
            "🔥 الأنسب لفلوسي ووضعي دلوقتي (تلقائي)",
            "⚔️ فيم صاروخي (Axes / Swords / Nature / Xbow)",
            "🌫️ Mists & Knightfall Abbey (Bows / Spear / Bloodletter / Prowling)",
            "⛏️ تجميع + هروب مضمون 99%",
            "🎯 PvP / 1v1 (Cursed / Fire / Carving / Bear Paws)",
            "✨ عرض كل الأسلحة والبيلدات (14 بيلد — تغيير جو)",
        ])
        self.arm_filter_cb.currentIndexChanged.connect(lambda _: self.refresh_armory_and_market_ui())
        fl.addWidget(self.arm_filter_cb, 1)
        lay.addWidget(c_flt)

        # Dynamic Builds Container
        self.armory_list_lay = QVBoxLayout()
        self.armory_list_lay.setSpacing(8)
        self.armory_list_lay.addStretch()
        lay.addLayout(self.armory_list_lay)

        sc.setWidget(w)
        QTimer.singleShot(800, self.refresh_armory_and_market_ui)
        return sc

    def refresh_armory_and_market_ui(self):
        if not hasattr(self, "armory_list_lay"):
            return
        with self.state.lock:
            sil = self.state.self_silver
            sil_ok = self.state.self_silver_known
            foc = self.state.self_focus
            fm = str(self.state.cfg.get("focus_mode", "dual"))
            ip_v = self.state.self_own_ip or int(self.state.cfg.get("my_ip", 900))
        self.mk_summary_lbl.setText(self.state.market_refiner.get_summary_text(silver=sil, focus=foc))

        while self.armory_list_lay.count() > 1:
            it = self.armory_list_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        fkey = self._arm_filter_keys[self.arm_filter_cb.currentIndex()] if hasattr(self, "arm_filter_cb") else "auto"
        builds = SuperHeroBrain.get_builds_for_filter(sil, fkey, fm, ip_v, silver_known=sil_ok)
        for b in builds:
            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.setSpacing(5)

            top_r = QHBoxLayout()
            t_lbl = QLabel(f"<b style='color:#FACC15;font-size:13px;'>{b['title']}</b>  <span style='color:#38BDF8;font-size:11px;'>[{b['tree']} • {b['tier_tag']}]</span>  <span style='color:#4ADE80;font-size:11px;'>{b['fun_tag']}</span>")
            t_lbl.setWordWrap(True)
            top_r.addWidget(t_lbl, 1)
            shop_txt = " | ".join(nm for _, _, nm in b["slots"])
            b_cp = QPushButton("📋 نسخ الطقم للسوق")
            b_cp.setObjectName("CopyBtn")
            b_cp.clicked.connect(lambda checked=False, t=shop_txt: self.copy_ping(t))
            top_r.addWidget(b_cp)
            cl.addLayout(top_r)

            # REAL Visual Albion Item Icons Strip (clickable to copy individual item name for Market search!)
            icons_r = QHBoxLayout()
            icons_r.setSpacing(5)
            for sl_lbl, uid, en_name in b["slots"]:
                slot_box = QVBoxLayout()
                slot_box.setSpacing(2)
                btn_ic = QPushButton()
                btn_ic.setFixedSize(46, 46)
                btn_ic.setToolTip(f"{sl_lbl}: {en_name} — اضغط لنسخ الاسم للسوق مباشرة!")
                btn_ic.setStyleSheet("QPushButton{background:#120E19; border:1px solid #3B2846; border-radius:7px;} QPushButton:hover{border-color:#FACC15; background:#1F162B;}")
                pm = self.db.get_item_pixmap(uid, on_loaded_cb=lambda: QTimer.singleShot(250, self.refresh_armory_and_market_ui))
                if pm:
                    btn_ic.setIcon(QIcon(pm))
                    btn_ic.setIconSize(pm.scaled(38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation).size())
                else:
                    btn_ic.setText(sl_lbl[:3])
                btn_ic.clicked.connect(lambda checked=False, nm=en_name: self.copy_ping(nm))
                slot_box.addWidget(btn_ic, 0, Qt.AlignCenter)
                short_n = en_name.replace("Adept's ", "").replace("Journeyman's ", "").replace("Expert's ", "").replace("Master's ", "")[:11]
                nl = QLabel(short_n)
                nl.setAlignment(Qt.AlignCenter)
                nl.setStyleSheet("color:#CBD5E1; font-size:9.5px; font-weight:700;")
                slot_box.addWidget(nl)
                icons_r.addLayout(slot_box)
            icons_r.addStretch()
            cl.addLayout(icons_r)

            sk_lbl = QLabel(f"<b style='color:#38BDF8;'>⚡ Skills:</b> {b['skills']}<br><b style='color:#A855F7;'>🧩 Passives:</b> {b['passives']}")
            sk_lbl.setWordWrap(True)
            sk_lbl.setStyleSheet("font-size:11.5px; color:#F8FAFC;")
            cl.addWidget(sk_lbl)

            cb_lbl = QLabel(f"<b style='color:#4ADE80;'>🎮 Combo & طريقة اللعب:</b> {b['combo']}<br><span style='color:#CBD5E1;'>💡 {b['why']}</span>")
            cb_lbl.setWordWrap(True)
            cb_lbl.setStyleSheet("font-size:11.5px;")
            cl.addWidget(cb_lbl)

            self.armory_list_lay.insertWidget(self.armory_list_lay.count() - 1, card)

    def _build_tab_live_map(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(10)

        ctrl_scroll = QScrollArea()
        ctrl_scroll.setWidgetResizable(True)
        ctrl_scroll.setFrameShape(QFrame.NoFrame)
        ctrl_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        ctrl = QFrame()
        ctrl.setObjectName("Card")
        cl = QVBoxLayout(ctrl)
        cl.setContentsMargins(10, 10, 10, 10)
        cl.setSpacing(7)
        cl.addWidget(QLabel("🗺️ الخريطة والحركة والألوان (اسكرول لباقي الخيارات):"))

        rt = QHBoxLayout()
        rt.addWidget(QLabel("الألوان:"))
        cb_theme = QComboBox()
        cb_theme.setMinimumHeight(28)
        t_keys = ["midnight_comfort", "vendetta_crimson", "graphite_pro", "high_contrast", "royal_gold"]
        for tk in t_keys:
            cb_theme.addItem(THEMES[tk]["name"])
        cur_tk = self.state.cfg.get("color_theme", "midnight_comfort")
        cb_theme.setCurrentIndex(t_keys.index(cur_tk) if cur_tk in t_keys else 0)
        def _on_theme_change(i):
            tk = t_keys[i]
            self._set_cfg("color_theme", tk)
            self.setStyleSheet(build_stylesheet(tk))
            is_v = (tk == "vendetta_crimson")
            self.title_lbl.setStyleSheet(
                f"font-weight: 900; font-size: 13.5px; letter-spacing: 1.4px; color: {'#FF4D6D' if is_v else '#FCD34D'}; background: transparent;"
            )
            self.overlay.update()
            self.hud_banner.update()
        cb_theme.currentIndexChanged.connect(_on_theme_change)
        rt.addWidget(cb_theme, 1)
        cl.addLayout(rt)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("الشكل:"))
        cb_shape = QComboBox()
        cb_shape.setMinimumHeight(28)
        cb_shape.addItems(["⬜ مربع كلاسيك واسع (OpenRadar Pro ✅)", "⭕ دائري 360°", "◆ معيّن (Albion Diamond)"])
        sh_vals = ["square", "circle", "diamond"]
        cur_sh = self.state.cfg.get("shape", "square")
        cb_shape.setCurrentIndex(sh_vals.index(cur_sh) if cur_sh in sh_vals else 0)
        cb_shape.currentIndexChanged.connect(lambda i: self._set_cfg("shape", sh_vals[i]))
        r1.addWidget(cb_shape, 1)
        cl.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("الحركة:"))
        cb_cam = QComboBox()
        cb_cam.setMinimumHeight(28)
        cb_cam.addItems(["اللاعب في المنتصف والخريطة تتحرك (زي اللعبة)", "خريطة ثابتة واللاعب يتحرك عليها"])
        cb_cam.setCurrentIndex(0 if self.state.cfg["camera_mode"] == "player_center" else 1)
        cb_cam.currentIndexChanged.connect(lambda i: self._set_cfg("camera_mode", "player_center" if i == 0 else "fixed_map"))
        r2.addWidget(cb_cam, 1)
        cl.addLayout(r2)

        core_lbl = QLabel("🎯 المصفوفة مقفولة 1:1 على زاوية ألبيون الرسمية (+135° • FlipX) — صفر انحراف ✅")
        core_lbl.setStyleSheet("color: #86EFAC; font-weight: 800; font-size: 11px; padding: 3px 2px;")
        cl.addWidget(core_lbl)

        btn_pinpoint = QPushButton("🎯 ظبط الخريطة والموارد 1:1 (وضوح فائق + تصفير أي انحراف)")
        btn_pinpoint.setStyleSheet("background: #0F766E; color: #FFFFFF; border: 1.5px solid #5EEAD4; border-radius: 7px; padding: 7px; font-weight: 900; font-size: 11.5px;")
        def _apply_pinpoint_preset():
            with self.state.lock:
                self.state.cfg["map_angle"] = 135
                self.state.cfg["flip_x"] = True
                self.state.cfg["flip_map_y"] = False
                self.state.cfg["auto_self_align"] = False
                self.state.cfg["anti_overlap"] = False
                self.state.cfg["icon_scale"] = 1.12
                self.state.cfg["map_brightness"] = 0.86
                self.state.cfg["zoom"] = 0.92
                self.state.cfg["show_map_bg"] = True
                self.state.cfg["show_count"] = True
            self.state.evo.purge_instanced_zone_bounds()
            self.state.save_settings()
            self.overlay.update()
            self.state.trigger_banner("🎯 تم ظبط الخريطة 1:1 وتفعيل وضوح الموارد الفائق بدون أي دمج أو انحراف!", "#0F766E", 760, flash=False)
        btn_pinpoint.clicked.connect(_apply_pinpoint_preset)
        cl.addWidget(btn_pinpoint)

        self.maps_cnt_lbl = QLabel(f"🗺️ الكاش أوفلاين: {self.db.count_cached_maps()} خريطة  |  🛡️ {self.db.count_cached_items()} صورة لبس")
        self.maps_cnt_lbl.setStyleSheet("color: #7DD3FC; font-weight: 800; font-size: 11px; padding: 2px;")
        cl.addWidget(self.maps_cnt_lbl)

        map_fix_row = QHBoxLayout()
        b_zg_now = QPushButton("🔍 قفل الماب الحالية من اللعبة (بدون بوابة)")
        b_zg_now.setObjectName("CyanBtn")
        b_zg_now.clicked.connect(lambda: self._maybe_zero_gate_zone_sync(force=True))
        b_ref_map = QPushButton("🔄 إعادة تحميل صورة الماب الحالية")
        b_ref_map.setObjectName("SecBtn")
        def _on_refresh_cur_map():
            zid_c = self.state.zone_id
            if not zid_c:
                self._maybe_zero_gate_zone_sync(force=True)
                return
            self.db.clear_zone_map_cache(zid_c)
            self.overlay.update()
            self.state.trigger_banner(f"🔄 جاري إعادة تحميل خريطة {self.state.zone_name or zid_c} الأصلية HD...", "#0284C7", 0, flash=False)
        b_ref_map.clicked.connect(_on_refresh_cur_map)
        b_rot_bg = QPushButton(f"🔄 تدوير الخلفية ({int(self.state.cfg.get('map_bg_rot_deg', 270))}°)")
        b_rot_bg.setObjectName("SecBtn")
        def _on_rot_map_bg():
            nxt_r = (int(self.state.cfg.get("map_bg_rot_deg", 270)) + 90) % 360
            self._set_cfg("map_bg_rot_deg", nxt_r)
            b_rot_bg.setText(f"🔄 تدوير الخلفية ({nxt_r}°)")
            self.overlay.update()
            self.state.trigger_banner(f"🔄 تم تدوير صورة خلفية الخريطة إلى {nxt_r}° — قارنها بالمينيماب!", "#0284C7", 0, flash=False)
        b_rot_bg.clicked.connect(_on_rot_map_bg)
        b_flp_bg = QPushButton("🪞 عكس الخلفية")
        b_flp_bg.setObjectName("SecBtn")
        def _on_flp_map_bg():
            nf = not bool(self.state.cfg.get("map_bg_flip_x", False))
            self._set_cfg("map_bg_flip_x", nf)
            self.overlay.update()
            self.state.trigger_banner(f"🪞 عكس خلفية الخريطة: {'مفعّل' if nf else 'مغلق'}", "#0284C7", 0, flash=False)
        b_flp_bg.clicked.connect(_on_flp_map_bg)
        map_fix_row.addWidget(b_zg_now, 1)
        map_fix_row.addWidget(b_ref_map, 1)
        map_fix_row.addWidget(b_rot_bg, 1)
        map_fix_row.addWidget(b_flp_bg, 1)
        cl.addLayout(map_fix_row)

        b_dl_all = QPushButton("📥 تحميل كل خرائط وصور اللعبة الآن (خرائط + لبس + سبلات ✅)")
        b_dl_all.setObjectName("GoldBtn")
        b_dl_all.setToolTip("يسحب كل خرائط اللعبة من OpenRadar.exe لو موجود أو يحمّلها تلقائياً من GitHub الرسمي مرة واحدة للأبد!")
        def _download_all_maps():
            self.global_upd_bar.setVisible(True)
            self.global_upd_pbar.setValue(4)
            self.global_upd_lbl.setText("🗺️ جاري تجهيز وتحميل كل خرائط ألبيون الحقيقية...")
            self.db.download_all_maps_pack_async(
                progress_cb=lambda pct, msg: self.state.update_progress_signal.emit(pct, msg),
                done_cb=lambda cnt, msg: (
                    self.state.update_progress_signal.emit(100, msg),
                    self.state.log_signal.emit(f"[MAPS-PACK] {msg}"),
                    self.state.trigger_banner(msg, "#15803D" if cnt > 0 else "#D97706", 0, flash=False),
                ),
            )
        b_dl_all.clicked.connect(_download_all_maps)
        cl.addWidget(b_dl_all)

        map_row2 = QHBoxLayout()
        b_ext_maps = QPushButton("📦 اختر OpenRadar.exe")
        b_ext_maps.setObjectName("SecBtn")
        def _extract_from_exe():
            exe_p, _ = QFileDialog.getOpenFileName(self, "اختر ملف OpenRadar.exe", str(Path.home() / "Downloads"), "Executable (*.exe)")
            if not exe_p:
                return
            self.global_upd_bar.setVisible(True)
            self.global_upd_pbar.setValue(5)
            self.global_upd_lbl.setText("🗺️ جاري سحب خرائط ألبيون من OpenRadar.exe...")
            self.db.download_all_maps_pack_async(
                explicit_exe=exe_p,
                progress_cb=lambda pct, msg: self.state.update_progress_signal.emit(pct, msg),
                done_cb=lambda cnt, msg: (
                    self.state.update_progress_signal.emit(100, msg),
                    self.state.log_signal.emit(f"[MAPS-EXTRACT] {msg}"),
                    self.state.trigger_banner(msg, "#15803D" if cnt > 0 else "#D97706", 0, flash=False),
                ),
            )
        b_ext_maps.clicked.connect(_extract_from_exe)
        b_cap_map = QPushButton("📸 التقط خريطة الماب [F12]")
        b_cap_map.setObjectName("CyanBtn")
        b_cap_map.setToolTip("افتح خريطة الماب في اللعبة بحرف M واضغط F12 لحفظها كخريطة حقيقية 1:1 للأبد!")
        b_cap_map.clicked.connect(self.overlay.capture_current_zone_map_from_game)
        map_row2.addWidget(b_ext_maps)
        map_row2.addWidget(b_cap_map)
        cl.addLayout(map_row2)

        b_link_maps = QPushButton("📂 أو ربط فولدر Maps جاهز (لو عندك صور الخرائط)")
        b_link_maps.setObjectName("SecBtn")
        def _pick_maps_dir():
            d = QFileDialog.getExistingDirectory(self, "اختر فولدر Maps من OpenRadar", str(BASE))
            if d:
                cnt = self.db.set_custom_maps_dir(d)
                self._set_cfg("custom_maps_dir", d)
                self.maps_cnt_lbl.setText(f"🗺️ الكاش أوفلاين: {self.db.count_cached_maps()} خريطة  |  🛡️ {self.db.count_cached_items()} صورة لبس")
                self.state.trigger_banner(f"🗺️ تم ربط {cnt} خريطة أوفلاين من OpenRadar بنجاح!", "#15803D", 0, flash=False)
                self.overlay.update()
        b_link_maps.clicked.connect(_pick_maps_dir)
        cl.addWidget(b_link_maps)

        r4 = QHBoxLayout()
        r4.addWidget(QLabel("أمان المنطقة:"))
        cb_zm = QComboBox()
        cb_zm.setMinimumHeight(28)
        cb_zm.addItems([
            "🔄 تلقائي من الماب (موصى به)",
            "🔵 Safe Zone (مفيش جانكر ولا فريسة)",
            "🟡 Yellow Zone (PK فقط)",
            "🔴 Red Zone (PK قاتل)",
            "⚫ Black Zone (كامل الخطر والصيد)",
        ])
        zm_vals = ["auto", "safe", "yellow", "red", "black"]
        cur_zm = self.state.cfg.get("zone_mode_override", "auto")
        cb_zm.setCurrentIndex(zm_vals.index(cur_zm) if cur_zm in zm_vals else 0)
        def _on_zm(i):
            self._set_cfg("zone_mode_override", zm_vals[i])
            self.state.reclassify_all_players()
        cb_zm.currentIndexChanged.connect(_on_zm)
        r4.addWidget(cb_zm, 1)
        cl.addLayout(r4)

        self.rsz_lbl = QLabel(f"📏 حجم دائرة الرادار على الشاشة: {self.overlay.width()} px")
        cl.addWidget(self.rsz_lbl)
        s_rsz = QSlider(Qt.Horizontal)
        s_rsz.setRange(240, 660)
        s_rsz.setSingleStep(10)
        s_rsz.setValue(max(240, min(660, self.overlay.width())))
        def _on_radar_sz(v):
            self.rsz_lbl.setText(f"📏 حجم دائرة الرادار على الشاشة: {v} px")
            g = self.overlay.geometry()
            cx_o, cy_o = g.center().x(), g.center().y()
            self.overlay.setGeometry(max(0, cx_o - v // 2), max(0, cy_o - v // 2), v, v)
            self.overlay.save_layout()
        s_rsz.valueChanged.connect(_on_radar_sz)
        cl.addWidget(s_rsz)

        self.z_lbl = QLabel(f"🔍 الزوم: {int(self.state.cfg['zoom']*100)}%")
        cl.addWidget(self.z_lbl)
        self.z_slider = QSlider(Qt.Horizontal)
        self.z_slider.setRange(35, 240)
        self.z_slider.setValue(int(self.state.cfg["zoom"] * 100))
        self.z_slider.valueChanged.connect(self.on_zoom)
        cl.addWidget(self.z_slider)

        self.ic_lbl = QLabel(f"🖼️ حجم الصور والأيقونات: {int(self.state.cfg['icon_scale']*100)}%")
        cl.addWidget(self.ic_lbl)
        s_ic = QSlider(Qt.Horizontal)
        s_ic.setRange(70, 190)
        s_ic.setValue(int(self.state.cfg["icon_scale"] * 100))
        s_ic.valueChanged.connect(self.on_icon_scale)
        cl.addWidget(s_ic)

        self.op_lbl = QLabel(f"💧 شفافية الرادار: {int(self.state.cfg['opacity']*100)}%")
        cl.addWidget(self.op_lbl)
        s_op = QSlider(Qt.Horizontal)
        s_op.setRange(35, 100)
        s_op.setValue(int(self.state.cfg["opacity"] * 100))
        s_op.valueChanged.connect(self.on_opacity)
        cl.addWidget(s_op)

        self.mb_lbl = QLabel(f"☀️ وضوح خلفية الخريطة: {int(self.state.cfg.get('map_brightness', 0.92)*100)}%")
        cl.addWidget(self.mb_lbl)
        s_mb = QSlider(Qt.Horizontal)
        s_mb.setRange(25, 100)
        s_mb.setValue(int(self.state.cfg.get("map_brightness", 0.92) * 100))
        s_mb.valueChanged.connect(self.on_map_brightness)
        cl.addWidget(s_mb)

        for k, txt in (
            ("show_ingame_side_hud", "🖥️ لوحة اللاعبين ومكسب الطلعة على شاشة اللعبة (Monitor 1)"),
            ("glass_mode", "🪟 وضع الدمج الشفاف (يخفي صورة الخريطة)"),
            ("minimap_iso_squash", "💎 ضغط معيّن ألبيون الحقيقي (0.727 — تطابق 1:1 مع الطرق)"),
            ("auto_hide_on_alttab", "👻 إخفاء تلقائي للرادار عند Alt+Tab خارج اللعبة"),
            ("show_compact_threat_strip", "⚠️ شريط تنبيه جانكرز 85m أسفل الرادار (يعمل حتى مع تشفير الإحداثيات)"),
            ("show_resource_clusters", "✨ دوائر التجمعات المضيئة مع إجمالي السيلفر حول الموارد القريبة"),
            ("show_tracks", "🐾 إظهار آثار التتبع (Solo/Group Tracking Footprints)"),
            ("show_player_gear_icons", "🛡️ عرض صور أسلحة ولبس اللاعبين الحقيقية في بطاقات اللاعبين"),
            ("show_map_labels", "🏷️ إظهار اسم كل رمز بالعربي على الخريطة (ميست / صندوق / دنجن / سمك)"),
            ("calm_gatherer_callout", "⛏️ طمأنة هادية لما يكون اللي جنبك جازرر (بدل إنذار خطر)"),
            ("vendetta_radar_sweep", "🎭 شعاع المسح القرمزي وشعار VenDetta داخل الرادار"),
            ("show_map_bg", "🖼️ خلفية الخريطة الحقيقية + أرضية الـ Biome"),
            ("auto_sync_map_on_m", "📸 حفظ خريطة الماب 1:1 (بمعايرة السهم الأزرق) مرة واحدة فقط أول ما أفتح N — بدون أي تهنيج بعدها!"),
            ("show_native_cluster_terrain", "🗺️ رسم دوائر تضاريس cluster.bin فوق الخريطة (اختياري)"),
            ("show_target_guide", "🎯 شريط توجيه أفضل مورد وأفضل وحش فيم أسفل الرادار"),
            ("show_motion_trail", "✨ مسار حركتك الذهبي على الخريطة"),
            ("show_grid", "📐 شبكة حركة تكتيكية"),
            ("show_escape_route", "🛡️ مسار الهروب البرتقالي الذكي"),
            ("show_hitboxes", "⭕ دوائر الـ Hitbox ومدى المهارات"),
            ("show_ambush_heatmap", "🔴 خريطة الكمائن السابقة"),
            ("show_hotspots", "🗺️ خريطة أماكن الرزق + المسار الذهبي"),
            ("show_zone_memory", "🧠 ذاكرة الخريطة للموارد النادرة"),
        ):
            cl.addWidget(self._mk_chk(k, txt))
        cl.addStretch()
        ctrl_scroll.setWidget(ctrl)
        lay.addWidget(ctrl_scroll, 1)

        # Right: Live Solo Radar Feed (Gankers / Juicy Loot / Prey + 1-Click Copy Ping)
        pl_card = QFrame()
        pl_card.setObjectName("Card")
        pv = QVBoxLayout(pl_card)
        pv.setContentsMargins(10, 10, 10, 10)
        pv.addWidget(QLabel("👥 كشف اللاعبين للسولوا (جانكر / 💰 شنطة تقيلة / 🎯 صيدة / DPS / كول داون):"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.players_container = QWidget()
        self.players_lay = QVBoxLayout(self.players_container)
        self.players_lay.setContentsMargins(0, 0, 4, 0)
        self.players_lay.setSpacing(6)
        self.players_lay.addStretch()
        scroll.setWidget(self.players_container)
        pv.addWidget(scroll, 1)
        lay.addWidget(pl_card, 1)
        return w

    # ================= TAB 2: SURVIVAL, COMBAT IQ & STREAM-PROOF =================
    def _build_tab_survival_stream(self) -> QWidget:
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(8, 8, 8, 8)
        g.setSpacing(10)

        c1 = QFrame()
        c1.setObjectName("Card")
        l1 = QVBoxLayout(c1)
        l1.addWidget(QLabel("🛡️ وضع الاستريم والحماية (Stream-Proof Mode):"))
        l1.addWidget(self._mk_chk("stream_proof", "🎥 إخفاء الرادار والبانر عن OBS و Discord والـ Screenshots [F11]", lambda _: self.apply_stream_proof_all()))
        l1.addWidget(self._mk_chk("stream_hide_dashboard", "🕶️ إخفاء لوحة التحكم دي كمان عن البث والتصوير", lambda _: self.apply_stream_proof_all()))
        l1.addWidget(self._mk_chk("stream_mute_audio", "🔇 كتم الأصوات والتنبيهات الصوتية تلقائياً أثناء الاستريم"))
        l1.addWidget(self._mk_chk("smart_idle_fps", "⚡ وضع توفير المعالج (144 FPS نشط / 10 FPS عند السكون)"))

        l1.addSpacing(8)
        l1.addWidget(QLabel("🇪🇬 صوت مصري بشري 100% (اختياري — ElevenLabs أو صوتك الشخصي):"))
        el_row = QHBoxLayout()
        el_key_ed = QLineEdit(str(self.state.cfg.get("elevenlabs_api_key", "")))
        el_key_ed.setEchoMode(QLineEdit.Password)
        el_key_ed.setPlaceholderText("مفتاح ElevenLabs المجاني (اختياري — بيحفظ الصوت للأبد على جهازك)")
        def _on_el_key(t):
            self._set_cfg("elevenlabs_api_key", t.strip())
            self.state.audio.set_elevenlabs(t.strip(), self.state.cfg.get("elevenlabs_voice_id", ""))
        el_key_ed.textChanged.connect(_on_el_key)
        el_row.addWidget(el_key_ed, 1)
        b_open_mv = QPushButton("📂 فولدر صوتك")
        b_open_mv.setObjectName("SecBtn")
        b_open_mv.setToolTip("حط فيه ملفات بصوتك زي ganker.mp3 أو dismount.mp3 أو invis.mp3 وهتشتغل فوراً!")
        b_open_mv.clicked.connect(lambda: (self.state.audio.custom_voice_dir.mkdir(parents=True, exist_ok=True), os.startfile(str(self.state.audio.custom_voice_dir))) if os.name == "nt" else None)
        el_row.addWidget(b_open_mv)
        l1.addLayout(el_row)

        l1.addSpacing(6)
        l1.addWidget(QLabel("🔊 التنبيهات والـ HUD فوق اللعبة:"))
        for k, txt in (
            ("show_top_banner", "🚨 بانر تحذير ضخم أعلى شاشة اللعبة"),
            ("show_edge_flash", "🔴 وميض حواف الشاشة عند اقتراب جانكر"),
            ("sound_enabled", "🔔 صفارات التحذير التكتيكية"),
            ("zero_fps_drop_mode", "⚡ وضع حماية فريمات اللعبة (30Hz ناعم + أولوية CPU للعبة + 0 لاج على فريمات ألبيون!)"),
            ("show_screen_arrows", "🏹 أسهم اتجاهات الأعداء والهروب على حواف شاشة اللعبة (سهم منفصل لكل عدو!)"),
            ("show_jackpot_screen_arrows", "✨ أسهم الكنوز الكبرى على الشاشة (Abbey / Epic-Legendary Mist / Chests)"),
            ("notify_peaceful_passers", "⛏️ عرّفني بهدوء لو اللي معدي جازرينج أو لاعب عادي (بدون إنذار خطر!)"),
            ("silence_safe_zones", "🔇 كتم الصوت والتنبيهات تلقائياً في المدن والمناطق الآمنة (0 إزعاج في المدينة!)"),
            ("voice_callouts", "🗣️ توجيه صوتي إنجليزي واضح (أوفلاين 100% — تنبيه واحد لكل عدو)"),
        ):
            l1.addWidget(self._mk_chk(k, txt))
        l1.addStretch()
        g.addWidget(c1, 0, 0)

        c2 = QFrame()
        c2.setObjectName("Card")
        l2 = QVBoxLayout(c2)
        l2.addWidget(QLabel("☠️ درع البلاك زون اليدوي (0 كليكات — Uncatchable BZ v54.0):"))
        for k_bz, txt_bz in (
            ("bz_killboard_heat", "🔥 رادار الـ Killboard الحي (إنذار بقتلات مابك والمابات المجاورة + قفل البوابات الساخنة ❌)"),
            ("bz_stalker_alert", "🔭 كاشف الكشّاف المتتبّع (Stalker Alert لو نفس اللاعب ماشي وراك من بعيد)"),
            ("bz_fresh_footprints", "👣 أثر اللعيبة الحديث (نقط برتقالية لمكان موارد اتقطّعت من ثواني)"),
            ("bz_panic_clean", "⚡ تنظيف الرادار وقت الخطر (يخفي الزحمة ويسيب التهديدات والمخارج والـ Mists فقط)"),
            ("bz_mount_tether_ring", "🐎 دائرة أمان الحصان 9m (تقلب أحمر لو بعدت عنه أكتر من 7m)"),
            ("bz_mob_aggro_rings", "🔴 دوائر سحب الوحوش 12m (ممنوع تدخل Combat بالغلط وأنت بتجمع)"),
            ("show_mob_aoe_leash", "⚡ دوائر تفادي AoE الموبات + دائرة Leash البوس (26m) + علامة وحش مضروب"),
            ("show_smart_loot_route", "🗺️ مسار جمع الكنوز الذكي (1 ➔ 2 ➔ 3) + كاشف منافس التجميع + آمن تنزل"),
            ("auto_adapt_game_patches", "🩹 التكيف التلقائي مع أي تحديث جديد للعبة Albion (أكواد + داتا أوتوماتيك)"),
        ):
            l2.addWidget(self._mk_chk(k_bz, txt_bz))

        pie_row = QHBoxLayout()
        btn_pie = QPushButton("🥧 تشغيل / تجديد مؤقت Pork Pie (30 دقيقة)")
        btn_pie.setStyleSheet("background: #B45309; color: #FFFFFF; border: 1.5px solid #FDE047; border-radius: 7px; padding: 6px 10px; font-weight: 900; font-size: 11.5px;")
        btn_pie.clicked.connect(lambda: (self.state.bz_intel.start_pork_pie_timer(30.0), self.state.trigger_banner("🥧 تم تشغيل مؤقت Pork Pie (30:00) — هينبّهك قبل ما تخلص بدقيقتين!", "#D97706", 720, flash=False)))
        btn_pie_stop = QPushButton("إيقاف")
        btn_pie_stop.setMaximumWidth(64)
        btn_pie_stop.clicked.connect(lambda: self.state.bz_intel.stop_pork_pie_timer())
        pie_row.addWidget(btn_pie, 1)
        pie_row.addWidget(btn_pie_stop)
        l2.addLayout(pie_row)

        l2.addSpacing(6)
        l2.addWidget(QLabel("⚔️ ذكاء القتال والبقاء للسولوا (Combat IQ):"))
        for k, txt in (
            ("detect_players", "تفعيل كشف اللاعبين على الرادار"),
            ("show_enemy_cooldowns", "⏱️ عدّاد كول داون Purge و Boots و Undead Cape فوق الخصم"),
            ("show_dismount_timer", "🚨 عدّاد الـ 5 ثوانٍ لقفل مهارات الجانكر عند النزول من الماونت"),
            ("show_invis_ghost", "👻 كاشف الاختفاء وعلامة الشبح (Invis / Ambush)"),
            ("show_intercept_arrows", "➡️ أسهم توقع مسار الجانكر ووقت الوصول (ETA)"),
            ("show_zerg_blobs", "🔴 كاشف تجمّعات الـ Zerg Blobs من بعيد"),
            ("show_gate_camp_bubble", "🫧 كاشف كمين البوابة وعدّاد درع الـ Bubble"),
            ("show_chest_contested", "📦 تنبيه فوري لو لاعب بدأ يفتح صندوق قريب"),
            ("show_mount_up_alert", "🐎 تنبيه لحظة تجهيز الماونت للفريسة لتلحق تقطعه"),
            ("show_dps_meter", "⚡ حساب الـ DPS الحي للخصم (One-Shot vs Catch)"),
            ("show_juicy_loot", "💰 كاشف الشنطة التقيلة (Overweight / Juicy Loot)"),
        ):
            l2.addWidget(self._mk_chk(k, txt))

        ipr = QHBoxLayout()
        ipr.addWidget(QLabel("الـ IP بتاعك (لكشف الصيدة):"))
        ip_spin = QSpinBox()
        ip_spin.setRange(600, 2200)
        ip_spin.setSingleStep(50)
        ip_spin.setValue(int(self.state.cfg.get("my_ip", 1150)))
        ip_spin.valueChanged.connect(lambda v: self._set_cfg("my_ip", v))
        ipr.addWidget(ip_spin)
        l2.addLayout(ipr)

        l2.addWidget(QLabel("☠️ قائمة سوداء شخصية (أسماء جانكرز للتنبيه الفوري):"))
        bl_edit = QLineEdit(self.state.cfg.get("kos_blacklist", ""))
        bl_edit.setPlaceholderText("مثال: ShadowClaw_PK, Killer99")
        bl_edit.textChanged.connect(lambda t: self._set_cfg("kos_blacklist", t))
        l2.addWidget(bl_edit)
        l2.addStretch()
        g.addWidget(c2, 0, 1)
        return w

    # ================= TAB 3: SMART FAME HUNTER, RESOURCES, MISTS & CHESTS =================
    def _build_tab_fame_resources(self) -> QWidget:
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(8, 8, 8, 8)
        g.setSpacing(10)

        # Col 1: Smart Fame Farm Hunter
        c1 = QFrame()
        c1.setObjectName("Card")
        l1 = QVBoxLayout(c1)
        l1.addWidget(QLabel("⚡ صيّاد الفيم الذكي (لتطليع الأكونت بسرعة):"))
        for k, txt in (
            ("fame_hunter_mode", "🔥 تصنيف كفاءة الفيم (Fame/HP: S / A / Skip)"),
            ("show_fame_laser", "🎯 ليزر توجيه لأفضل وحش فيم آمن حولك"),
            ("show_aoe_clusters", "🌀 كاشف تجمّعات الـ AoE (3–6 وحوش)"),
            ("show_mobs", "إظهار الوحوش على الخريطة"),
            ("mob_mist_bosses", "🕷️ زعماء الميست (Spider / Dragon / Weaver / Griffin)"),
            ("mob_drones", "📦 Avalonian Treasure Drones"),
            ("mob_champion", "⭐ الوحوش المطورة (Champion) و Mini-Boss"),
            ("mob_normal", "👾 الوحوش العادية (Normal)"),
        ):
            l1.addWidget(self._mk_chk(k, txt))

        self.fm_lbl = QLabel(f"الحد الأدنى للفيم: {self.state.cfg['fame_min']:,}")
        l1.addWidget(self.fm_lbl)
        s_fm = QSlider(Qt.Horizontal)
        s_fm.setRange(0, 30000)
        s_fm.setSingleStep(500)
        s_fm.setValue(int(self.state.cfg.get("fame_min", 1500)))
        s_fm.valueChanged.connect(self._on_fame_min)
        l1.addWidget(s_fm)

        self.hp_lbl = QLabel(f"أقصى HP مناسب للـ Solo: {self.state.cfg['fame_max_hp']:,}")
        l1.addWidget(self.hp_lbl)
        s_hp = QSlider(Qt.Horizontal)
        s_hp.setRange(2000, 45000)
        s_hp.setSingleStep(1000)
        s_hp.setValue(int(self.state.cfg.get("fame_max_hp", 14000)))
        s_hp.valueChanged.connect(self._on_max_hp)
        l1.addWidget(s_hp)
        l1.addStretch()
        g.addWidget(c1, 0, 0)

        # Col 2: Resources + Chests + Mists + Dungeons
        c2 = QFrame()
        c2.setObjectName("Card")
        l2 = QVBoxLayout(c2)
        l2.addWidget(QLabel("💎 الموارد (بصورها الحقيقية PNG) والميستات والصناديق:"))

        self.ms_lbl = QLabel(f"💰 أقل قيمة سيلفر للمورد (فلتر السيلفر أولاً): {int(self.state.cfg.get('min_silver_value', 2500)):,} Silver")
        l2.addWidget(self.ms_lbl)
        s_ms = QSlider(Qt.Horizontal)
        s_ms.setRange(0, 25000)
        s_ms.setSingleStep(500)
        s_ms.setValue(int(self.state.cfg.get("min_silver_value", 2500)))
        def _on_min_silver(v):
            self.ms_lbl.setText(f"💰 أقل قيمة سيلفر للمورد (فلتر السيلفر أولاً): {v:,} Silver")
            self._set_cfg("min_silver_value", int(v))
        s_ms.valueChanged.connect(_on_min_silver)
        l2.addWidget(s_ms)
        l2.addWidget(self._mk_chk("pro_sniper_mode", "🎯 وضع القنّاص الاحترافي (تصغير .0 الرخيصة وإبراز الكنوز والفيم فقط)"))
        l2.addWidget(self._mk_chk("anti_overlap", "✨ منع تراكب الأيقونات وتجميع القريب منها (Zero Clutter)"))
        l2.addWidget(self._mk_chk("auto_scale_filters", "🧠 ضبط فلتر السيلفر والفيم تلقائياً حسب تير الماب (T4-T5 مقابل T6-T8)"))

        tr = QHBoxLayout()
        tr.addWidget(QLabel("أقل تير:"))
        self.tier_cb = QComboBox()
        self.tier_cb.addItems(["T1+", "T2+", "T3+", "T4+", "T5+", "T6+", "T7+", "T8 فقط"])
        self.tier_cb.setCurrentIndex(max(0, min(7, int(self.state.cfg.get("min_tier", 4)) - 1)))
        self.tier_cb.currentIndexChanged.connect(lambda i: self._set_cfg("min_tier", i + 1))
        tr.addWidget(self.tier_cb, 1)
        l2.addLayout(tr)

        rrow = QHBoxLayout()
        for k, txt in (("res_hide", "🦌جلد"), ("res_fiber", "🌿فايبر"), ("res_ore", "⛏️أور"), ("res_log", "🪵خشب"), ("res_rock", "🪨حجر")):
            rrow.addWidget(self._mk_chk(k, txt))
        l2.addLayout(rrow)

        erow = QHBoxLayout()
        for e in range(5):
            erow.addWidget(self._mk_chk(f"ench_{e}", f".{e}"))
        l2.addLayout(erow)

        for k, txt in (
            ("show_living_resources", "🦌 الموارد الحية (حيوانات الجلود ووحوش الموارد بصورها)"),
            ("show_res_names", "📝 كتابة اسم المورد بالعربي بجانب الرقم (جلد / فايبر)"),
            ("show_legend", "🏷️ شريط دليل الألوان والرموز أسفل الرادار"),
            ("show_fishing", "🎣 أماكن الصيد + ⏱️ مؤقت عودة الموارد"),
            ("show_jackpot_laser", "🎯 ليزر ذهبي لأغلى مورد سيلفر حولك"),
            ("show_mists", "🌫️ بوابات الميست (Mists) و ✨ Knightfall Abbey"),
            ("show_wisp_cages", "🕊️ أقفاص الـ Wisps"),
            ("show_chests", "📦 الصناديق (Green / Blue / Rare / Legendary)"),
            ("show_dungeons", "🚪 الدنجنز (Solo / Group / Corrupt / Hellgate)"),
        ):
            l2.addWidget(self._mk_chk(k, txt))
        l2.addStretch()
        g.addWidget(c2, 0, 1)
        return w

    # ================= TAB 4: SOLO ANALYTICS, KILL FEED & 60s BLACK-BOX REPLAY =================
    def _build_tab_analytics_replay(self) -> QWidget:
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(8, 8, 8, 8)
        g.setSpacing(10)

        # Session Profit & Best Zones
        c1 = QFrame()
        c1.setObjectName("Card")
        l1 = QVBoxLayout(c1)
        l1.addWidget(QLabel("💰 إحصائيات الجلسة وأعلى المابات ربحاً (Solo Zero-to-Hero):"))
        self.sess_summary_lbl = QLabel("إجمالي الجلسة: 0 Silver  |  0 Fame  |  المدة: 00:00")
        self.sess_summary_lbl.setStyleSheet("color: #FDE047; font-weight: 900; font-size: 12.5px;")
        l1.addWidget(self.sess_summary_lbl)

        self.best_zones_box = QPlainTextEdit()
        self.best_zones_box.setObjectName("LogBox")
        self.best_zones_box.setReadOnly(True)
        self.best_zones_box.setMaximumHeight(165)
        l1.addWidget(self.best_zones_box)

        b_rst_sess = QPushButton("🔄 تصفير عدّاد الجلسة الجديدة")
        b_rst_sess.setObjectName("SecBtn")
        b_rst_sess.clicked.connect(self._reset_session)
        l1.addWidget(b_rst_sess)

        l1.addSpacing(8)
        l1.addWidget(QLabel("🎬 الصندوق الأسود (60s Black-Box Tactical Replay):"))
        rrow = QHBoxLayout()
        self.btn_play_rep = QPushButton("▶️ تشغيل آخر 60 ثانية")
        self.btn_play_rep.setObjectName("CyanBtn")
        self.btn_play_rep.clicked.connect(self.toggle_replay)
        rrow.addWidget(self.btn_play_rep)

        b_save_rep = QPushButton("💾 حفظ كملف")
        b_save_rep.setObjectName("GoldBtn")
        b_save_rep.clicked.connect(self.save_replay_file)
        rrow.addWidget(b_save_rep)
        l1.addLayout(rrow)
        self.replay_lbl = QLabel("المخزّن في الذاكرة: 0 ثانية")
        self.replay_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        l1.addWidget(self.replay_lbl)
        l1.addStretch()
        g.addWidget(c1, 0, 0)

        # Right Panel: Live Trip Loot Ledger + Kill Feed
        c2 = QFrame()
        c2.setObjectName("Card")
        l2 = QVBoxLayout(c2)
        l2.addWidget(QLabel("🎒 سجل مكاسب الطلعة الحقيقي (كل عنصر وسيلفر دخل شنطتك الآن):"))
        self.loot_feed_box = QPlainTextEdit()
        self.loot_feed_box.setObjectName("LogBox")
        self.loot_feed_box.setReadOnly(True)
        l2.addWidget(self.loot_feed_box, 2)
        l2.addWidget(QLabel("☠️ سجل القتلى الفوري في الماب:"))
        self.killfeed_box = QPlainTextEdit()
        self.killfeed_box.setObjectName("LogBox")
        self.killfeed_box.setReadOnly(True)
        self.killfeed_box.setMaximumHeight(130)
        l2.addWidget(self.killfeed_box, 1)
        g.addWidget(c2, 0, 1)
        return w

    # ================= TAB 2: SMART SOLO ZONE ADVISOR (BEST ZONE RIGHT NOW) =================
    def _build_tab_zone_advisor(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)

        # Filter Controls Bar
        top = QFrame()
        top.setObjectName("Card")
        tl = QVBoxLayout(top)
        tl.setContentsMargins(10, 9, 10, 9)
        tl.setSpacing(6)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("🎯 هدفك دلوقتي:"))
        self.adv_goal_cb = QComboBox()
        for _, label in GOAL_OPTIONS:
            self.adv_goal_cb.addItem(label)
        cur_g = self.state.cfg.get("advisor_goal", "fame_fast")
        g_keys = [k for k, _ in GOAL_OPTIONS]
        self.adv_goal_cb.setCurrentIndex(g_keys.index(cur_g) if cur_g in g_keys else 0)
        self.adv_goal_cb.currentIndexChanged.connect(self._on_advisor_filter_changed)
        r1.addWidget(self.adv_goal_cb, 1)

        r1.addWidget(QLabel("🌍 المدينة / البوابة:"))
        self.adv_city_cb = QComboBox()
        for _, label in CITY_OPTIONS:
            self.adv_city_cb.addItem(label)
        cur_c = self.state.cfg.get("advisor_city", "ALL")
        c_keys = [k for k, _ in CITY_OPTIONS]
        self.adv_city_cb.setCurrentIndex(c_keys.index(cur_c) if cur_c in c_keys else 0)
        self.adv_city_cb.currentIndexChanged.connect(self._on_advisor_filter_changed)
        r1.addWidget(self.adv_city_cb, 1)

        b_ref = QPushButton("🔄 تحديث التوصية")
        b_ref.setObjectName("CyanBtn")
        b_ref.clicked.connect(self.refresh_zone_advisor)
        r1.addWidget(b_ref)
        tl.addLayout(r1)

        self.adv_clock_lbl = QLabel("🕒 توقيت سيرفر أوروبا: جاري الحساب...")
        self.adv_clock_lbl.setStyleSheet("color: #FDE047; font-weight: 800; font-size: 11.5px;")
        tl.addWidget(self.adv_clock_lbl)
        lay.addWidget(top)

        # Ranked Top 6 Zones Scroll Area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.adv_list_container = QWidget()
        self.adv_list_lay = QVBoxLayout(self.adv_list_container)
        self.adv_list_lay.setContentsMargins(0, 0, 4, 0)
        self.adv_list_lay.setSpacing(7)
        self.adv_list_lay.addStretch()
        scroll.setWidget(self.adv_list_container)
        lay.addWidget(scroll, 1)
        return w

    def _on_advisor_filter_changed(self):
        g_keys = [k for k, _ in GOAL_OPTIONS]
        c_keys = [k for k, _ in CITY_OPTIONS]
        self._set_cfg("advisor_goal", g_keys[self.adv_goal_cb.currentIndex()])
        self._set_cfg("advisor_city", c_keys[self.adv_city_cb.currentIndex()])
        self.refresh_zone_advisor()

    def refresh_zone_advisor(self):
        goal = self.state.cfg.get("advisor_goal", "fame_fast")
        city = self.state.cfg.get("advisor_city", "ALL")
        my_ip = int(self.state.cfg.get("my_ip", 1150))
        with self.state.lock:
            cur_zid = self.state.zone_id
            zstats = dict(self.state.zone_stats)

        clock_txt, recs = self.advisor.recommend(
            goal=goal, my_ip=my_ip, city_filter=city,
            current_zone_id=cur_zid, zone_stats=zstats, top_n=6
        )
        self.adv_clock_lbl.setText(f"🕒 حالة سيرفر أوروبا الآن: {clock_txt}  |  الـ IP بتاعك: {my_ip}")

        while self.adv_list_lay.count() > 1:
            item = self.adv_list_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not recs:
            self.best_zone_strip_lbl.setText("🎯 أحسن ماب دلوقتي: لا توجد مابات مطابقة للفلتر")
            return

        top1 = recs[0]
        self._top_rec_zone_name = top1["name"]
        self.best_zone_strip_lbl.setText(
            f"🎯 أحسن ماب تروحها دلوقتي:  {top1['name']}  ({top1['pvp_label']} • {top1['city']})  —  {top1['risk_lbl']}"
        )

        for rank, r in enumerate(recs, 1):
            card = QFrame()
            card.setObjectName("PlayerCardJuicy" if rank == 1 else ("PlayerCardPrey" if rank <= 3 else "Card"))
            hl = QHBoxLayout(card)
            hl.setContentsMargins(12, 8, 10, 8)

            medal = "🥇 #1 الأفضل الآن" if rank == 1 else (f"🥈 #{rank}" if rank == 2 else (f"🥉 #{rank}" if rank == 3 else f"#{rank}"))
            txt = (
                f"<b>{medal}  •  {r['name']}</b>  ({r['pvp_label']} • بوابة {r['city']})  |  التقييم: <b>{r['score']}</b><br>"
                f"<span style='color:#CBD5E1;font-size:11px;'>{r['risk_lbl']}  •  السبب: {r['reason']}</span>"
            )
            lbl = QLabel(txt)
            lbl.setStyleSheet("background: transparent;")
            hl.addWidget(lbl, 1)

            b_cp = QPushButton("📋 نسخ للبحث")
            b_cp.setObjectName("CopyBtn")
            b_cp.clicked.connect(lambda checked=False, zn=r["name"]: self.copy_ping(zn))
            hl.addWidget(b_cp)

            self.adv_list_lay.insertWidget(self.adv_list_lay.count() - 1, card)

    # ================= TAB 6: INCREMENTAL OTA UPDATER, PLUGINS & SELF-EVOLUTION =================
    def _build_tab_evolution(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(7)

        # Row 1: Incremental OTA Updater & Publisher Card (Update only changed files!)
        ota_card = QFrame()
        ota_card.setObjectName("KpiCard")
        ol = QVBoxLayout(ota_card)
        ol.setContentsMargins(10, 8, 10, 8)
        ol.setSpacing(5)
        ol.addWidget(QLabel(f"🚀 نظام التحديثات الجزئية السريع (Incremental OTA v{self.updater.get_local_version()}) — يحدّث الملفات المعدّلة فقط:"))

        url_row = QHBoxLayout()
        url_row.addWidget(QLabel("رابط manifest.json:"))
        self.ota_url_edit = QLineEdit(self.updater.config.get("manifest_url", ""))
        self.ota_url_edit.setPlaceholderText("https://raw.githubusercontent.com/YOUR_USER/YOUR_REPO/main/manifest.json")
        self.ota_url_edit.textChanged.connect(self._on_ota_url_changed)
        url_row.addWidget(self.ota_url_edit, 1)
        ol.addLayout(url_row)

        self.ota_status_lbl = QLabel(f"✅ الإصدار الحالي: v{self.updater.get_local_version()} — جاهز للتحديث الجزئي (Delta Patches)")
        self.ota_status_lbl.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 12px;")
        ol.addWidget(self.ota_status_lbl)

        pbar_row = QHBoxLayout()
        self.ota_pbar = QProgressBar()
        self.ota_pbar.setRange(0, 100)
        self.ota_pbar.setValue(0)
        self.ota_pbar.setFormat("جاهز للتحديث — %p%")
        pbar_row.addWidget(self.ota_pbar, 1)

        self.btn_restart_after_upd = QPushButton("🔄 إعادة تشغيل للتفعيل")
        self.btn_restart_after_upd.setObjectName("CyanBtn")
        self.btn_restart_after_upd.setVisible(False)
        self.btn_restart_after_upd.clicked.connect(self._restart_now)
        pbar_row.addWidget(self.btn_restart_after_upd)
        ol.addLayout(pbar_row)

        ota_btns = QHBoxLayout()
        b_chk_ota = QPushButton("🔎 فحص تحديث جديد")
        b_chk_ota.setObjectName("CyanBtn")
        b_chk_ota.clicked.connect(self.trigger_ota_check)
        ota_btns.addWidget(b_chk_ota)

        self.btn_apply_ota = QPushButton("⬇️ تثبيت التحديث الجزئي")
        self.btn_apply_ota.setObjectName("GoldBtn")
        self.btn_apply_ota.setEnabled(False)
        self.btn_apply_ota.clicked.connect(self.trigger_ota_apply)
        ota_btns.addWidget(self.btn_apply_ota)

        b_local_patch = QPushButton("📦 تثبيت باتش محلي (.zip)")
        b_local_patch.setObjectName("SecBtn")
        b_local_patch.clicked.connect(self.install_local_patch)
        ota_btns.addWidget(b_local_patch)

        b_pub_patch = QPushButton("🛠️ إنشاء باتش نشر جديد")
        b_pub_patch.setObjectName("GoldBtn")
        b_pub_patch.clicked.connect(self.create_publisher_patch_now)
        ota_btns.addWidget(b_pub_patch)

        b_rollback = QPushButton("↩️ استرجاع سابق")
        b_rollback.setObjectName("SecBtn")
        b_rollback.clicked.connect(self.trigger_ota_rollback)
        ota_btns.addWidget(b_rollback)
        ol.addLayout(ota_btns)
        lay.addWidget(ota_card)

        # Row 2: Two Columns — Modular Plugins Manager + Self-Evolving Game DB & Market Prices
        mid = QHBoxLayout()
        mid.setSpacing(8)

        # Left: Modular Plugins
        plg_card = QFrame()
        plg_card.setObjectName("Card")
        pl = QVBoxLayout(plg_card)
        pl.setContentsMargins(10, 8, 10, 8)
        pl.setSpacing(5)
        pl.addWidget(QLabel("🧩 الإضافات المعيارية (plugins/ — تتحدث تلقائياً بدون لمس الكور):"))
        self.plugins_lay = QVBoxLayout()
        pl.addLayout(self.plugins_lay)
        prow = QHBoxLayout()
        b_rel_plg = QPushButton("🔄 إعادة تحميل الإضافات")
        b_rel_plg.setObjectName("SecBtn")
        b_rel_plg.clicked.connect(self.reload_plugins_now)
        prow.addWidget(b_rel_plg)
        pl.addLayout(prow)
        pl.addStretch()
        mid.addWidget(plg_card, 1)

        # Right: Game DB Self-Evolution & Europe Market
        evo_card = QFrame()
        evo_card.setObjectName("Card")
        el = QVBoxLayout(evo_card)
        el.setContentsMargins(10, 8, 10, 8)
        el.setSpacing(4)
        el.addWidget(QLabel("🧠 التطوير الذاتي لداتا اللعبة + أسعار سوق أوروبا:"))
        el.addWidget(self._mk_chk("auto_update_on_launch", "🔄 تحديث داتا Albion تلقائياً"))
        el.addWidget(self._mk_chk("auto_sync_prices_launch", "💹 سحب أسعار أوروبا تلقائياً"))
        el.addWidget(self._mk_chk("auto_learn_unknowns", "🧠 تعلم الوحوش والخرائط الجديدة لحظياً"))

        self.evo_db_lbl = QLabel("قواعد البيانات: ...")
        self.evo_db_lbl.setStyleSheet("color: #67E8F9; font-weight: 800; font-size: 11px;")
        el.addWidget(self.evo_db_lbl)
        self.evo_learned_lbl = QLabel("المكتشف ذاتياً: ...")
        self.evo_learned_lbl.setStyleSheet("color: #FDE047; font-weight: 800; font-size: 11px;")
        el.addWidget(self.evo_learned_lbl)
        self.evo_status_lbl = QLabel(f"آخر تحديث: {self.evo.meta.get('last_update_summary', '—')}")
        self.evo_status_lbl.setStyleSheet("color: #34D399; font-weight: 700; font-size: 10.5px;")
        el.addWidget(self.evo_status_lbl)

        erow = QHBoxLayout()
        b_upd = QPushButton("🚀 داتا اللعبة")
        b_upd.setObjectName("CyanBtn")
        b_upd.clicked.connect(lambda: self.trigger_auto_update(force=True))
        erow.addWidget(b_upd)
        b_mkt = QPushButton("💹 أسعار أوروبا")
        b_mkt.setObjectName("GoldBtn")
        b_mkt.clicked.connect(self.trigger_market_sync)
        erow.addWidget(b_mkt)
        b_exp = QPushButton("💾 تصدير")
        b_exp.setObjectName("SecBtn")
        b_exp.clicked.connect(self.export_profile)
        erow.addWidget(b_exp)
        b_imp = QPushButton("📂 استيراد")
        b_imp.setObjectName("SecBtn")
        b_imp.clicked.connect(self.import_profile)
        erow.addWidget(b_imp)
        el.addLayout(erow)
        mid.addWidget(evo_card, 1)
        lay.addLayout(mid)

        lay.addWidget(QLabel("🔧 سجل المحرك والتحديثات والإضافات (Port 19777):"))
        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("LogBox")
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(400)
        self.log_box.setMaximumHeight(135)
        lay.addWidget(self.log_box)
        return w

    def _on_ota_url_changed(self, txt: str):
        self.updater.config["manifest_url"] = txt.strip()
        self.updater.save_config()

    def _set_ver_pill(self, text: str, obj_name: str):
        self.ver_pill.setText(text)
        self.ver_pill.setObjectName(obj_name)
        self.ver_pill.style().unpolish(self.ver_pill)
        self.ver_pill.style().polish(self.ver_pill)

    def _on_update_progress(self, pct: int, step_text: str):
        self.ota_pbar.setValue(pct)
        self.ota_pbar.setFormat(f"{step_text}  ({pct}%)")
        self.ota_status_lbl.setText(step_text)
        self.global_upd_bar.setVisible(True)
        self.global_upd_pbar.setValue(pct)
        self.global_upd_lbl.setText(step_text)
        if pct < 100:
            self.global_upd_bar.setObjectName("UpdateTopStripWorking")
            self.global_upd_bar.style().unpolish(self.global_upd_bar)
            self.global_upd_bar.style().polish(self.global_upd_bar)
            self.btn_global_restart.setVisible(False)
            self._set_ver_pill(f"🔄 جاري العمل {pct}%", "VerPillUpdating")
        else:
            self.global_upd_bar.setObjectName("UpdateTopStrip")
            self.global_upd_bar.style().unpolish(self.global_upd_bar)
            self.global_upd_bar.style().polish(self.global_upd_bar)
            self._set_ver_pill(f"✅ محدّث v{self.updater.get_local_version()}", "VerPillOk")
            if hasattr(self, "maps_cnt_lbl"):
                self.maps_cnt_lbl.setText(f"🗺️ الكاش أوفلاين: {self.db.count_cached_maps()} خريطة  |  🛡️ {self.db.count_cached_items()} صورة لبس")
            if hasattr(self, "overlay"):
                self.overlay.update()

    def _on_update_finished(self, res: dict):
        msg = res.get("message", "—")
        self.ota_status_lbl.setText(msg)
        if res.get("ok"):
            new_v = res.get("version") or self.updater.get_local_version()
            self.ota_pbar.setValue(100)
            self.ota_pbar.setFormat(f"✅ تم التحديث إلى v{new_v} بنجاح! (100%)")
            self.ota_status_lbl.setStyleSheet("color: #4ADE80; font-weight: 900; font-size: 12px;")
            self.global_upd_bar.setObjectName("UpdateTopStrip")
            self.global_upd_bar.style().unpolish(self.global_upd_bar)
            self.global_upd_bar.style().polish(self.global_upd_bar)
            self.global_upd_bar.setVisible(True)
            self.global_upd_pbar.setValue(100)
            self.global_upd_lbl.setText(f"🎉 تم التحديث بنجاح إلى v{new_v}! ({res.get('count', 0)} ملفات) — اضغط إعادة التشغيل للتفعيل")
            self.btn_global_restart.setVisible(True)
            self.btn_restart_after_upd.setVisible(True)
            self._set_ver_pill(f"🎉 تم التحديث v{new_v}!", "VerPillOk")
            self.title_lbl.setText(f"VENDETTA  v{new_v}  //  APEX OS")
            self.reload_plugins_now()
            self.state.trigger_banner(
                f"✅ تم تحديث الرادار بنجاح إلى v{new_v}!",
                "#15803D", 720,
                detail="اضغط (🔄 إعادة تشغيل الآن) من لوحة التحكم لتفعيل الإصدار الجديد!",
                flash=False
            )
        else:
            self.ota_status_lbl.setStyleSheet("color: #FCA5A5; font-weight: 900; font-size: 12px;")
            self.ota_pbar.setValue(0)
            self.ota_pbar.setFormat("فشل التحديث — ملفاتك الأصلية سليمة")
            self.global_upd_lbl.setText(msg)
            self._set_ver_pill(f"⚠️ v{self.updater.get_local_version()}", "VerPillAvail")

    def _restart_now(self):
        self.state.save_settings()
        self.evo.save_learned(force=True)
        self.hotspots.save()
        self.overlay.save_layout()
        kill_old_engines()
        self.updater.restart_application()

    def _auto_sync_local_maps_on_boot(self):
        """v21.0 Zero-Touch Map Boot Sync: if maps_cache has <10 maps and local OpenRadar is present, auto-pulls silently!"""
        if self.db.count_cached_maps() >= 10:
            return
        def _check_and_pull():
            try:
                has_local = (
                    any(download_all_maps._port_open(pt) for pt in (5001, 5002, 5000))
                    or (download_all_maps.find_local_openradar_exe() is not None)
                )
                if not has_local:
                    return
                self.state.log_signal.emit("[AUTO-MAPS] 🗺️ تم اكتشاف خرائط OpenRadar على جهازك — جاري سحبها تلقائياً في الخلفية...")
                cnt, msg = download_all_maps.auto_download_full_maps_pack(
                    zones=dict(self.db.zones),
                    progress_cb=lambda pct, txt: self.state.update_progress_signal.emit(pct, txt),
                )
                self.db._rebuild_map_index()
                with self.db.lock:
                    self.db._failed_maps.clear()
                    self.db.map_pixmaps.clear()
                self.state.update_progress_signal.emit(100, msg)
                self.state.log_signal.emit(f"[AUTO-MAPS] {msg}")
            except Exception:
                pass
        threading.Thread(target=_check_and_pull, daemon=True).start()

    def trigger_ota_check(self):
        self._on_update_progress(15, "🔎 جاري فحص التحديثات الجديدة...")
        self.updater.check_remote_manifest_async(
            done_cb=lambda res: self.state.ota_checked_signal.emit(res),
            progress_cb=lambda pct, txt: self.state.update_progress_signal.emit(pct, txt),
        )

    def _on_ota_checked(self, res: dict):
        msg = res.get("message", "—")
        self.ota_status_lbl.setText(msg)
        has_upd = bool(res.get("has_update"))
        self.btn_apply_ota.setEnabled(has_upd)
        if has_upd:
            self._set_ver_pill(f"🟠 تحديث متاح v{res.get('remote_version', '')}!", "VerPillAvail")
            self.global_upd_bar.setVisible(True)
            self.global_upd_lbl.setText(msg)
            self.global_upd_pbar.setValue(100)
            self.state.trigger_banner(msg, "#B47B2B", 0, flash=False)
        else:
            self._set_ver_pill(f"✅ محدّث v{self.updater.get_local_version()}", "VerPillOk")
            self.global_upd_bar.setVisible(False)
            self.ota_pbar.setValue(100 if res.get("ok") else 0)
            self.ota_pbar.setFormat("✅ نسختك محدثة بالكامل" if res.get("ok") else "جاهز — اختر باتش محلي أو أضف رابط")

    def trigger_ota_apply(self):
        self.btn_apply_ota.setEnabled(False)
        self._on_update_progress(5, "⬇️ بدء تحميل وتثبيت التحديث الجزئي...")
        self.updater.apply_pending_ota_async(
            done_cb=lambda res: self.state.update_finished_signal.emit(res),
            progress_cb=lambda pct, txt: self.state.update_progress_signal.emit(pct, txt),
        )

    def install_local_patch(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختر ملف الباتش الجزئي (patch_v*.zip)", str(BASE), "Patch ZIP (*.zip)")
        if not path:
            return
        self._on_update_progress(5, f"📦 جاري تثبيت الباتش: {Path(path).name}...")
        self.updater.apply_local_patch_zip_async(
            Path(path),
            done_cb=lambda res: self.state.update_finished_signal.emit(res),
            progress_cb=lambda pct, txt: self.state.update_progress_signal.emit(pct, txt),
        )

    def create_publisher_patch_now(self):
        res = publish_update.build_release(changelog="Incremental Apex Update")
        msg = f"🛠️ تم توليد manifest.json + باتش جزئي v{res['version']} ({res['changed_count']} ملفات • {res['patch_kb']} KB)"
        self.ota_status_lbl.setText(msg)
        self.append_log(f"[PUBLISHER] {msg} -> {res['patch_zip']}")

    def trigger_ota_rollback(self):
        res = self.updater.rollback_last_backup()
        self.ota_status_lbl.setText(res.get("message", "—"))
        if res.get("ok"):
            self.reload_plugins_now()

    def refresh_plugins_ui(self):
        while self.plugins_lay.count():
            item = self.plugins_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not self.plugin_mgr.plugins:
            self.plugins_lay.addWidget(QLabel("لا توجد إضافات داخل مجلد plugins/ حالياً."))
            return
        for pl in self.plugin_mgr.plugins:
            cb = QCheckBox(f"{pl.name} (v{pl.version})")
            cb.setToolTip(pl.description)
            cb.setChecked(pl.enabled)
            cb.stateChanged.connect(lambda st, pid=pl.plugin_id: self._toggle_plugin(pid, bool(st)))
            self.plugins_lay.addWidget(cb)

    def _toggle_plugin(self, plugin_id: str, enabled: bool):
        self.plugin_mgr.set_enabled(plugin_id, enabled)
        self._set_cfg("disabled_plugins", sorted(self.plugin_mgr.disabled_ids))

    def reload_plugins_now(self):
        self.plugin_mgr.load_all(self.state.cfg.get("disabled_plugins", []))
        self.refresh_plugins_ui()

    # ================= ACTIONS =================
    def toggle_stream_proof(self):
        on = self.btn_stream.isChecked()
        self._set_cfg("stream_proof", on)
        if "stream_proof" in self._chk_map:
            self._chk_map["stream_proof"].blockSignals(True)
            self._chk_map["stream_proof"].setChecked(on)
            self._chk_map["stream_proof"].blockSignals(False)
        self.apply_stream_proof_all()

    def apply_stream_proof_all(self):
        sp = bool(self.state.cfg.get("stream_proof", True))
        hide_dash = bool(sp and self.state.cfg.get("stream_hide_dashboard", False))
        self.overlay.apply_stream_proof(sp)
        self.hud_banner.apply_stream_proof(sp)
        if hasattr(self, "screen_arrows"):
            self.screen_arrows.apply_stream_proof(sp)
        if hasattr(self, "build_strip"):
            self.build_strip.apply_stream_proof(sp)
        set_win32_stream_proof(int(self.winId()), hide_dash)
        self.btn_stream.blockSignals(True)
        self.btn_stream.setChecked(sp)
        self.btn_stream.setText("🛡️ ستريم مود مفعّل [F11]" if sp else "🔓 ستريم مود متوقف [F11]")
        self.btn_stream.blockSignals(False)
        self.overlay.update()

    def trigger_auto_update(self, force: bool = False):
        self.evo_status_lbl.setText("⏳ جاري فحص تحديثات قواعد البيانات...")
        if force:
            self._on_update_progress(35, "🚀 جاري تحديث قواعد بيانات Albion Online...")
        self.evo.check_for_updates_async(force=force, done_cb=lambda s: self.state.db_updated_signal.emit(s, force))

    def _on_db_upd_done(self, summary: str, show_bar: bool):
        self.evo_status_lbl.setText(f"البيانات: {summary} | السوق: {self.evo.meta.get('last_price_sync', '—')}")
        self.refresh_evolution_stats()
        if show_bar:
            self.ota_pbar.setValue(100)
            self.ota_pbar.setFormat(f"✅ {summary}")
            self.global_upd_bar.setObjectName("UpdateTopStrip")
            self.global_upd_bar.style().unpolish(self.global_upd_bar)
            self.global_upd_bar.style().polish(self.global_upd_bar)
            self.global_upd_pbar.setValue(100)
            self.global_upd_lbl.setText(f"✅ {summary}")
            self._set_ver_pill(f"✅ محدّث v{self.updater.get_local_version()}", "VerPillOk")

    def trigger_market_sync(self):
        self.evo_status_lbl.setText("⏳ جاري سحب أسعار سوق أوروبا (Albion Data Project)...")
        self.evo.sync_europe_prices_async(
            done_cb=lambda s: self.state.market_updated_signal.emit(s)
        )

    def _on_market_done(self, summary: str):
        self.evo_status_lbl.setText(f"البيانات: {self.evo.meta.get('last_update_summary', '—')} | {summary}")

    def _on_engine_built(self, ok: bool):
        if ok:
            self.start_clean_engine()
        else:
            self.btn_build_eng.setEnabled(True)

    def _sync_demo_ui(self, on: bool):
        self.btn_demo.blockSignals(True)
        self.btn_demo.setChecked(on)
        self.btn_demo.setText("⏹️ إيقاف Demo [F3]" if on else "🧪 تجربة حية [F3]")
        self.btn_demo.blockSignals(False)
        if hasattr(self.overlay, "btn_stop_demo_ov"):
            self.overlay.btn_stop_demo_ov.setVisible(on)

    def export_profile(self):
        path, _ = QFileDialog.getSaveFileName(self, "تصدير بروفايل VenDetta", str(BASE / "vendetta_profile_backup.json"), "JSON (*.json)")
        if path:
            self.evo.export_profile_bundle(Path(path), self.state.cfg, self.hotspots.data, self.hotspots.ambushes)

    def import_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, "استيراد بروفايل VenDetta", str(BASE), "JSON (*.json)")
        if path:
            bundle = self.evo.import_profile_bundle(Path(path))
            if bundle:
                with self.state.lock:
                    self.state.cfg.update(bundle.get("settings", {}))
                self.state.save_settings()
                if isinstance(bundle.get("hotspots"), dict):
                    self.hotspots.data.update(bundle["hotspots"])
                if isinstance(bundle.get("ambushes"), dict):
                    self.hotspots.ambushes.update(bundle["ambushes"])
                self.hotspots.save()
                self.apply_stream_proof_all()
                self.refresh_evolution_stats()

    def toggle_replay(self):
        if self.state.replay_active:
            self.state.stop_blackbox_replay()
            self.btn_play_rep.setText("▶️ تشغيل آخر 60 ثانية")
        else:
            if self.state.start_blackbox_replay():
                self.btn_play_rep.setText("⏹️ إيقاف الإعادة (العودة للحي)")
            else:
                self.append_log("[BLACK-BOX] مفيش بيانات مسجلة لسه — شغّل Demo أو ادخل الماب الأول.")

    def save_replay_file(self):
        out = self.state.save_blackbox_replay()
        if not out:
            self.append_log("[BLACK-BOX] مفيش حركة مسجلة للحفظ لسه.")

    def _on_map_quality_changed(self, preset: str):
        self._set_cfg("map_quality", preset)
        self.db.set_map_quality(preset)
        self.overlay.update()
        nm_ar = dict(MAP_QUALITY_PRESETS).get(preset, preset)
        self.state.trigger_banner(f"💎 تم تفعيل جودة الخريطة: {nm_ar}", "#0284C7", 0, flash=False)

    def trigger_screen_profile_scan(self, auto_mode: bool = False, hud_only: bool = False):
        """v28.0 100% Automatic Zero-Ban Profile Reader (Auto on 'I', Auto-HUD on Zone Enter, or Manual F1):
        Uses English-First Windows 10/11 OCR so Arabic Windows never breaks Albion text!"""
        now_oc = time.time()
        if getattr(self, "_ocr_busy", False):
            return
        if auto_mode and (now_oc - getattr(self, "_last_auto_ocr_ts", 0.0)) < 2.5:
            return
        win = get_albion_window_rect()
        if not win:
            if not auto_mode:
                self.state.trigger_banner("⚠️ افتح لعبة Albion Online واضغط حرف I (أو F1) لقراءة بروفيلك فوراً!", "#D97706", 0, flash=False)
            return
        self._ocr_busy = True
        if auto_mode:
            self._last_auto_ocr_ts = now_oc
        else:
            self.state.trigger_banner("📸 جاري قراءة بيانات بروفيلك من نافذة اللعبة...", "#0284C7", 0, flash=False)

        def _worker():
            try:
                dbg_p = BASE / "logs" / "last_ocr_debug.json"
                res = scan_albion_screen_profile(
                    win,
                    require_inventory=(auto_mode and not hud_only),
                    hud_only=hud_only,
                    debug_log_path=dbg_p,
                )
                if res.get("skipped"):
                    return
                if res.get("ok"):
                    self.state.apply_screen_profile(res)
                    parts = []
                    if res.get("char_name"): parts.append(res["char_name"])
                    if res.get("ip") is not None: parts.append(f"IP {res['ip']}")
                    if res.get("silver") is not None: parts.append(f"Silver {res['silver']:,}")
                    if res.get("gold") is not None: parts.append(f"Gold {res['gold']:,}")
                    if res.get("inventory_open") and (res.get("ip") is not None or res.get("silver") is not None):
                        self.state.trigger_banner(
                            f"✅ تم تحديث بروفيلك تلقائياً 100%: {' • '.join(parts)}!",
                            "#15803D", 0 if auto_mode else 740, flash=False
                        )
                    elif not auto_mode:
                        self.state.trigger_banner(
                            f"✅ تم قراءة الاسم ({' • '.join(parts)}) — افتح الشنطة (I) وهيتقرأ الـ IP والسيلفر أوتوماتيك!",
                            "#D97706", 0, flash=False
                        )
                    QTimer.singleShot(250, self.refresh_armory_and_market_ui)
                    QTimer.singleShot(300, self.refresh_zone_advisor)
                elif not auto_mode:
                    err = res.get("error") or "تأكد إن الشنطة (I) مفتوحة في اللعبة وجرّب تاني"
                    self.state.trigger_banner(f"⚠️ {err}", "#D97706", 0, flash=False)
            except Exception as e:
                if not auto_mode:
                    self.state.trigger_banner(f"⚠️ تعذّر الفحص السريع: {e}", "#DC2626", 0, flash=False)
            finally:
                self._ocr_busy = False

        threading.Thread(target=_worker, daemon=True).start()

    def _prompt_manual_silver(self):
        from PySide6.QtWidgets import QInputDialog
        cur = int(self.state.self_silver or 0)
        val, ok = QInputDialog.getInt(
            self, "تحديث رصيد السيلفر",
            "اكتب رصيد السيلفر الحالي في شخصيتك (مثال: 783 أو 150000):",
            cur, 0, 2_000_000_000, 100
        )
        if ok:
            with self.state.lock:
                self.state.self_silver = int(val)
                self.state.self_silver_known = True
                self.state.self_profile_synced = True
            self.refresh_armory_and_market_ui()

    def _reset_session(self):
        self.state.reset_session_stats()
        self._tick_ui()

    def copy_ping(self, text: str):
        QApplication.clipboard().setText(text)
        self.state.trigger_banner(f"📋 تم نسخ الإحداثية: {text}", "#0284C7", 0, flash=False)

    def refresh_evolution_stats(self):
        c = self.db.get_counts()
        lc = self.evo.get_learned_counts()
        self.evo_db_lbl.setText(f"📦 الداتا المدمجة: وحوش {c['mobs']:,} | آيتمات {c['items']:,} | مهارات {c['spells']:,} | خرائط {c['zones']:,}")
        self.evo_learned_lbl.setText(f"🧠 مكتشف ذاتياً: وحوش {lc['mobs']} | آيتمات {lc['items']} | مهارات {lc['spells']} | خرائط {lc['zones']}")

    def refresh_killfeed_ui(self):
        with self.state.lock:
            lines = [f"[{k['ts']}] {k['text']}" for k in self.state.kill_feed]
        self.killfeed_box.setPlainText("\n".join(lines) if lines else "✅ مفيش قتلى مسجلين في الماب حالياً.")

    def toggle_demo(self):
        on = self.btn_demo.isChecked()
        if hasattr(self, "pkt_demo"):
            if on:
                self.tabs.setCurrentIndex(4)
                self._diag_subtabs.setCurrentIndex(1)
                self.pkt_demo.start_guided_run()
                if hasattr(self, "_pkt_demo_timer"):
                    self._pkt_demo_timer.start()
            else:
                self.pkt_demo.stop()
                self.state.start_demo_mode(False)
        else:
            self.state.start_demo_mode(on)

    def toggle_mini_pill(self):
        on = self.btn_pill.isChecked()
        self.state.mini_pill_mode = on
        self.overlay.setVisible(not on and not self.btn_vis.isChecked())

    def toggle_overlay(self):
        hide = self.btn_vis.isChecked()
        self.overlay.setVisible(not hide and not self.state.mini_pill_mode)
        self.btn_vis.setText("👁️ إظهار [Ins]" if hide else "👁️ إخفاء [Ins]")

    def _sync_zoom_slider_from_overlay(self, pct: int):
        if hasattr(self, "z_slider"):
            pct_c = max(35, min(240, int(pct)))
            self.z_slider.blockSignals(True)
            self.z_slider.setValue(pct_c)
            self.z_slider.blockSignals(False)
        if hasattr(self, "z_lbl"):
            self.z_lbl.setText(f"🔍 الزوم: {pct}%")

    def on_zoom(self, val: int):
        self.z_lbl.setText(f"🔍 الزوم: {val}%")
        self._set_cfg("zoom", val / 100.0)

    def on_icon_scale(self, val: int):
        self.ic_lbl.setText(f"🖼️ حجم الصور والأيقونات: {val}%")
        self._set_cfg("icon_scale", val / 100.0)

    def on_opacity(self, val: int):
        self.op_lbl.setText(f"💧 شفافية الرادار: {val}%")
        self._set_cfg("opacity", val / 100.0)
        self.overlay.setWindowOpacity(val / 100.0)

    def on_map_brightness(self, val: int):
        self.mb_lbl.setText(f"☀️ وضوح خلفية الخريطة: {val}%")
        self._set_cfg("map_brightness", val / 100.0)

    def _on_fame_min(self, val: int):
        self.fm_lbl.setText(f"الحد الأدنى للفيم: {val:,}")
        self._set_cfg("fame_min", val)

    def _on_max_hp(self, val: int):
        self.hp_lbl.setText(f"أقصى HP مناسب للـ Solo: {val:,}")
        self._set_cfg("fame_max_hp", val)

    def _open_extra_subtab(self, sub_idx: int):
        if hasattr(self, "tabs") and hasattr(self, "_extra_subtabs"):
            self.tabs.setCurrentIndex(5)
            self._extra_subtabs.setCurrentIndex(max(0, min(self._extra_subtabs.count() - 1, int(sub_idx))))

    def _sync_chk_everywhere(self, key: str, val: bool):
        self._set_cfg(key, val)
        for mp_c in (getattr(self, "_chk_map", {}), getattr(self, "_hub_chks", {})):
            if key in mp_c:
                mp_c[key].blockSignals(True)
                mp_c[key].setChecked(val)
                mp_c[key].blockSignals(False)

    def apply_preset(self, mode: str):
        if mode == "caerleon":
            self._set_cfg("focus_mode", "caerleon")
            self._set_cfg("single_focus", "all")
            self.z_slider.setValue(54)
            self.tier_cb.setCurrentIndex(6)
            for k, v in (("show_escape_route", True), ("show_ambush_heatmap", True), ("fame_hunter_mode", False), ("show_zerg_blobs", True), ("show_tracks", False)):
                self._sync_chk_everywhere(k, v)
            self.state.trigger_banner("🔴 وضع نقل Caerleon [F5]: أقصى حماية ضد الكمائن والجانكرز!", "#DC2626", 0, flash=False)
            self.overlay.update()
            return
        elif mode == "fame":
            self._set_cfg("focus_mode", "fame")
            self._set_cfg("single_focus", "all")
            self.z_slider.setValue(80)
            for k, v in (
                ("fame_hunter_mode", True), ("show_mobs", True), ("show_fame_laser", True),
                ("show_aoe_clusters", True), ("show_mists", True), ("show_abbey", True), ("show_dungeons", True),
                ("show_fishing", False), ("show_wisp_cages", False), ("show_tracks", False),
                ("show_living_resources", False), ("show_jackpot_laser", False),
            ):
                self._sync_chk_everywhere(k, v)
            self.state.trigger_banner("⚡ وضع الفيم والوحوش: تركيز على الوحوش والبوسات والميست (تم إخفاء الموارد والتتبّع)!", "#B45309", 0, flash=False)
            self.overlay.update()
            return
        elif mode == "gather":
            self._set_cfg("focus_mode", "dual")
            self._set_cfg("single_focus", "all")
            self._set_cfg("min_silver_value", 0)
            for k, v in (
                ("show_living_resources", True), ("show_jackpot_laser", True), ("show_screen_arrows", True),
                ("show_jackpot_screen_arrows", True), ("show_chests", True), ("show_mists", True),
                ("show_tracks", False), ("show_dungeons", False), ("show_fishing", False),
                ("show_mobs", False), ("show_fame_laser", False), ("show_aoe_clusters", False),
            ):
                self._sync_chk_everywhere(k, v)
            self.state.trigger_banner("⛏️ وضع التجميع الصافي: حسب جدول الموارد بتاعك بالظبط + أسهم اتجاه (بدون تتبّع ولا وحوش)!", "#15803D", 0, flash=False)
            self.overlay.update()
            if hasattr(self, "screen_arrows"):
                self.screen_arrows.update()
            return
        elif mode == "rare_gather":
            self._set_cfg("focus_mode", "dual")
            self._set_cfg("single_focus", "all")
            self._set_cfg("min_silver_value", 0)
            with self.state.lock:
                rm = self.state.cfg.setdefault("res_matrix", {})
                for rk_r in ("hide", "log", "fiber", "ore", "rock"):
                    rr = rm.setdefault(rk_r, {"on": True, "min_t": 4, "max_t": 8, "e0": False, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True})
                    rr["e0"] = False
                    for ei_r in (1, 2, 3, 4):
                        rr[f"e{ei_r}"] = True
            self.state.save_settings()
            for rk_r, wdict in getattr(self, "_res_mat_widgets", {}).items():
                for ek_r, ev_r in (("e0", False), ("e1", True), ("e2", True), ("e3", True), ("e4", True)):
                    wdict[ek_r].blockSignals(True)
                    wdict[ek_r].setChecked(ev_r)
                    wdict[ek_r].blockSignals(False)
            for k, v in (
                ("ench_0", False), ("ench_1", True), ("ench_2", True), ("ench_3", True), ("ench_4", True),
                ("show_living_resources", True), ("show_jackpot_laser", True), ("show_screen_arrows", True),
                ("show_jackpot_screen_arrows", True), ("show_chests", True), ("show_mists", True),
                ("show_tracks", False), ("show_dungeons", False), ("show_fishing", False), ("show_mobs", False),
            ):
                self._sync_chk_everywhere(k, v)
            self.state.trigger_banner("💎 وضع الموارد النادرة فقط (.1–.4) مع الحفاظ على تير كل مورد حسب جدولك!", "#0369A1", 0, flash=False)
            self.overlay.update()
            if hasattr(self, "screen_arrows"):
                self.screen_arrows.update()
            return
        elif mode == "tracking":
            self._set_cfg("focus_mode", "dual")
            self._set_cfg("single_focus", "tracks")
            for k, v in (
                ("show_tracks", True), ("show_chests", True), ("show_mists", True),
                ("show_living_resources", False), ("show_dungeons", False), ("show_fishing", False), ("show_mobs", False),
            ):
                self._sync_chk_everywhere(k, v)
            self.state.trigger_banner("🐾 وضع التتبّع فقط (Tracking): عرض آثار التتبّع واللاعبين وإخفاء باقي الزحمة!", "#0F766E", 0, flash=False)
            self.overlay.update()
            return
        elif mode == "all":
            self._set_cfg("focus_mode", "dual")
            self._set_cfg("single_focus", "all")
            self._set_cfg("min_silver_value", 0)
            with self.state.lock:
                rm = self.state.cfg.setdefault("res_matrix", {})
                for rk_a in ("hide", "log", "fiber", "ore", "rock"):
                    rr = rm.setdefault(rk_a, {"on": True, "min_t": 4, "max_t": 8, "e0": True, "e1": True, "e2": True, "e3": True, "e4": True, "arrow": True})
                    rr["on"] = True
                    rr["arrow"] = True
                    for ei_a in range(5):
                        rr[f"e{ei_a}"] = True
            self.state.save_settings()
            for rk_a, wdict in getattr(self, "_res_mat_widgets", {}).items():
                for fk_a in ("on", "arrow", "e0", "e1", "e2", "e3", "e4"):
                    wdict[fk_a].blockSignals(True)
                    wdict[fk_a].setChecked(True)
                    wdict[fk_a].blockSignals(False)
            for k, v in (
                ("res_hide", True), ("res_log", True), ("res_fiber", True), ("res_ore", True), ("res_rock", True),
                ("ench_0", True), ("ench_1", True), ("ench_2", True), ("ench_3", True), ("ench_4", True),
                ("show_living_resources", True), ("show_tracks", True), ("show_mobs", True),
                ("show_mists", True), ("show_chests", True), ("show_dungeons", True), ("show_fishing", True),
            ):
                self._sync_chk_everywhere(k, v)
            self.state.trigger_banner("🌐 عرض الكل: كل الموارد والوحوش والتتبّع والميست مفعّلين!", "#334155", 0, flash=False)
            self.overlay.update()
            return
        elif mode == "mists":
            self._set_cfg("focus_mode", "mists")
            self._set_cfg("single_focus", "all")
            self.z_slider.setValue(82)
            for k, v in (("show_mists", True), ("show_abbey", True), ("show_wisp_cages", True), ("mob_mist_bosses", True), ("show_chests", True)):
                self._set_cfg(k, v)
                if k in self._chk_map:
                    self._chk_map[k].setChecked(v)
            self.state.trigger_banner("🟣 وضع صيّاد الـ Mists & Knightfall Abbey: تركيز كامل على البوابات والزعماء!", "#7C3AED", 0, flash=False)
            self.overlay.update()
            return
        elif mode == "pvp":
            self.z_slider.setValue(60)
            for k, v in (("detect_players", True), ("show_hitboxes", True), ("show_enemy_cooldowns", True), ("show_dps_meter", True)):
                if k in self._chk_map:
                    self._chk_map[k].setChecked(v)
        self.state.trigger_banner(f"⚡ تم تفعيل وضع السولوا: {mode.upper()}", "#0891B2", 0, flash=False)

    def _poll_hotkeys(self):
        try:
            u32 = ctypes.windll.user32
            mapping = {
                0x70: self.trigger_screen_profile_scan,       # F1 Instant Zero-Ban Profile Scan (open I + press F1!)
                0x71: self.overlay.toggle_full_zone_m_map,    # F2 Full-Zone M-Map!
                0x72: lambda: self.state.start_demo_mode(not self.state.demo_mode),  # F3 Demo Toggle!
                # 0x73 (F4) disabled to prevent accidental map disappearance (toggle Glass Mode in Map tab if desired!)
                0x74: lambda: self.apply_preset("caerleon"),
                0x75: lambda: self.apply_preset("fame"),
                0x76: lambda: self.apply_preset("gather"),
                0x6B: lambda: self.overlay._step_zoom(0.08),   # Numpad + Instant Zoom In!
                0x6D: lambda: self.overlay._step_zoom(-0.08),  # Numpad - Instant Zoom Out!
                0x77: lambda: self.overlay.set_locked(not self.overlay.locked),
                0x78: self.start_pie,
                0x79: self.btn_pill.click,
                0x7A: self.btn_stream.click,  # F11 Stream-Proof!
                0x7B: self.overlay.capture_current_zone_map_from_game,  # F12 Instant Real Map Capture!
                0x2D: self.btn_vis.click,
                0x23: lambda: self.stop_autofarm("🛑 إيقاف طوارئ [END]"),
                0x13: lambda: self.stop_autofarm("🛑 إيقاف طوارئ [PAUSE]"),
            }
            for vk, fn in mapping.items():
                down = bool(u32.GetAsyncKeyState(vk) & 0x8000)
                if down and not self._hk_prev.get(vk, False):
                    fn()
                self._hk_prev[vk] = down

            # v28.0 ZERO-TOUCH AUTO-VISION HOOKS (Inside Albion Online ONLY!):
            # 1) Pressing 'N' (Local Map ONLY — never 'M' World Map!) -> Auto-verifies N-Map OPENED & captures 1:1 map!
            for map_vk in (0x4E,):
                mk_down = bool(u32.GetAsyncKeyState(map_vk) & 0x8000)
                if mk_down and not self._hk_prev.get(map_vk, False):
                    if time.time() >= getattr(self.state, "_suppress_n_hotkey_until", 0.0) and self.state.cfg.get("auto_sync_map_on_m", True) and is_albion_foreground(own_titles=()):
                        # v61.6 ZERO-HANG ONCE-PER-ZONE CHECK: 0ms instant skip if this zone is ALREADY captured (or safe city)!
                        with self.state.lock:
                            _n_zid = str(self.state.zone_id or "")
                            _n_inst = self.state.in_mist or self.state.in_abbey or any(k in _n_zid.upper() for k in ("MIST", "ABBEY", "DNG", "CORRUPT", "HELLGATE"))
                            _n_safe = (self.state.get_effective_pvp() == "safe") and (not _n_inst)
                        _already_has_n = (not _n_zid) or _n_safe or self.state.db.has_captured_map_for_zone(_n_zid)
                        if (not _already_has_n) and (not getattr(self.overlay, "_n_cap_busy", False)):
                            # Fire once after N-Map opens (320ms) with force_refresh=False (never re-captures on future N presses!)
                            QTimer.singleShot(320, lambda: self.overlay.capture_current_zone_map_from_game(auto_mode=True, force_refresh=False, shot_before=None))
                self._hk_prev[map_vk] = mk_down

            # 2) Pressing 'I' (Inventory) -> Auto-verifies Inventory open & reads Name, Real IP, Silver, Gold & Bag!
            i_down = bool(u32.GetAsyncKeyState(0x49) & 0x8000)
            if i_down and not self._hk_prev.get(0x49, False):
                if self.state.cfg.get("auto_sync_profile_on_i", False) and is_albion_foreground(own_titles=()):
                    QTimer.singleShot(420, lambda: self.trigger_screen_profile_scan(auto_mode=True, hud_only=False))
            self._hk_prev[0x49] = i_down
        except Exception:
            pass

    def _sync_lock_btn(self, locked: bool):
        self.btn_lock.blockSignals(True)
        self.btn_lock.setChecked(locked)
        self.btn_lock.setText("🔒 مثبت للعب (Click-Through) [F8]" if locked else "🔓 تحريك الرادار [F8]")
        self.btn_lock.blockSignals(False)

    def on_zone_changed(self, zname: str):
        pvp_map = {"safe": "🔵 Safe", "yellow": "🟡 Yellow", "red": "🔴 Red", "black": "⚫ Black"}
        ptag = pvp_map.get(self.state.zone_pvp, "")
        self.zone_lbl.setText(f"📍 الخريطة: {zname} (T{self.state.zone_tier} • {ptag})")
        self.refresh_zone_advisor()
        # v61.2: Zero auto-N key presses on zone entry — native cluster.bin terrain & clean maps load silently!
        # v57.0 Zero-Fake-Data: NEVER run silent OCR on zone enter (use EV_UPDATE_MONEY + Europe API via ✏️ button!)

    def _mark_players_dirty(self):
        self._players_ui_dirty = True

    def _toggle_builds_monitor2_only(self, on: bool):
        self._set_cfg("builds_on_monitor2_only", bool(on))
        self.btn_m2_builds_only.setText("📺 البيلدات هنا بس (0 زحمة على اللعبة) ✅" if on else "🎮 عرض #1 بيلد على اللعبة")
        if hasattr(self, "build_strip"):
            self.build_strip.instant_refresh()

    def _refresh_monitor2_live_builds(self, plist: list[dict], lp_x: float, lp_y: float, ang: float, flp: bool):
        if not hasattr(self, "m2_players_box"):
            return
        while self.m2_players_box.count() > 0:
            it = self.m2_players_box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        if not plist:
            self.m2_players_hdr.setText("👥 مين بيعدّي عليك دلوقتي؟ (الشاشة التانية — الطريق أمان)")
            lbl_e = QLabel("✅ الطريق فاضي وأمان — أي لاعب يدخل مدى 85m هيظهر هنا فوراً بصور بيلده الكامل وقرار الـ AI!")
            lbl_e.setStyleSheet("color: #94A3B8; font-size: 11.5px; font-weight: 700; padding: 6px;")
            self.m2_players_box.addWidget(lbl_e)
            return

        now_m2 = time.time()
        with self.state.lock:
            my_ip = int(self.state.self_own_ip or self.state.cfg.get("my_ip", 0) or 0)
            eff_pvp = self.state.get_effective_pvp()
        if eff_pvp == "safe" and self.state.cfg.get("clean_millions_mode", True) and not self.state.demo_mode:
            self.m2_players_hdr.setText(f"🏙️ منطقة آمنة — حواليك {len(plist)} لاعب (مفيش أي خطر هنا)")
            lbl_safe = QLabel("✅ أنت في مدينة أو بوابة آمنة — قائمة اللعيبة مخفية عشان الشاشة تفضل نظيفة، وهتشتغل تلقائياً أول ما تطلع برّه!")
            lbl_safe.setStyleSheet("color: #86EFAC; font-size: 11.5px; font-weight: 700; padding: 6px;")
            lbl_safe.setWordWrap(True)
            self.m2_players_box.addWidget(lbl_safe)
            return

        hostile_cnt = sum(1 for x in plist if x.get("verdict") not in ("gatherer", "ally"))
        self.m2_players_hdr.setText(f"👥 بيعدّي عليك دلوقتي: {len(plist)} لاعب ({hostile_cnt} محتمل خطر) — البيلدات الكاملة لحظياً")

        cap_m2 = 5 if self.state.cfg.get("clean_millions_mode", True) else 10
        for pl in plist[:cap_m2]:
            verd = SelfEvolvingAIBrain.evaluate_player_threat(pl, my_ip, hostile_cnt, eff_pvp)
            card = QFrame()
            v = pl.get("verdict", "neutral")
            juicy = bool(pl.get("juicy_loot", False))
            card.setObjectName("PlayerCardGanker" if (v == "ganker" or verd["risk"] >= 75) else ("PlayerCardJuicy" if juicy else ("PlayerCardPrey" if v == "prey" else "PlayerCardNeutral")))
            cl = QHBoxLayout(card)
            cl.setContentsMargins(10, 6, 10, 6)
            cl.setSpacing(8)

            ip_v = int(pl.get("ip") or 0)
            ip_s = f"{ip_v} ({'+' if ip_v >= my_ip else ''}{ip_v - my_ip})" if (ip_v > 0 and my_ip > 150) else (f"{ip_v}" if ip_v > 0 else "?")
            loc_s = f"{int(math.hypot(pl['x']-lp_x, pl['y']-lp_y))}m {compute_direction_label(pl['x']-lp_x, pl['y']-lp_y, ang, flp)}" if pl.get("has_pos") else "85m"
            st_s = f"⏱نزل {pl['dismount_until']-now_m2:.1f}s!" if pl.get("dismount_until", 0.0) > now_m2 else ("🐎راكب" if pl.get("mounted") else "🦶نازل")
            g_s = f" [{pl['guild'][:10]}]" if pl.get("guild") else ""

            info_v = QVBoxLayout()
            info_v.setSpacing(2)
            l1 = QLabel(f"<b style='color:{verd['color']};'>{verd['action']}</b>  •  <b>{pl.get('name','?')}{g_s}</b>  |  IP: <b>{ip_s}</b>  |  {st_s}  |  <b>{loc_s}</b>")
            l1.setStyleSheet("background: transparent; font-size: 11.5px;")
            info_v.addWidget(l1)

            bslots = pl.get("build_slots") or []
            if bslots:
                b_names = " • ".join(sn for _, _, sn in bslots[:5] if sn)
                l2 = QLabel(f"🛡️ البيلد: {b_names}")
                l2.setStyleSheet("background: transparent; color: #CBD5E1; font-size: 10.8px; font-weight: 700;")
                info_v.addWidget(l2)
            cl.addLayout(info_v, 1)

            # 6 REAL Visual Build Icons on the right side of the Monitor-2 card!
            if bslots:
                grow = QHBoxLayout()
                grow.setSpacing(3)
                for s_idx, uid, short_nm in bslots[:6]:
                    il = QLabel()
                    il.setFixedSize(30, 30)
                    il.setAlignment(Qt.AlignCenter)
                    il.setToolTip(short_nm)
                    il.setStyleSheet(f"background:#0D0A14; border:1px solid {'#FACC15' if s_idx == 0 else '#334155'}; border-radius:4px; font-size:8px; color:#CBD5E1;")
                    pm = self.db.get_item_pixmap(uid, on_loaded_cb=self.state.players_changed.emit)
                    if pm:
                        il.setPixmap(pm.scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                    else:
                        il.setText(short_nm[:3])
                    grow.addWidget(il)
                cl.addLayout(grow)
            self.m2_players_box.addWidget(card)

    def _flush_players_ui(self):
        if not self._players_ui_dirty:
            return
        if (not self.isVisible()) or self.isMinimized():
            return
        self._players_ui_dirty = False
        self.refresh_players_ui()

    def refresh_players_ui(self):
        self._players_ui_dirty = False
        now = time.time()
        with self.state.lock:
            lp_x, lp_y = self.state.lp_x, self.state.lp_y
            zname = self.state.zone_name
            ang = self.state.cfg.get("map_angle", 135)
            flp = bool(self.state.cfg.get("flip_x", True))
            all_p = list(self.state.players.values())

        prio_ord = {"ganker": 0, "prey": 1, "neutral": 2, "gatherer": 3}
        plist = sorted(
            all_p,
            key=lambda x: (prio_ord.get(x.get("verdict", "neutral"), 2), not x.get("juicy_loot", False), math.hypot(x["x"] - lp_x, x["y"] - lp_y))
        )
        cur_sig = (
            len(plist),
            tuple(
                (p["id"], p.get("verdict"), int(p.get("hp_pct", 100)) // 10, int(p.get("ip", 0)),
                 int(math.hypot(p["x"] - lp_x, p["y"] - lp_y)) // 6)
                for p in plist[:12]
            ),
        )
        if cur_sig == getattr(self, "_last_players_ui_sig", None):
            return
        self._last_players_ui_sig = cur_sig

        while self.players_lay.count() > 1:
            item = self.players_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self._refresh_monitor2_live_builds(plist, lp_x, lp_y, ang, flp)
        if not plist:
            empty = QLabel("✅ الطريق أمان تماماً — لا يوجد لاعبون حولك حالياً")
            empty.setStyleSheet("color: #64748B; padding: 14px; font-weight: 700;")
            self.players_lay.insertWidget(0, empty)
            return

        extra_cnt = max(0, len(plist) - 16)
        for pl in plist[:16]:
            card = QFrame()
            v = pl["verdict"]
            juicy = bool(pl.get("juicy_loot", False))
            card.setObjectName("PlayerCardGanker" if v == "ganker" else ("PlayerCardJuicy" if juicy else ("PlayerCardPrey" if v == "prey" else "PlayerCardNeutral")))
            cl = QHBoxLayout(card)
            cl.setContentsMargins(10, 6, 8, 6)

            _pm_c = pl.get("pvp_match") or {}
            _hp_c = int(pl.get("hp_pct", 100))
            tag = _pm_c.get("badge") or ("⚠️ جانكر" if v == "ganker" else ("💰 شنطة تقيلة" if juicy else ("🎯 صيدة" if v == "prey" else "👤 لاعب")))
            if _hp_c <= 55:
                tag += f" · 🩸{_hp_c}%"
            dist = int(math.hypot(pl["x"] - lp_x, pl["y"] - lp_y))
            dir_ar = compute_direction_label(pl["x"] - lp_x, pl["y"] - lp_y, ang, flp)
            dps_txt = f" | ⚡{pl['dps']} DPS" if pl.get("dps", 0) >= 200 else ""
            cds = pl.get("cooldowns") or {}
            cd_str = " ".join(f"[{k}:{int(t-now)}s]" for k, t in cds.items() if t > now)
            if cd_str:
                cd_str = f" | ⏱ {cd_str}"

            info_col = QVBoxLayout()
            info_col.setSpacing(3)
            g_tag = f" [{pl['guild'][:12]}]" if pl.get("guild") else ""
            lbl = QLabel(f"<b>{tag}</b> • {pl['name']}{g_tag} | IP: <b>{pl['ip'] or '?'}</b> | ⚔️ {pl['weapon'] or '—'}{dps_txt}{cd_str} | <b>{dist}m {dir_ar}</b>")
            lbl.setStyleSheet("background: transparent;")
            info_col.addWidget(lbl)

            # v18.0 Visual Albion Gear Strip (Weapon, Offhand, Head, Armor, Shoes, Mount — fetched on-demand!)
            if self.state.cfg.get("show_player_gear_icons", True) and pl.get("equip"):
                gear_row = QHBoxLayout()
                gear_row.setContentsMargins(0, 0, 0, 0)
                gear_row.setSpacing(3)
                eq_list = pl.get("equip") or []
                for slot_idx in (0, 1, 2, 3, 4, 7, 8):
                    if slot_idx < len(eq_list) and eq_list[slot_idx] and int(eq_list[slot_idx]) > 0:
                        unm, _ = self.db.get_item_info(int(eq_list[slot_idx]))
                        if unm:
                            pm = self.db.get_item_pixmap(unm, on_loaded_cb=self.state.players_changed.emit)
                            if pm:
                                il = QLabel()
                                il.setToolTip(unm)
                                il.setStyleSheet("background: rgba(15, 18, 28, 190); border: 1px solid #334155; border-radius: 4px;")
                                il.setPixmap(pm.scaled(24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                                il.setFixedSize(26, 26)
                                gear_row.addWidget(il)
                gear_row.addStretch()
                info_col.addLayout(gear_row)

            cl.addLayout(info_col, 1)

            ping_txt = f"[{zname}] {tag} {pl['name']}{g_tag} ({pl['weapon'] or '?'}) IP:{pl['ip'] or '?'} — {dist}m {dir_ar}"
            b_cp = QPushButton("📋 نسخ")
            b_cp.setObjectName("CopyBtn")
            b_cp.clicked.connect(lambda checked=False, t=ping_txt: self.copy_ping(t))
            cl.addWidget(b_cp)

            self.players_lay.insertWidget(self.players_lay.count() - 1, card)
        if extra_cnt > 0:
            more_lbl = QLabel(f"➕ يوجد {extra_cnt} لاعب إضافي في نفس المنطقة (مخفيين لحماية الأداء)")
            more_lbl.setStyleSheet("color: #94A3B8; font-size: 11px; font-weight: 700; padding: 4px;")
            self.players_lay.insertWidget(self.players_lay.count() - 1, more_lbl)

    def _tick_ui(self):
        self.evo.save_learned(force=False)
        self.plugin_mgr.dispatch_tick(self.state)
        now = time.time()
        if self.pie_end:
            rem = int(self.pie_end - now)
            if rem <= 0:
                self.pie_btn.setText("🥧 Pork Pie: خلصت! كل واحدة جديدة")
                self.pie_end = None
                self._pie_warned_60 = False
                self.state.trigger_banner("🥧 الـ Pork Pie خلصت! كل واحدة جديدة عشان ماتخسرش 15% بونص", "#D97706", 740, flash=False)
            else:
                if rem <= 60 and not getattr(self, "_pie_warned_60", False):
                    self._pie_warned_60 = True
                    self.state.trigger_banner("⏰ فاضل دقيقة واحدة على انتهاء الـ Pork Pie!", "#F59E0B", 680, flash=False)
                m, s = divmod(rem, 60)
                self.pie_btn.setText(f"🥧 Pork Pie: {m:02d}:{s:02d}")

        with self.state.lock:
            zid = self.state.zone_id
            lp_x, lp_y = self.state.lp_x, self.state.lp_y
            nearby_val = sum(
                self.db.estimate_silver(h["kind"], h["tier"], h["ench"], h["size"])
                for h in self.state.harvestables.values()
                if math.hypot(h["x"] - lp_x, h["y"] - lp_y) <= 95
            )
            mobs_snap = list(self.state.mobs.values())
            players_snap = list(self.state.players.values())
            zstats = dict(self.state.zone_stats)
            ring_sec = len(self.state.replay_ring) // 2

        with self.db.lock:
            live_gp = int(self.db.live_gold_price or 0)
            live_prem = int(self.db.live_premium_price or 0)
        prem_target = live_prem if live_prem >= 5_000_000 else int(self.state.cfg.get("premium_target_silver", 28_000_000))
        lsum = self.state.ledger.get_summary(premium_price=prem_target)
        elapsed_m, elapsed_s = divmod(lsum["elapsed_sec"], 60)
        trip_s = lsum["trip_total_silver"]
        bag_s = lsum["bag_value"]
        trip_f = lsum["trip_fame"]
        silver_hr = lsum["silver_per_hr"]
        fame_hr = lsum["fame_per_hr"]
        prem_hrs = lsum.get("premium_hours", 0.0)

        fmt_k = lambda v: f"{v/1000000:.2f}M" if v >= 1_000_000 else (f"{v/1000:.1f}K" if v >= 1000 else str(v))
        with self.state.lock:
            p_sync = self.state.self_profile_synced
            p_cname = self.state.self_char_name
            p_gname = self.state.self_guild_name
            p_fname = self.state.self_faction_name
            p_api_ok = bool(self.state.self_api_profile)
            p_srv = self.state.self_server_tag
            p_sil_ok = self.state.self_silver_known
            p_ip_ok = self.state.self_ip_known
            p_sil = self.state.self_silver
            p_gld = self.state.self_gold
            p_tfame = self.state.self_total_fame
            p_gfame = self.state.self_gather_fame
            p_lp = self.state.self_lp
            p_foc = self.state.self_focus
            p_mgt = self.state.self_might
            p_ip = self.state.self_own_ip
            p_wep = self.state.self_weapon_name
            p_tools = dict(self.state.self_tools_tier)
            p_bag_live = max(bag_s, self.state.self_bag_est)
            p_pkts = self.state.self_packets_read

        if hasattr(self, "prof_sync_lbl"):
            if p_sync or p_cname or p_sil_ok:
                self.prof_sync_lbl.setText(f"🟢 بروفيلك متصل Live ({p_srv} • {p_pkts} حزمة)")
                self.prof_sync_lbl.setStyleSheet(
                    "background: rgba(34, 197, 94, 0.16); color: #86EFAC; border: 1px solid #22C55E; "
                    "border-radius: 6px; padding: 3px 5px; font-weight: 900; font-size: 10.2px;"
                )
            else:
                self.prof_sync_lbl.setText("🟡 اعبر بوابة ماب لقراءة بروفيلك Live")

            g_part = f" [{p_gname}]" if p_gname else ""
            f_part = f" • {p_fname}" if p_fname else ""
            self.prof_name_lbl.setText(f"👤 {p_cname or 'بانتظار الدخول'}{g_part}{f_part}")

            if hasattr(self, "prof_verify_lbl"):
                v1 = "✅ الاسم" if p_cname else "⏳ الاسم"
                v2 = "✅ الفيم API" if p_api_ok else "⏳ API"
                v3 = "✅ IP" if p_ip_ok else "⏳ IP"
                v4 = "✅ السيلفر" if p_sil_ok else "⏳ السيلفر"
                self.prof_verify_lbl.setText(f"{v1} • {v2} • {v3} • {v4}")

            sil_txt = f"{p_sil:,}" if (p_sil_ok and p_sil < 100_000) else (fmt_k(p_sil) if p_sil_ok else "التقط 1 كوين")
            self.prof_wallet_lbl.setText(f"🪙 السيلفر: {sil_txt}  |  Gold: {p_gld:,}")

            ip_txt = str(p_ip) if (p_ip_ok and p_ip > 0) else "غيّر قطعة"
            self.prof_gear_lbl.setText(f"⚔️ {p_wep or 'بانتظار اللبس'}  |  IP: {ip_txt}")

            t_short = " ".join(f"{k[0].upper()}T{v}" for k, v in p_tools.items()) if p_tools else "—"
            tf_txt = fmt_k(p_tfame) if p_tfame > 0 else ("0 (جديد)" if p_api_ok else "—")
            gf_part = f" (جمع: {fmt_k(p_gfame)})" if p_gfame > 0 else ""
            self.prof_fame_tot_lbl.setText(f"⭐ فيم الأكونت: {tf_txt}{gf_part}  |  أدوات: {t_short}")

            self.prof_pts_lbl.setText(f"📘 LP: {p_lp}  •  Focus: {p_foc:,}  •  Might: {p_mgt:,}")

        self.kpi_bag_lbl.setText(f"🎒 شنطتك: {fmt_k(p_bag_live)}  |  💰 الطلعة: +{fmt_k(trip_s)}")
        prem_m_str = f"{prem_target/1_000_000:.2f}M"
        gp_str = f" (Gold: {live_gp:,})" if live_gp > 0 else ""
        if prem_hrs > 0:
            self.kpi_prem_lbl.setText(f"👑 Premium الحي {prem_m_str}{gp_str} • ~{prem_hrs:.1f}h")
        else:
            self.kpi_prem_lbl.setText(f"👑 Premium الحي: {prem_m_str}{gp_str}")
        _, _, fresh_txt = self.state.get_zone_freshness()
        self.kpi_fresh_lbl.setText(fresh_txt)
        self.kpi_refine_lbl.setText(lsum.get("refine_advice", ""))
        self.sess_summary_lbl.setText(
            f"مكسب الطلعة: +{trip_s:,} Silver  |  قيمة الشنطة: {bag_s:,}  |  فيم: {trip_f:,}  |  المدة: {elapsed_m:02d}:{elapsed_s:02d}"
        )

        l_lines = [
            f"[{it['ts']}] {'🪙' if it['is_silver'] else '📦'} +{it['amount']}x {it['label']}  (+{it['value']:,} Silver)"
            for it in lsum["loot_feed"][:25]
        ]
        self.loot_feed_box.setPlainText("\n".join(l_lines) if l_lines else "ابدأ التجميع أو قتل الوحوش — أي مورد أو لوت أو سيلفر يدخل شنطتك هيظهر هنا فوراً بسعر سوق أوروبا الحقيقي!")

        merged_z = {}
        for zn, d in lsum["zone_profits"].items():
            merged_z[zn] = {"silver": d["silver"], "fame": d["fame"], "nodes": zstats.get(zn, {}).get("nodes", 0)}
        for zn, d in zstats.items():
            if zn not in merged_z:
                merged_z[zn] = d
        ranked = sorted(merged_z.items(), key=lambda kv: kv[1]["silver"] + kv[1]["fame"], reverse=True)
        zlines = [f"🏆 {zn}:  💰 +{d['silver']:,} Silver  |  ⚡ {d['fame']:,} Fame  |  🪓 {d['nodes']} نود" for zn, d in ranked[:8]]
        self.best_zones_box.setPlainText("\n".join(zlines) if zlines else "ابدأ الطلعة وسيتم ترتيب أعلى المابات ربحاً هنا تلقائياً.")

        self.replay_lbl.setText(f"المخزّن في الصندوق الأسود: {ring_sec} ثانية (حد أقصى 60s)")
        # v59.0 ULTRA-LIGHT FIX: NEVER run background screenshot/OCR probing while playing unless explicitly enabled!
        if (self.state.cfg.get("auto_sync_profile_on_i", False) and not self.state.self_ip_known
                and not getattr(self, "_ocr_busy", False) and (now - getattr(self, "_last_bg_inv_chk", 0.0)) >= 6.0):
            self._last_bg_inv_chk = now
            if is_albion_foreground(own_titles=()):
                win_bg = get_albion_window_rect()
                if win_bg:
                    def _bg_inv_probe(w_rect=win_bg):
                        if quick_check_inventory_open(w_rect):
                            QTimer.singleShot(50, lambda: self.trigger_screen_profile_scan(auto_mode=True, hud_only=False))
                    threading.Thread(target=_bg_inv_probe, daemon=True).start()

        # v36.0 Continuous 1Hz Strategic Intel Watchdog (runs even while dashboard is minimized!)
        with self.state.lock:
            z_b_i = self.db.get_zone_info(self.state.zone_id).get("bounds")
            z_p_i = self.state.get_effective_pvp()
            cur_zid_i = self.state.zone_id
            pls_i = list(self.state.players.values())
        for pl_i in pls_i:
            sc_warn = self.state.intel.check_naked_scout(pl_i, z_b_i, z_p_i)
            if sc_warn:
                self.state.trigger_banner(sc_warn, "#D97706", 880, priority="high", chime_kind="ganker", flash=True)
        for rr in self.state.intel.poll_upcoming_rare_respawns(cur_zid_i):
            if self.state.matches_resource_filter(rr.get("kind", "hide"), int(rr.get("tier", 6)), int(rr.get("ench", 0)), for_arrow=False):
                self.state.trigger_banner(
                    f"💎 مورد نادر T{rr['tier']}.{rr['ench']} {rr['kind'].upper()} هيرجع خلال {rr['rem_sec']}s في الماب!",
                    "#FACC15", 820, priority="high", chime_kind="jackpot", flash=False
                )

        # v59.1 Run Zero-Gate zone auto-detect BEFORE Dashboard Auto-Sleep so mid-map startup locks immediately!
        self._maybe_zero_gate_zone_sync(force=False)

        # v59.0 ULTRA-LIGHT DASHBOARD AUTO-SLEEP: When playing Albion on 1 monitor (dashboard hidden/covered),
        # skip heavy dashboard text/layout rebuilds -> cuts Python CPU by ~85% while keeping overlays 100% live!
        if self.isMinimized() or (not self.isVisible()) or (
            self.state.cfg.get("zero_fps_drop_mode", True)
            and (not self.state.cfg.get("monitor2_mode", False))
            and (not self.isActiveWindow())
            and is_albion_foreground(own_titles=())
        ):
            return
        self._update_autofarm_ui()
        self.fps_lbl.setText("🔋 الأداء: 14 FPS ECO (سكون)" if self.overlay.is_idle_eco else "⚡ الأداء: 60 FPS • 1ms Native-Sync")
        if hasattr(self, "sh_headline_lbl"):
            with self.state.lock:
                s_cname = self.state.self_char_name
                s_sil = self.state.self_silver
                s_lp = self.state.self_lp
                s_foc = self.state.self_focus
                s_mgt = self.state.self_might
                s_bag = max(bag_s, self.state.self_bag_est)
                s_ip = self.state.self_own_ip or int(self.state.cfg.get("my_ip", 900))
                s_tools = dict(self.state.self_tools_tier)
                s_jc = self.state.self_journal_claimable
                s_zn = self.state.zone_name
                s_pvp = self.state.get_effective_pvp()
                s_zt = self.state.zone_tier
                s_zel = max(0.0, now - self.state.zone_enter_ts)
                s_fm = str(self.state.cfg.get("focus_mode", "dual"))
                s_sp = bool(self.state.safe_portal)
                g_cnt_sh = sum(1 for pl in players_snap if pl.get("verdict") == "ganker")
            fpct_sh, _, _ = self.state.get_zone_freshness()
            top_zn = getattr(self, "_top_rec_zone_name", "")
            analysis = SuperHeroBrain.analyze_situation(
                char_name=s_cname,
                silver=s_sil, silver_known=p_sil_ok,
                gold_price=live_gp, premium_price=prem_target,
                bag_value=s_bag, own_ip=s_ip,
                learning_points=s_lp, focus_points=s_foc, might_points=s_mgt,
                journal_claimable=s_jc, tools_tier=s_tools,
                zone_name=s_zn, zone_pvp=s_pvp, zone_tier=s_zt,
                zone_elapsed_sec=s_zel, session_elapsed_sec=float(lsum["elapsed_sec"]),
                fresh_pct=fpct_sh,
                fame_per_hr=fame_hr, silver_per_hr=silver_hr,
                focus_mode=s_fm, top_zone_name=top_zn, top_zone_city="Thetford/Bridgewatch",
                has_safe_portal=s_sp, ganker_count=g_cnt_sh,
            )
            self.sh_headline_lbl.setText(analysis["headline"])
            self.sh_detail_lbl.setText(analysis["detail"])
            self.sh_eta_lbl.setText(f"{analysis['spec_eta']}   |   {analysis['prem_eta']}")
            self.sh_lp_lbl.setText(analysis["lp_tip"])
            ftip = analysis.get("fun_tip") or ""
            self.sh_fun_lbl.setVisible(bool(ftip))
            if ftip:
                self.sh_fun_lbl.setText(ftip)
            t_str = " ".join(f"{k.upper()}:T{v}" for k, v in s_tools.items()) if s_tools else "تلقائي"
            cn_disp = s_cname or "بانتظار الدخول"
            sil_disp = (f"{s_sil:,}" if s_sil < 100_000 else fmt_k(s_sil)) if p_sil_ok else "التقط 1 سيلفر (أو ✏️)"
            ip_disp = str(p_ip) if (p_ip_ok and p_ip > 0) else "غيّر قطعة لبس"
            self.sh_char_lbl.setText(
                f"👤 {cn_disp}  |  🪙 السيلفر: {sil_disp}  |  ⚔️ IP: {ip_disp}  |  🎒 الشنطة: {fmt_k(s_bag)}  |  ⛏️ أدواتك: {t_str}"
            )
            bld = SuperHeroBrain.recommend_build(s_sil, s_fm, s_ip, silver_known=p_sil_ok)
            self.sh_build_title.setText(bld["title"])
            self.sh_build_gear.setText(f"🛡️ اللبس: {bld['gear']}  |  🍖 الأكل: {bld['food']}")
            self.sh_build_why.setText(f"✅ {bld['why']}  —  {bld['rule_note']}")

            # v27.0 Feed live session delta into Self-Evolving AI Memory & update Milestone Tracker!
            with self.state.lock:
                dt_ai = max(0.0, now - self.state._last_ai_rec_ts)
                d_sil_ai = max(0, trip_s - self.state._last_ai_silver)
                d_fam_ai = max(0, trip_f - self.state._last_ai_fame)
                if dt_ai >= 5.0:
                    self.state._last_ai_rec_ts = now
                    self.state._last_ai_silver = trip_s
                    self.state._last_ai_fame = trip_f
                in_m_ai = self.state.in_mist
                in_ab_ai = self.state.in_abbey
                pstats = dict(self.state.packet_stats)
            if dt_ai >= 5.0 and s_zn:
                self.state.ai_brain.record_sample(
                    zone_name=s_zn, zone_pvp=s_pvp, zone_tier=s_zt,
                    is_mist=in_m_ai, is_abbey=in_ab_ai,
                    dt_sec=min(dt_ai, 15.0), delta_silver=d_sil_ai, delta_fame=d_fam_ai,
                    gankers_seen=g_cnt_sh, cur_silver=s_sil if p_sil_ok else 0, cur_ip=s_ip,
                )
            if hasattr(self, "ai_ms_title"):
                ms, ms_pct, lvl_up = self.state.ai_brain.get_current_milestone(s_sil if p_sil_ok else 0, premium_price=prem_target)
                self.ai_ms_title.setText(f"🚀 {ms['name']}  •  التركيز: {ms['focus']}")
                self.ai_ms_bar.setValue(int(ms_pct))
                rem_ms = max(0, ms["target_s"] - (s_sil if p_sil_ok else 0))
                self.ai_ms_bar.setFormat(f"{ms_pct:.0f}%  (فاضل {fmt_k(rem_ms)} Silver للهدف القادم)")
                steps_txt = "\n".join(f"{idx+1}) {st}" for idx, st in enumerate(ms["steps"]))
                self.ai_ms_steps.setText(steps_txt)
                self.ai_learned_lbl.setText(self.state.ai_brain.get_personal_learned_insights())
                self.pkt_health_lbl.setText(
                    f"📡 حزم اللعبة الحية ({pstats['total']:,}): 🌫️ Mists: {pstats['mists']} • ⚔️ Mobs: {pstats['mobs']} • 🪓 Res: {pstats['res']} • 📦 Chests: {pstats['chests']} • 📈 Market: {pstats['market']}"
                )
                if hasattr(self, "sh_eff_lbl"):
                    with self.state.lock:
                        m_near = len(self.state.mists)
                    eff_rep = SelfEvolvingAIBrain.compute_efficiency_report(
                        fame_per_hr=fame_hr, silver_per_hr=silver_hr,
                        bag_value=s_bag, own_ip=s_ip,
                        zone_elapsed_sec=s_zel, trip_fame=trip_f, trip_silver=trip_s,
                        zone_pvp=s_pvp, crowd_count=len(players_snap), mists_nearby=m_near,
                    )
                    self.sh_eff_lbl.setText(f"{eff_rep['line']}\n🎯 {eff_rep['move_now']}")
                if hasattr(self, "sh_fast_growth_lbl") and hasattr(self, "autofarm"):
                    now_fg = time.time()
                    if (now_fg - getattr(self, "_last_fg_ui_ts", 0.0)) >= 3.0:
                        self._last_fg_ui_ts = now_fg
                        with self.state.lock:
                            fg_zid = str(self.state.zone_id or "")
                            fg_znm = str(self.state.zone_name or "")
                            fg_ip = int(self.state.self_own_ip or self.state.cfg.get("my_ip", 0) or 0)
                            fg_tools = dict(self.state.self_tools_tier or {})
                        gf_plan = FastGrowthAccelerator.build_growth_plan(
                            game_files=self.autofarm.game_files,
                            cur_zone_id=fg_zid, cur_zone_name=fg_znm,
                            own_ip=fg_ip, tools_tier=fg_tools,
                            price_fn=lambda uid: self.db.market_prices.get(uid, 0),
                        )
                        self.sh_fast_growth_lbl.setText(
                            f"{self.autofarm.game_files.status_text}\n{gf_plan['summary_block']}"
                        )
                        if hasattr(self, "sh_xray_strip"):
                            with self.state.lock:
                                p_tot = int(self.state.packet_stats.get("total", 0))
                                op_mv_n = self.state.xray_op_counts.get(OP_MOVE, 0) + self.state.xray_op_counts.get(OP_MOVE_LEGACY, 0)
                                mb_n = len(self.state.mobs)
                                rs_n = len(self.state.harvestables)
                                ws_c = bool(self.state.ws_connected_ok)
                            af_s2 = self.autofarm.get_snapshot()
                            e_ok = "✅" if ws_c else "❌"
                            p_ok = f"✅({p_tot})" if p_tot > 0 else "❌(0)"
                            m_ok = f"✅({op_mv_n})" if op_mv_n > 0 else "⏳(امشي خطوة)"
                            mb_ok = f"✅({mb_n})" if mb_n > 0 else "⚪(0)"
                            rs_ok = f"✅({rs_n})" if rs_n > 0 else "⚪(0)"
                            gf_ok = "✅" if af_s2.get("game_files_found") else "🟡مدمج"
                            c_ok = f"✅({af_s2.get('raycast_err_px',0):.0f}px)" if af_s2.get("raycast_calibrated") else f"⏳({af_s2.get('raycast_samples',0)}/6)"
                            self.sh_xray_strip.setText(
                                f"🔬 الحالة الحية: المحرك {e_ok} • الباكيتات {p_ok} • حركتك {m_ok} • الوحوش {mb_ok} • الموارد {rs_ok} • ملفات اللعبة {gf_ok} • دقة الكليك {c_ok}"
                            )
                if lvl_up:
                    self.state.trigger_banner(
                        f"🎉 مبروك! عدّيت مرحلة جديدة — {ms['name']}! البيلد والخطة اتطوّروا أوتوماتيك!",
                        "#15803D", 920, chime_kind="jackpot", flash=True
                    )
                    QTimer.singleShot(250, self.refresh_armory_and_market_ui)
                    QTimer.singleShot(300, self.refresh_zone_advisor)
        if hasattr(self, "maps_cnt_lbl"):
            self.maps_cnt_lbl.setText(
                f"🗺️ الكاش: {self.db.count_cached_maps()} خريطة | 🛡️ {self.db.count_cached_items()} لبس | الماب: {self.db._map_last_status}"
            )

        _, _, density = self.state.compute_fame_clusters(mobs_snap, players_snap)
        self.density_lbl.setText(density)

        h_cnt = len(self.hotspots.get_zone_hotspots(zid)) if zid else 0
        sv_txt = f"{nearby_val/1000:.1f}K" if nearby_val >= 1000 else str(nearby_val)
        self.stats_lbl.setText(f"🗺️ Hotspots: {h_cnt} (+{self.hotspots.session_new_hotspots})  |  💰 الرزق حولك: {sv_txt} Silver")

        # v55.0 UPDATE LIVE X-RAY NEARBY JACKPOTS & MILLIONS FEED (Monitor 2 / Home Tab!)
        if hasattr(self, "xray_jackpots_lbl"):
            with self.state.lock:
                _lx, _ly = self.state.lp_x, self.state.lp_y
                _ang = float(self.state.cfg.get("map_angle", 135))
                _flp = bool(self.state.cfg.get("flip_x", True))
                _h_all = list(self.state.harvestables.values())
                _m_all = list(self.state.mists.values())
                _c_all = list(self.state.chests.values())
                _mb_all = list(self.state.mobs.values())
                _bz_s = dict(self.state.bz_intel.last_summary)
            _d_arr = {"فوقك": "⬆️", "فوق يمين": "↗️", "يمينك": "➡️", "تحت يمين": "↘️", "تحتك": "⬇️", "تحت شمال": "↙️", "شمالك": "⬅️", "فوق شمال": "↖️"}
            _rk_ar = {"hide": "جلد", "fiber": "فايبر", "ore": "أور", "log": "خشب", "rock": "حجر"}
            _jacks = []
            for _ms in _m_all:
                _en = int(_ms.get("ench", 0))
                _is_ab = bool(_ms.get("abbey", False))
                if _is_ab or _en >= 2:
                    _dm = int(math.hypot(_ms["x"] - _lx, _ms["y"] - _ly))
                    _dr = compute_direction_label(_ms["x"] - _lx, _ms["y"] - _ly, _ang, _flp)
                    _lbl = "✨ بوابة Knightfall Abbey" if _is_ab else f"🌫️ Mist .{_en} ({'أسطوري' if _en >= 4 else ('إيبك' if _en == 3 else 'نادر')})"
                    _jacks.append((900_000 if _is_ab else 400_000 + _en * 90_000, f"{_d_arr.get(_dr,'🎯')} <b>{_dm}m {_dr}</b>  —  {_lbl}"))
            for _ch in _c_all:
                _dm = int(math.hypot(_ch["x"] - _lx, _ch["y"] - _ly))
                _dr = compute_direction_label(_ch["x"] - _lx, _ch["y"] - _ly, _ang, _flp)
                _rar = str(_ch.get("rarity", "rare")).lower()
                _jacks.append((600_000 if _rar == "legendary" else 280_000, f"{_d_arr.get(_dr,'📦')} <b>{_dm}m {_dr}</b>  —  📦 صندوق {'أسطوري' if _rar == 'legendary' else 'نادر'}"))
            for _h in _h_all:
                if _h.get("size", 0) <= 0:
                    continue
                _t, _e = int(_h.get("tier", 0)), int(_h.get("ench", 0))
                if _e >= 1 or _t >= 6:
                    _dm = int(math.hypot(_h["x"] - _lx, _h["y"] - _ly))
                    if _dm <= 105:
                        _v = self.state.db.estimate_silver(_h["kind"], _t, _e, _h.get("size", 1))
                        _dr = compute_direction_label(_h["x"] - _lx, _h["y"] - _ly, _ang, _flp)
                        _vs = f"{_v/1000:.1f}K" if _v >= 1000 else str(_v)
                        _jacks.append((_v + _e * 45_000, f"{_d_arr.get(_dr,'💎')} <b>{_dm}m {_dr}</b>  —  💎 {_rk_ar.get(_h['kind'], _h['kind'])} <b>T{_t}.{_e}</b> ({_h.get('size',1)}× • {_vs} Silver)"))
            for _mb in _mb_all:
                _cat = str(_mb.get("cat") or "")
                if _cat in ("mist_boss", "drone", "boss", "miniboss", "living_res"):
                    _dm = int(math.hypot(_mb["x"] - _lx, _mb["y"] - _ly))
                    if _dm <= 105:
                        _dr = compute_direction_label(_mb["x"] - _lx, _mb["y"] - _ly, _ang, _flp)
                        if _cat == "living_res":
                            _lt, _le = int(_mb.get("tier", 5)), int(_mb.get("ench", 0))
                            if _le >= 1 or _lt >= 6:
                                _jacks.append((80_000 + _le * 50_000 + _lt * 5000, f"{_d_arr.get(_dr,'🦌')} <b>{_dm}m {_dr}</b>  —  🦌 حيوان مورد <b>T{_lt}.{_le}</b>"))
                        else:
                            _jacks.append((320_000 if _cat in ("mist_boss", "drone") else 150_000, f"{_d_arr.get(_dr,'🐉')} <b>{_dm}m {_dr}</b>  —  {'🐉 زعيم ميست' if _cat == 'mist_boss' else ('🤖 درون كنز' if _cat == 'drone' else '💀 بوس')} (+{_mb.get('eff_fame',0)//1000}K Fame)"))
            _jacks.sort(key=lambda x: x[0], reverse=True)
            _sph = int(_bz_s.get("silver_per_hr", 0))
            _sph_s = f"{_sph/1e6:.2f}M/h" if _sph >= 1_000_000 else f"{_sph//1000}K/h"
            self.xray_rate_pill.setText(f"{_bz_s.get('defcon_label','🟢 هادئ')}  •  {_bz_s.get('freshness_label','🌿 بكر')}  •  💰 {_sph_s}")
            if hasattr(self, "live_clarity_bar"):
                _ep = self.state.get_effective_pvp()
                if self.state.is_safe_audio_muted():
                    self.live_clarity_bar.setText(f"🔵 {self.state.zone_name or 'منطقة آمنة (المدينة)'} — الصوت مكتوم تلقائياً لراحتك (مفيش نطق لأسماء الناس) • أول ما تطلع بلاك زون هيشتغل التنبيه الصافي!")
                    self.live_clarity_bar.setStyleSheet("background: rgba(56, 189, 248, 0.12); color: #E0F2FE; border: 1.2px solid #38BDF8; border-radius: 9px; padding: 8px 12px; font-weight: 900; font-size: 12px;")
                elif self.state.active_banner and time.time() < self.state.active_banner_until:
                    _dtl = f"  —  {self.state.active_banner_detail}" if self.state.active_banner_detail else ""
                    self.live_clarity_bar.setText(f"📢 {self.state.active_banner}{_dtl}")
                    self.live_clarity_bar.setStyleSheet(f"background: rgba(220, 38, 38, 0.18); color: #FFFFFF; border: 1.5px solid {self.state.active_banner_color or '#EF4444'}; border-radius: 9px; padding: 8px 12px; font-weight: 900; font-size: 12px;")
                else:
                    self.live_clarity_bar.setText(f"🟢 {self.state.zone_name} ({_ep.upper()}) — الطريق فاضي وآمن • {_bz_s.get('freshness_label','🌿 بكر')} • سلاح الكاونتر: {self.cb_wep_counter.currentText() if hasattr(self, 'cb_wep_counter') else 'Auto'}")
                    self.live_clarity_bar.setStyleSheet("background: rgba(34, 197, 94, 0.12); color: #DCFCE7; border: 1.2px solid #22C55E; border-radius: 9px; padding: 8px 12px; font-weight: 900; font-size: 12px;")
            if _jacks:
                self.xray_jackpots_lbl.setText("<br>".join(x[1] for x in _jacks[:6]))
            else:
                self.xray_jackpots_lbl.setText("🔍 مفيش كنوز عالية في دايرة 95m حالياً — كمّل جري بالماونت وأول ما يظهر `.1–.4` أو `T6–T8` أو `Mist` أو `Abbey` هيضربلك هنا فوراً!")

    def start_pie(self):
        self.state.bz_intel.start_pork_pie_timer(30.0)
        self.pie_end = time.time() + 1800
        self._pie_warned_60 = False

    def append_log(self, line: str):
        self.log_box.appendPlainText(line)

    def _on_ws_status(self, text: str, color: str):
        self.status_lbl.setText(text)
        self.status_lbl.setStyleSheet(f"color: {color}; font-weight: 900;")

    def _find_and_copy_existing_engine(self) -> Path | None:
        """Auto-locates an already compiled SovereignEngine.exe from previous folders / Downloads and copies it here!"""
        target = BASE / ENGINE_EXE_NAME
        if target.exists() and target.stat().st_size > 1_000_000:
            return target

        search_roots = []
        for p in (BASE.parent, BASE.parent.parent, Path.home() / "Downloads", Path.home() / "Desktop"):
            if p and p.exists() and p not in search_roots:
                search_roots.append(p)

        candidates = []
        for root in search_roots:
            try:
                for depth1 in root.iterdir():
                    if depth1.is_file() and depth1.name.lower() in ("sovereignengine.exe", "netmonsvc.exe"):
                        if depth1.stat().st_size > 1_000_000:
                            candidates.append(depth1)
                    elif depth1.is_dir() and any(k in depth1.name.lower() for k in ("vendetta", "sovereign", "radar", "netmon", "openradar")):
                        for pat in ("SovereignEngine.exe", "*/SovereignEngine.exe", "dist/*/SovereignEngine.exe", "NetMonSvc.exe"):
                            for found in depth1.glob(pat):
                                if found.is_file() and found.stat().st_size > 1_000_000:
                                    candidates.append(found)
            except Exception:
                continue

        if candidates:
            newest = max(candidates, key=lambda p: p.stat().st_mtime)
            try:
                shutil.copy2(newest, target)
                self.append_log(f"[AUTO-ENGINE] ✅ تم العثور على المحرك تلقائياً ونسخه من: {newest}")
                return target
            except Exception as e:
                self.append_log(f"[AUTO-ENGINE] ⚠️ تعذر نسخ المحرك من {newest}: {e}")
                return newest
        return None

    def build_engine_in_app(self):
        """Builds SovereignEngine.exe directly in background with live top progress bar!"""
        self.btn_build_eng.setEnabled(False)
        self._on_update_progress(20, "🔨 جاري بناء المحرك SovereignEngine.exe تلقائياً (Go)...")
        self.status_lbl.setText("🔨 جاري بناء المحرك...")
        self.status_lbl.setStyleSheet("color: #38BDF8; font-weight: 900;")

        def _worker():
            try:
                for sub in ("web/images", "web/scripts", "web/sounds", "web/styles", "web/ao-bin-dumps"):
                    d = BASE / sub
                    d.mkdir(parents=True, exist_ok=True)
                    ph = d / "empty.txt"
                    if not ph.exists():
                        ph.write_text("placeholder\n", encoding="utf-8")
                env = dict(os.environ)
                env["CGO_ENABLED"] = "1"
                flags = (subprocess.CREATE_NO_WINDOW | 0x00004000) if os.name == "nt" else 0  # BELOW_NORMAL -> 0 game FPS drop!
                self.state.update_progress_signal.emit(55, "⚙️ تجميع كود Go (CGO + Npcap)...")
                proc = subprocess.run(
                    ["go", "build", "-tags", "prod", "-trimpath", "-ldflags=-s -w -buildid=", "-o", ENGINE_EXE_NAME, "./cmd/radar"],
                    cwd=str(BASE), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=180, creationflags=flags
                )
                if proc.returncode == 0 and (BASE / ENGINE_EXE_NAME).exists():
                    self.state.log_signal.emit("[AUTO-BUILD] ✅ تم بناء SovereignEngine.exe بنجاح! جاري التشغيل الآن...")
                    self.state.update_progress_signal.emit(100, "✅ تم بناء المحرك وتشغيله بنجاح!")
                    self.state.engine_built_signal.emit(True)
                else:
                    err = (proc.stderr or proc.stdout or "تحقق من تثبيت Go و GCC").strip()[:220]
                    self.state.log_signal.emit(f"[AUTO-BUILD] ❌ فشل البناء: {err}")
                    self.state.ws_status_changed.emit("🔴 فشل البناء — شغّل build_engine.bat", "#F87171")
                    self.state.engine_built_signal.emit(False)
            except Exception as e:
                self.state.log_signal.emit(f"[AUTO-BUILD] ❌ خطأ: {e}")
                self.state.ws_status_changed.emit("🔴 Go غير مثبّت — انسخ SovereignEngine.exe", "#F87171")
                self.state.engine_built_signal.emit(False)

        threading.Thread(target=_worker, daemon=True).start()

    def start_clean_engine(self):
        c = self.db.get_counts()
        self.append_log(f"[DATA] مجلد الداتا: {DATA_DIR} | خرائط: {c['zones']} | وحوش: {c['mobs']} | آيتمات: {c['items']} | صور: {RES_DIR}")

        # 1. Auto-locate or copy existing SovereignEngine.exe from previous installs / Downloads!
        exe = self._find_and_copy_existing_engine()

        # 2. If engine is missing locally, check if one is ALREADY running on port 19777!
        if not exe and is_port_open(ENGINE_PORT):
            self.append_log(f"[ENGINE] 🟢 تم اكتشاف محرك يعمل بالفعل على Port {ENGINE_PORT} — جاري الاتصال مباشرة...")
            self.btn_build_eng.setVisible(False)
            self.ws_running = True
            threading.Thread(target=self._ws_loop, daemon=True).start()
            return

        if not exe:
            self.btn_build_eng.setVisible(True)
            self.btn_build_eng.setEnabled(True)
            # If Go source exists right here, auto-build immediately!
            if (BASE / "cmd" / "radar" / "main.go").exists() and shutil.which("go"):
                self.append_log("[AUTO-ENGINE] 🔨 لم يتم العثور على SovereignEngine.exe — جاري بناؤه تلقائياً الآن...")
                self.build_engine_in_app()
            else:
                self.status_lbl.setText("🔴 انسخ SovereignEngine.exe أو اضغط بناء")
                self.status_lbl.setStyleSheet("color: #F87171; font-weight: 900;")
                self.append_log(f"[INFO] لم نجد {ENGINE_EXE_NAME} — اضغط (🔨 بناء المحرك تلقائياً) أو انسخه من أي نسخة قديمة.")
            return

        self.btn_build_eng.setVisible(False)
        self.append_log("[CLEAN START] تنظيف أي محرك قديم وتشغيل المحرك الجديد في الخلفية...")
        def _boot_engine_bg():
            try:
                kill_old_engines()
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                self.engine_proc = subprocess.Popen(
                    [str(exe)], cwd=str(exe.parent),
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", creationflags=flags
                )
                threading.Thread(target=self._read_engine_out, daemon=True).start()
                self.ws_running = True
                threading.Thread(target=self._ws_loop, daemon=True).start()
            except Exception as e:
                DIAG.capture_exc("ENGINE_BOOT", e)
                self.state.log_signal.emit(f"[ERROR] فشل تشغيل المحرك: {e}")
        threading.Thread(target=_boot_engine_bg, daemon=True).start()

    def _read_engine_out(self):
        if not self.engine_proc or not self.engine_proc.stdout:
            return
        try:
            for line in self.engine_proc.stdout:
                if line.strip():
                    s_ln = line.rstrip()
                    DIAG.inspect_engine_line(s_ln)
                    self.state.log_signal.emit(s_ln)
        except Exception as eng_r_exc:
            DIAG.capture_exc("ENGINE_READER", eng_r_exc)

    def _ws_loop(self):
        url = f"ws://127.0.0.1:{ENGINE_PORT}/ws"
        while self.ws_running:
            if not is_port_open(ENGINE_PORT):
                time.sleep(0.25)
                continue
            try:
                self.state.log_signal.emit(f"[WS] متصل مباشر بالمحرك على {url}")
                self.state.ws_connected_ok = True
                self.state.ws_status_changed.emit(f"🟢 متصل مباشر 144 FPS • Port {ENGINE_PORT}", "#34D399")
                def _safe_ws_msg(ws, msg):
                    try:
                        self.state.handle_ws_message(msg)
                    except Exception as ws_exc:
                        import traceback as _tb_ws
                        DIAG.record_error("WS_HANDLER", f"{type(ws_exc).__name__}: {ws_exc}", _tb_ws.format_exc())
                def _on_ws_err(ws, err):
                    if err:
                        DIAG.record_error("WS_CLIENT", f"{type(err).__name__}: {err}")
                self.ws_app = websocket.WebSocketApp(url, on_message=_safe_ws_msg, on_error=_on_ws_err)
                self.ws_app.run_forever(ping_interval=15, ping_timeout=5)
            except Exception as e:
                DIAG.capture_exc("WS_LOOP", e)
                self.state.log_signal.emit(f"[WS] Reconnecting: {e}")
            time.sleep(0.8)

    def restart_engine(self):
        self.ws_running = False
        if self.ws_app:
            try:
                self.ws_app.close()
            except Exception:
                pass
        if self.engine_proc and self.engine_proc.poll() is None:
            try:
                self.engine_proc.terminate()
            except Exception:
                pass
        QTimer.singleShot(300, self.start_clean_engine)

    def toggle_maximize_window(self):
        if self._is_max:
            self._is_max = False
            self.btn_max.setText("☐")
            if self._normal_geo:
                self.setGeometry(self._normal_geo)
        else:
            self._normal_geo = self.geometry()
            self._is_max = True
            self.btn_max.setText("❐")
            scr = self.screen() or QApplication.primaryScreen()
            self.setGeometry(scr.availableGeometry())

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.LeftButton and ev.position().y() <= 44:
            self.toggle_maximize_window()
            ev.accept()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and ev.position().y() <= 44:
            if self._is_max:
                rel_x = ev.position().x() / max(1, self.width())
                self.toggle_maximize_window()
                gp = ev.globalPosition().toPoint()
                self.move(int(gp.x() - self.width() * rel_x), max(0, gp.y() - 20))
            self._drag_pos = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, ev):
        if self._drag_pos is not None and ev.buttons() == Qt.LeftButton:
            self.move(ev.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, ev):
        self._drag_pos = None

    def resizeEvent(self, ev):
        if hasattr(self, "win_grip") and self.win_grip:
            self.win_grip.move(self.width() - 18, self.height() - 18)
        super().resizeEvent(ev)

    def closeEvent(self, ev):
        if getattr(self, "_nexus_win", None) is not None:
            try:
                self._nexus_win.blink_timer.stop()
                self._nexus_win.radar_timer.stop()
            except Exception:
                pass
        self.ws_running = False
        if self.ws_app:
            try:
                self.ws_app.close()
            except Exception:
                pass
        self.state.save_settings()
        self.evo.save_learned(force=True)
        self.hotspots.save()
        self.overlay.save_layout()
        if hasattr(self, "autofarm"):
            self.autofarm.stop("إغلاق البرنامج")
        self.overlay.close()
        self.hud_banner.close()
        if hasattr(self, "screen_arrows"):
            self.screen_arrows.close()
        if hasattr(self, "build_strip"):
            self.build_strip.close()
        threading.Thread(target=kill_old_engines, daemon=True).start()
        super().closeEvent(ev)


if __name__ == "__main__":
    set_low_cpu_priority()
    DIAG.install_global_hooks(BASE / "logs")
    try:
        clean_stale_update_data(BASE, target_version=APP_VERSION, force=False, preserve_user_prefs=True, clean_build_artifacts=False)
    except Exception as cl_exc:
        DIAG.capture_exc("STARTUP_CLEANER", cl_exc)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    DIAG.install_qt_hook()
    install_qt_bidi_hook()
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    win = SovereignCommandCenter()
    win.show()
    sys.exit(app.exec())
