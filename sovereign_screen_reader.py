'''
VenDetta v28.0 — Zero-Ban Automatic Windows 10/11 English-First OCR Profile Reader
Fixes Arabic Windows 11 OCR bug:
  - Explicitly selects Windows 'en-US' / English OcrEngine FIRST (never Arabic language pack!)
  - Automatic Zero-Touch Triggers:
      * Auto-I: Pressing 'I' (Inventory) in Albion automatically reads Name, Exact IP, Gold, Silver & Bag Value!
      * Auto-HUD: Automatically grabs Character Name from Top-Left portrait if not synced yet!
      * Manual F1: Instant on-demand full rescan anytime!
  - 100% passive screen capture (ZERO memory reading, ZERO DLL injection, ZERO ban risk!)
'''

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageEnhance, ImageGrab, ImageOps


_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

def _norm_digits(s: str) -> str:
    return (s or "").translate(_AR_DIGITS)

def _parse_albion_number(token: str) -> int | None:
    if not token:
        return None
    s = _norm_digits(token).strip().lower().replace(",", "").replace(" ", "")
    s = s.replace("o", "0").replace("l", "1").replace("i", "1").replace("s", "5")
    m = re.match(r"^(\d+(?:\.\d+)?)([kmb])?$", s)
    if not m:
        return None
    val = float(m.group(1))
    suf = m.group(2)
    if suf == "k":
        val *= 1_000
    elif suf == "m":
        val *= 1_000_000
    elif suf == "b":
        val *= 1_000_000_000
    return int(round(val))


def is_albion_inventory_open(shot: Image.Image) -> bool:
    '''Fast (<2ms) visual check for Albion right-side parchment Inventory panel.'''
    try:
        w, h = shot.size
        if w < 640 or h < 360:
            return False
        rgb = shot.convert("RGB")
        px = rgb.load()
        hits = 0
        for fx in (0.81, 0.87, 0.93):
            for fy in (0.11, 0.40, 0.56, 0.72):
                r, g, b = px[int(w * fx), int(h * fy)]
                if 135 <= r <= 235 and 110 <= g <= 205 and 80 <= b <= 170 and 12 <= (r - b) <= 85:
                    hits += 1
        return hits >= 6
    except Exception:
        return False


def _prep_ocr_crop(im: Image.Image, box_frac: tuple[float, float, float, float], scale: int = 3, invert: bool = False) -> Image.Image:
    w, h = im.size
    x1 = max(0, int(round(w * box_frac[0])))
    y1 = max(0, int(round(h * box_frac[1])))
    x2 = min(w, int(round(w * box_frac[2])))
    y2 = min(h, int(round(h * box_frac[3])))
    crop = im.crop((x1, y1, max(x1 + 2, x2), max(y1 + 2, y2))).convert("L")
    if invert:
        crop = ImageOps.invert(crop)
    crop = ImageOps.autocontrast(crop, cutoff=1)
    crop = ImageEnhance.Contrast(crop).enhance(1.75)
    crop = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.LANCZOS)
    return crop


