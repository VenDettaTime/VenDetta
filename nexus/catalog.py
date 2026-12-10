"""Catalog of Royal Cities, Fastest Safe City Routes, Resources, Refining, and Crafting Recipes."""

# Exact clockwise safe Royal Ring order (Blue/Yellow zones only, zero Red Zone risk)
ROYAL_RING = ["Fort Sterling", "Lymhurst", "Bridgewatch", "Martlock", "Thetford"]
ROYAL = ["Bridgewatch", "Martlock", "Thetford", "Fort Sterling", "Lymhurst"]

def shortest_safe_path(start_city: str, end_city: str) -> list[str]:
    """Returns the shortest safe sequence of Royal Cities between start_city and end_city."""
    if not start_city or not end_city or start_city not in ROYAL_RING or end_city not in ROYAL_RING:
        return [c for c in (start_city, end_city) if c]
    if start_city == end_city:
        return [start_city]

    n = len(ROYAL_RING)
    i = ROYAL_RING.index(start_city)
    j = ROYAL_RING.index(end_city)

    # Clockwise path
    cw = [ROYAL_RING[i]]
    k = i
    while k != j:
        k = (k + 1) % n
        cw.append(ROYAL_RING[k])

    # Counter-clockwise path
    ccw = [ROYAL_RING[i]]
    k = i
    while k != j:
        k = (k - 1) % n
        ccw.append(ROYAL_RING[k])

    return cw if len(cw) <= len(ccw) else ccw

def format_safe_route(start_city: str, end_city: str) -> str:
    """Clean, uncluttered city-to-city fastest safe route string."""
    path = shortest_safe_path(start_city, end_city)
    if len(path) <= 1:
        return f"نفس المدينة ({start_city})"
    return " ➔ ".join(path)

def format_multi_leg_route(cities_seq: list[str]) -> str:
    """Builds a clean shortest path across multiple stops (e.g., Buy -> Craft/Refine -> Sell)."""
    cleaned = [c for c in cities_seq if c in ROYAL_RING]
    if not cleaned:
        return ""
    full = [cleaned[0]]
    for nxt in cleaned[1:]:
        if nxt == full[-1]:
            continue
        seg = shortest_safe_path(full[-1], nxt)
        full.extend(seg[1:])
    return " ➔ ".join(full)


# Verified Fastest Safe (Blue/Yellow) Map-by-Map Routes between adjacent Royal Cities
# Also supports user customization via data/routes.json
ADJACENT_SAFE_MAPS = {
    ("Fort Sterling", "Lymhurst"): ["Mawar Gorge", "Pen Gent", "Rowanwood", "Inis Mon", "Aspenwood", "Yew Wood"],
    ("Lymhurst", "Bridgewatch"): ["Ferndell", "Willow Wood", "Spindlewood", "Longshadow Plain", "Snapshaft Trough", "Lazygrass Plain"],
    ("Bridgewatch", "Martlock"): ["Smoothfloor Cleft", "Vixen Tor", "Croker Hill", "Bellever Tor", "Eldon Hill"],
    ("Martlock", "Thetford"): ["Mase Knoll", "Brent Knoll", "Slimehag", "Nightcreak Marsh", "Willowsigh Marsh"],
    ("Thetford", "Fort Sterling"): ["Gwan Gorge", "Windripple Fen", "Drownhorse Basin", "Pen Fenair", "Pen Garn", "Pen Gent"],
}

def _load_custom_routes():
    import json
    from pathlib import Path
    try:
        p = Path(__file__).resolve().parent.parent / "data" / "routes.json"
        if p.exists():
            raw = json.loads(p.read_text(encoding="utf-8"))
            for k, v in raw.items():
                if "->" in k and isinstance(v, list):
                    a, b = [x.strip() for x in k.split("->", 1)]
                    ADJACENT_SAFE_MAPS[(a, b)] = v
    except Exception:
        pass

_load_custom_routes()

