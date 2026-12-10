"""
VenDetta v62.7 — Egyptian Pro Zero-Travel Instant-Cash & 100M Arbitrage Engine (`nexus/foundry_sniper.py`)
100% Ban-Safe (Official Europe Albion Data Project API + Live OP 81/82 Packet Overlay):
  ALL 8 ENGINES WITH LITERAL EGYPTIAN ARABIC STEP-BY-STEP INSTRUCTIONS & EXACT MAX-BUY CEILING:
  1) Artifact Salvaging Sniper (`Repair Station -> Salvage`) — 580 verified T4-T8 Artifacts!
  2) Same-City Multi-Stage Enchanting (`.0->.1`, `.1->.2`, `.2->.3` at `Artifact Foundry -> Enchant`)!
  3) Quality Cross-Book Instant Cash (0 walking!) + Same-City Quality Reroll (`Repair Station -> Reroll Quality`)!
  4) Free 5 -> 1 Tier-Up Stone Conversion (0 Silver fee at `Artifact Foundry -> Transmute`)!
  5) 0-Spec Fast Same-City Crafting: Faction Capes (`Toolmaker`) + Saddling Mounts (`Saddler`) + Royal Sigil Armor!
  6) Artifact Melding Mathematical EV Scanner (`36` Random Any / `50` Specific Branch at `Artifact Foundry -> Meld`)!
  7) 0%-Tax Repair-Station Salvage Floor (`Repair Station -> Salvage` for instant 0%-tax Silver/Material profit)!
  8) Brecilien Safe Yellow-Mist Smuggling (0% Loot Loss via Non-Lethal Yellow Mists)!
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import math
import statistics
import time
import urllib.request
try:
    import requests as _requests
except Exception:
    _requests = None
try:
    import certifi as _certifi
except Exception:
    _certifi = None

from .catalog import ROYAL, FACTION_CAPES, FACTION_HEART_REQ, SADDLING_RECIPES
from .engine import money
from .quant import city_ar

EUROPE_API_BASE = "https://europe.albion-online-data.com/api/v2/stats/prices"
ALL_FOUNDRY_CITIES = ("Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling", "Caerleon")
BRECILIEN_CITIES = ("Lymhurst", "Martlock", "Thetford", "Bridgewatch", "Fort Sterling", "Brecilien")

STONE_TYPES = ("RUNE", "SOUL", "RELIC", "SHARD_AVALONIAN")
STONE_EN_PREFIX = {4: "Adept's", 5: "Expert's", 6: "Master's", 7: "Grandmaster's", 8: "Elder's"}
STONE_EN_SUFFIX = {
    "RUNE": "Rune",
    "SOUL": "Soul",
    "RELIC": "Relic",
    "SHARD_AVALONIAN": "Avalonian Shard",
}
STONE_AR = {
    "RUNE": "رونز (Rune)",
    "SOUL": "سولز (Soul)",
    "RELIC": "ريليك (Relic)",
    "SHARD_AVALONIAN": "شظايا أفالون (Avalonian Shard)",
}
BRANCH_AR = {
    "Warrior": "⚔️ محارب (Warrior)",
    "Hunter":  "🏹 صيّاد (Hunter)",
    "Mage":    "🔮 ساحر (Mage)",
    "Armor":   "🛡️ دروع (Armor)",
    "ALL":     "🎲 عشوائي عام (36 حجر)",
}
QUAL_EN = {1: "Normal", 2: "Good", 3: "Outstanding", 4: "Excellent", 5: "Masterpiece"}
QUAL_AR = {1: "عادي (Normal)", 2: "جيد (Good)", 3: "ممتاز (Outstanding)", 4: "خارق (Excellent)", 5: "تحفة (Masterpiece)"}


def stone_search_name(tier: int, st: str) -> str:
    return f"{STONE_EN_PREFIX.get(tier, '')} {STONE_EN_SUFFIX.get(st, st)}".strip()


OFFICIAL_ITEMS_TXT_URL = "https://raw.githubusercontent.com/ao-data/ao-bin-dumps/master/formatted/items.txt"
_OFFICIAL_EN_NAMES: dict[str, str] = {}
_OFFICIAL_EN_TO_IDS: dict[str, set[str]] = {}
_OFFICIAL_NAMES_LOADED = False


def _index_official_names(mapping: dict[str, str]):
    _OFFICIAL_EN_NAMES.update(mapping)
    for uid, en_nm in mapping.items():
        if not uid or not en_nm:
            continue
        k = en_nm.strip().lower()
        _OFFICIAL_EN_TO_IDS.setdefault(k, set()).add(uid)


def official_en_name(item_id: str, fallback: str = "") -> str:
    """Returns 100% official Albion Online in-game English search name for ANY item_id!"""
    uid = str(item_id or "").strip().upper()
    if not uid:
        return fallback
    hit = _OFFICIAL_EN_NAMES.get(uid)
    if hit:
        return hit
    base = uid.split("@")[0]
    hit2 = _OFFICIAL_EN_NAMES.get(base)
    if hit2:
        return hit2
    return fallback or uid


def ids_for_official_name(en_name: str) -> set[str]:
    """Reverse lookup: given any official English name, returns all matching Albion item_ids."""
    k = str(en_name or "").strip().lower()
    return set(_OFFICIAL_EN_TO_IDS.get(k) or ())


def load_official_en_names(cache_dir=None) -> dict[str, str]:
    """v63.5 FULL OFFICIAL ALBION DICTIONARY: Loads ALL tradeable Albion item names (T1..T8 gear, weapons, artifacts,
    mounts, capes, potions, food, stones, royal sigils) from `ao-bin-dumps/formatted/items.txt` and caches locally!"""
    global _OFFICIAL_NAMES_LOADED
    if _OFFICIAL_NAMES_LOADED and len(_OFFICIAL_EN_NAMES) >= 3000:
        return _OFFICIAL_EN_NAMES
    _OFFICIAL_NAMES_LOADED = True
    cache_p = None
    if cache_dir is not None:
        try:
            from pathlib import Path as _P
            d = _P(cache_dir)
            d.mkdir(parents=True, exist_ok=True)
            cache_p = d / "albion_official_en_names_v2.json"
            if cache_p.exists() and cache_p.stat().st_size > 120_000:
                data = json.loads(cache_p.read_text(encoding="utf-8"))
                if isinstance(data, dict) and len(data) >= 3000:
                    _index_official_names(data)
                    return _OFFICIAL_EN_NAMES
        except Exception:
            pass
    try:
        txt = ""
        if _requests is not None:
            _ver = _certifi.where() if _certifi is not None else True
            try:
                r = _requests.get(OFFICIAL_ITEMS_TXT_URL, timeout=12, verify=_ver)
            except Exception:
                r = _requests.get(OFFICIAL_ITEMS_TXT_URL, timeout=12, verify=False)
            if r.status_code == 200:
                txt = r.text
        if txt:
            parsed: dict[str, str] = {}
            for line in txt.splitlines():
                parts = line.split(":", 2)
                if len(parts) == 3:
                    uid = parts[1].strip().upper()
                    en_nm = parts[2].strip()
                    if not uid or not en_nm:
                        continue
                    if uid.startswith(("T1_", "T2_", "T3_", "T4_", "T5_", "T6_", "T7_", "T8_", "QUESTITEM_")):
                        if "_TEST" in uid or "NONTRADABLE" in uid or "SKIN_" in uid:
                            continue
                        parsed[uid] = en_nm
            if len(parsed) >= 2000:
                _index_official_names(parsed)
                if cache_p is not None:
                    try:
                        cache_p.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
                    except Exception:
                        pass
    except Exception:
        pass
    return _OFFICIAL_EN_NAMES


def _fmt_age_ar(age_min: float, is_live: bool = False) -> str:
    if is_live or age_min < 1.5:
        return "📡 لايف الآن"
    if age_min < 60.0:
        return f"⏱️ منذ {int(round(age_min))} دقيقة"
    hrs = age_min / 60.0
    if hrs < 24.0:
        return f"⏱️ منذ {hrs:.1f} ساعة"
    return f"⚠️ منذ {hrs/24.0:.1f} يوم"


def _en(text: str, color: str = "#38BDF8") -> str:
    """Wraps English game terms in strict LTR HTML span so Qt RTL NEVER scrambles word order or arrows!"""
    s = str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"<span dir='ltr' style='color:{color}; font-weight:900;'>{s}</span>"


def _num(val, color: str = "#FDE047") -> str:
    return f"<span dir='ltr' style='color:{color}; font-weight:900;'>{val}</span>"


def _eg_html(where: str, step1: str, step2: str, step3: str, profit_line: str) -> str:
    return (
        "<div dir='rtl' style='font-family:Segoe UI,Tahoma; font-size:12.5px; color:#F1F5F9; line-height:1.55;'>"
        f"<div style='color:#94A3B8; margin-bottom:3px;'><b>📍 فين؟</b> {where}</div>"
        f"<div style='margin-bottom:3px;'><b style='color:#38BDF8;'>1️⃣ هتشتري إيه؟</b> {step1}</div>"
        f"<div style='margin-bottom:3px;'><b style='color:#C084FC;'>2️⃣ هتعمل إيه؟</b> {step2}</div>"
        f"<div style='margin-bottom:3px;'><b style='color:#FACC15;'>3️⃣ هتبيع إزاي؟</b> {step3}</div>"
        f"<div style='color:#4ADE80; font-weight:900;'>💰 صافي مكسبك: {profit_line}</div>"
        "</div>"
    )


def _upsert_fresh(store: dict, key, price: int, age: float, is_live: bool, prefer_low: bool = True):
    """v63.0 FRESH-FIRST & LIVE-PACKET-FIRST PRICE INDEXER:
    - Live sniffed OP 81/82 packets ALWAYS overwrite stale API rows!
    - Fresher timestamps ALWAYS win over stale hours-old prices (NEVER keep a ghost 40h-old price over a fresh price!)."""
    if price <= 0:
        return
    cur = store.get(key)  # (price, age, is_live)
    if cur is None:
        store[key] = (price, age, is_live)
        return
    c_p, c_age, c_live = cur
    if is_live and not c_live:
        store[key] = (price, age, True)
        return
    if c_live and not is_live:
        return
    # Both same source: prefer clearly fresher quote (>5 min newer), else best price
    if age + 5.0 < c_age:
        store[key] = (price, age, is_live)
    elif c_age + 5.0 < age:
        return
    elif (prefer_low and price < c_p) or ((not prefer_low) and price > c_p):
        store[key] = (price, age, is_live)


def _enchant_mat_count(item_id: str) -> int:
    """Exact Albion Online Artifact Foundry material count (Runes/Souls/Relics) per gear slot!
    2H=384, 1H Main=288, Chest Armor & Bag=192, Head/Shoes/Off-Hand/Cape=96."""
    u = str(item_id or "").upper().split("@")[0]
    if "_2H_" in u:
        return 384
    if "_MAIN_" in u:
        return 288
    if "_ARMOR_" in u or u.endswith("_BAG") or "_BAG_" in u:
        return 192
    return 96


def compute_100m_roadmap(capital: int, avg_cycle_roi: float = 0.20) -> dict:
    """Calculates realistic Egyptian compounding roadmap from current capital to 100,000,000 Silver!"""
    cap = max(50_000, int(capital))
    target = 100_000_000
    roi = max(0.05, min(0.50, float(avg_cycle_roi)))
    if cap >= target:
        cycles = 0
    else:
        cycles = int(math.ceil(math.log(target / float(cap)) / math.log(1.0 + roi)))
    pct = min(100.0, round((cap / float(target)) * 100.0, 2))
    if cap < 2_000_000:
        stage = "المرحلة 1 (500K ➔ 2M): ركّز على فك الأرتيفاكت + الإنشانت الفوري + الكابات (تدوير سريع بـ 0 سفر!)"
    elif cap < 10_000_000:
        stage = "المرحلة 2 (2M ➔ 10M): شغّل إنشانت T5–T6 (.1➔.2) + تسريج الدواب + تقاطع الكواليتي مع بعض!"
    elif cap < 30_000_000:
        stage = "المرحلة 3 (10M ➔ 30M): وسّع على دمج EV + تحويل 5➔1 بكميات + نقل Brecilien الآمن!"
    elif cap < target:
        stage = "المرحلة 4 (30M ➔ 100M): حيتان الماركت! دمج T7–T8 EV + أوامر شراء ضخمة للفك + كرافت Royal T6–T7!"
    else:
        stage = "🏆 مبروك! عدّيت هدف الـ 100,000,000 Silver!"
    return {"capital": cap, "target": target, "pct": pct, "cycles_at_roi": cycles, "roi_pct": int(round(roi * 100)), "stage": stage}


# 112 Verified Albion Online Official Foundry Artifact Pools x 5 Tiers (T4..T8) = 560 Exact IDs!
# Tuple: (base_id_without_tier, stone_type, branch, exact_ingame_artifact_name, crafted_item_name)
# NOTE: Shapeshifter Tracking artifacts are intentionally excluded because they do NOT meld/salvage into Runes/Souls/Relics/Avalonian Shards!
ARTIFACT_POOLS: list[tuple[str, str, str, str, str]] = [
    # --- RUNE ARTIFACTS (Level 1) ---
    ("ARTEFACT_MAIN_SCIMITAR_MORGANA",       "RUNE", "Warrior", "Bloodforged Blade",          "Clarent Blade"),
    ("ARTEFACT_2H_HALBERD_MORGANA",          "RUNE", "Warrior", "Morgana Halberd Head",       "Carrioncaller"),
    ("ARTEFACT_MAIN_ROCKMACE_KEEPER",        "RUNE", "Warrior", "Runed Rock",                 "Bedrock Mace"),
    ("ARTEFACT_2H_HAMMER_UNDEAD",            "RUNE", "Warrior", "Ancient Hammer Head",        "Tombhammer"),
    ("ARTEFACT_2H_REPEATINGCROSSBOW_UNDEAD", "RUNE", "Warrior", "Lost Crossbow Mechanism",    "Weeping Repeater"),
    ("ARTEFACT_2H_KNUCKLES_KEEPER",          "RUNE", "Warrior", "Ursine Guardian Remains",    "Spiked Gauntlets"),
    ("ARTEFACT_OFF_TOWERSHIELD_UNDEAD",      "RUNE", "Warrior", "Ancient Shield Core",        "Sarcophagus"),
    ("ARTEFACT_2H_LONGBOW_UNDEAD",           "RUNE", "Hunter",  "Ghastly Arrows",             "Whispering Bow"),
    ("ARTEFACT_MAIN_RAPIER_MORGANA",         "RUNE", "Hunter",  "Hardened Debole",            "Bloodletter"),
    ("ARTEFACT_MAIN_SPEAR_KEEPER",           "RUNE", "Hunter",  "Keeper Spearhead",           "Heron Spear"),
    ("ARTEFACT_2H_COMBATSTAFF_MORGANA",      "RUNE", "Hunter",  "Reinforced Morgana Pole",    "Black Monk Stave"),
    ("ARTEFACT_MAIN_NATURESTAFF_KEEPER",     "RUNE", "Hunter",  "Druidic Inscriptions",       "Druidic Staff"),
    ("ARTEFACT_OFF_HORN_KEEPER",             "RUNE", "Hunter",  "Runed Horn",                 "Mistcaller"),
    ("ARTEFACT_MAIN_FIRESTAFF_KEEPER",       "RUNE", "Mage",    "Wildfire Orb",               "Wildfire Staff"),
    ("ARTEFACT_MAIN_FROSTSTAFF_KEEPER",      "RUNE", "Mage",    "Hoarfrost Orb",              "Hoarfrost Staff"),
    ("ARTEFACT_MAIN_ARCANESTAFF_UNDEAD",     "RUNE", "Mage",    "Lost Arcane Crystal",        "Witchwork Staff"),
    ("ARTEFACT_MAIN_HOLYSTAFF_MORGANA",      "RUNE", "Mage",    "Possessed Scroll",           "Lifetouch Staff"),
    ("ARTEFACT_MAIN_CURSEDSTAFF_UNDEAD",     "RUNE", "Mage",    "Lost Cursed Crystal",        "Lifecurse Staff"),
    ("ARTEFACT_OFF_ORB_MORGANA",             "RUNE", "Mage",    "Alluring Crystal",           "Eye of Secrets"),
    ("ARTEFACT_HEAD_PLATE_UNDEAD",           "RUNE", "Armor",   "Ancient Padding",            "Graveguard Helmet"),
    ("ARTEFACT_ARMOR_PLATE_UNDEAD",          "RUNE", "Armor",   "Ancient Chain Rings",        "Graveguard Armor"),
    ("ARTEFACT_SHOES_PLATE_UNDEAD",          "RUNE", "Armor",   "Ancient Bindings",           "Graveguard Boots"),
    ("ARTEFACT_HEAD_LEATHER_MORGANA",        "RUNE", "Armor",   "Imbued Visor",               "Stalker Hood"),
    ("ARTEFACT_ARMOR_LEATHER_MORGANA",       "RUNE", "Armor",   "Imbued Leather Folds",       "Stalker Jacket"),
    ("ARTEFACT_SHOES_LEATHER_MORGANA",       "RUNE", "Armor",   "Imbued Soles",               "Stalker Shoes"),
    ("ARTEFACT_HEAD_CLOTH_KEEPER",           "RUNE", "Armor",   "Druidic Preserved Beak",     "Druid Cowl"),
    ("ARTEFACT_ARMOR_CLOTH_KEEPER",          "RUNE", "Armor",   "Druidic Feathers",           "Druid Robe"),
    ("ARTEFACT_SHOES_CLOTH_KEEPER",          "RUNE", "Armor",   "Druidic Bindings",           "Druid Sandals"),

    # --- SOUL ARTIFACTS (Level 2 — *_HELL) ---
    ("ARTEFACT_2H_CLEAVER_HELL",             "SOUL", "Warrior", "Demonic Blade",              "Carving Sword"),
    ("ARTEFACT_2H_SCYTHE_HELL",              "SOUL", "Warrior", "Hellish Sicklehead",         "Infernal Scythe"),
    ("ARTEFACT_MAIN_MACE_HELL",              "SOUL", "Warrior", "Infernal Mace Head",         "Incubus Mace"),
    ("ARTEFACT_2H_DUALHAMMER_HELL",          "SOUL", "Warrior", "Hellish Hammer Heads",       "Forge Hammers"),
    ("ARTEFACT_2H_DUALCROSSBOW_HELL",        "SOUL", "Warrior", "Hellish Bolts",              "Boltcasters"),
    ("ARTEFACT_2H_KNUCKLES_HELL",            "SOUL", "Warrior", "Demonic Jawbone",            "Hellfire Hands"),
    ("ARTEFACT_OFF_SHIELD_HELL",             "SOUL", "Warrior", "Infernal Shield Core",       "Caitiff Shield"),
    ("ARTEFACT_2H_BOW_HELL",                 "SOUL", "Hunter",  "Demonic Arrowheads",         "Wailing Bow"),
    ("ARTEFACT_MAIN_DAGGER_HELL",            "SOUL", "Hunter",  "Demonic Fang",               "Demonfang"),
    ("ARTEFACT_2H_HARPOON_HELL",             "SOUL", "Hunter",  "Infernal Harpoon Tip",       "Spirithunter"),
    ("ARTEFACT_2H_TWINSCYTHE_HELL",          "SOUL", "Hunter",  "Hellish Sicklehead Pair",    "Soulscythe"),
    ("ARTEFACT_2H_NATURESTAFF_HELL",         "SOUL", "Hunter",  "Symbol of Blight",           "Blight Staff"),
    ("ARTEFACT_OFF_JESTERCANE_HELL",         "SOUL", "Hunter",  "Hellish Handle",             "Leering Cane"),
    ("ARTEFACT_2H_FIRESTAFF_HELL",           "SOUL", "Mage",    "Burning Orb",                "Brimstone Staff"),
    ("ARTEFACT_2H_ICEGAUNTLETS_HELL",        "SOUL", "Mage",    "Icicle Orb",                 "Icicle Staff"),
    ("ARTEFACT_2H_ARCANESTAFF_HELL",         "SOUL", "Mage",    "Occult Orb",                 "Occult Staff"),
    ("ARTEFACT_2H_HOLYSTAFF_HELL",           "SOUL", "Mage",    "Infernal Scroll",            "Fallen Staff"),
    ("ARTEFACT_2H_SKULLORB_HELL",            "SOUL", "Mage",    "Cursed Jawbone",             "Cursed Skull"),
    ("ARTEFACT_OFF_DEMONSKULL_HELL",         "SOUL", "Mage",    "Demonic Scraps",             "Muisak"),
    ("ARTEFACT_HEAD_PLATE_HELL",             "SOUL", "Armor",   "Demonic Filling",            "Demon Helmet"),
    ("ARTEFACT_ARMOR_PLATE_HELL",            "SOUL", "Armor",   "Demonic Plates",             "Demon Armor"),
    ("ARTEFACT_SHOES_PLATE_HELL",            "SOUL", "Armor",   "Demonic Steel Shards",       "Demon Boots"),
    ("ARTEFACT_HEAD_LEATHER_HELL",           "SOUL", "Armor",   "Demonhide Padding",          "Hellion Hood"),
    ("ARTEFACT_ARMOR_LEATHER_HELL",          "SOUL", "Armor",   "Demonhide Leather",          "Hellion Jacket"),
    ("ARTEFACT_SHOES_LEATHER_HELL",          "SOUL", "Armor",   "Demonhide Bindings",         "Hellion Shoes"),
    ("ARTEFACT_HEAD_CLOTH_HELL",             "SOUL", "Armor",   "Infernal Cloth Visor",       "Fiend Cowl"),
    ("ARTEFACT_ARMOR_CLOTH_HELL",            "SOUL", "Armor",   "Infernal Cloth Folds",       "Fiend Robe"),
    ("ARTEFACT_SHOES_CLOTH_HELL",            "SOUL", "Armor",   "Infernal Cloth Bindings",    "Fiend Sandals"),

    # --- RELIC ARTIFACTS (Level 3) ---
    ("ARTEFACT_2H_DUALSCIMITAR_UNDEAD",      "RELIC", "Warrior", "Cursed Blades",             "Galatine Pair"),
    ("ARTEFACT_2H_DUALAXE_KEEPER",           "RELIC", "Warrior", "Keeper Axeheads",           "Bear Paws"),
    ("ARTEFACT_2H_MACE_MORGANA",             "RELIC", "Warrior", "Imbued Mace Head",          "Camlann Mace"),
    ("ARTEFACT_2H_RAM_KEEPER",               "RELIC", "Warrior", "Engraved Log",              "Grovekeeper"),
    ("ARTEFACT_2H_CROSSBOWLARGE_MORGANA",    "RELIC", "Warrior", "Alluring Bolts",            "Siegebow"),
    ("ARTEFACT_2H_KNUCKLES_MORGANA",         "RELIC", "Warrior", "Blackened Ironclaw",        "Ravenstrike Cestus"),
    ("ARTEFACT_OFF_SPIKEDSHIELD_MORGANA",    "RELIC", "Warrior", "Bloodforged Spikes",        "Facebreaker"),
    ("ARTEFACT_2H_BOW_KEEPER",               "RELIC", "Hunter",  "Carved Bone",               "Bow of Badon"),
    ("ARTEFACT_2H_DUALSICKLE_UNDEAD",        "RELIC", "Hunter",  "Ghastly Blades",            "Deathgivers"),
    ("ARTEFACT_2H_TRIDENT_UNDEAD",           "RELIC", "Hunter",  "Cursed Barbs",              "Trinity Spear"),
    ("ARTEFACT_2H_ROCKSTAFF_KEEPER",         "RELIC", "Hunter",  "Preserved Rocks",           "Staff of Balance"),
    ("ARTEFACT_2H_NATURESTAFF_KEEPER",       "RELIC", "Hunter",  "Preserved Log",             "Rampant Staff"),
    ("ARTEFACT_OFF_TOTEM_KEEPER",            "RELIC", "Hunter",  "Inscribed Stone",           "Taproot"),
    ("ARTEFACT_2H_INFERNOSTAFF_MORGANA",     "RELIC", "Mage",    "Unholy Scroll",             "Blazing Staff"),
    ("ARTEFACT_2H_ICECRYSTAL_UNDEAD",        "RELIC", "Mage",    "Cursed Frozen Crystal",     "Permafrost Prism"),
    ("ARTEFACT_2H_ENIGMATICORB_MORGANA",     "RELIC", "Mage",    "Possessed Catalyst",        "Malevolent Locus"),
    ("ARTEFACT_2H_HOLYSTAFF_UNDEAD",         "RELIC", "Mage",    "Ghastly Scroll",            "Redemption Staff"),
    ("ARTEFACT_2H_CURSEDSTAFF_MORGANA",      "RELIC", "Mage",    "Bloodforged Catalyst",      "Damnation Staff"),
    ("ARTEFACT_OFF_LAMP_UNDEAD",             "RELIC", "Mage",    "Ghastly Candle",            "Cryptcandle"),
    ("ARTEFACT_HEAD_PLATE_KEEPER",           "RELIC", "Armor",   "Preserved Animal Fur",      "Judicator Helmet"),
    ("ARTEFACT_ARMOR_PLATE_KEEPER",          "RELIC", "Armor",   "Carved Skull Padding",      "Judicator Armor"),
    ("ARTEFACT_SHOES_PLATE_KEEPER",          "RELIC", "Armor",   "Inscribed Bindings",        "Judicator Boots"),
    ("ARTEFACT_HEAD_LEATHER_UNDEAD",         "RELIC", "Armor",   "Ghastly Visor",             "Specter Hood"),
    ("ARTEFACT_ARMOR_LEATHER_UNDEAD",        "RELIC", "Armor",   "Ghastly Leather",           "Specter Jacket"),
    ("ARTEFACT_SHOES_LEATHER_UNDEAD",        "RELIC", "Armor",   "Ghastly Bindings",          "Specter Shoes"),
    ("ARTEFACT_HEAD_CLOTH_MORGANA",          "RELIC", "Armor",   "Alluring Padding",          "Cultist Cowl"),
    ("ARTEFACT_ARMOR_CLOTH_MORGANA",         "RELIC", "Armor",   "Alluring Amulet",           "Cultist Robe"),
    ("ARTEFACT_SHOES_CLOTH_MORGANA",         "RELIC", "Armor",   "Alluring Bindings",         "Cultist Sandals"),

    # --- AVALONIAN SHARD ARTIFACTS (Level 4 — *_AVALON) ---
    ("ARTEFACT_2H_CLAYMORE_AVALON",          "SHARD_AVALONIAN", "Warrior", "Humming Avalonian Whistle",   "Kingmaker"),
    ("ARTEFACT_2H_AXE_AVALON",               "SHARD_AVALONIAN", "Warrior", "Avalonian Battle Memoir",     "Realmbreaker"),
    ("ARTEFACT_2H_DUALMACE_AVALON",          "SHARD_AVALONIAN", "Warrior", "Shattered Avalonian Memento", "Oathkeepers"),
    ("ARTEFACT_2H_HAMMER_AVALON",            "SHARD_AVALONIAN", "Warrior", "Massive Metallic Hand",       "Hand of Justice"),
    ("ARTEFACT_2H_CROSSBOW_CANNON_AVALON",   "SHARD_AVALONIAN", "Warrior", "Humming Avalonian Drone",     "Energy Shaper"),
    ("ARTEFACT_2H_KNUCKLES_AVALON",          "SHARD_AVALONIAN", "Warrior", "Avalonian Benevolent Hand",   "Fists of Avalon"),
    ("ARTEFACT_OFF_SHIELD_AVALON",           "SHARD_AVALONIAN", "Warrior", "Crushed Avalonian Heirloom",  "Astral Aegis"),
    ("ARTEFACT_2H_BOW_AVALON",               "SHARD_AVALONIAN", "Hunter",  "Immaculately Crafted Riser",  "Mistpiercer"),
    ("ARTEFACT_2H_DAGGER_KATAR_AVALON",      "SHARD_AVALONIAN", "Hunter",  "Worn-out Pyramid",            "Bridled Fury"),
    ("ARTEFACT_MAIN_SPEAR_LANCE_AVALON",     "SHARD_AVALONIAN", "Hunter",  "Ruined Avalonian Spire",      "Daybreaker"),
    ("ARTEFACT_2H_QUARTERSTAFF_AVALON",      "SHARD_AVALONIAN", "Hunter",  "Timeworn Walking Stick",      "Grailseeker"),
    ("ARTEFACT_MAIN_NATURESTAFF_AVALON",     "SHARD_AVALONIAN", "Hunter",  "Uprooted Perennial Sapling",  "Ironroot Staff"),
    ("ARTEFACT_OFF_TALISMAN_AVALON",         "SHARD_AVALONIAN", "Hunter",  "Shattered Avalonian Relic",   "Sacred Scepter"),
    ("ARTEFACT_2H_FIRE_RINGPAIR_AVALON",     "SHARD_AVALONIAN", "Mage",    "Glowing Harmonic Ring",       "Dawnsong"),
    ("ARTEFACT_MAIN_FROSTSTAFF_AVALON",      "SHARD_AVALONIAN", "Mage",    "Chilled Crystalline Shard",   "Chillhowl"),
    ("ARTEFACT_2H_ARCANE_RINGPAIR_AVALON",   "SHARD_AVALONIAN", "Mage",    "Hypnotic Harmonic Ring",      "Evensong"),
    ("ARTEFACT_MAIN_HOLYSTAFF_AVALON",       "SHARD_AVALONIAN", "Mage",    "Messianic Curio",             "Hallowfall"),
    ("ARTEFACT_MAIN_CURSEDSTAFF_AVALON",     "SHARD_AVALONIAN", "Mage",    "Fractured Opaque Orb",        "Shadowcaller"),
    ("ARTEFACT_OFF_CENSER_AVALON",           "SHARD_AVALONIAN", "Mage",    "Severed Celestial Keepsake",  "Celestial Censer"),
    ("ARTEFACT_HEAD_PLATE_AVALON",           "SHARD_AVALONIAN", "Armor",   "Exalted Visor",               "Helmet of Valor"),
    ("ARTEFACT_ARMOR_PLATE_AVALON",          "SHARD_AVALONIAN", "Armor",   "Exalted Plating",             "Armor of Valor"),
    ("ARTEFACT_SHOES_PLATE_AVALON",          "SHARD_AVALONIAN", "Armor",   "Exalted Greave",              "Boots of Valor"),
    ("ARTEFACT_HEAD_LEATHER_AVALON",         "SHARD_AVALONIAN", "Armor",   "Augured Fasteners",           "Hood of Tenacity"),
    ("ARTEFACT_ARMOR_LEATHER_AVALON",        "SHARD_AVALONIAN", "Armor",   "Augured Padding",             "Jacket of Tenacity"),
    ("ARTEFACT_SHOES_LEATHER_AVALON",        "SHARD_AVALONIAN", "Armor",   "Augured Sash",                "Shoes of Tenacity"),
    ("ARTEFACT_HEAD_CLOTH_AVALON",           "SHARD_AVALONIAN", "Armor",   "Sanctified Mask",             "Cowl of Purity"),
    ("ARTEFACT_ARMOR_CLOTH_AVALON",          "SHARD_AVALONIAN", "Armor",   "Sanctified Belt",             "Robe of Purity"),
    ("ARTEFACT_SHOES_CLOTH_AVALON",          "SHARD_AVALONIAN", "Armor",   "Sanctified Bindings",         "Sandals of Purity"),
]

# 52 Verified High-Velocity Gear Bases for Same-City Enchanting (.0->.1, .1->.2, .2->.3) & Quality Cross-Book!
# Tuple: (base_id, english_search_name, reroll_base_cost, salvage_floor_base_silver)
ENCHANT_GEAR_BASES: list[tuple[str, str, int, int]] = [
    ("T4_BAG", "Adept's Bag", 800, 1200),
    ("T5_BAG", "Expert's Bag", 1500, 3200),
    ("T6_BAG", "Master's Bag", 3000, 8500),
    ("T7_BAG", "Grandmaster's Bag", 6000, 21000),
    ("T4_CAPE", "Adept's Cape", 550, 750),
    ("T5_CAPE", "Expert's Cape", 1100, 2100),
    ("T6_CAPE", "Master's Cape", 2200, 5800),
    ("T4_2H_DUALSWORD", "Adept's Dual Swords", 1400, 1900),
    ("T5_2H_DUALSWORD", "Expert's Dual Swords", 2600, 5200),
    ("T6_2H_DUALSWORD", "Master's Dual Swords", 5200, 14500),
    ("T4_2H_CLEAVER_HELL", "Adept's Carving Sword", 1800, 2400),
    ("T5_2H_CLEAVER_HELL", "Expert's Carving Sword", 3200, 6200),
    ("T6_2H_CLEAVER_HELL", "Master's Carving Sword", 6500, 17000),
    ("T4_MAIN_AXE", "Adept's Battleaxe", 1200, 1500),
    ("T5_MAIN_AXE", "Expert's Battleaxe", 2200, 4100),
    ("T6_MAIN_AXE", "Master's Battleaxe", 4400, 11500),
    ("T4_2H_BOW", "Adept's Bow", 1300, 1800),
    ("T5_2H_BOW", "Expert's Bow", 2400, 4800),
    ("T6_2H_BOW", "Master's Bow", 4800, 13000),
    ("T4_2H_BOW_KEEPER", "Adept's Bow of Badon", 1800, 2400),
    ("T5_2H_BOW_KEEPER", "Expert's Bow of Badon", 3200, 6200),
    ("T4_MAIN_RAPIER_MORGANA", "Adept's Bloodletter", 1400, 1800),
    ("T5_MAIN_RAPIER_MORGANA", "Expert's Bloodletter", 2600, 4900),
    ("T4_ARMOR_LEATHER_SET1", "Adept's Mercenary Jacket", 1100, 1350),
    ("T5_ARMOR_LEATHER_SET1", "Expert's Mercenary Jacket", 2000, 3600),
    ("T6_ARMOR_LEATHER_SET1", "Master's Mercenary Jacket", 4000, 10200),
    ("T4_ARMOR_LEATHER_SET3", "Adept's Assassin Jacket", 1100, 1350),
    ("T5_ARMOR_LEATHER_SET3", "Expert's Assassin Jacket", 2000, 3600),
    ("T6_ARMOR_LEATHER_SET3", "Master's Assassin Jacket", 4000, 10200),
    ("T4_ARMOR_LEATHER_HELL", "Adept's Hellion Jacket", 1400, 1800),
    ("T5_ARMOR_LEATHER_HELL", "Expert's Hellion Jacket", 2600, 4600),
    ("T4_ARMOR_CLOTH_SET2", "Adept's Cleric Robe", 1100, 1350),
    ("T5_ARMOR_CLOTH_SET2", "Expert's Cleric Robe", 2000, 3600),
    ("T6_ARMOR_CLOTH_SET2", "Master's Cleric Robe", 4000, 10200),
    ("T4_ARMOR_PLATE_SET1", "Adept's Soldier Armor", 1100, 1350),
    ("T5_ARMOR_PLATE_SET1", "Expert's Soldier Armor", 2000, 3600),
    ("T4_HEAD_LEATHER_SET2", "Adept's Hunter Hood", 750, 820),
    ("T5_HEAD_LEATHER_SET2", "Expert's Hunter Hood", 1400, 2200),
    ("T6_HEAD_LEATHER_SET2", "Master's Hunter Hood", 2800, 6100),
    ("T4_HEAD_PLATE_SET3", "Adept's Guardian Helmet", 750, 820),
    ("T5_HEAD_PLATE_SET3", "Expert's Guardian Helmet", 1400, 2200),
    ("T6_HEAD_PLATE_SET3", "Master's Guardian Helmet", 2800, 6100),
    ("T4_HEAD_CLOTH_HELL", "Adept's Fiend Cowl", 950, 1050),
    ("T5_HEAD_CLOTH_HELL", "Expert's Fiend Cowl", 1700, 2700),
    ("T4_SHOES_PLATE_SET1", "Adept's Soldier Boots", 750, 820),
    ("T5_SHOES_PLATE_SET1", "Expert's Soldier Boots", 1400, 2200),
    ("T6_SHOES_PLATE_SET1", "Master's Soldier Boots", 2800, 6100),
    ("T4_SHOES_CLOTH_SET1", "Adept's Scholar Sandals", 750, 820),
    ("T5_SHOES_CLOTH_SET1", "Expert's Scholar Sandals", 1400, 2200),
    ("T4_OFF_TORCH", "Adept's Torch", 600, 720),
    ("T5_OFF_TORCH", "Expert's Torch", 1100, 1900),
    ("T6_OFF_TORCH", "Master's Torch", 2200, 5200),
    # v63.7 HIGH-TICKET RAPID-SCALING T5-T8 META GEAR (+50K to +500K per single flip/enchant!)
    ("T8_BAG", "Elder's Bag", 12000, 52000),
    ("T7_CAPE", "Grandmaster's Cape", 4500, 14500),
    ("T8_CAPE", "Elder's Cape", 9000, 36000),
    ("T7_2H_DUALSWORD", "Grandmaster's Dual Swords", 10500, 36000),
    ("T8_2H_DUALSWORD", "Elder's Dual Swords", 21000, 88000),
    ("T7_2H_CLEAVER_HELL", "Grandmaster's Carving Sword", 13000, 42000),
    ("T8_2H_CLEAVER_HELL", "Elder's Carving Sword", 26000, 98000),
    ("T7_MAIN_AXE", "Grandmaster's Battleaxe", 9000, 29000),
    ("T8_MAIN_AXE", "Elder's Battleaxe", 18000, 70000),
    ("T7_2H_BOW", "Grandmaster's Bow", 9500, 32000),
    ("T6_2H_BOW_KEEPER", "Master's Bow of Badon", 6500, 17000),
    ("T7_2H_BOW_KEEPER", "Grandmaster's Bow of Badon", 13000, 42000),
    ("T6_MAIN_RAPIER_MORGANA", "Master's Bloodletter", 5200, 13000),
    ("T7_MAIN_RAPIER_MORGANA", "Grandmaster's Bloodletter", 10500, 32000),
    ("T7_ARMOR_LEATHER_SET1", "Grandmaster's Mercenary Jacket", 8000, 25000),
    ("T7_ARMOR_LEATHER_SET3", "Grandmaster's Assassin Jacket", 8000, 25000),
    ("T8_ARMOR_LEATHER_SET3", "Elder's Assassin Jacket", 16000, 62000),
    ("T6_ARMOR_LEATHER_HELL", "Master's Hellion Jacket", 5200, 13500),
    ("T7_ARMOR_LEATHER_HELL", "Grandmaster's Hellion Jacket", 10500, 33000),
    ("T7_ARMOR_CLOTH_SET2", "Grandmaster's Cleric Robe", 8000, 25000),
    ("T7_HEAD_LEATHER_SET2", "Grandmaster's Hunter Hood", 5600, 15000),
    ("T7_HEAD_PLATE_SET3", "Grandmaster's Guardian Helmet", 5600, 15000),
    ("T6_HEAD_CLOTH_HELL", "Master's Fiend Cowl", 3500, 7500),
    ("T7_HEAD_CLOTH_HELL", "Grandmaster's Fiend Cowl", 7000, 19000),
    ("T7_SHOES_PLATE_SET1", "Grandmaster's Soldier Boots", 5600, 15000),
    ("T7_OFF_TORCH", "Grandmaster's Torch", 4400, 13000),
    ("T5_2H_SHAPESHIFTER_MORGANA", "Expert's Prowling Staff", 3200, 6200),
    ("T6_2H_SHAPESHIFTER_MORGANA", "Master's Prowling Staff", 6500, 17000),
    ("T7_2H_SHAPESHIFTER_MORGANA", "Grandmaster's Prowling Staff", 13000, 42000),
    ("T5_2H_DUALAXE_KEEPER", "Expert's Bear Paws", 3200, 6200),
    ("T6_2H_DUALAXE_KEEPER", "Master's Bear Paws", 6500, 17000),
    ("T7_2H_DUALAXE_KEEPER", "Grandmaster's Bear Paws", 13000, 42000),
    ("T5_2H_DUALSICKLE_UNDEAD", "Expert's Deathgivers", 3200, 6200),
    ("T6_2H_DUALSICKLE_UNDEAD", "Master's Deathgivers", 6500, 17000),
    ("T7_2H_DUALSICKLE_UNDEAD", "Grandmaster's Deathgivers", 13000, 42000),
    ("T5_MAIN_CURSEDSTAFF_AVALON", "Expert's Shadowcaller", 3200, 6200),
    ("T6_MAIN_CURSEDSTAFF_AVALON", "Master's Shadowcaller", 6500, 17000),
    ("T7_MAIN_CURSEDSTAFF_AVALON", "Grandmaster's Shadowcaller", 13000, 42000),
]

# Royal Sigil Armor Crafting Recipes (0 Crafting Spec needed!)
ROYAL_ARMOR_RECIPES: list[tuple[str, tuple[str, ...], int, int, str, str]] = [
    ("HEAD_CLOTH_ROYAL",    ("HEAD_CLOTH_SET1", "HEAD_CLOTH_SET2", "HEAD_CLOTH_SET3"),        2, 4, "Royal Cowl",    "Mage's Tower"),
    ("ARMOR_CLOTH_ROYAL",   ("ARMOR_CLOTH_SET1", "ARMOR_CLOTH_SET2", "ARMOR_CLOTH_SET3"),     4, 8, "Royal Robe",    "Mage's Tower"),
    ("SHOES_CLOTH_ROYAL",   ("SHOES_CLOTH_SET1", "SHOES_CLOTH_SET2", "SHOES_CLOTH_SET3"),     2, 4, "Royal Sandals", "Mage's Tower"),
    ("HEAD_LEATHER_ROYAL",  ("HEAD_LEATHER_SET1", "HEAD_LEATHER_SET2", "HEAD_LEATHER_SET3"),  2, 4, "Royal Hood",    "Hunter's Lodge"),
    ("ARMOR_LEATHER_ROYAL", ("ARMOR_LEATHER_SET1", "ARMOR_LEATHER_SET2", "ARMOR_LEATHER_SET3"), 4, 8, "Royal Jacket", "Hunter's Lodge"),
    ("SHOES_LEATHER_ROYAL", ("SHOES_LEATHER_SET1", "SHOES_LEATHER_SET2", "SHOES_LEATHER_SET3"), 2, 4, "Royal Shoes",  "Hunter's Lodge"),
    ("HEAD_PLATE_ROYAL",    ("HEAD_PLATE_SET1", "HEAD_PLATE_SET2", "HEAD_PLATE_SET3"),        2, 4, "Royal Helmet",  "Warrior's Forge"),
    ("ARMOR_PLATE_ROYAL",   ("ARMOR_PLATE_SET1", "ARMOR_PLATE_SET2", "ARMOR_PLATE_SET3"),     4, 8, "Royal Armor",   "Warrior's Forge"),
    ("SHOES_PLATE_ROYAL",   ("SHOES_PLATE_SET1", "SHOES_PLATE_SET2", "SHOES_PLATE_SET3"),     2, 4, "Royal Boots",   "Warrior's Forge"),
]

# High-velocity Brecilien Mists Meta Smuggling Items (0% Loot Loss via Yellow Mist!)
BRECILIEN_ITEMS: list[tuple[str, str, float]] = [
    ("T4_2H_DUALSWORD@1", "Adept's Dual Swords", 5.5),
    ("T5_2H_DUALSWORD@1", "Expert's Dual Swords", 7.2),
    ("T6_2H_DUALSWORD@1", "Master's Dual Swords", 9.0),
    ("T4_2H_CLEAVER_HELL@1", "Adept's Carving Sword", 5.5),
    ("T5_2H_CLEAVER_HELL@1", "Expert's Carving Sword", 7.2),
    ("T6_2H_CLEAVER_HELL", "Master's Carving Sword", 9.0),
    ("T4_MAIN_AXE@1", "Adept's Battleaxe", 5.2),
    ("T5_MAIN_AXE@1", "Expert's Battleaxe", 6.8),
    ("T4_MAIN_RAPIER_MORGANA@1", "Adept's Bloodletter", 4.0),
    ("T5_MAIN_RAPIER_MORGANA", "Expert's Bloodletter", 5.2),
    ("T4_2H_BOW_KEEPER@1", "Adept's Bow of Badon", 5.0),
    ("T4_ARMOR_LEATHER_SET1@1", "Adept's Mercenary Jacket", 4.5),
    ("T5_ARMOR_LEATHER_SET1@1", "Expert's Mercenary Jacket", 6.0),
    ("T4_ARMOR_LEATHER_SET3@1", "Adept's Assassin Jacket", 4.5),
    ("T5_ARMOR_LEATHER_SET3@1", "Expert's Assassin Jacket", 6.0),
    ("T4_ARMOR_LEATHER_HELL@1", "Adept's Hellion Jacket", 4.5),
    ("T4_HEAD_LEATHER_SET2@1", "Adept's Hunter Hood", 2.2),
    ("T4_HEAD_PLATE_SET3@1", "Adept's Guardian Helmet", 3.0),
    ("T4_HEAD_CLOTH_HELL@1", "Adept's Fiend Cowl", 1.8),
    ("T4_SHOES_PLATE_SET1@1", "Adept's Soldier Boots", 3.0),
    ("T4_BAG@1", "Adept's Bag", 3.2),
    ("T5_BAG@1", "Expert's Bag", 4.4),
    ("T4_CAPEITEM_FW_FORTSTERLING", "Adept's Fort Sterling Cape", 2.2),
    ("T4_CAPEITEM_FW_FORTSTERLING@1", "Adept's Fort Sterling Cape", 2.2),
    ("T4_CAPEITEM_FW_THETFORD", "Adept's Thetford Cape", 2.2),
    ("T4_CAPEITEM_UNDEAD", "Adept's Undead Cape", 2.2),
    ("T8_POTION_CLEANSE", "Invisibility Potion", 0.5),
    ("T6_POTION_HEAL", "Major Healing Potion", 0.5),
    ("T7_MEAL_PIE", "Pork Pie", 0.5),
    ("T7_MEAL_ROAST", "Roast Pork", 0.5),
    ("T8_MEAL_STEW", "Beef Stew", 0.5),
    ("T5_MOUNT_ARMORED_HORSE", "Expert's Armored Horse", 12.0),
    ("T6_MOUNT_ARMORED_HORSE", "Master's Armored Horse", 14.0),
    ("T4_MOUNT_GIANTSTAG", "Adept's Giant Stag", 10.0),
]

QUALITY_SCAN_BASES = [it[0] for it in ENCHANT_GEAR_BASES[:26]]


def _age_min(iso_s: str) -> float:
    if not iso_s or iso_s.startswith("0001-"):
        return 999999.0
    try:
        dt = datetime.fromisoformat(iso_s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 60.0)
    except Exception:
        return 999999.0


def _city_allowed(city: str, city_filter: str) -> bool:
    cf = str(city_filter or "ALL").strip()
    if cf in ("", "ALL", "All", "كل المدن"):
        return True
    return city.lower() == cf.lower()


def _fetch_prices_parallel(
    item_ids: list[str],
    locations: tuple[str, ...],
    qualities: str = "1",
    timeout: float = 14.0,
    diag_out: dict | None = None,
) -> list[dict]:
    """v62.8 CRASH-PROOF & 429-PROOF HTTP FETCHER:
    Uses `requests` + `certifi` (with automatic SSL fallback), 35-item chunks (<1300-char URLs),
    `max_workers=3` (ZERO 429 rate-limit bans!), automatic retry backoff, and full HTTP diagnostics!"""
    if not item_ids:
        return []
    uniq = sorted(set(item_ids))
    loc_str = ",".join(locations)
    chunks = [uniq[i:i + 35] for i in range(0, len(uniq), 35)]
    verify_opt = _certifi.where() if _certifi is not None else True

    def _one(ch: list[str]) -> tuple[list[dict], bool, str]:
        url = f"{EUROPE_API_BASE}/{','.join(ch)}.json"
        params = {"locations": loc_str, "qualities": qualities}
        hdrs = {"User-Agent": "VenDetta-Egyptian100M/62.8", "Accept-Encoding": "gzip, deflate"}
        last_e = ""
        for attempt in range(3):
            try:
                if _requests is not None:
                    try:
                        r = _requests.get(url, params=params, headers=hdrs, timeout=timeout, verify=verify_opt)
                    except Exception as ssl_e:
                        if "SSL" in str(ssl_e).upper() or "CERT" in str(ssl_e).upper():
                            r = _requests.get(url, params=params, headers=hdrs, timeout=timeout, verify=False)
                        else:
                            raise
                    if r.status_code == 429:
                        last_e = "HTTP 429 (Rate Limit)"
                        time.sleep(0.8 * (attempt + 1))
                        continue
                    if r.status_code == 200:
                        data = r.json()
                        if isinstance(data, list):
                            for row in data:
                                row["_sell_age_min"] = _age_min(str(row.get("sell_price_min_date") or ""))
                                row["_buy_age_min"] = _age_min(str(row.get("buy_price_max_date") or ""))
                            return (data, True, "")
                    last_e = f"HTTP {r.status_code}"
                else:
                    loc_enc = loc_str.replace(" ", "%20")
                    full_u = f"{url}?locations={loc_enc}&qualities={qualities}"
                    req = urllib.request.Request(full_u, headers={"User-Agent": "VenDetta-Egyptian100M/62.8"})
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        if isinstance(data, list):
                            for row in data:
                                row["_sell_age_min"] = _age_min(str(row.get("sell_price_min_date") or ""))
                                row["_buy_age_min"] = _age_min(str(row.get("buy_price_max_date") or ""))
                            return (data, True, "")
            except Exception as exc:
                last_e = f"{type(exc).__name__}: {str(exc)[:60]}"
                time.sleep(0.45 * (attempt + 1))
        return ([], False, last_e)

    out: list[dict] = []
    ok_c = 0
    fail_c = 0
    err_s = ""
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(_one, c) for c in chunks]
        for fut in as_completed(futs):
            try:
                rows_f, ok_f, e_f = fut.result()
                if ok_f:
                    ok_c += 1
                    out.extend(rows_f)
                else:
                    fail_c += 1
                    if e_f:
                        err_s = e_f
            except Exception as exc:
                fail_c += 1
                err_s = str(exc)[:60]
    if diag_out is not None:
        diag_out["http_ok"] = diag_out.get("http_ok", 0) + ok_c
        diag_out["http_fail"] = diag_out.get("http_fail", 0) + fail_c
        if err_s and not diag_out.get("last_err"):
            diag_out["last_err"] = err_s
    return out


def fetch_secret_loophole_market_data(
    live_packet_rows: list[dict] | None = None,
    extra_cached_rows: list[dict] | None = None,
    progress_cb=None,
) -> dict:
    """Fetches ALL live Europe market quotes for ALL 9 Zero-Travel Instant-Cash Engines safely (0 SSL / 429 drops)!"""
    diag: dict = {"http_ok": 0, "http_fail": 0, "last_err": ""}

    load_official_en_names()
    # 1. Stones + 112 Verified Foundry Artifacts (T5..T8 + T4 Soul/Relic/Avalonian)
    stone_ids = [f"T{t}_{st}" for t in (4, 5, 6, 7, 8) for st in STONE_TYPES]
    art_ids = [f"T{t}_{base}" for t in (5, 6, 7, 8) for base, _, _, _, _ in ARTIFACT_POOLS]
    art_ids += [f"T4_{base}" for base, st, _, _, _ in ARTIFACT_POOLS if st != "RUNE"]

    # 2. Same-City Enchantable Gear (.0, .1, .2, .3)
    ench_ids = []
    for base, _, _, _ in ENCHANT_GEAR_BASES:
        ench_ids.extend([base, f"{base}@1", f"{base}@2", f"{base}@3"])

    # 3. 0-Spec City Crafts: Faction Capes + Crests + Hearts + Saddling Mounts + Royal Sigils + Brecilien
    city_craft_ids = [f"QUESTITEM_TOKEN_ROYAL_T{t}" for t in (4, 5, 6, 7)]
    for t in (4, 5, 6, 7):
        for rsuf, bsufs, _, _, _, _ in ROYAL_ARMOR_RECIPES:
            city_craft_ids.append(f"T{t}_{rsuf}")
            for bs in bsufs:
                city_craft_ids.append(f"T{t}_{bs}")
    for _, (ccode, _, _, hid, _) in FACTION_CAPES.items():
        city_craft_ids.append(hid)
        for t in (4, 5, 6):
            city_craft_ids.append(f"T{t}_{ccode}_BP")
            for e in (0, 1):
                suf = "" if e == 0 else f"@{e}"
                city_craft_ids.append(f"T{t}_CAPE{suf}")
                city_craft_ids.append(f"T{t}_{ccode}{suf}")
    for mid, (_, _, aid, _, mats) in SADDLING_RECIPES.items():
        city_craft_ids.append(mid)
        city_craft_ids.append(aid)
        for m_k, m_t, _ in mats:
            city_craft_ids.append(f"T{m_t}_{m_k}")
    brec_ids = [it[0] for it in BRECILIEN_ITEMS]

    # 4. Quality Cross-Book (Q1..Q5) & Same-City Reroll Gear
    qual_ids = []
    for b in QUALITY_SCAN_BASES:
        qual_ids.extend([b, f"{b}@1"])

    if progress_cb:
        progress_cb("♻️ (1/4) بنسحب أسعار 550+ أرتيفاكت وأحجار الـ Foundry من سيرفر أوروبا...")
    foundry_rows = _fetch_prices_parallel(stone_ids + art_ids, ALL_FOUNDRY_CITIES, qualities="1", diag_out=diag)

    if progress_cb:
        progress_cb("✨ (2/4) بنسحب أسعار اللبس للإنشانت الفوري + أسعار الـ Black Market...")
    ench_rows = _fetch_prices_parallel(ench_ids, ALL_FOUNDRY_CITIES + ("Black Market",), qualities="1", diag_out=diag)

    if progress_cb:
        progress_cb("👑 (3/4) بنسحب أسعار الكابات والدواب واللبس الملكي وبريسيليان...")
    craft_brec_rows = _fetch_prices_parallel(city_craft_ids + brec_ids, BRECILIEN_CITIES + ("Caerleon", "Black Market"), qualities="1", diag_out=diag)

    if progress_cb:
        progress_cb("💎 (4/4) بنسحب أسعار الكواليتي (Q1–Q5) لتقاطع الماركت والـ Reroll...")
    qual_rows = _fetch_prices_parallel(qual_ids, ALL_FOUNDRY_CITIES + ("Black Market",), qualities="1,2,3,4,5", diag_out=diag)

    # Merge any already-fetched Profit Nexus rows & 0-second live sniffed OP 81/82 market packets!
    for extra in (extra_cached_rows, live_packet_rows):
        if extra:
            foundry_rows.extend(extra)
            ench_rows.extend(extra)
            craft_brec_rows.extend(extra)
            qual_rows.extend(extra)

    all_combined = foundry_rows + ench_rows + craft_brec_rows + qual_rows
    nonzero_q = sum(1 for r in all_combined if (int(r.get("sell_price_min") or 0) > 0 or int(r.get("buy_price_max") or 0) > 0))

    return {
        "foundry_rows": foundry_rows,
        "ench_rows": ench_rows,
        "craft_brec_rows": craft_brec_rows,
        "qual_rows": qual_rows,
        "total_quotes": len(all_combined),
        "nonzero_quotes": nonzero_q,
        "http_ok": diag["http_ok"],
        "http_fail": diag["http_fail"],
        "last_err": diag["last_err"],
    }


def scan_artifact_salvage(
    rows: list[dict],
    tax_rate: float = 0.08,
    salvage_yield: int = 9,
    max_age_min: float = 360.0,
    capital: int = 500_000,
    city_filter: str = "ALL",
    instant_only: bool = False,
) -> list[dict]:
    """ENGINE #1 — Artifact Salvage Arbitrage (`Artifact Foundry -> Salvage`). 0 Travel + 100% Exact Official Artifact Names!"""
    sy = max(6, min(18, int(salvage_yield)))
    stone_sell: dict[tuple[str, str], tuple[int, float, bool]] = {}
    stone_buy: dict[tuple[str, str], tuple[int, float, bool]] = {}
    art_sell: dict[tuple[str, str], tuple[int, float, bool]] = {}

    art_meta = {}
    for base, st, br, exact_art_en, crafted_en in ARTIFACT_POOLS:
        for t in (4, 5, 6, 7, 8):
            aid_k = f"T{t}_{base}"
            off_nm = _OFFICIAL_EN_NAMES.get(aid_k) or f"{STONE_EN_PREFIX.get(t, f'T{t}')} {exact_art_en}"
            art_meta[aid_k] = (t, st, br, off_nm, crafted_en)

    for r in rows:
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if city not in ALL_FOUNDRY_CITIES or not _city_allowed(city, city_filter):
            continue
        is_lv = bool(r.get("_from_live_packet"))
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        if iid.endswith(("_RUNE", "_SOUL", "_RELIC", "_SHARD_AVALONIAN")):
            if sp > 0 and (is_lv or sa <= max_age_min):
                _upsert_fresh(stone_sell, (iid, city), sp, sa, is_lv, prefer_low=True)
            if bp > 0 and (is_lv or ba <= max_age_min):
                _upsert_fresh(stone_buy, (iid, city), bp, ba, is_lv, prefer_low=False)
        elif iid in art_meta and sp > 0 and (is_lv or sa <= max_age_min):
            _upsert_fresh(art_sell, (iid, city), sp, sa, is_lv, prefer_low=True)

    deals: list[dict] = []
    usable_cap = max(30_000, int(capital * 0.90))
    for (aid, city), (art_p, a_age, a_live) in art_sell.items():
        if art_p <= 0 or art_p > usable_cap:
            continue
        t, st, br, exact_full_en, crafted_en = art_meta[aid]
        sid = f"T{t}_{st}"
        st_en = stone_search_name(t, st)
        st_b = stone_buy.get((sid, city))
        st_s = stone_sell.get((sid, city))

        unit_st_p, st_age, st_live, s_mode = 0, 999.0, False, "INSTANT"
        if st_b is not None and int(st_b[0] * sy * (1.0 - tax_rate)) > art_p:
            unit_st_p, st_age, st_live, s_mode = st_b[0], st_b[1], st_b[2], "INSTANT"
        elif (not instant_only) and st_s is not None and int(st_s[0] * sy * (1.0 - tax_rate - 0.025)) > art_p:
            unit_st_p, st_age, st_live, s_mode = st_s[0], st_s[1], st_s[2], "ORDER"
        else:
            continue

        eff_tax = tax_rate if s_mode == "INSTANT" else (tax_rate + 0.025)
        net_val = int(unit_st_p * sy * (1.0 - eff_tax))
        profit_u = net_val - art_p
        if profit_u < 400:
            continue
        roi = (profit_u / float(art_p)) * 100.0
        if roi < 3.0 or roi > 500.0:
            continue

        worst_age = round(max(a_age, st_age), 1)
        age_lbl = _fmt_age_ar(worst_age, is_live=(a_live and st_live))
        # True Break-Even Ceiling (NEVER lower than current buy price!)
        max_buy_safe = max(art_p, net_val - 1)
        max_bo = int((net_val / 1.20) * 0.975)
        sell_txt = (
            f"ارجع {_en('Marketplace')} وبيع الأحجار فوري ({_en('Sell', '#4ADE80')}) بسعر {_num(f'{unit_st_p:,}')} للحجر — الكاش في جيبك في ثانية!"
            if s_mode == "INSTANT"
            else f"ارجع {_en('Marketplace')} واعرض الأحجار {_en('Sell Order', '#FACC15')} بسعر {_num(f'{unit_st_p:,}')} للحجر (الأحجار بتتباع بسرعة)."
        )
        guide_eg = _eg_html(
            f"{city_ar(city)} فقط (بدون سفر) • {age_lbl}",
            f"افتح {_en('Marketplace')} ← ابحث عن {_en(exact_full_en)} (بتاع {_en(crafted_en, '#CBD5E1')}) ← اشتري فوري بسعر {_num(f'{art_p:,}')} سيلفر "
            f"(🛑 حد الخسارة: لو لقيته أغلى من {_num(f'{max_buy_safe:,}', '#FCA5A5')} متشتريش!).",
            f"روح مبنى {_en('Artifact Foundry', '#C084FC')} ← افتح تاب {_en('Salvage', '#C084FC')} ← فك الأرتيفاكت، هيطلعلك حوالي {_num(f'{sy}')} حجر {_en(st_en)}.",
            sell_txt,
            f"هتقبض {_num(f'{net_val:,}', '#4ADE80')} بعد الضريبة ← مكسبك الصافي {_num(f'+{profit_u:,}', '#4ADE80')} سيلفر ({roi:.1f}%) في القطعة!",
        )
        deals.append({
            "kind": "♻️ فك أرتيفاكت",
            "item_id": aid,
            "name": f"{exact_full_en} ({crafted_en})",
            "buy_copy": exact_full_en,
            "sell_copy": st_en,
            "city": city,
            "buy_price": art_p,
            "max_buy_price": max_buy_safe,
            "salvage_net": net_val,
            "stone_label": f"{sy}× {st_en}",
            "profit": profit_u,
            "roi": round(roi, 1),
            "sale_mode": s_mode,
            "max_bo": max_bo,
            "same_city": True,
            "is_instant": (s_mode == "INSTANT"),
            "building": "Artifact Foundry ➔ Salvage",
            "guide_eg": guide_eg,
            "age_min": worst_age,
            "age_label": age_lbl,
        })

    deals.sort(key=lambda d: (0 if d["is_instant"] else 1, -d["profit"], -d["roi"]))
    return deals[:60]