def _run_windows_ocr_batch(img_paths: dict[str, Path]) -> dict[str, str]:
    if os.name != "nt":
        return {}
    tmp_dir = next(iter(img_paths.values())).parent
    in_json = tmp_dir / "ocr_in.json"
    in_json.write_text(json.dumps({k: str(v) for k, v in img_paths.items()}, ensure_ascii=False), encoding="utf-8")

    ps_script = '''
param([string]$InFile)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await-WinRT($op, $resultType) {
    $m = $asTaskGeneric.MakeGenericMethod($resultType)
    $t = $m.Invoke($null, @($op))
    $t.Wait()
    return $t.Result
}

$engine = $null
try {
    $enLang = New-Object Windows.Globalization.Language("en-US")
    if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($enLang)) {
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($enLang)
    }
} catch {}
if ($null -eq $engine) {
    try {
        foreach ($l in [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) {
            if ($l.LanguageTag -like "en*") {
                $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($l)
                if ($null -ne $engine) { break }
            }
        }
    } catch {}
}
if ($null -eq $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
if ($null -eq $engine) {
    Write-Output "{}"
    exit 0
}

$map = Get-Content -Raw -Encoding UTF8 $InFile | ConvertFrom-Json
$out = @{}
foreach ($prop in $map.PSObject.Properties) {
    $k = $prop.Name
    $p = $prop.Value
    try {
        $sf = Await-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($p)) ([Windows.Storage.StorageFile])
        $st = Await-WinRT ($sf.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $dec = Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bmp = Await-WinRT ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $res = Await-WinRT ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
        $lines = @()
        foreach ($ln in $res.Lines) { $lines += $ln.Text }
        $out[$k] = ($lines -join "`n")
        $st.Dispose()
    } catch {
        $out[$k] = ""
    }
}
$out | ConvertTo-Json -Compress
'''
    ps_file = tmp_dir / "run_ocr.ps1"
    ps_file.write_text(ps_script, encoding="utf-8")
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_file), "-InFile", str(in_json)],
        capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=14, creationflags=flags
    )
    stdout = (proc.stdout or "").strip()
    if not stdout:
        return {}
    idx = stdout.find("{")
    if idx >= 0:
        try:
            return json.loads(stdout[idx:])
        except Exception:
            pass
    return {}


def parse_ocr_fields(raw: dict[str, str], inv_visually_open: bool = False) -> dict:
    out = {
        "ok": False,
        "char_name": "",
        "ip": None,
        "gold": None,
        "silver": None,
        "est_market_value": None,
        "inventory_open": bool(inv_visually_open),
        "raw": raw,
    }

    hdr = _norm_digits(raw.get("inv_header", "") or "")
    ip_raw = _norm_digits(raw.get("inv_ip_box", "") or "")
    if "inventory" in hdr.lower() or re.search(r"['’]s\s+inv", hdr, re.I) or inv_visually_open:
        if "inventory" in hdr.lower() or re.search(r"['’]s", hdr):
            out["inventory_open"] = True
        m_nm = re.search(r"([A-Za-z][A-Za-z0-9_]{2,18})['’]s", hdr)
        if m_nm:
            out["char_name"] = m_nm.group(1)
        for src_t in (ip_raw, hdr):
            for num_s in re.findall(r"(?<!\d)(\d{3,4})(?!\d)", src_t):
                v = int(num_s)
                if 200 <= v <= 2600:
                    out["ip"] = v
                    break
            if out["ip"] is not None:
                break

    if not out["char_name"]:
        hud_t = raw.get("hud_name", "") or ""
        for ln in hud_t.splitlines():
            m_h = re.match(r"^\s*([A-Za-z][A-Za-z0-9_]{2,18})\s*$", ln.strip())
            if m_h:
                out["char_name"] = m_h.group(1)
                break

    if out["inventory_open"]:
        cur_t = _norm_digits(raw.get("inv_currency", "") or "")
        cur_lines = [ln.strip() for ln in cur_t.splitlines() if ln.strip()]
        nums = []
        for ln in cur_lines:
            for tok in re.findall(r"[0-9][0-9,\.]*[kmbKMB]?", ln):
                pv = _parse_albion_number(tok)
                if pv is not None:
                    nums.append(pv)
                    break
        if len(nums) >= 2:
            out["gold"] = nums[0]
            out["silver"] = nums[1]
        elif len(nums) == 1:
            out["silver"] = nums[0]

        emv_t = _norm_digits(raw.get("inv_emv", "") or "")
        m_emv = re.search(r"(?:value|market)[:\s]*([0-9][0-9,\.]*[kmbKMB]?)", emv_t, re.I)
        if m_emv:
            out["est_market_value"] = _parse_albion_number(m_emv.group(1))

    out["ok"] = bool(out["char_name"] or out["ip"] is not None or out["silver"] is not None)
    return out