def _maps_between_adjacent(c1: str, c2: str) -> list[str]:
    if (c1, c2) in ADJACENT_SAFE_MAPS:
        return list(ADJACENT_SAFE_MAPS[(c1, c2)])
    if (c2, c1) in ADJACENT_SAFE_MAPS:
        return list(reversed(ADJACENT_SAFE_MAPS[(c2, c1)]))
    return []

def shortest_safe_map_list(start_city: str, end_city: str) -> list[str]:
    """Returns full ordered list including cities and exact intermediate Blue/Yellow map names."""
    city_path = shortest_safe_path(start_city, end_city)
    if len(city_path) <= 1:
        return city_path
    full = [city_path[0]]
    for a, b in zip(city_path, city_path[1:]):
        full.extend(_maps_between_adjacent(a, b))
        full.append(b)
    return full

def format_safe_map_route(start_city: str, end_city: str) -> str:
    """Clean city-to-city fastest safe route string (Cities only)."""
    return format_safe_route(start_city, end_city)

def format_multi_leg_map_route(cities_seq: list[str]) -> str:
    """Clean multi-stop city-to-city fastest safe route string (Cities only)."""
    res = format_multi_leg_route(cities_seq)
    if res and " ➔ " not in res:
        return f"نفس المدينة ({res})"
    return res

RESOURCES = {
    "leather": ("HIDE", "LEATHER", "Martlock", "Leather (Martlock Bonus)"),
    "cloth": ("FIBER", "CLOTH", "Lymhurst", "Cloth (Lymhurst Bonus)"),
    "metal": ("ORE", "METALBAR", "Thetford", "Metal Bar (Thetford Bonus)"),
    "planks": ("WOOD", "PLANKS", "Fort Sterling", "Planks (Fort Sterling Bonus)"),
    "stone": ("ROCK", "STONEBLOCK", "Bridgewatch", "Stone Block (Bridgewatch Bonus)"),
}

ROYAL_BONUS_NO_FOCUS = 0.367
ROYAL_BONUS_WITH_FOCUS = 0.539

# Crafting Bonus Return Rates in Royal Bonus City
CRAFT_BONUS_NO_FOCUS = 0.248
CRAFT_BONUS_WITH_FOCUS = 0.479

REFINING_RECIPE = {3: (2, 2), 4: (2, 3), 5: (3, 4), 6: (4, 5), 7: (5, 6), 8: (5, 7)}
TIER_WEIGHT = {2: 0.23, 3: 0.34, 4: 0.51, 5: 0.76, 6: 1.14, 7: 1.71, 8: 2.56}

# Verified Albion Online Mount Carry Capacities (Normal Quality base load)
MOUNTS = {
    "Transport Ox T8 (3,657 kg)": 3657,
    "Transport Ox T7 (3,058 kg)": 3058,
    "Transport Ox T6 (2,577 kg)": 2577,
    "Transport Ox T5 (2,204 kg)": 2204,
    "Transport Ox T4 (1,934 kg)": 1934,
    "Elite Winter Bear (3,090 kg)": 3090,
    "Saddled Direbear (3,090 kg)": 3090,
    "Elite Bighorn Ram (2,278 kg)": 2278,
    "Grizzly Bear (2,249 kg)": 2249,
    "Elite Wild Boar (1,808 kg)": 1808,
    "Saddled Direboar (1,446 kg)": 1446,
    "Transport Mammoth (25,735 kg)": 25735,
}