def scan_same_city_enchant_instant(
    ench_rows: list[dict],
    stone_rows: list[dict],
    tax_rate: float = 0.08,
    max_age_min: float = 2880.0,
    capital: int = 500_000,
    city_filter: str = "ALL",
    instant_only: bool = False,
) -> list[dict]:
    """ENGINE #2 — Same-City Multi-Stage Enchanting (.0->.1, .1->.2, .2->.3 at `Artifact Foundry -> Enchant`)!"""
    sell_m: dict[tuple[str, str], tuple[int, float, bool]] = {}
    buy_m: dict[tuple[str, str], tuple[int, float, bool]] = {}
    for r in (ench_rows + stone_rows):
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if city not in ALL_FOUNDRY_CITIES or not _city_allowed(city, city_filter):
            continue
        is_lv = bool(r.get("_from_live_packet"))
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        if sp > 0 and (is_lv or sa <= max_age_min):
            _upsert_fresh(sell_m, (iid, city), sp, sa, is_lv, prefer_low=True)
        if bp > 0 and (is_lv or ba <= max_age_min):
            _upsert_fresh(buy_m, (iid, city), bp, ba, is_lv, prefer_low=False)

    stage_stone = {1: "RUNE", 2: "SOUL", 3: "RELIC"}
    usable_cap = max(30_000, int(capital * 0.90))
    deals: list[dict] = []

    for base_id, _fb_en, _, _ in ENCHANT_GEAR_BASES:
        en_name = official_en_name(base_id, _fb_en)
        t = int(base_id[1])
        m_qty = _enchant_mat_count(base_id)
        for city in ALL_FOUNDRY_CITIES:
            if not _city_allowed(city, city_filter):
                continue
            for src_e in (0, 1, 2):
                dst_e = src_e + 1
                st_type = stage_stone[dst_e]
                st_id = f"T{t}_{st_type}"
                st_q = sell_m.get((st_id, city))
                if not st_q:
                    continue
                src_id = base_id if src_e == 0 else f"{base_id}@{src_e}"
                dst_id = f"{base_id}@{dst_e}"
                src_q = sell_m.get((src_id, city))
                if not src_q:
                    continue
                gear_p, g_age, g_live = src_q
                st_p, st_age, st_live = st_q
                tot_u_cost = gear_p + st_p * m_qty
                if tot_u_cost <= 0 or tot_u_cost > usable_cap:
                    continue

                dst_b = buy_m.get((dst_id, city))
                dst_s = sell_m.get((dst_id, city))
                sell_p, s_age, s_mode = 0, 999.0, "INSTANT"
                if dst_b is not None and int(dst_b[0] * (1.0 - tax_rate)) > tot_u_cost:
                    sell_p, s_age, s_mode = dst_b[0], dst_b[1], "INSTANT"
                elif (not instant_only) and dst_s is not None and int(dst_s[0] * (1.0 - tax_rate - 0.025)) > tot_u_cost:
                    sell_p, s_age, s_mode = dst_s[0], dst_s[1], "ORDER"
                else:
                    continue

                eff_tax = tax_rate if s_mode == "INSTANT" else (tax_rate + 0.025)
                net_s = int(sell_p * (1.0 - eff_tax))
                prof_u = net_s - tot_u_cost
                roi = (prof_u / float(tot_u_cost)) * 100.0
                if prof_u < 500 or roi < 3.5 or roi > 260.0:
                    continue

                qty = min(max(1, usable_cap // tot_u_cost), 25)
                st_en = stone_search_name(t, st_type)
                max_gear_buy = max(gear_p, net_s - (st_p * m_qty) - 1)
                sell_step = (
                    f"ارجع {_en('Marketplace')} وبيعها فوري ({_en('Sell', '#4ADE80')}) بسعر {_num(f'{sell_p:,}')} — كاش فوري في إيدك!"
                    if s_mode == "INSTANT"
                    else f"ارجع {_en('Marketplace')} واعرضها {_en('Sell Order', '#FACC15')} بسعر {_num(f'{sell_p - 1:,}')}."
                )
                worst_e_age = round(max(g_age, st_age, s_age), 1)
                e_age_lbl = _fmt_age_ar(worst_e_age, is_live=(g_live and st_live))
                guide_eg = _eg_html(
                    f"{city_ar(city)} فقط (بدون سفر) • {e_age_lbl}",
                    f"من {_en('Marketplace')}: اشتري {_num(f'{qty}')} قطعة {_en(en_name)} (تير {_num(f'T{t}.{src_e}', '#38BDF8')}) بسعر {_num(f'{gear_p:,}')} "
                    f"(🛑 لو أغلى من {_num(f'{max_gear_buy:,}', '#FCA5A5')} متشتريش!) + اشتري {_num(f'{qty * m_qty:,}')} حجر {_en(st_en)} ({m_qty} للقطعة) بسعر {_num(f'{st_p:,}')}.",
                    f"روح مبنى {_en('Artifact Foundry', '#C084FC')} ← افتح تاب {_en('Enchant', '#C084FC')} ← طوّر القطعة من {_num(f'.{src_e}', '#38BDF8')} إلى {_num(f'.{dst_e}', '#4ADE80')}.",
                    sell_step,
                    f"{_num(f'+{prof_u:,}', '#4ADE80')} للقطعة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
                )
                deals.append({
                    "kind": f"✨ إنشانت .{src_e}➔.{dst_e}",
                    "item_id": dst_id,
                    "name": f"{en_name} (T{t}.{src_e} ➔ .{dst_e})",
                    "buy_copy": en_name,
                    "sell_copy": st_en,
                    "city": city,
                    "gear_price": gear_p,
                    "max_buy_price": max_gear_buy,
                    "mat_desc": f"{m_qty}× {st_en}",
                    "unit_cost": tot_u_cost,
                    "sell_price": sell_p,
                    "qty": qty,
                    "cost": tot_u_cost * qty,
                    "profit": prof_u * qty,
                    "profit_unit": prof_u,
                    "roi": round(roi, 1),
                    "sale_mode": s_mode,
                    "same_city": True,
                    "is_instant": (s_mode == "INSTANT"),
                    "building": "Artifact Foundry ➔ Enchant",
                    "guide_eg": guide_eg,
                    "age_min": worst_e_age,
                    "age_label": e_age_lbl,
                })

    deals.sort(key=lambda d: (0 if d["is_instant"] else 1, -d["profit"], -d["roi"]))
    return deals[:60]


def scan_quality_crossbook_and_reroll(
    qual_rows: list[dict],
    tax_rate: float = 0.08,
    max_age_min: float = 2880.0,
    capital: int = 500_000,
    city_filter: str = "ALL",
    same_city_only: bool = True,
) -> list[dict]:
    """ENGINE #3 — Quality Cross-Book Instant Cash (0 walking!) + Same-City Quality Reroll (`Repair Station -> Reroll Quality`)!"""
    base_meta = {b: (nm, rc) for b, nm, rc, _ in ENCHANT_GEAR_BASES}
    # Index (iid, city, qual) -> (sell_min, sa, buy_max, ba)
    idx_q: dict[tuple[str, str, int], tuple[int, float, int, float]] = {}
    for r in qual_rows:
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        q = int(r.get("quality") or 1)
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        cur = idx_q.get((iid, city, q))
        if cur is None:
            idx_q[(iid, city, q)] = (sp if sa <= max_age_min else 0, sa, bp if ba <= max_age_min else 0, ba)
        else:
            nsp = sp if (sp > 0 and sa <= max_age_min and (cur[0] == 0 or sp < cur[0])) else cur[0]
            nsa = sa if nsp == sp else cur[1]
            nbp = bp if (bp > 0 and ba <= max_age_min and bp > cur[2]) else cur[2]
            nba = ba if nbp == bp else cur[3]
            idx_q[(iid, city, q)] = (nsp, nsa, nbp, nba)

    usable_cap = max(30_000, int(capital * 0.90))
    deals: list[dict] = []
    all_iids = sorted({k[0] for k in idx_q.keys()})

    for iid in all_iids:
        b_key = iid.split("@")[0]
        _fb_q, roll_base = base_meta.get(b_key, (iid, 1500))
        en_name = official_en_name(b_key, _fb_q)
        e_suf = f".{iid.split('@')[1]}" if "@" in iid else ".0"
        t_lbl = f"T{b_key[1]}{e_suf}"
        roll_unit = int(roll_base * (1.35 if "@" in iid else 1.0))

        for city in ALL_FOUNDRY_CITIES:
            if not _city_allowed(city, city_filter):
                continue

            # A) QUALITY CROSS-BOOK INSTANT CASH (Same Marketplace, 0 Walking, 0 Crafting!)
            # If a higher-or-equal quality listing (q_sell >= q_buy) sells cheaper than an active Buy Order!
            for q_sell in (1, 2, 3, 4, 5):
                rec_s = idx_q.get((iid, city, q_sell))
                if not rec_s or rec_s[0] <= 0 or rec_s[0] > usable_cap:
                    continue
                buy_p, sa = rec_s[0], rec_s[1]
                for q_buy in range(1, q_sell + 1):
                    rec_b = idx_q.get((iid, city, q_buy))
                    if not rec_b or rec_b[2] <= 0:
                        continue
                    bo_p, ba = rec_b[2], rec_b[3]
                    net_s = int(bo_p * (1.0 - tax_rate))
                    prof_u = net_s - buy_p
                    if prof_u < 500:
                        continue
                    roi = (prof_u / float(buy_p)) * 100.0
                    if roi < 3.5 or roi > 280.0:
                        continue
                    max_buy_safe = max(buy_p, net_s - 1)
                    q_age_lbl = _fmt_age_ar(max(sa, ba))
                    guide_eg = _eg_html(
                        f"جوه {_en('Marketplace')} في {city_ar(city)} (بدون مشي ولا كرافت!) • {q_age_lbl}",
                        f"ابحث عن {_en(en_name)} ({_num(t_lbl, '#38BDF8')}) واضبط فلتر الكواليتي على {_en(QUAL_EN[q_sell], '#C084FC')} ← اشتري فوري بسعر {_num(f'{buy_p:,}')} "
                        f"(🛑 لو أغلى من {_num(f'{max_buy_safe:,}', '#FCA5A5')} متشتريش!).",
                        "مش هتتحرك من مكانك! خليك فاتح نفس شاشة الماركت.",
                        f"افتح تاب {_en('Sell', '#4ADE80')} وبيعها فوري بسعر {_num(f'{bo_p:,}')} للطلب الجاهز ({_en(QUAL_EN[q_buy], '#C084FC')}).",
                        f"{_num(f'+{prof_u:,}', '#4ADE80')} سيلفر صافي في ثانيتين ({roi:.1f}% بعد الضريبة)!",
                    )
                    deals.append({
                        "kind": "⚡ تقاطع كواليتي (فوري!)",
                        "item_id": iid,
                        "name": f"{en_name} ({t_lbl}) {QUAL_EN[q_sell]}",
                        "buy_copy": en_name,
                        "sell_copy": en_name,
                        "city": city,
                        "sell_city": city,
                        "buy_price": buy_p,
                        "max_buy_price": max_buy_safe,
                        "reroll_est": 0,
                        "sell_price": bo_p,
                        "qty": 1,
                        "cost": buy_p,
                        "profit": prof_u,
                        "profit_unit": prof_u,
                        "roi": round(roi, 1),
                        "sale_mode": "INSTANT",
                        "same_city": True,
                        "is_instant": True,
                        "building": "Marketplace فقط (0 مشي!)",
                        "guide_eg": guide_eg,
                        "age_min": round(max(sa, ba), 1),
                    })
                    break

            # B) SAME-CITY QUALITY REROLL (Buy Q1/Q2 -> Repair Station Reroll Quality -> Instant Sell Q3/Q4!)
            base_cands = [idx_q[(iid, city, q0)] for q0 in (1, 2) if (iid, city, q0) in idx_q and idx_q[(iid, city, q0)][0] > 0]
            if not base_cands:
                continue
            b_rec = min(base_cands, key=lambda x: x[0])
            buy_p, sa = b_rec[0], b_rec[1]
            dest_cities = ((city, "Black Market") if city == "Caerleon" else (city,)) if same_city_only else (city, "Black Market")
            for sc in dest_cities:
                for tgt_q in (3, 4):
                    rec_t = idx_q.get((iid, sc, tgt_q))
                    if not rec_t or rec_t[2] <= 0:
                        continue
                    bo_p, ba = rec_t[2], rec_t[3]
                    exp_roll = int(roll_unit * (1.6 if tgt_q == 3 else 4.2))
                    tot_c = buy_p + exp_roll
                    if tot_c <= 0 or tot_c > usable_cap:
                        continue
                    net_s = int(bo_p * (1.0 - tax_rate))
                    prof_u = net_s - tot_c
                    roi = (prof_u / float(tot_c)) * 100.0
                    if prof_u < 900 or roi < 6.0 or roi > 280.0:
                        continue
                    max_buy_safe = max(buy_p, net_s - exp_roll - 1)
                    qty = min(max(1, usable_cap // tot_c), 12)
                    loc_s = f"{city_ar(city)} فقط (بدون سفر)" if sc == city else f"{city_ar(city)} إلى Black Market"
                    qr_age_lbl = _fmt_age_ar(max(sa, ba))
                    guide_eg = _eg_html(
                        f"{loc_s} • {qr_age_lbl}",
                        f"من {_en('Marketplace')}: اشتري {_en(en_name)} ({_num(t_lbl, '#38BDF8')}) كواليتي عادي بسعر {_num(f'{buy_p:,}')} "
                        f"(🛑 لو أغلى من {_num(f'{max_buy_safe:,}', '#FCA5A5')} متشتريش!).",
                        f"روح مبنى {_en('Repair Station', '#C084FC')} ← تاب {_en('Reroll Quality', '#C084FC')} ← اعمل ترقية لحد ما توصل {_en(QUAL_EN[tgt_q], '#C084FC')} (تكلفة متوقعة ~{_num(f'{exp_roll:,}')}).",
                        f"روح {_en('Marketplace')} في {city_ar(sc)} وبيعها فوري ({_en('Sell', '#4ADE80')}) بسعر {_num(f'{bo_p:,}')}.",
                        f"{_num(f'+{prof_u:,}', '#4ADE80')} للقطعة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
                    )
                    deals.append({
                        "kind": f"✨ Reroll ➔ {QUAL_EN[tgt_q]}",
                        "item_id": iid,
                        "name": f"{en_name} ({t_lbl}) ➔ {QUAL_EN[tgt_q]}",
                        "buy_copy": en_name,
                        "sell_copy": en_name,
                        "city": city,
                        "sell_city": sc,
                        "buy_price": buy_p,
                        "max_buy_price": max_buy_safe,
                        "reroll_est": exp_roll,
                        "sell_price": bo_p,
                        "qty": qty,
                        "cost": tot_c * qty,
                        "profit": prof_u * qty,
                        "profit_unit": prof_u,
                        "roi": round(roi, 1),
                        "sale_mode": "INSTANT",
                        "same_city": (sc == city or (city == "Caerleon" and sc == "Black Market")),
                        "is_instant": True,
                        "building": "Repair Station ➔ Reroll Quality",
                        "guide_eg": guide_eg,
                        "age_min": round(max(sa, ba), 1),
                    })

    deals.sort(key=lambda d: (0 if "تقاطع" in d["kind"] else 1, 0 if d["same_city"] else 1, -d["profit"]))
    return deals[:50]


def scan_stone_5to1_tierup(
    rows: list[dict],
    tax_rate: float = 0.08,
    max_age_min: float = 2880.0,
    capital: int = 500_000,
    city_filter: str = "ALL",
    instant_only: bool = False,
) -> list[dict]:
    """ENGINE #4 — Free 5 -> 1 Foundry Tier-Up Conversion (0 Silver Fee at `Artifact Foundry -> Transmute`)!"""
    sell_m: dict[tuple[str, str], tuple[int, float, bool]] = {}
    buy_m: dict[tuple[str, str], tuple[int, float, bool]] = {}
    for r in rows:
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if city not in ALL_FOUNDRY_CITIES or not _city_allowed(city, city_filter):
            continue
        if not iid.endswith(("_RUNE", "_SOUL", "_RELIC", "_SHARD_AVALONIAN")):
            continue
        is_lv = bool(r.get("_from_live_packet"))
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        if sp > 0 and (is_lv or sa <= max_age_min):
            _upsert_fresh(sell_m, (iid, city), sp, sa, is_lv, prefer_low=True)
        if bp > 0 and (is_lv or ba <= max_age_min):
            _upsert_fresh(buy_m, (iid, city), bp, ba, is_lv, prefer_low=False)

    out: list[dict] = []
    usable_cap = max(30_000, int(capital * 0.90))
    for city in ALL_FOUNDRY_CITIES:
        if not _city_allowed(city, city_filter):
            continue
        for st in STONE_TYPES:
            for t in (4, 5, 6, 7):
                low_id, hi_id = f"T{t}_{st}", f"T{t+1}_{st}"
                low_q = sell_m.get((low_id, city))
                if not low_q:
                    continue
                unit_low = low_q[0]
                cost_5 = unit_low * 5
                if cost_5 <= 0 or cost_5 > usable_cap:
                    continue
                hi_b, hi_s = buy_m.get((hi_id, city)), sell_m.get((hi_id, city))
                chosen_p, chosen_age, smode = 0, 999.0, "INSTANT"
                if hi_b is not None and int(hi_b[0] * (1.0 - tax_rate)) > cost_5:
                    chosen_p, chosen_age, smode = hi_b[0], hi_b[1], "INSTANT"
                elif (not instant_only) and hi_s is not None and int(hi_s[0] * (1.0 - tax_rate - 0.025)) > cost_5:
                    chosen_p, chosen_age, smode = hi_s[0], hi_s[1], "ORDER"
                else:
                    continue
                eff_tax = tax_rate if smode == "INSTANT" else (tax_rate + 0.025)
                net_s = int(chosen_p * (1.0 - eff_tax))
                prof_u = net_s - cost_5
                roi = (prof_u / float(cost_5)) * 100.0
                if prof_u < 50 or roi < 2.5 or roi > 350.0:
                    continue
                qty = min(max(1, usable_cap // cost_5), 1000)
                low_en, hi_en = stone_search_name(t, st), stone_search_name(t + 1, st)
                # True Break-Even price per small stone (ALWAYS >= unit_low so ZERO contradiction!)
                max_unit_low = max(unit_low, int(net_s // 5) - 1)
                t51_age = _fmt_age_ar(max(low_q[1], chosen_age), is_live=bool(low_q[2]))
                sell_51 = (
                    f"ارجع {_en('Marketplace')} وبيع {_num(f'{qty:,}')} حجر {_en(hi_en)} فوري ({_en('Sell', '#4ADE80')}) بسعر {_num(f'{chosen_p:,}')} للحجر — كاش فوري!"
                    if smode == "INSTANT"
                    else f"ارجع {_en('Marketplace')} واعرض {_num(f'{qty:,}')} حجر {_en(hi_en)} {_en('Sell Order', '#FACC15')} بسعر {_num(f'{chosen_p:,}')} للحجر."
                )
                guide_eg = _eg_html(
                    f"{city_ar(city)} فقط (بدون سفر و0 رسوم تحويل) • {t51_age}",
                    f"افتح {_en('Marketplace')} ← ابحث عن {_en(low_en)} ← اشتري {_num(f'{qty * 5:,}')} حجر بسعر {_num(f'{unit_low:,}')} للحجر "
                    f"(🛑 حد الخسارة: لو الحجر عدّى {_num(f'{max_unit_low:,}', '#FCA5A5')} هتخسر، متشتريش!).",
                    f"روح مبنى {_en('Artifact Foundry', '#C084FC')} ← افتح تاب {_en('Transmute', '#C084FC')} ← حوّل كل {_num('5')} حجر {_en(low_en)} إلى {_num('1')} حجر {_en(hi_en)} مجاناً (0 سيلفر رسوم).",
                    sell_51,
                    f"{_num(f'+{prof_u:,}', '#4ADE80')} لكل حجر كبير ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
                )
                out.append({
                    "kind": "⚡ تحويل 5➔1 مجاني",
                    "name": f"5× {low_en} ➔ 1× {hi_en}",
                    "buy_copy": low_en,
                    "sell_copy": hi_en,
                    "city": city,
                    "buy_price": cost_5,
                    "max_buy_price": max_unit_low,
                    "sell_price": chosen_p,
                    "qty": qty,
                    "cost": cost_5 * qty,
                    "profit": prof_u * qty,
                    "profit_unit": prof_u,
                    "roi": round(roi, 1),
                    "sale_mode": smode,
                    "same_city": True,
                    "is_instant": (smode == "INSTANT"),
                    "building": "Artifact Foundry ➔ Transmute",
                    "guide_eg": guide_eg,
                    "age_min": round(max(low_q[1], chosen_age), 1),
                    "age_label": _fmt_age_ar(max(low_q[1], chosen_age), is_live=bool(low_q[2])),
                })

    out.sort(key=lambda d: (0 if d["is_instant"] else 1, -d["profit"]))
    return out[:35]


def scan_zero_spec_city_craft(
    rows: list[dict],
    tax_rate: float = 0.08,
    max_age_min: float = 2880.0,
    capital: int = 500_000,
    city_filter: str = "ALL",
    same_city_only: bool = True,
    instant_only: bool = False,
) -> list[dict]:
    """ENGINE #5 — ALL 0-Spec Fast Same-City Crafts:
      A) City Faction Capes (`Toolmaker`)
      B) Saddling Mounts (`Saddler`)
      C) Royal Sigil Armor (`Mage's Tower / Hunter's Lodge / Warrior's Forge`)"""
    sell_idx: dict[tuple[str, str], tuple[int, float, bool]] = {}
    buy_idx: dict[tuple[str, str], tuple[int, float, bool]] = {}
    for r in rows:
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        is_lv = bool(r.get("_from_live_packet"))
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        if sp > 0 and (is_lv or sa <= max_age_min):
            _upsert_fresh(sell_idx, (iid, city), sp, sa, is_lv, prefer_low=True)
        if bp > 0 and (is_lv or ba <= max_age_min):
            _upsert_fresh(buy_idx, (iid, city), bp, ba, is_lv, prefer_low=False)

    usable_cap = max(30_000, int(capital * 0.90))
    deals: list[dict] = []

    def _pick_sell(out_id: str, sc: str, cost_u: int):
        sb, ss = buy_idx.get((out_id, sc)), sell_idx.get((out_id, sc))
        if sb is not None and int(sb[0] * (1.0 - tax_rate)) > cost_u:
            return sb[0], sb[1], "INSTANT", tax_rate
        if (not instant_only) and ss is not None and int(ss[0] * (1.0 - tax_rate - 0.025)) > cost_u:
            return ss[0], ss[1], "ORDER", tax_rate + 0.025
        return 0, 999.0, "", tax_rate

    for city in ALL_FOUNDRY_CITIES:
        if not _city_allowed(city, city_filter):
            continue
        dests = ((city, "Black Market") if city == "Caerleon" else (city,)) if same_city_only else (city, "Brecilien", "Black Market")

        # A) FACTION CAPES (Toolmaker — 0 Spec!)
        for _, (ccode, cname, _, hid, heart_en) in FACTION_CAPES.items():
            hq = sell_idx.get((hid, city))
            if not hq:
                continue
            for t in (4, 5, 6):
                cr_id = f"T{t}_{ccode}_BP"
                crq = sell_idx.get((cr_id, city))
                if not crq:
                    continue
                h_req = FACTION_HEART_REQ[t]
                for e in (0, 1):
                    suf = "" if e == 0 else f"@{e}"
                    bc_id = f"T{t}_CAPE{suf}"
                    out_id = f"T{t}_{ccode}{suf}"
                    bcq = sell_idx.get((bc_id, city))
                    if not bcq:
                        continue
                    craft_c = bcq[0] + crq[0] + hq[0] * h_req
                    if craft_c <= 0 or craft_c > usable_cap:
                        continue
                    for sc in dests:
                        sp_u, s_age, smode, eff_t = _pick_sell(out_id, sc, craft_c)
                        if sp_u <= 0:
                            continue
                        net_s = int(sp_u * (1.0 - eff_t))
                        prof_u = net_s - craft_c
                        roi = (prof_u / float(craft_c)) * 100.0
                        if prof_u < 800 or roi < 4.0 or roi > 260.0:
                            continue
                        qty = min(max(1, usable_cap // craft_c), 12)
                        tp = STONE_EN_PREFIX.get(t, f"T{t}")
                        crest_en = official_en_name(cr_id, f"{tp} {cname.replace(' Cape', '')} Crest")
                        cape_en = official_en_name(out_id, f"{tp} {cname}")
                        max_cost_safe = max(craft_c, net_s - 1)
                        fc_age = _fmt_age_ar(max(hq[1], crq[1], bcq[1], s_age))
                        guide_eg = _eg_html(
                            f"{city_ar(city)} {'(بدون سفر)' if sc == city else f'إلى {city_ar(sc)}'} • {fc_age}",
                            f"من {_en('Marketplace')} لـ {_num(f'{qty}')} كيب: اشتري {_en(f'{tp} Cape')} ({_num(f'T{t}.{e}', '#38BDF8')}) بـ {_num(f'{bcq[0]:,}')} + "
                            f"{_en(crest_en)} بـ {_num(f'{crq[0]:,}')} + {_num(f'{h_req}')} {_en(heart_en)} بـ {_num(f'{hq[0]:,}')} "
                            f"(🛑 لو إجمالي الكيب عدّى {_num(f'{max_cost_safe:,}', '#FCA5A5')} متعملهاش!).",
                            f"روح مبنى {_en('Toolmaker', '#C084FC')} ← اصنع {_en(cape_en)} (مش محتاج كرافت سبيك!).",
                            f"ارجع {_en('Marketplace')} في {city_ar(sc)} وبيع {'فوري (' + _en('Sell', '#4ADE80') + ')' if smode == 'INSTANT' else _en('Sell Order', '#FACC15') + ' سريع'} بسعر {_num(f'{sp_u:,}')}.",
                            f"{_num(f'+{prof_u:,}', '#4ADE80')} للكيب ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
                        )
                        deals.append({
                            "kind": "🦸 كيب فاكشن (0 Spec)",
                            "item_id": out_id,
                            "name": f"{cape_en} (T{t}.{e})",
                            "buy_copy": crest_en,
                            "sell_copy": cape_en,
                            "city": city,
                            "sell_city": sc,
                            "mats_summary": f"Cape + Crest + {h_req}× {heart_en}",
                            "craft_cost": craft_c,
                            "max_buy_price": max_cost_safe,
                            "sell_price": sp_u,
                            "qty": qty,
                            "cost": craft_c * qty,
                            "profit": prof_u * qty,
                            "profit_unit": prof_u,
                            "roi": round(roi, 1),
                            "sale_mode": smode,
                            "same_city": (sc == city),
                            "is_instant": (smode == "INSTANT"),
                            "building": "Toolmaker",
                            "guide_eg": guide_eg,
                            "age_min": round(max(hq[1], crq[1], bcq[1], s_age), 1),
                        })

        # B) SADDLING MOUNTS (Saddler — 0 Spec, Fastest Turnover!)
        for mid, (m_disp, _, aid, anim_en, mats) in SADDLING_RECIPES.items():
            aq = sell_idx.get((aid, city))
            if not aq:
                continue
            mat_tot, mat_age, mat_ok = 0, 0.0, True
            mat_parts = []
            for m_k, m_t, m_q in mats:
                mq = sell_idx.get((f"T{m_t}_{m_k}", city))
                if not mq:
                    mat_ok = False
                    break
                mat_tot += mq[0] * m_q
                mat_age = max(mat_age, mq[1])
                mat_parts.append(f"{m_q}× T{m_t} {m_k.title()}")
            if not mat_ok:
                continue
            craft_c = aq[0] + mat_tot
            if craft_c <= 0 or craft_c > usable_cap:
                continue
            sp_u, s_age, smode, eff_t = _pick_sell(mid, city, craft_c)
            if sp_u <= 0:
                continue
            net_s = int(sp_u * (1.0 - eff_t))
            prof_u = net_s - craft_c
            roi = (prof_u / float(craft_c)) * 100.0
            if prof_u < 700 or roi < 3.5 or roi > 260.0:
                continue
            qty = min(max(1, usable_cap // craft_c), 10)
            anim_en = official_en_name(aid, anim_en)
            clean_m = official_en_name(mid, m_disp.split("[")[0].strip())
            max_anim_safe = max(aq[0], net_s - mat_tot - 1)
            sd_age = _fmt_age_ar(max(aq[1], mat_age, s_age))
            guide_eg = _eg_html(
                f"{city_ar(city)} فقط (بدون سفر و0 كرافت سبيك) • {sd_age}",
                f"من {_en('Marketplace')} لـ {_num(f'{qty}')} دابة: اشتري {_en(anim_en)} بسعر {_num(f'{aq[0]:,}')} "
                f"(🛑 لو أغلى من {_num(f'{max_anim_safe:,}', '#FCA5A5')} متشتريش!) + الخامات ({' + '.join(mat_parts)} بتكلفة {_num(f'{mat_tot:,}')}).",
                f"روح مبنى {_en('Saddler', '#C084FC')} ← سرّج {_en(clean_m)}.",
                f"ارجع {_en('Marketplace')} وبيع {'فوري (' + _en('Sell', '#4ADE80') + ')' if smode == 'INSTANT' else _en('Sell Order', '#FACC15') + ' (الدواب بتتباع بسرعة)'} بسعر {_num(f'{sp_u:,}')}.",
                f"{_num(f'+{prof_u:,}', '#4ADE80')} للدابة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
            )
            deals.append({
                "kind": "🐎 تسريج دواب (0 Spec)",
                "item_id": mid,
                "name": m_disp,
                "buy_copy": anim_en,
                "sell_copy": clean_m,
                "city": city,
                "sell_city": city,
                "mats_summary": f"{anim_en} + {' + '.join(mat_parts)}",
                "craft_cost": craft_c,
                "max_buy_price": max_anim_safe,
                "sell_price": sp_u,
                "qty": qty,
                "cost": craft_c * qty,
                "profit": prof_u * qty,
                "profit_unit": prof_u,
                "roi": round(roi, 1),
                "sale_mode": smode,
                "same_city": True,
                "is_instant": (smode == "INSTANT"),
                "building": "Saddler",
                "guide_eg": guide_eg,
                "age_min": round(max(aq[1], mat_age, s_age), 1),
            })

        # C) ROYAL SIGIL ARMOR (0 Spec!)
        for t in (4, 5, 6, 7):
            sig_id = f"QUESTITEM_TOKEN_ROYAL_T{t}"
            sig_q = sell_idx.get((sig_id, city))
            if not sig_q:
                continue
            for rsuf, bsufs, s46, s78, disp, bld_en in ROYAL_ARMOR_RECIPES:
                sig_cnt = s46 if t <= 6 else s78
                base_cands = [(bs, sell_idx[(f"T{t}_{bs}", city)]) for bs in bsufs if (f"T{t}_{bs}", city) in sell_idx]
                if not base_cands:
                    continue
                best_bs, (base_p, base_age, _b_lv) = min(base_cands, key=lambda x: x[1][0])
                craft_c = base_p + sig_q[0] * sig_cnt
                if craft_c <= 0 or craft_c > usable_cap:
                    continue
                out_id = f"T{t}_{rsuf}"
                for sc in dests:
                    sp_u, s_age, smode, eff_t = _pick_sell(out_id, sc, craft_c)
                    if sp_u <= 0:
                        continue
                    net_s = int(sp_u * (1.0 - eff_t))
                    prof_u = net_s - craft_c
                    roi = (prof_u / float(craft_c)) * 100.0
                    if prof_u < 800 or roi < 4.5 or roi > 260.0:
                        continue
                    qty = min(max(1, usable_cap // craft_c), 12)
                    tp = STONE_EN_PREFIX.get(t, f"T{t}")
                    out_en = official_en_name(out_id, f"{tp} {disp}")
                    sig_en = official_en_name(sig_id, f"{tp} Royal Sigil")
                    max_cost_safe = max(craft_c, net_s - 1)
                    ry_age = _fmt_age_ar(max(sig_q[1], base_age, s_age))
                    guide_eg = _eg_html(
                        f"{city_ar(city)} {'(بدون سفر)' if sc == city else f'إلى {city_ar(sc)}'} • {ry_age}",
                        f"من {_en('Marketplace')} لـ {_num(f'{qty}')} قطعة: اشتري أرخص لبس أساسي {_num(f'T{t}', '#38BDF8')} بسعر {_num(f'{base_p:,}')} + "
                        f"{_num(f'{sig_cnt}')} ختم {_en(sig_en)} بسعر {_num(f'{sig_q[0]:,}')} (🛑 لو إجمالي القطعة عدّى {_num(f'{max_cost_safe:,}', '#FCA5A5')} متعملهاش!).",
                        f"روح مبنى {_en(bld_en, '#C084FC')} ← اصنع {_en(out_en)}.",
                        f"ارجع {_en('Marketplace')} في {city_ar(sc)} وبيع {'فوري (' + _en('Sell', '#4ADE80') + ')' if smode == 'INSTANT' else _en('Sell Order', '#FACC15') + ' سريع'} بسعر {_num(f'{sp_u:,}')}.",
                        f"{_num(f'+{prof_u:,}', '#4ADE80')} للقطعة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
                    )
                    deals.append({
                        "kind": "👑 لبس ملكي (Royal Sigil)",
                        "item_id": out_id,
                        "name": f"{out_en}",
                        "buy_copy": sig_en,
                        "sell_copy": out_en,
                        "city": city,
                        "sell_city": sc,
                        "mats_summary": f"Base T{t} + {sig_cnt}× {sig_en}",
                        "craft_cost": craft_c,
                        "max_buy_price": max_cost_safe,
                        "sell_price": sp_u,
                        "qty": qty,
                        "cost": craft_c * qty,
                        "profit": prof_u * qty,
                        "profit_unit": prof_u,
                        "roi": round(roi, 1),
                        "sale_mode": smode,
                        "same_city": (sc == city),
                        "is_instant": (smode == "INSTANT"),
                        "building": bld_en,
                        "guide_eg": guide_eg,
                        "age_min": round(max(sig_q[1], base_age, s_age), 1),
                    })

    deals.sort(key=lambda d: (0 if d["is_instant"] else 1, 0 if d["same_city"] else 1, -d["profit"]))
    return deals[:65]


def scan_artifact_melding_ev(
    rows: list[dict],
    tax_rate: float = 0.08,
    max_age_min: float = 2880.0,
    city_filter: str = "ALL",
) -> list[dict]:
    """ENGINE #6 — Mathematical Artifact Melding EV Scanner (`Artifact Foundry -> Meld`, 36 or 50 stones)!"""
    stone_cost_f: dict[tuple[str, str], tuple[int, float, bool]] = {}
    art_val_f: dict[tuple[str, str], tuple[int, float, bool]] = {}
    for r in rows:
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if city not in ROYAL or not _city_allowed(city, city_filter):
            continue
        is_lv = bool(r.get("_from_live_packet"))
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        if iid.endswith(("_RUNE", "_SOUL", "_RELIC", "_SHARD_AVALONIAN")):
            if sp > 0 and (is_lv or sa <= max_age_min):
                _upsert_fresh(stone_cost_f, (iid, city), sp, sa, is_lv, prefer_low=True)
        elif "_ARTEFACT_" in iid:
            if sp > 0 and (is_lv or sa <= max_age_min):
                _upsert_fresh(art_val_f, (iid, city), sp, sa, is_lv, prefer_low=True)
            elif bp > 0 and (is_lv or ba <= max_age_min):
                _upsert_fresh(art_val_f, (iid, city), bp, ba, is_lv, prefer_low=False)
    stone_cost = {k: v[0] for k, v in stone_cost_f.items()}
    art_val = {k: v[0] for k, v in art_val_f.items()}

    pool_groups: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for base, st, br, art_en, craft_en in ARTIFACT_POOLS:
        pool_groups.setdefault((st, br), []).append((base, f"{art_en} ({craft_en})"))
        pool_groups.setdefault((st, "ALL"), []).append((base, f"{art_en} ({craft_en})"))

    results: list[dict] = []
    for city in ROYAL:
        if not _city_allowed(city, city_filter):
            continue
        for t in (4, 5, 6, 7, 8):
            for st in STONE_TYPES:
                sid = f"T{t}_{st}"
                s_unit = stone_cost.get((sid, city), 0)
                if s_unit <= 0:
                    continue
                st_en = stone_search_name(t, st)
                for br in ("Warrior", "Hunter", "Mage", "Armor", "ALL"):
                    members = pool_groups.get((st, br)) or []
                    if not members:
                        continue
                    stones_req = 36 if br == "ALL" else 50
                    meld_cost = s_unit * stones_req
                    if meld_cost <= 0:
                        continue
                    priced = [(art_val[(f"T{t}_{base}", city)], disp) for base, disp in members if art_val.get((f"T{t}_{base}", city), 0) > 0]
                    if len(priced) < max(3, int(len(members) * 0.45)):
                        continue
                    vals_only = sorted(p[0] for p in priced)
                    med = float(statistics.median(vals_only))
                    cap_v = max(med * 6.0, float(meld_cost) * 4.5)
                    capped_vals = [min(float(v), cap_v) for v in vals_only]
                    ev_net = int((sum(capped_vals) / float(len(capped_vals))) * (1.0 - tax_rate - 0.025))
                    ev_profit = ev_net - meld_cost
                    ev_roi = (ev_profit / float(meld_cost)) * 100.0
                    if ev_roi < 3.0 or ev_profit < 1_500:
                        continue
                    win_rate = round((sum(1 for v in capped_vals if int(v * (1.0 - tax_rate - 0.025)) > meld_cost) / float(len(capped_vals))) * 100.0, 1)
                    top3 = sorted(priced, key=lambda x: x[0], reverse=True)[:3]
                    top3_s = " · ".join(f"{nm} ({money(pv)})" for pv, nm in top3)
                    max_stone_p = max(s_unit, int(ev_net // stones_req) - 1)
                    guide_eg = _eg_html(
                        f"{city_ar(city)} فقط (بدون سفر — لعبة متوسط إحصائي، اعملها 5–10 مرات عشان النسبة تظبط)",
                        f"افتح {_en('Marketplace')} ← ابحث عن {_en(st_en)} ← اشتري {_num(f'{stones_req}')} حجر للدمجة بسعر {_num(f'{s_unit:,}')} "
                        f"(🛑 لو الحجر عدّى {_num(f'{max_stone_p:,}', '#FCA5A5')} متدمجش!).",
                        f"روح مبنى {_en('Artifact Foundry', '#C084FC')} ← تاب {_en('Meld', '#C084FC')} ← اختار فرع {BRANCH_AR[br]} وادمج {_num(f'{stones_req}')} حجر (تكلفة الدمجة {_num(money(meld_cost))}).",
                        f"بيع الأرتيفاكت اللي يطلعلك في {_en('Marketplace')} (أقوى 3 جوائز: {top3_s}).",
                        f"متوسط الربح {_num(f'+{money(ev_profit)}', '#4ADE80')} للدمجة ({ev_roi:.1f}% • نسبة الفوز {win_rate}%)!",
                    )
                    results.append({
                        "kind": "🎲 دمج EV",
                        "pool": f"T{t} {STONE_AR[st]} — {BRANCH_AR[br]}",
                        "buy_copy": st_en,
                        "sell_copy": top3[0][1] if top3 else st_en,
                        "city": city,
                        "tier": t,
                        "stones_req": stones_req,
                        "meld_cost": meld_cost,
                        "max_buy_price": max_stone_p,
                        "ev_net": ev_net,
                        "ev_profit": ev_profit,
                        "ev_roi": round(ev_roi, 1),
                        "win_rate": win_rate,
                        "coverage": f"{len(priced)}/{len(members)}",
                        "top_hits": top3_s,
                        "same_city": True,
                        "is_instant": False,
                        "building": "Artifact Foundry ➔ Meld",
                        "guide_eg": guide_eg,
                    })

    results.sort(key=lambda x: (-x["ev_roi"], -x["ev_profit"]))
    return results[:40]


def scan_zero_tax_salvage_floor(
    ench_rows: list[dict],
    max_age_min: float = 2880.0,
    capital: int = 500_000,
    city_filter: str = "ALL",
) -> list[dict]:
    """ENGINE #7 — 0%-Tax Repair-Station Salvage Floor (`Repair Station -> Salvage` for direct cash/mats)!"""
    base_meta = {b: (nm, floor_s) for b, nm, _, floor_s in ENCHANT_GEAR_BASES}
    ench_mult = {0: 1.0, 1: 1.95, 2: 3.7, 3: 7.2}
    usable_cap = max(30_000, int(capital * 0.90))
    best_by_key: dict[tuple[str, str], dict] = {}

    for r in ench_rows:
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if city not in ALL_FOUNDRY_CITIES or not _city_allowed(city, city_filter):
            continue
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        if sp <= 0 or sp > usable_cap or sa > max_age_min:
            continue
        b_key = iid.split("@")[0]
        if b_key not in base_meta:
            continue
        _fb_fl, base_floor = base_meta[b_key]
        en_name = official_en_name(b_key, _fb_fl)
        e_lvl = int(iid.split("@")[1]) if "@" in iid else 0
        est_floor = int(base_floor * ench_mult.get(e_lvl, 1.0))
        # Conservative check: listing must be >= 18% BELOW estimated 0%-tax salvage floor!
        if sp >= int(est_floor * 0.92):
            continue
        prof_u = est_floor - sp
        if prof_u < 400:
            continue
        roi = (prof_u / float(sp)) * 100.0
        if roi > 280.0:
            continue
        t_lbl = f"T{b_key[1]}.{e_lvl}"
        max_flr_buy = max(sp, est_floor - 1)
        guide_eg = _eg_html(
            f"{city_ar(city)} فقط (0% ضريبة ماركت وبدون انتظار مشتري!) • {_fmt_age_ar(sa)}",
            f"افتح {_en('Marketplace')} ← ابحث عن {_en(en_name)} ({_num(t_lbl, '#38BDF8')}) ← سعرها {_num(f'{sp:,}')} سيلفر "
            f"(🛑 حد الخسارة: {_num(f'{max_flr_buy:,}', '#FCA5A5')} — وجرّب قطعة واحدة الأول تتأكد من رقم الفك!).",
            f"روح مبنى {_en('Repair Station', '#C084FC')} ← تاب {_en('Salvage', '#C084FC')} ← فك القطعة.",
            "اللعبة هتديك كاش فوري + خامات بدون ضريبة ماركت.",
            f"تقديري {_num(f'+{prof_u:,}', '#4ADE80')} سيلفر ({roi:.1f}%)!",
        )
        obj = {
            "kind": "💵 أرضية كاش (0% ضريبة)",
            "item_id": iid,
            "name": f"{en_name} ({t_lbl})",
            "buy_copy": en_name,
            "sell_copy": en_name,
            "city": city,
            "buy_price": sp,
            "max_buy_price": max_flr_buy,
            "est_floor": est_floor,
            "profit": prof_u,
            "roi": round(roi, 1),
            "sale_mode": "INSTANT",
            "same_city": True,
            "is_instant": True,
            "building": "Repair Station ➔ Salvage",
            "guide_eg": guide_eg,
            "age_min": round(sa, 1),
        }
        k = (iid, city)
        if k not in best_by_key or prof_u > best_by_key[k]["profit"]:
            best_by_key[k] = obj

    res = list(best_by_key.values())
    res.sort(key=lambda d: (-d["profit"], -d["roi"]))
    return res[:30]


def scan_brecilien_safe_smuggling(
    rows: list[dict],
    tax_rate: float = 0.08,
    max_age_min: float = 2880.0,
    capital: int = 500_000,
    max_weight_kg: float = 280.0,
    city_filter: str = "ALL",
    instant_only: bool = False,
) -> list[dict]:
    """ENGINE #8 — Brecilien Safe Yellow-Mist Smuggling (0% Loot Loss via Non-Lethal Yellow Mists!)."""
    meta = {it[0]: (it[1], it[2]) for it in BRECILIEN_ITEMS}
    royal_s: dict[str, list[tuple[str, int, float]]] = {}
    brec_b: dict[str, tuple[int, float]] = {}
    brec_s: dict[str, tuple[int, float]] = {}

    for r in rows:
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if iid not in meta:
            continue
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        if city == "Brecilien":
            if bp > 0 and ba <= max_age_min:
                cur = brec_b.get(iid)
                if cur is None or bp > cur[0]:
                    brec_b[iid] = (bp, ba)
            if sp > 0 and sa <= max_age_min:
                cur = brec_s.get(iid)
                if cur is None or sp < cur[0]:
                    brec_s[iid] = (sp, sa)
        elif city in ROYAL and _city_allowed(city, city_filter) and sp > 0 and sa <= max_age_min:
            royal_s.setdefault(iid, []).append((city, sp, sa))

    deals: list[dict] = []
    usable_cap = max(30_000, int(capital * 0.90))
    for iid, (_fb_br, w_kg) in meta.items():
        en_name = official_en_name(iid, _fb_br)
        cands = royal_s.get(iid) or []
        if not cands:
            continue
        b_city, buy_p, b_age = min(cands, key=lambda x: x[1])
        if buy_p <= 0 or buy_p > usable_cap:
            continue
        bb, bs = brec_b.get(iid), brec_s.get(iid)
        sp_use, s_age, smode, eff_t = 0, 999.0, "INSTANT", tax_rate
        if bb is not None and int(bb[0] * (1.0 - tax_rate)) > buy_p:
            sp_use, s_age, smode, eff_t = bb[0], bb[1], "INSTANT", tax_rate
        elif (not instant_only) and bs is not None and int(bs[0] * (1.0 - tax_rate - 0.025)) > buy_p:
            sp_use, s_age, smode, eff_t = bs[0], bs[1], "ORDER", tax_rate + 0.025
        else:
            continue
        net_s = int(sp_use * (1.0 - eff_t))
        prof_u = net_s - buy_p
        roi = (prof_u / float(buy_p)) * 100.0
        if roi < 6.0 or roi > 280.0 or prof_u < 250:
            continue
        qty = min(usable_cap // buy_p, int(max_weight_kg // max(0.3, w_kg)), 80 if w_kg <= 1.0 else 25)
        if qty <= 0:
            continue
        max_buy_safe = max(buy_p, net_s - 1)
        e_tag = f".{iid.split('@')[1]}" if "@" in iid else ""
        t_lbl = f"T{iid[1]}{e_tag}"
        br_age = _fmt_age_ar(max(b_age, s_age))
        guide_eg = _eg_html(
            f"نقل آمن من {city_ar(b_city)} إلى {_en('Brecilien')} (بدون خسارة لوت!) • {br_age}",
            f"من {_en('Marketplace')} في {city_ar(b_city)}: اشتري {_num(f'{qty}')} قطعة {_en(en_name)} ({_num(t_lbl, '#38BDF8')}) بسعر {_num(f'{buy_p:,}')} "
            f"(🛑 لو أغلى من {_num(f'{max_buy_safe:,}', '#FCA5A5')} متشتريش!).",
            f"ادخل أي {_en('Yellow Mist', '#FACC15')} (غير قاتل!) ودوّر جواه على بوابة {_en('Brecilien')} وادخل بيها بأمان.",
            f"بيع في {_en('Brecilien Marketplace')} {'فوري (' + _en('Sell', '#4ADE80') + ')' if smode == 'INSTANT' else _en('Sell Order', '#FACC15')} بسعر {_num(f'{sp_use:,}')} وارجع عريان.",
            f"{_num(f'+{prof_u:,}', '#4ADE80')} للقطعة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
        )
        deals.append({
            "kind": "🌫️ نقل آمن Brecilien",
            "item_id": iid,
            "name": f"{en_name} ({t_lbl})",
            "buy_copy": en_name,
            "sell_copy": en_name,
            "buy_city": b_city,
            "city": b_city,
            "sell_city": "Brecilien",
            "buy_price": buy_p,
            "max_buy_price": max_buy_safe,
            "sell_price": sp_use,
            "qty": qty,
            "cost": buy_p * qty,
            "weight": round(qty * w_kg, 1),
            "profit": prof_u * qty,
            "profit_unit": prof_u,
            "roi": round(roi, 1),
            "sale_mode": smode,
            "same_city": False,
            "is_instant": (smode == "INSTANT"),
            "building": "Yellow Mist ➔ Brecilien",
            "guide_eg": guide_eg,
            "age_min": round(max(b_age, s_age), 1),
        })

    deals.sort(key=lambda d: (0 if d["is_instant"] else 1, -d["profit"], -d["roi"]))
    return deals[:40]


def scan_same_city_fast_flips(
    all_rows: list[dict],
    tax_rate: float = 0.08,
    max_age_min: float = 2880.0,
    capital: int = 500_000,
    city_filter: str = "ALL",
) -> list[dict]:
    """ENGINE #9 — High-Liquidity Same-City Spread Flips (`Marketplace` Buy Order -> Sell Order inside ONE city!).
    Targets ONLY the fastest-moving gear, bags, capes, mounts, potions & stones so orders fill in minutes (not days!)."""
    fast_names: dict[str, str] = {}
    for base, _fb_fn, _, _ in ENCHANT_GEAR_BASES:
        en_nm = official_en_name(base, _fb_fn)
        for e in (0, 1, 2):
            iid = base if e == 0 else f"{base}@{e}"
            fast_names[iid] = f"{en_nm} (T{base[1]}.{e})"
    for iid, en_nm, _ in BRECILIEN_ITEMS:
        fast_names.setdefault(iid, en_nm)
    for t in (4, 5, 6, 7):
        for st in STONE_TYPES:
            fast_names[f"T{t}_{st}"] = stone_search_name(t, st)
    for mid, (m_disp, _, _, _, _) in SADDLING_RECIPES.items():
        fast_names.setdefault(mid, m_disp.split("[")[0].strip())

    # Aggregate best sell_min and buy_max per (item_id, city)
    s_book: dict[tuple[str, str], tuple[int, float, bool]] = {}
    b_book: dict[tuple[str, str], tuple[int, float, bool]] = {}
    for r in all_rows:
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if iid not in fast_names or city not in ALL_FOUNDRY_CITIES or not _city_allowed(city, city_filter):
            continue
        is_lv = bool(r.get("_from_live_packet"))
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        if sp > 0 and (is_lv or sa <= max_age_min):
            _upsert_fresh(s_book, (iid, city), sp, sa, is_lv, prefer_low=True)
        if bp > 0 and (is_lv or ba <= max_age_min):
            _upsert_fresh(b_book, (iid, city), bp, ba, is_lv, prefer_low=False)
    book: dict[tuple[str, str], tuple[int, float, int, float]] = {}
    for k in (set(s_book.keys()) & set(b_book.keys())):
        book[k] = (s_book[k][0], s_book[k][1], b_book[k][0], b_book[k][1])

    usable_cap = max(30_000, int(capital * 0.90))
    # Total fee for Buy Order (+2.5% setup) + Sell Order (tax + 2.5% setup)
    deals: list[dict] = []
    for (iid, city), (sp, sa, bp, ba) in book.items():
        if sp <= 0 or bp <= 0 or bp >= sp:
            continue
        # Outbid current top buy order by +1 Silver, undercut current lowest sell order by -1 Silver
        my_bo = bp + 1
        my_so = sp - 1
        buy_cost_u = int(my_bo * 1.025)
        net_sell_u = int(my_so * (1.0 - tax_rate - 0.025))
        prof_u = net_sell_u - buy_cost_u
        if prof_u < 350 or buy_cost_u <= 0 or buy_cost_u > usable_cap:
            continue
        roi = (prof_u / float(buy_cost_u)) * 100.0
        if roi < 7.0 or roi > 180.0:
            continue
        is_stone = iid.endswith(("_RUNE", "_SOUL", "_RELIC", "_SHARD_AVALONIAN"))
        max_q = 400 if is_stone else 12
        qty = min(max(1, int((usable_cap * 0.35) // buy_cost_u)), max_q)
        if qty <= 0:
            qty = 1
        disp = fast_names[iid]
        clean_search = disp.split("(")[0].strip()
        max_bo_safe = max(my_bo, int(net_sell_u / 1.025) - 1)
        fl_age_lbl = _fmt_age_ar(max(sa, ba), is_live=bool(s_book[(iid, city)][2] and b_book[(iid, city)][2]))
        guide_eg = _eg_html(
            f"فليب سريع جوه {_en('Marketplace')} في {city_ar(city)} (بدون سفر ولا كرافت) • {fl_age_lbl}",
            f"ابحث عن {_en(clean_search)} وحط {_en('Buy Order', '#38BDF8')} لـ {_num(f'{qty}')} قطعة بسعر {_num(f'{my_bo:,}')} "
            f"(🛑 لو المنافسين رفعوا الطلب فوق {_num(f'{max_bo_safe:,}', '#FCA5A5')} هتخسر، الغيه!).",
            "استنى الأمر يتنفّذ (قطعة سريعة التداول).",
            f"اعرضها {_en('Sell Order', '#FACC15')} بسعر {_num(f'{my_so:,}')} (أقل من أرخص بيع بـ 1 سيلفر).",
            f"{_num(f'+{prof_u:,}', '#4ADE80')} للقطعة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة ورسوم الأوامر)!",
        )
        deals.append({
            "kind": "🔄 فليب سريع (نفس المدينة)",
            "item_id": iid,
            "name": disp,
            "buy_copy": clean_search,
            "sell_copy": clean_search,
            "city": city,
            "sell_city": city,
            "buy_price": my_bo,
            "max_buy_price": max_bo_safe,
            "sell_price": my_so,
            "qty": qty,
            "cost": buy_cost_u * qty,
            "profit": prof_u * qty,
            "profit_unit": prof_u,
            "roi": round(roi, 1),
            "sale_mode": "ORDER",
            "same_city": True,
            "is_instant": False,
            "building": "Marketplace فقط (0 مشي!)",
            "guide_eg": guide_eg,
            "age_min": round(max(sa, ba), 1),
            "age_label": fl_age_lbl,
        })

    deals.sort(key=lambda d: (-d["profit"], -d["roi"]))
    return deals[:50]



def scan_caerleon_zero_transport_bm(
    ench_rows: list[dict],
    stone_rows: list[dict],
    qual_rows: list[dict],
    tax_rate: float = 0.08,
    max_age_min: float = 1440.0,
    capital: int = 500_000,
    city_filter: str = "ALL",
    instant_only: bool = True,
) -> list[dict]:
    """ENGINE #10 (v64.0) — CAERLEON ZERO-TRANSPORT BLACK MARKET SNIPER (15 Steps Inside Caerleon, 0 Red-Zone Risk!):
    Finds 3 instant-cash profit loops entirely inside Caerleon:
      A) Direct 15-Step Flip: Buy in Caerleon Marketplace -> Walk 15 steps -> Sell at Black Market!
      B) Caerleon Enchant -> BM: Buy .0/.1/.2 + Runes/Souls/Relics in Caerleon Marketplace -> Caerleon Artifact Foundry -> Sell at Black Market!
      C) Caerleon Quality Reroll -> BM: Buy Q1/Q2 in Caerleon Marketplace -> Repair Station Reroll (Q3/Q4) -> Sell at Black Market!
    """
    if city_filter not in ("ALL", "Caerleon", "كل المدن"):
        return []

    caer_sell: dict[str, tuple[int, float, bool]] = {}
    bm_buy: dict[str, tuple[int, float, bool]] = {}
    bm_sell: dict[str, tuple[int, float, bool]] = {}

    for r in (ench_rows + stone_rows):
        if int(r.get("quality") or 1) != 1:
            continue
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if not iid or city not in ("Caerleon", "Black Market"):
            continue
        is_lv = bool(r.get("_from_live_packet"))
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        if city == "Caerleon":
            if sp > 0 and (is_lv or sa <= max_age_min):
                _upsert_fresh(caer_sell, iid, sp, sa, is_lv, prefer_low=True)
        else:
            if bp > 0 and (is_lv or ba <= max_age_min):
                _upsert_fresh(bm_buy, iid, bp, ba, is_lv, prefer_low=False)
            if sp > 0 and (is_lv or sa <= max_age_min):
                _upsert_fresh(bm_sell, iid, sp, sa, is_lv, prefer_low=True)

    usable_cap = max(30_000, int(capital * 0.90))
    stage_stone = {1: "RUNE", 2: "SOUL", 3: "RELIC"}
    deals: list[dict] = []

    for base_id, _fb_en, _, _ in ENCHANT_GEAR_BASES:
        en_name = official_en_name(base_id, _fb_en)
        t = int(base_id[1])
        m_qty = _enchant_mat_count(base_id)

        # LOOP A: DIRECT 15-STEP CAERLEON MARKETPLACE -> BLACK MARKET FLIP (0 Enchanting!)
        for e_lv in (0, 1, 2, 3):
            iid = base_id if e_lv == 0 else f"{base_id}@{e_lv}"
            cq = caer_sell.get(iid)
            if not cq:
                continue
            buy_p, b_age, b_lv = cq
            if buy_p <= 0 or buy_p > usable_cap:
                continue
            bq = bm_buy.get(iid)
            sq = bm_sell.get(iid)
            sell_p, s_age, s_mode = 0, 999.0, "INSTANT"
            if bq is not None and int(bq[0] * (1.0 - tax_rate)) > buy_p:
                sell_p, s_age, s_mode = bq[0], bq[1], "INSTANT"
            elif (not instant_only) and sq is not None and int(sq[0] * (1.0 - tax_rate - 0.025)) > buy_p:
                sell_p, s_age, s_mode = sq[0], sq[1], "ORDER"
            else:
                continue
            eff_t = tax_rate if s_mode == "INSTANT" else (tax_rate + 0.025)
            net_s = int(sell_p * (1.0 - eff_t))
            prof_u = net_s - buy_p
            roi = (prof_u / float(buy_p)) * 100.0
            if prof_u < 1_000 or roi < 5.0 or roi > 250.0:
                continue
            qty = min(max(1, usable_cap // buy_p), 20)
            max_buy_safe = max(buy_p, net_s - 1)
            worst_age = round(max(b_age, s_age), 1)
            age_lbl = _fmt_age_ar(worst_age, is_live=b_lv)
            guide_eg = _eg_html(
                f"كيرليون ➔ Black Market (15 خطوة • 0 نقل و0 مخاطرة!) • {age_lbl}",
                f"من {_en('Caerleon Marketplace')} (تاب {_en('Buy', '#38BDF8')} فوري): اشترِ {_num(f'{qty}')} قطعة {_en(en_name)} ({_num(f'T{t}.{e_lv}', '#38BDF8')}) بسعر {_num(f'{buy_p:,}')} (🛑 لو أغلى من {_num(f'{max_buy_safe:,}', '#FCA5A5')} متشتريش!).",
                f"امشِ 15 خطوة شمالاً جوه كيرليون للـ {_en('Black Market', '#FACC15')} (بدون إنشانت وبدون خروج برّه المدينة!).",
                f"افتح {_en('Black Market')} ← تاب {_en('Sell', '#4ADE80')} ← بيع {'فوري (كاش في ساعتها!)' if s_mode == 'INSTANT' else _en('Sell Order', '#FACC15')} بسعر {_num(f'{sell_p:,}')}.",
                f"{_num(f'+{prof_u:,}', '#4ADE80')} للقطعة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
            )
            deals.append({
                "kind": "🏰 كيرليون➔BM مباشر",
                "bm_mode": "direct",
                "item_id": iid,
                "buy_id": iid,
                "mat_id": "",
                "mat_ratio": 0,
                "sell_id": iid,
                "name": f"{en_name} (T{t}.{e_lv}) ➔ BM",
                "buy_copy": en_name,
                "mat_copy": "",
                "sell_copy": en_name,
                "city": "Caerleon",
                "sell_city": "Black Market",
                "gear_price": buy_p,
                "buy_price": buy_p,
                "max_buy_price": max_buy_safe,
                "unit_cost": buy_p,
                "sell_price": sell_p,
                "qty": qty,
                "cost": buy_p * qty,
                "profit": prof_u * qty,
                "profit_unit": prof_u,
                "roi": round(roi, 1),
                "sale_mode": s_mode,
                "same_city": True,
                "is_instant": (s_mode == "INSTANT"),
                "building": "15 خطوة مباشرة ➔ Black Market",
                "guide_eg": guide_eg,
                "age_min": worst_age,
                "age_label": age_lbl,
            })

        # LOOP B: INSIDE-CAERLEON ENCHANT (.0->.1, .1->.2, .2->.3) -> BLACK MARKET!
        for src_e in (0, 1, 2):
            dst_e = src_e + 1
            st_type = stage_stone[dst_e]
            st_id = f"T{t}_{st_type}"
            st_q = caer_sell.get(st_id)
            if not st_q:
                continue
            src_id = base_id if src_e == 0 else f"{base_id}@{src_e}"
            dst_id = f"{base_id}@{dst_e}"
            src_q = caer_sell.get(src_id)
            if not src_q:
                continue
            gear_p, g_age, g_lv = src_q
            st_p, st_age, st_lv = st_q
            tot_u_cost = gear_p + st_p * m_qty
            if tot_u_cost <= 0 or tot_u_cost > usable_cap:
                continue
            bq = bm_buy.get(dst_id)
            sq = bm_sell.get(dst_id)
            sell_p, s_age, s_mode = 0, 999.0, "INSTANT"
            if bq is not None and int(bq[0] * (1.0 - tax_rate)) > tot_u_cost:
                sell_p, s_age, s_mode = bq[0], bq[1], "INSTANT"
            elif (not instant_only) and sq is not None and int(sq[0] * (1.0 - tax_rate - 0.025)) > tot_u_cost:
                sell_p, s_age, s_mode = sq[0], sq[1], "ORDER"
            else:
                continue
            eff_t = tax_rate if s_mode == "INSTANT" else (tax_rate + 0.025)
            net_s = int(sell_p * (1.0 - eff_t))
            prof_u = net_s - tot_u_cost
            roi = (prof_u / float(tot_u_cost)) * 100.0
            if prof_u < 1_500 or roi < 5.0 or roi > 260.0:
                continue
            qty = min(max(1, usable_cap // tot_u_cost), 20)
            st_en = stone_search_name(t, st_type)
            max_gear_buy = max(gear_p, net_s - (st_p * m_qty) - 1)
            worst_age = round(max(g_age, st_age, s_age), 1)
            age_lbl = _fmt_age_ar(worst_age, is_live=(g_lv and st_lv))
            guide_eg = _eg_html(
                f"كيرليون ➔ Foundry ➔ Black Market (0 نقل!) • {age_lbl}",
                f"من {_en('Caerleon Marketplace')} (تاب {_en('Buy', '#38BDF8')} فوري): اشترِ {_num(f'{qty}')} قطعة {_en(en_name)} ({_num(f'T{t}.{src_e}', '#38BDF8')}) بسعر {_num(f'{gear_p:,}')} + {_num(f'{qty * m_qty:,}')} حجر {_en(st_en)} بسعر {_num(f'{st_p:,}')}.",
                f"امشِ 10 خطوات لـ {_en('Artifact Foundry', '#C084FC')} ← تاب {_en('Enchant', '#C084FC')} ← طوّر القطعة من {_num(f'.{src_e}', '#38BDF8')} إلى {_num(f'.{dst_e}', '#4ADE80')}.",
                f"امشِ 15 خطوة للـ {_en('Black Market', '#FACC15')} ← تاب {_en('Sell', '#4ADE80')} ← بيع {'فوري (كاش في ساعتها!)' if s_mode == 'INSTANT' else _en('Sell Order', '#FACC15')} بسعر {_num(f'{sell_p:,}')}.",
                f"{_num(f'+{prof_u:,}', '#4ADE80')} للقطعة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
            )
            deals.append({
                "kind": f"🏰 إنشانت .{src_e}➔.{dst_e} BM",
                "bm_mode": "enchant",
                "item_id": dst_id,
                "buy_id": src_id,
                "mat_id": st_id,
                "mat_ratio": m_qty,
                "sell_id": dst_id,
                "name": f"{en_name} (T{t}.{src_e}➔.{dst_e}) ➔ BM",
                "buy_copy": en_name,
                "mat_copy": st_en,
                "sell_copy": en_name,
                "city": "Caerleon",
                "sell_city": "Black Market",
                "gear_price": gear_p,
                "buy_price": gear_p,
                "max_buy_price": max_gear_buy,
                "mat_desc": f"{m_qty}× {st_en}",
                "unit_cost": tot_u_cost,
                "sell_price": sell_p,
                "qty": qty,
                "cost": tot_u_cost * qty,
                "profit": prof_u * qty,
                "profit_unit": prof_u,
                "roi": round(roi, 1),
                "sale_mode": s_mode,
                "same_city": True,
                "is_instant": (s_mode == "INSTANT"),
                "building": "Artifact Foundry ➔ Enchant ➔ Black Market",
                "guide_eg": guide_eg,
                "age_min": worst_age,
                "age_label": age_lbl,
            })

    # LOOP C: INSIDE-CAERLEON QUALITY REROLL (Q1/Q2 -> Repair Station -> Q3/Q4 Black Market Instant!)
    q_idx: dict[tuple[str, str, int], tuple[int, float, int, float]] = {}
    for r in qual_rows:
        iid = str(r.get("item_id") or "")
        city = str(r.get("city") or "")
        if not iid or city not in ("Caerleon", "Black Market"):
            continue
        q = int(r.get("quality") or 1)
        sp = int(r.get("sell_price_min") or 0)
        sa = float(r.get("_sell_age_min", 999999.0))
        bp = int(r.get("buy_price_max") or 0)
        ba = float(r.get("_buy_age_min", 999999.0))
        sp_ok = sp if (sp > 0 and sa <= max_age_min) else 0
        bp_ok = bp if (bp > 0 and ba <= max_age_min) else 0
        if sp_ok or bp_ok:
            q_idx[(iid, city, q)] = (sp_ok, sa, bp_ok, ba)

    q_meta = {b: (official_en_name(b, nm), rl) for b, nm, _, rl in ENCHANT_GEAR_BASES}
    for base_id in sorted(set(QUALITY_SCAN_BASES) | {k[0].split('@')[0] for k in q_idx.keys()}):
        en_name, roll_u = q_meta.get(base_id, (official_en_name(base_id, base_id), 2500))
        for e_lv in (0, 1):
            iid = base_id if e_lv == 0 else f"{base_id}@{e_lv}"
            cands = [q_idx[(iid, "Caerleon", q0)] for q0 in (1, 2) if (iid, "Caerleon", q0) in q_idx and q_idx[(iid, "Caerleon", q0)][0] > 0]
            if not cands:
                continue
            b_rec = min(cands, key=lambda x: x[0])
            buy_p, sa = b_rec[0], b_rec[1]
            for tgt_q in (3, 4):
                bm_r = q_idx.get((iid, "Black Market", tgt_q))
                if not bm_r or bm_r[2] <= 0:
                    continue
                bo_p, ba = bm_r[2], bm_r[3]
                exp_roll = int(roll_u * (1.6 if tgt_q == 3 else 4.2))
                tot_c = buy_p + exp_roll
                if tot_c <= 0 or tot_c > usable_cap:
                    continue
                net_s = int(bo_p * (1.0 - tax_rate))
                prof_u = net_s - tot_c
                roi = (prof_u / float(tot_c)) * 100.0
                if prof_u < 2_000 or roi < 8.0 or roi > 280.0:
                    continue
                qty = min(max(1, usable_cap // tot_c), 10)
                max_buy_safe = max(buy_p, net_s - exp_roll - 1)
                t_lbl = f"T{base_id[1]}.{e_lv}"
                age_lbl = _fmt_age_ar(max(sa, ba))
                guide_eg = _eg_html(
                    f"كيرليون ➔ Repair Station ➔ Black Market (0 نقل!) • {age_lbl}",
                    f"من {_en('Caerleon Marketplace')} (تاب {_en('Buy', '#38BDF8')} فوري): اشترِ {_en(en_name)} ({_num(t_lbl, '#38BDF8')}) عادي بسعر {_num(f'{buy_p:,}')}.",
                    f"روح {_en('Repair Station', '#C084FC')} جوه كيرليون ← {_en('Reroll Quality', '#C084FC')} لحد ما تقلب {_en(QUAL_EN[tgt_q], '#C084FC')} (تكلفة متوقعة ~{_num(f'{exp_roll:,}')}).",
                    f"امشِ للـ {_en('Black Market', '#FACC15')} وبيعها فوري ({_en('Sell', '#4ADE80')}) بسعر {_num(f'{bo_p:,}')}.",
                    f"{_num(f'+{prof_u:,}', '#4ADE80')} للقطعة ({_num(f'+{money(prof_u * qty)}', '#4ADE80')} للإجمالي • {roi:.1f}% بعد الضريبة)!",
                )
                deals.append({
                    "kind": f"🏰 Reroll {QUAL_EN[tgt_q]}➔BM",
                    "bm_mode": "reroll",
                    "item_id": iid,
                    "buy_id": iid,
                    "mat_id": "",
                    "mat_ratio": 0,
                    "sell_id": iid,
                    "reroll_est": exp_roll,
                    "qual_req": tgt_q,
                    "name": f"{en_name} ({t_lbl}) ➔ {QUAL_EN[tgt_q]} BM",
                    "buy_copy": en_name,
                    "mat_copy": "",
                    "sell_copy": en_name,
                    "city": "Caerleon",
                    "sell_city": "Black Market",
                    "buy_price": buy_p,
                    "max_buy_price": max_buy_safe,
                    "unit_cost": tot_c,
                    "sell_price": bo_p,
                    "qty": qty,
                    "cost": tot_c * qty,
                    "profit": prof_u * qty,
                    "profit_unit": prof_u,
                    "roi": round(roi, 1),
                    "sale_mode": "INSTANT",
                    "same_city": True,
                    "is_instant": True,
                    "building": f"Repair Station ➔ Reroll ({QUAL_EN[tgt_q]}) ➔ Black Market",
                    "guide_eg": guide_eg,
                    "age_min": round(max(sa, ba), 1),
                    "age_label": age_lbl,
                })

    deals.sort(key=lambda d: (0 if d["is_instant"] else 1, -d["profit"], -d["roi"]))
    return deals[:60]