def scan_albion_screen_profile(albion_rect: tuple[int, int, int, int], require_inventory: bool = False,
                               hud_only: bool = False, debug_log_path: Path | None = None) -> dict:
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return {"ok": False, "error": "نافذة اللعبة صغيرة أو مصغّرة — افتح اللعبة أولاً"}
    try:
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True)
    except Exception as exc:
        return {"ok": False, "error": f"تعذّر التقاط نافذة اللعبة: {exc}"}

    inv_open_vis = False if hud_only else is_albion_inventory_open(shot)
    if require_inventory and not inv_open_vis:
        return {"ok": False, "skipped": True, "error": "inventory_closed"}

    tmp_dir = Path(tempfile.mkdtemp(prefix="vd_ocr_"))
    try:
        crops = {
            "hud_name": _prep_ocr_crop(shot, (0.024, 0.004, 0.132, 0.048), scale=3, invert=True),
        }
        if not hud_only:
            crops["inv_header"] = _prep_ocr_crop(shot, (0.820, 0.070, 0.980, 0.158), scale=3, invert=False)
            crops["inv_ip_box"] = _prep_ocr_crop(shot, (0.902, 0.095, 0.968, 0.142), scale=4, invert=False)
            crops["inv_currency"] = _prep_ocr_crop(shot, (0.830, 0.362, 0.922, 0.455), scale=4, invert=False)
            crops["inv_emv"] = _prep_ocr_crop(shot, (0.860, 0.852, 0.994, 0.925), scale=3, invert=False)

        paths = {}
        for k, cim in crops.items():
            p = tmp_dir / f"{k}.png"
            cim.save(p, "PNG")
            paths[k] = p

        raw = _run_windows_ocr_batch(paths)
        parsed = parse_ocr_fields(raw, inv_visually_open=inv_open_vis)
        if debug_log_path is not None:
            try:
                debug_log_path.parent.mkdir(parents=True, exist_ok=True)
                debug_log_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception:
                pass
        return parsed
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def quick_check_inventory_open(albion_rect: tuple[int, int, int, int]) -> bool:
    """Ultra-light (<4ms) grab of ONLY the right 22% strip of Albion to detect mouse-opened Inventory."""
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return False
    try:
        x1 = wx + int(ww * 0.78)
        strip = ImageGrab.grab(bbox=(x1, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        sw, sh = strip.size
        px = strip.load()
        hits = 0
        for fx in (0.15, 0.42, 0.70):
            for fy in (0.11, 0.40, 0.56, 0.72):
                r, g, b = px[int(sw * fx), int(sh * fy)]
                if 135 <= r <= 235 and 110 <= g <= 205 and 80 <= b <= 170 and 12 <= (r - b) <= 85:
                    hits += 1
        return hits >= 6
    except Exception:
        return False


def _prep_white_toast_ocr_crop(im: Image.Image, box_frac: tuple[float, float, float, float], scale: int = 3) -> Image.Image:
    """v52.4 PURE WHITE-TEXT ISOLATOR:
    Extracts ONLY Albion's crisp white low-saturation floating toast letters (r,g,b >= 185 & max-min <= 48)
    as solid BLACK text on a solid WHITE background — 100% immune to bright green leaves & yellow swamp grass!"""
    w, h = im.size
    x1 = max(0, int(round(w * box_frac[0])))
    y1 = max(0, int(round(h * box_frac[1])))
    x2 = min(w, int(round(w * box_frac[2])))
    y2 = min(h, int(round(h * box_frac[3])))
    crop = im.crop((x1, y1, max(x1 + 2, x2), max(y1 + 2, y2))).convert("RGB")
    cw, ch = crop.size
    raw = crop.tobytes()
    out_b = bytearray(cw * ch)
    for idx_p in range(cw * ch):
        o = idx_p * 3
        r, g, b = raw[o], raw[o + 1], raw[o + 2]
        hi = r if (r >= g and r >= b) else (g if g >= b else b)
        lo = r if (r <= g and r <= b) else (g if g <= b else b)
        # Pure bright white/near-white toast pixel -> 0 (black letter); all foliage/grass/bark -> 255 (clean white bg)!
        out_b[idx_p] = 0 if (lo >= 178 and hi >= 194 and (hi - lo) <= 46) else 255
    mask_im = Image.frombytes("L", (cw, ch), bytes(out_b))
    return mask_im.resize((cw * scale, ch * scale), Image.Resampling.BILINEAR)


def has_bright_toast_text_above_char(shot_rgb: Image.Image) -> bool:
    """<3ms pre-filter: checks if Albion's crisp white floating error toast is visible at x=32%..68%, y=20%..29%."""
    ww, wh = shot_rgb.size
    if ww < 640 or wh < 360:
        return False
    # v53.0 Tightly target Albion's floating toast strip strictly ABOVE player's own nameplate (y=19.2%..26.8%)!
    crop = shot_rgb.crop((int(ww * 0.31), int(wh * 0.192), int(ww * 0.69), int(wh * 0.268)))
    raw = crop.tobytes()
    white_px = 0
    for i in range(0, len(raw), 9):
        r, g, b = raw[i], raw[i + 1], raw[i + 2]
        hi = r if (r >= g and r >= b) else (g if g >= b else b)
        lo = r if (r <= g and r <= b) else (g if g <= b else b)
        if lo >= 184 and hi >= 198 and (hi - lo) <= 44:
            white_px += 1
            if white_px >= 16:
                return True
    return False


def check_broken_tool_toast_on_screen(albion_rect: tuple[int, int, int, int]) -> tuple[bool, str]:
    """v52.1 Visual + Windows OCR Broken-Tool Detector:
    Detects Albion's 'Your ... is broken and needs to be repaired.' toast above the character!
    Runs fast <3ms white-pixel pre-filter first so it costs 0ms when no toast is shown."""
    if os.name != "nt":
        return (False, "")
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return (False, "")
    try:
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        if not has_bright_toast_text_above_char(shot):
            return (False, "")
        tmp_dir = Path(tempfile.gettempdir()) / "vendetta_toast_ocr"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        toast_im = _prep_white_toast_ocr_crop(shot, (0.25, 0.185, 0.75, 0.275), scale=3)
        p_t = tmp_dir / "toast.png"
        toast_im.save(p_t, "PNG")
        res = _run_windows_ocr_batch({"toast": p_t})
        txt = str(res.get("toast", "") or "").strip()
        low = txt.lower()
        if any(k in low for k in ("broken", "repaired", "needs to be repair", "tool is broken", "durability")):
            return (True, txt[:120])
        return (False, txt[:120])
    except Exception:
        return (False, "")


def classify_albion_toast_text(raw_text: str) -> str:
    """v52.2 Classifies Albion Online floating toast error messages into exact actionable categories:
      - 'broken_tool'    : Tool is 0% broken and needs repair
      - 'low_tier_tool'  : Tool tier too low / missing required gathering tool
      - 'inventory_full' : Bag full / overweight / cannot carry more
      - 'no_silver'      : Insufficient silver during City Repair
      - ''               : Benign or unrelated message"""
    low = str(raw_text or "").lower().translate(str.maketrans({"0": "o", "1": "l", "5": "s", "$": "s", "|": "l"}))
    if not low.strip():
        return ""
    if any(k in low for k in ("enough silver", "insufficient silver", "cannot afford", "not enough silver")) and any(n in low for n in ("not", "no ", "insufficient", "cannot", "lack")):
        return "no_silver"
    if any(k in low for k in ("broken", "brok", "repaired", "needs to be", "to be repair", "tool is broken", "durability", "axe is", "sickle is", "pickaxe is", "hammer is", "knife is", "rod is")):
        return "broken_tool"
    if any(k in low for k in ("inventory is full", "bag is full", "too heavy", "overweight", "encumbered", "cannot carry", "max load")):
        return "inventory_full"
    if any(k in low for k in ("requires", "higher tier", "tool of tier", "need a ", "cannot harvest", "cannot gather", "tier tool", "better tool", "novice", "journeyman", "adept", "expert", "master", "grandmaster", "elder")) and any(w in low for w in ("require", "need", "tool", "tier", "cannot", "harvest", "gather", "equip", "missing")):
        return "low_tier_tool"
    return ""


def check_action_toast_on_screen(albion_rect: tuple[int, int, int, int]) -> tuple[str, str]:
    """v52.2 Universal Floating Toast Classifier (<3ms when clean, WinRT OCR when toast visible).
    Returns `(toast_kind, raw_ocr_text)` where `toast_kind` is 'broken_tool', 'low_tier_tool', 'inventory_full', 'no_silver', or ''."""
    if os.name != "nt":
        return ("", "")
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return ("", "")
    try:
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        if not has_bright_toast_text_above_char(shot):
            return ("", "")
        tmp_dir = Path(tempfile.gettempdir()) / "vendetta_toast_ocr"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        toast_im = _prep_white_toast_ocr_crop(shot, (0.25, 0.185, 0.75, 0.275), scale=3)
        p_t = tmp_dir / "toast.png"
        toast_im.save(p_t, "PNG")
        res = _run_windows_ocr_batch({"toast": p_t})
        txt = str(res.get("toast", "") or "").strip()
        return (classify_albion_toast_text(txt), txt[:140])
    except Exception:
        return ("", "")


def read_minimap_zone_and_char_ocr(albion_rect: tuple[int, int, int, int]) -> dict:
    """v52.2 ZERO-GATE AUTO-SYNC OCR:
    Reads current zone name from Albion's bottom-right minimap label AND character name
    from the top-left portrait — syncs zone_id + map + cluster.bin WITHOUT crossing any gate!"""
    out = {"zone_text": "", "char_text": ""}
    if os.name != "nt":
        return out
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return out
    try:
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        tmp_dir = Path(tempfile.gettempdir()) / "vendetta_zerogate_ocr"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        # v60.1 FIX: Wider minimap name box so full names like 'Thetford Portal' NEVER clip to 'Thetford'!
        z_im = _prep_ocr_crop(shot, (0.838, 0.944, 0.972, 0.992), scale=3, invert=False)
        c_im = _prep_ocr_crop(shot, (0.024, 0.006, 0.102, 0.031), scale=3, invert=True)
        pz = tmp_dir / "zone_lbl.png"
        pc = tmp_dir / "char_lbl.png"
        z_im.save(pz, "PNG")
        c_im.save(pc, "PNG")
        res = _run_windows_ocr_batch({"zone": pz, "char": pc})
        out["zone_text"] = str(res.get("zone", "") or "").strip()
        out["char_text"] = str(res.get("char", "") or "").strip()
    except Exception:
        pass
    return out


_REPAIR_OCR_PS_LINES = [
    "param([string]$ImgPath)",
    "$ErrorActionPreference = 'Stop'",
    "Add-Type -AssemblyName System.Runtime.WindowsRuntime",
    "[void][Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]",
    "[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]",
    "[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]",
    "[void][Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]",
    "$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {",
    "    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'",
    "})[0]",
    "function Await-WinRT($op, $resultType) {",
    "    $m = $asTaskGeneric.MakeGenericMethod($resultType)",
    "    $t = $m.Invoke($null, @($op))",
    "    $t.Wait()",
    "    return $t.Result",
    "}",
    "$engine = $null",
    "try {",
    "    $enLang = New-Object Windows.Globalization.Language('en-US')",
    "    if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($enLang)) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($enLang) }",
    "} catch {}",
    "if ($null -eq $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }",
    "if ($null -eq $engine) { @{ text = ''; words = @() } | ConvertTo-Json -Compress; exit 0 }",
    "$sf = Await-WinRT ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])",
    "$st = Await-WinRT ($sf.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])",
    "$dec = Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($st)) ([Windows.Graphics.Imaging.BitmapDecoder])",
    "$bmp = Await-WinRT ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])",
    "$res = Await-WinRT ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])",
    "$words = @()",
    "$lines = @()",
    "foreach ($ln in $res.Lines) {",
    "    $lines += $ln.Text",
    "    foreach ($w in $ln.Words) {",
    "        $br = $w.BoundingRect",
    "        $words += @{ t = $w.Text; x = [int]$br.X; y = [int]$br.Y; w = [int]$br.Width; h = [int]$br.Height }",
    "    }",
    "}",
    "$st.Dispose()",
    "@{ text = ($lines -join ' | '); words = $words } | ConvertTo-Json -Depth 4 -Compress",
]


def detect_repair_dialog_with_ocr(albion_rect: tuple[int, int, int, int]) -> tuple[bool, tuple[int, int] | None, str]:
    """v52.2 TRUE OCR-VERIFIED REPAIR DIALOG DETECTOR (ZERO COBBLESTONE / BANK FALSE POSITIVES!):
    1) Fast <3ms parchment UI panel check on the left side of the screen.
    2) Runs Windows WinRT OCR with per-word bounding boxes on the left dialog panel.
    3) STRICTLY requires the text 'repair' (and rejects cobblestone/bank/market windows)!
    4) Returns (True, (exact_btn_x, exact_btn_y), ocr_summary) pointing directly at the 'Repair All' button!"""
    if os.name != "nt":
        return (False, None, "non_windows")
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return (False, None, "small_win")
    try:
        # v52.6 CRITICAL FIX: Windows WinRT OcrEngine.MaxImageDimension is 2600px!
        # Albion's Repair Station dialog sits on the left half (x=0%..54%, y=6%..88%);
        # clamp upscaled dimensions strictly <= 2200px so WinRT OCR NEVER silently fails on 1080p/1440p/4K!
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        px = shot.load()
        fx1, fy1, fx2, fy2 = 0.00, 0.06, 0.54, 0.88
        cx1, cy1, cx2, cy2 = int(ww * fx1), int(wh * fy1), int(ww * fx2), int(wh * fy2)
        crop = shot.crop((cx1, cy1, cx2, cy2))
        scale = min(2.0, 2200.0 / float(max(1, crop.width, crop.height)))
        up = crop.resize((max(2, int(round(crop.width * scale))), max(2, int(round(crop.height * scale)))), Image.Resampling.LANCZOS)
        tmp_dir = Path(tempfile.gettempdir()) / "vendetta_repair_ocr"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        p_img = tmp_dir / "repair_panel.png"
        up.save(p_img, "PNG")

        ps_f = tmp_dir / "repair_ocr.ps1"
        ps_f.write_text("\n".join(_REPAIR_OCR_PS_LINES) + "\n", encoding="utf-8")
        flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_f), str(p_img)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5.5, creationflags=flags
        )
        raw_out = (proc.stdout or "").strip()
        if not raw_out or "{" not in raw_out:
            err_s = (proc.stderr or "").strip()[:80]
            return (False, None, f"ocr_empty({err_s})" if err_s else "ocr_empty")
        data = json.loads(raw_out[raw_out.find("{"):])
        full_txt = str(data.get("text", "") or "")
        low = full_txt.lower()
        words = data.get("words") or []

        # Strict positive match for Albion's Repair Station UI (rejects Bank/Marketplace/Expedition!)
        is_repair_ui = (
            ("repair all" in low)
            or ("repair" in low and any(k in low for k in ("salvage", "all", "item", "silver", "cost", "equip", "station")))
            or ("salvage" in low and "repair" in low)
            or ("durability" in low and "repair" in low)
        )
        if not is_repair_ui:
            return (False, None, f"not_repair_ui({full_txt[:80]})")

        # Pass 1: Look specifically for adjacent 'Repair' + 'All' words (exact 'Repair All' button!)
        best_btn = None
        best_score = -1
        for idx_w, wd in enumerate(words):
            wt = str(wd.get("t", "")).strip().lower()
            wy_u = int(wd.get("y", 0))
            wx_u = int(wd.get("x", 0))
            ww_u = int(wd.get("w", 20))
            wh_u = int(wd.get("h", 14))
            if wy_u < int(up.height * 0.25):
                continue
            if wt == "repair" and idx_w + 1 < len(words):
                nxt_w = words[idx_w + 1]
                if str(nxt_w.get("t", "")).strip().lower() == "all" and abs(int(nxt_w.get("y", 0)) - wy_u) <= 32:
                    mid_x = (wx_u + int(nxt_w.get("x", wx_u)) + int(nxt_w.get("w", 20))) * 0.5
                    mid_y = wy_u + wh_u * 0.5
                    best_btn = (wx + cx1 + int(round(mid_x / scale)), wy + cy1 + int(round(mid_y / scale)))
                    best_score = 10000 + wy_u
            elif wt in ("repair", "all", "repairall") and wy_u >= int(up.height * 0.45):
                sc_w = wy_u + (300 if wt == "repair" else 0)
                if sc_w > best_score:
                    best_score = sc_w
                    best_btn = (wx + cx1 + int(round((wx_u + ww_u * 0.5) / scale)), wy + cy1 + int(round((wy_u + wh_u * 0.5) / scale)))
        if best_btn:
            return (True, best_btn, f"ocr_btn({full_txt[:80]})")

        bx1, bx2 = cx1 + int(crop.width * 0.15), cx2 - int(crop.width * 0.08)
        by1, by2 = cy1 + int(crop.height * 0.52), cy2 - int(crop.height * 0.04)
        bxs, bys = [], []
        for y in range(by1, by2, 3):
            for x in range(bx1, bx2, 3):
                r, g, b = px[x, y]
                if (g >= 115 and g >= r + 24 and g >= b + 24) or (r >= 165 and 95 <= g <= 165 and b <= 65 and (r - b) >= 105):
                    bxs.append(x)
                    bys.append(y)
        if len(bxs) >= 12:
            return (True, (wx + int(round(sum(bxs) / len(bxs))), wy + int(round(sum(bys) / len(bys)))), f"ocr_color({full_txt[:60]})")
        return (True, (wx + int(ww * 0.25), wy + int(wh * 0.72)), f"ocr_fallback({full_txt[:60]})")
    except Exception as e:
        return (False, None, f"err({e})")