EXACT_EN_NAMES = {
    "HIDE": {2: "Rugged Hide", 3: "Thin Hide", 4: "Medium Hide", 5: "Heavy Hide", 6: "Robust Hide", 7: "Thick Hide", 8: "Resilient Hide"},
    "LEATHER": {2: "Stiff Leather", 3: "Thick Leather", 4: "Worked Leather", 5: "Cured Leather", 6: "Hardened Leather", 7: "Reinforced Leather", 8: "Fortified Leather"},
    "FIBER": {2: "Cotton", 3: "Flax", 4: "Hemp", 5: "Skyflower", 6: "Amberleaf Cotton", 7: "Sunflax", 8: "Ghost Hemp"},
    "CLOTH": {2: "Simple Cloth", 3: "Neat Cloth", 4: "Fine Cloth", 5: "Ornate Cloth", 6: "Lavish Cloth", 7: "Opulent Cloth", 8: "Baroque Cloth"},
    "ORE": {2: "Copper Ore", 3: "Tin Ore", 4: "Iron Ore", 5: "Titanium Ore", 6: "Runite Ore", 7: "Meteorite Ore", 8: "Adamantium Ore"},
    "METALBAR": {2: "Copper Bar", 3: "Bronze Bar", 4: "Steel Bar", 5: "Titanium Steel Bar", 6: "Runite Steel Bar", 7: "Meteorite Steel Bar", 8: "Adamantium Steel Bar"},
    "WOOD": {2: "Birch Logs", 3: "Chestnut Logs", 4: "Pine Logs", 5: "Cedar Logs", 6: "Bloodoak Logs", 7: "Ashenbark Logs", 8: "Whitewood Logs"},
    "PLANKS": {2: "Birch Planks", 3: "Chestnut Planks", 4: "Pine Planks", 5: "Cedar Planks", 6: "Bloodoak Planks", 7: "Ashenbark Planks", 8: "Whitewood Planks"},
    "ROCK": {2: "Limestone", 3: "Sandstone", 4: "Travertine", 5: "Granite", 6: "Slate", 7: "Basalt", 8: "Marble"},
    "STONEBLOCK": {2: "Limestone Block", 3: "Sandstone Block", 4: "Travertine Block", 5: "Granite Block", 6: "Slate Block", 7: "Basalt Block", 8: "Marble Block"},
}

# High-Liquidity Craftable Items (Non-Artifact for easy, fast crafting & spec leveling)
# Format: base_code: (English Name, Category, Bonus City, Weight, [(mat_code, qty), ...])
CRAFT_RECIPES = {
    "2H_LONGBOW": ("Longbow", "Bow", "Lymhurst", 4.5, [("PLANKS", 32)]),
    "2H_BOW": ("Bow", "Bow", "Lymhurst", 4.2, [("PLANKS", 32)]),
    "2H_WARBOW": ("Warbow", "Bow", "Lymhurst", 4.5, [("PLANKS", 32)]),
    "2H_DUALSWORD": ("Dual Swords", "Sword", "Lymhurst", 4.8, [("METALBAR", 20), ("LEATHER", 12)]),
    "MAIN_SWORD": ("Broadsword", "Sword", "Lymhurst", 3.5, [("METALBAR", 16), ("LEATHER", 8)]),
    "2H_CLAYMORE": ("Claymore", "Sword", "Lymhurst", 5.2, [("METALBAR", 20), ("LEATHER", 12)]),
    "MAIN_AXE": ("Battleaxe", "Axe", "Martlock", 3.8, [("METALBAR", 16), ("PLANKS", 8)]),
    "2H_AXE": ("Greataxe", "Axe", "Martlock", 5.2, [("METALBAR", 20), ("PLANKS", 12)]),
    "MAIN_FROSTSTAFF": ("Frost Staff", "Frost", "Martlock", 3.2, [("PLANKS", 16), ("METALBAR", 8)]),
    "2H_GLACIALSTAFF": ("Glacial Staff", "Frost", "Martlock", 4.5, [("PLANKS", 20), ("METALBAR", 12)]),
    "ARMOR_LEATHER_SET1": ("Mercenary Jacket", "Leather Jacket", "Thetford", 3.8, [("LEATHER", 16)]),
    "ARMOR_LEATHER_SET2": ("Hunter Jacket", "Leather Jacket", "Thetford", 3.8, [("LEATHER", 16)]),
    "ARMOR_LEATHER_SET3": ("Assassin Jacket", "Leather Jacket", "Thetford", 3.8, [("LEATHER", 16)]),
    "HEAD_LEATHER_SET2": ("Hunter Hood", "Leather Hood", "Lymhurst", 1.8, [("LEATHER", 8)]),
    "SHOES_LEATHER_SET3": ("Assassin Shoes", "Leather Shoes", "Lymhurst", 1.8, [("LEATHER", 8)]),
    "ARMOR_CLOTH_SET1": ("Scholar Robe", "Cloth Robe", "Fort Sterling", 3.0, [("CLOTH", 16)]),
    "ARMOR_CLOTH_SET2": ("Cleric Robe", "Cloth Robe", "Fort Sterling", 3.0, [("CLOTH", 16)]),
    "HEAD_CLOTH_SET1": ("Scholar Cowl", "Cloth Cowl", "Thetford", 1.5, [("CLOTH", 8)]),
    "SHOES_CLOTH_SET2": ("Cleric Sandals", "Cloth Sandals", "Bridgewatch", 1.5, [("CLOTH", 8)]),
    "ARMOR_PLATE_SET1": ("Soldier Armor", "Plate Armor", "Bridgewatch", 6.5, [("METALBAR", 16)]),
    "ARMOR_PLATE_SET3": ("Guardian Armor", "Plate Armor", "Bridgewatch", 6.5, [("METALBAR", 16)]),
    "HEAD_PLATE_SET1": ("Soldier Helmet", "Plate Helmet", "Fort Sterling", 2.8, [("METALBAR", 8)]),
    "SHOES_PLATE_SET1": ("Soldier Boots", "Plate Boots", "Martlock", 2.8, [("METALBAR", 8)]),
    "BAG": ("Bag", "Accessory", "Lymhurst", 2.0, [("CLOTH", 8), ("LEATHER", 8)]),
    "CAPE": ("Cape", "Accessory", "Fort Sterling", 1.5, [("CLOTH", 4), ("LEATHER", 4)]),
}

