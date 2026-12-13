"""
unlockables_data.py — Central definitions for all unlockable cosmetic items.

Single source of truth for:
  • Logos (main menu banners)
  • Icons (player portrait heroines)
  • Emoji Messages (in-match chat pings)
  • Cardbacks (card-back skins)

Each item has an unlock_type: "default" (always owned), "quest" (achievement),
"store" (purchasable with in-game currency), or "iap" (real-money purchase,
wired later).

Helper functions at the bottom of the file let callers check unlock status
against a PlayerProgress-derived dictionary.
"""

from typing import Optional
import game_assets

# ============================================================================
# LOGOS — main menu title banners
# ============================================================================
# Logo1.png is the default starter. The 5 colour variants are unlocked via
# quests (play 500 cards of the matching colour).

LOGOS = [
    # ── Default (always owned) ──
    {
        "id": "logo_default",
        "name": "Classic Logo",
        "path": game_assets.card_art_path('banners/Logo1.png'),
        "unlock_type": "default",
    },
    # ── Quest-unlockable logos ──
    {
        "id": "logo_black",
        "name": "Obsidian Logo",
        "path": game_assets.card_art_path('banners/BlackLogo1.png'),
        "unlock_type": "quest",
        "size_scale": 0.6,
        "quest_id": "play_black_cards_500",
        "category": "play_black_cards",
        "target": 500,
    },
    {
        "id": "logo_blue",
        "name": "Azure Logo",
        "path": game_assets.card_art_path('banners/BlueLogo1.png'),
        "unlock_type": "quest",
        "size_scale": 0.6,
        "quest_id": "play_blue_cards_500",
        "category": "play_blue_cards",
        "target": 500,
    },
    {
        "id": "logo_green",
        "name": "Verdant Logo",
        "path": game_assets.card_art_path('banners/GreenLogo1.png'),
        "unlock_type": "quest",
        "size_scale": 0.6,
        "quest_id": "play_green_cards_500",
        "category": "play_green_cards",
        "target": 500,
    },
    {
        "id": "logo_pink",
        "name": "Rose Logo",
        "path": game_assets.card_art_path('banners/PinkLogo1.png'),
        "unlock_type": "quest",
        "size_scale": 0.6,
        "quest_id": "play_pink_cards_500",
        "category": "play_pink_cards",
        "target": 500,
    },
    {
        "id": "logo_white",
        "name": "Ivory Logo",
        "path": game_assets.card_art_path('banners/WhiteLogo1.png'),
        "unlock_type": "quest",
        "size_scale": 0.6,
        "quest_id": "play_white_cards_500",
        "category": "play_white_cards",
        "target": 500,
    },
]

# Quick lookup
LOGOS_BY_ID: dict[str, dict] = {l["id"]: l for l in LOGOS}

# ============================================================================
# ICONS — player portrait / heroine avatars
# ============================================================================
# Unlocked via quests: play a specific heroine 25 times → earn her icon.
# Heroine card numbers come from card_db.xml (Set 1, cards 1–35).
#
# `has_art`: True if a PNG exists in card_art/icons/ right now.
# Icons without art will automatically resolve once the art file is added.

