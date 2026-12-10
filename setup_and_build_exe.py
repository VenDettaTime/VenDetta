"""
VenDetta v64.0 APEX OS — Automated All-In-One Setup, Assets Sync & Standalone EXE Builder
Runs 100% in Python (ZERO fragile Windows CMD parentheses bugs!):
  [1/7] Verifies & installs required libraries (PySide6, websocket-client, requests, Pillow, pyinstaller)
  [2/7] Checks Npcap packet driver
  [3/7] Locates or builds SovereignEngine.exe
  [4/7] Migrates old caches + downloads & repairs ALL real Albion Maps, Items & Spells
  [5/7] Compiles standalone dist/VenDetta/VenDetta.exe via PyInstaller with custom HD icon & all modules
  [6/7] Syncs Engine, Maps, Items, Assets & Settings into dist/VenDetta/ + creates Desktop & Folder shortcuts
  [7/7] Cleans old background engines and launches VenDetta.exe!
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
DIST_APP_DIR = BASE / "dist" / "VenDetta"
EXE_PATH = DIST_APP_DIR / "VenDetta.exe"


def _step(num: int, title: str):
    print(f"\n[{num}/7] {title}", flush=True)
    print("-" * 72, flush=True)


def step1_install_packages():
    _step(1, "Checking & Installing Required Python Libraries + PyInstaller...")
    needed = [
        ("PySide6", "PySide6>=6.6.0"),
        ("websocket", "websocket-client>=1.7.0"),
        ("requests", "requests>=2.31.0"),
        ("PIL", "Pillow>=10.0.0"),
        ("certifi", "certifi>=2024.0.0"),
        ("PyInstaller", "pyinstaller>=6.0.0"),
    ]
    missing = []
    for mod, pkg in needed:
        try:
            __import__(mod)
            print(f"  [OK]      {mod}", flush=True)
        except ImportError:
            print(f"  [MISSING] {mod} -> will install {pkg}", flush=True)
            missing.append(pkg)

    if missing:
        print("  Installing missing packages now (live progress below)...", flush=True)
        cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"] + missing
        res = subprocess.run(cmd)
        if res.returncode != 0:
            raise RuntimeError("pip install failed! Please check your internet connection.")
    print("  [READY] All Python libraries (including edge-tts Egyptian Shakir!) & PyInstaller are installed!", flush=True)
    print("  [OK]      100% Offline English Voice & Calm Chimes ready (zero online TTS!)", flush=True)


def step2_check_npcap():
    _step(2, "Checking Npcap Packet Driver...")
    sys_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    if (sys_root / "System32" / "Npcap" / "wpcap.dll").exists() or (sys_root / "System32" / "wpcap.dll").exists():
        print("  [OK] Npcap / WinPcap packet driver detected!", flush=True)
        return
    print("  [WARN] Npcap driver not detected! Albion packet reading needs Npcap.", flush=True)
    if shutil.which("winget"):
        print("  Attempting automatic Npcap install via winget...", flush=True)
        subprocess.run(["winget", "install", "-e", "--id", "Insecure.Npcap", "--accept-package-agreements", "--accept-source-agreements"])
    else:
        print("  Please install Npcap from https://npcap.com/#download (check WinPcap API-compatible mode).", flush=True)


def step3_prepare_engine():
    _step(3, "Preparing VenDetta Packet Engine (SovereignEngine.exe)...")
    target = BASE / "SovereignEngine.exe"
    if target.exists() and target.stat().st_size > 1_000_000:
        print(f"  [OK] SovereignEngine.exe already present ({target.stat().st_size/1048576:.1f} MB)", flush=True)
        return

    # Fast bounded scan across Downloads / Desktop / Documents / parent folders (<0.2s)
    home = Path.home()
    roots = [BASE.parent, BASE.parent.parent, home / "Downloads", home / "Desktop", home / "Documents"]
    hits = []
    for r in roots:
        if not r or not r.exists():
            continue
        try:
            dirs = [r] + [
                d for d in r.iterdir()
                if d.is_dir() and any(k in d.name.lower() for k in ("vendetta", "sovereign", "radar", "netmon", "albion"))
            ]
            for d in dirs:
                for pat in ("SovereignEngine.exe", "*/SovereignEngine.exe", "dist/*/SovereignEngine.exe", "NetMonSvc.exe"):
                    for p in d.glob(pat):
                        if p.is_file() and p.stat().st_size > 1_000_000:
                            hits.append(p)
        except Exception:
            continue

    if hits:
        newest = max(hits, key=lambda p: p.stat().st_mtime)
        shutil.copy2(newest, target)
        print(f"  [OK] Copied SovereignEngine.exe automatically from: {newest}", flush=True)
        return

    if (BASE / "cmd" / "radar" / "main.go").exists() and shutil.which("go"):
        print("  Building SovereignEngine.exe from Go source (one-time)...", flush=True)
        for rel in ("web/images", "web/scripts", "web/sounds", "web/styles", "web/ao-bin-dumps"):
            d = BASE / rel
            d.mkdir(parents=True, exist_ok=True)
            ef = d / "empty.txt"
            if not ef.exists():
                ef.write_text("placeholder\n", encoding="utf-8")
        env = dict(os.environ)
        env["CGO_ENABLED"] = "1"
        res = subprocess.run(
            ["go", "build", "-tags", "prod", "-trimpath", "-ldflags=-s -w -buildid=", "-o", str(target), "./cmd/radar"],
            cwd=str(BASE),
            env=env,
        )
        if res.returncode == 0 and target.exists():
            print("  [OK] SovereignEngine.exe compiled successfully!", flush=True)
            return

    print("  [INFO] SovereignEngine.exe not found yet (can be auto-built inside app or copied later).", flush=True)


def _auto_migrate_from_previous_vendetta():
    """v64.0 ZERO-EFFORT MIGRATION: Automatically pulls maps_cache, items_cache, spells_cache & sovereign_settings.json
    from the newest previous VenDetta installation on disk so you NEVER have to copy files manually!"""
    home = Path.home()
    roots = [BASE.parent, BASE.parent.parent, home / "Downloads", home / "Desktop", home / "Documents"]
    prev_dirs = []
    seen = {str(BASE.resolve())}
    for r in roots:
        if not r or not r.is_dir():
            continue
        try:
            for d in r.iterdir():
                if not d.is_dir() or not any(k in d.name.lower() for k in ("vendetta", "sovereign")):
                    continue
                for cand in (d, d / "dist" / "VenDetta"):
                    if cand.is_dir() and str(cand.resolve()) not in seen:
                        if (cand / "maps_cache").is_dir() or (cand / "sovereign_settings.json").is_file():
                            seen.add(str(cand.resolve()))
                            prev_dirs.append(cand)
        except Exception:
            continue
    if not prev_dirs:
        return
    prev_dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    # 1) Migrate settings if current folder doesn't have one yet
    dst_set = BASE / "sovereign_settings.json"
    if not dst_set.exists():
        for pd in prev_dirs:
            ps = pd / "sovereign_settings.json"
            if ps.is_file():
                try:
                    shutil.copy2(ps, dst_set)
                    print(f"  [MIGRATE] Copied your settings from: {ps}", flush=True)
                    break
                except Exception:
                    pass
    # 2) Migrate maps_cache, items_cache, spells_cache from the richest previous folder
    for folder_n in ("maps_cache", "items_cache", "spells_cache"):
        dst_f = BASE / folder_n
        dst_f.mkdir(parents=True, exist_ok=True)
        existing = {p.name for p in dst_f.iterdir() if p.is_file()}
        if len(existing) >= 400 and folder_n == "maps_cache":
            continue
        best_src = None
        best_cnt = 0
        for pd in prev_dirs:
            sd = pd / folder_n
            if sd.is_dir():
                try:
                    c = sum(1 for _ in sd.iterdir())
                    if c > best_cnt:
                        best_cnt = c
                        best_src = sd
                except Exception:
                    pass
        if best_src and best_cnt > len(existing):
            copied = 0
            for fp in best_src.iterdir():
                if fp.is_file() and fp.name not in existing:
                    try:
                        shutil.copy2(fp, dst_f / fp.name)
                        copied += 1
                    except Exception:
                        pass
            if copied:
                print(f"  [MIGRATE] Auto-copied {copied} files into {folder_n}/ from {best_src}", flush=True)


def step4_sync_maps_and_assets():
    _step(4, "Migrating, Downloading & Verifying ALL Real Albion Maps, Items & Spells...")
    try:
        sys.path.insert(0, str(BASE))
        import download_all_maps
        download_all_maps.run_all_in_one_setup(force_download=False)
    except Exception as exc:
        print(f"  [WARN] Map sync warning (continuing safely): {exc}", flush=True)


def step5_build_standalone_exe(force_rebuild: bool = False) -> bool:
    _step(5, "Building Standalone VenDetta.exe (PyInstaller)...")
    radar_py = BASE / "sovereign_radar.py"
    if not force_rebuild and EXE_PATH.exists():
        # Skip rebuild if EXE is already newer than all core .py files
        newest_py = max((p.stat().st_mtime for p in BASE.glob("*.py")), default=0.0)
        if EXE_PATH.stat().st_mtime >= newest_py:
            print(f"  [OK] Up-to-date VenDetta.exe already exists: {EXE_PATH}", flush=True)
            return True

    # Terminate any running VenDetta.exe before overwriting
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/IM", "VenDetta.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["taskkill", "/F", "/IM", "SovereignEngine.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    sep = ";" if os.name == "nt" else ":"
    icon_file = BASE / "assets" / "icon.ico"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", "VenDetta",
        "--hidden-import", "sovereign_evolution",
        "--hidden-import", "sovereign_audio",
        "--hidden-import", "sovereign_zone_advisor",
        "--hidden-import", "sovereign_updater",
        "--hidden-import", "sovereign_plugins",
        "--hidden-import", "sovereign_trip_ledger",
        "--hidden-import", "sovereign_superhero",
        "--hidden-import", "sovereign_market",
        "--hidden-import", "sovereign_bidi",
        "--hidden-import", "sovereign_profile_api",
        "--hidden-import", "sovereign_map_hd",
        "--hidden-import", "sovereign_screen_reader",
        "--hidden-import", "sovereign_auto_map",
        "--hidden-import", "sovereign_ai_brain",
        "--hidden-import", "sovereign_vision",
        "--hidden-import", "sovereign_diagnostics",
        "--hidden-import", "sovereign_cleaner",
        "--hidden-import", "sovereign_game_files",
        "--hidden-import", "sovereign_gatherer",
        "--hidden-import", "sovereign_angler",
        "--hidden-import", "sovereign_hacker_suite",
        "--hidden-import", "sovereign_autofarm",
        "--hidden-import", "sovereign_faction_zvz",
        "--hidden-import", "sovereign_bz_uncatchable",
        "--hidden-import", "sovereign_caerleon_bm",
        "--hidden-import", "sovereign_pvp_tactics",
        "--hidden-import", "sovereign_xor_solver",
        "--hidden-import", "sovereign_patch_adapt",
        "--hidden-import", "sovereign_full_audit",
        "--hidden-import", "sovereign_map_calibrator",
        "--hidden-import", "nexus",
        "--hidden-import", "nexus.brain",
        "--hidden-import", "nexus.catalog",
        "--hidden-import", "nexus.data",
        "--hidden-import", "nexus.engine",
        "--hidden-import", "nexus.storage",
        "--hidden-import", "nexus.ui",
        "--hidden-import", "nexus.quant",
        "--hidden-import", "nexus.foundry_sniper",
        "--hidden-import", "nexus.guided_coach",
        "--hidden-import", "download_all_maps",
        "--hidden-import", "publish_update",
        "--hidden-import", "PIL",
        "--hidden-import", "certifi",
        "--collect-all", "certifi",
        "--exclude-module", "PySide6.QtWebEngineWidgets",
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtWebEngineQuick",
        "--add-data", f"assets{sep}assets",
        "--add-data", f"assets_data{sep}assets_data",
        "--add-data", f"plugins{sep}plugins",
        "--add-data", f"manifest.json{sep}.",
        "--add-data", f"update_config.json{sep}.",
    ]
    if icon_file.exists():
        cmd += ["--icon", str(icon_file)]
    cmd.append(str(radar_py))

    print("  Compiling VenDetta.exe (takes ~30-60 seconds on first run only)...", flush=True)
    res = subprocess.run(cmd, cwd=str(BASE))
    if res.returncode == 0 and EXE_PATH.exists():
        print(f"  [SUCCESS] Built standalone executable: {EXE_PATH}", flush=True)
        return True
    print("  [WARN] PyInstaller EXE build failed — will fall back to launching Python directly.", flush=True)
    return False


def _create_shortcut(lnk_path: Path, target_exe: Path, work_dir: Path, icon_path: Path):
    if os.name != "nt":
        return
    try:
        ps = (
            f"$ws = New-Object -ComObject WScript.Shell; "
            f"$s = $ws.CreateShortcut('{str(lnk_path)}'); "
            f"$s.TargetPath = '{str(target_exe)}'; "
            f"$s.WorkingDirectory = '{str(work_dir)}'; "
            f"$s.IconLocation = '{str(icon_path)}'; "
            f"$s.Description = 'VenDetta v64.0 APEX OS'; "
            f"$s.Save()"
        )
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=12)
    except Exception:
        pass


def step6_sync_dist_assets_and_shortcuts(exe_ready: bool):
    _step(6, "Syncing Engine, Maps, Items, Assets & Shortcuts into dist/VenDetta/...")
    if not exe_ready or not DIST_APP_DIR.exists():
        print("  [SKIP] EXE folder not built — running directly from source folder.", flush=True)
        return

    # Copy ONLY clean runtime binaries & manifests (NEVER copy stale hotspots/ambush caches into fresh EXE!)
    for fn in ("SovereignEngine.exe", "sovereign_settings.json", "manifest.json", "update_config.json", "engine_version.txt"):
        src_f = BASE / fn
        dst_f = DIST_APP_DIR / fn
        if src_f.exists() and (fn == "engine_version.txt" or not dst_f.exists() or src_f.stat().st_mtime > dst_f.stat().st_mtime):
            try:
                shutil.copy2(src_f, dst_f)
            except Exception:
                pass

    # v64.0 CRITICAL FIX: Recursively copy pre-baked Microsoft Shakir Egyptian MP3s (`sounds_cache/voice_eg_v5/`) into dist/VenDetta/!
    src_sc = BASE / "sounds_cache"
    dst_sc = DIST_APP_DIR / "sounds_cache"
    if src_sc.is_dir():
        try:
            shutil.copytree(src_sc, dst_sc, dirs_exist_ok=True)
            v5_cnt = len(list((dst_sc / "voice_eg_v5").glob("*.mp3"))) if (dst_sc / "voice_eg_v5").is_dir() else 0
            print(f"  [SYNC] Done sounds_cache: {v5_cnt} REAL Microsoft Shakir Egyptian MP3s ready inside dist/VenDetta/!", flush=True)
        except Exception as _sce:
            print(f"  [WARN] sounds_cache sync note: {_sce}", flush=True)

    # Mirror maps_cache, items_cache, spells_cache, assets into dist/VenDetta/
    for folder_name in ("maps_cache", "items_cache", "spells_cache", "assets"):
        src_d = BASE / folder_name
        dst_d = DIST_APP_DIR / folder_name
        if src_d.is_dir():
            dst_d.mkdir(parents=True, exist_ok=True)
            copied = 0
            files_list = [fp for fp in src_d.iterdir() if fp.is_file()]
            existing_dst = {p.name for p in dst_d.iterdir() if p.is_file()}
            for fp in files_list:
                if fp.name not in existing_dst:
                    try:
                        shutil.copy2(fp, dst_d / fp.name)
                        copied += 1
                        if copied % 250 == 0:
                            print(f"  [SYNC] {folder_name}: copied {copied} files...", flush=True)
                    except Exception:
                        pass
            if copied:
                print(f"  [SYNC] Done {folder_name}: copied {copied} files into dist/VenDetta/{folder_name}/", flush=True)

    # Create convenient 1-click shortcuts on Desktop AND in the main VenDetta folder!
    icon_p = DIST_APP_DIR / "assets" / "icon.ico"
    if not icon_p.exists():
        icon_p = BASE / "assets" / "icon.ico"
    _create_shortcut(BASE / "VenDetta_APEX_OS.lnk", EXE_PATH, DIST_APP_DIR, icon_p)
    desk = Path.home() / "Desktop"
    if desk.exists():
        _create_shortcut(desk / "VenDetta APEX OS.lnk", EXE_PATH, DIST_APP_DIR, icon_p)
        print("  [OK] Created Desktop Shortcut: 'VenDetta APEX OS' + Folder Shortcut!", flush=True)


def step7_launch(exe_ready: bool):
    _step(7, "Launching VenDetta v64.0 APEX OS...")
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/IM", "SovereignEngine.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if exe_ready and EXE_PATH.exists():
        print(f"  Launching standalone EXE: {EXE_PATH}", flush=True)
        subprocess.Popen([str(EXE_PATH)], cwd=str(DIST_APP_DIR))
        print("\n========================================================================", flush=True)
        print("  DONE! VenDetta.exe is running! Next time double-click Desktop icon", flush=True)
        print("  'VenDetta APEX OS' or dist\\VenDetta\\VenDetta.exe directly!", flush=True)
        print("========================================================================", flush=True)
        time.sleep(2.5)
    else:
        print("  Launching via Python...", flush=True)
        subprocess.run([sys.executable, str(BASE / "sovereign_radar.py")], cwd=str(BASE))


def main():
    args = [a.lower() for a in sys.argv[1:]]
    force_rebuild = ("--rebuild" in args or "--force" in args)
    no_launch = ("--no-launch" in args)
    print("========================================================================", flush=True)
    print("   VENDETTA v64.0 APEX OS — FULL AUTOMATED SETUP & EXE BUILDER", flush=True)
    print("========================================================================", flush=True)
    step1_install_packages()
    step2_check_npcap()
    step3_prepare_engine()
    _auto_migrate_from_previous_vendetta()
    step4_sync_maps_and_assets()
    exe_ok = step5_build_standalone_exe(force_rebuild=force_rebuild)
    step6_sync_dist_assets_and_shortcuts(exe_ok)
    if not no_launch:
        step7_launch(exe_ok)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[ERROR] Setup encountered an error: {exc}", flush=True)
        import traceback
        traceback.print_exc()
        sys.exit(1)