TIER_PREFIX = {4: "Adept's", 5: "Expert's", 6: "Master's", 7: "Grandmaster's", 8: "Elder's"}

def iid(base: str, t: int, e: int = 0) -> str:
    if t < 4 or base in ("ROCK", "STONEBLOCK"):
        e = 0
    return f"T{t}_{base}" + (f"_LEVEL{e}@{e}" if e else "")

def craft_iid(base: str, t: int, e: int = 0) -> str:
    return f"T{t}_{base}" + (f"@{e}" if e else "")

def parse_iid(item_id: str):
    parts_at = item_id.split("@")
    core = parts_at[0]
    enchant = int(parts_at[1]) if len(parts_at) > 1 and parts_at[1].isdigit() else 0
    parts = core.split("_")
    tier = int(parts[0].replace("T", ""))
    if "LEVEL" in parts[-1]:
        enchant = int(parts[-1].replace("LEVEL", ""))
        base = "_".join(parts[1:-1])
    else:
        base = "_".join(parts[1:])
    return tier, base, enchant

def item_weight(item_id: str) -> float:
    if item_id in SADDLING_RECIPES:
        return SADDLING_RECIPES[item_id][1]
    if item_id in GROWN_ANIMAL_NAMES:
        return 8.0
    if item_id in FACTION_HEART_NAMES or "_BP" in item_id:
        return 0.5
    if "_JOURNAL_" in item_id:
        return 0.5
    if item_id in EXTRA_FAST_ITEMS:
        return EXTRA_FAST_ITEMS[item_id][1]
    t, base, _ = parse_iid(item_id)
    if base in CRAFT_RECIPES:
        return CRAFT_RECIPES[base][3]
    return TIER_WEIGHT.get(t, 0.76)