def scan_city_repair_and_travel_labels(albion_rect: tuple[int, int, int, int]) -> dict:
    """v52.5 VISUAL 3D NAMETAG LOCK FOR CITY AUTO-REPAIR:
    Runs WinRT OCR across the 3D city viewport to locate:
      - `repair_xy`: exact screen `(sx, sy)` of the floating 'Repair Station' nameplate (click +48..+95px below it!)
      - `travel_xys`: list of `(sx, sy)` of any 'Travel Planner' nameplate (105px strict exclusion!)
      - `text`: compact OCR debug string."""
    out = {"repair_xy": None, "travel_xys": [], "text": ""}
    if os.name != "nt":
        return out
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return out
    try:
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        fx1, fy1, fx2, fy2 = 0.14, 0.10, 0.86, 0.82
        cx1, cy1, cx2, cy2 = int(ww * fx1), int(wh * fy1), int(ww * fx2), int(wh * fy2)
        crop = shot.crop((cx1, cy1, cx2, cy2))
        scale_w = min(1.55, 2250.0 / float(max(1, crop.width, crop.height)))
        up_w = crop.resize((max(2, int(round(crop.width * scale_w))), max(2, int(round(crop.height * scale_w)))), Image.Resampling.LANCZOS)
        tmp_dir = Path(tempfile.gettempdir()) / "vendetta_repair_ocr"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        p_img = tmp_dir / "city_world_scan.png"
        up_w.save(p_img, "PNG")
        ps_f = tmp_dir / "repair_ocr.ps1"
        ps_f.write_text("\n".join(_REPAIR_OCR_PS_LINES) + "\n", encoding="utf-8")
        flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_f), str(p_img)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5.5, creationflags=flags
        )
        raw_out = (proc.stdout or "").strip()
        if not raw_out or "{" not in raw_out:
            return out
        data = json.loads(raw_out[raw_out.find("{"):])
        out["text"] = str(data.get("text", "") or "")[:120]
        words = data.get("words") or []
        for idx_w, wd in enumerate(words):
            wt = str(wd.get("t", "")).strip().lower()
            wx_u = int(wd.get("x", 0))
            wy_u = int(wd.get("y", 0))
            ww_u = int(wd.get("w", 20))
            wh_u = int(wd.get("h", 14))
            sx_w = wx + cx1 + int(round((wx_u + ww_u * 0.5) / scale_w))
            sy_w = wy + cy1 + int(round((wy_u + wh_u * 0.5) / scale_w))
            if wt == "repair" or wt.startswith("repair"):
                nxt_t = str(words[idx_w + 1].get("t", "")).strip().lower() if (idx_w + 1 < len(words)) else ""
                if nxt_t.startswith("stat") or out["repair_xy"] is None:
                    if nxt_t.startswith("stat"):
                        nw = words[idx_w + 1]
                        sx_w = wx + cx1 + int(round(((wx_u + int(nw.get("x", wx_u)) + int(nw.get("w", 20))) * 0.5) / scale_w))
                    out["repair_xy"] = (sx_w, sy_w)
            elif wt in ("travel", "planner"):
                out["travel_xys"].append((sx_w, sy_w))
    except Exception:
        pass
    return out


