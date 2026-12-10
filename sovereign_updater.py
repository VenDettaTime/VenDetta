"""
VenDetta v64.0 CAERLEONBM — Incremental Delta OTA Auto-Updater & Patch Manager
Features:
- Real-time progress callbacks (0% -> 100%) for smooth animated UI Progress Bars
- SHA-256 diffing against hosted manifest.json (downloads ONLY modified/new files)
- Smart Local Patch Installer: handles both flat patch_v*.zip AND nested full-release ZIPs safely!
- Post-restart confirmation marker (.just_updated.json) so user gets clear visual confirmation
- Atomic backup into backups/ + 1-click Rollback
- Strictly protects personal user files (settings, layout, hotspots, ambushes, learned_db)
"""

import hashlib
import json
import os
import shutil
import sys
import threading
import time
import zipfile
from pathlib import Path
from typing import Callable

import requests

APP_VERSION = "64.0.0"

PROTECTED_USER_FILES = {
    "sovereign_settings.json",
    "sovereign_layout.json",
    "hotspots_db.json",
    "ambush_db.json",
    "learned_db.json",
    "evolution_meta.json",
    "market_europe_cache.json",
    "update_config.json",
}

DEFAULT_UPDATE_CONFIG = {
    "manifest_url": "",
    "auto_check_ota": True,
    "auto_apply_patches": False,
    "channel": "stable",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_version(v: str) -> tuple[int, ...]:
    nums = []
    for part in str(v or "0").strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    return tuple(nums) if nums else (0,)


def is_safe_rel_path(rel_path: str) -> bool:
    if not rel_path or rel_path.startswith("/") or rel_path.startswith("\\"):
        return False
    norm = rel_path.replace("\\", "/")
    if ".." in norm.split("/"):
        return False
    if Path(norm).name in PROTECTED_USER_FILES:
        return False
    return True


def _strip_common_root(names: list[str]) -> str:
    """If a ZIP wraps everything inside one top-level folder containing sovereign_radar.py or manifest.json, return that prefix."""
    clean_names = [n.replace("\\", "/") for n in names if not n.endswith("/")]
    if not clean_names:
        return ""
    first_parts = {n.split("/", 1)[0] for n in clean_names if "/" in n}
    if len(first_parts) == 1 and all("/" in n for n in clean_names):
        prefix = next(iter(first_parts)) + "/"
        if any(n in (prefix + "sovereign_radar.py", prefix + "manifest.json") for n in clean_names):
            return prefix
    return ""


class IncrementalOTAUpdater:
    """Delta OTA & Local Patch Engine with Live Progress Reporting."""

    def __init__(self, base_dir: Path, log_cb: Callable[[str], None] | None = None):
        self.base_dir = base_dir
        self.log_cb = log_cb
        self.config_file = base_dir / "update_config.json"
        self.manifest_file = base_dir / "manifest.json"
        self.marker_file = base_dir / ".just_updated.json"
        self.backups_dir = base_dir / "backups"
        self.backups_dir.mkdir(exist_ok=True)
        self.busy = False
        self.pending_update = None
        self.config = self._load_config()

    def _log(self, msg: str):
        if self.log_cb:
            try:
                self.log_cb(msg)
            except Exception:
                pass

    def _prog(self, cb: Callable[[int, str], None] | None, pct: int, text: str):
        if cb:
            try:
                cb(max(0, min(100, int(pct))), text)
            except Exception:
                pass

    def _load_config(self) -> dict:
        cfg = dict(DEFAULT_UPDATE_CONFIG)
        if self.config_file.exists():
            try:
                raw = json.loads(self.config_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cfg.update(raw)
            except Exception:
                pass
        return cfg

    def save_config(self):
        try:
            self.config_file.write_text(json.dumps(self.config, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def get_local_version(self) -> str:
        if self.manifest_file.exists():
            try:
                m = json.loads(self.manifest_file.read_text(encoding="utf-8"))
                if m.get("version"):
                    return str(m["version"])
            except Exception:
                pass
        return APP_VERSION

    def _write_updated_marker(self, old_ver: str, new_ver: str, count: int, files: list[str]):
        try:
            self.marker_file.write_text(json.dumps({
                "from": old_ver, "to": new_ver, "count": count,
                "files": files[:12], "ts": int(time.time())
            }, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def consume_just_updated(self) -> dict | None:
        """Returns info dict once on launch right after a successful update, then clears the marker."""
        if not self.marker_file.exists():
            return None
        try:
            data = json.loads(self.marker_file.read_text(encoding="utf-8"))
            self.marker_file.unlink(missing_ok=True)
            if isinstance(data, dict) and data.get("to"):
                return data
        except Exception:
            try:
                self.marker_file.unlink(missing_ok=True)
            except Exception:
                pass
        return None

    def _resolve_file_url(self, manifest_url: str, rel_path: str, entry: dict) -> str:
        if entry.get("url"):
            return str(entry["url"])
        base_url = manifest_url.rsplit("/", 1)[0]
        return f"{base_url}/{rel_path.replace(os.sep, '/')}"

    def check_remote_manifest_async(self, done_cb: Callable[[dict], None] | None = None,
                                    progress_cb: Callable[[int, str], None] | None = None):
        if self.busy:
            return
        threading.Thread(target=self._check_worker, args=(done_cb, progress_cb), daemon=True).start()

    def _check_worker(self, done_cb, progress_cb):
        self.busy = True
        url = str(self.config.get("manifest_url") or "").strip()
        if not url:
            res = {"ok": False, "has_update": False, "message": "ضع رابط manifest.json الخاص بك (GitHub Raw) لتفعيل التحديث التلقائي، أو استخدم زر (تثبيت باتش محلي)."}
            self.busy = False
            self._prog(progress_cb, 0, "في انتظار رابط manifest.json")
            if done_cb:
                done_cb(res)
            return

        self._prog(progress_cb, 20, "جاري الاتصال بسيرفر التحديثات...")
        self._log(f"[OTA] 🔎 جاري فحص التحديثات الجزئية (Delta Patch) من: {url}")
        try:
            resp = requests.get(url, headers={"User-Agent": f"SovereignClarity-OTA/{APP_VERSION}"}, timeout=12)
            if resp.status_code != 200:
                res = {"ok": False, "has_update": False, "message": f"فشل قراءة manifest.json (HTTP {resp.status_code})"}
                self._prog(progress_cb, 0, res["message"])
                if done_cb:
                    done_cb(res)
                return

            self._prog(progress_cb, 60, "جاري مقارنة بصمات SHA-256 للملفات...")
            remote = resp.json()
            remote_ver = str(remote.get("version") or "0.0.0")
            local_ver = self.get_local_version()
            files_map = remote.get("files") or {}

            changed_files = []
            total_bytes = 0
            for rel_path, meta in files_map.items():
                if not is_safe_rel_path(rel_path):
                    continue
                target = self.base_dir / rel_path
                want_sha = str(meta.get("sha256") or "").lower()
                if not target.exists() or (want_sha and sha256_file(target).lower() != want_sha):
                    changed_files.append({
                        "path": rel_path,
                        "sha256": want_sha,
                        "size": int(meta.get("size") or 0),
                        "url": self._resolve_file_url(url, rel_path, meta),
                    })
                    total_bytes += int(meta.get("size") or 0)

            has_upd = len(changed_files) > 0 and (parse_version(remote_ver) >= parse_version(local_ver))
            res = {
                "ok": True,
                "has_update": has_upd,
                "local_version": local_ver,
                "remote_version": remote_ver,
                "changelog": str(remote.get("changelog") or ""),
                "changed_files": changed_files,
                "total_bytes": total_bytes,
                "manifest": remote,
                "message": (
                    f"✨ يتوفر تحديث جديد v{remote_ver}! ({len(changed_files)} ملفات معدّلة فقط • {total_bytes/1024:.1f} KB)"
                    if has_upd else f"✅ نسختك محدثة بالكامل لأحدث إصدار (v{local_ver})"
                ),
            }
            self.pending_update = res if has_upd else None
            self._prog(progress_cb, 100, res["message"])
            self._log(f"[OTA] {res['message']}")
            if done_cb:
                done_cb(res)
        except Exception as e:
            res = {"ok": False, "has_update": False, "message": f"تعذر الاتصال بسيرفر التحديث: {e}"}
            self._prog(progress_cb, 0, res["message"])
            self._log(f"[OTA] ⚠️ {res['message']}")
            if done_cb:
                done_cb(res)
        finally:
            self.busy = False

    def apply_pending_ota_async(self, done_cb: Callable[[dict], None] | None = None,
                                progress_cb: Callable[[int, str], None] | None = None):
        if self.busy or not self.pending_update:
            return
        threading.Thread(target=self._apply_ota_worker, args=(dict(self.pending_update), done_cb, progress_cb), daemon=True).start()

    def _apply_ota_worker(self, upd: dict, done_cb, progress_cb):
        self.busy = True
        changed = upd.get("changed_files") or []
        remote_ver = upd.get("remote_version", "next")
        local_ver = upd.get("local_version", APP_VERSION)
        backup_dir = self.backups_dir / f"v{local_ver}_{time.strftime('%Y%m%d_%H%M%S')}"
        backup_dir.mkdir(parents=True, exist_ok=True)

        downloaded = []
        total = max(1, len(changed))
        try:
            self._prog(progress_cb, 5, f"بدء التحديث الجزئي إلى v{remote_ver}...")
            self._log(f"[OTA] ⬇️ تحميل {len(changed)} ملفات معدّلة فقط (Delta Update → v{remote_ver})...")

            for idx, item in enumerate(changed, 1):
                pct = 10 + int((idx / total) * 55)
                self._prog(progress_cb, pct, f"⬇️ تحميل ({idx}/{total}): {item['path']}...")
                r = requests.get(item["url"], headers={"User-Agent": f"SovereignClarity-OTA/{APP_VERSION}"}, timeout=20)
                if r.status_code != 200:
                    raise RuntimeError(f"فشل تحميل {item['path']} (HTTP {r.status_code})")
                data = r.content
                if item["sha256"] and sha256_bytes(data).lower() != item["sha256"].lower():
                    raise RuntimeError(f"تلف في بصمة SHA-256 للملف {item['path']} — تم إلغاء التحديث للأمان!")
                downloaded.append((item["path"], data))

            self._prog(progress_cb, 72, "🛡️ حفظ نسخة احتياطية قبل الدمج...")
            for rel_path, _ in downloaded:
                dst = self.base_dir / rel_path
                if dst.exists():
                    b_dst = backup_dir / rel_path
                    b_dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dst, b_dst)
            if self.manifest_file.exists():
                shutil.copy2(self.manifest_file, backup_dir / "manifest.json")

            for idx, (rel_path, data) in enumerate(downloaded, 1):
                pct = 76 + int((idx / total) * 20)
                self._prog(progress_cb, pct, f"⚡ تثبيت ({idx}/{total}): {rel_path}...")
                dst = self.base_dir / rel_path
                dst.parent.mkdir(parents=True, exist_ok=True)
                tmp = dst.with_suffix(dst.suffix + ".ota_tmp")
                tmp.write_bytes(data)
                os.replace(tmp, dst)

            if upd.get("manifest"):
                self.manifest_file.write_text(json.dumps(upd["manifest"], indent=2, ensure_ascii=False), encoding="utf-8")

            applied_names = [p for p, _ in downloaded]
            try:
                from sovereign_cleaner import clean_stale_update_data
                clean_stale_update_data(self.base_dir, target_version=str(remote_ver), force=True, preserve_user_prefs=True, clean_build_artifacts=True)
            except Exception:
                pass
            self._write_updated_marker(local_ver, remote_ver, len(downloaded), applied_names)
            self.pending_update = None
            res = {
                "ok": True,
                "from_version": local_ver,
                "version": remote_ver,
                "count": len(downloaded),
                "files": applied_names,
                "backup_dir": str(backup_dir),
                "message": f"✅ تم التحديث بنجاح إلى v{remote_ver} ({len(downloaded)} ملفات)! اضغط إعادة تشغيل الآن للتفعيل.",
            }
            self._prog(progress_cb, 100, f"✅ اكتمل التحديث إلى v{remote_ver} (100%)")
            self._log(f"[OTA] {res['message']}")
            if done_cb:
                done_cb(res)
        except Exception as e:
            self._prog(progress_cb, 0, f"❌ فشل التحديث: {e}")
            self._log(f"[OTA] ❌ فشل التحديث ({e}) — ملفاتك الأصلية سليمة 100%.")
            if done_cb:
                done_cb({"ok": False, "message": f"فشل التحديث: {e}"})
        finally:
            self.busy = False

    def apply_local_patch_zip_async(self, zip_path: Path,
                                    done_cb: Callable[[dict], None] | None = None,
                                    progress_cb: Callable[[int, str], None] | None = None):
        if self.busy:
            return
        threading.Thread(target=self._local_patch_worker, args=(zip_path, done_cb, progress_cb), daemon=True).start()

    def _local_patch_worker(self, zip_path: Path, done_cb, progress_cb):
        self.busy = True
        try:
            res = self.apply_local_patch_zip(zip_path, progress_cb=progress_cb)
            if done_cb:
                done_cb(res)
        finally:
            self.busy = False

    def install_local_patch(self, zip_path,
                            progress_cb: Callable[[int, str], None] | None = None) -> dict:
        """Alias for apply_local_patch_zip (accepts str or Path)."""
        return self.apply_local_patch_zip(Path(zip_path), progress_cb=progress_cb)

    def apply_local_patch_zip(self, zip_path: Path,
                              progress_cb: Callable[[int, str], None] | None = None) -> dict:
        """Applies a lightweight patch_v*.zip (or nested full ZIP) smoothly with live progress updates."""
        zip_path = Path(zip_path)
        if not zip_path.exists():
            return {"ok": False, "message": "ملف الباتش غير موجود."}
        local_ver = self.get_local_version()
        backup_dir = self.backups_dir / f"v{local_ver}_local_{time.strftime('%Y%m%d_%H%M%S')}"
        backup_dir.mkdir(parents=True, exist_ok=True)
        applied_files = []
        new_ver = local_ver

        try:
            self._prog(progress_cb, 8, f"📦 فحص ملف الباتش: {zip_path.name}...")
            with zipfile.ZipFile(zip_path, "r") as zf:
                raw_names = [n for n in zf.namelist() if not n.endswith("/")]
                prefix = _strip_common_root(raw_names)
                valid_entries = []
                for name in raw_names:
                    clean = name.replace("\\", "/")
                    if prefix and clean.startswith(prefix):
                        clean = clean[len(prefix):]
                    if is_safe_rel_path(clean):
                        valid_entries.append((name, clean))

                if not valid_entries:
                    raise RuntimeError("ملف الباتش لا يحتوي على ملفات تحديث صالحة.")

                total = len(valid_entries)
                self._prog(progress_cb, 22, f"🛡️ أخذ نسخة احتياطية لـ {total} ملفات...")

                for idx, (orig_name, clean) in enumerate(valid_entries, 1):
                    pct = 25 + int((idx / total) * 70)
                    self._prog(progress_cb, pct, f"⚡ تحديث ({idx}/{total}): {clean}")
                    dst = self.base_dir / clean
                    if dst.exists():
                        b_dst = backup_dir / clean
                        b_dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(dst, b_dst)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    data = zf.read(orig_name)
                    tmp = dst.with_suffix(dst.suffix + ".patch_tmp")
                    tmp.write_bytes(data)
                    os.replace(tmp, dst)
                    applied_files.append(clean)
                    if clean == "manifest.json":
                        try:
                            new_ver = str(json.loads(data.decode("utf-8")).get("version") or new_ver)
                        except Exception:
                            pass
                    if total <= 25:
                        time.sleep(0.03)  # Smooth visible bar animation for small patches

            cleaned_n = 0
            try:
                from sovereign_cleaner import clean_stale_update_data
                cr = clean_stale_update_data(self.base_dir, target_version=str(new_ver), force=True, preserve_user_prefs=True, clean_build_artifacts=True)
                cleaned_n = int(cr.get("removed_count", 0))
            except Exception:
                pass
            self._write_updated_marker(local_ver, new_ver, len(applied_files), applied_files)
            msg = f"✅ تم التحديث إلى v{new_ver} ({len(applied_files)} ملفات) وتنظيف {cleaned_n} كاش/ملف قديم بنجاح!"
            self._prog(progress_cb, 100, f"✅ اكتمل التحديث إلى v{new_ver} (100%)")
            self._log(f"[PATCH] {msg}")
            return {
                "ok": True,
                "from_version": local_ver,
                "count": len(applied_files),
                "version": new_ver,
                "files": applied_files,
                "message": msg,
            }
        except Exception as e:
            msg = f"❌ فشل تطبيق الباتش المحلي: {e}"
            self._prog(progress_cb, 0, msg)
            self._log(f"[PATCH] {msg}")
            return {"ok": False, "message": msg}

    def rollback_last_backup(self) -> dict:
        snaps = sorted([p for p in self.backups_dir.iterdir() if p.is_dir()], reverse=True)
        if not snaps:
            return {"ok": False, "message": "لا توجد نسخة احتياطية سابقة للاسترجاع."}
        latest = snaps[0]
        restored = 0
        try:
            for fp in latest.rglob("*"):
                if fp.is_file():
                    rel = fp.relative_to(latest)
                    dst = self.base_dir / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(fp, dst)
                    restored += 1
            msg = f"↩️ تم استرجاع النسخة السابقة ({latest.name} • {restored} ملفات) بنجاح!"
            self._log(f"[ROLLBACK] {msg}")
            return {"ok": True, "count": restored, "message": msg}
        except Exception as e:
            return {"ok": False, "message": f"فشل الاسترجاع: {e}"}

    @staticmethod
    def restart_application():
        """Cleanly relaunches Sovereign Radar to activate newly patched modules."""
        try:
            if getattr(sys, "frozen", False):
                os.execv(sys.executable, [sys.executable] + sys.argv[1:])
            else:
                os.execv(sys.executable, [sys.executable] + sys.argv)
        except Exception:
            pass