def item_en_name(item_id: str) -> str:
    if item_id in SADDLING_RECIPES:
        return SADDLING_RECIPES[item_id][0].split(" [")[0]
    if item_id in GROWN_ANIMAL_NAMES:
        return GROWN_ANIMAL_NAMES[item_id]
    if item_id in FACTION_HEART_NAMES:
        return FACTION_HEART_NAMES[item_id]
    if "_JOURNAL_" in item_id:
        parts = item_id.split("_")
        t = int(parts[0].replace("T", ""))
        jt = parts[2]
        st = "Full" if parts[-1] == "FULL" else "Empty"
        return f"{TIER_PREFIX.get(t, f'T{t}')} {JOURNAL_TYPES.get(jt, jt)} ({st})"
    if item_id.endswith("_BP"):
        t, base, _ = parse_iid(item_id[:-3])
        cname = FACTION_CAPE_NAMES.get(base, base).replace(" Cape", " Crest")
        return f"{TIER_PREFIX.get(t, f'T{t}')} {cname}"
    if item_id in EXTRA_FAST_ITEMS:
        return EXTRA_FAST_ITEMS[item_id][0].split(" [")[0]
    t_c, b_c, _ = parse_iid(item_id)
    if b_c in FACTION_CAPE_NAMES:
        return f"{TIER_PREFIX.get(t_c, f'T{t_c}')} {FACTION_CAPE_NAMES[b_c]}"
    t, base, _ = parse_iid(item_id)
    if base in CRAFT_RECIPES:
        pref = TIER_PREFIX.get(t, f"T{t}")
        return f"{pref} {CRAFT_RECIPES[base][0]}"
    if base in ENCHANT_MAT_NAMES:
        return ENCHANT_MAT_NAMES[base].get(t, item_id)
    return EXACT_EN_NAMES.get(base, {}).get(t, item_id)

def item_label(item_id: str) -> str:
    if item_id in SADDLING_RECIPES:
        return SADDLING_RECIPES[item_id][0]
    if item_id in GROWN_ANIMAL_NAMES:
        t, _, _ = parse_iid(item_id)
        return f"{GROWN_ANIMAL_NAMES[item_id]} [T{t}]"
    if item_id in FACTION_HEART_NAMES:
        return FACTION_HEART_NAMES[item_id]
    if "_JOURNAL_" in item_id or item_id.endswith("_BP"):
        t, _, _ = parse_iid(item_id.replace("_BP", ""))
        return f"{item_en_name(item_id)} [T{t}]"
    if item_id in EXTRA_FAST_ITEMS:
        return EXTRA_FAST_ITEMS[item_id][0]
    t, _, e = parse_iid(item_id)
    return f"{item_en_name(item_id)} [T{t}.{e}]"

def resource_ids() -> list[str]:
    s = set()
    for raw, ref, _, _ in RESOURCES.values():
        s.update([iid(raw, 3, 0), iid(ref, 3, 0)])
        for t in range(4, 9):
            for e in range(4):
                if raw in ("ROCK", "STONEBLOCK") and e > 0:
                    continue
                s.update([iid(raw, t, e), iid(ref, t, e)])
    return sorted(s)

def craft_item_ids() -> list[str]:
    s = set()
    for base in CRAFT_RECIPES:
        for t in (4, 5, 6):
            for e in (0, 1, 2):
                s.add(craft_iid(base, t, e))
    return sorted(s)


# Exact Albion Online Enchanting Material Requirements (Artifact Foundry)
# 2H Weapons: 384 | 1H Weapons: 288 | Chest Armor & Bags: 192 | Head, Shoes, Capes: 96
def enchant_mat_qty(base_code: str) -> int:
    if base_code.startswith("2H_"):
        return 384
    if base_code.startswith("MAIN_"):
        return 288
    if base_code.startswith("ARMOR_") or base_code == "BAG":
        return 192
    return 96

ENCHANT_MAT_NAMES = {
    "RUNE": {4: "Adept's Rune", 5: "Expert's Rune", 6: "Master's Rune"},
    "SOUL": {4: "Adept's Soul", 5: "Expert's Soul", 6: "Master's Soul"},
}

def enchant_mat_ids() -> list[str]:
    return [f"T{t}_{m}" for t in (4, 5, 6) for m in ("RUNE", "SOUL")]