ICONS = [
    # ── Heroine icons (card_number -> icon mapping) ──
    {"id": "icon_serena",      "name": "Serena",        "path": game_assets.card_art_path('icons/Serena_Icon.png'),      "heroine_card_number": 1,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_1_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_rosaria",     "name": "Rosaria",       "path": game_assets.card_art_path('icons/Rosaria_Icon.png'),     "heroine_card_number": 2,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_2_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_aurora",      "name": "Aurora",        "path": game_assets.card_art_path('icons/Aurora_Icon.png'),      "heroine_card_number": 3,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_3_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_luna",        "name": "Luna",          "path": game_assets.card_art_path('icons/Luna_Icon.png'),        "heroine_card_number": 4,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_4_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_tuuli",       "name": "Tuuli",         "path": game_assets.card_art_path('icons/Tuuli_Icon.png'),       "heroine_card_number": 5,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_5_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_tina",        "name": "Tina",          "path": game_assets.card_art_path('icons/Tina_Icon.png'),        "heroine_card_number": 6,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_6_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_cassandra",   "name": "Cassandra",     "path": game_assets.card_art_path('icons/Cassandra_Icon.png'),   "heroine_card_number": 7,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_7_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_vivienne",    "name": "Vivienne",      "path": game_assets.card_art_path('icons/Vivienne_Icon.png'),    "heroine_card_number": 8,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_8_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_elyra",       "name": "Elyra",         "path": game_assets.card_art_path('icons/Elyra_Icon.png'),       "heroine_card_number": 9,  "has_art": True,  "unlock_type": "quest", "quest_id": "play_heroine_9_25",  "category": "play_specific_heroine", "target": 25},
    {"id": "icon_naomi",       "name": "Naomi",         "path": game_assets.card_art_path('icons/Naomi_Icon.png'),       "heroine_card_number": 10, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_10_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_preesh",      "name": "Preesh",        "path": game_assets.card_art_path('icons/Preesh_Icon.png'),      "heroine_card_number": 11, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_11_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_morgana",     "name": "Morgana",       "path": game_assets.card_art_path('icons/Morgana_Icon.png'),     "heroine_card_number": 12, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_12_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_vesper",      "name": "Vesper",        "path": game_assets.card_art_path('icons/Vesper_Icon.png'),      "heroine_card_number": 13, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_13_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_liora",       "name": "Liora",         "path": game_assets.card_art_path('icons/Liora_Icon.png'),       "heroine_card_number": 14, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_14_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_amelia",      "name": "Amelia",        "path": game_assets.card_art_path('icons/Amelia_Icon.png'),      "heroine_card_number": 15, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_15_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_seraphine",   "name": "Seraphine",     "path": game_assets.card_art_path('icons/Seraphine_Icon.png'),   "heroine_card_number": 16, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_16_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_nysa",        "name": "Nysa",          "path": game_assets.card_art_path('icons/Anysa_Icon.png'),        "heroine_card_number": 17, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_17_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_clara",       "name": "Clara",         "path": game_assets.card_art_path('icons/Clara_Icon.png'),       "heroine_card_number": 18, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_18_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_karina",      "name": "Karina",        "path": game_assets.card_art_path('icons/Karina_Icon.png'),      "heroine_card_number": 19, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_19_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_elyse",       "name": "Elyse",         "path": game_assets.card_art_path('icons/Elyse_Icon.png'),       "heroine_card_number": 20, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_20_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_talia",       "name": "Talia",         "path": game_assets.card_art_path('icons/Talia_Icon.png'),       "heroine_card_number": 21, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_21_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_freya",       "name": "Freya",         "path": game_assets.card_art_path('icons/Freya_Icon.png'),       "heroine_card_number": 22, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_22_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_zara",        "name": "Zara",          "path": game_assets.card_art_path('icons/Zara_Icon.png'),        "heroine_card_number": 23, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_23_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_elara",       "name": "Elara",         "path": game_assets.card_art_path('icons/Elara_Icon.png'),       "heroine_card_number": 24, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_24_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_celine",      "name": "Celine",        "path": game_assets.card_art_path('icons/Celine_Icon.png'),      "heroine_card_number": 25, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_25_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_ulu",         "name": "Ulu",           "path": game_assets.card_art_path('icons/Ulu_Icon.png'),         "heroine_card_number": 26, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_26_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_astrid",      "name": "Astrid",        "path": game_assets.card_art_path('icons/Astrid_Icon.png'),      "heroine_card_number": 27, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_27_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_fiora",       "name": "Fiora",         "path": game_assets.card_art_path('icons/Fiora_Icon.png'),       "heroine_card_number": 28, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_28_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_celestine",   "name": "Celestine",     "path": game_assets.card_art_path('icons/Celestine_Icon.png'),   "heroine_card_number": 29, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_29_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_vanya",       "name": "Vanya",         "path": game_assets.card_art_path('icons/Vanya_Icon.png'),       "heroine_card_number": 30, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_30_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_thalara",     "name": "Thalara",       "path": game_assets.card_art_path('icons/Thalara_Icon.png'),     "heroine_card_number": 31, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_31_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_kivvy",       "name": "Kivvy",         "path": game_assets.card_art_path('icons/Kivvy_Icon.png'),       "heroine_card_number": 32, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_32_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_orlaya",      "name": "Orlaya",        "path": game_assets.card_art_path('icons/Orlaya_Icon.png'),      "heroine_card_number": 33, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_33_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_eirwyn",      "name": "Eirwyn",        "path": game_assets.card_art_path('icons/Eirwyn_Icon.png'),      "heroine_card_number": 34, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_34_25", "category": "play_specific_heroine", "target": 25},
    {"id": "icon_lixie",       "name": "Lixie",         "path": game_assets.card_art_path('icons/Lixie_Icon.png'),       "heroine_card_number": 35, "has_art": True, "unlock_type": "quest", "quest_id": "play_heroine_35_25", "category": "play_specific_heroine", "target": 25},
    # ── Future icons (no art yet, quest exists for when art is added) ──        
    # ── Trivia rewards ──
    {"id": "icon_trivia_master", "name": "Trivia Master", "path": game_assets.card_art_path('icons/Trivia_Icon.png'), "unlock_type": "quest", "quest_id": "recall_heroines", "category": "trivia_completion", "target": 1, "has_art": True},
]

# Quick lookup helpers
ICONS_BY_ID: dict[str, dict] = {i["id"]: i for i in ICONS}
ICONS_BY_CARD_NUMBER: dict[int, dict] = {
    i["heroine_card_number"]: i for i in ICONS if "heroine_card_number" in i
}

# ============================================================================
# EMOJIS — in-match chat messages (emoji-style icons)
# ============================================================================
# 20 emoji slots. Players can equip up to 4 at a time.
# Unlock type "iap" = purchased with real money (wiring deferred).
# Art paths are placeholders until emoji PNGs are created.

EMOJIS = [
    # ── Store-purchasable emojis (5000 currency each) ──
    {"id": "emoji_smile",     "name": "Smile",     "path": game_assets.card_art_path('emotes/smile.png'),     "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_heart",     "name": "Heart",     "path": game_assets.card_art_path('emotes/heart.png'),     "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_thumbsup",  "name": "Thumbs Up", "path": game_assets.card_art_path('emotes/thumbsup.png'),  "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_star",      "name": "Star",      "path": game_assets.card_art_path('emotes/star.png'),      "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_fire",      "name": "Fire",      "path": game_assets.card_art_path('emotes/fire.png'),      "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_crown",     "name": "Crown",     "path": game_assets.card_art_path('emotes/crown.png'),     "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_skull",     "name": "Skull",     "path": game_assets.card_art_path('emotes/skull.png'),     "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_cry",       "name": "Cry",       "path": game_assets.card_art_path('emotes/cry.png'),       "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_clap",      "name": "Clap",      "path": game_assets.card_art_path('emotes/clap.png'),      "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_peace",     "name": "Peace",     "path": game_assets.card_art_path('emotes/peace.png'),     "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_coffee",    "name": "Coffee",    "path": game_assets.card_art_path('emotes/coffee.png'),    "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_cat",       "name": "Cat",       "path": game_assets.card_art_path('emotes/cat.png'),       "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_ghost",     "name": "Ghost",     "path": game_assets.card_art_path('emotes/ghost.png'),     "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_poop",      "name": "Poop",      "path": game_assets.card_art_path('emotes/poop.png'),      "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_party",     "name": "Party",     "path": game_assets.card_art_path('emotes/party.png'),     "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_thumbsdown","name": "Thumbs Down","path":game_assets.card_art_path('emotes/thumbsdown.png'),"unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_moon",      "name": "Moon",      "path": game_assets.card_art_path('emotes/moon.png'),      "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_sun",       "name": "Sun",       "path": game_assets.card_art_path('emotes/sun.png'),       "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_lightning", "name": "Lightning", "path": game_assets.card_art_path('emotes/lightning.png'), "unlock_type": "store", "price_currency": 5000},
    {"id": "emoji_question",  "name": "Question",  "path": game_assets.card_art_path('emotes/question.png'),  "unlock_type": "store", "price_currency": 5000},
    # ── Reserved slots for future emojis ──
    # {"id": "emoji_21",  "name": "TBD",  "path": game_assets.card_art_path('emojis/emoji_21.png'),  "unlock_type": "store", "price_currency": 500},
    # {"id": "emoji_22",  "name": "TBD",  "path": game_assets.card_art_path('emojis/emoji_22.png'),  "unlock_type": "store", "price_currency": 500},
    # {"id": "emoji_23",  "name": "TBD",  "path": game_assets.card_art_path('emojis/emoji_23.png'),  "unlock_type": "store", "price_currency": 500},
]

EMOJIS_BY_ID: dict[str, dict] = {e["id"]: e for e in EMOJIS}

# ============================================================================
# CARDBACKS — card-back skins
# ============================================================================
# 56 cardbacks exist in card_art/cardbacks/.  All are "store" type:
# purchased with in-game currency (1000 each).
# The default cardback (card_art/cardback.png) is always owned.
#
# Names are per-skin, not per-family: the art in each family is unrelated
# beyond its palette, so "Green Pattern 6" said nothing about what a cardback
# looks like. Each name below describes the piece itself.
_CARDBACK_NAMES = {
    # ── bg: pale/forest green, skulls and bone ──
    "cb_bg1": "Sage Filigree",       # pale sage, fine dark frame, corner skulls
    "cb_bg2": "Briar Skulls",         # saturated green, thorn vines, green skulls
    "cb_bg3": "Thornvault",           # near-black bramble, single skull below
    "cb_bg4": "Bone Trellis",         # white twig frame, bleached skull, cobwebs
    "cb_bg5": "Deadwood Vigil",       # faint solitary tree between two skulls
    "cb_bg6": "Rootbound",            # twisted root border on deep green
    "cb_bg7": "Skullguard",           # skulls at all four corners
    "cb_bg8": "Willow Ossuary",       # weeping willow above a skull cluster

    # ── bp: pink and black, neon and lace ──
    "cb_bp1": "Neon Requiem",         # black field, hot-pink neon frame, sparkles
    "cb_bp2": "Rose Lace",            # pink field, black lace trim and skulls
    "cb_bp3": "Daggerheart",          # hearts at the corners, dagger blades inward
    "cb_bp4": "Sugar Shrine",         # crowded pink-and-white skulls and hearts
    "cb_bp5": "Pink Ossuary",         # pale pink field, ornate skull frame
    "cb_bp6": "Skulldust",            # pink field, dark skull frame at the top
    "cb_bp7": "Crimson Bones",        # mauve field, blood-red frame, corner skulls
    "cb_bp8": "Neon Skulls",          # vivid black-and-pink, pink skulls at corners

    # ── gp: green landscape with pink blossom ──
    "cb_gp1": "Painted Boughs",       # muted green, blossom branches, ink-wash feel
    "cb_gp2": "Magnolia Mist",        # pale mint, pink flowers all round
    "cb_gp3": "Misty Orchard",        # deep green, blossom trees framing a forest
    "cb_gp4": "Lakeside Petals",      # misty green lake, blossoms upper left
    "cb_gp5": "Mountain Bloom",       # dark green, mountain haze, blossom branch
    "cb_gp6": "Peach Dusk",           # blossom overhead, peach sunset on the water
    "cb_gp7": "Petalfall",            # green field, blossom branch and gold corner
    "cb_gp8": "Blossom Canopy",       # heavy pink blossom in every corner

    # ── gw: green gem, arched windows, ivy ──
    "cb_gw1": "Emerald Pendant",      # pale field, green gem above and below
    "cb_gw2": "Pale Emerald",         # near-white, single emerald at the apex
    "cb_gw3": "Jeweled Arch",         # stained-glass window, gems in the corners
    "cb_gw4": "Ivy Reliquary",        # hazy grey-green, thick thorned vines
    "cb_gw5": "Mint Shrine",          # carved mint frame, gems top and bottom
    "cb_gw6": "Emerald Mist",         # bright green, thin frame with diamond gems
    "cb_gw7": "Glass Chapel",         # arched window, emerald at the apex
    "cb_gw8": "Pale Chapel",          # white arch outline on mint

    # ── pw: pink, bladed and bleeding ──
    "cb_pw1": "Three Blades",         # three daggers pointing down
    "cb_pw2": "Crossed Blades",       # two swords crossing, hearts at the corners
    "cb_pw3": "Bleeding Blade",       # single sword, blood running from the guard
    "cb_pw4": "Pale Sabres",          # washed-out pink, two long swords
    "cb_pw5": "Sacred Heart",         # heart pierced at the centre, ornate frame
    "cb_pw6": "Heart and Thorn",      # heart-and-sword crest, lace border
    "cb_pw7": "Heartpiercer",         # slim sword with a heart pommel
    "cb_pw8": "Heartspill",           # heart above a blade, blood spatter

    # ── ug: teal and green water ──
    "cb_ug1": "Weathered Jade",       # speckled green, blue-green frame
    "cb_ug2": "Tidal Watch",          # ocean swell below a hazy window
    "cb_ug3": "Sea Foam",             # white foam wash on pale sage
    "cb_ug4": "Emerald Tide",         # green field, spray along the bottom
    "cb_ug5": "Whitecap",             # large white crest, teal frame
    "cb_ug6": "Deep Swell",           # dark green, gothic arch over a swell
    "cb_ug7": "Breaking Wave",        # crashing wave in an ornate teal frame
    "cb_ug8": "Hollow Tide",          # art missing upstream - see note below

    # ── up: blue with flowers ──
    "cb_up1": "Dark Camellia",       # dark blue, red camellias and peony
    "cb_up2": "Frostpetal",           # pale blue, delicate pastel flowers
    "cb_up3": "Peony Court",          # deep blue, vivid peonies in the corners
    "cb_up4": "Lilac Bloom",          # pale lavender, flowers upper left
    "cb_up5": "Diamond Bloom",        # azure field, camellias over diamond facets
    "cb_up6": "Skybloom",             # sky gradient, peach clouds, blossoms
    "cb_up7": "Morning Garden",       # light blue, roses and yellow blooms
    "cb_up8": "Delphinium Mist",      # blue-violet flowers on pale blue
    "cb_up1_alt": "Coral Arch",       # mint field, coral-pink arched frame
}

# Helper: file stems for the 7 groups (each has 8 variants a–h, or 1–8).
_CARDBACK_GROUPS = {
    "bg": {"name": "Blue Gradient",    "prefix": "bg"},
    "bp": {"name": "Blue Pattern",     "prefix": "bp"},
    "gp": {"name": "Green Pattern",    "prefix": "gp"},
    "gw": {"name": "Green Wave",       "prefix": "gw"},
    "pw": {"name": "Pink Wave",        "prefix": "pw"},
    "ug": {"name": "Urban Grey",       "prefix": "ug"},
    "up": {"name": "Urban Purple",     "prefix": "up"},
}

CARDBACKS = [
    # ── Default (always owned) ──
    {
        "id": "cb_default",
        "name": "Default Cardback",
        "path": game_assets.card_art_path('cardback.png'),
        "unlock_type": "default",
    },
]

for group_key, group_info in _CARDBACK_GROUPS.items():
    for i in range(1, 9):
        suffix = str(i)
        file_stem = f"{group_info['prefix']}{suffix}"
        # Special case: up group has both up1.jpeg and up (1).jpeg through up (8).jpeg
        if group_key == "up":
            cb_file = f"{group_info['prefix']} ({suffix}).jpeg"
        else:
            cb_file = f"{file_stem}.jpeg"

        CARDBACKS.append({
            "id": f"cb_{file_stem}",
            "name": _CARDBACK_NAMES.get(f"cb_{file_stem}", f"{group_info['name']} {suffix}"),
            "path": game_assets.card_art_path(f'cardbacks/{cb_file}'),
            "unlock_type": "store",
            "price_currency": 1000,
        })

# The up group also has a non-parenthesized up1.jpeg variant
CARDBACKS.append({
    "id": "cb_up1_alt",
    "name": "Coral Arch",
    "path": game_assets.card_art_path('cardbacks/up1.jpeg'),
    "unlock_type": "store",
    "price_currency": 1000,
})

# ── Trivia rewards ──
CARDBACKS.append({
    "id": "cb_trivia_scholar",
    "name": "Trivia Scholar",
    "path": game_assets.card_art_path('cardbacks/TriviaMaster_Cardback.png'),
    "unlock_type": "quest",
    "quest_id": "card_text_quiz",
    "category": "trivia_completion",
    "target": 1,
    "description": "Complete the Card Art Quiz trivia for the first time.",
})

CARDBACKS_BY_ID: dict[str, dict] = {c["id"]: c for c in CARDBACKS}

# ============================================================================
# MUSIC TRACKS — background music playlist
# ============================================================================
# Each track can be toggled on/off to build a personal playlist.
# All 3 existing tracks are "default" — always owned from the start.
# Future tracks can use "store" or "quest" for expansion.

MUSIC_TRACKS = [
    {
        "id": "bgm_1",
        "name": "Main Theme",
        "file": "bg_music/bg_music1.mp3",
        "unlock_type": "default",
        "description": "The main theme — calm and inviting.",
    },
    {
        "id": "bgm_2",
        "name": "Gentle Breeze",
        "file": "bg_music/bg_music2.mp3",
        "unlock_type": "default",
        "description": "A soft, breezy melody.",
    },
    {
        "id": "bgm_3",
        "name": "Twilight Drift",
        "file": "bg_music/bg_music3.mp3",
        "unlock_type": "default",
        "description": "Mellow evening tones.",
    },
    # ── Heroine affection reward tracks (unlocked at 33% relationship) ──
    {
        "id": "bgm_4",
        "name": "Starlight Serenade",
        "file": "bg_music/bg_music4.mp3",
        "unlock_type": "quest",
        "description": "Reach 33% affection with any heroine — earned through love.",
    },
    {
        "id": "bgm_5",
        "name": "Moonlit Oath",
        "file": "bg_music/bg_music5.mp3",
        "unlock_type": "quest",
        "description": "Reach 33% affection with any heroine — a melody of devotion.",
    },
    {
        "id": "bgm_6",
        "name": "Ember Waltz",
        "file": "bg_music/bg_music6.mp3",
        "unlock_type": "quest",
        "description": "Reach 33% affection with any heroine — a fiery tune.",
    },
    {
        "id": "bgm_7",
        "name": "Twilight Requiem",
        "file": "bg_music/bg_music7.mp3",
        "unlock_type": "quest",
        "description": "Reach 33% affection with any heroine — a haunting reward.",
    },
]

MUSIC_TRACKS_BY_ID: dict[str, dict] = {t["id"]: t for t in MUSIC_TRACKS}

# Default playlist: all default-type tracks, toggled on for new players
_DEFAULT_PLAYLIST = [t["id"] for t in MUSIC_TRACKS if t["unlock_type"] == "default"]

# ============================================================================
# EQUIPPED SLOTS CONFIGURATION
# ============================================================================

EQUIPPED_SLOTS = {
    "max_messages": 4,
    "defaults": {
        "logo": "logo_default",
        "icon": None,           # None = no icon shown
        "cardback": "cb_default",
        "messages": [],         # list of up to 4 emoji IDs
    },
}

# ── Build a set of always-unlocked default item IDs at module level ──
from click_effects_data import CLICK_EFFECTS
_DEFAULT_IDS: set[str] = set()
for _item_list in (LOGOS, ICONS, EMOJIS, CARDBACKS, MUSIC_TRACKS, CLICK_EFFECTS):
    for _item in _item_list:
        if _item.get("unlock_type") == "default":
            _DEFAULT_IDS.add(_item["id"])


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================


def get_default_id(category: str) -> Optional[str]:
    """Return the default item ID for a category, or None."""
    return EQUIPPED_SLOTS["defaults"].get(category)


def is_unlocked(item_id: str, unlocked_ids: set[str]) -> bool:
    """
    Check whether an item is unlocked.

    Parameters
    ----------
    item_id : str
        The item's unique identifier (e.g. ``"logo_black"``, ``"icon_aurora"``).
    unlocked_ids : set[str]
        A set of all unlocked item IDs (loaded from PlayerProgress).

    Returns
    -------
    bool
        ``True`` if the item is unlocked.
    """
    if not item_id:
        return False
    return item_id in _DEFAULT_IDS or item_id in unlocked_ids


def get_unlocked_items(unlocked_ids: set[str], category_list: list[dict]) -> list[dict]:
    """
    Filter a category list to only unlocked items.

    Parameters
    ----------
    unlocked_ids : set[str]
        Set of all unlocked item IDs.
    category_list : list[dict]
        A list of item dicts (e.g. ``LOGOS``, ``ICONS``).

    Returns
    -------
    list[dict]
        Items whose ID is either default-type or present in ``unlocked_ids``.
    """
    return [
        item for item in category_list
        if item.get("unlock_type") == "default" or item["id"] in unlocked_ids
    ]


def get_quest_reward_items(
    completed_quest_ids: set[str],
    from_list: list[dict],
) -> list[dict]:
    """
    Return items that are unlocked by completed quests.

    Parameters
    ----------
    completed_quest_ids : set[str]
        IDs of all completed quests.
    from_list : list[dict]
        Item list to scan (e.g. ``LOGOS``, ``ICONS``).

    Returns
    -------
    list[dict]
        Items whose ``quest_id`` is in ``completed_quest_ids``.
    """
    results = []
    for item in from_list:
        qid = item.get("quest_id")
        if qid and qid in completed_quest_ids:
            results.append(item)
    return results


def find_icon_by_card_number(card_number: int) -> Optional[dict]:
    """Look up the icon definition for a given heroine card number."""
    return ICONS_BY_CARD_NUMBER.get(card_number)


def get_equipped_icon_path() -> str:
    """
    Read the equipped icon from PlayerProgress.xml and return its image path.

    Returns the file path (str) to the icon image, or an empty string if
    no icon is equipped or the file is missing.
    """
    import game_assets
    import os
    from card_economy import load_player_progress

    progress = load_player_progress()
    icon_id = progress.get("current_icon", "")
    if not icon_id:
        return ""
    icon_data = ICONS_BY_ID.get(icon_id)
    if not icon_data:
        return ""
    icon_path = icon_data.get("path", "")
    if icon_path:
        resolved = game_assets.resolve_media_path(icon_path)
        if os.path.exists(resolved):
            return resolved
    return ""


_cached_cardback_path: Optional[str] = None
_cached_cardback_id: Optional[str] = None
_cached_logo_path: Optional[str] = None
_cached_logo_id: Optional[str] = None


def get_equipped_cardback_path(force_refresh: bool = False) -> str:
    """
    Read the equipped cardback from PlayerProgress.xml and return its image path.

    Returns the file path (str) to the cardback image, falling back to
    ``card_art/cardback.png`` (the default) if the equipped one is missing.

    Results are cached. Pass ``force_refresh=True`` to bypass the cache.
    """
    global _cached_cardback_path, _cached_cardback_id
    import game_assets
    import os
    from card_economy import load_player_progress

    progress = load_player_progress()
    cardback_id = progress.get("current_cardback", "cb_default")

    # Return cached result if nothing changed
    if not force_refresh and cardback_id == _cached_cardback_id and _cached_cardback_path is not None:
        return _cached_cardback_path

    cardback_data = CARDBACKS_BY_ID.get(cardback_id)
    if cardback_data:
        cb_path = cardback_data.get("path", "")
        if cb_path:
            resolved = game_assets.resolve_media_path(cb_path)
            if os.path.exists(resolved):
                _cached_cardback_path = resolved
                _cached_cardback_id = cardback_id
                return resolved
    # Fallback to default
    _cached_cardback_path = game_assets.resolve_media_path("card_art/cardback.png")
    _cached_cardback_id = cardback_id
    return _cached_cardback_path


def _read_equipped_logo_id() -> str:
    """Read the equipped logo ID from settings.ini."""
    import os
    import configparser
    config = configparser.ConfigParser()
    if os.path.exists("settings.ini"):
        config.read("settings.ini")
    return config.get("customization", "current_logo",
                      fallback=get_default_id("logo"))


def clear_logo_cache() -> None:
    """Clear the cached logo path and ID so the next call re-reads from disk."""
    global _cached_logo_path, _cached_logo_id
    _cached_logo_path = None
    _cached_logo_id = None


def get_equipped_logo_id(force_refresh: bool = False) -> str:
    """
    Return the currently equipped logo item ID.

    Results are cached. Pass ``force_refresh=True`` to bypass the cache.
    """
    global _cached_logo_id
    if not force_refresh and _cached_logo_id is not None:
        return _cached_logo_id
    _cached_logo_id = _read_equipped_logo_id()
    return _cached_logo_id


def get_equipped_logo_path(force_refresh: bool = False) -> str:
    """
    Read the equipped logo from settings.ini and return its image path.

    Returns the file path (str) to the logo image, falling back to
    ``card_art/banners/Logo1.png`` (the default) if the equipped one is missing.

    Results are cached. Pass ``force_refresh=True`` to bypass the cache.
    """
    global _cached_logo_path, _cached_logo_id
    import game_assets
    import os
    import configparser

    logo_id = get_equipped_logo_id(force_refresh)

    # Return cached result if nothing changed
    if not force_refresh and logo_id == _cached_logo_id and _cached_logo_path is not None:
        return _cached_logo_path

    logo_data = LOGOS_BY_ID.get(logo_id)
    if logo_data:
        logo_path = logo_data.get("path", "")
        if logo_path:
            resolved = game_assets.resolve_media_path(logo_path)
            if os.path.exists(resolved):
                _cached_logo_path = resolved
                _cached_logo_id = logo_id
                return resolved
    # Fallback to default
    _cached_logo_path = game_assets.resolve_media_path("card_art/banners/Logo1.png")
    _cached_logo_id = logo_id
    return _cached_logo_path


def find_item_by_id(item_id: str) -> Optional[dict]:
    """
    Search all unlockable categories for an item by its ID.

    Returns the item dict (with a ``_category`` key added) or ``None``.
    """
    from click_effects_data import CLICK_EFFECTS_BY_ID

    for category_name, lookup in [
        ("logo", LOGOS_BY_ID),
        ("icon", ICONS_BY_ID),
        ("emoji", EMOJIS_BY_ID),
        ("cardback", CARDBACKS_BY_ID),
        ("bgm", MUSIC_TRACKS_BY_ID),
        ("click_effect", CLICK_EFFECTS_BY_ID),
    ]:
        item = lookup.get(item_id)
        if item:
            return {**item, "_category": category_name}
    return None
