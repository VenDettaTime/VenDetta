"""
VenDetta v59.8 — Deep Full-System & Map Doctor (`sovereign_full_audit.py`)
Scans EVERY subsystem live in one pass and reports exact PASS / WARN / FAIL causes:
  1. Engine & WebSocket Packet Stream (SovereignEngine.exe, Port 19777, pkt/s, freeze check)
  2. Player Position & Movement (OP_MOVE, lp vs draw, inside/outside zone bounds)
  3. Deep Map Doctor (zone_id, file, disk path, size, WxH, aspect, is_diamond_png, rot, flip, affine det, stale _captured)
  4. XorCode Encryption Solver (status, key, confidence, plain/enc ratio, out-of-bounds players)
  5. Resources & Hidden Filter Auditor (RAM vs visible, dormant regrowth, exact filter hiding nodes!)
  6. Mobs, Bosses & Mob-ID Offset Health (mobs count, offset lock, AoE danger zones)
  7. Overlays, Screen Arrows & Albion Window Sync (window rect, visibility, timer intervals)
  8. Performance & FPS Guard (zero_fps_drop_mode, radar/arrow Hz, idle state)
  9. Audio & Voice Engine (chimes, English TTS, safe-zone mute, errors)
 10. Self-Healing Game-Patch Adapter (local Albion version, live_opcodes.json, auto-remaps)
 11. Offline Databases & Europe Market Prices (items, mobs, spells, zones, harvestables, maps cache)
 12. Live Runtime Errors, Tracebacks & Native Crash Logs (DIAG hub + log files)
 13. Core Math & Security Self-Test Proof (w2s, XOR solver, Zero-Trap, AES rejection, Stalker guard)
Plus `auto_fix_detected_issues()` to repair map alignment, bad captures, hidden resource filters & stuck keys in 1 click!
"""

import math
import time
from pathlib import Path