# High-Liquidity Consumables & Popular Mounts (Fastest Turnover in Albion!)
EXTRA_FAST_ITEMS = {
    # Food & Consumables
    "T7_MEAL_PIE": ("Pork Pie [T7]", 0.5),
    "T7_MEAL_ROAST": ("Roast Pork [T7]", 0.5),
    "T8_MEAL_STEW": ("Beef Stew [T8]", 0.5),
    "T7_MEAL_OMELETTE": ("Pork Omelette [T7]", 0.5),
    "T8_MEAL_SANDWICH": ("Beef Sandwich [T8]", 0.5),
    "T6_MEAL_SALAD": ("Potato Salad [T6]", 0.5),
    "T6_POTION_HEAL": ("Major Healing Potion [T6]", 0.5),
    "T6_POTION_ENERGY": ("Major Energy Potion [T6]", 0.5),
    "T7_POTION_STONESKIN": ("Major Gigantify Potion [T7]", 0.5),
    "T7_POTION_REVIVE": ("Major Resistance Potion [T7]", 0.5),
    "T8_POTION_COOLDOWN": ("Major Poison Potion [T8]", 0.5),
    "T8_POTION_CLEANSE": ("Invisibility Potion [T8]", 0.5),
    # Popular Fast-Selling Mounts
    "T3_MOUNT_HORSE": ("Journeyman's Riding Horse [T3]", 5.0),
    "T4_MOUNT_HORSE": ("Adept's Riding Horse [T4]", 5.0),
    "T5_MOUNT_ARMORED_HORSE": ("Expert's Armored Horse [T5]", 8.0),
    "T3_MOUNT_OX": ("Journeyman's Transport Ox [T3]", 12.0),
    "T4_MOUNT_OX": ("Adept's Transport Ox [T4]", 14.0),
    "T5_MOUNT_OX": ("Expert's Transport Ox [T5]", 16.0),
    "T6_MOUNT_OX": ("Master's Transport Ox [T6]", 18.0),
    "T4_MOUNT_GIANTSTAG": ("Adept's Giant Stag [T4]", 6.0),
    "T5_MOUNT_COUGAR_KEEPER": ("Swiftclaw [T5]", 6.0),
}

def extra_fast_ids() -> list[str]:
    return sorted(EXTRA_FAST_ITEMS.keys())

def all_market_ids() -> list[str]:
    return sorted(set(
        resource_ids() + craft_item_ids() + enchant_mat_ids() + extra_fast_ids()
        + saddling_ids() + journal_ids() + faction_cape_ids()
    ))


# ==============================================================================
# v34.0 GRANDMASTER CATALOG:
# - Mount Saddling (Grown Animals + Leather/Planks/Metal)
# - Crafting Journals (Empty & Full)
# - Faction Capes (City Crests + Faction Hearts + Base Capes)
# - Quality 1..4 Names & Real Travel Time Calculator
# ==============================================================================

QUALITY_NAMES = {1: "Normal", 2: "Good", 3: "Outstanding", 4: "Excellent"}

