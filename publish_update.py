"""
Sovereign Radar v13.0 ALBION MIRROR — 1-Click Incremental Update Publisher
Run via create_update_patch.bat whenever you add a feature, fix a bug, or drop a new plugin!
What it does automatically:
1. Scans all modular Python files, plugins/, and batch launchers (ignoring user personal JSONs).
2. Computes SHA-256 hashes and compares them against the previous manifest.json.
3. Generates a fresh manifest.json with the new version & changelog.
4. Builds a TINY release_patches/patch_vX.Y.Z.zip containing ONLY the changed/added files!
   -> Push manifest.json + changed files to GitHub, OR send the tiny patch zip to your users!
"""

import hashlib
import json
import os
import sys
import time
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
MANIFEST_PATH = BASE / "manifest.json"
PATCHES_DIR = BASE / "release_patches"
PATCHES_DIR.mkdir(exist_ok=True)

TRACKED_ROOT_FILES = [
    "sovereign_radar.py",
    "sovereign_evolution.py",
    "sovereign_audio.py",
    "sovereign_zone_advisor.py",
    "sovereign_updater.py",
    "sovereign_plugins.py",
    "sovereign_trip_ledger.py",
    "sovereign_superhero.py",
    "sovereign_market.py",
    "sovereign_bidi.py",
    "sovereign_profile_api.py",
    "sovereign_map_hd.py",
    "sovereign_screen_reader.py",
    "sovereign_auto_map.py",
    "sovereign_ai_brain.py",
    "sovereign_vision.py",
    "sovereign_diagnostics.py",
    "sovereign_cleaner.py",
    "sovereign_game_files.py",
    "sovereign_gatherer.py",
    "sovereign_angler.py",
    "sovereign_hacker_suite.py",
    "sovereign_autofarm.py",
    "sovereign_faction_zvz.py",
    "sovereign_bz_uncatchable.py",
    "sovereign_caerleon_bm.py",
    "sovereign_pvp_tactics.py",
    "sovereign_xor_solver.py",
    "sovereign_patch_adapt.py",
    "sovereign_full_audit.py",
    "sovereign_map_calibrator.py",
    "nexus/__init__.py",
    "nexus/brain.py",
    "nexus/catalog.py",
    "nexus/data.py",
    "nexus/engine.py",
    "nexus/storage.py",
    "nexus/ui.py",
    "nexus/quant.py",
    "nexus/foundry_sniper.py",
    "nexus/guided_coach.py",
    "setup_and_build_exe.py",
    "START_VENDETTA.bat",
    "REBUILD_EXE.bat",
    "INSTALL_PATCH.bat",
    "CLEAN_RESET.bat",
    "assets/vendetta_emblem.png",
    "assets/apex_hero_banner.png",
    "assets/icon.ico",
    "download_all_maps.py",
    "download_all_maps.bat",
    "publish_update.py",
    "requirements.txt",
    "START_VENDETTA_ALL_IN_ONE.bat",
    "run_vendetta.bat",
    "run_sovereign.bat",
    "build_engine.bat",
    "build_exe.bat",
    "create_update_patch.bat",
    "engine_version.txt",
    "README_AR.md",
    "assets/icon.ico",
    "assets/vendetta_emblem.png",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def bump_patch_version(ver: str) -> str:
    parts = [int(x) for x in ver.strip().lstrip("vV").split(".") if x.isdigit()]
    while len(parts) < 3:
        parts.append(0)
    parts[2] += 1
    return ".".join(str(x) for x in parts)


def collect_tracked_files() -> dict:
    files = {}
    for fn in TRACKED_ROOT_FILES:
        p = BASE / fn
        if p.exists() and p.is_file():
            files[fn] = {"sha256": sha256_file(p), "size": p.stat().st_size}
    plug_dir = BASE / "plugins"
    if plug_dir.exists():
        for p in sorted(plug_dir.glob("*.py")):
            if p.name.startswith("_"):
                continue
            rel = f"plugins/{p.name}"
            files[rel] = {"sha256": sha256_file(p), "size": p.stat().st_size}
    return files


def build_release(new_version: str | None = None, changelog: str = "", base_url: str = "") -> dict:
    old_manifest = {}
    if MANIFEST_PATH.exists():
        try:
            old_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            old_manifest = {}

    old_ver = str(old_manifest.get("version") or "13.0.0")
    old_files = old_manifest.get("files") or {}

    version = new_version.strip() if new_version else bump_patch_version(old_ver)
    current_files = collect_tracked_files()

    if base_url:
        base_url = base_url.rstrip("/")
        for rel, meta in current_files.items():
            meta["url"] = f"{base_url}/{rel}"

    changed = []
    for rel, meta in current_files.items():
        prev = old_files.get(rel)
        if not prev or prev.get("sha256") != meta["sha256"]:
            changed.append(rel)

    manifest = {
        "app": "VenDetta Crimson Noir Edition",
        "version": version,
        "released_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "changelog": changelog or f"Incremental update v{version}",
        "files": current_files,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build lightweight Delta Patch ZIP containing ONLY changed files + manifest.json
    patch_zip = PATCHES_DIR / f"patch_v{version}.zip"
    files_to_pack = changed if changed else list(current_files.keys())
    with zipfile.ZipFile(patch_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(MANIFEST_PATH, "manifest.json")
        for rel in files_to_pack:
            p = BASE / rel
            if p.exists():
                zf.write(p, rel)

    return {
        "version": version,
        "changed_count": len(changed),
        "changed_files": changed,
        "patch_zip": str(patch_zip),
        "patch_kb": round(patch_zip.stat().st_size / 1024.0, 1),
    }


if __name__ == "__main__":
    print("================================================================")
    print("  Sovereign Radar APEX — 1-Click Incremental Update Publisher")
    print("================================================================")
    old_ver = "13.0.0"
    if MANIFEST_PATH.exists():
        try:
            old_ver = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")).get("version", old_ver)
        except Exception:
            pass
    suggested = bump_patch_version(old_ver)
    if "--auto" in sys.argv:
        ver = suggested
        note = "Auto-generated incremental release"
    else:
        ver = input(f"New version [Enter for {suggested}]: ").strip() or suggested
        note = input("Changelog note (what's new?): ").strip() or f"Update v{ver}"
    res = build_release(ver, note)
    print(f"\n[DONE] Version: v{res['version']}")
    print(f"[DONE] Changed files ({res['changed_count']}): {', '.join(res['changed_files']) or 'Initial baseline'}")
    print(f"[DONE] Lightweight Patch ZIP: {res['patch_zip']} ({res['patch_kb']} KB)")
    print("[TIP]  Push manifest.json + changed files to GitHub, OR share the tiny patch ZIP with users!")
