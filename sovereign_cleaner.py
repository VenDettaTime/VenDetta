"""
VenDetta v42.1 — True Clean-Slate Auto-Purge Engine
Fixes v42.0 path mismatch: now cleans BOTH the project root AND `dist/VenDetta/` for ALL real files:
  - Sanitizes `sovereign_settings.json` (and legacy `data/settings.json`), preserving ONLY safe personal prefs!
  - Purges `hotspots_db.json`, `ambush_db.json`, `sovereign_layout.json`, `ai_brain_memory.json`,
    `evolution_learned.json`, `nav_cache/`, `logs/`, `data/screen_calibration.json`,
    `data/native_gamedata_index.json`, `__pycache__/`, `build/`, and `*.spec`.
  - ALWAYS preserves `maps_cache/`, `assets_data/`, `assets/`, `SovereignEngine.exe`, `hardware/`, `plugins/`.
"""

import json
import os
import shutil
import sys
from pathlib import Path


PRESERVED_SETTING_KEYS = {
    "albion_game_dir",
    "discord_webhook",
    "arduino_com_port",
    "custom_maps_dir",
    "color_theme",
    "overlay_x",
    "overlay_y",
    "overlay_w",
    "overlay_h",
    "my_ip",
    "stream_proof",
    "monitor2_mode",
    "builds_on_monitor2_only",
}

STALE_ROOT_JSONS = (
    "hotspots_db.json",
    "ambush_db.json",
    "sovereign_layout.json",
    "ai_brain_memory.json",
    "evolution_learned.json",
    "learned_mobs.json",
    "learned_items.json",
    "learned_spells.json",
    "learned_zones.json",
)

STALE_DATA_FILES = (
    "screen_calibration.json",
    "native_gamedata_index.json",
    "learned_mobs.json",
    "learned_items.json",
    "learned_spells.json",
    "learned_zones.json",
    "learned_harvestables.json",
    "zone_hotspots.json",
    "ai_brain_memory.json",
    "evolution_learned.json",
)


def _rm_path(p: Path) -> bool:
    try:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
            return True
        if p.exists():
            p.unlink()
            return True
    except Exception:
        pass
    return False


def _sanitize_settings_file(settings_p: Path, preserve_user_prefs: bool, tag: str, removed: list[str]):
    if not settings_p.exists():
        return
    try:
        old_cfg = json.loads(settings_p.read_text(encoding="utf-8"))
        if isinstance(old_cfg, dict) and preserve_user_prefs:
            clean_cfg = {k: old_cfg[k] for k in PRESERVED_SETTING_KEYS if k in old_cfg}
            clean_cfg["ui_rev"] = 640
            settings_p.write_text(json.dumps(clean_cfg, indent=2, ensure_ascii=False), encoding="utf-8")
            removed.append(f"{tag} (sanitized)")
        else:
            _rm_path(settings_p)
            removed.append(f"{tag} (full reset)")
    except Exception:
        _rm_path(settings_p)
        removed.append(f"{tag} (corrupt removed)")


def _clean_single_app_dir(app_dir: Path, preserve_user_prefs: bool, removed: list[str], prefix: str = ""):
    if not app_dir.is_dir():
        return
    # 1. Real root JSON caches
    for fn in STALE_ROOT_JSONS:
        fp = app_dir / fn
        if fp.exists() and _rm_path(fp):
            removed.append(f"{prefix}{fn}")

    # 2. Real settings file (`sovereign_settings.json` + legacy `data/settings.json`)
    _sanitize_settings_file(app_dir / "sovereign_settings.json", preserve_user_prefs, f"{prefix}sovereign_settings.json", removed)
    _sanitize_settings_file(app_dir / "data" / "settings.json", preserve_user_prefs, f"{prefix}data/settings.json", removed)

    # 3. Stale `data/*` files
    ddir = app_dir / "data"
    if ddir.is_dir():
        for fname in STALE_DATA_FILES:
            fp = ddir / fname
            if fp.exists() and _rm_path(fp):
                removed.append(f"{prefix}data/{fname}")

    # 4. Stale `nav_cache/` & `logs/`
    for folder_nm in ("nav_cache", "logs"):
        fp = app_dir / folder_nm
        if fp.is_dir():
            for child in list(fp.iterdir()):
                if _rm_path(child):
                    removed.append(f"{prefix}{folder_nm}/{child.name}")

    # 5. Purge pre-v44 half-cropped `maps_cache/*_captured.png` so every zone gets a clean FULL 100% diamond capture!
    mcache = app_dir / "maps_cache"
    if mcache.is_dir():
        for cap_f in list(mcache.glob("*_captured.png")):
            if _rm_path(cap_f):
                removed.append(f"{prefix}maps_cache/{cap_f.name}")