# Saddler Recipes: mount_id -> (En Name, mount_weight, grown_animal_id, grown_animal_en, [(mat_code, tier, qty), ...])
SADDLING_RECIPES = {
    "T3_MOUNT_HORSE": ("Journeyman's Riding Horse [T3]", 5.0, "T3_FARM_HORSE_GROWN", "Journeyman's Horse", [("LEATHER", 3, 20)]),
    "T4_MOUNT_HORSE": ("Adept's Riding Horse [T4]", 5.0, "T4_FARM_HORSE_GROWN", "Adept's Horse", [("LEATHER", 4, 20)]),
    "T5_MOUNT_HORSE": ("Expert's Riding Horse [T5]", 5.0, "T5_FARM_HORSE_GROWN", "Expert's Horse", [("LEATHER", 5, 20)]),
    "T6_MOUNT_HORSE": ("Master's Riding Horse [T6]", 5.0, "T6_FARM_HORSE_GROWN", "Master's Horse", [("LEATHER", 6, 20)]),
    "T5_MOUNT_ARMORED_HORSE": ("Expert's Armored Horse [T5]", 8.0, "T5_FARM_HORSE_GROWN", "Expert's Horse", [("METALBAR", 5, 20), ("CLOTH", 5, 10)]),
    "T6_MOUNT_ARMORED_HORSE": ("Master's Armored Horse [T6]", 8.0, "T6_FARM_HORSE_GROWN", "Master's Horse", [("METALBAR", 6, 20), ("CLOTH", 6, 10)]),
    "T3_MOUNT_OX": ("Journeyman's Transport Ox [T3]", 12.0, "T3_FARM_OX_GROWN", "Journeyman's Ox", [("PLANKS", 3, 30)]),
    "T4_MOUNT_OX": ("Adept's Transport Ox [T4]", 14.0, "T4_FARM_OX_GROWN", "Adept's Ox", [("PLANKS", 4, 30)]),
    "T5_MOUNT_OX": ("Expert's Transport Ox [T5]", 16.0, "T5_FARM_OX_GROWN", "Expert's Ox", [("PLANKS", 5, 30)]),
    "T6_MOUNT_OX": ("Master's Transport Ox [T6]", 18.0, "T6_FARM_OX_GROWN", "Master's Ox", [("PLANKS", 6, 30)]),
    "T7_MOUNT_OX": ("Grandmaster's Transport Ox [T7]", 20.0, "T7_FARM_OX_GROWN", "Grandmaster's Ox", [("PLANKS", 7, 30)]),
    "T8_MOUNT_OX": ("Elder's Transport Ox [T8]", 22.0, "T8_FARM_OX_GROWN", "Elder's Ox", [("PLANKS", 8, 30)]),
    "T4_MOUNT_GIANTSTAG": ("Adept's Giant Stag [T4]", 6.0, "T4_FARM_GIANTSTAG_GROWN", "Tame Giant Stag", [("LEATHER", 4, 20)]),
    "T5_MOUNT_COUGAR_KEEPER@1": ("Swiftclaw [T5]", 6.0, "T5_FARM_COUGAR_GROWN", "Tame Swiftclaw", [("LEATHER", 5, 20)]),
    "T6_MOUNT_DIREWOLF": ("Direwolf [T6]", 6.0, "T6_FARM_DIREWOLF_GROWN", "Tame Direwolf", [("LEATHER", 6, 20)]),
    "T7_MOUNT_DIREBOAR": ("Saddled Direboar [T7]", 8.0, "T7_FARM_DIREBOAR_GROWN", "Tame Direboar", [("LEATHER", 7, 20)]),
    "T7_MOUNT_SWAMPDRAGON": ("Saddled Swamp Dragon [T7]", 8.0, "T7_FARM_SWAMPDRAGON_GROWN", "Tame Swamp Dragon", [("LEATHER", 7, 20)]),
    "T8_MOUNT_DIREBEAR": ("Saddled Direbear [T8]", 10.0, "T8_FARM_DIREBEAR_GROWN", "Tame Direbear", [("LEATHER", 8, 20)]),
}

GROWN_ANIMAL_NAMES = {v[2]: v[3] for v in SADDLING_RECIPES.values()}

# Crafting Journals (Empty & Full) for T4, T5, T6
JOURNAL_TYPES = {
    "WARRIOR": "Blacksmith's Journal",
    "HUNTER": "Fletcher's Journal",
    "MAGE": "Imbuer's Journal",
    "TOOLMAKER": "Tinker's Journal",
}
JOURNAL_FAME_REQ = {4: 3600, 5: 7200, 6: 14400}

def craft_journal_type(cat_name: str) -> str:
    c = (cat_name or "").lower()
    if any(k in c for k in ("sword", "axe", "plate")):
        return "WARRIOR"
    if any(k in c for k in ("bow", "leather")):
        return "HUNTER"
    if any(k in c for k in ("frost", "cloth")):
        return "MAGE"
    return "TOOLMAKER"