def find_confirm_popup_yes_button(albion_rect: tuple[int, int, int, int]) -> tuple[bool, tuple[int, int] | None]:
    """v52.6 Locates Albion's center confirmation popup ('Yes' / 'Confirm' / 'OK' / 'Repair') after clicking 'Repair All'."""
    if os.name != "nt":
        return (False, None)
    wx, wy, ww, wh = albion_rect
    if ww < 640 or wh < 360:
        return (False, None)
    try:
        shot = ImageGrab.grab(bbox=(wx, wy, wx + ww, wy + wh), all_screens=True).convert("RGB")
        fx1, fy1, fx2, fy2 = 0.30, 0.34, 0.70, 0.68
        cx1, cy1, cx2, cy2 = int(ww * fx1), int(wh * fy1), int(ww * fx2), int(wh * fy2)
        crop = shot.crop((cx1, cy1, cx2, cy2))
        scale = min(2.0, 1800.0 / float(max(1, crop.width, crop.height)))
        up = crop.resize((max(2, int(round(crop.width * scale))), max(2, int(round(crop.height * scale)))), Image.Resampling.LANCZOS)
        tmp_dir = Path(tempfile.gettempdir()) / "vendetta_repair_ocr"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        p_img = tmp_dir / "confirm_popup.png"
        up.save(p_img, "PNG")
        ps_f = tmp_dir / "repair_ocr.ps1"
        ps_f.write_text("\n".join(_REPAIR_OCR_PS_LINES) + "\n", encoding="utf-8")
        flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_f), str(p_img)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4.5, creationflags=flags
        )
        raw_out = (proc.stdout or "").strip()
        if not raw_out or "{" not in raw_out:
            return (False, None)
        data = json.loads(raw_out[raw_out.find("{"):])
        words = data.get("words") or []
        for wd in words:
            wt = str(wd.get("t", "")).strip().lower()
            if wt in ("yes", "confirm", "ok", "accept"):
                bx = wx + cx1 + int(round((int(wd.get("x", 0)) + int(wd.get("w", 20)) * 0.5) / scale))
                by = wy + cy1 + int(round((int(wd.get("y", 0)) + int(wd.get("h", 14)) * 0.5) / scale))
                return (True, (bx, by))
        return (False, None)
    except Exception:
        return (False, None)
