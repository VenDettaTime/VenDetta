"""
VenDetta v24.0 APEX OS — Complete Super-Hero Brain, Visual Armory & Anti-Boredom Coach
- Friendly Egyptian Arabic + exact English Albion Online terms (so you never get lost!)
- Full future-proof weapon & build catalog (14 builds across EVERY major Albion weapon tree)
- Every build carries verified Albion unique item IDs for REAL visual icons + 1-click Market Search Copy
- Exact Q / W / E / D / R / F Skills + Passives + Short Combo for every build
- 10x Bankroll Rule + Live Auto-Read Account Stats + Anti-Boredom Pivot Engine
"""

import datetime
import time


# Complete Curated Armory across EVERY major Albion Weapon Tree (verified against items.min.json!)
ALL_BUILDS: list[dict] = [
    {
        "id": "zero_silver_recovery",
        "category": "fame",
        "tree": "Zero-Silver Start",
        "title": "🆘 خطة الصفر سيلفر (0–25K) — العب باللي عليك دلوقتي!",
        "tier_tag": "0 Silver • Zero Risk",
        "cost": 0,
        "min_silver": 0,
        "max_silver": 25_000,
        "fun_tag": "💸 اجمع أول 100K في 15 دقيقة بدون ما تصرف جنيه",
        "slots": [
            ("Weapon", "T4_MAIN_AXE", "Adept's Battleaxe"),
            ("Offhand", "T4_OFF_TORCH", "Adept's Torch"),
            ("Head", "T4_HEAD_CLOTH_SET2", "Adept's Mage Cowl"),
            ("Armor", "T4_ARMOR_LEATHER_SET1", "Adept's Mercenary Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
        ],
        "skills": "متشتريش طقم دلوقتي! العب باللبس اللي معاك حالياً (T3 أو T4.0) في Blue/Yellow Zone (مفيش خسارة لبس أبداً!).",
        "passives": "فعّل Faction Flag من المدينة + افتح Albion Journal (J) وخلّص أول 3 مهام سهلة تديك كاش وكتب فيم مجانية!",
        "combo": "1) افتح حرف (J) واستلم جوائز Journal المجانية • 2) اجمع Rough Stone/Hide/Fiber واقتل وحوش مطوّرة في Yellow Zone بـ Faction Flag • 3) أول ما تجمع 35K هات طقم T4.0 بـ 22K بس!",
        "why": "طول ما رصيدك تحت 25K، أوعى تضيع فلوسك في طقم 70K وتدخل Black Zone — الأول اعمل قاعدة 100K في 15 دقيقة بأمان 100%!",
    },
    {
        "id": "t40_ultra_budget",
        "category": "fame",
        "tree": "Axes (Budget)",
        "title": "🪙 Battleaxe T4.0 الاقتصادي (~22K سيلفر فقط!)",
        "tier_tag": "T4.0 Flat • Ultra-Cheap",
        "cost": 22_000,
        "min_silver": 15_000,
        "max_silver": 150_000,
        "fun_tag": "⚡ تلت سعر الـ T4.1 وممتاز للبداية",
        "slots": [
            ("Weapon", "T4_MAIN_AXE", "Adept's Battleaxe"),
            ("Offhand", "T4_OFF_TORCH", "Adept's Torch"),
            ("Head", "T4_HEAD_CLOTH_SET2", "Adept's Mage Cowl"),
            ("Armor", "T4_ARMOR_LEATHER_SET1", "Adept's Mercenary Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
            ("Food", "T7_MEAL_ROAST", "Roast Pork"),
        ],
        "skills": "Q: Rending Spin (Q3) • W: Adrenaline Boost (W2) • E: Blood Bandit • Head (D): Firebreath • Jacket (R): Bloodlust • Boots (F): Wanderlust",
        "passives": "Weapon: Life Leech • Head: Aggression • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "اشتري كل القطع Flat T4.0 (بدون .1 عشان السعر يبقى ~22K بس!) — امسح وحوش Yellow/Non-Lethal Mists أو BZ T5 ولما تجمع 180K+ انقل للـ T4.1!",
        "why": "مناسب جداً لو معاك بين 25K و150K — بيكسبك كاش سريع من غير ما تغامر بكل فلوسك في طقم واحد.",
    },
    {
        "id": "t40_gather_budget",
        "category": "gather",
        "tree": "Gathering (Budget)",
        "title": "🪓 تجميع اقتصادي من الصفر (~25K سيلفر فقط)",
        "tier_tag": "T4.0 • Safe Start",
        "cost": 25_000,
        "min_silver": 15_000,
        "max_silver": 150_000,
        "fun_tag": "💰 دخل مضمون + Journals فاضية",
        "slots": [
            ("Weapon", "T4_MAIN_AXE", "Adept's Battleaxe"),
            ("Offhand", "T4_OFF_TORCH", "Adept's Torch"),
            ("Head", "T4_HEAD_GATHERER_HIDE", "Adept's Skinner Cap"),
            ("Armor", "T4_ARMOR_GATHERER_HIDE", "Adept's Skinner Garb"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
            ("Food", "T7_MEAL_PIE", "Pork Pie"),
        ],
        "skills": "ابدأ بأدوات T4 العادية + Pork Pie (+15% موارد) + جورنالات فاضية في Yellow Zone لحد ما تجمع أول 200K سيلفر.",
        "passives": "خلي الفاكشن شغال (Faction Flag) في Yellow Zone تكسب نقاط Faction تبيع بيها قلوب (Hearts) تزود ربحك!",
        "combo": "ركّز على موارد .1/.2/.3 في Yellow Zone أو Non-Lethal Mists — ربح مضمون 100% من غير ما تخسر سيلفر واحد!",
        "why": "أسرع طريقة آمنة تبني بيها أول 200K لما يكون معاك فلوس قليلة.",
    },
    {
        "id": "battleaxe_starter",
        "category": "fame",
        "tree": "Axes",
        "title": "⚔️ Battleaxe + Torch — صاروخ الفيم من 0 Spec (~65K)",
        "tier_tag": "T4.1 • BZ Starter",
        "cost": 65_000,
        "min_silver": 150_000,
        "fun_tag": "🔥 مسح سريع + هيل مجنون",
        "slots": [
            ("Weapon", "T4_MAIN_AXE", "Adept's Battleaxe"),
            ("Offhand", "T4_OFF_TORCH", "Adept's Torch"),
            ("Head", "T4_HEAD_CLOTH_SET2", "Adept's Mage Cowl"),
            ("Armor", "T4_ARMOR_LEATHER_SET1", "Adept's Mercenary Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
            ("Food", "T7_MEAL_ROAST", "Roast Pork"),
            ("Potion", "T4_POTION_COOLDOWN", "Minor Poison Potion"),
        ],
        "skills": "Q: Rending Spin (Q3) • W: Adrenaline Boost (W2) • E: Blood Bandit • Head (D): Firebreath • Jacket (R): Bloodlust • Boots (F): Wanderlust",
        "passives": "Weapon: Life Leech • Head: Aggression • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "ادخل على الوحوش بـ Q×3 + Firebreath (D) ← لو دمك نزل تحت النص افتح Jacket (R) + Q/E ترجع Full HP فوراً! لو جانكر قرب افتح W2 + Boots (F) واجري.",
        "why": "أرخص وأقوى بيلد لـ 0 Spec في ألبيون — أول 5 وحوش مطوّرين في الـ Black Zone يرجّعولك تمن الطقم كله كاش!",
    },
    {
        "id": "dualswords_starter",
        "category": "fame",
        "tree": "Swords",
        "title": "⚔️ Dual Swords — سرعة مسح + 1v1 ممتع (~70K)",
        "tier_tag": "T4.1 • Fast & Fun",
        "cost": 70_000,
        "min_silver": 160_000,
        "fun_tag": "⚡ أسرع حركة وهروب + PvP",
        "slots": [
            ("Weapon", "T4_2H_DUALSWORD", "Adept's Dual Swords"),
            ("Head", "T4_HEAD_LEATHER_SET2", "Adept's Hunter Hood"),
            ("Armor", "T4_ARMOR_LEATHER_SET1", "Adept's Mercenary Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
            ("Food", "T7_MEAL_ROAST", "Roast Pork"),
            ("Potion", "T4_POTION_HEAL", "Minor Healing Potion"),
        ],
        "skills": "Q: Heroic Cleave (Q2) • W: Iron Will (W2) • E: Spinning Blades • Head (D): Retaliate • Jacket (R): Bloodlust • Boots (F): Wanderlust",
        "passives": "Weapon: Deep Cuts • Head: Balanced Mind • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "اجمع 3 ستاك Q واضرب E تطير في نص الوحوش — ولو لاعب هجم عليك افتح Hunter Hood (D) يعكسله ضربه + Jacket (R) يملى دمك!",
        "why": "ممتاز لو عايز تسوّي Fame Farm سريع وفي نفس الوقت تقدر تكسب 1v1 في الـ Mists والـ Knightfall Abbey.",
    },
    {
        "id": "druidic_boss",
        "category": "fame",
        "tree": "Nature Staff",
        "title": "🌿 Druidic Staff — صيّاد البوسات السولو (~85K)",
        "tier_tag": "T4.1 • Solo Boss Killer",
        "cost": 85_000,
        "min_silver": 200_000,
        "fun_tag": "💀 يقتل بوسات مستحيلة سولو",
        "slots": [
            ("Weapon", "T4_MAIN_NATURESTAFF", "Adept's Druidic Staff"),
            ("Offhand", "T4_OFF_TORCH", "Adept's Torch"),
            ("Head", "T4_HEAD_CLOTH_SET2", "Adept's Mage Cowl"),
            ("Armor", "T4_ARMOR_LEATHER_SET1", "Adept's Mercenary Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
            ("Food", "T7_MEAL_ROAST", "Roast Pork"),
            ("Potion", "T4_POTION_COOLDOWN", "Minor Poison Potion"),
        ],
        "skills": "Q: Thorn Growth (Q2) • W: Bramble Seed (W3) • E: Spiritual Seed • Head (D): Firebreath • Jacket (R): Bloodlust • Boots (F): Rejuvenating Sprint",
        "passives": "Weapon: Adrenaline Driven Charity • Head: Aggression • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "ارمي Q تحت البوس + W واضرب Auto-Attack — وكل ما دمك ينزل اضغط E على نفسك يرجّعك Full HP بسهولة!",
        "why": "أقوى سلاح في اللعبة لقتل الـ Spiked Bosses ووحوش الـ Roads/BZ التقيلة حتى لو 0 Spec.",
    },
    {
        "id": "regular_bow_kiter",
        "category": "mists",
        "tree": "Bows",
        "title": "🏹 Regular Bow / Longbow — قنّاص من بعيد (~80K)",
        "tier_tag": "T4.1–T5.1 • Ranged DPS",
        "cost": 80_000,
        "min_silver": 180_000,
        "fun_tag": "🎯 دمج عالي من بعيد + ممتع",
        "slots": [
            ("Weapon", "T4_2H_BOW", "Adept's Bow"),
            ("Head", "T4_HEAD_LEATHER_SET2", "Adept's Hunter Hood"),
            ("Armor", "T4_ARMOR_LEATHER_SET1", "Adept's Mercenary Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
            ("Food", "T7_MEAL_ROAST", "Roast Pork"),
            ("Potion", "T4_POTION_HEAL", "Minor Healing Potion"),
        ],
        "skills": "Q: Multishot (Q2) • W: Frost Shot (W2) • E: Enchanted Quiver • Head (D): Retaliate • Jacket (R): Bloodlust • Boots (F): Wanderlust",
        "passives": "Weapon: Piercing Arrows • Head: Balanced Mind • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "افتح E وافرش أسهم سريعة مع Jacket (R) يملالك دمك في ثانية، ولو حد قرّب نط لورا بـ Frost Shot (W2)!",
        "why": "سريع جداً في الـ Mists والـ Black Zone وممتع لو بتحب القتال من بعيد (وLongbow جامد لمسح مجموعات الوحوش!).",
    },
    {
        "id": "light_xbow_speed",
        "category": "fame",
        "tree": "Crossbows",
        "title": "💥 Light Crossbow + Muisak — أسرع مسح PvE (~130K)",
        "tier_tag": "T4.1–T5.1 • Speed Clear",
        "cost": 130_000,
        "min_silver": 500_000,
        "fun_tag": "💣 انفجارات سريعة في الـ Abbey",
        "slots": [
            ("Weapon", "T4_MAIN_1HCROSSBOW", "Adept's Light Crossbow"),
            ("Offhand", "T4_OFF_DEMONSKULL_HELL", "Adept's Muisak"),
            ("Head", "T4_HEAD_CLOTH_SET2", "Adept's Mage Cowl"),
            ("Armor", "T4_ARMOR_CLOTH_SET2", "Adept's Cleric Robe"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T4_MOUNT_HORSE", "Adept's Riding Horse"),
            ("Food", "T8_MEAL_STEW", "Beef Stew"),
            ("Potion", "T4_POTION_COOLDOWN", "Minor Poison Potion"),
        ],
        "skills": "Q: Explosive Bolt (Q2) • W: Caltrops (W2) • E: Exploding Shot • Head (D): Firebreath • Robe (R): Everlasting Spirit • Boots (F): Rejuvenating Sprint",
        "passives": "Weapon: Well-Prepared (بيرجّع Q فوراً!) • Head: Aggression • Robe: Aggression • Boots: Toughness",
        "combo": "Q ← E ← Q ← W ← Q! الباسيف Well-Prepared بيريست Q كل 4 سكيلات فتمسح أوض الـ Abbey في ثواني!",
        "why": "أعلى DPS في الـ PvE السولو لو عايز تطيّر الـ Fame/hr بتاعك وتخلص الـ Knightfall Abbey في رقم قياسي.",
    },
    {
        "id": "1h_spear_allrounder",
        "category": "mists",
        "tree": "Spears",
        "title": "🔱 1H Spear + Torch — بتاع كل حاجة (PvE + PvP ~95K)",
        "tier_tag": "T4.1–T5.1 • Jack of All Trades",
        "cost": 95_000,
        "min_silver": 250_000,
        "fun_tag": "🌪️ كايتينج وهروب ومناورة",
        "slots": [
            ("Weapon", "T4_MAIN_SPEAR", "Adept's Spear"),
            ("Offhand", "T4_OFF_TORCH", "Adept's Torch"),
            ("Head", "T4_HEAD_LEATHER_SET2", "Adept's Hunter Hood"),
            ("Armor", "T4_ARMOR_LEATHER_SET3", "Adept's Assassin Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T4_MOUNT_HORSE", "Adept's Riding Horse"),
            ("Food", "T7_MEAL_ROAST", "Roast Pork"),
            ("Potion", "T4_POTION_HEAL", "Minor Healing Potion"),
        ],
        "skills": "Q: Lunging Strike (Q1) • W: Forest of Spears (PvE) / Cripple (PvP) • E: Reckless Charge • Jacket (R): Ambush • Boots (F): Wanderlust",
        "passives": "Weapon: Life Leech • Head: Balanced Mind • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "اضرب Q×3 لتزويد السرعة والدمج ثم W (Forest of Spears) لمسح الوحوش، واحفظ E للهروب أو القضاء على صيدة!",
        "why": "من أكتر الأسلحة الممتعة في اللعبة — صعب جداً تموت بيه عشان E + Assassin Jacket بيهربوك من أي كمين.",
    },
    {
        "id": "1h_cursed_rat",
        "category": "pvp",
        "tree": "Cursed Staff",
        "title": "☠️ 1H Cursed Staff — قاتل الـ IP العالي بـ 50K!",
        "tier_tag": "T4.1 • High-IP Slayer",
        "cost": 60_000,
        "min_silver": 150_000,
        "fun_tag": "💀 تفجّر لاعبين أعلى منك +300 IP!",
        "slots": [
            ("Weapon", "T4_MAIN_CURSEDSTAFF", "Adept's Cursed Staff"),
            ("Offhand", "T4_OFF_SHIELD", "Adept's Shield"),
            ("Head", "T4_HEAD_LEATHER_SET2", "Adept's Hunter Hood"),
            ("Armor", "T4_ARMOR_CLOTH_SET2", "Adept's Cleric Robe"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
            ("Food", "T8_MEAL_STEW", "Beef Stew"),
            ("Potion", "T4_POTION_HEAL", "Minor Healing Potion"),
        ],
        "skills": "Q: Vile Curse (Q1) • W: Desecrate (Root) / Armor Piercer • E: Death Curse • Head (D): Retaliate • Robe (R): Everlasting Spirit • Boots (F): Rejuvenating Sprint",
        "passives": "Weapon: Furious • Head: Balanced Mind • Robe: Aggression • Boots: Toughness",
        "combo": "حط 4 ستاك Vile Curse (Q) + ثبته بـ W + ارمي E (قنبلة) وافتح Cleric Robe (R) وHunter Hood (D) عشان تنجو لحد ما ينفجر!",
        "why": "لو زهقت من الفارم وعايز متعة وخبطة مليونية بطقم بـ 60K بس، ده أكتر بيلد بيصطاد لاعبين أغنياء في الـ Mists!",
    },
    {
        "id": "1h_fire_burst",
        "category": "pvp",
        "tree": "Fire Staff",
        "title": "🔥 1H Fire Staff + Tome — دمج ناري مرعب (~75K)",
        "tier_tag": "T4.1 • Instant Burst",
        "cost": 75_000,
        "min_silver": 200_000,
        "fun_tag": "🔥 حرق سريع جداً للوحوش واللاعبين",
        "slots": [
            ("Weapon", "T4_MAIN_FIRESTAFF", "Adept's Fire Staff"),
            ("Offhand", "T4_OFF_BOOK", "Adept's Tome of Spells"),
            ("Head", "T4_HEAD_LEATHER_SET2", "Adept's Hunter Hood"),
            ("Armor", "T4_ARMOR_CLOTH_SET2", "Adept's Cleric Robe"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPE", "Adept's Cape"),
            ("Mount", "T3_MOUNT_HORSE", "Journeyman's Riding Horse"),
            ("Food", "T8_MEAL_STEW", "Beef Stew"),
            ("Potion", "T4_POTION_HEAL", "Minor Healing Potion"),
        ],
        "skills": "Q: Searing Flame (Q2) • W: Fire Wall (W3) • E: Pyroblast • Head (D): Retaliate • Robe (R): Everlasting Spirit • Boots (F): Rejuvenating Sprint",
        "passives": "Weapon: Furious • Head: Balanced Mind • Robe: Aggression • Boots: Toughness",
        "combo": "افتح Fire Wall (W) بينك وبين اللي بيقرب + اشحن Pyroblast (E) يشيل نص دمه في ضربة واحدة!",
        "why": "سريع وممتع في الـ Corrupted Dungeons والـ Mists وسعره رخيص جداً.",
    },
    {
        "id": "bloodletter_mists",
        "category": "mists",
        "tree": "Daggers",
        "title": "🗡️ Bloodletter + Mistcaller — ملك الهروب والقنص (~180K)",
        "tier_tag": "T4.1–T5.1 • Mobility King",
        "cost": 180_000,
        "min_silver": 1_200_000,
        "fun_tag": "💨 محدش يقدر يمسكك + تخطف الصناديق",
        "slots": [
            ("Weapon", "T4_MAIN_RAPIER_MORGANA", "Adept's Bloodletter"),
            ("Offhand", "T4_OFF_HORN_KEEPER", "Adept's Mistcaller"),
            ("Head", "T4_HEAD_CLOTH_SET2", "Adept's Mage Cowl"),
            ("Armor", "T4_ARMOR_LEATHER_SET3", "Adept's Assassin Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPEITEM_UNDEAD", "Adept's Undead Cape"),
            ("Mount", "T4_MOUNT_HORSE", "Adept's Riding Horse"),
            ("Food", "T8_MEAL_STEW", "Beef Stew"),
            ("Potion", "T8_POTION_CLEANSE", "Invisibility Potion"),
        ],
        "skills": "Q: Deadly Swipe (Q2) • W: Dash (W1) / Chain Slash • E: Lunging Stabs (Execute <40% HP!) • Jacket (R): Ambush • Boots (F): Wanderlust",
        "passives": "Weapon: Deep Cuts • Head: Aggression • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "عندك 3 داشات (Q + W + E) + اختفاء (Jacket) + Undead Cape — مثالي لخطف صناديق الـ Abbey واصطياد أي لاعب دمه أقل من 40%!",
        "why": "أفضل سلاح في اللعبة للحركة السريعة، خطف الصناديق، والبقاء حي في الـ Lethal Mists.",
    },
    {
        "id": "carving_pro",
        "category": "pvp",
        "tree": "Swords",
        "title": "⚔️ Carving Sword — وحش الـ Mists والـ 1v1 (~350K)",
        "tier_tag": "T6.1 • Meta Pro",
        "cost": 350_000,
        "min_silver": 3_500_000,
        "fun_tag": "👑 أقوى سلاح سولو Meta في الـ Mists",
        "slots": [
            ("Weapon", "T4_2H_CLEAVER_HELL", "Adept's Carving Sword"),
            ("Head", "T4_HEAD_CLOTH_HELL", "Adept's Fiend Cowl"),
            ("Armor", "T4_ARMOR_LEATHER_SET3", "Adept's Assassin Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPEITEM_UNDEAD", "Adept's Undead Cape"),
            ("Mount", "T5_MOUNT_ARMORED_HORSE", "Expert's Armored Horse"),
            ("Food", "T8_MEAL_STEW", "Beef Stew"),
            ("Potion", "T4_POTION_HEAL", "Major Healing Potion"),
        ],
        "skills": "Q: Heroic Cleave (Q2) • W: Iron Will (W2) • E: Fearless Strike (تكسير الدرع!) • Head (D): Purge • Jacket (R): Ambush • Boots (F): Wanderlust",
        "passives": "Weapon: Deep Cuts • Head: Aggression • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "اجمع 3 ستاك Q + افتح W2 + اضرب E تكسر درعه، ولو فتح Boots تجري وراه تمسحله الـ Sprint بـ Fiend Cowl (D)!",
        "why": "أقوى بيلد احترافي بعد ما تجمّع فلوس وتسبّك Swords — بتسيطر بيه على الـ Mists والـ Abbey.",
    },
    {
        "id": "doublebladed_fast",
        "category": "mists",
        "tree": "Quarterstaffs",
        "title": "🌀 Double Bladed Staff — ملك الـ Abbey والسرعة (~220K)",
        "tier_tag": "T5.1 • Untouchable",
        "cost": 220_000,
        "min_silver": 1_800_000,
        "fun_tag": "⚡ أسرع لوت في الـ Mists و0 موت",
        "slots": [
            ("Weapon", "T4_2H_DOUBLEBLADEDSTAFF", "Adept's Double Bladed Staff"),
            ("Head", "T4_HEAD_CLOTH_SET2", "Adept's Mage Cowl"),
            ("Armor", "T4_ARMOR_LEATHER_SET3", "Adept's Assassin Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPEITEM_FW_THETFORD", "Adept's Thetford Cape"),
            ("Mount", "T4_MOUNT_HORSE", "Adept's Riding Horse"),
            ("Food", "T8_MEAL_STEW", "Beef Stew"),
            ("Potion", "T8_POTION_CLEANSE", "Invisibility Potion"),
        ],
        "skills": "Q: Cartwheel (Q2) • W: Stun Run (W3) • E: Vault Attack • Jacket (R): Ambush • Boots (F): Wanderlust",
        "passives": "Weapon: Energetic • Head: Aggression • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "تطير بين الكامبات والصناديق بـ E + W3، والـ Thetford Cape يمسح الوحوش بسرعة — مستحيل حد يلحقك!",
        "why": "رقم 1 لو عايز تلعب Mists + Abbey بأعلى سرعة وأقل نسبة موت في اللعبة.",
    },
    {
        "id": "gather_starter_escape",
        "category": "gather",
        "tree": "Gathering",
        "title": "⛏️ بيلد التجميع الآمن من 0 Spec — هروب مضمون (~85K)",
        "tier_tag": "T4 • Zero-Death Gather",
        "cost": 85_000,
        "min_silver": 200_000,
        "fun_tag": "💎 أرباح +45% مع Pork Pie + Journals",
        "slots": [
            ("Weapon", "T4_MAIN_RAPIER_MORGANA", "Adept's Bloodletter"),
            ("Offhand", "T4_OFF_HORN_KEEPER", "Adept's Mistcaller"),
            ("Head", "T4_HEAD_GATHERER_HIDE", "Adept's Skinner Cap"),
            ("Armor", "T4_ARMOR_GATHERER_HIDE", "Adept's Skinner Garb"),
            ("Shoes", "T4_SHOES_GATHERER_ORE", "Adept's Miner Workboots"),
            ("Cape", "T4_CAPEITEM_FW_FORTSTERLING", "Adept's Fort Sterling Cape"),
            ("Mount", "T4_MOUNT_GIANTSTAG", "Adept's Riding Stag"),
            ("Food", "T7_MEAL_PIE", "Pork Pie"),
            ("Potion", "T8_POTION_CLEANSE", "Invisibility Potion"),
        ],
        "skills": "Weapon: Deadly Swipe (Q2) + Dash (W1) + E • Garb (R): Ambush / Hide Animal Poison • Boots (F): Flee (أسرع جري 120%!) • Potion: Invis",
        "passives": "Cape: Untouchable (يفك أول Stun من الجانكر أوتوماتيك!) • Tool: حسب المورد + Journals فاضية في الشنطة",
        "combo": "لو جانكر نزل عليك: Fort Sterling Cape يفك الـ Stun ← اضغط Miner Boots (F) + Invis Potion فوراً وتختفي من شاشته تماماً!",
        "why": "التوليفة السرية للتجميع في الـ BZ والـ Mists — بتديك +15% موارد من Pork Pie و+30% من الـ Journals وهروب 99%.",
    },
    {
        "id": "bearpaws_gank_pro",
        "category": "pvp",
        "tree": "Axes",
        "title": "🐻 Bear Paws — صيّاد الأعداء والدنجنات (~320K)",
        "tier_tag": "T6 • Hunter / PvP",
        "cost": 320_000,
        "min_silver": 3_000_000,
        "fun_tag": "🩸 نزيف مجنون + سرعة مطاردة",
        "slots": [
            ("Weapon", "T4_2H_DUALAXE_KEEPER", "Adept's Bear Paws"),
            ("Head", "T4_HEAD_CLOTH_HELL", "Adept's Fiend Cowl"),
            ("Armor", "T4_ARMOR_LEATHER_SET3", "Adept's Assassin Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPEITEM_UNDEAD", "Adept's Undead Cape"),
            ("Mount", "T6_MOUNT_DIREWOLF", "Master's Direwolf"),
            ("Food", "T8_MEAL_STEW", "Beef Stew"),
            ("Potion", "T4_POTION_COOLDOWN", "Major Poison Potion"),
        ],
        "skills": "Q: Rending Rage (Q3) • W: Adrenaline Boost (W2) • E: Razor Cut (تقطع الماونت!) • Head (D): Purge • Jacket (R): Ambush • Boots (F): Wanderlust",
        "passives": "Weapon: Deep Cuts • Head: Aggression • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "ارمي Poison + E تقطعه من على الماونت + Q3 تلاحقه بدمج نزيف رهيب + Fiend Cowl تمسحله الـ Boots!",
        "why": "لو وصلت مرحلة Super-Hero وحبيت تجرب صيد الـ Juicy Loot بنفسك، ده ملك المطاردة في ألبيون.",
    },
    {
        "id": "prowling_pro",
        "category": "mists",
        "tree": "Shapeshifter",
        "title": "🐆 Prowling Staff — الفهد القاتل (أعلى متعة ~450K)",
        "tier_tag": "T5.1–T6 • Pro Fun Meta",
        "cost": 450_000,
        "min_silver": 4_500_000,
        "fun_tag": "🐆 تحوّل لفهد + اختفاء + دمج خرافي",
        "slots": [
            ("Weapon", "T4_2H_SHAPESHIFTER_MORGANA", "Adept's Prowling Staff"),
            ("Head", "T4_HEAD_LEATHER_SET2", "Adept's Hunter Hood"),
            ("Armor", "T4_ARMOR_LEATHER_SET3", "Adept's Assassin Jacket"),
            ("Shoes", "T4_SHOES_PLATE_SET1", "Adept's Soldier Boots"),
            ("Cape", "T4_CAPEITEM_UNDEAD", "Adept's Undead Cape"),
            ("Mount", "T5_MOUNT_ARMORED_HORSE", "Expert's Armored Horse"),
            ("Food", "T8_MEAL_STEW", "Beef Stew"),
            ("Potion", "T4_POTION_HEAL", "Major Healing Potion"),
        ],
        "skills": "Q: Reality Fissure • W: Distortion • E: Panther Form (اختفاء + قفزة Execute!) • Jacket (R): Ambush • Boots (F): Wanderlust",
        "passives": "Weapon: Shift Charges • Head: Balanced Mind • Jacket: Balanced Mind • Boots: Toughness",
        "combo": "اجمع شحنات في شكل الإنسان ثم اتحوّل فهد (E) واختفي وانقض على الوحش أو الخصم بدمج انفجاري!",
        "why": "أمتع سلاح حديث في ألبيون بعد ما تبني اقتصادك وتعدّي 4M+ سيلفر.",
    },
]


class SuperHeroBrain:
    """VenDetta v24.0 APEX Brain — Friendly Egyptian Peer Coach + 10x Bankroll Build Engine."""

    @staticmethod
    def get_builds_for_filter(silver: int, filter_key: str = "auto", focus_mode: str = "dual", my_ip: int = 900, silver_known: bool = True) -> list[dict]:
        """v25.0 Strict Bankroll Affordability: NEVER recommends a 70K kit if user has < 150K or 0 Silver!"""
        if filter_key == "all":
            return list(ALL_BUILDS)
        if filter_key != "auto":
            return [b for b in ALL_BUILDS if b["category"] == filter_key] or list(ALL_BUILDS[:4])

        want_cat = "gather" if focus_mode in ("money", "gather") else ("mists" if focus_mode == "mists" else "fame")
        if not silver_known:
            # Wallet not synced yet: show Zero-Silver + 22K T4.0 safe options first!
            return [b for b in ALL_BUILDS if b["cost"] <= 25_000] + [b for b in ALL_BUILDS if b["id"] == "battleaxe_starter"]

        if silver < 25_000:
            return [b for b in ALL_BUILDS if b["id"] in ("zero_silver_recovery", "t40_ultra_budget", "t40_gather_budget")]

        if silver < 150_000:
            cands = [b for b in ALL_BUILDS if b["cost"] <= max(25_000, int(silver * 0.45))]
            cands.sort(key=lambda b: (0 if b["category"] == want_cat else 1, 0 if b["cost"] > 0 else 1))
            return cands[:4]

        safe_budget = max(65_000, int(silver * 0.15))
        affordable = [b for b in ALL_BUILDS if b["min_silver"] <= silver and b["cost"] > 0]
        if not affordable:
            affordable = ALL_BUILDS[:4]
        affordable.sort(key=lambda b: (
            0 if b["category"] == want_cat else (1 if b["category"] == "mists" else 2),
            0 if b["cost"] <= safe_budget else 1,
            -b["cost"] if b["cost"] <= safe_budget else b["cost"],
        ))
        return affordable[:5]

    @staticmethod
    def recommend_build(silver: int, focus_mode: str = "fame", my_ip: int = 900, silver_known: bool = True) -> dict:
        lst = SuperHeroBrain.get_builds_for_filter(silver, "auto", focus_mode, my_ip, silver_known=silver_known)
        b = dict(lst[0])
        safe_budget = int(silver * 0.15) if (silver_known and silver >= 25_000) else 0
        b["safe_budget"] = safe_budget
        b["gear"] = " • ".join(nm for _, _, nm in b["slots"][:6])
        b["food"] = " + ".join(nm for sl, _, nm in b["slots"] if sl in ("Food", "Potion")) or "أي أكل متاح"
        if not silver_known:
            b["rule_note"] = "اعبر بوابة ماب أو خد 1 سيلفر عشان أقرأ رصيدك الحقيقي — ومؤقتاً دي أرخص خطة بدون مصاريف!"
        elif silver < 25_000:
            b["rule_note"] = f"رصيدك الحالي {silver:,} سيلفر فقط — متصرفش جنيه في أطقم دلوقتي، اجمع أول 100K في Yellow Zone بأمان 100%!"
        elif silver < 150_000:
            b["rule_note"] = f"رصيدك {silver//1000:,}K سيلفر — أقصى طقم آمن ليك دلوقتي ~22K (T4.0 Flat) عشان متخسرش كل فلوسك!"
        else:
            b["rule_note"] = f"قاعدة الأمان: أقصى سعر طقم مناسب لرصيدك ({silver/1_000_000:.2f}M) هو ~{safe_budget//1000:,}K سيلفر."
        return b

    @staticmethod
    def analyze_situation(
        *,
        char_name: str = "",
        silver: int,
        silver_known: bool = True,
        gold_price: int = 0,
        premium_price: int = 28_000_000,
        bag_value: int,
        own_ip: int,
        learning_points: int,
        focus_points: int,
        might_points: int,
        journal_claimable: int,
        tools_tier: dict,
        zone_name: str,
        zone_pvp: str,
        zone_tier: int,
        zone_elapsed_sec: float,
        session_elapsed_sec: float = 0.0,
        fresh_pct: int,
        fame_per_hr: int,
        silver_per_hr: int,
        focus_mode: str,
        top_zone_name: str,
        top_zone_city: str,
        has_safe_portal: bool,
        ganker_count: int,
    ) -> dict:
        """Egyptian-Arabic friendly peer coaching with English Albion terms — zero boring spam!"""
        utc_h = datetime.datetime.now(datetime.timezone.utc).hour
        is_off_peak = (1 <= utc_h <= 13)
        hi_name = f"يا {char_name}" if char_name else "يا بطل"

        # 1. Spec & Premium ETAs
        if fame_per_hr >= 40_000:
            hrs_100 = 16_900_000 / fame_per_hr
            spec_eta = f"⚡ فاضل ~{hrs_100:.1f} ساعة للـ 100 Spec (معدلك {fame_per_hr//1000:,}K Fame/hr)"
        else:
            spec_eta = "⚡ اضرب أول شوية وحوش مطوّرة في الـ BZ أو Abbey عشان نحسبلك عدّاد الـ 100 Spec"

        prem_m = premium_price / 1_000_000.0
        g_note = f" (Gold: {gold_price:,})" if gold_price > 0 else ""
        if silver_per_hr >= 40_000:
            rem_s = max(0, premium_price - max(0, silver))
            hrs_prem = rem_s / silver_per_hr
            prem_eta = f"👑 Premium ({prem_m:.1f}M{g_note}): فاضل ~{hrs_prem:.1f} ساعة" if rem_s > 0 else f"👑 مبروك! معاك تمن الـ Premium ({prem_m:.1f}M)!"
        else:
            prem_eta = f"👑 سعر الـ Premium الحي الآن: {prem_m:.1f}M{g_note}"

        # 2. LP / Focus / Stage Progress Tip
        max_tool_t = max(tools_tier.values()) if tools_tier else 4
        if learning_points >= 50 and max_tool_t < 8:
            lp_tip = f"💡 نصيحة دهب ({learning_points} LP): اوعى تصرف الـ LP على القتال! سيبه تفتح بيه Gathering Tool T{min(8, max_tool_t+1)} عند 20% — بتختصر شهور!"
        elif focus_points >= 10_000:
            lp_tip = f"🔥 الـ Focus بتاعك مليان ({focus_points:,})! حرام يضيع — اعمل Refining في Martlock أو Lymhurst وطلّع سيلفر مضمون."
        else:
            lp_tip = f"🪪 LP: {learning_points}  •  Focus: {focus_points:,}  •  Might: {might_points:,}  •  {'🟢 أوروبا هادية (Off-Peak)' if is_off_peak else '🔴 أوروبا ذروة (Peak)'}"

        # 3. Anti-Boredom Fun Pivot (only kicks in gently after 35+ mins so you never get bored!)
        fun_tip = ""
        if session_elapsed_sec >= 2100 and zone_pvp == "black":
            if focus_mode == "fame":
                fun_tip = "🎮 تغيير جو: لو زهقت من الوحوش، خش أول Rare Mist أو Knightfall Abbey تلاقيها — متعة عالية ولوت بمئات الألوف!"
            elif focus_mode == "money":
                fun_tip = "🎮 تغيير جو: لو زهقت من التجميع، اضغط [F6 فيم فقط] وامسحلك كام وحش ⚡S أو درون كنز ترفع بيهم السبيك!"
            else:
                fun_tip = "🎮 تغيير جو: جرّب بيلد جديد من تبويب (🛒 البيلدات والسوق) زي 1H Cursed أو Bloodletter واصطادلك صيدة في الـ Mists!"

        # 4. Decision Tree (#1 Action Right Now — Clear, Conversational Egyptian Arabic!)
        kit_cost = 65_000 if own_ip < 1020 else (150_000 if own_ip < 1180 else 350_000)

        if ganker_count > 0 and zone_pvp in ("red", "black"):
            return {
                "headline": f"🚨 اصحى {hi_name}! فيه {ganker_count} Ganker في مدى 85m — اركب ماونتك واهرب فوراً!",
                "detail": "خليك فوق الحصان ومتطمعش في أي وحش — اسحب نفسك لأقرب بوابة Mist أو بوابة S.A.F.E. Portal الخضراء.",
                "color": "#DC2626", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
            }

        if zone_pvp in ("red", "black") and bag_value >= max(240_000, kit_cost * 4):
            ret_hint = "ارجع على بوابة S.A.F.E. Portal الخضراء" if has_safe_portal else "اعمل Recall بحرف (R) للمدينة"
            mult_x = max(4, bag_value // max(1, kit_cost))
            return {
                "headline": f"💰 اربح واهرب {hi_name}! شنطتك فيها ~{bag_value//1000:,}K سيلفر ({mult_x}× تمن طقمك)!",
                "detail": f"دي القاعدة اللي بتكسبك كل الطلعات: {ret_hint}، بيع اللوت، واشتري طقمين احتياطي في البنك عشان تفضل كسبان 100%.",
                "color": "#CA8A04", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
            }

        if journal_claimable > 0:
            return {
                "headline": f"🏆 رزق مجاني {hi_name}! عندك {journal_claimable} جائزة جاهزة في Albion Journal — اضغط (J) واستلمها!",
                "detail": "جوائز الـ Journal في بداية الأكونت بتديك كتب Fame وسيلفر ببلاش هتطيرلك السبيك في دقايق!",
                "color": "#7C3AED", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
            }

        # v25.0 REAL BROKE / ZERO-SILVER PROTECTION: NEVER tell a broke player to buy a 70K kit or risk BZ!
        if silver_known and silver < 25_000 and zone_pvp in ("safe", "yellow"):
            return {
                "headline": f"🆘 معاك {silver:,} سيلفر بس {hi_name} — متصرفش جنيه واجمع أول 100K في أمان!",
                "detail": "العب باللبس اللي عليك دلوقتي في Yellow/Blue Zone، افتح Albion Journal (J) استلم الجوائز المجانية + فعّل Faction Flag واقتل وحوش مطوّرة أو اجمع .1/.2 لحد ما توصل 100K–150K!",
                "color": "#0284C7", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
            }

        if silver_known and 25_000 <= silver < 150_000 and zone_pvp in ("safe", "yellow"):
            return {
                "headline": f"🪙 معاك {silver//1000:,}K سيلفر {hi_name} — العب بطقم T4.0 رخيص (~22K) وكبّر رصيدك لـ 150K الأول!",
                "detail": "متجيبش طقم 70K دلوقتي عشان لو متّ ما تفلسش! كمل في Yellow Zone / Non-Lethal Mists بـ Faction Flag أو ادخل S.A.F.E. بطقم T4.0 بـ 22K بس.",
                "color": "#0891B2", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
            }

        if zone_pvp in ("safe", "yellow") and zone_name:
            rec_txt = f"ماب {top_zone_name} (بوابة {top_zone_city})" if top_zone_name else "Black Zone T5/T6 من Thetford أو S.A.F.E. Portal"
            kit_hint = "طقم Battleaxe/Dual Swords T4.1 (~65K)" if (silver_known and silver >= 150_000) else "طقم T4.0 اقتصادي (~22K) حسب رصيدك"
            return {
                "headline": f"🚀 يلا بينا {hi_name}! أنت في {zone_name} — جاهز للـ Black Zone تضاعف الفيم 4×!",
                "detail": f"خد {kit_hint} من تبويب البيلدات، وروح {rec_txt} (أو ادخل S.A.F.E. Portal) واضغط [F6 فيم فقط].",
                "color": "#0891B2", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
            }

        if zone_pvp == "black" and zone_elapsed_sec >= 90 and fresh_pct <= 28 and fame_per_hr < 180_000:
            rec_txt = f"{top_zone_name} ({top_zone_city})" if top_zone_name else "ماب مجاورة أو أول بوابة Mist"
            return {
                "headline": f"⚠️ الماب دي ({zone_name}) محلوقة {hi_name} — متضيعش وقتك وانقل على {rec_txt}!",
                "detail": "السر إنك تختصر شهور هو إنك متقعدش في ماب ميتة؛ ادخل أول Rare Mist أو انقل الماب البديلة من تبويب (🧭 الخريطة وأحسن ماب).",
                "color": "#D97706", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
            }

        if zone_pvp == "black":
            mode_ar = "🦸‍♂️ فيم فقط [F6]" if focus_mode == "fame" else ("💰 فلوس وبريميم [F7]" if focus_mode == "money" else "⚔️ الوضع المزدوج")
            clk_s = "وقت هدوء تحفة في Europe والجانكرز قليلين" if is_off_peak else "وقت ذروة — خليك دايماً جنب الحصان خطوتين بس"
            return {
                "headline": f"🔥 الله ينور {hi_name}! أنت في {zone_name} (T{zone_tier} BZ) — كمّل على وضع {mode_ar}!",
                "detail": f"{clk_s} • قنّص وحوش ⚡S وبوابات Knightfall Abbey وموارد .2–.4، وأول ما الشنطة تعدّي 300K اعمل Recall وثبّت المكسب.",
                "color": "#15803D", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
            }

        return {
            "headline": f"👋 أهلاً {hi_name} في VenDetta APEX OS — اعبر أي بوابة ماب وهظبطلك كل حاجة أوتوماتيك!",
            "detail": "اختار هدف طلعتك فوق ([F6 فيم] أو [F7 فلوس])، والرادار هيقرأ سيلفرك وأدواتك والـ IP بتاعك ويقولك أحسن ماب وبيلد لحظة بلحظة.",
            "color": "#0284C7", "spec_eta": spec_eta, "prem_eta": prem_eta, "lp_tip": lp_tip, "fun_tip": fun_tip,
        }