# Faction Capes (T4..T6, enchants 0..2)
# key -> (Cape Code, En Name, City, Heart ID, Heart En Name, Crest Suffix)
FACTION_CAPES = {
    "MARTLOCK": ("CAPEITEM_FW_MARTLOCK", "Martlock Cape", "Martlock", "T1_FACTION_HIGHLAND_TOKEN_1", "Rockheart"),
    "LYMHURST": ("CAPEITEM_FW_LYMHURST", "Lymhurst Cape", "Lymhurst", "T1_FACTION_FOREST_TOKEN_1", "Treeheart"),
    "BRIDGEWATCH": ("CAPEITEM_FW_BRIDGEWATCH", "Bridgewatch Cape", "Bridgewatch", "T1_FACTION_STEPPE_TOKEN_1", "Beastheart"),
    "THETFORD": ("CAPEITEM_FW_THETFORD", "Thetford Cape", "Thetford", "T1_FACTION_SWAMP_TOKEN_1", "Vineheart"),
    "FORTSTERLING": ("CAPEITEM_FW_FORTSTERLING", "Fort Sterling Cape", "Fort Sterling", "T1_FACTION_MOUNTAIN_TOKEN_1", "Mountainheart"),
}
FACTION_HEART_REQ = {4: 1, 5: 3, 6: 5}
FACTION_HEART_NAMES = {v[3]: v[4] for v in FACTION_CAPES.values()}
FACTION_CAPE_NAMES = {v[0]: v[1] for v in FACTION_CAPES.values()}

def saddling_ids() -> list[str]:
    s = set()
    for mid, (_, _, aid, _, _) in SADDLING_RECIPES.items():
        s.add(mid)
        s.add(aid)
    return sorted(s)

def journal_ids() -> list[str]:
    s = set()
    for t in (4, 5, 6):
        for jt in JOURNAL_TYPES:
            s.add(f"T{t}_JOURNAL_{jt}_EMPTY")
            s.add(f"T{t}_JOURNAL_{jt}_FULL")
    return sorted(s)

def faction_cape_ids() -> list[str]:
    s = set()
    for _, (ccode, _, _, hid, _) in FACTION_CAPES.items():
        s.add(hid)
        for t in (4, 5, 6):
            s.add(f"T{t}_{ccode}_BP")
            for e in (0, 1, 2):
                s.add(craft_iid(ccode, t, e))
                s.add(craft_iid("CAPE", t, e))
    return sorted(s)

def gear_quality_ids() -> list[str]:
    """Items that meaningfully trade across Qualities 1-4 (Gear + Faction Capes)."""
    s = set(craft_item_ids())
    for _, (ccode, _, _, _, _) in FACTION_CAPES.items():
        for t in (4, 5, 6):
            for e in (0, 1, 2):
                s.add(craft_iid(ccode, t, e))
    return sorted(s)

def estimate_route_minutes(cities_seq: list[str], trips: int = 1, extra_mins: float = 3.0) -> float:
    """Calculates realistic total execution time in minutes using exact Blue/Yellow map counts."""
    cleaned = []
    for c in cities_seq or []:
        if c and (not cleaned or cleaned[-1] != c):
            cleaned.append(c)
    if len(cleaned) <= 1:
        return max(3.0, extra_mins * max(1, trips))
    total_maps = 0
    for a, b in zip(cleaned, cleaned[1:]):
        if a == "Black Market" or b == "Black Market":
            total_maps += 4
        else:
            mlist = shortest_safe_map_list(a, b)
            total_maps += max(0, len(mlist) - 1)
    # ~1.25 min per Blue/Yellow zone on Transport Ox + 2 min market handling per stop
    one_trip = total_maps * 1.25 + len(cleaned) * 1.8 + extra_mins
    return max(3.5, one_trip * max(1, trips))