def clean_stale_update_data(
    base_dir: Path | str,
    target_version: str = "64.0.0",
    *,
    force: bool = False,
    preserve_user_prefs: bool = True,
    clean_build_artifacts: bool = True,
) -> dict:
    """Purges ALL stale caches/settings/bytecode across BOTH root AND dist/VenDetta/ once per new version."""
    base = Path(base_dir).resolve()
    data_dir = base / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    ver_stamp = data_dir / "installed_version.txt"

    prev_ver = ""
    if ver_stamp.exists():
        try:
            prev_ver = ver_stamp.read_text(encoding="utf-8").strip()
        except Exception:
            prev_ver = ""

    if (not force) and prev_ver == str(target_version).strip():
        return {"ran": False, "prev_version": prev_ver, "removed_count": 0, "details": []}

    removed: list[str] = []

    # 1. Wipe all stale Python bytecode caches (__pycache__ & *.pyc)
    for root, dirs, files in os.walk(base):
        if "maps_cache" in root or "assets_data" in root or "_internal" in root:
            continue
        for d in list(dirs):
            if d == "__pycache__":
                if _rm_path(Path(root) / d):
                    removed.append(str((Path(root) / d).relative_to(base)))
                dirs.remove(d)
        for fn in files:
            if fn.endswith((".pyc", ".pyo", ".patch_tmp")):
                fp = Path(root) / fn
                if _rm_path(fp):
                    removed.append(str(fp.relative_to(base)))

    # 2. Wipe PyInstaller build/ & stale .spec
    if clean_build_artifacts:
        for bname in ("build", "VenDetta.spec", "SovereignRadar.spec"):
            bp = base / bname
            if bp.exists() and _rm_path(bp):
                removed.append(bname)

    # 3. Clean BOTH root app dir AND `dist/VenDetta` (so EXE never loads stale settings/caches!)
    _clean_single_app_dir(base, preserve_user_prefs, removed, prefix="")
    dist_vd = base / "dist" / "VenDetta"
    if dist_vd.is_dir() and dist_vd != base:
        _clean_single_app_dir(dist_vd, preserve_user_prefs, removed, prefix="dist/VenDetta/")

    # 4. Keep only 2 newest backups
    bdir = base / "backups"
    if bdir.is_dir():
        snaps = sorted([p for p in bdir.iterdir() if p.is_dir()], key=lambda p: p.stat().st_mtime, reverse=True)
        for old_snap in snaps[2:]:
            if _rm_path(old_snap):
                removed.append(f"backups/{old_snap.name}")

    # 5. Stamp installed version in BOTH root and dist/VenDetta
    for d_stamp in (base / "data", dist_vd / "data"):
        if d_stamp.parent.is_dir():
            try:
                d_stamp.mkdir(parents=True, exist_ok=True)
                (d_stamp / "installed_version.txt").write_text(str(target_version).strip() + "\n", encoding="utf-8")
            except Exception:
                pass

    return {
        "ran": True,
        "prev_version": prev_ver or "legacy",
        "target_version": str(target_version).strip(),
        "removed_count": len(removed),
        "details": removed,
    }


if __name__ == "__main__":
    force_flag = "--force" in sys.argv
    full_flag = "--full-wipe" in sys.argv
    ver_arg = "64.0.0"
    for a in sys.argv[1:]:
        if a.startswith("--version="):
            ver_arg = a.split("=", 1)[1].strip() or ver_arg
    res = clean_stale_update_data(
        Path(__file__).resolve().parent,
        target_version=ver_arg,
        force=force_flag or full_flag,
        preserve_user_prefs=(not full_flag),
    )
    print(f"[CLEANER] Version {res.get('prev_version')} -> {ver_arg} | Cleaned {res.get('removed_count', 0)} stale items!")