def _status_icon(level: str) -> str:
    return {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌", "INFO": "ℹ️"}.get(level, "•")


def run_deep_full_audit(
    state,
    db,
    overlay=None,
    screen_arrows=None,
    hud_banner=None,
    build_strip=None,
    diag_ref=None,
    base_dir: Path | None = None,
    get_albion_rect_fn=None,
    is_port_open_fn=None,
    engine_port: int = 19777,
    run_math_proof: bool = True,
) -> dict:
    """Runs a complete 13-section live audit across the entire VenDetta system.
    Returns `{summary, pass_cnt, warn_cnt, fail_cnt, checks, fixable_issues, report_text}`."""
    now = time.time()
    checks: list[dict] = []
    fixable: list[str] = []

    def add(section: str, level: str, title: str, detail: str, fix_id: str = ""):
        checks.append({"section": section, "level": level, "title": title, "detail": detail, "fix_id": fix_id})
        if fix_id and fix_id not in fixable:
            fixable.append(fix_id)

    # Snapshot state safely under lock
    with state.lock:
        cfg = dict(state.cfg)
        ws_ok = bool(getattr(state, "ws_connected_ok", False))
        last_pkt_ts = float(getattr(state, "last_ws_pkt_ts", 0.0))
        zid = str(state.zone_id or "")
        zname = str(state.zone_name or "")
        ztier = int(state.zone_tier or 0)
        zpvp = str(state.zone_pvp or "unknown")
        zver = bool(getattr(state, "zone_live_verified", False))
        lp_x, lp_y = float(state.lp_x), float(state.lp_y)
        draw_x, draw_y = float(state.draw_x), float(state.draw_y)
        in_demo = bool(state.demo_mode)
        players_snap = list(state.players.values())
        harv_snap = list(state.harvestables.values())
        dorm_cnt = len(getattr(state, "_dormant_harvestables", {}) or {})
        mobs_snap = list(state.mobs.values())
        mists_cnt = len(state.mists)
        chests_cnt = len(state.chests)
        tracks_cnt = len(state.tracks)
        dz_cnt = sum(1 for dz in state.danger_zones.values() if dz.get("until", 0.0) > now)
        pkt_stats = dict(state.packet_stats)
        eff_pvp = state.get_effective_pvp()
        safe_muted = state.is_safe_audio_muted()
        af_eng = getattr(state, "autofarm_ref", None)

    xs = getattr(state, "xor_solver", None)
    xs_snap = xs.get_truth_snapshot(ws_ok, zname, zid, lp_x, lp_y, state.self_silver, state.self_silver_known) if xs else {}

    # ------------------------------------------------------------------
    # 1. ENGINE & WEBSOCKET PACKET STREAM
    # ------------------------------------------------------------------
    port_ok = bool(is_port_open_fn(engine_port)) if callable(is_port_open_fn) else ws_ok
    exe_found = False
    if base_dir is not None:
        exe_found = (Path(base_dir) / "SovereignEngine.exe").exists() or (Path(base_dir).parent / "SovereignEngine.exe").exists()
    if ws_ok and xs_snap.get("ws_batches", 0) > 0:
        age_s = xs_snap.get("last_pkt_age_s", -1.0)
        lvl = "PASS" if (0.0 <= age_s <= 8.0) else "WARN"
        add("1. المحرك والشبكة", lvl, "SovereignEngine & WebSocket",
            f"Port {engine_port} متصل | حزم: {xs_snap.get('ws_batches', 0):,} | السرعة: {xs_snap.get('pps', 0)} pkt/s | آخر باكت: منذ {age_s}s")
    elif port_ok or ws_ok:
        add("1. المحرك والشبكة", "WARN", "SovereignEngine & WebSocket",
            f"Port {engine_port} مفتوح لكن لم تصل باكتات حركة من ألبيون بعد (اتحرك خطوتين جوه اللعبة أو تأكد من تثبيت Npcap)")
    else:
        add("1. المحرك والشبكة", "FAIL", "SovereignEngine & WebSocket",
            f"المحرك غير متصل على Port {engine_port} (SovereignEngine.exe موجود={exe_found}) — تأكد من وجوده وتشغيله كمسؤول + تثبيت Npcap")

    # ------------------------------------------------------------------
    # 2. LOCAL PLAYER POSITION & MOVEMENT
    # ------------------------------------------------------------------
    zinfo = db.get_zone_info(zid) if zid else {}
    bounds = zinfo.get("bounds") or {}
    has_bounds = bool(bounds.get("min") and bounds.get("max"))
    bmin = bounds.get("min", [-415.0, -415.0])
    bmax = bounds.get("max", [415.0, 415.0])
    op_mv = int(xs_snap.get("op_move_count", 0))
    if in_demo:
        add("2. حركة شخصيتك", "WARN", "وضع الديمو مفتوح حالياً",
            "وضع الديمو (Demo Mode) شغّال — اقفله عشان الفحص يقيس باكتات اللعبة الحقيقية 100%!", "stop_demo")
    elif op_mv > 0:
        in_b = (not has_bounds) or ((bmin[0] - 25.0) <= lp_x <= (bmax[0] + 25.0) and (bmin[1] - 25.0) <= lp_y <= (bmax[1] + 25.0))
        if in_b:
            add("2. حركة شخصيتك", "PASS", "إحداثياتك الحية (OP_MOVE)",
                f"عدد الحركات: {op_mv:,} | مكانك: ({lp_x:.1f}, {lp_y:.1f}) | مسافة: {xs_snap.get('moved_dist_m', 0)}m | داخل حدود الماب ✅")
        else:
            add("2. حركة شخصيتك", "FAIL", "إحداثياتك برّه حدود الماب المحمّلة!",
                f"مكانك ({lp_x:.1f}, {lp_y:.1f}) برّه حدود '{zname}' ({bmin}..{bmax}) — الماب المحددة غلط! اضغط 'قفل الماب الحالية' أو اعبر بوابة.",
                "sync_zone")
    else:
        add("2. حركة شخصيتك", "WARN", "لا توجد حركة (OP_MOVE) مسجلة بعد",
            f"lp=({lp_x:.1f}, {lp_y:.1f}) — امشِ 5 متر في اللعبة ثم أعد الفحص.")

    # ------------------------------------------------------------------
    # 3. DEEP MAP DOCTOR (THE ROOT-CAUSE CATCHER!)
    # ------------------------------------------------------------------
    ang = int(cfg.get("map_angle", 135))
    flp_x = bool(cfg.get("flip_x", True))
    bg_mode = str(cfg.get("map_bg_mode", "auto"))
    bg_rot = int(cfg.get("map_bg_rot_deg", 270)) % 360
    bg_fx = bool(cfg.get("map_bg_flip_x", False))
    bg_sc = float(cfg.get("map_bg_scale", 1.0))
    nat_ter = getattr(state, "zone_terrain", None) or {}
    nat_cnt = len(nat_ter.get("roads") or []) + len(nat_ter.get("obstacles") or [])
    show_bg = bool(cfg.get("show_map_bg", True))
    shape_c = str(cfg.get("shape", "square"))
    cam_c = str(cfg.get("camera_mode", "player_center"))
    zoom_c = float(cfg.get("zoom", 0.88))

    if not zid:
        add("3. طبيب الخريطة (Map Doctor)", "WARN", "لم يتم تحديد الماب الحالية بعد",
            "اعبر بوابة ماب أو اضغط '🔍 قفل الماب الحالية' من تبويب الخريطة.", "sync_zone")
    else:
        map_path = db._lookup_map_file_locked(zid)
        map_entry = None
        with db.lock:
            if db.session_map_entry and db.session_map_entry[0] == str(zid):
                map_entry = (db.session_map_entry[1], db.session_map_entry[2])
            else:
                ck = zinfo.get("file") or str(zid).split("@")[0].strip()
                map_entry = db.map_pixmaps.get(ck)

        if bool(cfg.get("glass_mode", False)):
            add("3. طبيب الخريطة (Map Doctor)", "FAIL", "وضع الدمج الشفاف (Glass Mode) مفعّل ومخبي الخريطة!",
                "الإعداد `glass_mode` قيمته True (بيخفي صورة الخريطة بالكامل) — اضغط «إصلاح تلقائي» عشان ترجع الخريطة فوراً!", "fix_map_cfg")
        elif not show_bg:
            add("3. طبيب الخريطة (Map Doctor)", "FAIL", "خلفية الخريطة مقفولة في الإعدادات!",
                "الإعداد `show_map_bg` قيمته False — عشان كده مش شايف الخريطة!", "fix_map_cfg")
        elif map_entry is None:
            add("3. طبيب الخريطة (Map Doctor)", "FAIL", f"صورة خريطة '{zname}' ({zid}) غير محمّلة!",
                f"الملف المطلوب: {zinfo.get('file') or zid} | مسار القرص: {map_path or 'غير موجود'} | الحالة: {getattr(db, '_map_last_status', '—')} | كاش الكل: {db.count_cached_maps()} خريطة",
                "reload_cur_map")
        else:
            pm, is_diam = map_entry
            pw, ph = pm.width(), pm.height()
            aspect = round(pw / max(1.0, float(ph)), 2)
            fsize_kb = round(map_path.stat().st_size / 1024.0, 1) if (map_path and map_path.exists()) else 0.0
            is_cap_file = bool(map_path and map_path.stem.lower().endswith("_captured"))

            map_issues = []
            if pw < 64 or ph < 64:
                map_issues.append(f"صورة صغيرة جداً/تالفه ({pw}x{ph})")
            if (not is_cap_file) and is_diam and aspect < 1.22:
                map_issues.append(f"خطأ تصنيف شكل! صورة مربعة ({pw}x{ph}, ratio={aspect}) متعلّمة كـ Diamond بالخطأ (تلف 45° وتبوّظ الخريطة!)")
            if ang != 135 or not flp_x:
                map_issues.append(f"مصفوفة العالم مزاحة (map_angle={ang}, flip_x={flp_x} بدل 135/True)")
            if zoom_c < 0.35:
                map_issues.append(f"الزوم منخفض جداً ({int(zoom_c*100)}%) — يُفضل 55%–80%")
            if not has_bounds:
                map_issues.append("الماب بدون إحداثيات حدود (bounds) في zones.json")

            diag_str = (
                f"الماب: {zname} ({zid}, T{ztier} {zpvp}, verified={zver}) | "
                f"الملف: {map_path.name if map_path else 'SessionCapture'} ({fsize_kb}KB, {pw}x{ph}, ratio={aspect}) | "
                f"نوع الرسم: {'Diamond(N-Map)' if is_diam else f'{bg_mode.upper()}(rot={bg_rot}°, flip={bg_fx}, scale={bg_sc:.2f}x)'} | "
                f"تضاريس اللعبة الحية (cluster.bin): {nat_cnt} عنصر | "
                f"المصفوفة: ang={ang}°, flip_x={flp_x}, shape={shape_c}, cam={cam_c}, zoom={zoom_c:.2f} | "
                f"الحدود: min={bmin}, max={bmax}"
            )
            if map_issues:
                add("3. طبيب الخريطة (Map Doctor)", "FAIL", "تم اكتشاف سبب خلل الخريطة!",
                    " • ".join(map_issues) + "\n    التفاصيل: " + diag_str, "fix_map_cfg")
            else:
                add("3. طبيب الخريطة (Map Doctor)", "PASS", "الخريطة والإسقاط الهندسي 1:1 سليم", diag_str)

    # ------------------------------------------------------------------
    # 4. XORCODE SOLVER & PLAYERS IN-BOUNDS AUDIT
    # ------------------------------------------------------------------
    if xs:
        pos_cnt = sum(1 for p in players_snap if p.get("has_pos", False))
        nopos_cnt = len(players_snap) - pos_cnt
        oob_pls = []
        if has_bounds:
            for p in players_snap:
                if p.get("has_pos", False):
                    px_c, py_c = float(p.get("dx", p["x"])), float(p.get("dy", p["y"]))
                    if px_c < bmin[0] - 18.0 or px_c > bmax[0] + 18.0 or py_c < bmin[1] - 18.0 or py_c > bmax[1] + 18.0:
                        oob_pls.append(f"{p.get('name','?')}({px_c:.0f},{py_c:.0f})")
        enc_c = int(xs_snap.get("ev_move_player_enc", 0))
        pln_c = int(xs_snap.get("ev_move_player_plain", 0))
        if oob_pls:
            add("4. فك التشفير واللاعبين", "FAIL", f"يوجد {len(oob_pls)} لاعب خارج حدود الخريطة!",
                f"لاعبين برّه الحدود: {', '.join(oob_pls[:5])} | المفتاح: {xs_snap.get('xor_key_hex')} — اضغط إصلاح لتصفير المفتاح وإعادة فكه داخل الحدود.",
                "reset_xor")
        elif xs_snap.get("xor_solved"):
            add("4. فك التشفير واللاعبين", "PASS", f"XorCode مفكوك ({xs_snap.get('xor_conf')}%)",
                f"المفتاح: {xs_snap.get('xor_key_hex')} | لاعبين ظاهرين على الماب: {pos_cnt} (منتظرين حركة: {nopos_cnt}) | مشفّر={enc_c} • مفتوح={pln_c} • Anchors={xs_snap.get('known_anchor_hits', 0)} | {xs_snap.get('xor_detail', '')}")
        elif enc_c > 0:
            add("4. فك التشفير واللاعبين", "WARN", f"جاري فك XorCode ({xs_snap.get('xor_status')})",
                f"عينات: {xs_snap.get('xor_samples_cnt', 0)} | لاعبين مرصودين: {len(players_snap)} | {xs_snap.get('xor_detail', '')}")
        else:
            add("4. فك التشفير واللاعبين", "INFO", "بانتظار حركة لاعبين في نطاق 85m",
                f"لا يوجد باكتات حركة لاعبين مشفّرة بعد (لاعبين في الرام: {len(players_snap)})")

    # ------------------------------------------------------------------
    # 5. RESOURCES & HIDDEN-FILTER AUDITOR
    # ------------------------------------------------------------------
    living_res = [m for m in mobs_snap if m.get("cat") == "living_res"]
    hiding_culprits = []
    if af_eng is not None and getattr(af_eng, "running", False) and af_eng.cfg.get("sync_radar_with_gather", False):
        hiding_culprits.append(f"AutoFarm Sync مفعّل (cap={af_eng.cfg.get('gather_tool_cap')})")
    if int(cfg.get("min_tier", 4)) > 5:
        hiding_culprits.append(f"min_tier={cfg.get('min_tier')} (يخفي T4/T5!)")
    if int(cfg.get("min_silver_value", 0)) > 0:
        hiding_culprits.append(f"min_silver_value={cfg.get('min_silver_value')} (يخفي الموارد الأرخص!)")
    if str(cfg.get("single_focus", "all")) != "all":
        hiding_culprits.append(f"single_focus='{cfg.get('single_focus')}' (يخفي باقي أنواع الموارد!)")
    if str(cfg.get("focus_mode", "dual")) == "money":
        hiding_culprits.append("focus_mode='money' (يخفي كل الموارد أقل من .2 و T7!)")
    off_kinds = [k for k in ("hide", "fiber", "ore", "log", "rock") if not cfg.get(f"res_{k}", True)]
    if off_kinds:
        hiding_culprits.append(f"أنواع موارد مقفولة: {off_kinds}")
    off_enchs = [e for e in range(5) if not cfg.get(f"ench_{e}", True)]
    if off_enchs:
        hiding_culprits.append(f"مستويات Enchant مقفولة: {off_enchs}")

    if hiding_culprits:
        add("5. الموارد والجازرينج", "WARN", "فلاتر تخفي جزءاً من الموارد على الرادار!",
            f"السبب: {' | '.join(hiding_culprits)} | في الرام: {len(harv_snap)} نود + {len(living_res)} حيوان مورد + {dorm_cnt} فاضي (منتظر رجوع)",
            "fix_res_filters")
    else:
        ench_lr = [f"T{m.get('tier')}.{m.get('ench')} {m.get('res_kind','hide')}({int(math.hypot(m['x']-lp_x, m['y']-lp_y))}m)" for m in living_res if int(m.get("ench", 0)) >= 1]
        lr_extra = f" | حيوانات Enchanted: {', '.join(ench_lr[:4])}" if ench_lr else ""
        add("5. الموارد والجازرينج", "PASS", "عرض كل الموارد نشط بدون حجب",
            f"في الرام حالياً: {len(harv_snap)} نود + {len(living_res)} حيوان مورد + {dorm_cnt} نود فاضي{lr_extra} | min_tier=T{cfg.get('min_tier', 4)} | min_silver={cfg.get('min_silver_value', 0)}")

    # ------------------------------------------------------------------
    # 6. MOBS & MOB-ID OFFSET HEALTH
    # ------------------------------------------------------------------
    combat_mobs = [m for m in mobs_snap if m.get("cat") != "living_res"]
    off_v = getattr(db, "mob_id_offset", 16)
    off_lk = bool(getattr(db, "_mob_offset_locked", False))
    add("6. الوحوش والبوسات", "PASS", f"الوحوش والـ Offset (-{off_v})",
        f"وحوش قتال: {len(combat_mobs)} | دوائر AoE: {dz_cnt} | ميست: {mists_cnt} | صناديق: {chests_cnt} | آثار تتبع: {tracks_cnt} | Offset مقفول={off_lk}")

    # ------------------------------------------------------------------
    # 7. OVERLAYS, SCREEN ARROWS & ALBION WINDOW
    # ------------------------------------------------------------------
    win_r = get_albion_rect_fn() if callable(get_albion_rect_fn) else None
    ov_vis = bool(overlay.isVisible()) if overlay is not None else False
    ov_int = overlay.render_timer.interval() if (overlay is not None and hasattr(overlay, "render_timer")) else -1
    ar_int = screen_arrows.timer.interval() if (screen_arrows is not None and hasattr(screen_arrows, "timer")) else -1
    ar_vis = bool(screen_arrows.isVisible()) if screen_arrows is not None else False
    if win_r is None:
        add("7. النوافذ والأسهم (HUD)", "WARN", "نافذة لعبة Albion Online غير مفتوحة حالياً",
            f"الرادار ظاهر={ov_vis} ({ov_int}ms) | الأسهم ظاهرة={ar_vis} ({ar_int}ms) — شغّل اللعبة بوضع Borderless Fullscreen.")
    else:
        add("7. النوافذ والأسهم (HUD)", "PASS", f"نافذة ألبيون متصلة ({win_r[2]}×{win_r[3]})",
            f"الرادار={ov_vis} ({ov_int}ms) | الأسهم={ar_vis} ({ar_int}ms) | شاشة الأسهم مفعّلة={cfg.get('show_screen_arrows', True)}")

    # ------------------------------------------------------------------
    # 8. PERFORMANCE & ZERO-FPS-DROP HEALTH
    # ------------------------------------------------------------------
    z_fps = bool(cfg.get("zero_fps_drop_mode", True))
    add("8. الأداء وحماية الفريمات", "PASS" if z_fps else "WARN",
        "وضع حماية فريمات اللعبة" + (" (مفعّل)" if z_fps else " (مغلق!)"),
        f"zero_fps_drop_mode={z_fps} | سرعة الرادار={ov_int}ms | سرعة الأسهم={ar_int}ms | سكون={getattr(overlay, 'is_idle_eco', False)}",
        "" if z_fps else "fix_fps")

    # ------------------------------------------------------------------
    # 9. AUDIO & VOICE ENGINE
    # ------------------------------------------------------------------
    aud = getattr(state, "audio", None)
    aud_err = str(getattr(aud, "last_voice_error", "") or "")
    if aud_err:
        add("9. الصوت والتنبيهات", "WARN", "تحذير في محرك الصوت",
            f"آخر خطأ صوت: {aud_err} | صامت بالمدينة={safe_muted} | الصوت={cfg.get('voice_callouts', True)}")
    else:
        add("9. الصوت والتنبيهات", "PASS", "محرك الصوت الإنجليزي سليم",
            f"مفعّل={cfg.get('voice_callouts', True)} | صفارات={cfg.get('sound_enabled', True)} | كتم آمن الآن={safe_muted} (Zone={eff_pvp})")

    # ------------------------------------------------------------------
    # 10. SELF-HEALING GAME-PATCH ADAPTER
    # ------------------------------------------------------------------
    ph = getattr(state, "patch_healer", None)
    if ph is not None:
        add("10. التكيّف مع أبديت اللعبة", "PASS", "نظام التحديث التلقائي نشط",
            f"إصدار ألبيون المحلي: {ph.albion_version or 'Auto'} | الحالة: {ph.last_status} | أكواد معدّلة لايف: {len(ph._auto_remapped)}")
    else:
        add("10. التكيّف مع أبديت اللعبة", "WARN", "محرك التكيّف غير مهيّأ", "أعد تشغيل البرنامج لتفعيله.")

    # ------------------------------------------------------------------
    # 11. OFFLINE DATABASES, MAPS CACHE & MARKET PRICES
    # ------------------------------------------------------------------
    mc_cnt = db.count_cached_maps()
    ic_cnt = db.count_cached_items()
    z_cnt = len(db.zones)
    it_cnt = len(db.items_by_idx)
    mb_cnt = len(db.mobs_list)
    sp_cnt = len(db.spells_list)
    pr_cnt = len(getattr(db, "market_prices", {}) or {})
    if z_cnt < 100 or it_cnt < 1000 or mb_cnt < 500:
        add("11. قواعد البيانات والخرائط", "FAIL", "نقص في ملفات قواعد البيانات!",
            f"zones={z_cnt} | items={it_cnt} | mobs={mb_cnt} | spells={sp_cnt} — اضغط تحديث قواعد البيانات!")
    elif mc_cnt < 5:
        add("11. قواعد البيانات والخرائط", "WARN", f"كاش الخرائط قليل ({mc_cnt} خريطة فقط!)",
            f"خرائط أوفلاين={mc_cnt} | صور لبس={ic_cnt} | أسعار أوروبا={pr_cnt} | zones={z_cnt} — اضغط '📥 تحميل كل خرائط اللعبة' من تبويب الخريطة!")
    else:
        add("11. قواعد البيانات والخرائط", "PASS", f"قواعد البيانات والكاش سليمة ({mc_cnt} خريطة)",
            f"خرائط={mc_cnt} | لبس={ic_cnt} | zones={z_cnt} | items={it_cnt} | mobs={mb_cnt} | spells={sp_cnt} | أسعار أوروبا={pr_cnt}")

    # ------------------------------------------------------------------
    # 12. LIVE RUNTIME ERRORS & CRASH LOGS
    # ------------------------------------------------------------------
    rt_errs = list(getattr(diag_ref, "errors", []) or []) if diag_ref is not None else []
    if rt_errs:
        tail = "\n    ".join(str(e)[:220] for e in rt_errs[-5:])
        add("12. سجل أخطاء التشغيل", "FAIL", f"تم رصد {len(rt_errs)} خطأ فعلي أثناء التشغيل!",
            f"آخر الأخطاء المسجلة:\n    {tail}")
    else:
        add("12. سجل أخطاء التشغيل", "PASS", "0 أخطاء برمجية مسجلة أثناء التشغيل!",
            "لم يقع أي Exception أو Crash في الخيوط أو الواجهة.")

    # ------------------------------------------------------------------
    # 13. CORE MATH & SECURITY PROOF (OPTIONAL QUICK SELF-TEST)
    # ------------------------------------------------------------------
    if run_math_proof:
        try:
            from sovereign_xor_solver import run_synthetic_xor_benchmark
            xb = run_synthetic_xor_benchmark(seed=9102, with_anchors=True)
            if xb["ok"] and xb["noise_rejected"] and xb["zero_trap_safe"]:
                add("13. اختبار الخوارزميات", "PASS", "إثبات فك التشفير ومنع البيانات الوهمية سليم 100%",
                    f"دقة XOR: {xb['avg_err_m']}m في {xb['ms']}ms | فخ الصفر=محمي | رفض AES=سليم")
            else:
                add("13. اختبار الخوارزميات", "FAIL", "فشل في اختبار خوارزمية XOR", str(xb))
        except Exception as e:
            add("13. اختبار الخوارزميات", "FAIL", "خطأ أثناء تشغيل اختبار الخوارزميات", str(e))

    pass_c = sum(1 for c in checks if c["level"] == "PASS")
    warn_c = sum(1 for c in checks if c["level"] == "WARN")
    fail_c = sum(1 for c in checks if c["level"] == "FAIL")

    hdr = (
        f"====================================================================\n"
        f"  🩺 تقرير الفحص الشامل لنظام VenDetta ({time.strftime('%Y-%m-%d %H:%M:%S')})\n"
        f"  النتيجة: ✅ {pass_c} سليم   |   ⚠️ {warn_c} تحذير   |   ❌ {fail_c} خطأ\n"
        f"====================================================================\n"
    )
    body_lines = []
    for c in checks:
        body_lines.append(f"{_status_icon(c['level'])} [{c['section']}] {c['title']}")
        body_lines.append(f"    {c['detail']}")
    if fixable:
        body_lines.append(f"\n🛠️ مشاكل قابلة للإصلاح التلقائي بضغطة واحدة ({len(fixable)}): {', '.join(fixable)}")

    return {
        "summary": f"✅ {pass_c} سليم  •  ⚠️ {warn_c} تحذير  •  ❌ {fail_c} خطأ",
        "pass_cnt": pass_c,
        "warn_cnt": warn_c,
        "fail_cnt": fail_c,
        "checks": checks,
        "fixable_issues": fixable,
        "report_text": hdr + "\n".join(body_lines) + "\n",
    }


def auto_fix_detected_issues(state, db, overlay=None, zero_gate_fn=None) -> list[str]:
    """1-Click Auto-Repair for every fixable Map, Resource, XorCode & FPS issue!"""
    fixed: list[str] = []
    with state.lock:
        if state.demo_mode:
            state.demo_mode = False
            state.pkt_demo_active = False
            fixed.append("إيقاف وضع الديمو للعودة للبيانات الحقيقية")

        # 1) Repair Map orientation, shape & transform to proven 1:1 Albion defaults!
        state.cfg["show_map_bg"] = True
        state.cfg["glass_mode"] = False
        state.cfg["map_angle"] = 135
        state.cfg["flip_x"] = True
        state.cfg["flip_map_y"] = False
        state.cfg["map_bg_mode"] = "auto"
        state.cfg["map_bg_rot_deg"] = 270
        state.cfg["map_bg_scale"] = 1.0
        state.cfg["show_native_cluster_terrain"] = True
        if float(state.cfg.get("zoom", 0.65)) < 0.50:
            state.cfg["zoom"] = 0.65
        state.cfg["map_bg_flip_x"] = False
        state.cfg["auto_self_align"] = False
        state.cfg["shape"] = "square"
        state.cfg["camera_mode"] = "player_center"
        state.cfg["map_brightness"] = 0.88
        state.cfg["zero_fps_drop_mode"] = True
        state.cfg["show_screen_arrows"] = True
        fixed.append("إصلاح مصفوفة الخريطة وتدوير الخلفية إلى 1:1 المثبت (135° / FlipX / 270° + زوم 65%)")

        # 2) Clear accidental resource-hiding filters!
        state.cfg["min_tier"] = min(4, int(state.cfg.get("min_tier", 4)))
        state.cfg["min_silver_value"] = 0
        state.cfg["single_focus"] = "all"
        state.cfg["focus_mode"] = "dual"
        state.cfg["show_living_resources"] = True
        for rk in ("hide", "fiber", "ore", "log", "rock"):
            state.cfg[f"res_{rk}"] = True
        for en in range(5):
            state.cfg[f"ench_{en}"] = True
        af_eng = getattr(state, "autofarm_ref", None)
        if af_eng is not None and isinstance(getattr(af_eng, "cfg", None), dict):
            af_eng.cfg["sync_radar_with_gather"] = False
        fixed.append("فتح كل فلاتر الموارد والحيوانات (T4-T8 وكل الـ Enchants)")

        zid = str(state.zone_id or "")

    state.save_settings()

    # 3) Clear RAM map pixmap cache & any bad `_captured.png` for current zone so it reloads cleanly!
    with db.lock:
        db.map_pixmaps.clear()
        db._failed_maps.clear()
    if zid:
        if db.has_captured_map_for_zone(zid):
            # v60.8: Preserve current-patch 1:1 `_captured.png` map; only refresh RAM pixmap!
            db.prefetch_map_async(zid)
            fixed.append(f"تحديث عرض خريطة ({zid}) الحقيقية 1:1 المحفوظة")
        else:
            db.clear_zone_map_cache(zid)
            fixed.append(f"مسح كاش الصورة وإعادة تحميل خريطة ({zid}) نظيفة 1:1")
    elif callable(zero_gate_fn):
        zero_gate_fn(force=True)
        fixed.append("تشغيل قراءة الماب الحالية من المينيماب بدون بوابة")

    # 4) Reset XorCode if any decoded player is out of zone bounds!
    xs = getattr(state, "xor_solver", None)
    if xs is not None:
        zinfo = db.get_zone_info(zid) if zid else {}
        zb = zinfo.get("bounds") or {}
        xs.set_zone_bounds(zb.get("min"), zb.get("max"))
        xs.reset_key(clear_samples=False)
        fixed.append("تحديث حدود الماب في فكاك الـ XorCode وإعادة ضبطه")

    if overlay is not None:
        try:
            overlay.show()
            overlay.update()
        except Exception:
            pass

    return fixed
