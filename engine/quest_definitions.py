"""Quest definitions for daily rotation and base progression quests."""
from datetime import datetime

# Base one-time / milestone quests.
BASE_QUESTS = [
    # Core Gameplay Progression
    {"id": "play_cards_5", "name": "Card Slinger", "description": "Play 5 cards in a match", "target": 5, "reward": 50, "category": "play_cards", "material_rolls": 1},
    {"id": "play_cards_15", "name": "Spellweaver", "description": "Play 15 cards in a match", "target": 15, "reward": 100, "category": "play_cards", "material_rolls": 1},
    {"id": "play_cards_30", "name": "Card Maestro", "description": "Play 30 cards total", "target": 30, "reward": 200, "category": "play_cards", "material_rolls": 2},
    {"id": "play_cards_50", "name": "Infinite Recursion", "description": "Play 50 cards total", "target": 50, "reward": 400, "category": "play_cards", "material_rolls": 3},
    
    # Heroine Mastery
    {"id": "play_heroines_5", "name": "Heroine Initiate", "description": "Play 5 heroines in a single match", "target": 5, "reward": 75, "category": "play_heroines_match"},
    {"id": "play_heroines_10", "name": "Star Power", "description": "Play 10 heroines total", "target": 10, "reward": 150, "category": "play_heroines", "material_rolls": 1},
    {"id": "play_heroines_20", "name": "Heroine Collector", "description": "Play 20 heroines total", "target": 20, "reward": 250, "category": "play_heroines", "material_rolls": 2},
    {"id": "play_heroines_50", "name": "Sisterhood Supreme", "description": "Play 50 heroines total", "target": 50, "reward": 500, "category": "play_heroines"},
    
    # Item Tactics
    {"id": "play_items_5", "name": "Gear Up", "description": "Play 5 items total", "target": 5, "reward": 75, "category": "play_items", "material_rolls": 1},
    {"id": "play_items_15", "name": "Arsenal Keeper", "description": "Play 15 items total", "target": 15, "reward": 200, "category": "play_items", "material_rolls": 2},
    {"id": "play_items_30", "name": "Item Master", "description": "Play 30 items total", "target": 30, "reward": 350, "category": "play_items"},
    
    # Action & Event Plays
    {"id": "play_actions_10", "name": "Swift Striker", "description": "Play 10 actions total", "target": 10, "reward": 125, "category": "play_actions"},
    {"id": "play_events_10", "name": "Event Orchestrator", "description": "Play 10 events total", "target": 10, "reward": 150, "category": "play_events"},
    {"id": "play_events_25", "name": "Fate Weaver", "description": "Play 25 events total", "target": 25, "reward": 300, "category": "play_events"},
    
    # Charm Cards - Reactive Play
    {"id": "play_charm_5", "name": "Charm Initiator", "description": "Play 5 charms total", "target": 5, "reward": 100, "category": "play_charm"},
    {"id": "play_charm_15", "name": "Charm Savant", "description": "Play 15 charms total", "target": 15, "reward": 200, "category": "play_charm"},
    {"id": "play_charm_30", "name": "Charming Master", "description": "Play 30 charms total", "target": 30, "reward": 350, "category": "play_charm"},
    
    # Search Mechanics
    {"id": "search_mechanics_10", "name": "Avid Searcher", "description": "Use Search effects 10 times", "target": 10, "reward": 125, "category": "search_effects"},
    {"id": "search_mechanics_25", "name": "Library Explorer", "description": "Use Search effects 25 times", "target": 25, "reward": 250, "category": "search_effects"},
    
    # Draw/Card Advantage
    {"id": "draw_spells_15", "name": "Card Draw Enthusiast", "description": "Draw 15 extra cards", "target": 15, "reward": 150, "category": "draw_effects"},
    {"id": "draw_spells_40", "name": "Card Abundance Seeker", "description": "Draw 40 extra cards", "target": 40, "reward": 300, "category": "draw_effects"},
    
    # Weave Mechanics (Creation)
    {"id": "weave_cards_10", "name": "Weave Novice", "description": "Use Weave effects 10 times", "target": 10, "reward": 125, "category": "weave_effects"},
    {"id": "weave_cards_25", "name": "Weave Master", "description": "Use Weave effects 25 times", "target": 25, "reward": 250, "category": "weave_effects"},
    
    # Pluck Mechanics (Blind Draw)
    {"id": "pluck_blind_8", "name": "Pluck Gambler", "description": "Use Pluck effects 8 times", "target": 8, "reward": 100, "category": "pluck_effects"},
    {"id": "pluck_blind_20", "name": "Fortune's Favorite", "description": "Use Pluck effects 20 times", "target": 20, "reward": 225, "category": "pluck_effects"},
    
    # Mana Mechanics
    {"id": "gain_mana_white_10", "name": "White Mana Devotee", "description": "Gain 10 White Mana", "target": 10, "reward": 100, "category": "gain_mana_white"},
    {"id": "gain_mana_black_10", "name": "Black Mana Devotee", "description": "Gain 10 Black Mana", "target": 10, "reward": 100, "category": "gain_mana_black"},
    {"id": "gain_mana_pink_10", "name": "Pink Mana Devotee", "description": "Gain 10 Pink Mana", "target": 10, "reward": 100, "category": "gain_mana_pink"},
    {"id": "gain_mana_blue_10", "name": "Blue Mana Devotee", "description": "Gain 10 Blue Mana", "target": 10, "reward": 100, "category": "gain_mana_blue"},
    {"id": "gain_mana_green_10", "name": "Green Mana Devotee", "description": "Gain 10 Green Mana", "target": 10, "reward": 100, "category": "gain_mana_green"},
    
    {"id": "gain_mana_capacity_5", "name": "Mana Expander", "description": "Gain 5 Mana Capacity", "target": 5, "reward": 150, "category": "gain_mana_capacity"},
    {"id": "gain_mana_capacity_15", "name": "Mana Infinite", "description": "Gain 15 Mana Capacity", "target": 15, "reward": 300, "category": "gain_mana_capacity"},
    
    # Discard & Hand Management
    {"id": "discard_cards_3", "name": "Cleaner", "description": "Discard 3 cards total", "target": 3, "reward": 30, "category": "discard_cards"},
    {"id": "discard_cards_10", "name": "Hoarder", "description": "Discard 10 cards total", "target": 10, "reward": 75, "category": "discard_cards"},
    {"id": "discard_cards_25", "name": "Emptier", "description": "Discard 25 cards total", "target": 25, "reward": 200, "category": "discard_cards"},
    
    # Victory & Dominance
    {"id": "win_match_1", "name": "Victorious", "description": "Win 1 match", "target": 1, "reward": 100, "category": "win_match", "material_rolls": 1},
    {"id": "win_match_3", "name": "Triumphant", "description": "Win 3 matches", "target": 3, "reward": 225, "category": "win_match", "material_rolls": 2},
    {"id": "win_match_5", "name": "Unstoppable", "description": "Win 5 matches", "target": 5, "reward": 400, "category": "win_match", "material_rolls": 2},
    {"id": "win_match_10", "name": "Legendary", "description": "Win 10 matches", "target": 10, "reward": 750, "category": "win_match", "material_rolls": 3},

    # AI Opponent Defeats (Find Opponent progression)
    {"id": "defeat_opponents_1", "name": "Gathering Fame", "description": "Defeat 1 AI opponent", "target": 1, "reward": 50, "category": "defeat_opponents", "material_rolls": 1},
    {"id": "defeat_opponents_5", "name": "Challenger", "description": "Defeat 5 AI opponents", "target": 5, "reward": 200, "category": "defeat_opponents", "material_rolls": 2},
    {"id": "defeat_opponents_10", "name": "Arena Veteran", "description": "Defeat 10 AI opponents", "target": 10, "reward": 400, "category": "defeat_opponents", "material_rolls": 3},
    {"id": "defeat_opponents_20", "name": "Gladiator", "description": "Defeat 20 AI opponents", "target": 20, "reward": 600, "category": "defeat_opponents"},
    {"id": "defeat_opponents_42", "name": "Conqueror", "description": "Defeat all 42 AI opponents", "target": 42, "reward": 1500, "category": "defeat_opponents", "material_rolls": 5},
    
    # Collection Growth
    {"id": "open_packs_5", "name": "Pack Opener", "description": "Open 5 packs", "target": 5, "reward": 100, "category": "open_packs", "material_rolls": 1},
    {"id": "open_packs_10", "name": "Collector", "description": "Open 10 packs", "target": 10, "reward": 200, "category": "open_packs", "material_rolls": 2},
    {"id": "open_packs_25", "name": "Pack Fiend", "description": "Open 25 packs", "target": 25, "reward": 450, "category": "open_packs"},
    
    # Draft Mastery
    {"id": "draft_1", "name": "Drafter's Trial", "description": "Complete 1 draft", "target": 1, "reward": 300, "category": "draft_complete", "material_rolls": 3},
    {"id": "draft_5", "name": "Drafting Expert", "description": "Complete 5 drafts", "target": 5, "reward": 1000, "category": "draft_complete"},

    # ── Golden Key Milestone Quests ──
    {"id": "golden_key_play_cards_100", "name": "Card Grinder", "description": "Play 100 cards in single player", "target": 100, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "category": "play_cards"},
    {"id": "golden_key_play_cards_250", "name": "Card Veteran", "description": "Play 250 cards in single player", "target": 250, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "category": "play_cards"},
    {"id": "golden_key_play_cards_500", "name": "Card Expert", "description": "Play 500 cards in single player", "target": 500, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "quantity": 2, "category": "play_cards"},
    {"id": "golden_key_play_cards_1000", "name": "Card Master", "description": "Play 1,000 cards in single player", "target": 1000, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "quantity": 3, "category": "play_cards"},
    {"id": "golden_key_play_cards_2000", "name": "Card Legend", "description": "Play 2,000 cards in single player", "target": 2000, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "quantity": 5, "category": "play_cards"},
    {"id": "golden_key_play_heroines_40", "name": "Heroine Friend", "description": "Play 40 heroines", "target": 40, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "category": "play_heroines"},
    {"id": "golden_key_play_heroines_80", "name": "Heroine Confidant", "description": "Play 80 heroines", "target": 80, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "category": "play_heroines"},
    {"id": "golden_key_play_heroines_120", "name": "Heroine Companion", "description": "Play 120 heroines", "target": 120, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "quantity": 2, "category": "play_heroines"},
    {"id": "golden_key_play_heroines_160", "name": "Heroine Ally", "description": "Play 160 heroines", "target": 160, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "quantity": 2, "category": "play_heroines"},
    {"id": "golden_key_play_heroines_200", "name": "Heroine Champion", "description": "Play 200 heroines", "target": 200, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "quantity": 3, "category": "play_heroines"},
    {"id": "golden_key_play_heroines_400", "name": "Heroine Paragon", "description": "Play 400 heroines", "target": 400, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "quantity": 5, "category": "play_heroines"},
    {"id": "golden_key_play_heroines_500", "name": "Heroine Legend", "description": "Play 500 heroines", "target": 500, "reward": 0, "reward_type": "gift", "reward_id": "golden_key", "quantity": 8, "category": "play_heroines"},

    # ── New ClickFX Symbol Quests ──
    {"id": "collect_currency_10000", "name": "Wealthy Collector", "description": "Earn a total of 10,000 currency", "target": 10000, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_golden_stars", "category": "currency_earned"},
    {"id": "play_actions_100", "name": "Action Hero", "description": "Play 100 Action cards", "target": 100, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_lightning_bolt", "category": "play_actions"},

    # ── Colour-card play quests (reward: logos — 500 cards) ──
    {"id": "play_black_cards_500", "name": "Obsidian Devotee", "description": "Play 500 Black cards", "target": 500, "reward": 0, "reward_type": "logo", "reward_id": "logo_black", "category": "play_black_cards"},
    {"id": "play_blue_cards_500", "name": "Azure Aficionado", "description": "Play 500 Blue cards", "target": 500, "reward": 0, "reward_type": "logo", "reward_id": "logo_blue", "category": "play_blue_cards"},
    {"id": "play_green_cards_500", "name": "Verdant Visionary", "description": "Play 500 Green cards", "target": 500, "reward": 0, "reward_type": "logo", "reward_id": "logo_green", "category": "play_green_cards"},
    {"id": "play_pink_cards_500", "name": "Rose Radiant", "description": "Play 500 Pink cards", "target": 500, "reward": 0, "reward_type": "logo", "reward_id": "logo_pink", "category": "play_pink_cards"},
    {"id": "play_white_cards_500", "name": "Ivory Icon", "description": "Play 500 White cards", "target": 500, "reward": 0, "reward_type": "logo", "reward_id": "logo_white", "category": "play_white_cards"},

    # ── Colour-card play quests (reward: click effects — 1000 cards) ──
    {"id": "play_white_cards_1000", "name": "Radiant Pilgrim", "description": "Play 1000 White cards", "target": 1000, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_radiant", "category": "play_white_cards"},
    {"id": "play_black_cards_1000", "name": "Shadowbound Pilgrim", "description": "Play 1000 Black cards", "target": 1000, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_shadowbound", "category": "play_black_cards"},
    {"id": "play_blue_cards_1000", "name": "Moonlit Pilgrim", "description": "Play 1000 Blue cards", "target": 1000, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_moonlit", "category": "play_blue_cards"},
    {"id": "play_green_cards_1000", "name": "Whisperwood Pilgrim", "description": "Play 1000 Green cards", "target": 1000, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_whisperwood", "category": "play_green_cards"},
    {"id": "play_pink_cards_1000", "name": "Verdant Pilgrim", "description": "Play 1000 Pink cards", "target": 1000, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_verdant", "category": "play_pink_cards"},

    # ── Mana-gain click-effect quests (reward: symbol click effects) ──
    {"id": "gain_mana_black_100", "name": "Shadowbound Collector", "description": "Gain 100 Black Mana", "target": 100, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_midnight_stars", "category": "gain_mana_black"},
    {"id": "gain_mana_blue_100", "name": "Azure Collector", "description": "Gain 100 Blue Mana", "target": 100, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_sky_stars", "category": "gain_mana_blue"},
    {"id": "gain_mana_pink_100", "name": "Rose Collector", "description": "Gain 100 Pink Mana", "target": 100, "reward": 0, "reward_type": "click_effect", "reward_id": "ce_cat_paw", "category": "gain_mana_pink"},

    # ── Heroine-specific play quests (reward: icons) ──
    {"id": "play_heroine_1_25", "name": "Serena's Ally", "description": "Play Serena 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_serena", "category": "play_specific_heroine", "heroine_card_number": 1},
    {"id": "play_heroine_2_25", "name": "Rosaria's Ally", "description": "Play Rosaria 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_rosaria", "category": "play_specific_heroine", "heroine_card_number": 2},
    {"id": "play_heroine_3_25", "name": "Aurora's Ally", "description": "Play Aurora 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_aurora", "category": "play_specific_heroine", "heroine_card_number": 3},
    {"id": "play_heroine_4_25", "name": "Luna's Ally", "description": "Play Luna 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_luna", "category": "play_specific_heroine", "heroine_card_number": 4},
    {"id": "play_heroine_5_25", "name": "Tuuli's Ally", "description": "Play Tuuli 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_tuuli", "category": "play_specific_heroine", "heroine_card_number": 5},
    {"id": "play_heroine_6_25", "name": "Tina's Ally", "description": "Play Tina 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_tina", "category": "play_specific_heroine", "heroine_card_number": 6},
    {"id": "play_heroine_7_25", "name": "Cassandra's Ally", "description": "Play Cassandra 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_cassandra", "category": "play_specific_heroine", "heroine_card_number": 7},
    {"id": "play_heroine_8_25", "name": "Vivienne's Ally", "description": "Play Vivienne 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_vivienne", "category": "play_specific_heroine", "heroine_card_number": 8},
    {"id": "play_heroine_9_25", "name": "Elyra's Ally", "description": "Play Elyra 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_elyra", "category": "play_specific_heroine", "heroine_card_number": 9},
    {"id": "play_heroine_10_25", "name": "Naomi's Ally", "description": "Play Naomi 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_naomi", "category": "play_specific_heroine", "heroine_card_number": 10},
    {"id": "play_heroine_11_25", "name": "Preesh's Ally", "description": "Play Preesh 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_preesh", "category": "play_specific_heroine", "heroine_card_number": 11},
    {"id": "play_heroine_12_25", "name": "Morgana's Ally", "description": "Play Morgana 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_morgana", "category": "play_specific_heroine", "heroine_card_number": 12},
    {"id": "play_heroine_13_25", "name": "Vesper's Ally", "description": "Play Vesper 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_vesper", "category": "play_specific_heroine", "heroine_card_number": 13},
    {"id": "play_heroine_14_25", "name": "Liora's Ally", "description": "Play Liora 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_liora", "category": "play_specific_heroine", "heroine_card_number": 14},
    {"id": "play_heroine_15_25", "name": "Amelia's Ally", "description": "Play Amelia 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_amelia", "category": "play_specific_heroine", "heroine_card_number": 15},
    {"id": "play_heroine_16_25", "name": "Seraphine's Ally", "description": "Play Seraphine 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_seraphine", "category": "play_specific_heroine", "heroine_card_number": 16},
    {"id": "play_heroine_17_25", "name": "Nysa's Ally", "description": "Play Nysa 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_nysa", "category": "play_specific_heroine", "heroine_card_number": 17},
    {"id": "play_heroine_18_25", "name": "Clara's Ally", "description": "Play Clara 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_clara", "category": "play_specific_heroine", "heroine_card_number": 18},
    {"id": "play_heroine_19_25", "name": "Karina's Ally", "description": "Play Karina 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_karina", "category": "play_specific_heroine", "heroine_card_number": 19},
    {"id": "play_heroine_20_25", "name": "Elyse's Ally", "description": "Play Elyse 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_elyse", "category": "play_specific_heroine", "heroine_card_number": 20},
    {"id": "play_heroine_21_25", "name": "Talia's Ally", "description": "Play Talia 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_talia", "category": "play_specific_heroine", "heroine_card_number": 21},
    {"id": "play_heroine_22_25", "name": "Freya's Ally", "description": "Play Freya 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_freya", "category": "play_specific_heroine", "heroine_card_number": 22},
    {"id": "play_heroine_23_25", "name": "Zara's Ally", "description": "Play Zara 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_zara", "category": "play_specific_heroine", "heroine_card_number": 23},
    {"id": "play_heroine_24_25", "name": "Elara's Ally", "description": "Play Elara 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_elara", "category": "play_specific_heroine", "heroine_card_number": 24},
    {"id": "play_heroine_25_25", "name": "Celine's Ally", "description": "Play Celine 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_celine", "category": "play_specific_heroine", "heroine_card_number": 25},
    {"id": "play_heroine_26_25", "name": "Ulu's Ally", "description": "Play Ulu 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_ulu", "category": "play_specific_heroine", "heroine_card_number": 26},
    {"id": "play_heroine_27_25", "name": "Astrid's Ally", "description": "Play Astrid 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_astrid", "category": "play_specific_heroine", "heroine_card_number": 27},
    {"id": "play_heroine_28_25", "name": "Fiora's Ally", "description": "Play Fiora 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_fiora", "category": "play_specific_heroine", "heroine_card_number": 28},
    {"id": "play_heroine_29_25", "name": "Celestine's Ally", "description": "Play Celestine 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_celestine", "category": "play_specific_heroine", "heroine_card_number": 29},
    {"id": "play_heroine_30_25", "name": "Vanya's Ally", "description": "Play Vanya 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_vanya", "category": "play_specific_heroine", "heroine_card_number": 30},
    {"id": "play_heroine_31_25", "name": "Thalara's Ally", "description": "Play Thalara 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_thalara", "category": "play_specific_heroine", "heroine_card_number": 31},
    {"id": "play_heroine_32_25", "name": "Kivvy's Ally", "description": "Play Kivvy 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_kivvy", "category": "play_specific_heroine", "heroine_card_number": 32},
    {"id": "play_heroine_33_25", "name": "Orlaya's Ally", "description": "Play Orlaya 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_orlaya", "category": "play_specific_heroine", "heroine_card_number": 33},
    {"id": "play_heroine_34_25", "name": "Eirwyn's Ally", "description": "Play Eirwyn 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_eirwyn", "category": "play_specific_heroine", "heroine_card_number": 34},
    {"id": "play_heroine_35_25", "name": "Lixie's Ally", "description": "Play Lixie 25 times", "target": 25, "reward": 0, "reward_type": "icon", "reward_id": "icon_lixie", "category": "play_specific_heroine", "heroine_card_number": 35},

    # Advanced Strategies
    #TODO add more keywords + future card types + etc.
]

# ============================================================================
# Incremental Progress Quests
# ----------------------------------------------------------------------------
# Generated ladders of rising targets for the categories QuestProgressTracker
# already counts, so they need no new hooks. Hand-written quests above keep
# their ids and rewards: a ladder skips any target its category already uses.
# ============================================================================

_TIER_ROMAN = (
    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
    "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX",
)

_COLOUR_NAMES = {
    "white": "White",
    "black": "Black",
    "blue": "Blue",
    "green": "Green",
    "pink": "Pink",
    "yellow": "Yellow",
}

# (category, name stem, description format with {target}, targets, gold per point)
_LADDERS = [
    # Total cards and each card type.
    ("play_cards", "Card Prowess", "Play {target} cards in total",
     [10, 25, 75, 150, 300, 400, 750, 1500, 3000, 5000], 8.0),
    ("play_heroines", "Heroine Devotion", "Play {target} heroines in total",
     [3, 15, 30, 75, 100, 150, 250, 300, 600, 800, 1000, 1500, 2000], 12.0),
    ("play_items", "Gear Collector", "Play {target} items in total",
     [3, 8, 20, 40, 75, 100, 150, 250, 400, 600, 1000], 10.0),
    ("play_events", "Story Weaver", "Play {target} events in total",
     [3, 5, 15, 40, 75, 100, 150, 250, 400], 10.0),
    ("play_actions", "Action Taker", "Play {target} actions in total",
     [5, 25, 50, 75, 150, 250, 400, 600], 10.0),
    ("play_charm", "Charm Channeler", "Play {target} charms in total",
     [3, 10, 25, 50, 75, 100, 200, 400], 12.0),
    # Mana and capacity.
    ("gain_mana_capacity", "Mana Bloom", "Gain {target} Mana Capacity",
     [3, 10, 25, 40, 60, 100, 150, 250], 20.0),
    ("mana_colors", "Many Hues",
     ("Play {target} match with 6 mana colours",
      "Play {target} matches with 6 mana colours"),
     [1, 5, 10, 25, 50, 100], 30.0),
    # Discard and effects.
    ("discard_cards", "Hand Shedder", "Discard {target} cards in total",
     [5, 15, 50, 75, 100, 150, 250, 400, 600], 8.0),
    ("search_effects", "Deep Searcher", "Use Search effects {target} times",
     [5, 15, 50, 75, 100, 150, 250, 400], 8.0),
    ("draw_effects", "Card Tracker", "Draw {target} extra cards",
     [5, 10, 25, 60, 100, 150, 250, 400], 8.0),
    ("weave_effects", "Weave Adept", "Use Weave effects {target} times",
     [5, 15, 50, 75, 100, 150, 250, 400], 8.0),
    ("pluck_effects", "Pluck Gambler", "Use Pluck effects {target} times",
     [4, 12, 30, 50, 75, 100, 200, 400], 10.0),
    # Matches, rivals and the board.
    ("win_match", "Match Winner", "Win {target} matches",
     [2, 4, 7, 15, 20, 30, 50, 75, 100, 150, 200], 40.0),
    ("defeat_opponents", "Rival Crusher", "Defeat {target} AI opponents",
     [2, 3, 8, 15, 25, 30, 35, 38], 40.0),
    ("field_heroines", "Court Assembly",
     ("Finish {target} match with 3 or more heroines on the field",
      "Finish {target} matches with 3 or more heroines on the field"),
     [1, 5, 10, 25, 50, 100, 200], 40.0),
    # Packs.
    ("open_packs", "Pack Hunter",
     ("Open {target} pack", "Open {target} packs"),
     [1, 3, 7, 15, 40, 60, 100, 150, 250, 500], 20.0),
]

# Colour ladders: cards played by colour and mana gained by colour. No card
# carries a Yellow cost, but Yellow mana still counts for mana quests.
for _colour, _colour_name in _COLOUR_NAMES.items():
    if _colour != "yellow":
        _LADDERS.append((
            f"play_{_colour}_cards", f"{_colour_name} Devotion",
            "Play {target} " + f"{_colour_name} cards",
            [25, 50, 100, 250, 750, 1500, 2000, 3000], 6.0,
        ))
    _LADDERS.append((
        f"gain_mana_{_colour}", f"{_colour_name} Mana Well",
        "Gain {target} " + f"{_colour_name} Mana",
        [10, 25, 50, 100, 250, 500, 1000, 2000], 4.0,
    ))


def _tier_name(stem: str, index: int) -> str:
    if index <= len(_TIER_ROMAN):
        return f"{stem} {_TIER_ROMAN[index - 1]}"
    return f"{stem} {index}"


def _tier_reward(target: int, rate: float) -> int:
    """Gold for a ladder step: a small base plus a rate per point, capped."""
    return min(10000, max(20, int(round((target * rate + 20) / 5.0)) * 5))


def _tier_description(description, target: int) -> str:
    """Format a step's text. A pair gives the singular and plural wording."""
    if isinstance(description, (tuple, list)):
        singular, plural = description
        text = singular if target == 1 else plural
    else:
        text = description
    return text.format(target=f"{target:,}")


def _target_key(quest: dict):
    """Which quests share a target ladder. Heroine quests ladder per heroine."""
    category = quest.get("category")
    if category == "play_specific_heroine":
        return (category, quest.get("heroine_card_number"))
    return category


def _add_incremental_quests(quests: list) -> None:
    existing_ids = {str(q.get("id", "")) for q in quests}
    used_targets: dict = {}
    for quest in quests:
        key = _target_key(quest)
        used_targets.setdefault(key, set()).add(int(quest.get("target") or 0))

    def add(category, heroine_number, stem, description, targets, rate,
            id_prefix=None):
        if category == "play_specific_heroine":
            key = (category, heroine_number)
        else:
            key = category
        used = used_targets.setdefault(key, set())
        tier = 0
        for target in targets:
            if target in used:
                continue
            used.add(target)
            tier += 1
            base_id = (f"{id_prefix}_{target}" if id_prefix
                       else f"inc_{category}_{target}")
            qid = base_id
            suffix = 1
            while qid in existing_ids:
                suffix += 1
                qid = f"{base_id}_{suffix}"
            existing_ids.add(qid)
            quest = {
                "id": qid,
                "name": _tier_name(stem, tier),
                "description": _tier_description(description, target),
                "target": target,
                "reward": _tier_reward(target, rate),
                "category": category,
            }
            if category == "play_specific_heroine":
                quest["heroine_card_number"] = heroine_number
            quests.append(quest)

    for category, stem, description, targets, rate in _LADDERS:
        add(category, None, stem, description, targets, rate)

    # One ladder per heroine. The hand-written 25-play quest keeps its icon
    # reward; these add smaller steps before it and bigger steps after it.
    heroines = {}
    for quest in list(quests):
        if quest.get("category") != "play_specific_heroine":
            continue
        number = quest.get("heroine_card_number")
        if number is None:
            continue
        name = str(quest.get("name") or "").split("'s ")[0].strip()
        heroines.setdefault(int(number), name or f"Heroine {number}")
    for number, name in sorted(heroines.items()):
        add(
            "play_specific_heroine", number, f"{name}'s Bond",
            "Play " + f"{name} " + "{target} times",
            [5, 10, 25, 50, 100, 250, 500], 15.0,
            id_prefix=f"inc_play_heroine_{number}",
        )


_add_incremental_quests(BASE_QUESTS)

# Daily quests per weekday (4 per day x 7 days).
DAILY_QUESTS = {
    0: [
        {"id": "daily_mon_1", "name": "Monday Grind", "description": "Play 5 cards", "target": 5, "reward": 50, "category": "play_cards", "material_rolls": 1},
        {"id": "daily_mon_2", "name": "Monday Wins", "description": "Win 1 match", "target": 1, "reward": 50, "category": "win_match"},
        {"id": "daily_mon_3", "name": "Monday Heroines", "description": "Play 4 heroines", "target": 4, "reward": 0, "reward_type": "gift", "reward_id": "silver_key", "category": "play_heroines"},
        {"id": "daily_mon_4", "name": "Monday Gift", "description": "Discard 2 cards", "target": 2, "reward": 0, "reward_type": "gift", "reward_id": "gift_flowers_c", "category": "discard_cards", "material_rolls": 1},
    ],
    1: [
        {"id": "daily_tue_1", "name": "Tuesday Grind", "description": "Play 6 cards", "target": 6, "reward": 60, "category": "play_cards", "material_rolls": 1},
        {"id": "daily_tue_2", "name": "Tuesday Wins", "description": "Win 1 match", "target": 1, "reward": 50, "category": "win_match"},
        {"id": "daily_tue_3", "name": "Tuesday Heroines", "description": "Play 4 heroines", "target": 4, "reward": 0, "reward_type": "gift", "reward_id": "silver_key", "category": "play_heroines"},
        {"id": "daily_tue_4", "name": "Tuesday Gift", "description": "Play 10 items", "target": 10, "reward": 0, "reward_type": "gift", "reward_id": "gift_skullring_c", "category": "play_items", "material_rolls": 1},
    ],
    2: [
        {"id": "daily_wed_1", "name": "Wednesday Grind", "description": "Play 7 cards", "target": 7, "reward": 70, "category": "play_cards", "material_rolls": 1},
        {"id": "daily_wed_2", "name": "Wednesday Wins", "description": "Win 1 match", "target": 1, "reward": 50, "category": "win_match"},
        {"id": "daily_wed_3", "name": "Wednesday Heroines", "description": "Play 4 heroines", "target": 4, "reward": 0, "reward_type": "gift", "reward_id": "silver_key", "category": "play_heroines"},
        {"id": "daily_wed_4", "name": "Wednesday Gift", "description": "Discard 3 cards", "target": 3, "reward": 0, "reward_type": "gift", "reward_id": "gift_textbook_c", "category": "discard_cards", "material_rolls": 1},
    ],
    3: [
        {"id": "daily_thu_1", "name": "Thursday Grind", "description": "Play 5 cards", "target": 5, "reward": 50, "category": "play_cards", "material_rolls": 1},
        {"id": "daily_thu_2", "name": "Thursday Wins", "description": "Win 1 match", "target": 1, "reward": 50, "category": "win_match"},
        {"id": "daily_thu_3", "name": "Thursday Heroines", "description": "Play 4 heroines", "target": 4, "reward": 0, "reward_type": "gift", "reward_id": "silver_key", "category": "play_heroines"},
        {"id": "daily_thu_4", "name": "Thursday Gift", "description": "Play 2 events", "target": 2, "reward": 0, "reward_type": "gift", "reward_id": "gift_campinggear_c", "category": "play_events", "material_rolls": 1},
    ],
    4: [
        {"id": "daily_fri_1", "name": "Friday Grind", "description": "Play 8 cards", "target": 8, "reward": 55, "category": "play_cards", "material_rolls": 1},
        {"id": "daily_fri_2", "name": "Friday Wins", "description": "Win 1 match", "target": 1, "reward": 50, "category": "win_match"},
        {"id": "daily_fri_3", "name": "Friday Heroines", "description": "Play 4 heroines", "target": 4, "reward": 0, "reward_type": "gift", "reward_id": "silver_key", "category": "play_heroines"},
        {"id": "daily_fri_4", "name": "Friday Gift", "description": "Play 1 charm", "target": 1, "reward": 0, "reward_type": "gift", "reward_id": "gift_coffeemug_c", "category": "play_charm", "material_rolls": 1},
    ],
    5: [
        {"id": "daily_sat_1", "name": "Saturday Grind", "description": "Play 6 cards", "target": 6, "reward": 45, "category": "play_cards", "material_rolls": 1},
        {"id": "daily_sat_2", "name": "Saturday Wins", "description": "Win 2 matches", "target": 2, "reward": 100, "category": "win_match"},
        {"id": "daily_sat_3", "name": "Saturday Heroines", "description": "Play 4 heroines", "target": 4, "reward": 0, "reward_type": "gift", "reward_id": "silver_key", "category": "play_heroines"},
        {"id": "daily_sat_4", "name": "Saturday Gift", "description": "Play 12 heroines", "target": 12, "reward": 0, "reward_type": "gift", "reward_id": "gift_flowers_c", "category": "play_heroines", "material_rolls": 1},
    ],
    6: [
        {"id": "daily_sun_1", "name": "Sunday Grind", "description": "Play 9 cards", "target": 9, "reward": 60, "category": "play_cards", "material_rolls": 1},
        {"id": "daily_sun_2", "name": "Sunday Wins", "description": "Win 1 match", "target": 1, "reward": 50, "category": "win_match"},
        {"id": "daily_sun_3", "name": "Sunday Heroines", "description": "Play 4 heroines", "target": 4, "reward": 0, "reward_type": "gift", "reward_id": "silver_key", "category": "play_heroines"},
        {"id": "daily_sun_4", "name": "Sunday Gift", "description": "Discard 2 cards", "target": 2, "reward": 0, "reward_type": "gift", "reward_id": "gift_skullring_c", "category": "discard_cards", "material_rolls": 1},
    ],
}


def get_today_daily_quests() -> list:
    """Get today's daily quests based on weekday (0=Monday, 6=Sunday)."""
    weekday = datetime.now().weekday()
    return DAILY_QUESTS.get(weekday, [])


# ============================================================================
# Repeatable Quests — pool of templates for the 3-slot repeatable system
# ============================================================================

REPEATABLE_QUEST_POOL = [
    # Slot 0: always "Win a match"
    {"id": "rep_win_1", "name": "Grind Victory",     "description": "Win a match",            "target": 1, "reward": 50, "category": "win_match", "repeatable": True, "material_rolls": 1},
    # Slot 1 rolling options
    {"id": "rep_play_1", "name": "Keep Playing",       "description": "Play 8 cards",           "target": 8, "reward": 50, "category": "play_cards", "repeatable": True, "material_rolls": 1},
    {"id": "rep_win_2",  "name": "Double Down",        "description": "Win 2 matches",         "target": 2, "reward": 50, "category": "win_match", "repeatable": True, "material_rolls": 2},
    # Mana colour options for slots 1 and 2
    {"id": "rep_mana_white", "name": "White Mana Focus",  "description": "Gain 8 White Mana",  "target": 8, "reward": 50, "category": "gain_mana_white", "repeatable": True, "material_rolls": 1},
    {"id": "rep_mana_black", "name": "Black Mana Focus",  "description": "Gain 8 Black Mana",  "target": 8, "reward": 50, "category": "gain_mana_black", "repeatable": True, "material_rolls": 1},
    {"id": "rep_mana_pink",  "name": "Pink Mana Focus",   "description": "Gain 8 Pink Mana",   "target": 8, "reward": 50, "category": "gain_mana_pink", "repeatable": True, "material_rolls": 1},
    {"id": "rep_mana_blue",  "name": "Blue Mana Focus",   "description": "Gain 8 Blue Mana",   "target": 8, "reward": 50, "category": "gain_mana_blue", "repeatable": True, "material_rolls": 1},
    {"id": "rep_mana_green", "name": "Green Mana Focus",  "description": "Gain 8 Green Mana",  "target": 8, "reward": 50, "category": "gain_mana_green", "repeatable": True, "material_rolls": 1},
    {"id": "rep_mana_yellow", "name": "Yellow Mana Focus", "description": "Gain 8 Yellow Mana", "target": 8, "reward": 50, "category": "gain_mana_yellow", "repeatable": True, "material_rolls": 1},
    {"id": "rep_mana_girl",  "name": "Charm Focus",      "description": "Play 8 Charms",        "target": 8, "reward": 50, "category": "play_charm",    "repeatable": True, "material_rolls": 1},
]


def _get_template_by_id(qid: str) -> dict | None:
    """Look up a repeatable quest template by its id."""
    for q in REPEATABLE_QUEST_POOL:
        if q["id"] == qid:
            return dict(q)
    return None


def generate_repeatable_quest(slot_index: int, excluded_color: str = None) -> dict:
    """
    Generate a random repeatable quest for the given slot index (0, 1, or 2).

    - Slot 0: always "Grind Victory" (win 1 match)
    - Slot 1: random from pool excluding mana color(s)
    - Slot 2: random mana color quest (different from excluded_color if provided)

    Returns a quest dict (template copy).
    """
    import random

    if slot_index == 0:
        return dict(REPEATABLE_QUEST_POOL[0])  # rep_win_1

    if slot_index == 1:
        # Pool: play_cards, win_match (not pure win_1), or any gain_mana
        candidates = [q for q in REPEATABLE_QUEST_POOL
                       if q["id"] != "rep_win_1"]
        if excluded_color:
            candidates = [q for q in candidates
                           if not q["id"].endswith(excluded_color)]
        return dict(random.choice(candidates)) if candidates else dict(REPEATABLE_QUEST_POOL[0])

    if slot_index == 2:
        # Only mana colour quests
        mana_quests = [q for q in REPEATABLE_QUEST_POOL
                       if q["category"].startswith("gain_mana_")]
        if excluded_color:
            mana_quests = [q for q in mana_quests
                           if not q["id"].endswith(excluded_color)]
        return dict(random.choice(mana_quests)) if mana_quests else dict(REPEATABLE_QUEST_POOL[0])

    return dict(REPEATABLE_QUEST_POOL[0])  # fallback
